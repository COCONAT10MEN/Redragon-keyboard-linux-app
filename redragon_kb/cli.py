"""Command-line interface."""
import argparse
import glob
import json
import os
import subprocess
import sys

from . import lighting, remap
from .hidraw import DeviceError

SERVICE = "redragon-kb-remap.service"


def parse_colour(s):
    s = s.lstrip("#")
    if len(s) != 6:
        raise argparse.ArgumentTypeError("colour must be RRGGBB")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def parse_effect(s):
    try:
        v = int(s, 0)
    except ValueError:
        names = {n.lower().replace(" ", "-"): k for k, n in lighting.EFFECTS.items()}
        if s.lower() not in names:
            raise argparse.ArgumentTypeError(f"unknown effect '{s}' (see 'effects')")
        v = names[s.lower()]
    return v


def cmd_status(a):
    with lighting.Keyboard() as kb:
        st = lighting.read_state(kb).as_dict()
    if a.json:
        print(json.dumps(st))
        return
    print(f"effect:     {st['effect_name']} (0x{st['effect']:02x})")
    print(f"speed:      {st['speed']}/4")
    print(f"brightness: {st['brightness']}/4")
    c = st["colour"]
    print("colour:     " + ("random" if st["random"] else "#%02x%02x%02x" % c if c else "-"))


def cmd_effects(a):
    for k, n in lighting.EFFECTS.items():
        if k != lighting.PERKEY_EFFECT:
            print(f"0x{k:02x}  {n.lower().replace(' ', '-')}")


def cmd_set(a):
    st = lighting.apply(effect=a.effect, colour=a.colour, random=a.random or None,
                        speed=a.speed, brightness=a.brightness)
    print("ok:", st.as_dict()["effect_name"])


def cmd_perkey(a):
    if a.file:
        with open(a.file) as f:
            colours = {int(k): tuple(v) for k, v in json.load(f).items()}
    else:
        colours = lighting.load_profile()
    if not colours:
        sys.exit("no per-key profile; create one in the GUI or pass --file")
    lighting.apply_perkey(colours)
    print(f"ok: {len(colours)} keys")


def cmd_restore(a):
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


def main(argv=None):
    p = argparse.ArgumentParser(prog="redragon-kb",
                                description="Configure Redragon/BY Tech 258a:0049 keyboards. "
                                            "Run without arguments for the GUI.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="show current lighting")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)
    sub.add_parser("effects", help="list lighting effects").set_defaults(fn=cmd_effects)
    s = sub.add_parser("set", help="change lighting (unspecified values are kept)")
    s.add_argument("-e", "--effect", type=parse_effect)
    s.add_argument("-c", "--colour", "--color", type=parse_colour, help="RRGGBB")
    s.add_argument("-r", "--random", action="store_true", help="random/multicolour")
    s.add_argument("-s", "--speed", type=int, choices=range(1, 5))
    s.add_argument("-b", "--brightness", type=int, choices=range(0, 5))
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
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except DeviceError as ex:
        sys.exit(f"error: {ex}")
