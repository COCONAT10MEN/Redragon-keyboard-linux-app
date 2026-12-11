"""GTK4 / libadwaita GUI."""
import math
import subprocess
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango, PangoCairo  # noqa: E402

from . import drivers, k530pro, layout, lighting, profiles, remap  # noqa: E402
from .hidraw import DeviceError, Keyboard  # noqa: E402

APP_ID = "io.github.redragon_kb"
SERVICE = "redragon-kb-remap.service"

try:
    from evdev import ecodes
except ImportError:
    ecodes = None


def key_name(code):
    if ecodes is None:
        return k530pro.EVDEV_NAMES.get(code)
    n = ecodes.KEY.get(code)
    if isinstance(n, list):
        n = n[0]
    return n


def pretty(name):
    return name.removeprefix("KEY_").replace("LEFT", "L").replace("RIGHT", "R").title() if name else "?"


def run_async(fn, done=None, error=None):
    """Run fn in a thread; deliver result/exception on the GTK main loop."""
    def worker():
        try:
            res = fn()
        except Exception as ex:  # noqa: BLE001
            if error:
                GLib.idle_add(error, ex)
            return
        if done:
            GLib.idle_add(done, res)
    threading.Thread(target=worker, daemon=True).start()


def rgba_to_tuple(rgba):
    return tuple(round(c * 255) for c in (rgba.red, rgba.green, rgba.blue))


def tuple_to_rgba(t):
    c = Gdk.RGBA()
    c.red, c.green, c.blue, c.alpha = t[0] / 255, t[1] / 255, t[2] / 255, 1
    return c


# --------------------------------------------------------------------------- keyboard widget

class KeyboardView(Gtk.DrawingArea):
    """Draws the layout. Keys are selected by clicking or by dragging a box;
    Ctrl/Shift adds to the selection (multi-select views only)."""
    UNIT = 46
    PAD = 3

    def __init__(self, multi=True, model=None):
        super().__init__()
        self.multi = multi
        self.model = model  # None = the selected keyboard model
        self.reload_layout()
        self.selected = set()
        self.fill = {}      # key id -> (r, g, b)
        self.caption = {}   # key id -> small text under label
        self.on_select = None
        self.band = None    # (x0, y0, x1, y1) while drag-selecting
        if multi:
            drag = Gtk.GestureDrag()
            drag.connect("drag-begin", self._drag_begin)
            drag.connect("drag-update", self._drag_update)
            drag.connect("drag-end", self._drag_end)
            self.add_controller(drag)
        else:
            click = Gtk.GestureClick()
            click.connect("pressed", lambda g, n, x, y: self._click_at(x, y, False))
            self.add_controller(click)
        self.set_draw_func(self._draw)

    def reload_layout(self):
        self.keys = layout.keys(self.model)
        width = max(k.x + k.w for k in self.keys)
        self.set_content_width(int(width * self.UNIT) + 8)
        self.set_content_height(6 * self.UNIT + 8 + self.UNIT // 4)
        self.queue_draw()

    def _rect(self, k):
        y = k.row * self.UNIT + (self.UNIT // 4 if k.row > 0 else 0)
        return 4 + k.x * self.UNIT + self.PAD, 4 + y + self.PAD, k.w * self.UNIT - 2 * self.PAD, self.UNIT - 2 * self.PAD

    @staticmethod
    def _adding(gesture):
        state = gesture.get_current_event_state()
        return bool(state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK))

    def _drag_begin(self, gesture, x, y):
        self._drag_add = self._adding(gesture)
        self._drag_base = set(self.selected) if self._drag_add else set()
        self._drag_start = (x, y)

    def _drag_update(self, gesture, dx, dy):
        if self.band is None and abs(dx) < 4 and abs(dy) < 4:
            return  # still a click
        x0, y0 = self._drag_start
        self.band = (min(x0, x0 + dx), min(y0, y0 + dy), max(x0, x0 + dx), max(y0, y0 + dy))
        bx0, by0, bx1, by1 = self.band
        hit = set()
        for k in self.keys:
            rx, ry, rw, rh = self._rect(k)
            if rx < bx1 and rx + rw > bx0 and ry < by1 and ry + rh > by0:
                hit.add(k.id)
        self.selected = self._drag_base | hit
        self.queue_draw()

    def _drag_end(self, gesture, dx, dy):
        if self.band is None:
            self._click_at(*self._drag_start, self._drag_add)
            return
        self.band = None
        self.queue_draw()
        if self.on_select:
            self.on_select(self.selected_keys())

    def _click_at(self, x, y, add):
        hit = None
        for k in self.keys:
            rx, ry, rw, rh = self._rect(k)
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                hit = k
                break
        if hit is None:
            if not add:
                self.selected.clear()
        elif add:
            self.selected ^= {hit.id}
        else:
            self.selected = {hit.id}
        self.queue_draw()
        if self.on_select:
            self.on_select(self.selected_keys())

    def selected_keys(self):
        return [k for k in self.keys if k.id in self.selected]

    def select_all(self):
        self.selected = {k.id for k in self.keys}
        self.queue_draw()
        if self.on_select:
            self.on_select(self.selected_keys())

    @staticmethod
    def _text(cr, text, px, measure=False):
        lay = PangoCairo.create_layout(cr)
        font = Pango.FontDescription.from_string("Sans")
        font.set_absolute_size(px * Pango.SCALE)
        lay.set_font_description(font)
        lay.set_text(text, -1)
        if measure:
            _ink, logical = lay.get_pixel_extents()
            return logical.width, logical.height
        PangoCairo.show_layout(cr, lay)

    def _draw(self, area, cr, w, h):
        fg = self.get_color()
        for k in self.keys:
            x, y, kw, kh = self._rect(k)
            r = 6
            cr.new_sub_path()
            cr.arc(x + kw - r, y + r, r, -math.pi / 2, 0)
            cr.arc(x + kw - r, y + kh - r, r, 0, math.pi / 2)
            cr.arc(x + r, y + kh - r, r, math.pi / 2, math.pi)
            cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
            cr.close_path()
            col = self.fill.get(k.id)
            if col:
                cr.set_source_rgba(col[0] / 255, col[1] / 255, col[2] / 255, 1)
            else:
                cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.08)
            cr.fill_preserve()
            if k.id in self.selected:
                cr.set_source_rgba(0.21, 0.52, 0.89, 1)
                cr.set_line_width(3)
            else:
                cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.25)
                cr.set_line_width(1)
            cr.stroke()
            if col:
                lum = 0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]
                tc = (0, 0, 0) if lum > 140 else (1, 1, 1)
            else:
                tc = (fg.red, fg.green, fg.blue)
            cr.set_source_rgb(*tc)
            # Pango (not cairo's toy text API) so symbols like arrows get font fallback.
            cap = self.caption.get(k.id)
            lw, lh = self._text(cr, k.label, 11, measure=True)
            ly = y + (kh - lh) / 2 if not cap else y + kh / 2 - lh + 1
            cr.move_to(x + (kw - lw) / 2, ly)
            self._text(cr, k.label, 11)
            if cap:
                cw, ch = self._text(cr, cap, 9, measure=True)
                cr.move_to(x + (kw - cw) / 2, y + kh - ch - 3)
                self._text(cr, cap, 9)
        if self.band:
            x0, y0, x1, y1 = self.band
            cr.rectangle(x0, y0, x1 - x0, y1 - y0)
            cr.set_source_rgba(0.21, 0.52, 0.89, 0.15)
            cr.fill_preserve()
            cr.set_source_rgba(0.21, 0.52, 0.89, 0.9)
            cr.set_line_width(1)
            cr.stroke()


