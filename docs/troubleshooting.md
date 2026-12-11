# Troubleshooting

**Double-clicking Install opens it in a text editor.**
GNOME doesn't run launchers from folders by default. Right-click it → **Allow Launching**,
or open a terminal in the folder and run `./install.sh`.

**"No keyboard found" or "permission denied".**
Plug the keyboard in with its USB cable (settings can't be changed over the dongle). If it was
just installed, unplug it and plug it back in once. Still nothing: run the installer again,
which puts back the keyboard access rule if it's missing.

**A key on the Keys tab shows "unknown".**
That key holds a macro the app didn't write (from the Windows app, for example). The keyboard
can't send macros back, so assign it again from the Macros tab.

**Software remaps don't do anything.**
Turn on **Remap service** on the Remap (software) tab, and check **Keyboards → Choose…**
includes your keyboard. `redragon-kb remap status` shows whether the service is running.

**The lighting looks different from what the app shows.**
The Fn shortcuts on the keyboard change the lighting without the app knowing. Click **Read
from keyboard** on the Lighting tab.

**Something else.**
Open an [issue](https://github.com/COCONAT10MEN/Redragon-keyboard-linux-app/issues) with what
happened and the output of `redragon-kb status` run in a terminal.
