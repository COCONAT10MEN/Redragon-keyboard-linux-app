# Redragon kb app — K530 Pro edition

> **This is a fork of [Syozik/Redragon-keyboard-linux-app](https://github.com/Syozik/Redragon-keyboard-linux-app).**
> All credit for the original app goes to its creator, **[Syozik](https://github.com/Syozik)**:
> the GTK interface, lighting control for the K617 family, the software remap
> and macro service, the installer and everything else this fork is built on.
> This fork only adds to that work.
>
> **What this fork adds:** full support for the **Redragon K530 Pro**
> (sticker `K530-YL&WT&GY-RGB-PRO`, firmware 17.13), plus profiles. The K530
> Pro shares its USB id with the K617 family but speaks a different protocol,
> so the original app could not talk to it. The protocol was worked out from
> USB captures of the official Windows app, and the goal was simple: **everything
> the official Windows app can do with this exact keyboard should work in this
> Linux app**, as far as we could get it. Every feature below was tested on a
> real K530 Pro.

## K530 Pro: Windows app vs this app

| Official Windows app (K530RGB Pro v1.3) | This app on Linux |
|---|---|
| 19 lighting effects, colour, random colour, speed, brightness | ✅ All of them |
| Per-key custom colours | ✅ |
| Remap keys: other keys, key combos, media keys, disable a key | ✅ Stored in the keyboard (Keys tab) |
| Macros stored in the keyboard (repeat N times / while held) | ✅ Up to 10 macro keys, 64 key events each |
| Profiles | ✅ Lighting, per-key colours, keys, macros and software remaps in one profile, switched from the top of the window. Import / export too |
| Restore defaults | ✅ "Reset all to default" for keys, "Restore first backup" for lighting |
| Configure over the 2.4 GHz dongle | ❌ The Windows app can't either. Plug in the cable to change settings; they stay on the keyboard and work over the dongle |
| Firmware update | ❌ Not attempted, on purpose (too easy to brick the keyboard) |
| Bluetooth | ❌ Not supported |

On top of that, the original app's software remapping and macros (with a
second layer) also work on the K530 Pro, and on any other keyboard.

Tested on: Redragon K530 Pro over USB, CachyOS Linux, KDE Plasma (Wayland).

---

The original README continues below, with this fork's K530 Pro notes added.

Linux replacement for the Redragon keyboard software, for boards K614, K617, K618,
K530 Pro, K633, K641, K652 Pro, KS82-B, ... .

Features:
- **Lighting**: effect, colour, speed, brightness, and per-key colours.
- **Remapping and macros**: done in software by a small user service that grabs
  the keyboard and re-emits keys through `uinput`. Works everywhere, including
  Wayland, and with **any keyboard** (pick which ones in the Remap tab or with
  `redragon-kb remap devices` / `remap use N`). Includes a hold-to-activate
  second layer. Keyboards are picked up when plugged in.

### Redragon K530 Pro

The K530 Pro shares the `258a:0049` id but uses a different protocol (firmware
17.13); the app detects it from the report descriptor and switches automatically.
Configure it over the USB cable; settings are stored on the keyboard, so they
also apply over the 2.4 GHz dongle (the vendor app can't configure through the
dongle either).

- **Lighting**: 19 effects plus per-key mode, colour / random colour, speed 0-4, brightness 0-5.
- **Per-key**: "Per-key custom" mode, one colour per key.
- **Keys (on-board)**: remaps stored in the keyboard (key or key+modifiers,
  media keys, disable, macros), so they work wirelessly and on other computers
  with no service running. Macros are written in the Macros tab and assigned
  here: up to 10 macro keys, 64 key events each, at most 1.27 s between events,
  repeat 1-255 times or while held. The keyboard can't report its stored macros
  back, so the app remembers what it wrote in `k530pro-macros.json`.

Protocol notes: [`docs/K530PRO-PROTOCOL.md`](docs/K530PRO-PROTOCOL.md). Capture decoder: `tools/usbpcap_hid.py`.
Hardware tests: [`tests/hardware/`](tests/hardware/README.md).

### Profiles

A profile is a whole setup: lighting, per-key colours, on-board keys and macros
(K530 Pro), and the software remap and macros. Pick one in the list at the top
left of the window and it's written to the keyboard. While a profile is
selected, everything you apply is saved into it automatically. The ⋯ menu next
to it creates, renames, deletes, imports and exports profiles. The first time
the app starts, it saves the keyboard's current setup as "Default".

## Install

    git clone https://github.com/COCONAT10MEN/Redragon-keyboard-linux-app
    cd Redragon-keyboard-linux-app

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
    redragon-kb profile list            # * = active profile
    redragon-kb profile load Gaming     # write a profile to the keyboard
    redragon-kb profile save Gaming     # save the current setup as a profile
    redragon-kb profile rename|delete|export|import ...

Config is saved in `~/.config/redragon-kb/`: `remap.json`, `perkey.json`, `layout.json`
(LED index overrides), `profiles/` and `backups/`.

## Credits and license

- **Original app:** [Syozik/Redragon-keyboard-linux-app](https://github.com/Syozik/Redragon-keyboard-linux-app)
  by [Syozik](https://github.com/Syozik). The original repository has no
  license file, so its code remains its author's. It is shared here as a
  GitHub fork, with credit.
- **K530 Pro support and profiles:** [COCONAT10MEN](https://github.com/COCONAT10MEN).
  These additions (the new files and the changes to the original files, see
  [LICENSE](LICENSE)) are under the MIT license: free to use, change and
  redistribute. If you build on them, please credit COCONAT10MEN, and
  Syozik for the original app.