def scrolled(child):
    sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                            vscrollbar_policy=Gtk.PolicyType.NEVER)
    sw.set_child(child)
    return sw


# --------------------------------------------------------------------------- lighting page

class LightingPage(Adw.PreferencesPage):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.drv = win.drv
        effects = self.drv.effects()
        self.effect_ids = [k for k, _n in effects]
        self.effect_names = dict(effects)

        mgrp = Adw.PreferencesGroup()
        self.add(mgrp)
        self.model_ids = list(layout.MODELS)
        self.model = Adw.ComboRow(title="Keyboard model",
                                  model=Gtk.StringList.new([layout.MODELS[m][0] for m in self.model_ids]))
        self.model.set_selected(self.model_ids.index(layout.get_model()))
        self.model.connect("notify::selected", self._model_changed)
        mgrp.add(self.model)

        grp = Adw.PreferencesGroup(title="Effect",
                                   description="Changes are written to the keyboard's memory and persist.")
        self.add(grp)
        self.effect = Adw.ComboRow(title="Effect",
                                   model=Gtk.StringList.new([self.effect_names[k] for k in self.effect_ids]))
        grp.add(self.effect)

        self.random = Adw.SwitchRow(title="Random / multicolour")
        grp.add(self.random)

        colour_row = Adw.ActionRow(title="Colour")
        self.colour = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False),
                                            valign=Gtk.Align.CENTER)
        self.colour.set_rgba(tuple_to_rgba((255, 0, 0)))
        colour_row.add_suffix(self.colour)
        grp.add(colour_row)
        self.random.bind_property("active", colour_row, "sensitive",
                                  GObject.BindingFlags.INVERT_BOOLEAN)

        presets = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        swatches = [(255, 0, 0), (255, 128, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255),
                    (0, 0, 255), (255, 0, 255), (255, 255, 255)]
        # Display-wide provider above USER priority: desktop themes (~/.config/gtk-4.0/gtk.css)
        # otherwise repaint every button and the swatches all look the same.
        css = Gtk.CssProvider()
        css.load_from_string("".join(
            "button.rkb-swatch-%d { background: none; background-color: rgb(%d,%d,%d); "
            "min-width: 22px; min-height: 22px; border: 1px solid alpha(currentColor, 0.3); }" % (i, *rgb)
            for i, rgb in enumerate(swatches)))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        for i, rgb in enumerate(swatches):
            b = Gtk.Button(width_request=26, height_request=26, tooltip_text="#%02x%02x%02x" % rgb)
            b.add_css_class("circular")
            b.add_css_class(f"rkb-swatch-{i}")
            b.connect("clicked", lambda _b, c=rgb: self.colour.set_rgba(tuple_to_rgba(c)))
            presets.append(b)
        prow = Adw.ActionRow(title="Presets")
        prow.add_suffix(presets)
        grp.add(prow)

        self.speed = Adw.SpinRow.new_with_range(*self.drv.speed_range, 1)
        self.speed.set_title("Speed")
        grp.add(self.speed)
        self.brightness = Adw.SpinRow.new_with_range(*self.drv.brightness_range, 1)
        self.brightness.set_title("Brightness")
        grp.add(self.brightness)

        btns = Gtk.Box(spacing=12, halign=Gtk.Align.END, margin_top=12)
        read = Gtk.Button(label="Read from keyboard")
        read.connect("clicked", lambda *_: self.load())
        self.apply_btn = Gtk.Button(label="Apply")
        self.apply_btn.add_css_class("suggested-action")
        self.apply_btn.connect("clicked", self.apply)
        btns.append(read)
        btns.append(self.apply_btn)
        grp2 = Adw.PreferencesGroup()
        grp2.add(btns)
        self.add(grp2)

        rgrp = Adw.PreferencesGroup(title="Backups",
                                    description=f"Every write first saves the previous state to {lighting.BACKUP_DIR}")
        restore = Adw.ButtonRow(title="Restore first backup (state before this app's first change)")
        restore.connect("activated", self.restore_first)
        rgrp.add(restore)
        self.add(rgrp)

    def _model_changed(self, row, _p):
        layout.set_model(self.model_ids[row.get_selected()])
        self.win.layout_changed()

    def load(self):
        def done(st):
            if st["effect"] in self.effect_ids:
                self.effect.set_selected(self.effect_ids.index(st["effect"]))
            self.speed.set_value(max(self.drv.speed_range[0], st["speed"]))
            self.brightness.set_value(st["brightness"])
            self.random.set_active(st["random"])
            if st["colour"]:
                self.colour.set_rgba(tuple_to_rgba(st["colour"]))
            self.win.toast(f"{self.drv.title}: {st['effect_name']}")
        run_async(self.drv.read_state, done, self.win.error)

    def apply(self, *_):
        eff = self.effect_ids[self.effect.get_selected()]
        kwargs = dict(effect=eff, speed=int(self.speed.get_value()),
                      brightness=int(self.brightness.get_value()),
                      random=self.random.get_active() or None,
                      colour=None if self.random.get_active() else rgba_to_tuple(self.colour.get_rgba()))
        self.apply_btn.set_sensitive(False)

        def done(_):
            self.apply_btn.set_sensitive(True)
            self.win.toast("Lighting applied")
            self.win.changed()

        def err(ex):
            self.apply_btn.set_sensitive(True)
            self.win.error(ex)
        run_async(lambda: self.drv.apply(**kwargs), done, err)

    def restore_first(self, *_):
        def done(ok):
            if ok:
                self.win.toast("Restored")
                self.load()
                self.win.changed()
            else:
                self.win.toast("No backups yet")
        run_async(self.drv.restore_first, done, self.win.error)


