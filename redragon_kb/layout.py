"""Physical layouts and LED indices (LED index = row * 21 + col).

- k617: Redragon K617 Fizz (60%), indices from the vendor software's Cfg.ini.
- fullsize: Redragon KS82-B full-size map (other boards may differ).

The GUI lets the user reassign a key's LED index; overrides are saved to
~/.config/redragon-kb/layout.json. The selected model is in settings.json.
"""
import json
import os

from .lighting import CONFIG_DIR

# Each row: list of (label, evdev key name, led col, width in key units).
# A label of None is a gap of the given width.
U = 1.0
FULLSIZE = [
    [("Esc", "KEY_ESC", 0, U), (None, None, None, U),
     ("F1", "KEY_F1", 2, U), ("F2", "KEY_F2", 3, U), ("F3", "KEY_F3", 4, U), ("F4", "KEY_F4", 5, U),
     (None, None, None, .5),
     ("F5", "KEY_F5", 6, U), ("F6", "KEY_F6", 7, U), ("F7", "KEY_F7", 8, U), ("F8", "KEY_F8", 9, U),
     (None, None, None, .5),
     ("F9", "KEY_F9", 10, U), ("F10", "KEY_F10", 11, U), ("F11", "KEY_F11", 12, U), ("F12", "KEY_F12", 13, U),
     (None, None, None, .25),
     ("PrtSc", "KEY_SYSRQ", 14, U), ("ScrLk", "KEY_SCROLLLOCK", 15, U), ("Pause", "KEY_PAUSE", 16, U)],
    [("`", "KEY_GRAVE", 0, U), ("1", "KEY_1", 1, U), ("2", "KEY_2", 2, U), ("3", "KEY_3", 3, U),
     ("4", "KEY_4", 4, U), ("5", "KEY_5", 5, U), ("6", "KEY_6", 6, U), ("7", "KEY_7", 7, U),
     ("8", "KEY_8", 8, U), ("9", "KEY_9", 9, U), ("0", "KEY_0", 10, U), ("-", "KEY_MINUS", 11, U),
     ("=", "KEY_EQUAL", 12, U), ("Bksp", "KEY_BACKSPACE", 13, 2.0), (None, None, None, .25),
     ("Ins", "KEY_INSERT", 14, U), ("Home", "KEY_HOME", 15, U), ("PgUp", "KEY_PAGEUP", 16, U),
     (None, None, None, .25),
     ("Num", "KEY_NUMLOCK", 17, U), ("/", "KEY_KPSLASH", 18, U), ("*", "KEY_KPASTERISK", 19, U),
     ("-", "KEY_KPMINUS", 20, U)],
    [("Tab", "KEY_TAB", 0, 1.5), ("Q", "KEY_Q", 1, U), ("W", "KEY_W", 2, U), ("E", "KEY_E", 3, U),
     ("R", "KEY_R", 4, U), ("T", "KEY_T", 5, U), ("Y", "KEY_Y", 6, U), ("U", "KEY_U", 7, U),
     ("I", "KEY_I", 8, U), ("O", "KEY_O", 9, U), ("P", "KEY_P", 10, U), ("[", "KEY_LEFTBRACE", 11, U),
     ("]", "KEY_RIGHTBRACE", 12, U), ("\\", "KEY_BACKSLASH", 13, 1.5), (None, None, None, .25),
     ("Del", "KEY_DELETE", 14, U), ("End", "KEY_END", 15, U), ("PgDn", "KEY_PAGEDOWN", 16, U),
     (None, None, None, .25),
     ("7", "KEY_KP7", 17, U), ("8", "KEY_KP8", 18, U), ("9", "KEY_KP9", 19, U), ("+", "KEY_KPPLUS", 20, U)],
    [("Caps", "KEY_CAPSLOCK", 0, 1.75), ("A", "KEY_A", 1, U), ("S", "KEY_S", 2, U), ("D", "KEY_D", 3, U),
     ("F", "KEY_F", 4, U), ("G", "KEY_G", 5, U), ("H", "KEY_H", 6, U), ("J", "KEY_J", 7, U),
     ("K", "KEY_K", 8, U), ("L", "KEY_L", 9, U), (";", "KEY_SEMICOLON", 10, U),
     ("'", "KEY_APOSTROPHE", 11, U), ("Enter", "KEY_ENTER", 13, 2.25), (None, None, None, 3.5),
     ("4", "KEY_KP4", 17, U), ("5", "KEY_KP5", 18, U), ("6", "KEY_KP6", 19, U)],
    [("Shift", "KEY_LEFTSHIFT", 0, 2.25), ("Z", "KEY_Z", 1, U), ("X", "KEY_X", 2, U), ("C", "KEY_C", 3, U),
     ("V", "KEY_V", 4, U), ("B", "KEY_B", 5, U), ("N", "KEY_N", 6, U), ("M", "KEY_M", 7, U),
     (",", "KEY_COMMA", 8, U), (".", "KEY_DOT", 9, U), ("/", "KEY_SLASH", 10, U),
     ("Shift", "KEY_RIGHTSHIFT", 13, 2.75), (None, None, None, 1.25),
     ("↑", "KEY_UP", 15, U), (None, None, None, 1.25),
     ("1", "KEY_KP1", 17, U), ("2", "KEY_KP2", 18, U), ("3", "KEY_KP3", 19, U),
     ("Ent", "KEY_KPENTER", 20, U)],
    [("Ctrl", "KEY_LEFTCTRL", 0, 1.25), ("Win", "KEY_LEFTMETA", 1, 1.25), ("Alt", "KEY_LEFTALT", 2, 1.25),
     ("Space", "KEY_SPACE", 5, 6.25), ("Alt", "KEY_RIGHTALT", 8, 1.25), ("Fn", None, 9, 1.25),
     ("Menu", "KEY_COMPOSE", 10, 1.25), ("Ctrl", "KEY_RIGHTCTRL", 13, 1.25), (None, None, None, .25),
     ("←", "KEY_LEFT", 14, U), ("↓", "KEY_DOWN", 15, U), ("→", "KEY_RIGHT", 16, U),
     (None, None, None, .25),
     ("0", "KEY_KP0", 17, 2.0), (".", "KEY_KPDOT", 19, U)],
]


