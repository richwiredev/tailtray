#!/bin/sh
# User-level install of tailtray: launcher, icon and menu entry. No sudo.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin="$HOME/.local/bin"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$bin" "$icons" "$apps"

cat > "$bin/tailtray" <<LAUNCH
#!/bin/sh
exec env PYTHONPATH="$here" python3 -m tailtray.app "\$@"
LAUNCH
chmod +x "$bin/tailtray"

cp "$here/tailtray/icons/tailtray.svg" "$icons/tailtray.svg"
sed -e "s|^Exec=.*|Exec=$bin/tailtray|" -e "s|^Icon=.*|Icon=$icons/tailtray.svg|" "$here/tailtray.desktop" > "$apps/tailtray.desktop"

command -v update-desktop-database >/dev/null && update-desktop-database "$apps" || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t "${icons%/scalable/apps}" 2>/dev/null || true

for f in "$bin/tailtray" "$icons/tailtray.svg" "$apps/tailtray.desktop"; do
    [ -f "$f" ] || { echo "missing: $f" >&2; exit 1; }
done
echo "installed: $bin/tailtray, $icons/tailtray.svg, $apps/tailtray.desktop"