# --------------------------------------------------------------------------- per-key page

class PerKeyPage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                         margin_start=18, margin_end=18, margin_top=18, margin_bottom=18)
        self.win = win
        self.kbd = KeyboardView()
        self.kbd.on_select = self._selected
        self.colours = win.drv.load_profile()  # led -> rgb
        self._sync_fill()
        self.append(Gtk.Label(label="Click or drag a box to select keys (hold Ctrl/Shift to add), pick a colour, Paint, "
                                    "then Apply.", xalign=0, wrap=True, css_classes=["dim-label"]))
        self.append(scrolled(self.kbd))

        bar = Gtk.Box(spacing=8)
        self.colour = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False))
        self.colour.set_rgba(tuple_to_rgba((0, 160, 255)))
        for label, cb in (("Select all", lambda *_: self.kbd.select_all()),
                          ("Paint", self.paint), ("Clear", self.clear)):
            b = Gtk.Button(label=label)
            b.connect("clicked", cb)
            bar.append(b)
            if label == "Select all":
                bar.append(self.colour)
        bar.append(Gtk.Box(hexpand=True))
        apply = Gtk.Button(label="Apply to keyboard", css_classes=["suggested-action"])
        apply.connect("clicked", self.apply)
        bar.append(apply)
        self.append(bar)

        # LED index calibration
        exp = Gtk.Expander(label="LED calibration (if a key lights the wrong LED)")
        cal = Gtk.Box(spacing=8, margin_top=8)
        self.cal_label = Gtk.Label(label="Select one key", xalign=0)
        self.cal_idx = Gtk.SpinButton.new_with_range(0, 125, 1)
        test = Gtk.Button(label="Light only this index")
        test.connect("clicked", self.test_led)
        save = Gtk.Button(label="Assign index to key")
        save.connect("clicked", self.assign_led)
        for w in (self.cal_label, Gtk.Label(label="LED index"), self.cal_idx, test, save):
            cal.append(w)
        exp.set_child(cal)
        self.append(exp)

    def _sync_fill(self):
        self.kbd.fill = {k.id: self.colours[k.led] for k in self.kbd.keys if k.led in self.colours}
        self.kbd.queue_draw()

    def _selected(self, keys):
        if len(keys) == 1:
            self.cal_label.set_label(f"Key '{keys[0].label}'")
            self.cal_idx.set_value(keys[0].led)
        else:
            self.cal_label.set_label("Select one key")

    def paint(self, *_):
        c = rgba_to_tuple(self.colour.get_rgba())
        for k in self.kbd.selected_keys():
            self.colours[k.led] = c
        self._sync_fill()

    def clear(self, *_):
        sel = self.kbd.selected_keys()
        for k in sel or self.kbd.keys:
            self.colours.pop(k.led, None)
        self._sync_fill()

    def apply(self, *_):
        self.win.drv.save_profile(self.colours)
        cols = dict(self.colours)
        def done(_):
            self.win.toast("Per-key colours applied")
            self.win.changed()
        run_async(lambda: self.win.drv.apply_perkey(cols), done, self.win.error)

    def test_led(self, *_):
        idx = int(self.cal_idx.get_value())
        run_async(lambda: self.win.drv.apply_perkey({idx: (255, 255, 255)}),
                  lambda _: self.win.toast(f"Only LED {idx} should be lit now"), self.win.error)

    def assign_led(self, *_):
        keys = self.kbd.selected_keys()
        if len(keys) != 1:
            self.win.toast("Select exactly one key")
            return
        ov = layout.load_overrides()
        ov[keys[0].id] = int(self.cal_idx.get_value())
        layout.save_overrides(ov)
        old = keys[0].led
        if old in self.colours:
            self.colours[int(self.cal_idx.get_value())] = self.colours.pop(old)
        self.kbd.reload_layout()
        self._sync_fill()
        self.win.toast(f"'{keys[0].label}' now uses LED {int(self.cal_idx.get_value())}")


# --------------------------------------------------------------------------- profiles