# K617 rows: (label, evdev key name, absolute LED index, width)
K617 = [
    [("Esc", "KEY_ESC", 21, U)] + [(c, "KEY_" + c, 22 + i, U) for i, c in enumerate("1234567890")]
    + [("-", "KEY_MINUS", 32, U), ("=", "KEY_EQUAL", 33, U), ("Bksp", "KEY_BACKSPACE", 34, 2.0)],
    [("Tab", "KEY_TAB", 42, 1.5)] + [(c, "KEY_" + c, 43 + i, U) for i, c in enumerate("QWERTYUIOP")]
    + [("[", "KEY_LEFTBRACE", 53, U), ("]", "KEY_RIGHTBRACE", 54, U), ("\\", "KEY_BACKSLASH", 55, 1.5)],
    [("Caps", "KEY_CAPSLOCK", 63, 1.75)] + [(c, "KEY_" + c, 64 + i, U) for i, c in enumerate("ASDFGHJKL")]
    + [(";", "KEY_SEMICOLON", 73, U), ("'", "KEY_APOSTROPHE", 74, U), ("Enter", "KEY_ENTER", 76, 2.25)],
    [("Shift", "KEY_LEFTSHIFT", 84, 2.25)] + [(c, "KEY_" + c, 86 + i, U) for i, c in enumerate("ZXCVBNM")]
    + [(",", "KEY_COMMA", 93, U), (".", "KEY_DOT", 94, U), ("/", "KEY_SLASH", 95, U),
       ("Shift", "KEY_RIGHTSHIFT", 97, 2.75)],
    [("Ctrl", "KEY_LEFTCTRL", 105, 1.25), ("Win", "KEY_LEFTMETA", 106, 1.25), ("Alt", "KEY_LEFTALT", 107, 1.25),
     ("Space", "KEY_SPACE", 110, 6.25), ("Alt", "KEY_RIGHTALT", 113, 1.25), ("Fn", None, 114, 1.25),
     ("Menu", "KEY_COMPOSE", 117, 1.25), ("Ctrl", "KEY_RIGHTCTRL", 118, 1.25)],
]

