# Redragon kb app

Linux replacement for the Redragon keyboard software, for boards K614, K617, K618,
K530 Pro, K633, K641, K652 Pro, KS82-B, ... .

Features:
- **Lighting**: effect, colour, speed, brightness, and per-key colours.
- **Remapping and macros**: done in software by a small user service that grabs
  the keyboard and re-emits keys through `uinput`. Works everywhere, including
  Wayland, and with **any keyboard** (pick which ones in the Remap tab or with
  `redragon-kb remap devices` / `remap use N`). Includes a hold-to-activate
  second layer. Keyboards are picked up when plugged in.

## Install

    sudo ./install.sh --udev   # udev rule (access without root) + python-evdev + uinput
    ./install.sh               # launcher, desktop entry, systemd user service

Replug the keyboard after the first step.

## Use

    redragon-kb                         # GUI
    # or
    redragon-kb status
    redragon-kb effects
    redragon-kb set -e breathing -c ff0080 -s 3 -b 4
    redragon-kb set --random
    redragon-kb perkey                  # apply per-key profile saved from the GUI
    redragon-kb remap devices           # list keyboards, * = remapped
    redragon-kb remap use 1 2           # remap keyboards 1 and 2
    redragon-kb remap enable            # start remap/macro service now and at login
    redragon-kb restore --first         # put lighting back as it was before first use

Config is saved in `~/.config/redragon-kb/`: `remap.json`, `perkey.json`, `layout.json`
(LED index overrides) and `backups/`.
