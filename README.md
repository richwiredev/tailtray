# tailtray

A system-tray client for Tailscale on Linux. Tailscale ships no GUI for Linux; tailtray
fills that gap with a native tray menu that works with any control server (Tailscale
or Headscale). Nothing is hardcoded: peers, exit nodes and the login server are read
from the `tailscale` CLI at runtime.

## Screenshots

![tailtray menu](screenshots/menu.png)

Per-device LAN / carrier / relayed labels, and the settings submenu:

![Device list](screenshots/devices.png)
![Settings](screenshots/settings.png)

## Features

- Connect and disconnect, account and login-server display
- Exit node picker with the active node shown in the menu, LAN access and "run as exit node" toggles
- Device list with online status and a LAN / carrier / relayed label per device (offline ASN lookup, no network calls per device)
- Per-device actions: send a file (Taildrop), copy tailnet or public IP, ping
- Automatic Taildrop receiving into your Downloads folder
- Settings: accept routes, MagicDNS, block incoming, Tailscale SSH, auto-update, advertise subnet routes, run on login

## Requirements

- The `tailscale` CLI, with `tailscaled` running
- Python 3.10 or newer and PySide6 (`pacman -S pyside6` on Arch)

## One-time setup

tailtray never uses sudo. Allow your user to control Tailscale once:

    sudo tailscale set --operator=$USER

## Run

    python -m tailtray.app

or, after `pip install .`, run `tailtray`. Enable "Run on login" in the Settings
submenu to start it with your session.

The carrier database (iptoasn.com, about 55 MB) is downloaded on first use to
`~/.local/share/tailtray/` and refreshed weekly. Without it, devices show LAN or relayed only.

## Plasma Wayland caveat

Right-click the tray icon to open the menu. Left-click cannot open it on Plasma Wayland:
Qt fixes the StatusNotifierItem `ItemIsMenu` property to false and offers no way to change
it, so Plasma sends left-click to the app instead of opening the menu. The menu itself is
drawn and positioned by Plasma.

## License

MIT, see LICENSE. The bundled tray icons are placeholder marks; see `tailtray/icons/ICON.md`.
