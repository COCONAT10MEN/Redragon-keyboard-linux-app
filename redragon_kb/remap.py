"""Software key remapping and macros.

Grabs the keyboard's evdev nodes exclusively and re-emits events through a
uinput virtual device, applying remaps and macros from
~/.config/redragon-kb/remap.json:

{
  "devices": [{"vendor": 9610, "product": 73, "name": "BY Tech Gaming Keyboard"}],
  "layer_key": "KEY_CAPSLOCK",          # hold to activate layer 2 (optional)
  "layers": {
    "base":   {"KEY_CAPSLOCK": {"type": "key", "keys": ["KEY_ESC"]}},
    "layer2": {"KEY_H": {"type": "key", "keys": ["KEY_LEFT"]},
               "KEY_1": {"type": "macro", "name": "hello"},
               "KEY_F": {"type": "disabled"}}
  },
  "macros": {
    "hello": {"repeat": 1, "steps": [{"text": "hello"}, {"tap": "KEY_ENTER"},
                                     {"delay": 100}, {"down": "KEY_LEFTCTRL"},
                                     {"tap": "KEY_S"}, {"up": "KEY_LEFTCTRL"}]}
  }
}

"key" actions with several keys press them as a chord (e.g. Ctrl+C).
"devices" selects which keyboards are grabbed (any keyboard works).
"""
import json
import os
import signal
import struct
import sys
import threading
import time

from .lighting import CONFIG_DIR

REMAP_PATH = os.path.join(CONFIG_DIR, "remap.json")
DEFAULT_DEVICE = {"vendor": 0x258A, "product": 0x0049, "name": "BY Tech Gaming Keyboard"}
VIRTUAL_NAME = "redragon-kb virtual keyboard"

# US layout: character -> (key, shift)
_SHIFTED = {'~': '`', '!': '1', '@': '2', '#': '3', '$': '4', '%': '5', '^': '6', '&': '7',
            '*': '8', '(': '9', ')': '0', '_': '-', '+': '=', '{': '[', '}': ']', '|': '\\',
            ':': ';', '"': "'", '<': ',', '>': '.', '?': '/'}
_PUNCT = {'`': "GRAVE", '-': "MINUS", '=': "EQUAL", '[': "LEFTBRACE", ']': "RIGHTBRACE",
          '\\': "BACKSLASH", ';': "SEMICOLON", "'": "APOSTROPHE", ',': "COMMA", '.': "DOT",
          '/': "SLASH", ' ': "SPACE", '\n': "ENTER", '\t': "TAB"}


def char_to_key(ch):
    shift = False
    if ch in _SHIFTED:
        ch, shift = _SHIFTED[ch], True
    elif ch.isalpha() and ch.isupper():
        ch, shift = ch.lower(), True
    if ch in _PUNCT:
        return "KEY_" + _PUNCT[ch], shift
    if ch.isalnum() and ch.isascii():
        return "KEY_" + ch.upper(), shift
    return None, False


def default_config():
    return {"devices": [dict(DEFAULT_DEVICE)], "layer_key": None,
            "layers": {"base": {}, "layer2": {}}, "macros": {}}


# --------------------------------------------------------------------------- device discovery

def _is_keyboard_node(caps, ecodes):
    """A node we may grab: has real keyboard keys, and is not a pointer/touch device."""
    keys = set(caps.get(ecodes.EV_KEY, []))
    if ecodes.EV_ABS in caps or ecodes.BTN_MOUSE in keys or ecodes.BTN_TOUCH in keys:
        return False
    return bool(keys & set(range(1, 249)))


def _group_key(d):
    # Interfaces of one physical device share VID:PID and USB path ("usb-...-2/input0"
    # vs ".../input1"); Bluetooth devices share an adapter path, so add uniq (MAC).
    return (d.info.vendor, d.info.product, d.phys.rsplit("/", 1)[0], d.uniq)


