"""Lighting: read-modify-write of the config, colour and per-key pages.

Every write is preceded by a backup of the pages it touches, and the
current config is sanity-checked before anything is changed.
"""
import json
import os
import time

from .hidraw import DeviceError, Keyboard

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
                          "redragon-kb")
BACKUP_DIR = os.path.join(CONFIG_DIR, "backups")

DATA = 8                 # data starts at byte 8 of a report-6 packet
OFF_MARKER = 14          # 5A A5
OFF_CUSTOM = 20          # 01 when per-key custom lighting is active
OFF_EFFECT = 21
OFF_MODE_COLOR = 36      # + 2*effect: palette slot 0-6, 7 = random
OFF_MODE_PARAM = 37      # + 2*effect: (speed << 4) | brightness
PERKEY_EFFECT = 0x15
PALETTE_SLOTS = 7
RANDOM_SLOT = 7
PLANE = 126              # 6 rows x 21 cols per colour plane
WRITE_GAP = 0.2          # seconds between page writes

EFFECTS = {
    0x00: "Off", 0x01: "Static", 0x02: "Breathing", 0x03: "Rainbow",
    0x04: "Flash away", 0x05: "Raindrops", 0x06: "Rainbow wheel",
    0x07: "Ripples", 0x08: "Stars twinkle", 0x09: "Shadow disappear",
    0x0A: "Retro snake", 0x0B: "Neon stream", 0x0C: "Reaction",
    0x0D: "Sine wave", 0x0E: "Retinue scanning", 0x0F: "Rotating windmill",
    0x10: "Colourful waterfall", 0x11: "Blossoming", 0x12: "Rotating storm",
    0x13: "Collision", 0x14: "Flashing", 0x15: "Per-key custom",
}


class LightingState:
    def __init__(self, config, colours):
        self.config = bytearray(config)
        self.colours = bytearray(colours)

    @property
    def effect(self):
        return self.config[OFF_EFFECT]

    def speed(self, effect=None):
        e = self.effect if effect is None else effect
        return self.config[OFF_MODE_PARAM + 2 * e] >> 4

    def brightness(self, effect=None):
        e = self.effect if effect is None else effect
        return self.config[OFF_MODE_PARAM + 2 * e] & 0x0F

    def slot(self, effect=None):
        e = self.effect if effect is None else effect
        return self.config[OFF_MODE_COLOR + 2 * e] & 0x07

    def colour(self, effect=None, slot=None):
        e = self.effect if effect is None else effect
        s = self.slot(e) if slot is None else slot
        if s >= PALETTE_SLOTS:
            return None  # random
        o = DATA + e * 21 + s * 3
        return tuple(self.colours[o:o + 3])

    def as_dict(self):
        e = self.effect
        return {"effect": e, "effect_name": EFFECTS.get(e, f"unknown 0x{e:02x}"),
                "speed": self.speed(), "brightness": self.brightness(),
                "random": self.slot() == RANDOM_SLOT, "colour": self.colour(),
                "custom_flag": self.config[OFF_CUSTOM]}


def effect_count(cfg):
    """Number of per-effect parameter slots: they end where the next 5A block
    starts (byte 78 on the K617, i.e. effects 0x00-0x14). A colour selector is
    0-7 or FF, so 0x5A never occurs inside the table."""
    for i in range(OFF_MODE_COLOR, OFF_MODE_COLOR + 2 * len(EFFECTS) + 2, 2):
        if cfg[i] == 0x5A:
            return (i - OFF_MODE_COLOR) // 2
    return 0


def validate_config(cfg):
    if cfg[OFF_MARKER:OFF_MARKER + 2] != b"\x5a\xa5":
        raise DeviceError("config page has no 5A A5 marker; refusing to write "
                          f"(got {cfg[OFF_MARKER:OFF_MARKER + 2].hex()})")
    n = effect_count(cfg)
    if n < 2:
        raise DeviceError("could not find the end of the effect table; refusing to write")
    # effect 0x15 with the custom flag is per-key mode (set by earlier versions)
    if cfg[OFF_EFFECT] >= n and not (cfg[OFF_EFFECT] == PERKEY_EFFECT and cfg[OFF_CUSTOM] == 1):
        raise DeviceError(f"unexpected effect byte 0x{cfg[OFF_EFFECT]:02x}; refusing to write")


def backup(name, data):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    path = os.path.join(BACKUP_DIR, f"{time.strftime('%Y%m%d-%H%M%S')}-{name}.bin")
    with open(path, "wb") as f:
        f.write(data)
    return path


