import os
import shutil
import sys
from pathlib import Path


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "autostart" / "tailtray.desktop"


def is_enabled():
    return path().exists()


def _exec():
    launcher = shutil.which("tailtray") or str(Path.home() / ".local" / "bin" / "tailtray")
    if Path(launcher).exists():
        return launcher
    pkg_parent = Path(__file__).resolve().parent.parent
    return f"env PYTHONPATH={pkg_parent} {sys.executable} -m tailtray.app"


def set_enabled(enabled):
    p = path()
    if enabled:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            "[Desktop Entry]\nType=Application\nName=tailtray\n"
            f"Exec={_exec()}\nIcon=tailtray\nX-GNOME-Autostart-enabled=true\n"
        )
    else:
        p.unlink(missing_ok=True)
