import getpass
import signal
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from . import __url__, __version__
from .asn import AsnDb
from .cli import Tailscale
from .tray import TailtrayIcon

PERM_MARKERS = ("access denied", "operator", "permission denied", "not permitted")


def is_permission_error(res):
    text = (res.stderr or "").lower()
    return any(m in text for m in PERM_MARKERS)


class App:
    def __init__(self):
        self.qapp = QApplication.instance() or QApplication(sys.argv)
        self.qapp.setQuitOnLastWindowClosed(False)
        self.qapp.setApplicationName("tailtray")
        self.ts = Tailscale()
        self.asn = AsnDb()
        self.tray = TailtrayIcon(self.ts, self.asn)
        self.tray.action_failed.connect(self.on_failed)
        self.tray.about_requested.connect(self.tray.request_about)
        self.tray.bridge.about_ready.connect(self.about)
        self.tray.quit_requested.connect(self.qapp.quit)
        self._warned = False

    def on_failed(self, res):
        if is_permission_error(res):
            if self._warned:
                return
            self._warned = True
            cmd = f"sudo tailscale set --operator={getpass.getuser()}"
            box = QMessageBox(QMessageBox.Icon.Warning, "Permission needed",
                              "Tailscale needs a one-time setup so this app can control it without root.\n\n"
                              f"Run this in a terminal, then try again:\n\n{cmd}")
            box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            box.exec()
        else:
            self.tray.tray.showMessage("Tailscale", (res.stderr or "Command failed").strip()[:200])

    def about(self, daemon_version=""):
        st = self.tray.state
        rows = [f"<b>tailtray {__version__}</b>",
                "A system-tray client for Tailscale on Linux.",
                "",
                f'<a href="{__url__}">{__url__}</a>',
                "",
                f"Tailscale daemon: {daemon_version or 'unknown'}"]
        if st and st.login_server:
            rows.append(f"Login server: {st.login_server}")
        if st and st.tailnet:
            rows.append(f"Tailnet: {st.tailnet}")
        box = QMessageBox(QMessageBox.Icon.Information, "About tailtray", "<br>".join(rows))
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        for label in box.findChildren(QLabel):
            label.setOpenExternalLinks(True)
        box.exec()

    def run(self):
        self.tray.show()
        return self.qapp.exec()


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    return App().run()


if __name__ == "__main__":
    sys.exit(main())
