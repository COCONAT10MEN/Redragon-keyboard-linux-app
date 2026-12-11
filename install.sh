#!/usr/bin/env bash
# Installs Redragon Keyboard for you (no sudo needed: it asks for your password
# itself, only if something system-wide is missing).
# Double-click "Install" in the unzipped release folder, or run ./install.sh.
# Also works from a git clone. Your settings and profiles are kept on update.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")" || exit 1
HERE=$PWD
if [ -d "$HERE/app/redragon_kb" ]; then SRC="$HERE/app"; else SRC="$HERE"; fi

NAME="Redragon Keyboard"
TITLE="Install $NAME"
APP_ID=io.github.redragon_kb
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
CONFIG=${XDG_CONFIG_HOME:-$HOME/.config}
DEST="$DATA/redragon-kb"
BIN="$HOME/.local/bin"
UNITS="$CONFIG/systemd/user"
SERVICE=redragon-kb-remap.service
RULE=/etc/udev/rules.d/70-redragon-kb.rules
MODULES=/etc/modules-load.d/redragon-kb.conf

[ -f "$SRC/data/ui.sh" ] || { echo "The app files are missing. Download the zip again and unzip the whole thing." >&2; exit 1; }
. "$SRC/data/ui.sh"

[ "$(id -u)" != 0 ] || error "Run the installer as yourself, not with sudo. It asks for your password when it needs it."
[ -f "$SRC/redragon_kb/__init__.py" ] || error "The app files are missing. Download the zip again and unzip the whole thing."
command -v python3 >/dev/null || error "$NAME needs python3. Install it and try again."

version_of() { sed -n 's/^__version__ = "\(.*\)"/\1/p' "$1/redragon_kb/__init__.py" 2>/dev/null; }
VERSION=$(version_of "$SRC")
OLD=$(version_of "$DEST")

# --- What's missing on this system?
MISSING=$(python3 -I - <<'PY' 2>/dev/null
out = []
try:
    import gi
except Exception:
    print("gi gtk adw cairo evdev"); raise SystemExit
for key, ver, mod in (("gtk", "4.0", "Gtk"), ("adw", "1", "Adw")):
    try:
        gi.require_version(mod, ver)
    except Exception:
        out.append(key)
try:
    gi.require_foreign("cairo")
except Exception:
    out.append("cairo")
try:
    import evdev  # noqa: F401
except Exception:
    out.append("evdev")
print(" ".join(out))
PY
)
PM=""
for p in pacman apt-get dnf zypper; do command -v $p >/dev/null && { PM=$p; break; }; done
PACKAGES=()
for m in $MISSING; do
    case $PM:$m in
        pacman:gi) PACKAGES+=(python-gobject) ;;      pacman:gtk) PACKAGES+=(gtk4) ;;
        pacman:adw) PACKAGES+=(libadwaita) ;;         pacman:cairo) PACKAGES+=(python-cairo) ;;
        pacman:evdev) PACKAGES+=(python-evdev) ;;
        apt-get:gi) PACKAGES+=(python3-gi) ;;         apt-get:gtk) PACKAGES+=(gir1.2-gtk-4.0) ;;
        apt-get:adw) PACKAGES+=(gir1.2-adw-1) ;;      apt-get:cairo) PACKAGES+=(python3-gi-cairo) ;;
        apt-get:evdev) PACKAGES+=(python3-evdev) ;;
        dnf:gi) PACKAGES+=(python3-gobject) ;;        dnf:gtk) PACKAGES+=(gtk4) ;;
        dnf:adw) PACKAGES+=(libadwaita) ;;            dnf:cairo) PACKAGES+=(python3-cairo) ;;
        dnf:evdev) PACKAGES+=(python3-evdev) ;;
        zypper:gi) PACKAGES+=(python3-gobject) ;;     zypper:gtk) PACKAGES+=(typelib-1_0-Gtk-4_0) ;;
        zypper:adw) PACKAGES+=(typelib-1_0-Adw-1) ;;  zypper:cairo) PACKAGES+=(python3-gobject-cairo) ;;
        zypper:evdev) PACKAGES+=(python3-evdev) ;;
    esac
