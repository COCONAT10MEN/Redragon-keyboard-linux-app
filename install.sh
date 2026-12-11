#!/usr/bin/env bash
# Installs redragon-kb for the current user.
#   ./install.sh          user install (launcher, desktop entry, systemd user service)
#   sudo ./install.sh --udev   system part: udev rule + python-evdev
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

if [[ "${1:-}" == "--udev" ]]; then
    [[ $EUID -eq 0 ]] || { echo "run with sudo"; exit 1; }
    install -Dm644 "$here/data/70-redragon-kb.rules" /etc/udev/rules.d/70-redragon-kb.rules
    pacman -S --needed --noconfirm python-evdev
    modprobe uinput
    echo uinput > /etc/modules-load.d/redragon-kb.conf
    udevadm control --reload-rules
    udevadm trigger --subsystem-match=hidraw --subsystem-match=misc --subsystem-match=input
    echo "udev rule installed. Log out/in (or replug the keyboard) if access is still denied."
    exit 0
fi

bin="$HOME/.local/bin"; apps="$HOME/.local/share/applications"; units="$HOME/.config/systemd/user"
mkdir -p "$bin" "$apps" "$units"
cat > "$bin/redragon-kb" <<SH
#!/bin/sh
PYTHONPATH="$here\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m redragon_kb "\$@"
SH
chmod +x "$bin/redragon-kb"
sed "s|@BIN@|$bin/redragon-kb|" "$here/data/redragon-kb.desktop" > "$apps/redragon-kb.desktop"
sed "s|@BIN@|$bin/redragon-kb|" "$here/data/redragon-kb-remap.service" > "$units/redragon-kb-remap.service"
systemctl --user daemon-reload
echo "Installed. Run 'redragon-kb' (GUI) or 'redragon-kb --help' (CLI)."