class ProfileBar(Gtk.Box):
    """Header-bar profile picker: choosing a profile writes it to the keyboard."""

    def __init__(self, win):
        super().__init__(spacing=4)
        self.win = win
        self.names = []
        self._guard = False
        self.dd = Gtk.DropDown(model=Gtk.StringList(), tooltip_text="Profile — picking one loads it onto the keyboard. "
                               "Changes you apply are saved into the selected profile.")
        self.dd.connect("notify::selected", self._picked)
        menu = Gio.Menu()
        group = Gio.SimpleActionGroup()
        for label, act, cb in (("New profile from current settings…", "new", self._new),
                               ("Rename…", "rename", self._rename),
                               ("Delete…", "delete", self._delete),
                               ("Import…", "import", self._import),
                               ("Export…", "export", self._export)):
            menu.append(label, "profile." + act)
            a = Gio.SimpleAction.new(act, None)
            a.connect("activate", lambda *_a, f=cb: f())
            group.add_action(a)
        win.insert_action_group("profile", group)
        self.menu_btn = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu, tooltip_text="Profile actions")
        self.append(self.dd)
        self.append(self.menu_btn)
        self.reload()

    @property
    def selected(self):
        i = self.dd.get_selected()
        return self.items[i] if i < len(self.items) else None

    def reload(self):
        self._guard = True
        self.names = profiles.list_profiles()
        act = profiles.active()
        # No active profile: a placeholder row stays selected, so picking any real profile loads it.
        self.items = self.names if act in self.names else [None] + self.names
        labels = [n or ("Choose a profile…" if self.names else "No profiles") for n in self.items]
        self.dd.set_model(Gtk.StringList.new(labels))
        self.dd.set_sensitive(bool(self.names))
        self.dd.set_selected(self.items.index(act) if act in self.names else 0)
        self._guard = False

    def ensure_default(self):
        """First run: turn the keyboard's current setup into a 'Default' profile."""
        if profiles.list_profiles() or drivers.detect() is None:
            return

        def make():
            profiles.save("Default", self.win.drv)
            profiles.set_active("Default")
        run_async(make, lambda _: self.reload(), lambda _ex: None)

    def _picked(self, *_):
        if self._guard or not self.selected or self.selected == profiles.active():
            return
        self.win.switch_profile(self.selected)

    def _ask_name(self, heading, initial, callback, ok_label="Save"):
        dlg = Adw.AlertDialog(heading=heading)
        entry = Gtk.Entry(text=initial, activates_default=True)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", ok_label)
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("ok")
        dlg.set_close_response("cancel")

        def resp(_d, r):
            if r != "ok":
                return
            name = entry.get_text().strip()
            try:
                profiles._path(name)
            except DeviceError as ex:
                self.win.error(ex)
                return
            callback(name)
        dlg.connect("response", resp)
        dlg.present(self.win)
        return dlg

    def _new(self):
        n = 1
        while f"Profile {n}" in profiles.list_profiles():
            n += 1

        def create(name):
            if name in profiles.list_profiles():
                self.win.error(DeviceError(f"a profile named '{name}' already exists"))
                return

            def work():
                profiles.save(name, self.win.drv)
                profiles.set_active(name)
            run_async(work, lambda _: (self.reload(), self.win.toast(f"Profile '{name}' created")), self.win.error)
        return self._ask_name("New profile", f"Profile {n}", create, "Create")

    def _rename(self):
        old = self.selected
        if not old:
            return None

        def go(new):
            if new == old:
                return
            try:
                profiles.rename(old, new)
            except (DeviceError, OSError) as ex:
                self.win.error(ex)
                return
            self.reload()
            self.win.toast(f"Renamed to '{new}'")
        return self._ask_name("Rename profile", old, go, "Rename")

    def _delete(self):
        name = self.selected
        if not name:
            return None
        dlg = Adw.AlertDialog(heading=f"Delete profile '{name}'?",
                              body="The keyboard keeps its current settings; only the saved profile is removed.")
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("delete", "Delete")
        dlg.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_close_response("cancel")

        def resp(_d, r):
            if r == "delete":
                profiles.delete(name)
                self.reload()
                self.win.toast(f"Deleted '{name}'")
        dlg.connect("response", resp)
        dlg.present(self.win)
        return dlg

    def _filter(self):
        f = Gtk.FileFilter(name="Keyboard profiles (*.json)")
        f.add_pattern("*.json")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(f)
        return store

    def _import(self):
        dlg = Gtk.FileDialog(title="Import profile", filters=self._filter())

        def done(d, res):
            try:
                path = d.open_finish(res).get_path()
            except GLib.Error:
                return  # cancelled
            try:
                name = profiles.import_file(path)
            except (DeviceError, OSError, ValueError) as ex:
                self.win.error(ex)
                return
            self.reload()
            self.win.toast(f"Imported '{name}' — pick it in the profile list to load it")
        dlg.open(self.win, None, done)

    def _export(self):
        name = self.selected
        if not name:
            return
        dlg = Gtk.FileDialog(title="Export profile", initial_name=name + ".json", filters=self._filter())

        def done(d, res):
            try:
                path = d.save_finish(res).get_path()
            except GLib.Error:
                return
            try:
                profiles.export_file(name, path)
            except OSError as ex:
                self.win.error(ex)
                return
            self.win.toast(f"Exported '{name}'")
        dlg.save(self.win, None, done)


# --------------------------------------------------------------------------- key capture

class KeyCaptureDialog(Adw.AlertDialog):
    """Captures a key or a chord (e.g. Ctrl+Shift+T) pressed while the dialog is open."""

    def __init__(self, title, callback):
        super().__init__(heading=title, body="Press a key or key combination…")
        self.callback = callback
        self.held, self.chord = [], []
        self.add_response("cancel", "Cancel")
        self.add_response("ok", "Use")
        self.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        self.set_response_enabled("ok", False)
        ctl = Gtk.EventControllerKey()
        ctl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        ctl.connect("key-pressed", self._down)
        ctl.connect("key-released", self._up)
        self.add_controller(ctl)
        self.connect("response", self._response)

    def _down(self, ctl, keyval, keycode, state):
        name = key_name(keycode - 8)
        if not name:
            return True
        if not self.held:
            self.chord = []
        if name not in self.held:
            self.held.append(name)
        if name not in self.chord:
            self.chord.append(name)
        self.set_body(" + ".join(pretty(n) for n in self.chord))
        self.set_response_enabled("ok", True)
        return True

    def _up(self, ctl, keyval, keycode, state):
        name = key_name(keycode - 8)
        if name in self.held:
            self.held.remove(name)

    def _response(self, _d, resp):
        if resp == "ok" and self.chord:
            self.callback(list(self.chord))


# --------------------------------------------------------------------------- on-board keymap (K530 Pro)

