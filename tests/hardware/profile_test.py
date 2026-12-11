"""End-to-end test of profiles in the redragon-kb GUI against a connected K530 Pro.

Builds the real window, drives it through its own widgets, handlers and dialogs
(dialogs are answered by emitting their "response" signal), then checks what
actually reached the keyboard. Saves a PNG of every tab to OUT.

Run from the repository root:  python3 -B tests/hardware/profile_test.py OUT_DIR

WARNING: writes to the keyboard and to ~/.config/redragon-kb (see tests/hardware/README.md).
"""
import os
import sys
import time
import traceback

sys.path.insert(0, os.getcwd())
import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from redragon_kb import gui, k530pro, layout, remap  # noqa: E402

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
results, errors, toasts, dialogs, exc = [], [], [], [], []
macro_pages = []

# --- hooks: capture dialogs, toasts, error popups, uncaught exceptions
_present = Adw.AlertDialog.present


def _hook_present(self, parent=None):
    dialogs.append(self)
    if self.get_heading() == "Keyboard error":
        errors.append(self.get_body())
    return _present(self, parent)


Adw.AlertDialog.present = _hook_present
_mp_init = gui.MacrosPage.__init__


def _hook_mp(self, *a):
    _mp_init(self, *a)
    macro_pages.append(self)


gui.MacrosPage.__init__ = _hook_mp
sys.excepthook = lambda t, v, tb: exc.append("".join(traceback.format_exception(t, v, tb)))


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""), flush=True)


def answer(dlg, response):
    dlg.emit("response", response)
    dlg.force_close()


def last_dialog():
    return dialogs[-1] if dialogs else None


def shot(widget, name):
    w, h = widget.get_width(), widget.get_height()
    if w <= 0 or h <= 0:
        return
    paint = Gtk.WidgetPaintable.new(widget)
    snap = Gtk.Snapshot()
    paint.snapshot(snap, w, h)
    node = snap.to_node()
    if node is None:
        return
    tex = widget.get_native().get_renderer().render_texture(node, None)
    tex.save_to_png(os.path.join(OUT, name + ".png"))


def _walk(w):
    c = w.get_first_child()
    while c is not None:
        yield c
        yield from _walk(c)
        c = c.get_next_sibling()


def hw():
    return k530pro.read_state()


def key_by_label(view, label, row=None):
    for k in view.keys:
        if k.label == label and (row is None or k.row == row):
            return k
    raise KeyError(label)


def click_key(view, label, row=None):
    k = key_by_label(view, label, row)
    view.selected = {k.id}
    view.on_select([k])
    return k


