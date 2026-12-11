# Shared by install.sh and uninstall.sh: dialogs that work on KDE, GNOME and
# other desktops, plain prompts when run from a terminal, and the root step.
# Callers set NAME and TITLE first.

if [ -t 0 ] || [ -z "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
    UI=tty
elif [[ "${XDG_CURRENT_DESKTOP:-}" == *KDE* ]] && command -v kdialog >/dev/null; then
    UI=kdialog
elif command -v zenity >/dev/null; then
    UI=zenity
elif command -v kdialog >/dev/null; then
    UI=kdialog
else
    UI=none
fi

notify() { # $1 = icon, $2 = title, $3 = text
    command -v notify-send >/dev/null && notify-send -a "$NAME" -i "$1" "$2" "$3" 2>/dev/null
    return 0
}

error() {
    case $UI in
        kdialog) kdialog --title "$TITLE" --error "$1" ;;
        zenity) zenity --error --no-markup --width=440 --title="$TITLE" --text="$1" ;;
        none) notify dialog-error "$TITLE" "$1" ;;
    esac
    printf '%s\n' "$1" >&2
    exit 1
}

info() {
    case $UI in
        kdialog) kdialog --title "$TITLE" --msgbox "$1" ;;
        zenity) zenity --info --no-markup --width=440 --title="$TITLE" --text="$1" ;;
        *) printf '%s\n' "$1" ;;
    esac
}

# Yes/no question. $1 = text, $2 = yes label, $3 = answer when nobody can be
# asked or Enter is pressed in a terminal (yes/no, default yes).
confirm() {
    local def=${3:-yes} a
    case $UI in
        kdialog) kdialog --title "$TITLE" --yes-label "$2" --no-label "Cancel" --yesno "$1" ;;
        zenity) zenity --question --no-markup --width=440 --title="$TITLE" --text="$1" \
                    --ok-label="$2" --cancel-label="Cancel" ;;
        tty)
            printf '%b\n' "$1"
            if [ "$def" = yes ]; then read -r -p "$2? [Y/n] " a; [[ ! "$a" =~ ^[Nn] ]]
            else read -r -p "$2? [y/N] " a; [[ "$a" =~ ^[Yy] ]]; fi ;;
        *) [ "$def" = yes ] ;;
    esac
}

# Run data/system-setup.sh as root: sudo in a terminal, else the desktop's
# password prompt (pkexec).
as_root() {
    if [ -t 0 ] && command -v sudo >/dev/null; then
        sudo bash "$@"
    elif command -v pkexec >/dev/null; then
        pkexec bash "$@"
    else
        return 126
    fi
}
