"""Redragon K530 Pro (258a:0049, firmware 17.13) protocol.

Reverse-engineered from the official Windows app (K530RGB Pro v1.3) with
USBPcap, and verified on the keyboard. Notes: k530pro-research/PROTOCOL.md.

The board shares its USB id with the K617 family but speaks a different
dialect: everything goes through these HID feature reports on interface 1.

    0x09  504 B  read/write   keymap, 126 slots x [type, modifiers, code, extra]
    0x0A   41 B  read/write   lighting (applies live)
    0x0B  378 B  write only   per-key colours: 0x09, then R, G, B planes
    0x0C 1920 B  read/write   macros: 10 slots x 64 events x 3 bytes

Report 0x05 is shared with the Sinowealth ISP bootloader and is never sent.
Slots are column-major (slot = row + 6 * column); the same numbers are the
per-key LED indices.
"""
import fcntl
import glob
import json
import os
import time

from .hidraw import DeviceError, _get_feature, _set_feature, find_device
from .lighting import CONFIG_DIR, backup

REPORT_SIZE = {0x09: 504, 0x0A: 41, 0x0B: 378, 0x0C: 1920}
READABLE = {0x09, 0x0A, 0x0C}
WRITABLE = {0x09, 0x0A, 0x0B, 0x0C}
GAP = 0.06  # seconds between reports, like the vendor app

# ---------------------------------------------------------------- lighting

# Effect ids as the app writes them (report 0x0A byte 0). Names are the vendor app's.
EFFECTS = {
    0x01: "Neon stream", 0x02: "Rainbow roulette", 0x03: "Retro snake",
    0x04: "RGB diffusion", 0x05: "Ripples shining", 0x06: "Flash away",
    0x07: "Rotating storm", 0x08: "Marquee", 0x09: "Rich and honored",
    0x0A: "Serpentine horse race", 0x0B: "Stars twinkle", 0x0C: "Interspersed to run",
    0x0D: "Diagonal transformation", 0x0E: "Sine wave", 0x0F: "Steady",
    0x10: "Breathing", 0x11: "Shadow disappear", 0x12: "Neon", 0x13: "Per-key custom",
    0x14: "Off",
}
PERKEY_EFFECT = 0x13
# The keyboard reports a different number than the one written (read = Fn-key order).
_W2R = {0x00: 0x00, 0x01: 0x06, 0x02: 0x08, 0x03: 0x0A, 0x04: 0x0C, 0x05: 0x07, 0x06: 0x05,
        0x07: 0x0F, 0x08: 0x0E, 0x09: 0x0D, 0x0A: 0x10, 0x0B: 0x0B, 0x0C: 0x11, 0x0D: 0x12,
        0x0E: 0x09, 0x0F: 0x01, 0x10: 0x02, 0x11: 0x04, 0x12: 0x03, 0x13: 0x13, 0x14: 0x14}
_R2W = {r: w for w, r in _W2R.items()}
SPEED_MAX = 4       # written 0 = slowest; the keyboard reports 4 - written
BRIGHTNESS_MAX = 5
RANDOM_FLAG = 0x08  # byte 4


def detect(path):
    """True if the hidraw node's report descriptor is the K530 Pro layout."""
    sysfs = os.path.join("/sys/class/hidraw", os.path.basename(path), "device/report_descriptor")
    try:
        with open(sysfs, "rb") as f:
            d = f.read()
    except OSError:
        return False
    # report 0x0A (41 B) and report 0x0B (378 B = 96 7a 01) as feature reports
    return b"\x85\x0a" in d and b"\x85\x0b" in d and b"\x96\x7a\x01" in d and b"\x95\x29" in d


class K530Pro:
    def __init__(self, path=None):
        self.path = path or find_device()
        if not detect(self.path):
            raise DeviceError(f"{self.path} is not a K530 Pro (unexpected report layout)")
        try:
            self.fd = os.open(self.path, os.O_RDWR)
        except PermissionError:
            raise DeviceError(f"No permission to open {self.path}. Install the udev rule: "
                              "sudo ./install.sh --udev (then replug the keyboard)")

    def close(self):
        os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def get(self, rid):
        if rid not in READABLE:
            raise DeviceError(f"report 0x{rid:02x} is not readable")
        buf = bytearray(REPORT_SIZE[rid] + 1)
        buf[0] = rid
        fcntl.ioctl(self.fd, _get_feature(len(buf)), buf)
        return bytes(buf[1:])

    def set(self, rid, data):
        if rid not in WRITABLE:
            raise DeviceError(f"report 0x{rid:02x} is not allow-listed for writing")
        if len(data) != REPORT_SIZE[rid]:
            raise DeviceError(f"report 0x{rid:02x} needs {REPORT_SIZE[rid]} bytes, got {len(data)}")
        buf = bytearray([rid]) + bytes(data)  # mutable: ioctl copies at most 1 KiB from immutable bytes
        fcntl.ioctl(self.fd, _set_feature(len(buf)), buf)
        time.sleep(GAP)

    # The vendor app's Apply re-sends the keymap after lighting changes; do the same.
    def commit(self):
        self.set(0x09, self.get(0x09))


