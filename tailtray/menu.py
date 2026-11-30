from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QActionGroup, QColor, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QMenu

from . import autostart

GREEN = QColor("#3fb950")
RED = QColor("#e5534b")
GRAY = QColor(128, 128, 128)

SETTINGS = [
    ("Accept subnet routes", "accept_routes", "accept_routes"),
    ("Use Tailscale DNS (MagicDNS)", "accept_dns", "accept_dns"),
    ("Block incoming connections", "shields_up", "shields_up"),
    ("Enable Tailscale SSH", "run_ssh", "ssh"),
    ("Auto-update", "auto_update", "auto_update"),
]

_icon_cache = {}


def dot_icon(color, size=16):
    key = (color.rgba(), size)
    if key not in _icon_cache:
        ratio = 2
        pm = QPixmap(size * ratio, size * ratio)
        pm.fill(Qt.GlobalColor.transparent)
        pm.setDevicePixelRatio(ratio)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        d = size * 0.55
        o = (size - d) / 2
        p.drawEllipse(QRectF(o, o, d, d))
        p.end()
        _icon_cache[key] = QIcon(pm)
    return _icon_cache[key]


def accent_color():
    return QGuiApplication.palette().color(QPalette.ColorRole.Highlight)


class TrayMenu(QMenu):
    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        self._sig = None
        self.setObjectName("tailtray-menu")
        self.aboutToShow.connect(self.rebuild)

    def sync(self):
        if self._signature() != self._sig:
            self.rebuild()

    def _signature(self):
        s = self.ctrl.state
        if s is None:
            return ("none", self.ctrl.error)
        return (
            s.backend_running, s.account, s.login_server, s.exit_node_active, s.accept_routes, s.accept_dns,
            s.shields_up, s.run_ssh, s.auto_update, s.allow_lan_access, s.advertise_exit_node,
            s.this_device.tailnet_ip if s.this_device else "",
            tuple((p.name, p.tailnet_ip, p.carrier, p.online, p.public_addr, p.exit_node, p.exit_node_option,
                   p.taildrop_ok) for p in s.peers),
            tuple(s.advertise_routes), self.ctrl.show_admin_link(), self.ctrl.auto_update_supported,
            autostart.is_enabled(),
        )

    def _label(self, menu, text, icon=None):
        a = menu.addAction(text)
        if icon:
            a.setIcon(icon)
        a.setEnabled(False)
        return a

    def rebuild(self):
        self._sig = self._signature()
        ctrl = self.ctrl
        s = ctrl.state
        self.clear()
        header_color = GREEN if (s and s.backend_running) else RED
        header = self.addAction(ctrl.header_text())
        header.setIcon(dot_icon(header_color))
        header.triggered.connect(lambda: ctrl.refresh())
        if s is None:
            if ctrl.error.strip():
                self._label(self, ctrl.error.strip().splitlines()[0][:80])
            self.addSeparator()
            self.addAction("Quit").triggered.connect(lambda: ctrl.quit_requested.emit())
            return

        running = s.backend_running
        self.addAction("Disconnect" if running else "Connect").triggered.connect(lambda: ctrl.toggle_connection())
        self.addSeparator()
        self._label(self, " · ".join(x for x in (s.account, s.login_server) if x) or "Not signed in")
        d = s.this_device
        if d:
            self._label(self, f"This Device: {d.name}  {d.tailnet_ip}")
            ip = d.tailnet_ip
            self.addAction("Copy IP").triggered.connect(lambda: ctrl.copy(ip, "Copied this device"))
        self.addSeparator()

        self._build_exit(s)
        self._build_devices(s)
        self.addAction("Receive files").triggered.connect(lambda: ctrl.receive_files(True))
        self.addSeparator()
        self._build_settings(s)
        self.addSeparator()
        if ctrl.show_admin_link():
            self.addAction("Open admin console\u2026").triggered.connect(lambda: ctrl.open_admin())
        self.addAction("About").triggered.connect(lambda: ctrl.about_requested.emit())
        self.addAction("Quit").triggered.connect(lambda: ctrl.quit_requested.emit())

    def _build_exit(self, s):
        ctrl = self.ctrl
        active = s.exit_node_active
        sub = self.addMenu(f"Exit node: {active or 'None'}")
        sub.menuAction().setIcon(dot_icon(accent_color() if active else GRAY))
        group = QActionGroup(sub)
        group.setExclusive(True)
        none = sub.addAction("None")
        none.setCheckable(True)
        none.setChecked(not active)
        group.addAction(none)
        none.triggered.connect(lambda: ctrl.set_exit_node(None))
        for p in s.exit_node_options:
            a = sub.addAction(p.name)
            a.setCheckable(True)
            a.setChecked(p.exit_node)
            a.setEnabled(p.online)
            group.addAction(a)
            a.triggered.connect(lambda _=False, n=p.name: ctrl.set_exit_node(n))
        sub.addSeparator()
        self._check(sub, "Allow local network access", s.allow_lan_access, "exit_node_allow_lan_access")
        self._check(sub, "Run this machine as an exit node", s.advertise_exit_node, "advertise_exit_node")

    def _build_devices(self, s):
        ctrl = self.ctrl
        online = sum(1 for p in s.peers if p.online)
        sub = self.addMenu(f"Devices  {online}/{len(s.peers)} online")
        if not s.peers:
            self._label(sub, "No devices")
            return
        for p in s.peers:
            row = sub.addMenu(f"{p.name}    {p.tailnet_ip}  ·  {p.carrier or '-'}")
            row.menuAction().setIcon(dot_icon(GREEN if p.online else GRAY))
            row.menuAction().setEnabled(p.online)
            send = row.addAction("Send file\u2026")
            send.setEnabled(p.online and p.taildrop_ok)
            send.triggered.connect(lambda _=False, p=p: ctrl.send_file(p))
            row.addSeparator()
            row.addAction("Copy tailnet IP").triggered.connect(
                lambda _=False, p=p: ctrl.copy(p.tailnet_ip, f"Copied {p.name}"))
            pub = row.addAction("Copy public IP")
            pub.setEnabled(bool(p.public_addr))
            pub.triggered.connect(lambda _=False, p=p: ctrl.copy(p.public_addr, f"Copied {p.name} public IP"))
            row.addAction("Ping").triggered.connect(lambda _=False, p=p: ctrl.ping(p.name, p.tailnet_ip))

    def _build_settings(self, s):
        sub = self.addMenu("Settings")
        for text, attr, flag in SETTINGS:
            if flag == "auto_update" and self.ctrl.auto_update_supported is not True:
                continue
            self._check(sub, text, getattr(s, attr), flag)
        sub.addSeparator()
        routes = ", ".join(s.advertise_routes) or "none"
        self._label(sub, f"Routes: {routes}")
        sub.addAction("Advertise subnet routes\u2026").triggered.connect(lambda: self.ctrl.edit_routes())
        sub.addSeparator()
        a = sub.addAction("Run on login")
        a.setCheckable(True)
        a.setChecked(autostart.is_enabled())
        a.triggered.connect(lambda checked: autostart.set_enabled(bool(checked)))

    def _check(self, menu, text, value, flag):
        a = menu.addAction(text)
        a.setCheckable(True)
        a.setChecked(bool(value))
        a.triggered.connect(lambda checked: self.ctrl.set_flag(flag, checked))
        return a


def describe(menu, indent=0):
    out = []
    pad = "  " * indent
    for a in menu.actions():
        if a.isSeparator():
            out.append(pad + "---")
            continue
        mark = ("[x] " if a.isChecked() else "[ ] ") if a.isCheckable() else ""
        icon = ""
        if not a.icon().isNull():
            img = a.icon().pixmap(16, 16).toImage()
            c = img.pixelColor(img.width() // 2, img.height() // 2)
            icon = f"(dot {c.name()}) "
        dis = "" if a.isEnabled() else "  (disabled)"
        out.append(f"{pad}{mark}{icon}{a.text()}{dis}" + (" >" if a.menu() else ""))
        if a.menu():
            out.extend(describe(a.menu(), indent + 1))
    return out