class OnboardKeysPage(Gtk.Box):
    """Remaps stored in the keyboard's own memory: they work on any computer and
    over the 2.4 GHz dongle, with no background service."""

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                         margin_start=18, margin_end=18, margin_top=18, margin_bottom=18)
        self.win = win
        self.keymap = None  # bytearray(504) once read
        self.macros = {}    # key slot -> (event bytes, mode, count, name or None)
        self.dirty = False
        self.append(Gtk.Label(
            label="These remaps are saved in the keyboard itself, so they also work over the 2.4 GHz "
                  "dongle and on other computers, with no background service. Click a key, choose "
                  "what it sends, then Apply. Macros come from the Macros tab (up to 10 keys, 64 key "
                  "events each). Fn is handled by the keyboard and cannot be remapped.",
            xalign=0, wrap=True, css_classes=["dim-label"]))
        self.kbd = KeyboardView(multi=False, model="k530pro")
        self.kbd.on_select = self._key_clicked
        self.append(scrolled(self.kbd))

        bar = Gtk.Box(spacing=8)
        read = Gtk.Button(label="Read from keyboard")
        read.connect("clicked", lambda *_: self.load())
        reset = Gtk.Button(label="Reset all to default")
        reset.connect("clicked", self._reset_all)
        bar.append(read)
        bar.append(reset)
        bar.append(Gtk.Box(hexpand=True))
        self.status = Gtk.Label(css_classes=["dim-label"])
        bar.append(self.status)
        self.apply_btn = Gtk.Button(label="Apply to keyboard", css_classes=["suggested-action"])
        self.apply_btn.connect("clicked", self._apply)
        bar.append(self.apply_btn)
        self.append(bar)

    def load(self):
        def read():
            with k530pro.K530Pro() as kb:
                return k530pro.read_keymap(kb), k530pro.read_macros(kb)

        def done(res):
            km, slots = res
            self.keymap, self.dirty, self.macros = km, False, {}
            record = k530pro.load_macro_record()
            for key in range(126):
                t, idx, mode, count = k530pro.entry(km, key)
                if t != k530pro.T_MACRO:
                    continue
                events = k530pro.decode_macro(slots[idx]) if idx < len(slots) else []
                if events:
                    self.macros[key] = (bytes(slots[idx][:3 * len(events)]), mode, count, None)
                elif key in record:
                    blob, _m, _c, name = record[key]
                    self.macros[key] = (blob, mode, count, name)
                else:  # set by another program; must be reassigned before Apply
                    self.macros[key] = (b"", mode, count, "unknown")
            self.refresh()
        run_async(read, done, self.win.error)

    def refresh(self):
        self.kbd.fill, self.kbd.caption = {}, {}
        if self.keymap is None:
            self.kbd.queue_draw()
            return
        changed = 0
        for k in self.kbd.keys:
            cur = k530pro.entry(self.keymap, k.led)
            if k.led == k530pro.FN_SLOT:
                self.kbd.fill[k.id] = (120, 120, 120)
                continue
            if cur == k530pro.entry(k530pro.DEFAULT_KEYMAP, k.led):
                continue
            changed += 1
            if cur == k530pro.DISABLED:
                self.kbd.fill[k.id] = (192, 28, 40)
            elif cur[0] == k530pro.T_MEDIA:
                self.kbd.fill[k.id] = (38, 162, 105)
            elif cur[0] == k530pro.T_MACRO:
                self.kbd.fill[k.id] = (145, 65, 172)
            else:
                self.kbd.fill[k.id] = (53, 132, 228)
            name = self.macros.get(k.led, (None,) * 4)[3] if cur[0] == k530pro.T_MACRO else None
            self.kbd.caption[k.id] = (name or k530pro.describe(cur))[:12]
        self.status.set_label(f"{changed} remapped" + (" · not applied yet" if self.dirty else ""))
        self.kbd.queue_draw()

    def _set(self, slot, value):
        k530pro.set_entry(self.keymap, slot, value)
        if value[0] != k530pro.T_MACRO:
            self.macros.pop(slot, None)
        self.dirty = True
        self.refresh()

    def _reset_all(self, *_):
        if self.keymap is None:
            return
        fn = k530pro.entry(self.keymap, k530pro.FN_SLOT)
        self.keymap = bytearray(k530pro.DEFAULT_KEYMAP)
        self.keymap[4 * k530pro.FN_SLOT:4 * k530pro.FN_SLOT + 4] = bytes(fn)
        self.macros = {}
        self.dirty = True
        self.refresh()

    def _apply(self, *_):
        if self.keymap is None:
            return
        data = bytes(self.keymap)
        macros = dict(self.macros)
        self.apply_btn.set_sensitive(False)

        def done(_):
            self.apply_btn.set_sensitive(True)
            self.dirty = False
            self.refresh()
            self.win.toast("Key assignments saved to the keyboard")
            self.win.changed()

        def err(ex):
            self.apply_btn.set_sensitive(True)
            self.win.error(ex)
        run_async(lambda: k530pro.write_keys(data, macros), done, err)

    def _key_clicked(self, keys):
        if not keys or self.keymap is None:
            return
        k = keys[0]
        if k.led == k530pro.FN_SLOT:
            self.win.toast("Fn is handled by the keyboard firmware")
            return
        cur = k530pro.entry(self.keymap, k.led)
        dlg = Adw.AlertDialog(heading=f"{k.label}", body=f"Now: {k530pro.describe(cur)}\nChoose what this key sends")
        for rid, label in (("cancel", "Cancel"), ("default", "Default"), ("disable", "Disable"),
                           ("media", "Media…"), ("macro", "Macro…"), ("key", "Key / combo…")):
            dlg.add_response(rid, label)
        dlg.set_response_appearance("key", Adw.ResponseAppearance.SUGGESTED)

        def resp(_d, r):
            if r == "macro":
                GLib.idle_add(self._pick_macro, k)
            elif r == "default":
                self._set(k.led, k530pro.entry(k530pro.DEFAULT_KEYMAP, k.led))
            elif r == "disable":
                self._set(k.led, k530pro.DISABLED)
            elif r == "key":
                def got(chord):
                    try:
                        self._set(k.led, k530pro.key_entry(chord))
                    except DeviceError as ex:
                        self.win.toast(str(ex))
                GLib.idle_add(lambda: KeyCaptureDialog(f"New key for {k.label}", got).present(self.win))
            elif r == "media":
                GLib.idle_add(self._pick_media, k)
        dlg.connect("response", resp)
        dlg.present(self.win)

    def _pick_macro(self, k):
        macros = self.win.remap.cfg.get("macros", {})
        names = sorted(macros)
        if not names:
            self.win.toast("Create a macro on the Macros tab first")
            return
        if k.led not in self.macros and len(self.macros) >= k530pro.MACRO_SLOTS:
            self.win.toast(f"The keyboard stores at most {k530pro.MACRO_SLOTS} macro keys")
            return
        dlg = Adw.AlertDialog(heading=f"Macro for {k.label}",
                              body="Stored on the keyboard; works without the remap service.")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        dd = Gtk.DropDown.new_from_strings(names)
        box.append(dd)
        held = Gtk.CheckButton(label="Repeat while the key is held")
        count_row = Gtk.Box(spacing=8)
        count_row.append(Gtk.Label(label="Repeat count"))
        count = Gtk.SpinButton.new_with_range(1, 255, 1)
        count_row.append(count)
        held.bind_property("active", count_row, "sensitive", GObject.BindingFlags.INVERT_BOOLEAN)
        box.append(held)
        box.append(count_row)
        dlg.set_extra_child(box)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Assign")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        def sel_changed(*_):
            count.set_value(macros[names[dd.get_selected()]].get("repeat", 1))
        dd.connect("notify::selected", sel_changed)
        sel_changed()

        def resp(_d, r):
            if r != "ok":
                return
            name = names[dd.get_selected()]
            mode = k530pro.M_HOLD if held.get_active() else k530pro.M_COUNT
            n = int(count.get_value())
            try:
                blob = k530pro.encode_macro(macros[name].get("steps", []))
                self._set(k.led, k530pro.macro_entry(0, mode, n))  # slot renumbered on Apply
            except DeviceError as ex:
                self.win.toast(str(ex))
                return
            self.macros[k.led] = (blob, mode, n, name)
            self.refresh()
        dlg.connect("response", resp)
        dlg.present(self.win)

    def _pick_media(self, k):
        usages = list(k530pro.MEDIA)
        dlg = Adw.AlertDialog(heading=f"Media key for {k.label}")
        dd = Gtk.DropDown.new_from_strings([k530pro.MEDIA[u] for u in usages])
        dlg.set_extra_child(dd)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Assign")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        def resp(_d, r):
            if r == "ok":
                self._set(k.led, k530pro.media_entry(usages[dd.get_selected()]))
        dlg.connect("response", resp)
        dlg.present(self.win)