def _decode(raw):
    if raw[0] not in _R2W:
        raise DeviceError(f"unexpected effect byte 0x{raw[0]:02x} in report 0x0A; refusing to write")
    return {"effect": _R2W[raw[0]], "speed": SPEED_MAX - min(raw[2], SPEED_MAX),
            "brightness": raw[3], "random": bool(raw[4] & RANDOM_FLAG), "colour": tuple(raw[5:8])}


def read_state(kb=None):
    own = kb is None
    kb = kb or K530Pro()
    try:
        raw = kb.get(0x0A)
        st = _decode(raw)
        st["effect_name"] = EFFECTS.get(st["effect"], f"unknown 0x{st['effect']:02x}")
        st["raw"] = raw
        return st
    finally:
        if own:
            kb.close()


def _write_lighting(kb, raw, effect=None, colour=None, random=None, speed=None, brightness=None):
    st = _decode(raw)
    out = bytearray(raw)
    out[0] = st["effect"] if effect is None else effect
    out[1] = 0x01
    out[2] = st["speed"] if speed is None else speed
    if brightness is not None:
        out[3] = brightness
    if random is None and colour is not None:
        random = False  # choosing a colour means "use this colour", as on the K617 path
    if random is not None:
        out[4] = (out[4] & ~RANDOM_FLAG & 0xFF) | (RANDOM_FLAG if random else 0)
    if colour is not None:
        out[5:8] = bytes(colour)
    if out[0] not in EFFECTS:
        raise DeviceError(f"effect 0x{out[0]:02x} is not supported by this keyboard")
    if not 0 <= out[2] <= SPEED_MAX:
        raise DeviceError(f"speed must be 0-{SPEED_MAX}")
    if not 0 <= out[3] <= BRIGHTNESS_MAX:
        raise DeviceError(f"brightness must be 0-{BRIGHTNESS_MAX}")
    kb.set(0x0A, out)


def apply(effect=None, colour=None, random=None, speed=None, brightness=None, kb=None):
    """Change lighting. Arguments left as None keep the keyboard's current value."""
    own = kb is None
    kb = kb or K530Pro()
    try:
        raw = kb.get(0x0A)
        backup("k530pro-lighting", raw)
        _write_lighting(kb, raw, effect, colour, random, speed, brightness)
        kb.commit()
        return read_state(kb)
    finally:
        if own:
            kb.close()


def perkey_report(colours):
    """colours: {slot: (r, g, b)} -> 378-byte report 0x0B payload."""
    planes = bytearray(3 * 126)
    for slot, (r, g, b) in colours.items():
        if not 0 <= slot < 126:
            raise DeviceError(f"LED index {slot} out of range")
        planes[slot], planes[126 + slot], planes[252 + slot] = r, g, b
    return (bytes([0x09]) + bytes(planes))[:REPORT_SIZE[0x0B]]  # last blue slot has no key


def apply_perkey(colours, kb=None):
    """colours: {slot: (r, g, b)}; unspecified keys are turned off."""
    own = kb is None
    kb = kb or K530Pro()
    try:
        raw = kb.get(0x0A)
        backup("k530pro-lighting", raw)
        kb.set(0x0B, perkey_report(colours))
        _write_lighting(kb, raw, effect=PERKEY_EFFECT)
        kb.commit()
    finally:
        if own:
            kb.close()


def restore_lighting(path):
    with open(path, "rb") as f:
        raw = f.read()
    if len(raw) != REPORT_SIZE[0x0A]:
        raise DeviceError("not a K530 Pro lighting backup")
    with K530Pro() as kb:
        st = _decode(raw)
        out = bytearray(raw)
        out[0], out[2] = st["effect"], st["speed"]
        kb.set(0x0A, out)
        kb.commit()


