# Using it

Open **Redragon Keyboard** from your app menu (or run `redragon-kb`). Plug the keyboard in
with its USB cable to change settings. The tabs along the top:

## Profile (top left)

The list at the top left is your profiles. Pick one and it's loaded onto the keyboard right
away: lighting, per-key colours, keys, macros and software remaps. While a profile is
picked, everything you apply is saved into it, so there's no save button to forget.

The **⋯** button next to it: **New profile from current settings**, **Rename**, **Delete**,
**Import** and **Export** (a `.json` file you can back up or give to someone). The first time
the app opens, it saves what's on the keyboard as **Default**.

## Lighting

Pick an effect, a colour (or **Random / multicolour**), speed and brightness, then
**Apply**. **Read from keyboard** shows what the keyboard is set to right now, including
changes made with the Fn keys. **Restore first backup** puts the lighting back the way it was
before you first used the app.

## Per-key

Click a key, or drag a box over several (hold Ctrl or Shift to add more), pick a colour and
**Paint**. **Clear** removes the colour from the selected keys. **Apply to keyboard** saves the
colours in the keyboard and switches it to per-key mode.

## Keys (on-board) (K530 Pro)

Click a key and choose what it does:

- **Key / combo…**: press the key or combo it should send, like Esc or Ctrl+C.
- **Media…**: play/pause, next, previous, volume, mute and more.
- **Macro…**: one of your macros from the Macros tab, repeated a number of times or for as
  long as the key is held.
- **Disable**: the key does nothing.
- **Default**: back to what's printed on it.

Coloured keys are changed ones; the caption says what they send. Nothing reaches the keyboard
until **Apply to keyboard**. **Reset all to default** clears every change (then Apply). Fn
stays as it is, since the keyboard needs it for its own shortcuts.

## Remap (software)

Remaps done by a small background program instead of the keyboard, for things the keyboard
can't store: a second layer while you hold a key of your choice, and remaps on any keyboard,
not just this one. Turn on **Remap service** to use them; it starts with your session.

## Macros

Your macros, one step per line:

```
text Hello world      types text (US layout)
tap KEY_ENTER         presses and releases a key
down KEY_LEFTCTRL     holds a key
up KEY_LEFTCTRL       releases it
delay 100             waits (milliseconds)
```

**Record keys** writes the steps for you while you type. Use them on the Keys (on-board) tab
(saved in the keyboard) or the Remap (software) tab.