# --------------------------------------------------------------------------- remap page

class RemapPage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                         margin_start=18, margin_end=18, margin_top=18, margin_bottom=18)
        self.win = win
        self.cfg = remap.load_config()

        svc = Adw.PreferencesGroup()
        self.svc_row = Adw.SwitchRow(title="Remap service",
                                     subtitle="Runs in the background and starts with your session")
        self.svc_row.set_active(self._svc_enabled())
        self.svc_row.connect("notify::active", self._toggle_service)
        svc.add(self.svc_row)
        self.layer_row = Adw.ActionRow(title="Layer 2 key",
                                       subtitle="Hold this key to use the Layer 2 mappings")
        self.layer_btn = Gtk.Button(valign=Gtk.Align.CENTER)
        self.layer_btn.connect("clicked", self._pick_layer_key)
        clear = Gtk.Button(icon_name="edit-clear-symbolic", valign=Gtk.Align.CENTER, tooltip_text="No layer key")
        clear.add_css_class("flat")
        clear.connect("clicked", lambda *_: self._set_layer_key(None))
        self.layer_row.add_suffix(self.layer_btn)
        self.layer_row.add_suffix(clear)
        svc.add(self.layer_row)
        self.kb_row = Adw.ActionRow(title="Keyboards", subtitle="Which keyboards the remaps apply to")
        kb_btn = Gtk.Button(label="Choose…", valign=Gtk.Align.CENTER)
        kb_btn.connect("clicked", self._choose_keyboards)
        self.kb_row.add_suffix(kb_btn)
        svc.add(self.kb_row)
        self.append(svc)

        top = Gtk.Box(spacing=8)
        self.layer_sw = Adw.ToggleGroup()
        self.layer_sw.add(Adw.Toggle(label="Base layer", name="base"))
        self.layer_sw.add(Adw.Toggle(label="Layer 2", name="layer2"))
        self.layer_sw.set_active_name("base")
        self.layer_sw.connect("notify::active-name", lambda *_: self.refresh())
        top.append(self.layer_sw)
        top.append(Gtk.Label(label="Click a key to change what it does. Fn is handled by the keyboard itself "
                                   "and cannot be remapped.", css_classes=["dim-label"], wrap=True, xalign=0,
                             hexpand=True))
        other = Gtk.Button(label="Other key…", tooltip_text="Remap a key that isn't drawn (media keys etc.)")
        other.connect("clicked", self._other_key)
        top.append(other)
        self.append(top)

        # Full-size view: compact boards also send F-keys, arrows, etc. through Fn.
        self.kbd = KeyboardView(multi=False, model="fullsize")
        self.kbd.on_select = self._key_clicked
        self.append(scrolled(self.kbd))
        self.refresh()

    @property
    def layer(self):
        return self.layer_sw.get_active_name() or "base"

    def _svc_enabled(self):
        return subprocess.run(["systemctl", "--user", "is-enabled", SERVICE],
                              capture_output=True, text=True).stdout.strip() == "enabled"

    def _toggle_service(self, row, _p):
        args = ["enable", "--now"] if row.get_active() else ["disable", "--now"]
        r = subprocess.run(["systemctl", "--user", *args, SERVICE], capture_output=True, text=True)
        if r.returncode:
            self.win.toast(f"systemctl failed: {r.stderr.strip()[:120]}")
        else:
            self.win.toast("Remap service " + ("started" if row.get_active() else "stopped"))

    def save(self):
        remap.save_config(self.cfg)
        subprocess.run(["systemctl", "--user", "kill", "-s", "HUP", SERVICE], capture_output=True)
        self.refresh()
        self.win.changed()

    def _kb_subtitle(self):
        names = [d.get("name", "?") for d in self.cfg.get("devices") or []]
        return ", ".join(names) if names else "None selected — remapping is inactive"

    def _choose_keyboards(self, *_):
        try:
            found = remap.list_keyboards()
        except ImportError:
            self.win.toast("python-evdev is not installed")
            return
        specs = self.cfg.get("devices") or []
        # keep selected-but-unplugged keyboards in the list
        for s in specs:
            if not any(remap.device_matches(k, s) for k in found):
                found.append({**s, "paths": []})
        dlg = Adw.AlertDialog(heading="Keyboards to remap",
                              body="Remaps and macros apply to the checked keyboards.")
        box = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        checks = []
        for k in found:
            row = Adw.ActionRow(title=GLib.markup_escape_text(k["name"]),
                                subtitle=f"{k['vendor']:04x}:{k['product']:04x}"
                                         + ("" if k["paths"] else " · not connected"))
            cb = Gtk.CheckButton(active=any(remap.device_matches(k, s) for s in specs),
                                 valign=Gtk.Align.CENTER)
            row.add_prefix(cb)
            row.set_activatable_widget(cb)
            box.append(row)
            checks.append((cb, k))
        dlg.set_extra_child(box)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Save")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        def resp(_d, r):
            if r == "ok":
                self.cfg["devices"] = [{"vendor": k["vendor"], "product": k["product"], "name": k["name"]}
                                       for cb, k in checks if cb.get_active()]
                self.save()
        dlg.connect("response", resp)
        dlg.present(self.win)

    def _other_key(self, *_):
        def got(chord):
            name = chord[-1]
            self._edit_key(pretty(name), name)
        KeyCaptureDialog("Press the key to remap", got).present(self.win)

    def refresh(self):
        self.kb_row.set_subtitle(GLib.markup_escape_text(self._kb_subtitle()))
        lk = self.cfg.get("layer_key")
        self.layer_btn.set_label(pretty(lk) if lk else "None")
        m = self.cfg["layers"].get(self.layer, {})
        self.kbd.fill, self.kbd.caption = {}, {}
        for k in self.kbd.keys:
            if k.code and k.code == lk:
                self.kbd.fill[k.id] = (120, 120, 120)
                self.kbd.caption[k.id] = "layer"
            a = m.get(k.code) if k.code else None
            if not a:
                continue
            if a["type"] == "key":
                self.kbd.fill[k.id] = (53, 132, 228)
                self.kbd.caption[k.id] = "+".join(pretty(n) for n in a["keys"])[:12]
            elif a["type"] == "macro":
                self.kbd.fill[k.id] = (145, 65, 172)
                self.kbd.caption[k.id] = a.get("name", "")[:12]
            elif a["type"] == "disabled":
                self.kbd.fill[k.id] = (192, 28, 40)
                self.kbd.caption[k.id] = "off"
        self.kbd.queue_draw()

    def _pick_layer_key(self, *_):
        KeyCaptureDialog("Layer 2 key", lambda ch: self._set_layer_key(ch[-1])).present(self.win)

    def _set_layer_key(self, name):
        self.cfg["layer_key"] = name
        self.save()

    def _key_clicked(self, keys):
        if not keys:
            return
        k = keys[0]
        if not k.code:
            self.win.toast("This key is handled by the keyboard firmware")
            return
        self._edit_key(k.label, k.code)

    def _edit_key(self, label, code):
        k = type("K", (), {"label": label, "code": code})
        m = self.cfg["layers"].setdefault(self.layer, {})
        cur = m.get(code)
        dlg = Adw.AlertDialog(heading=f"{k.label} ({'Base' if self.layer == 'base' else 'Layer 2'})",
                              body="Choose what this key does" + (
                                  f"\nNow: {self._describe(cur)}" if cur else ""))
        for rid, label in (("cancel", "Cancel"), ("default", "Default"), ("disable", "Disable"),
                           ("macro", "Macro…"), ("key", "Key / combo…")):
            dlg.add_response(rid, label)
        dlg.set_response_appearance("key", Adw.ResponseAppearance.SUGGESTED)

        def resp(_d, r):
            if r == "default":
                m.pop(k.code, None)
                self.save()
            elif r == "disable":
                m[k.code] = {"type": "disabled"}
                self.save()
            elif r == "key":
                def got(chord):
                    m[k.code] = {"type": "key", "keys": chord}
                    self.save()
                GLib.idle_add(lambda: KeyCaptureDialog(f"New action for {k.label}", got).present(self.win))
            elif r == "macro":
                GLib.idle_add(self._pick_macro, k, m)
        dlg.connect("response", resp)
        dlg.present(self.win)

    @staticmethod
    def _describe(a):
        if a["type"] == "key":
            return " + ".join(pretty(n) for n in a["keys"])
        if a["type"] == "macro":
            return f"macro '{a.get('name')}'"
        return "disabled"

    def _pick_macro(self, k, m):
        names = sorted(self.cfg["macros"])
        if not names:
            self.win.toast("Create a macro on the Macros tab first")
            return
        dlg = Adw.AlertDialog(heading=f"Macro for {k.label}")
        dd = Gtk.DropDown.new_from_strings(names)
        dlg.set_extra_child(dd)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Assign")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        def resp(_d, r):
            if r == "ok":
                m[k.code] = {"type": "macro", "name": names[dd.get_selected()]}
                self.save()
        dlg.connect("response", resp)
        dlg.present(self.win)


