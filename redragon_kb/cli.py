"""Command-line interface."""
import argparse
import glob
import json
import os
import subprocess
import sys

from . import drivers, k530pro, lighting, profiles, remap
from .hidraw import DeviceError

SERVICE = "redragon-kb-remap.service"


def parse_colour(s):
    s = s.lstrip("#")
    if len(s) != 6:
        raise argparse.ArgumentTypeError("colour must be RRGGBB")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def resolve_effect(drv, s):
    try:
        return int(s, 0)
    except ValueError:
        names = {n.lower().replace(" ", "-"): k for k, n in drv.effects()}
        if s.lower() not in names:
            sys.exit(f"error: unknown effect '{s}' (see 'effects')")
        return names[s.lower()]


def cmd_status(a):
    drv = drivers.current()
    st = drv.read_state()
    if a.json:
        print(json.dumps({k: v for k, v in st.items() if k != "raw"}))
        return
    print(f"keyboard:   {drv.title}")
    print(f"effect:     {st['effect_name']} (0x{st['effect']:02x})")
    print(f"speed:      {st['speed']}/{drv.speed_range[1]}")
    print(f"brightness: {st['brightness']}/{drv.brightness_range[1]}")
    c = st["colour"]
    print("colour:     " + ("random" if st["random"] else "#%02x%02x%02x" % c if c else "-"))


def cmd_effects(a):
    for k, n in drivers.current().effects():
        print(f"0x{k:02x}  {n.lower().replace(' ', '-')}")


def cmd_set(a):
    drv = drivers.current()
    eff = None if a.effect is None else resolve_effect(drv, a.effect)
    lo, hi = drv.speed_range
    if a.speed is not None and not lo <= a.speed <= hi:
        sys.exit(f"error: speed must be {lo}-{hi} on this keyboard")
    lo, hi = drv.brightness_range
    if a.brightness is not None and not lo <= a.brightness <= hi:
        sys.exit(f"error: brightness must be {lo}-{hi} on this keyboard")
    drv.apply(effect=eff, colour=a.colour, random=a.random or None,
              speed=a.speed, brightness=a.brightness)
    profiles.autosave(drv)
    print("ok:", drv.read_state()["effect_name"])


def cmd_perkey(a):
    drv = drivers.current()
    if a.file:
        with open(a.file) as f:
            colours = {int(k): tuple(v) for k, v in json.load(f).items()}
    else:
        colours = drv.load_profile()
    if not colours:
        sys.exit("no per-key profile; create one in the GUI or pass --file")
    drv.apply_perkey(colours)
    profiles.autosave(drv)
    print(f"ok: {len(colours)} keys")


def cmd_restore(a):
    if drivers.current().id == "k530pro":
        files = sorted(glob.glob(os.path.join(lighting.BACKUP_DIR, "*-k530pro-lighting.bin")))
        path = a.config or (files[0] if a.first else files[-1] if files else None)
        if not path:
            sys.exit("no backups found")
        k530pro.restore_lighting(path)
        print("restored", path)
        return
    files = sorted(glob.glob(os.path.join(lighting.BACKUP_DIR, "*-config.bin")))
    cfg = a.config or (files[0] if a.first else files[-1] if files else None)
    if not cfg:
        sys.exit("no backups found")
    col = cfg.replace("-config.bin", "-colours.bin")
    lighting.restore(cfg, col if os.path.exists(col) else None)
    print("restored", cfg)


def cmd_remap(a):
    if a.action == "run":
        remap.run_daemon()
    elif a.action in ("enable", "disable", "start", "stop", "restart", "status"):
        args = {"enable": ["enable", "--now"], "disable": ["disable", "--now"]}.get(a.action, [a.action])
        return subprocess.call(["systemctl", "--user", *args, SERVICE])
    elif a.action == "reload":
        return subprocess.call(["systemctl", "--user", "kill", "-s", "HUP", SERVICE])
    elif a.action == "show":
        print(json.dumps(remap.load_config(), indent=2))
    elif a.action == "path":
        print(remap.REMAP_PATH)
    elif a.action == "devices":
        cfg = remap.load_config()
        for i, kb in enumerate(remap.list_keyboards(), 1):
            mark = "*" if any(remap.device_matches(kb, s) for s in cfg.get("devices") or []) else " "
            print(f"{mark} {i}. {kb['name']}  ({kb['vendor']:04x}:{kb['product']:04x})")
        print("\n* = remapped.  Change with: redragon-kb remap use N [N ...]")
    elif a.action == "use":
        kbs = remap.list_keyboards()
        try:
            chosen = [kbs[int(n) - 1] for n in a.args]
        except (ValueError, IndexError):
            sys.exit("give keyboard numbers from 'redragon-kb remap devices'")
        cfg = remap.load_config()
        cfg["devices"] = [{"vendor": k["vendor"], "product": k["product"], "name": k["name"]} for k in chosen]
        remap.save_config(cfg)
        subprocess.call(["systemctl", "--user", "kill", "-s", "HUP", SERVICE], stderr=subprocess.DEVNULL)
        print("remapping:", ", ".join(k["name"] for k in chosen) or "nothing")