def list_keyboards():
    """Physical keyboards: [{"vendor", "product", "name", "paths": [...]}].
    "name" is the name of the node that has letter keys (the main keyboard node)."""
    import evdev
    from evdev import ecodes
    groups = {}
    for path in evdev.list_devices():
        try:
            d = evdev.InputDevice(path)
        except OSError:
            continue
        try:
            if d.name == VIRTUAL_NAME or d.info.bustype == ecodes.BUS_VIRTUAL:
                continue
            caps = d.capabilities()
            if not _is_keyboard_node(caps, ecodes):
                continue
            g = groups.setdefault(_group_key(d), {"vendor": d.info.vendor, "product": d.info.product,
                                                   "name": None, "paths": []})
            g["paths"].append(path)
            if ecodes.KEY_A in caps.get(ecodes.EV_KEY, []) and g["name"] is None:
                g["name"] = d.name
        finally:
            d.close()
    # only groups with a main node are keyboards (skips e.g. power buttons, lid switches)
    return [g for g in groups.values() if g["name"]]


def device_matches(kb, spec):
    return (kb["vendor"] == spec.get("vendor") and kb["product"] == spec.get("product")
            and kb["name"] == spec.get("name"))


def selected_paths(cfg):
    specs = cfg.get("devices") or []
    return sorted(p for kb in list_keyboards() if any(device_matches(kb, s) for s in specs)
                  for p in kb["paths"])


def load_config():
    try:
        with open(REMAP_PATH) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return default_config()
    base = default_config()
    base.update(cfg)
    base["layers"].setdefault("base", {})
    base["layers"].setdefault("layer2", {})
    return base


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = REMAP_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, REMAP_PATH)


