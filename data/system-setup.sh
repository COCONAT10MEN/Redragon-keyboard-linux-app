#!/usr/bin/env bash
# The part of installing that needs root. install.sh / uninstall.sh run it
# through pkexec (or sudo), after asking you.
#   system-setup.sh install RULES_FILE PACKAGE_MANAGER [PACKAGE...]
#   system-setup.sh remove
set -u
RULE=/etc/udev/rules.d/70-redragon-kb.rules
MODULES=/etc/modules-load.d/redragon-kb.conf

reload() {
    udevadm control --reload-rules
    udevadm trigger --subsystem-match=hidraw --subsystem-match=misc --subsystem-match=input
}

case "${1:-}" in
install)
    rules=$2 pm=$3
    shift 3
    [ -f "$rules" ] || exit 2
    if [ $# -gt 0 ]; then
        case $pm in
            pacman) pacman -S --needed --noconfirm "$@" ;;
            apt-get) apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y "$@" ;;
            dnf) dnf install -y "$@" ;;
            zypper) zypper --non-interactive install "$@" ;;
            *) exit 3 ;;
        esac || exit 4
    fi
    install -Dm644 "$rules" "$RULE" || exit 5
    echo uinput >"$MODULES"
    modprobe uinput 2>/dev/null
    reload
    ;;
remove)
    rm -f "$RULE" "$MODULES"
    reload
    ;;
*)
    exit 64
    ;;
esac
