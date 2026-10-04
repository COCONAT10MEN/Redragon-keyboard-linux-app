# redragon-kb

Linux replacement for the Redragon keyboard software, for Sinowealth-based boards
that show up as USB `258a:0049` "BY Tech Gaming Keyboard" (K614, K617, K618,
K530 Pro, K633, K641, K652 Pro, KS82-B, ...).

- **Lighting**: effect, colour, speed, brightness, and per-key colours. Written to
  the keyboard over its vendor HID protocol, so it persists without the app.
- **Remapping and macros**: done in software by a small user service that grabs
  the keyboard and re-emits keys through `uinput`. Works everywhere, including
  Wayland. Includes a hold-to-activate second layer.

## Install

    sudo ./install.sh --udev   # udev rule (access without root) + python-evdev + uinput
    ./install.sh               # launcher, desktop entry, systemd user service

Replug the keyboard after the first step.

## Use

    redragon-kb                         # GUI
    redragon-kb status
    redragon-kb effects
    redragon-kb set -e breathing -c ff0080 -s 3 -b 4
    redragon-kb set --random
    redragon-kb perkey                  # apply per-key profile saved from the GUI
    redragon-kb remap enable            # start remap/macro service now and at login
    redragon-kb restore --first         # put lighting back as it was before first use

Config lives in `~/.config/redragon-kb/`: `remap.json`, `perkey.json`, `layout.json`
(LED index overrides) and `backups/`.

## Safety

The board's report 5 is shared with the Sinowealth bootloader (erase, ISP jump).
Only allow-listed read and write requests are sent (`hidraw.py`). Lighting changes
always read, modify and write back the keyboard's own config, refuse to write if
the config doesn't look right, and save a backup first. OpenRGB disabled its
driver for this PID because it wrote canned pages; this app never does.

Hardware key remapping and macros aren't used, because their on-wire format for
this board family isn't publicly documented.