# ---------------------------------------------------------------- keymap

# Factory keymap, read from an untouched keyboard (vendor capture, 2026-12-11).
DEFAULT_KEYMAP = bytes.fromhex(
    "000029000000290000002b000000390000020000000100000000000000001e00000014000000040000001d0000080000"
    "00003a0000001f0000001a000000160000001b000004000000003b000000200000000800000007000000060000000000"
    "00003c00000021000000150000000900000019000000000000003d00000022000000170000000a000000050000002c00"
    "00003e000000230000001c0000000b00000011000000000000003f00000024000000180000000d000000100000000000"
    "000040000000250000000c0000000e00000036000040000000004100000026000000120000000f00000037000000b000"
    "0000420000002700000013000000330000003800000065000000430000002d0000002f00000034000000640000000000"
    "0000440000002e00000030000000320000008700000065000000450000002a0000003100000028000020000000100000"
    "000046000000490000004c000000000000000000000050000000470000004a0000004d00000000000000520000005100"
    "0000480000004b0000004e00000000000000000000004f00000000000000530000005f0000005c000000590000006200"
    "00000000000054000000600000005d0000005a000000000000000000000055000000610000005e0000005b0000006300"
    "000000000000560000005700000085000000580000000000")
assert len(DEFAULT_KEYMAP) == 504

T_KEY, T_MEDIA, T_MACRO = 0, 1, 2
FN_SLOT = 59  # handled by the firmware; never remapped

# Modifier bits in byte 1 (HID boot keyboard order).
MODIFIERS = {"KEY_LEFTCTRL": 0x01, "KEY_LEFTSHIFT": 0x02, "KEY_LEFTALT": 0x04, "KEY_LEFTMETA": 0x08,
             "KEY_RIGHTCTRL": 0x10, "KEY_RIGHTSHIFT": 0x20, "KEY_RIGHTALT": 0x40, "KEY_RIGHTMETA": 0x80}

# evdev key name -> (evdev code, HID usage). Linux input-event-codes.h / HID usage tables.
KEYS = {}
for _i, _c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
    KEYS["KEY_" + _c] = (None, 0x04 + _i)
_EV_LETTERS = dict(Q=16, W=17, E=18, R=19, T=20, Y=21, U=22, I=23, O=24, P=25, A=30, S=31, D=32,
                   F=33, G=34, H=35, J=36, K=37, L=38, Z=44, X=45, C=46, V=47, B=48, N=49, M=50)
for _c, _ev in _EV_LETTERS.items():
    KEYS["KEY_" + _c] = (_ev, KEYS["KEY_" + _c][1])
for _i in range(1, 10):
    KEYS[f"KEY_{_i}"] = (1 + _i, 0x1D + _i)
KEYS["KEY_0"] = (11, 0x27)
for _i in range(1, 11):
    KEYS[f"KEY_F{_i}"] = (58 + _i, 0x39 + _i)
KEYS["KEY_F11"], KEYS["KEY_F12"] = (87, 0x44), (88, 0x45)
for _i in range(13, 25):
    KEYS[f"KEY_F{_i}"] = (170 + _i, 0x5B + _i)