def script(win, stack):
    B, L, O, R = win.profile_bar, win.lighting, win.onboard, win.remap
    from redragon_kb import profiles
    yield 3.0
    check("profiles: first run creates 'Default' from the keyboard",
          profiles.list_profiles() == ["Default"] and profiles.active() == "Default", str(profiles.list_profiles()))
    check("profiles: header shows Default", B.selected == "Default")
    default_km = k530pro.read_keymap()
    default_light = hw()

    # new profile "Gaming", then change things: each Apply should land in Gaming
    B._new()
    d = last_dialog()
    d.get_extra_child().set_text("Gaming")
    answer(d, "ok")
    yield 1.0
    check("profiles: New creates and selects 'Gaming'", B.selected == "Gaming" and profiles.active() == "Gaming")
    stack.set_visible_child_name("lighting")
    L.effect.set_selected(L.effect_ids.index(0x0F))
    L.random.set_active(False)
    L.colour.set_rgba(gui.tuple_to_rgba((255, 0, 0)))
    L.speed.set_value(1)
    L.brightness.set_value(4)
    L.apply_btn.emit("clicked")
    yield 1.5
    # software macro + remap, and on-board Caps->Esc, \ -> macro
    stack.set_visible_child_name("macros")
    M = macro_pages[0]
    M._new()
    yield 0.2
    M.name.set_text("abc")
    M.buf.set_text("text abc")
    M._save()
    R.cfg["layers"]["base"]["KEY_F1"] = {"type": "key", "keys": ["KEY_F2"]}
    R.save()
    yield 0.8
    stack.set_visible_child_name("onboard")
    click_key(O.kbd, "Caps")
    answer(last_dialog(), "key")
    yield 0.2
    c = last_dialog()
    c.chord = ["KEY_ESC"]
    answer(c, "ok")
    click_key(O.kbd, "\\")
    answer(last_dialog(), "macro")
    yield 0.2
    md = last_dialog()
    dd = md.get_extra_child().get_first_child()
    names = [dd.get_model().get_string(i) for i in range(dd.get_model().get_n_items())]
    dd.set_selected(names.index("abc"))
    answer(md, "ok")
    O.apply_btn.emit("clicked")
    yield 2.0
    g = profiles.load("Gaming")
    check("profiles: lighting change autosaved into Gaming",
          g["lighting"] == {"effect": 0x0F, "speed": 1, "brightness": 4, "random": False, "colour": [255, 0, 0]}, str(g["lighting"]))
    check("profiles: on-board keys + macro autosaved", k530pro.entry(bytes.fromhex(g["keymap"]), 3) == (0, 0, 0x29, 0)
          and "80" in g["macros"], str(g.get("macros")))
    check("profiles: software remap autosaved", g["remap"]["layers"]["base"].get("KEY_F1") and "abc" in g["remap"]["macros"])
    check("profiles: Default untouched", profiles.load("Default")["lighting"]["effect"] == default_light["effect"])
    shot(win, "7-profile-gaming")

    # switch to Default via the header dropdown
    B.dd.set_selected(B.items.index("Default"))
    yield 3.0
    st, km = hw(), k530pro.read_keymap()
    check("profiles: switching to Default restores its lighting",
          (st["effect"], st["speed"], st["brightness"]) == (default_light["effect"], default_light["speed"], default_light["brightness"]), str(st))
    check("profiles: switching to Default restores its keymap", km == default_km)
    check("profiles: switching to Default restores software remap", "KEY_F1" not in remap.load_config()["layers"]["base"])
    check("profiles: pages reloaded (Lighting shows Default's effect, Remap has no F1)",
          L.effect_ids[L.effect.get_selected()] == default_light["effect"] and "KEY_F1" not in R.cfg["layers"]["base"])
    check("profiles: Default still active after switching, no autosave loop", profiles.active() == "Default")

    # back to Gaming
    B.dd.set_selected(B.items.index("Gaming"))
    yield 3.0
    st, km = hw(), k530pro.read_keymap()
    check("profiles: switching to Gaming restores Steady red",
          (st["effect"], st["colour"], st["speed"], st["brightness"]) == (0x0F, (255, 0, 0), 1, 4), str(st))
    check("profiles: switching to Gaming restores Caps->Esc and the \\ macro",
          k530pro.entry(km, 3) == (0, 0, 0x29, 0) and k530pro.entry(km, 80)[0] == k530pro.T_MACRO)
    check("profiles: on-board tab shows the macro after switching", O.macros.get(80, (0, 0, 0, ""))[3] == "abc", str(O.macros.get(80)))
    check("profiles: software remap back", "KEY_F1" in remap.load_config()["layers"]["base"])

    # rename, export, delete, import
    B._rename()
    d = last_dialog()
    d.get_extra_child().set_text("FPS")
    answer(d, "ok")
    yield 0.3
    check("profiles: rename keeps it active", profiles.list_profiles() == ["Default", "FPS"] and profiles.active() == "FPS"
          and B.selected == "FPS")
    exp = os.path.join(OUT, "FPS.json")
    profiles.export_file("FPS", exp)
    B._delete()
    answer(last_dialog(), "delete")
    yield 0.3
    check("profiles: delete", profiles.list_profiles() == ["Default"] and profiles.active() is None)
    check("profiles: after deleting the active one, header asks to choose", B.selected is None and B.items == [None, "Default"])
    name = profiles.import_file(exp)
    B.reload()
    check("profiles: import", name == "FPS" and "FPS" in B.names)
    profiles.save("Default", win.drv, profiles.load("Default"))
    shot(win, "8-profile-menu")
    B.dd.set_selected(B.items.index("Default"))
    yield 3.0
    check("profiles: back on Default", hw()["effect"] == default_light["effect"] and k530pro.read_keymap() == default_km)
    check("no error dialogs", not errors, " | ".join(errors))
    check("no uncaught exceptions", not exc, "\n".join(exc))
    print("TOASTS:", toasts, flush=True)


def main():
    app = Adw.Application(application_id="io.github.redragon_kb.test",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)

    def activate(a):
        win = gui.Window(a)
        orig_toast = win.toast
        win.toast = lambda m: (toasts.append(m), orig_toast(m))
        win.present()
        stack = win.lighting.get_ancestor(Adw.ViewStack)
        gen = script(win, stack)

        def step():
            try:
                delay = next(gen)
            except StopIteration:
                passed = sum(ok for _n, ok, _d in results)
                print(f"\n{passed}/{len(results)} passed", flush=True)
                a.quit()
                return False
            except Exception:
                exc.append(traceback.format_exc())
                print("SCRIPT CRASH\n" + exc[-1], flush=True)
                a.quit()
                return False
            GLib.timeout_add(int(delay * 1000), step)
            return False
        GLib.timeout_add(500, step)

    app.connect("activate", activate)
    app.run([])


main()