# --------------------------------------------------------------------------- macros page

STEP_HELP = ("One step per line:\n"
             "  text Hello world     type text (US layout)\n"
             "  tap KEY_ENTER        press and release a key\n"
             "  down KEY_LEFTCTRL    hold a key\n"
             "  up KEY_LEFTCTRL      release a key\n"
             "  delay 100            wait (milliseconds)")


def steps_to_text(steps):
    out = []
    for s in steps:
        (k, v), = s.items()
        out.append(f"{k} {v}")
    return "\n".join(out)


def text_to_steps(text):
    steps = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        cmd, _, arg = line.lstrip().partition(" ")
        if cmd == "delay":
            steps.append({"delay": int(arg)})
        elif cmd in ("tap", "down", "up"):
            name = arg.strip().upper()
            if not name.startswith("KEY_"):
                name = "KEY_" + name
            if ecodes and name not in ecodes.ecodes:
                raise ValueError(f"line {n}: unknown key {arg.strip()}")
            steps.append({cmd: name})
        elif cmd == "text":
            steps.append({"text": arg})
        else:
            raise ValueError(f"line {n}: unknown step '{cmd}'")
    return steps


class MacrosPage(Gtk.Paned):
    def __init__(self, win, remap_page):
        super().__init__(position=240, margin_start=18, margin_end=18, margin_top=18, margin_bottom=18)
        self.win, self.rp = win, remap_page
        self.current = None
        self.recording = None

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_end=12)
        self.listbox = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self._row_selected)
        left.append(Gtk.ScrolledWindow(child=self.listbox, vexpand=True))
        lb = Gtk.Box(spacing=6)
        add = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="New macro")
        add.connect("clicked", self._new)
        rm = Gtk.Button(icon_name="list-remove-symbolic", tooltip_text="Delete macro")
        rm.connect("clicked", self._delete)
        lb.append(add)
        lb.append(rm)
        left.append(lb)
        self.set_start_child(left)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_start=12)
        grp = Adw.PreferencesGroup()
        self.name = Adw.EntryRow(title="Name")
        self.repeat = Adw.SpinRow.new_with_range(1, 100, 1)
        self.repeat.set_title("Repeat")
        grp.add(self.name)
        grp.add(self.repeat)
        right.append(grp)
        self.buf = Gtk.TextBuffer()
        tv = Gtk.TextView(buffer=self.buf, monospace=True, top_margin=8, left_margin=8, bottom_margin=8)
        right.append(Gtk.Frame(child=Gtk.ScrolledWindow(child=tv, vexpand=True)))
        right.append(Gtk.Label(label=STEP_HELP, xalign=0, css_classes=["dim-label", "monospace"]))
        rb = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        self.rec_btn = Gtk.ToggleButton(label="Record keys")
        self.rec_btn.connect("toggled", self._record_toggled)
        save = Gtk.Button(label="Save macro", css_classes=["suggested-action"])
        save.connect("clicked", self._save)
        rb.append(self.rec_btn)
        rb.append(save)
        right.append(rb)
        self.editor = right
        self.set_end_child(right)

        ctl = Gtk.EventControllerKey()
        ctl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        ctl.connect("key-pressed", lambda c, kv, kc, st: self._rec(kc, "down"))
        ctl.connect("key-released", lambda c, kv, kc, st: self._rec(kc, "up"))
        win.add_controller(ctl)
        self.refresh()

    @property
    def cfg(self):
        return self.rp.cfg

    def refresh(self, select=None):
        while (row := self.listbox.get_row_at_index(0)) is not None:
            self.listbox.remove(row)
        for n in sorted(self.cfg["macros"]):
            row = Adw.ActionRow(title=n)
            row.macro = n
            self.listbox.append(row)
            if n == select:
                self.listbox.select_row(row)
        self.editor.set_sensitive(self.current is not None)

    def _row_selected(self, lb, row):
        if row is None:
            return
        self.current = row.macro
        m = self.cfg["macros"][row.macro]
        self.name.set_text(row.macro)
        self.repeat.set_value(m.get("repeat", 1))
        self.buf.set_text(steps_to_text(m.get("steps", [])))
        self.editor.set_sensitive(True)

    def _new(self, *_):
        i = 1
        while f"macro{i}" in self.cfg["macros"]:
            i += 1
        name = f"macro{i}"
        self.cfg["macros"][name] = {"repeat": 1, "steps": []}
        self.current = name
        self.rp.save()
        self.refresh(select=name)

    def _delete(self, *_):
        if not self.current:
            return
        self.cfg["macros"].pop(self.current, None)
        for layer in self.cfg["layers"].values():
            for code in [c for c, a in layer.items() if a.get("name") == self.current]:
                del layer[code]
        self.current = None
        self.rp.save()
        self.refresh()

    def _save(self, *_):
        if not self.current:
            return
        try:
            steps = text_to_steps(self.buf.get_text(self.buf.get_start_iter(), self.buf.get_end_iter(), False))
        except ValueError as ex:
            self.win.toast(str(ex))
            return
        new = self.name.get_text().strip() or self.current
        if new != self.current:
            if new in self.cfg["macros"]:
                self.win.toast("A macro with that name exists")
                return
            self.cfg["macros"].pop(self.current)
            for layer in self.cfg["layers"].values():
                for a in layer.values():
                    if a.get("type") == "macro" and a.get("name") == self.current:
                        a["name"] = new
        self.cfg["macros"][new] = {"repeat": int(self.repeat.get_value()), "steps": steps}
        self.current = new
        self.rp.save()
        self.refresh(select=new)
        self.win.toast("Macro saved")

    def _record_toggled(self, btn):
        if btn.get_active():
            self.recording = {"steps": [], "t": None}
            btn.set_label("Stop recording")
            self.win.toast("Recording — type the sequence, then click Stop")
        else:
            steps = self.recording["steps"] if self.recording else []
            self.recording = None
            btn.set_label("Record keys")
            if steps:
                text = self.buf.get_text(self.buf.get_start_iter(), self.buf.get_end_iter(), False)
                self.buf.set_text((text + "\n" if text.strip() else "") + steps_to_text(steps))

    def _rec(self, keycode, kind):
        if not self.recording:
            return False
        name = key_name(keycode - 8)
        if not name:
            return True
        now = time.monotonic()
        if self.recording["t"] is not None:
            ms = int((now - self.recording["t"]) * 1000)
            if ms >= 20:
                self.recording["steps"].append({"delay": ms})
        self.recording["t"] = now
        st = self.recording["steps"]
        if kind == "up" and st and st[-1] == {"down": name}:
            st[-1] = {"tap": name}  # down immediately followed by up
        elif kind == "up" and len(st) >= 2 and st[-2] == {"down": name} and "delay" in st[-1]:
            st[-2:] = [{"tap": name}]
        else:
            st.append({kind: name})
        return True