KEYS.update({
    "KEY_ESC": (1, 0x29), "KEY_MINUS": (12, 0x2D), "KEY_EQUAL": (13, 0x2E), "KEY_BACKSPACE": (14, 0x2A),
    "KEY_TAB": (15, 0x2B), "KEY_LEFTBRACE": (26, 0x2F), "KEY_RIGHTBRACE": (27, 0x30), "KEY_ENTER": (28, 0x28),
    "KEY_SEMICOLON": (39, 0x33), "KEY_APOSTROPHE": (40, 0x34), "KEY_GRAVE": (41, 0x35),
    "KEY_BACKSLASH": (43, 0x31), "KEY_COMMA": (51, 0x36), "KEY_DOT": (52, 0x37), "KEY_SLASH": (53, 0x38),
    "KEY_SPACE": (57, 0x2C), "KEY_CAPSLOCK": (58, 0x39), "KEY_NUMLOCK": (69, 0x53),
    "KEY_SCROLLLOCK": (70, 0x47), "KEY_SYSRQ": (99, 0x46), "KEY_PAUSE": (119, 0x48),
    "KEY_INSERT": (110, 0x49), "KEY_HOME": (102, 0x4A), "KEY_PAGEUP": (104, 0x4B), "KEY_DELETE": (111, 0x4C),
    "KEY_END": (107, 0x4D), "KEY_PAGEDOWN": (109, 0x4E), "KEY_RIGHT": (106, 0x4F), "KEY_LEFT": (105, 0x50),
    "KEY_DOWN": (108, 0x51), "KEY_UP": (103, 0x52), "KEY_KPSLASH": (98, 0x54), "KEY_KPASTERISK": (55, 0x55),
    "KEY_KPMINUS": (74, 0x56), "KEY_KPPLUS": (78, 0x57), "KEY_KPENTER": (96, 0x58), "KEY_KP1": (79, 0x59),
    "KEY_KP2": (80, 0x5A), "KEY_KP3": (81, 0x5B), "KEY_KP4": (75, 0x5C), "KEY_KP5": (76, 0x5D),
    "KEY_KP6": (77, 0x5E), "KEY_KP7": (71, 0x5F), "KEY_KP8": (72, 0x60), "KEY_KP9": (73, 0x61),
    "KEY_KP0": (82, 0x62), "KEY_KPDOT": (83, 0x63), "KEY_102ND": (86, 0x64), "KEY_COMPOSE": (127, 0x65),
    "KEY_LEFTCTRL": (29, 0), "KEY_LEFTSHIFT": (42, 0), "KEY_LEFTALT": (56, 0), "KEY_LEFTMETA": (125, 0),
    "KEY_RIGHTCTRL": (97, 0), "KEY_RIGHTSHIFT": (54, 0), "KEY_RIGHTALT": (100, 0), "KEY_RIGHTMETA": (126, 0),
})
EVDEV_NAMES = {ev: name for name, (ev, _hid) in KEYS.items()}
HID_NAMES = {hid: name for name, (_ev, hid) in KEYS.items() if hid}

# Consumer-page usages offered by the vendor app ("Multimedia"). Play/Pause is
# verified from the capture; the rest are the standard usage ids.
MEDIA = {
    0x00CD: "Play/Pause", 0x00B5: "Next track", 0x00B6: "Previous track", 0x00B7: "Stop",
    0x00E2: "Mute", 0x00E9: "Volume up", 0x00EA: "Volume down", 0x0183: "Media player",
    0x018A: "Email", 0x0192: "Calculator", 0x0194: "File explorer", 0x0223: "Browser home",
}


def read_keymap(kb=None):
    own = kb is None
    kb = kb or K530Pro()
    try:
        return bytearray(kb.get(0x09))
    finally:
        if own:
            kb.close()


def write_keymap(data, kb=None):
    data = bytes(data)
    if len(data) != 504:
        raise DeviceError("keymap must be 504 bytes")
    if data[4 * FN_SLOT:4 * FN_SLOT + 4] != DEFAULT_KEYMAP[4 * FN_SLOT:4 * FN_SLOT + 4]:
        raise DeviceError("refusing to change the Fn key")
    own = kb is None
    kb = kb or K530Pro()
    try:
        backup("k530pro-keymap", kb.get(0x09))
        kb.set(0x09, data)
    finally:
        if own:
            kb.close()


def entry(keymap, slot):
    return tuple(keymap[4 * slot:4 * slot + 4])


def set_entry(keymap, slot, value):
    if slot == FN_SLOT:
        raise DeviceError("the Fn key cannot be remapped")
    keymap[4 * slot:4 * slot + 4] = bytes(value)


def key_entry(names):
    """['KEY_LEFTCTRL', 'KEY_C'] -> keymap entry (modifiers + at most one key)."""
    mods, code = 0, 0
    for n in names:
        if n in MODIFIERS:
            mods |= MODIFIERS[n]
        elif n in KEYS and KEYS[n][1]:
            if code:
                raise DeviceError("the keyboard can send one key plus modifiers")
            code = KEYS[n][1]
        else:
            raise DeviceError(f"{n} cannot be stored on the keyboard")
    return (T_KEY, mods, code, 0)


def media_entry(usage):
    return (T_MEDIA, 0, usage >> 8, usage & 0xFF)


DISABLED = (T_KEY, 0, 0, 0)