def cmd_profile(a):
    need = {"save": 1, "load": 1, "delete": 1, "rename": 2, "export": 2, "import": 1}.get(a.action, 0)
    if len(a.args) != need:
        sys.exit(f"usage: redragon-kb profile {a.action}" + "".join(" NAME" if i == 0 else " NEW/FILE" for i in range(need)))
    if a.action == "list":
        act = profiles.active()
        for n in profiles.list_profiles():
            print(("* " if n == act else "  ") + n)
        if not profiles.list_profiles():
            print("no profiles yet (create one with: redragon-kb profile save NAME)")
        return
    if a.action == "save":
        profiles.save(a.args[0], drivers.current())
        profiles.set_active(a.args[0])
    elif a.action == "load":
        if a.args[0] not in profiles.list_profiles():
            sys.exit(f"error: no profile named '{a.args[0]}'")
        profiles.apply(a.args[0], drivers.current())
    elif a.action == "delete":
        if a.args[0] not in profiles.list_profiles():
            sys.exit(f"error: no profile named '{a.args[0]}'")
        profiles.delete(a.args[0])
    elif a.action == "rename":
        profiles.rename(*a.args)
    elif a.action == "export":
        profiles.export_file(*a.args)
    elif a.action == "import":
        print("imported as", profiles.import_file(a.args[0]))
        return
    print("ok")


def main(argv=None):
    p = argparse.ArgumentParser(prog="redragon-kb",
                                description="Configure Redragon/BY Tech 258a:0049 keyboards (K617 family, K530 Pro). "
                                            "Run without arguments for the GUI.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="show current lighting")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)
    sub.add_parser("effects", help="list lighting effects").set_defaults(fn=cmd_effects)
    s = sub.add_parser("set", help="change lighting (unspecified values are kept)")
    s.add_argument("-e", "--effect", help="name or number from 'effects'")
    s.add_argument("-c", "--colour", "--color", type=parse_colour, help="RRGGBB")
    s.add_argument("-r", "--random", action="store_true", help="random/multicolour")
    s.add_argument("-s", "--speed", type=int, help="1-4 (K530 Pro: 0-4)")
    s.add_argument("-b", "--brightness", type=int, help="0-4 (K530 Pro: 0-5)")
    s.set_defaults(fn=cmd_set)
    s = sub.add_parser("perkey", help="apply the saved per-key colour profile")
    s.add_argument("--file", help="JSON {led_index: [r,g,b]}")
    s.set_defaults(fn=cmd_perkey)
    s = sub.add_parser("restore", help="write back a lighting backup (default: latest)")
    s.add_argument("config", nargs="?", help="path to a *-config.bin backup")
    s.add_argument("--first", action="store_true", help="oldest backup (factory state when first used)")
    s.set_defaults(fn=cmd_restore)
    s = sub.add_parser("remap", help="software remap/macro service")
    s.add_argument("action", choices=["run", "enable", "disable", "start", "stop", "restart",
                                      "reload", "status", "show", "path", "devices", "use"])
    s.add_argument("args", nargs="*", help="keyboard numbers for 'use'")
    s.set_defaults(fn=cmd_remap)
    s = sub.add_parser("profile", help="saved setups: lighting, per-key colours, on-board keys/macros, software remap")
    s.add_argument("action", choices=["list", "save", "load", "delete", "rename", "export", "import"])
    s.add_argument("args", nargs="*", help="profile name (rename: OLD NEW, export: NAME FILE, import: FILE)")
    s.set_defaults(fn=cmd_profile)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except DeviceError as ex:
        sys.exit(f"error: {ex}")