class Remapper:
    def __init__(self, cfg):
        import evdev
        from evdev import ecodes
        self.evdev, self.e = evdev, ecodes
        self.lock = threading.Lock()
        self.load(cfg)
        self.cfg = cfg
        self.devices = [evdev.InputDevice(p) for p in selected_paths(cfg)]
        if not self.devices:
            raise RuntimeError("none of the selected keyboards is connected")
        self.ui = evdev.UInput(self._capabilities(), name=VIRTUAL_NAME)
        self.layer_on = False
        self.active = {}  # physical code -> action that was pressed

    def load(self, cfg):
        self.cfg = cfg
        e = self.e
        code = lambda name: e.ecodes[name] if name in e.ecodes else None
        self.layer_key = code(cfg.get("layer_key")) if cfg.get("layer_key") else None
        self.layers = {name: {code(k): v for k, v in m.items() if code(k) is not None}
                       for name, m in cfg["layers"].items()}
        self.macros = cfg.get("macros", {})

    def _capabilities(self):
        """Union of the real devices' capabilities plus every keyboard key, so
        remap targets that the hardware lacks can still be emitted."""
        e = self.e
        caps = {}
        for d in self.devices:
            for t, codes in d.capabilities(absinfo=True).items():
                if t in (e.EV_SYN, e.EV_FF, e.EV_REP):
                    continue
                caps.setdefault(t, [])
                for c in codes:
                    if c not in caps[t]:
                        caps[t].append(c)
        keys = set(caps.get(e.EV_KEY, [])) | set(range(1, 249))
        caps[e.EV_KEY] = sorted(keys)
        return caps

    def _code(self, name):
        return self.e.ecodes.get(name)

    def _emit_key(self, code, value):
        self.ui.write(self.e.EV_KEY, code, value)
        self.ui.syn()

    def _lookup(self, code):
        if self.layer_on and code in self.layers.get("layer2", {}):
            return self.layers["layer2"][code]
        return self.layers.get("base", {}).get(code)

    def _run_macro(self, name):
        macro = self.macros.get(name)
        if not macro:
            return
        for _ in range(max(1, int(macro.get("repeat", 1)))):
            for step in macro.get("steps", []):
                if "delay" in step:
                    time.sleep(step["delay"] / 1000)
                elif "down" in step and self._code(step["down"]):
                    self._emit_key(self._code(step["down"]), 1)
                elif "up" in step and self._code(step["up"]):
                    self._emit_key(self._code(step["up"]), 0)
                elif "tap" in step and self._code(step["tap"]):
                    c = self._code(step["tap"])
                    self._emit_key(c, 1)
                    self._emit_key(c, 0)
                elif "text" in step:
                    for ch in step["text"]:
                        k, shift = char_to_key(ch)
                        if not k or not self._code(k):
                            continue
                        sh = self.e.KEY_LEFTSHIFT
                        if shift:
                            self._emit_key(sh, 1)
                        self._emit_key(self._code(k), 1)
                        self._emit_key(self._code(k), 0)
                        if shift:
                            self._emit_key(sh, 0)
                        time.sleep(0.004)
                time.sleep(0.002)

    def handle(self, ev):
        e = self.e
        if ev.type != e.EV_KEY:
            if ev.type != e.EV_SYN:
                self.ui.write(ev.type, ev.code, ev.value)
                self.ui.syn()
            return
        code, value = ev.code, ev.value  # 1 down, 0 up, 2 repeat
        if self.layer_key is not None and code == self.layer_key:
            self.layer_on = value != 0
            return
        with self.lock:
            if value == 1:
                action = self._lookup(code)
                self.active[code] = action
            else:
                action = self.active.get(code)
                if value == 0:
                    self.active.pop(code, None)
        if action is None:
            self._emit_key(code, value)
            return
        kind = action.get("type")
        if kind == "disabled":
            return
        if kind == "key":
            codes = [c for c in (self._code(k) for k in action.get("keys", [])) if c is not None]
            if value == 1:
                for c in codes:
                    self._emit_key(c, 1)
            elif value == 0:
                for c in reversed(codes):
                    self._emit_key(c, 0)
            elif len(codes) == 1:
                self._emit_key(codes[0], 2)
        elif kind == "macro" and value == 1:
            threading.Thread(target=self._run_macro, args=(action.get("name"),), daemon=True).start()

    def _forward_leds(self):
        """The desktop sets Caps/Num Lock LEDs on the virtual device; mirror them."""
        fmt = "llHHi"
        size = struct.calcsize(fmt)
        try:
            data = os.read(self.ui.fd, size * 64)
        except BlockingIOError:
            return
        for i in range(0, len(data) - size + 1, size):
            _, _, t, code, value = struct.unpack_from(fmt, data, i)
            if t == self.e.EV_LED:
                for d in self.devices:
                    if self.e.EV_LED in d.capabilities():
                        d.set_led(code, value)

    def run(self):
        import selectors
        sel = selectors.DefaultSelector()
        # Wait for all keys to be released so nothing stays stuck when grabbing.
        deadline = time.time() + 3
        while time.time() < deadline and any(d.active_keys() for d in self.devices):
            time.sleep(0.05)
        for d in self.devices:
            d.grab()
            sel.register(d, selectors.EVENT_READ)
        os.set_blocking(self.ui.fd, False)
        sel.register(self.ui.fd, selectors.EVENT_READ)
        print(f"redragon-kb remap: grabbed {', '.join(d.path for d in self.devices)}", flush=True)
        paths = sorted(d.path for d in self.devices)
        last_scan = time.monotonic()
        try:
            while True:
                if time.monotonic() - last_scan > 2:
                    last_scan = time.monotonic()
                    if selected_paths(self.cfg) != paths:
                        print("redragon-kb remap: keyboards changed, re-grabbing", flush=True)
                        return
                for key, _ in sel.select(timeout=2):
                    if key.fileobj == self.ui.fd:
                        self._forward_leds()
                        continue
                    for ev in key.fileobj.read():
                        self.handle(ev)
        finally:
            for d in self.devices:
                try:
                    d.ungrab()
                except OSError:
                    pass
            self.ui.close()


def run_daemon():
    try:
        import evdev  # noqa: F401
    except ImportError:
        sys.exit("python-evdev is not installed: sudo pacman -S python-evdev")
    while True:
        try:
            r = Remapper(load_config())
        except (RuntimeError, OSError) as ex:
            print(f"redragon-kb remap: {ex}; retrying in 3s", file=sys.stderr, flush=True)
            time.sleep(3)
            continue

        def reload(*_):
            r.load(load_config())
            print("redragon-kb remap: config reloaded", flush=True)
        signal.signal(signal.SIGHUP, reload)
        try:
            r.run()
            continue  # device set changed (hotplug or new selection)
        except OSError as ex:  # keyboard unplugged
            print(f"redragon-kb remap: {ex}; waiting for keyboard", file=sys.stderr, flush=True)
            time.sleep(1)
