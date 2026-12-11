# Hardware tests (K530 Pro)

These open the real app window, click through it with its own buttons and
dialogs, and then read the keyboard back to check that each change really
reached it. A K530 Pro must be plugged in over USB, and the app must not be
running.

    python3 -B tests/hardware/gui_test.py /tmp/rkb-shots      # every tab (34 checks)
    python3 -B tests/hardware/profile_test.py /tmp/rkb-shots  # profiles (23 checks)

They change the keyboard's lighting, keys and macros, and the files in
`~/.config/redragon-kb/`. `gui_test.py` puts the keymap back to factory
default at the end; neither restores your lighting. Save a profile first
(`redragon-kb profile save mine`) and load it afterwards.
`profile_test.py` expects no saved profiles when it starts, so move
`~/.config/redragon-kb/profiles/` aside before running it.