def describe(e):
    t, m, c, x = e
    if t == T_KEY:
        parts = [n.removeprefix("KEY_").replace("LEFT", "L").replace("RIGHT", "R").title()
                 for n, bit in MODIFIERS.items() if m & bit]
        if c:
            parts.append(HID_NAMES.get(c, f"0x{c:02x}").removeprefix("KEY_").title())
        return "+".join(parts) if parts else "off"
    if t == T_MEDIA:
        return MEDIA.get((c << 8) | x, f"media 0x{(c << 8) | x:04x}")
    if t == T_MACRO:  # (2, macro slot, mode, count)
        return "macro (held)" if c == M_HOLD else f"macro x{x}"
    return f"type {t}"


# ---------------------------------------------------------------- macros
#
# Report 0x0C = 10 slots of 192 bytes. A slot is up to 64 events of 3 bytes:
#   [released << 7 | delay after this event in 10 ms (0-127), kind, code]
#   kind 0x00: code = HID usage; kind 0xF0: code = modifier bit (LShift 02 ...).
# A key runs a macro with keymap entry (2, slot, mode, count):
#   mode 0x01 = repeat `count` times (1-255), 0x04 = repeat while the key is held.
# The vendor app fills slots in key order and only stores macros assigned to keys.

MACRO_SLOTS, MACRO_SLOT_SIZE, MACRO_MAX_EVENTS = 10, 192, 64
M_COUNT, M_HOLD = 0x01, 0x04
K_KEY, K_MOD = 0x00, 0xF0
MAX_DELAY_MS = 1270
TAP_HOLD = 3  # 30 ms between press and release of a "tap"

# US layout: character -> (shift, evdev key name)
_US = {" ": (False, "KEY_SPACE"), "\n": (False, "KEY_ENTER"), "\t": (False, "KEY_TAB")}
for _c in "abcdefghijklmnopqrstuvwxyz":
    _US[_c] = (False, "KEY_" + _c.upper())
    _US[_c.upper()] = (True, "KEY_" + _c.upper())
for _c in "1234567890":
    _US[_c] = (False, "KEY_" + _c)
for _plain, _shifted, _name in [("-", "_", "MINUS"), ("=", "+", "EQUAL"), ("[", "{", "LEFTBRACE"),
                                 ("]", "}", "RIGHTBRACE"), ("\\", "|", "BACKSLASH"), (";", ":", "SEMICOLON"),
                                 ("'", '"', "APOSTROPHE"), ("`", "~", "GRAVE"), (",", "<", "COMMA"),
                                 (".", ">", "DOT"), ("/", "?", "SLASH")]:
    _US[_plain], _US[_shifted] = (False, "KEY_" + _name), (True, "KEY_" + _name)
for _c, _d in zip("!@#$%^&*()", "1234567890"):
    _US[_c] = (True, "KEY_" + _d)


def _event_code(name):
    if name in MODIFIERS:
        return K_MOD, MODIFIERS[name]
    if name in KEYS and KEYS[name][1]:
        return K_KEY, KEYS[name][1]
    raise DeviceError(f"{name} cannot be used in an on-board macro")


def encode_macro(steps):
    """Steps in the app's macro format -> event bytes for one slot.

    Steps: {"down": KEY}, {"up": KEY}, {"tap": KEY}, {"delay": ms}, {"text": str}.
    A delay is stored on the event before it, so a leading delay is dropped.
    """
    events = []  # [released, delay_units, kind, code]

    def press(name, released):
        kind, code = _event_code(name)
        events.append([released, 0, kind, code])

    def tap(name):
        press(name, False)
        events[-1][1] = TAP_HOLD
        press(name, True)

    for st in steps:
        (op, arg), = st.items()
        if op == "delay":
            ms = int(arg)
            if events:
                total = events[-1][1] * 10 + ms
                if total > MAX_DELAY_MS:
                    raise DeviceError(f"on-board macros allow at most {MAX_DELAY_MS} ms between two events")
                events[-1][1] = total // 10
        elif op == "down":
            press(arg, False)
        elif op == "up":
            press(arg, True)
        elif op == "tap":
            tap(arg)
        elif op == "text":
            for ch in arg:
                if ch not in _US:
                    raise DeviceError(f"character {ch!r} cannot be typed by an on-board macro")
                shift, name = _US[ch]
                if shift:
                    press("KEY_LEFTSHIFT", False)
                tap(name)
                if shift:
                    press("KEY_LEFTSHIFT", True)
        else:
            raise DeviceError(f"unknown macro step {op}")
    if not events:
        raise DeviceError("the macro is empty")
    if len(events) > MACRO_MAX_EVENTS:
        raise DeviceError(f"on-board macros hold at most {MACRO_MAX_EVENTS} key events "
                          f"(this one needs {len(events)})")
    out = bytearray()
    for released, delay, kind, code in events:
        out += bytes([(0x80 if released else 0) | delay, kind, code])
    return bytes(out)


