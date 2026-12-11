# Command line

Everything in the app also works from a terminal with `redragon-kb`:

```bash
redragon-kb status                         # what the keyboard is set to
redragon-kb effects                        # list the lighting effects
redragon-kb set -e breathing -c ff0080 -s 3 -b 4
redragon-kb set --random                   # random colours
redragon-kb perkey                         # apply the per-key colours saved in the app
redragon-kb restore --first                # lighting back to before you first used the app

redragon-kb profile list                   # * = the current profile
redragon-kb profile load Gaming            # load a profile onto the keyboard
redragon-kb profile save Gaming            # save the current setup as a profile
redragon-kb profile rename Gaming FPS
redragon-kb profile delete FPS
redragon-kb profile export Gaming ~/gaming.json
redragon-kb profile import ~/gaming.json

redragon-kb remap devices                  # keyboards, * = remapped in software
redragon-kb remap use 1 2                  # remap keyboards 1 and 2
redragon-kb remap enable                   # start the remap service now and at login
redragon-kb remap disable
```

On the K530 Pro, speed goes 0–4 and brightness 0–5. `set` and `perkey` also save into the
current profile.

Settings live in `~/.config/redragon-kb/`: `profiles/`, `remap.json`, the per-key colours,
`k530pro-macros.json` (the macros written to the keyboard) and `backups/` (the lighting before
every change).
