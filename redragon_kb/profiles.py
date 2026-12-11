"""Profiles: complete keyboard setups saved by name and switched in one go.

A profile holds the lighting, per-key colours, on-board keymap + macros (boards
that have them) and the software remap/macro config. Profiles live in
~/.config/redragon-kb/profiles/<name>.json; the active one is remembered so
later changes in the app can be saved back into it (like the vendor app).
"""
import json
import os
import re
import subprocess
import threading

from . import k530pro, remap
from .hidraw import DeviceError
from .lighting import CONFIG_DIR

PROFILES_DIR = os.path.join(CONFIG_DIR, "profiles")
ACTIVE_PATH = os.path.join(PROFILES_DIR, ".active")
SERVICE = "redragon-kb-remap.service"
VERSION = 1
_lock = threading.RLock()  # one profile read/write at a time (GUI threads, autosave)


def _path(name):
    if not name or not re.fullmatch(r"[^/\\\0]{1,64}", name) or name.startswith("."):
        raise DeviceError(f"invalid profile name {name!r}")
    return os.path.join(PROFILES_DIR, name + ".json")


def list_profiles():
    try:
        return sorted((f[:-5] for f in os.listdir(PROFILES_DIR) if f.endswith(".json")), key=str.lower)
    except OSError:
        return []


def active():
    try:
        with open(ACTIVE_PATH) as f:
            name = f.read().strip()
        return name if name in list_profiles() else None
    except OSError:
        return None


def set_active(name):
    os.makedirs(PROFILES_DIR, exist_ok=True)
    with open(ACTIVE_PATH, "w") as f:
        f.write(name or "")


def load(name):
    with open(_path(name)) as f:
        return json.load(f)


def capture(drv):
    """Snapshot of the connected keyboard + app settings."""
    st = drv.read_state()
    data = {
        "version": VERSION,
        "keyboard": drv.id,
        "lighting": {k: st[k] for k in ("effect", "speed", "brightness", "random")},
        "perkey": {str(k): list(v) for k, v in drv.load_profile().items()},
        "remap": remap.load_config(),
    }
    data["lighting"]["colour"] = list(st["colour"]) if st["colour"] else None
    if drv.has_onboard_keymap:
        km = k530pro.read_keymap()
        record = k530pro.load_macro_record()
        macros = {}
        for slot in range(126):
            if k530pro.entry(km, slot)[0] == k530pro.T_MACRO:
                if slot not in record:
                    raise DeviceError("a key holds a macro this app did not write; assign it again "
                                      "in Keys (on-board) before saving a profile")
                blob, mode, count, name = record[slot]
                macros[str(slot)] = {"events": blob.hex(), "mode": mode, "count": count, "name": name}
        data["keymap"] = km.hex()
        data["macros"] = macros
    return data


def save(name, drv, data=None):
    _path(name)
    with _lock:
        return _save(name, drv, data)


def _save(name, drv, data):
    data = data or capture(drv)
    os.makedirs(PROFILES_DIR, exist_ok=True)
    tmp = _path(name) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, _path(name))
    return data


def apply(name, drv):
    """Write a profile to the keyboard and the app's settings, and make it active."""
    with _lock:
        _apply(name, drv)


def _apply(name, drv):
    data = load(name)
    if data.get("keyboard") != drv.id:
        raise DeviceError(f"profile '{name}' was made for a {data.get('keyboard')} keyboard, "
                          f"not this {drv.title}")
    colours = {int(k): tuple(v) for k, v in data.get("perkey", {}).items()}
    drv.save_profile(colours)
    if colours or drv.has_onboard_keymap:
        drv.apply_perkey(colours)  # stores the per-key colours (switches to per-key mode)
    li = data["lighting"]
    colour = tuple(li["colour"]) if li.get("colour") else None
    drv.apply(effect=li["effect"], colour=colour, random=bool(li["random"]),
              speed=li["speed"], brightness=li["brightness"])
    if drv.has_onboard_keymap and "keymap" in data:
        macros = {int(k): (bytes.fromhex(v["events"]), v["mode"], v["count"], v.get("name"))
                  for k, v in data.get("macros", {}).items()}
        k530pro.write_keys(bytes.fromhex(data["keymap"]), macros)
    if "remap" in data:
        remap.save_config(data["remap"])
        subprocess.run(["systemctl", "--user", "kill", "-s", "HUP", SERVICE], capture_output=True)
    set_active(name)


def delete(name):
    os.remove(_path(name))
    if active() is None:
        set_active("")


def rename(old, new):
    if new in list_profiles():
        raise DeviceError(f"a profile named '{new}' already exists")
    was_active = active() == old
    os.replace(_path(old), _path(new))
    if was_active:
        set_active(new)


def autosave(drv):
    """Store the current setup into the active profile (no-op without one)."""
    name = active()
    if name:
        save(name, drv)
    return name


def import_file(path):
    with open(path) as f:
        data = json.load(f)
    if not isinstance(data, dict) or "lighting" not in data or "keyboard" not in data:
        raise DeviceError("not a redragon-kb profile file")
    base = str(data.pop("name", "") or os.path.splitext(os.path.basename(path))[0])[:56].strip("./\\ ") or "Imported"
    name, n = base, 2
    while name in list_profiles():
        name, n = f"{base} {n}", n + 1
    os.makedirs(PROFILES_DIR, exist_ok=True)
    with open(_path(name), "w") as f:
        json.dump(data, f, indent=1)
    return name


def export_file(name, path):
    data = load(name)
    data["name"] = name
    with open(path, "w") as f:
        json.dump(data, f, indent=1)
