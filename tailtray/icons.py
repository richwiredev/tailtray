from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ICON_DIR = Path(__file__).parent / "icons"
FILES = {
    "connected": "connected.svg",
    "disconnected": "disconnected.svg",
}
SIZES = (16, 22, 24, 32, 48, 64)


def _foreground():
    app = QGuiApplication.instance()
    return app.palette().color(app.palette().ColorRole.WindowText) if app else QColor("white")


def _render(svg_text, size, color):
    data = QByteArray(svg_text.replace("currentColor", color.name()).encode())
    renderer = QSvgRenderer(data)
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    renderer.render(p)
    p.end()
    return QPixmap.fromImage(img)


def state_icon(kind):
    text = (ICON_DIR / FILES.get(kind, FILES["disconnected"])).read_text()
    color = _foreground()
    icon = QIcon()
    for s in SIZES:
        icon.addPixmap(_render(text, s, color))
    return icon