done
if [ -n "$MISSING" ] && [ ${#PACKAGES[@]} -eq 0 ]; then
    error "$NAME needs Python GTK 4 and libadwaita bindings and python-evdev, but this installer doesn't know your distro's package manager. Install those (they're missing: $MISSING) and run it again."
fi
NEED_ROOT=""
if [ ${#PACKAGES[@]} -gt 0 ] || ! cmp -s "$SRC/data/70-redragon-kb.rules" "$RULE" || [ ! -f "$MODULES" ]; then
    NEED_ROOT=1
fi

# --- Say what will happen, and ask.
newer() { [ -n "$1" ] && [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -n1)" = "$1" ]; }
if [ -z "$OLD" ]; then
    question="Install $NAME $VERSION?"
    label="Install"
elif [ "$OLD" = "$VERSION" ]; then
    question="You already have $NAME $VERSION. Install it again?\n\nYour settings and profiles stay."
    label="Reinstall"
elif newer "$OLD" "$VERSION"; then
    question="You've got $NAME $OLD, which is newer. Go back to $VERSION anyway?\n\nYour settings and profiles stay."
    label="Go back"
else
    question="Update $NAME from $OLD to $VERSION?\n\nYour settings and profiles stay."
    label="Update"
fi
if [ -n "$NEED_ROOT" ]; then
    what="let the app talk to your keyboard"
    [ ${#PACKAGES[@]} -gt 0 ] && what="install what it needs (${PACKAGES[*]}) and $what"
    question="$question\n\nIt will ask for your password once, to $what."
fi
confirm "$(printf "$question")" "$label" || exit 0

# --- System part (only if needed): packages + keyboard access rule.
if [ -n "$NEED_ROOT" ]; then
    as_root "$SRC/data/system-setup.sh" install "$SRC/data/70-redragon-kb.rules" "${PM:-none}" "${PACKAGES[@]}"
    case $? in
        0) ;;
        126|127) error "The password prompt was cancelled, so nothing was installed." ;;
        4) error "Installing ${PACKAGES[*]} failed, so nothing else was changed. Update your system and try again." ;;
        *) error "Setting up keyboard access failed, so $NAME wasn't installed." ;;
    esac
fi

# --- Copy the app next to its destination first, so a failure leaves the old one in place.
mkdir -p "$DATA" || error "Couldn't create $DATA."
TMP=$(mktemp -d "$DATA/.redragon-kb-install.XXXXXX") || error "Couldn't write to $DATA."
trap 'rm -rf "$TMP"' EXIT
mkdir "$TMP/new" &&
    cp -a "$SRC/redragon_kb" "$SRC/data" "$TMP/new/" &&
    cp -a "$HERE/uninstall.sh" "$TMP/new/" &&
    { cp -a "$SRC/LICENSE" "$SRC/README.md" "$TMP/new/" 2>/dev/null; true; } ||
    error "Couldn't copy the app files. Nothing changed."
find "$TMP/new" -name __pycache__ -prune -exec rm -rf {} +

# From here on, finish even if the session ends.
trap '' TERM HUP INT
rm -rf "$TMP/old"
[ -e "$DEST" ] && { mv "$DEST" "$TMP/old" || error "Couldn't move the old version aside. Nothing changed."; }
if ! mv "$TMP/new" "$DEST"; then
    [ -d "$TMP/old" ] && mv "$TMP/old" "$DEST"
    error "Couldn't put $NAME in place. Nothing changed."
fi
chmod +x "$DEST/uninstall.sh" "$DEST/data/system-setup.sh"

# Launcher, app menu entry, icon, background service for software remaps.
mkdir -p "$BIN" "$DATA/applications" "$DATA/icons/hicolor/scalable/apps" "$UNITS"
cat >"$BIN/redragon-kb" <<SH
#!/bin/sh
# $NAME launcher (made by its installer)
PYTHONPATH="$DEST\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m redragon_kb "\$@"
SH
chmod +x "$BIN/redragon-kb"
rm -f "$DATA/applications/redragon-kb.desktop"  # name used by older versions
sed -e "s|@BIN@|$BIN/redragon-kb|g" -e "s|@UNINSTALL@|$DEST/uninstall.sh|g" -e "s|@ICON@|$APP_ID|g" \
    "$DEST/data/redragon-kb.desktop" >"$DATA/applications/$APP_ID.desktop"
cp "$DEST/data/redragon-kb.svg" "$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"
sed "s|@BIN@|$BIN/redragon-kb|" "$DEST/data/redragon-kb-remap.service" >"$UNITS/$SERVICE"
command -v update-desktop-database >/dev/null && update-desktop-database -q "$DATA/applications" 2>/dev/null
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t "$DATA/icons/hicolor" 2>/dev/null
if command -v systemctl >/dev/null; then
    systemctl --user daemon-reload 2>/dev/null
    systemctl --user try-restart "$SERVICE" 2>/dev/null
fi

notify "$APP_ID" "$NAME $VERSION is installed" "Find it in your app menu."
printf '%s %s installed. Open it from your app menu or run: redragon-kb\n' "$NAME" "$VERSION"

# Offer to open it. It's started as its own user service: KDE ends every
# process of a double-clicked launcher when the launcher finishes.
if [ "$UI" != tty ] && [ "$UI" != none ] &&
    confirm "$(printf '%s\n\n%s' "$NAME $VERSION is installed. You'll find it in your app menu." "Open it now?")" "Open"; then
    systemd-run --user --collect --quiet "$BIN/redragon-kb" >/dev/null 2>&1 ||
        setsid -f "$BIN/redragon-kb" >/dev/null 2>&1
fi
exit 0