# K530 Pro rows: (label, evdev key name, slot, width). Slot = row + 6 * column,
# read from the keyboard's own keymap; slot is also the per-key LED index.
K530PRO = [
    [("Esc", "KEY_ESC", 1, U)] + [(c, "KEY_" + c, 7 + 6 * i, U) for i, c in enumerate("1234567890")]
    + [("-", "KEY_MINUS", 67, U), ("=", "KEY_EQUAL", 73, U), ("Bksp", "KEY_BACKSPACE", 79, 2.0)],
    [("Tab", "KEY_TAB", 2, 1.5)] + [(c, "KEY_" + c, 8 + 6 * i, U) for i, c in enumerate("QWERTYUIOP")]
    + [("[", "KEY_LEFTBRACE", 68, U), ("]", "KEY_RIGHTBRACE", 74, U), ("\\", "KEY_BACKSLASH", 80, 1.5)],
    [("Caps", "KEY_CAPSLOCK", 3, 1.75)] + [(c, "KEY_" + c, 9 + 6 * i, U) for i, c in enumerate("ASDFGHJKL")]
    + [(";", "KEY_SEMICOLON", 63, U), ("'", "KEY_APOSTROPHE", 69, U), ("Enter", "KEY_ENTER", 81, 2.25)],
    [("Shift", "KEY_LEFTSHIFT", 4, 2.25)] + [(c, "KEY_" + c, 10 + 6 * i, U) for i, c in enumerate("ZXCVBNM")]
    + [(",", "KEY_COMMA", 52, U), (".", "KEY_DOT", 58, U), ("/", "KEY_SLASH", 64, U),
       ("Shift", "KEY_RIGHTSHIFT", 82, 2.75)],
    [("Ctrl", "KEY_LEFTCTRL", 5, 1.25), ("Win", "KEY_LEFTMETA", 11, 1.25), ("Alt", "KEY_LEFTALT", 17, 1.25),
     ("Space", "KEY_SPACE", 35, 6.25), ("Alt", "KEY_RIGHTALT", 53, 1.25), ("Fn", None, 59, 1.25),
     ("Menu", "KEY_COMPOSE", 65, 1.25), ("Ctrl", "KEY_RIGHTCTRL", 83, 1.25)],
]

# Full-size rows use (label, code, column, width); convert to absolute indices.
FULLSIZE = [[(lb, c, None if col is None else r * 21 + col, w) for lb, c, col, w in row]
            for r, row in enumerate(FULLSIZE)]

MODELS = {"k617": ("Redragon K617 Fizz (60%)", K617),
          "k530pro": ("Redragon K530 Pro (60%)", K530PRO),
          "fullsize": ("Full-size (KS82-B map)", FULLSIZE)}
DEFAULT_MODEL = "k617"


def settings_path():
    return os.path.join(CONFIG_DIR, "settings.json")


def get_model():
    try:
        with open(settings_path()) as f:
            m = json.load(f).get("model")
    except (OSError, ValueError):
        m = None
    return m if m in MODELS else DEFAULT_MODEL


def set_model(model):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(settings_path(), "w") as f:
        json.dump({"model": model}, f)


class Key:
    __slots__ = ("label", "code", "row", "led", "x", "w")

    def __init__(self, label, code, row, led, x, w):
        self.label, self.code, self.row, self.led, self.x, self.w = label, code, row, led, x, w

    @property
    def id(self):
        return f"{self.row}:{self.x:g}"


def overrides_path():
    return os.path.join(CONFIG_DIR, f"layout-{get_model()}.json")


def load_overrides():
    try:
        with open(overrides_path()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_overrides(overrides):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(overrides_path(), "w") as f:
        json.dump(overrides, f, indent=1)


def keys(model=None):
    """All physical keys with LED indices (user overrides applied)."""
    model = model or get_model()
    ov = load_overrides() if model == get_model() else {}
    out = []
    for r, row in enumerate(MODELS[model][1]):
        x = 0.0
        for label, code, led, w in row:
            if label is not None:
                k = Key(label, code, r, led, x, w)
                if k.id in ov:
                    k.led = int(ov[k.id])
                out.append(k)
            x += w
    return out
