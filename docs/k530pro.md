# K530 Pro details

The K530 Pro has the same USB id (`258a:0049`) as the K617 family, but it speaks a different
protocol (firmware 17.13). The app recognises it by itself and shows its 60% layout and the
**Keys (on-board)** tab.

## Cable and dongle

Change settings with the USB cable plugged in. Everything is saved in the keyboard, so it all
keeps working over the 2.4 GHz dongle and on other computers. The dongle only carries typing,
not settings; the official Windows app can't configure through it either. Bluetooth isn't
supported.

## Limits (same as the keyboard's)

- Speed 0–4, brightness 0–5.
- Up to 10 keys can hold macros, with up to 64 key events each and at most 1.27 seconds
  between two events. A macro repeats 1–255 times, or for as long as the key is held.
- Fn can't be remapped: the keyboard uses it for its own shortcuts.
- The keyboard can't send its stored macros back to the computer. The app remembers what it
  wrote (`~/.config/redragon-kb/k530pro-macros.json`, and in each profile). A macro put on the
  keyboard by the Windows app shows as "unknown" until you assign it again.

## What was tested on the keyboard

Every effect, colour, random colour, speed and brightness; per-key colours; key, combo, media
and disabled keys; macros (typed into a text field); profiles switching back and forth with
lighting, keys, macros and software remaps; software remaps and macros; settings surviving an
unplug. The tests are in [`tests/hardware/`](../tests/hardware/README.md), and how the keyboard
talks to the computer is in [the protocol notes](K530PRO-PROTOCOL.md).