def read_state(kb):
    cfg = kb.read_page(0x83, 0xB6)
    validate_config(cfg)
    colours = kb.read_page(0x88, 0xB8)
    return LightingState(cfg, colours)


def read_perkey(kb):
    return bytearray(kb.read_page(0x89, 0xBC, 0x40))


def _commit(kb, state, write_colours=True):
    validate_config(state.config)
    if write_colours:
        kb.write_page(0x08, 0xB8, 0x40, state.colours[DATA:])
        time.sleep(WRITE_GAP)
    kb.write_page(0x03, 0xB6, 0x00, state.config[DATA:])
    time.sleep(WRITE_GAP)


def apply(effect=None, colour=None, random=None, speed=None, brightness=None, kb=None):
    """Change lighting. Arguments left as None keep the keyboard's current value."""
    own = kb is None
    kb = kb or Keyboard()
    try:
        state = read_state(kb)
        backup("config", state.config)
        backup("colours", state.colours)
        if effect is not None:
            if not 0 <= effect < effect_count(state.config):
                raise DeviceError(f"effect 0x{effect:02x} is not supported by this keyboard")
            state.config[OFF_EFFECT] = effect
            state.config[OFF_CUSTOM] = 0
        e = state.effect
        if e == 0 or e >= effect_count(state.config):  # "off"/per-key: no parameter slot
            speed = brightness = colour = random = None
        p = OFF_MODE_PARAM + 2 * e
        if speed is not None:
            if not 1 <= speed <= 4:
                raise DeviceError("speed must be 1-4")
            state.config[p] = (speed << 4) | (state.config[p] & 0x0F)
        if brightness is not None:
            if not 0 <= brightness <= 4:
                raise DeviceError("brightness must be 0-4")
            state.config[p] = (state.config[p] & 0xF0) | brightness
        c = OFF_MODE_COLOR + 2 * e
        if random:
            state.config[c] = (state.config[c] & 0xF8) | RANDOM_SLOT
        elif colour is not None:
            slot = state.config[c] & 0x07
            if slot >= PALETTE_SLOTS:
                slot = 0
            state.config[c] = (state.config[c] & 0xF8) | slot
            o = DATA + e * 21 + slot * 3
            state.colours[o:o + 3] = bytes(colour)
        _commit(kb, state)
        return read_state(kb)
    finally:
        if own:
            kb.close()


def apply_perkey(colours, kb=None):
    """colours: {led_index: (r, g, b)}; unspecified keys are turned off."""
    own = kb is None
    kb = kb or Keyboard()
    try:
        state = read_state(kb)
        backup("config", state.config)
        page = bytearray(1024)
        for idx, (r, g, b) in colours.items():
            if not 0 <= idx < PLANE:
                raise DeviceError(f"LED index {idx} out of range")
            page[idx] = b
            page[PLANE + idx] = g
            page[2 * PLANE + idx] = r
        try:
            old = read_perkey(kb)
            backup("perkey", old)
            page[3 * PLANE:] = old[DATA + 3 * PLANE:]  # keep whatever follows the planes
        except OSError:
            pass
        kb.write_page(0x09, 0xBC, 0x40, page)
        time.sleep(WRITE_GAP)
        # Per-key mode = custom flag + effect 0x15 (verified on the K617). Effect
        # 0x15 has no parameter slot there: bytes 78/79 belong to the next block
        # and are never written.
        state.config[OFF_CUSTOM] = 1
        state.config[OFF_EFFECT] = PERKEY_EFFECT
        _commit(kb, state, write_colours=False)
    finally:
        if own:
            kb.close()


def restore(config_path, colours_path=None):
    """Write back a backup taken by this tool."""
    with Keyboard() as kb:
        current = read_state(kb)
        with open(config_path, "rb") as f:
            current.config = bytearray(f.read())
        if colours_path:
            with open(colours_path, "rb") as f:
                current.colours = bytearray(f.read())
        _commit(kb, current, write_colours=bool(colours_path))


def load_profile():
    path = os.path.join(CONFIG_DIR, "perkey.json")
    try:
        with open(path) as f:
            return {int(k): tuple(v) for k, v in json.load(f).items()}
    except (OSError, ValueError):
        return {}


def save_profile(colours):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(os.path.join(CONFIG_DIR, "perkey.json"), "w") as f:
        json.dump({str(k): list(v) for k, v in colours.items()}, f)
