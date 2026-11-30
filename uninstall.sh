#!/bin/sh
# Remove the user-level tailtray install. Leaves ~/.local/share/tailtray (carrier data) alone.
set -eu
bin="$HOME/.local/bin"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
rm -f "$bin/tailtray" "$icons/tailtray.svg" "$apps/tailtray.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$apps" || true
echo "removed tailtray launcher, icon and menu entry"
