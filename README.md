<div align="center">

<img src="data/redragon-kb.svg" width="120" alt="Redragon Keyboard" />

# Redragon Keyboard for Linux

[![Redragon K530 Pro](https://img.shields.io/badge/K530_Pro-tested-e5383b?style=for-the-badge&labelColor=101418)](docs/k530pro.md)
[![Linux](https://img.shields.io/badge/Linux-any_desktop-e5383b?logo=linux&logoColor=white&style=for-the-badge&labelColor=101418)](docs/install.md)
[![Version](https://img.shields.io/badge/Version-1.0.0-e5383b?style=for-the-badge&labelColor=101418)](https://github.com/COCONAT10MEN/Redragon-keyboard-linux-app/releases/latest)
[![Fork of Syozik's app](https://img.shields.io/badge/Fork_of-Syozik's_app-e5383b?style=for-the-badge&labelColor=101418)](https://github.com/Syozik/Redragon-keyboard-linux-app)

</div>

> [!NOTE]
> **✅ Tested and working on a Redragon K530 Pro** (sticker `K530-YL&WT&GY-RGB-PRO`), on
> CachyOS with KDE Plasma (Wayland).

> [!IMPORTANT]
> **This is a fork of [Syozik/Redragon-keyboard-linux-app](https://github.com/Syozik/Redragon-keyboard-linux-app).**
> All credit for the original app goes to its creator, **[Syozik](https://github.com/Syozik)**:
> the interface, lighting for the K617 family, the software remap and macro service and
> everything else this fork is built on. This fork only adds to that work: full support for
> the **K530 Pro**, profiles, and a double-click installer. The K530 Pro uses a different
> protocol from the keyboards the original supports, so it couldn't talk to it. The protocol
> was worked out from the official Windows app, and the goal was that **everything the Windows
> app can do with this exact keyboard works here too**, as far as we could get it.

Your Redragon keyboard's settings app, for Linux. Lighting, per-key colours, remapped keys,
macros and profiles, with no Windows needed. Settings are saved in the keyboard itself, so
they keep working on other computers and over the 2.4 GHz dongle.

## What it does

- **Lighting.** All 19 effects, your own colour or random colours, speed and brightness.
- **Per-key colours.** Paint any key any colour, drag a box to paint many at once.
- **Keys, saved in the keyboard.** Make any key send another key, a combo like Ctrl+C, a
  media key (play, volume, mute…), a macro, or nothing at all. It's stored in the keyboard,
  so it works over the dongle and on other computers with nothing installed.
- **Macros.** Type them as steps or record them, then put up to 10 on keys, repeated a
  number of times or for as long as you hold the key.
- **Profiles.** A whole setup (lighting, colours, keys, macros) under one name. Switch from
  the top of the window. Changes save into the current profile by themselves. Import and
  export them to back up or share.
- **Software remapping too.** A second layer on a hold key and remaps for any keyboard,
  done by a small background service (from the original app).
- **Command line.** Everything above works from a terminal as well, for scripts and shortcuts.

## K530 Pro: Windows app vs this app

| Official Windows app (K530RGB Pro v1.3) | This app |
|---|---|
| 19 lighting effects, colour, random colour, speed, brightness | ✅ All of them |
| Per-key custom colours | ✅ |
| Remap keys: other keys, combos, media keys, disable a key | ✅ Saved in the keyboard |
| Macros saved in the keyboard (repeat N times / while held) | ✅ Up to 10 macro keys, 64 key events each |
| Profiles | ✅ Plus import / export |
| Restore defaults | ✅ |
| Change settings over the 2.4 GHz dongle | ❌ The Windows app can't either. Plug in the cable to change settings; they stay on the keyboard and work over the dongle |
| Firmware update | ❌ Left out on purpose, it's too easy to brick a keyboard |
| Bluetooth | ❌ |

## Install

Grab the zip from the [latest release](https://github.com/COCONAT10MEN/Redragon-keyboard-linux-app/releases/latest),
unzip it and double-click **Install**. It asks before doing anything, installs what it needs
from your distro (Arch/CachyOS, Debian/Ubuntu, Fedora or openSUSE) with one password prompt,
and puts **Redragon Keyboard** in your app menu. Plug the keyboard in with its USB cable to
change settings.

> [!TIP]
> If double-clicking opens Install as text (GNOME does this), right-click it and pick
> **Allow Launching**, or open a terminal in the folder and run `./install.sh`.

From a clone instead:

```bash
git clone https://github.com/COCONAT10MEN/Redragon-keyboard-linux-app
cd Redragon-keyboard-linux-app
./install.sh
```

Updating is the same: install the new version over the old one. Your settings and profiles
stay. More in [Installing](docs/install.md).

## Uninstall

Right-click **Redragon Keyboard** in your app menu and pick **Uninstall Redragon Keyboard**,
or double-click **Uninstall** in the release folder. It asks whether to keep your profiles.
Your keyboard keeps whatever is saved in it.

## Docs

[Using it](docs/usage.md) · [Command line](docs/cli.md) · [K530 Pro details](docs/k530pro.md) ·
[Installing](docs/install.md) · [Troubleshooting](docs/troubleshooting.md) ·
[Protocol notes](docs/K530PRO-PROTOCOL.md) · [Hardware tests](tests/hardware/README.md)

What's new in each version is in the [releases](https://github.com/COCONAT10MEN/Redragon-keyboard-linux-app/releases).

## Other Redragon keyboards

The original app supports lighting on the K614, K617, K618, K633, K641, K652 Pro, KS82-B
and similar boards (USB id `258a:0049`), and software remapping on any keyboard. That
support is unchanged here, but this fork was only tested on the K530 Pro.

## Credits

- [Syozik](https://github.com/Syozik): the [original app](https://github.com/Syozik/Redragon-keyboard-linux-app) this fork is built on
- [PyGObject](https://pygobject.gnome.org), [GTK 4](https://gtk.org) and [libadwaita](https://gnome.pages.gitlab.gnome.org/libadwaita/): the interface
- [python-evdev](https://github.com/gvalkov/python-evdev): software remapping and macros
- [COCONAT10MEN](https://github.com/COCONAT10MEN): K530 Pro support, profiles and the installer

## License

The original repository has no license, so Syozik's code remains theirs, shared here as a
GitHub fork with credit. Everything this fork adds is MIT (which parts is listed in
[LICENSE](LICENSE)): free for anyone to use, modify and redistribute. If you build on it,
please credit [COCONAT10MEN](https://github.com/COCONAT10MEN), and Syozik for the original app.
