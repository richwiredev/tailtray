import ipaddress
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal
from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox, QSystemTrayIcon

from . import asn as asn_mod
from . import asn_update
from . import icons
from . import netmap as netmap_mod
from .cli import Tailscale
from .model import build_state
from .menu import TrayMenu

REFRESH_MS = 2500
NETMAP_TTL = 25
RECEIVE_MS = 25000
ASN_CHECK_MS = 24 * 3600 * 1000
ADMIN_URL = "https://login.tailscale.com/admin"


class _Bridge(QObject):
    state_ready = Signal(object, str)
    action_done = Signal(object)
    notify = Signal(str, str)
    about_ready = Signal(str)
    menu_dirty = Signal()


class _Job(QRunnable):
    def __init__(self, fn, done):
        super().__init__()
        self.fn = fn
        self.done = done

    def run(self):
        try:
            self.done(self.fn())
        except Exception as e:
            self.done(e)


class TailtrayIcon(QObject):
    action_failed = Signal(object)
    about_requested = Signal()
    quit_requested = Signal()

    def __init__(self, ts=None, asn_db=None, parent=None):
        super().__init__(parent)
        self.ts = ts or Tailscale()
        self.asn_db = asn_db or asn_mod.AsnDb()
        self.state = None
        self.error = ""
        self._busy = False
        self._refresh_again = False
        self._netmap_info = None
        self._netmap_at = 0.0
        self._receiving = False
        self.auto_update_supported = None
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.bridge = _Bridge()
        self.bridge.state_ready.connect(self._on_state)
        self.bridge.action_done.connect(self._on_action)
        self.bridge.menu_dirty.connect(lambda: self.menu.sync())

        self.tray = QSystemTrayIcon(self)
        self.bridge.notify.connect(lambda t, m: self.tray.showMessage(t, m))
        self.tray.setIcon(icons.state_icon("disconnected"))
        self.tray.setToolTip("Tailscale")

        self.menu = TrayMenu(self)
        self.tray.setContextMenu(self.menu)

        self.timer = QTimer(self)
        self.timer.setInterval(REFRESH_MS)
        self.timer.timeout.connect(self.refresh)
        self.asn_timer = QTimer(self)
        self.asn_timer.setInterval(ASN_CHECK_MS)
        self.asn_timer.timeout.connect(self.update_asn)
        self.recv_timer = QTimer(self)
        self.recv_timer.setInterval(RECEIVE_MS)
        self.recv_timer.timeout.connect(lambda: self.receive_files(False))

    def show(self):
        self.tray.show()
        self.timer.start()
        self.recv_timer.start()
        self.asn_timer.start()
        self.update_asn()
        self.probe_auto_update()
        self.refresh()

    def _fetch(self):
        status = self.ts.status_json()
        prefs = self.ts.prefs()
        if time.monotonic() - self._netmap_at > NETMAP_TTL:
            self._netmap_at = time.monotonic()
            try:
                self._netmap_info = netmap_mod.analyze(self.ts.netmap_json())
            except Exception:
                self._netmap_info = None
        return asn_mod.enrich_state(build_state(status, prefs), self.asn_db, self._netmap_info)

    def refresh(self):
        if self._busy:
            self._refresh_again = True
            return
        self._busy = True

        def done(res):
            if isinstance(res, Exception):
                self.bridge.state_ready.emit(None, str(res))
            else:
                self.bridge.state_ready.emit(res, "")

        self.pool.start(_Job(self._fetch, done))

    def run_action(self, fn):
        self.pool.start(_Job(fn, self.bridge.action_done.emit))

    def _on_state(self, state, error):
        self._busy = False
        self.error = error
        if state is not None:
            self.state = state
        self.tray.setIcon(icons.state_icon(self._icon_kind()))
        self.tray.setToolTip(self.header_text())
        self.menu.sync()
        if self._refresh_again:
            self._refresh_again = False
            self.refresh()

    def _on_action(self, res):
        if isinstance(res, Exception):
            self.error = str(res)
        elif not res.ok:
            self.action_failed.emit(res)
        self.refresh()

    def _icon_kind(self):
        s = self.state
        return "connected" if s is not None and s.backend_running else "disconnected"

    def header_text(self):
        s = self.state
        if s is None:
            return "Tailscale — " + ("Unavailable" if self.error else "Loading…")
        return "Tailscale — " + ("Connected" if s.backend_running else "Disconnected")

    def toggle_connection(self):
        running = self.state is not None and self.state.backend_running
        self.run_action(self.ts.down if running else self.ts.up)

    def set_exit_node(self, name):
        self.run_action(lambda: self.ts.set(exit_node=name))

    def set_flag(self, flag, value):
        self.run_action(lambda: self.ts.set(**{flag: bool(value)}))

    def copy(self, text, what="Copied"):
        QGuiApplication.clipboard().setText(text)
        self.bridge.notify.emit(what, text)

    def ping(self, name, ip):
        def run():
            return subprocess.run(["ping", "-c", "3", "-W", "2", ip], capture_output=True, text=True, timeout=20)

        def done(res):
            if isinstance(res, Exception):
                msg = f"ping failed: {res}"
            else:
                lines = [l for l in res.stdout.splitlines() if l.strip()]
                rtt = next((l for l in reversed(lines) if "min/avg/max" in l), None)
                if res.returncode == 0 and rtt:
                    msg = rtt.split("=", 1)[-1].strip()
                else:
                    msg = "no reply" if res.returncode else (lines[-1] if lines else "no output")
            self.bridge.notify.emit(f"Ping {name}", msg)

        self.pool.start(_Job(run, done))

    def receive_dir(self):
        d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        return Path(d or Path.home() / "Downloads")

    def receive_files(self, manual=False):
        if self._receiving or (self.state is not None and not self.state.backend_running):
            return
        self._receiving = True
        dest = self.receive_dir()

        def run():
            dest.mkdir(parents=True, exist_ok=True)
            before = set(os.listdir(dest))
            res = self.ts.file_get(dest)
            return res, sorted(set(os.listdir(dest)) - before)

        def done(out):
            self._receiving = False
            if isinstance(out, Exception):
                if manual:
                    self.bridge.notify.emit("Receive files", str(out))
                return
            res, new = out
            if new:
                names = ", ".join(new[:3]) + (f" and {len(new) - 3} more" if len(new) > 3 else "")
                self.bridge.notify.emit("Received via Taildrop", f"{names}\nSaved to {dest}")
            elif manual:
                self.bridge.notify.emit("Receive files", "No files waiting" if res.ok else (res.stderr.strip() or "Failed"))

        self.pool.start(_Job(run, done))

    def send_file(self, peer):
        path, _ = QFileDialog.getOpenFileName(None, f"Send file to {peer.name}")
        if not path:
            return
        name, ip = peer.name, peer.tailnet_ip

        def done(res):
            if isinstance(res, Exception):
                msg = str(res)
            elif res.ok:
                msg = f"Sent {Path(path).name}"
            else:
                msg = (res.stderr.strip() or "Failed").splitlines()[-1][:200]
            self.bridge.notify.emit(f"Send to {name}", msg)

        self.pool.start(_Job(lambda: self.ts.file_cp(path, ip), done))

    def edit_routes(self):
        current = ", ".join(self.state.advertise_routes) if self.state else ""
        text, ok = QInputDialog.getText(None, "Advertise subnet routes",
                                        "Comma-separated CIDRs (leave blank to clear):", text=current)
        if not ok:
            return
        routes = []
        for part in (x.strip() for x in text.split(",")):
            if not part:
                continue
            try:
                routes.append(str(ipaddress.ip_network(part, strict=False)))
            except ValueError:
                QMessageBox.warning(None, "Invalid route", f"'{part}' is not a valid CIDR (for example 192.168.1.0/24).")
                return
        self.run_action(lambda: self.ts.set(advertise_routes=routes))

    def show_admin_link(self):
        s = self.state
        if s is None or not s.login_server:
            return False
        host = urlparse(s.login_server).hostname or ""
        return host == "tailscale.com" or host.endswith(".tailscale.com")

    def open_admin(self):
        QDesktopServices.openUrl(QUrl(ADMIN_URL))

    def request_about(self):
        self.pool.start(_Job(self.ts.version, lambda v: self.bridge.about_ready.emit(v if isinstance(v, str) else "")))

    def update_asn(self):
        def done(res):
            if isinstance(res, dict) and res.get("updated"):
                self.asn_db.reload()
                self._netmap_at = 0.0

        self.pool.start(_Job(asn_update.ensure_db, done))

    def probe_auto_update(self):
        def done(res):
            self.auto_update_supported = res if isinstance(res, bool) else True
            self.bridge.menu_dirty.emit()

        self.pool.start(_Job(self.ts.supports_auto_update, done))
