#!/usr/bin/env bash
# Removes Redragon Keyboard. Double-click "Uninstall" in the release folder,
# pick "Uninstall Redragon Keyboard" from the app's right-click menu, or run
# ./uninstall.sh. Lighting, keys and macros stored in the keyboard stay there.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")" || exit 1
HERE=$PWD

NAME="Redragon Keyboard"
TITLE="Uninstall $NAME"
APP_ID=io.github.redragon_kb
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
CONFIG=${XDG_CONFIG_HOME:-$HOME/.config}
DEST="$DATA/redragon-kb"
BIN="$HOME/.local/bin"
UNITS="$CONFIG/systemd/user"
SERVICE=redragon-kb-remap.service
RULE=/etc/udev/rules.d/70-redragon-kb.rules
SETTINGS="$CONFIG/redragon-kb"

for d in "$HERE/data" "$HERE/app/data" "$DEST/data"; do
    [ -f "$d/ui.sh" ] && { DATADIR=$d; break; }
done
[ -n "${DATADIR:-}" ] || { echo "Can't find the app's files next to this script." >&2; exit 1; }
. "$DATADIR/ui.sh"
[ "$(id -u)" != 0 ] || error "Run the uninstaller as yourself, not with sudo. It asks for your password when it needs it."

if [ ! -e "$DEST" ] && [ ! -e "$BIN/redragon-kb" ] && [ ! -e "$RULE" ]; then
    info "$NAME isn't installed."
    exit 0
fi
confirm "$(printf '%s\n\n%s' "Uninstall $NAME?" "Your keyboard keeps the lighting, keys and macros stored in it.")" "Uninstall" || exit 0
DELETE_SETTINGS=""
if [ -d "$SETTINGS" ] && confirm "$(printf '%s\n\n%s' "Also delete your profiles and settings?" "Keep them if you might install it again.")" "Delete them" no; then
    DELETE_SETTINGS=1
fi

# System part first, while the helper script still exists.
if [ -e "$RULE" ]; then
    helper=$(mktemp) && cp "$DATADIR/system-setup.sh" "$helper"
    as_root "$helper" remove
    rc=$?
    rm -f "$helper"
    [ $rc = 0 ] || error "The password prompt was cancelled, so nothing was removed."
fi

trap '' TERM HUP INT
if command -v systemctl >/dev/null; then
    systemctl --user disable --now "$SERVICE" >/dev/null 2>&1
    rm -f "$UNITS/$SERVICE"
    systemctl --user daemon-reload 2>/dev/null
fi
pkill -f '^python3 -m redragon_kb' 2>/dev/null
rm -f "$BIN/redragon-kb" "$DATA/applications/$APP_ID.desktop" "$DATA/applications/redragon-kb.desktop" \
    "$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"
rm -rf "$DEST"
[ -n "$DELETE_SETTINGS" ] && rm -rf "$SETTINGS"
command -v update-desktop-database >/dev/null && update-desktop-database -q "$DATA/applications" 2>/dev/null

if [ -n "$DELETE_SETTINGS" ]; then kept="Your profiles and settings were deleted too."
elif [ -d "$SETTINGS" ]; then kept="Your profiles and settings are kept in $SETTINGS."
else kept=""; fi
notify edit-delete "$NAME was uninstalled" "$kept"
printf '%s was uninstalled. %s\n' "$NAME" "$kept"
[ "$UI" = tty ] || [ "$UI" = none ] || info "$(printf '%s\n\n%s' "$NAME was uninstalled." "$kept")"
exit 0