# --------------------------------------------------------------------------- window

class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Redragon Keyboard", default_width=1180, default_height=720)
        self.toasts = Adw.ToastOverlay()
        self.drv = drivers.current()
        if self.drv.model and layout.get_model() != self.drv.model:
            layout.set_model(self.drv.model)  # use the connected board's layout
        stack = Adw.ViewStack()
        self.lighting = LightingPage(self)
        stack.add_titled_with_icon(self.lighting, "lighting", "Lighting", "display-brightness-symbolic")
        self.perkey = PerKeyPage(self)
        stack.add_titled_with_icon(self.perkey, "perkey", "Per-key", "applications-graphics-symbolic")
        self.onboard = None
        if self.drv.has_onboard_keymap:
            self.onboard = OnboardKeysPage(self)
            stack.add_titled_with_icon(self.onboard, "onboard", "Keys (on-board)", "input-keyboard-symbolic")
            GLib.idle_add(self.onboard.load)
        rp = self.remap = RemapPage(self)
        stack.add_titled_with_icon(rp, "remap", "Remap (software)", "preferences-desktop-keyboard-shortcuts-symbolic")
        self.macros_page = MacrosPage(self, rp)
        stack.add_titled_with_icon(self.macros_page, "macros", "Macros", "media-record-symbolic")
        self.switching = False
        self.profile_bar = ProfileBar(self)

        header = Adw.HeaderBar(title_widget=Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE))
        header.pack_start(self.profile_bar)
        tv = Adw.ToolbarView(content=stack)
        tv.add_top_bar(header)
        self.toasts.set_child(tv)
        self.set_content(self.toasts)
        if ecodes is None:
            self.toast("python-evdev missing: remapping/macros need 'sudo pacman -S python-evdev'")
        GLib.idle_add(self.lighting.load)
        GLib.idle_add(self.profile_bar.ensure_default)

    def changed(self):
        """Something was applied: keep the active profile in step (like the vendor app)."""
        if self.switching or not profiles.active():
            return
        run_async(lambda: profiles.autosave(self.drv), None,
                  lambda ex: self.toast(f"Profile not updated: {ex}"))

    def switch_profile(self, name):
        self.switching = True
        self.profile_bar.set_sensitive(False)

        def done(_):
            self.switching = False
            self.profile_bar.set_sensitive(True)
            self.profile_bar.reload()
            self.reload_pages()
            self.toast(f"Profile '{name}' loaded")

        def err(ex):
            self.switching = False
            self.profile_bar.set_sensitive(True)
            self.profile_bar.reload()
            self.reload_pages()
            self.error(ex)
        run_async(lambda: profiles.apply(name, self.drv), done, err)

    def reload_pages(self):
        self.lighting.load()
        self.perkey.colours = self.drv.load_profile()
        self.perkey._sync_fill()
        if self.onboard:
            self.onboard.load()
        self.remap.cfg = remap.load_config()
        self.remap.refresh()
        self.macros_page.current = None
        self.macros_page.refresh()

    def layout_changed(self):
        self.perkey.kbd.reload_layout()
        self.perkey._sync_fill()
        self.remap.kbd.reload_layout()
        self.remap.refresh()

    def toast(self, msg):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(msg), timeout=4))

    def error(self, ex):
        msg = str(ex) if isinstance(ex, DeviceError) else f"{type(ex).__name__}: {ex}"
        dlg = Adw.AlertDialog(heading="Keyboard error", body=msg)
        dlg.add_response("ok", "OK")
        dlg.present(self)


def main():
    Gtk.Window.set_default_icon_name(APP_ID)  # installed by install.sh
    app = Adw.Application(application_id=APP_ID)
    app.connect("activate", lambda a: (a.get_active_window() or Window(a)).present())
    return app.run([])