def decode_macro(blob):
    """Slot bytes -> list of (released, delay_ms, kind, code); stops at the first empty event."""
    out = []
    for i in range(0, len(blob) - 2, 3):
        b0, kind, code = blob[i:i + 3]
        if not (b0 or kind or code):
            break
        out.append((bool(b0 & 0x80), (b0 & 0x7F) * 10, kind, code))
    return out


def macro_entry(slot, mode=M_COUNT, count=1):
    if mode == M_HOLD:
        count = 0
    elif not 1 <= count <= 255:
        raise DeviceError("repeat count must be 1-255")
    return (T_MACRO, slot, mode, count)


def macro_record_path():
    return os.path.join(CONFIG_DIR, "k530pro-macros.json")


def load_macro_record():
    """Macros this app last wrote: {key slot: (event bytes, mode, count, name)}.

    The keyboard reads report 0x0C back as zeros, so this record is the only way
    to keep existing macros when the keymap is written again."""
    try:
        with open(macro_record_path()) as f:
            data = json.load(f)
        return {int(k): (bytes.fromhex(v["events"]), v["mode"], v["count"], v.get("name"))
                for k, v in data.items()}
    except (OSError, ValueError, KeyError):
        return {}


def save_macro_record(macros):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(macro_record_path(), "w") as f:
        json.dump({str(k): {"events": blob.hex(), "mode": mode, "count": count, "name": name}
                   for k, (blob, mode, count, name) in macros.items()}, f, indent=1)


def read_macros(kb=None):
    """The 10 macro slots as the keyboard reports them (all zero on firmware 17.13)."""
    own = kb is None
    kb = kb or K530Pro()
    try:
        raw = kb.get(0x0C)
        return [raw[i * MACRO_SLOT_SIZE:(i + 1) * MACRO_SLOT_SIZE] for i in range(MACRO_SLOTS)]
    finally:
        if own:
            kb.close()


def write_keys(keymap, macros):
    """Write a keymap plus the macros its keys use.

    keymap: 504 bytes. Macro entries are renumbered here.
    macros: {key slot: (event bytes, mode, count[, name])} for every key that runs a macro.
    """
    keymap = bytearray(keymap)
    if len(macros) > MACRO_SLOTS:
        raise DeviceError(f"the keyboard stores at most {MACRO_SLOTS} macros")
    report = bytearray(MACRO_SLOTS * MACRO_SLOT_SIZE)
    for i, key in enumerate(sorted(macros)):  # same order as the vendor app
        blob, mode, count = macros[key][:3]
        if not blob:
            raise DeviceError(f"the macro on key slot {key} is unknown to this app (set by another "
                              "program); assign it again or set that key to Default")
        if len(blob) > MACRO_SLOT_SIZE:
            raise DeviceError("macro too long")
        report[i * MACRO_SLOT_SIZE:i * MACRO_SLOT_SIZE + len(blob)] = blob
        set_entry(keymap, key, macro_entry(i, mode, count))
    for slot in range(126):  # no stale macro references
        if entry(keymap, slot)[0] == T_MACRO and slot not in macros:
            raise DeviceError(f"key slot {slot} points at a macro that is not being written")
    with K530Pro() as kb:
        try:
            backup("k530pro-macros", kb.get(0x0C))
        except OSError:
            pass
        kb.set(0x0C, report)
        write_keymap(keymap, kb)
    save_macro_record({k: (v[0], v[1], v[2], v[3] if len(v) > 3 else None) for k, v in macros.items()})


# ---------------------------------------------------------------- per-key profile

def profile_path():
    return os.path.join(CONFIG_DIR, "perkey-k530pro.json")


def load_profile():
    try:
        with open(profile_path()) as f:
            return {int(k): tuple(v) for k, v in json.load(f).items()}
    except (OSError, ValueError):
        return {}


def save_profile(colours):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(profile_path(), "w") as f:
        json.dump({str(k): list(v) for k, v in colours.items()}, f)


def first_lighting_backup():
    from .lighting import BACKUP_DIR
    files = sorted(glob.glob(os.path.join(BACKUP_DIR, "*-k530pro-lighting.bin")))
    return files[0] if files else None
