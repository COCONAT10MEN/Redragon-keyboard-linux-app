"""Pick the protocol for the connected keyboard.

Several boards share USB id 258a:0049 but speak different dialects, so the
choice is made from the vendor interface's report descriptor.
"""
import glob
import os

from . import k530pro, lighting
from .hidraw import DeviceError, Keyboard, find_device


class K617:
    """K617 / K614 / K618 / KS82-B ... (paged config, reports 5 and 6)."""
    id = "k617"
    title = "K617-family"
    model = None  # keep the user's layout choice
    speed_range = (1, 4)
    brightness_range = (0, 4)
    has_onboard_keymap = False

    def effects(self):
        return [(k, n) for k, n in lighting.EFFECTS.items() if k != lighting.PERKEY_EFFECT]

    def read_state(self):
        with Keyboard() as kb:
            st = lighting.read_state(kb)
        return {"effect": st.effect, "effect_name": lighting.EFFECTS.get(st.effect, "?"),
                "speed": st.speed(), "brightness": st.brightness(),
                "random": st.slot() == lighting.RANDOM_SLOT, "colour": st.colour()}

    def apply(self, **kw):
        lighting.apply(**kw)

    def apply_perkey(self, colours):
        lighting.apply_perkey(colours)

    def load_profile(self):
        return lighting.load_profile()

    def save_profile(self, colours):
        lighting.save_profile(colours)

    def restore_first(self):
        files = sorted(glob.glob(os.path.join(lighting.BACKUP_DIR, "*-config.bin")))
        if not files:
            return False
        col = files[0].replace("-config.bin", "-colours.bin")
        lighting.restore(files[0], col if os.path.exists(col) else None)
        return True


class K530Pro:
    """K530 Pro (firmware 17.13): reports 0x09 / 0x0A / 0x0B."""
    id = "k530pro"
    title = "K530 Pro"
    model = "k530pro"
    speed_range = (0, k530pro.SPEED_MAX)
    brightness_range = (0, k530pro.BRIGHTNESS_MAX)
    has_onboard_keymap = True

    def effects(self):
        # Per-key custom is listed too (the vendor app's "customize"): selecting it
        # shows the per-key colours stored on the keyboard.
        return list(k530pro.EFFECTS.items())

    def read_state(self):
        return k530pro.read_state()

    def apply(self, **kw):
        k530pro.apply(**kw)

    def apply_perkey(self, colours):
        k530pro.apply_perkey(colours)

    def load_profile(self):
        return k530pro.load_profile()

    def save_profile(self, colours):
        k530pro.save_profile(colours)

    def restore_first(self):
        path = k530pro.first_lighting_backup()
        if not path:
            return False
        k530pro.restore_lighting(path)
        return True


def detect():
    """Driver for the connected keyboard, or None if none is connected."""
    try:
        path = find_device()
    except DeviceError:
        return None
    return K530Pro() if k530pro.detect(path) else K617()


def current():
    return detect() or K617()
