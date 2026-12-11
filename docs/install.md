# Installing

## From the release (easiest)

1. Download `Redragon-Keyboard-<version>-unzip-me.zip` from the
   [latest release](https://github.com/COCONAT10MEN/Redragon-keyboard-linux-app/releases/latest).
2. Unzip it and open the folder.
3. Double-click **Install (double-click me)**. Your file manager may ask whether to run it;
   say yes. On GNOME, right-click it and pick **Allow Launching** first.

It says what it's going to do and asks first. Then:

- If anything is missing, it installs it with your package manager: Python GTK 4 and
  libadwaita bindings and python-evdev. Works with pacman (Arch, CachyOS, Manjaro), apt
  (Debian, Ubuntu, Mint, Pop!_OS), dnf (Fedora) and zypper (openSUSE).
- It adds a small udev rule so the app can talk to this keyboard without root. It only
  covers Redragon `258a:0049` keyboards (and the K530 Pro dongle), not other keyboards.
- Those two need your password, asked for once. If they're already done (when updating, for
  example), it doesn't ask.
- The app goes in `~/.local/share/redragon-kb`, with **Redragon Keyboard** in your app menu,
  the `redragon-kb` command in `~/.local/bin`, and the background service for software
  remaps (off until you turn it on).

Nothing else on your system is changed.

## From a terminal or a clone

```bash
git clone https://github.com/COCONAT10MEN/Redragon-keyboard-linux-app
cd Redragon-keyboard-linux-app
./install.sh
```

Don't use `sudo`: it asks for the password itself when it needs it. In a terminal it asks its
questions there instead of in windows.

## Updating

Install the new version the same way. It replaces the app and keeps your settings and
profiles. Installing an older version over a newer one asks first.

## Uninstalling

Right-click **Redragon Keyboard** in the app menu → **Uninstall Redragon Keyboard**, or
double-click **Uninstall** in the release folder, or run
`~/.local/share/redragon-kb/uninstall.sh`. It removes the app, the menu entry, the command,
the service and the udev rule (one password prompt), and asks whether to delete your profiles
and settings too (the default keeps them). Packages it installed stay, since other apps may
use them. Your keyboard keeps whatever is saved in it.

## Making a release

```bash
tools/make-release.sh   # builds dist/Redragon-Keyboard-<version>-unzip-me.zip from the committed files
```

The version comes from `redragon_kb/__init__.py`.
