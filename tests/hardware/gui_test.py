"""End-to-end test of the redragon-kb GUI against a connected K530 Pro.

Builds the real window, drives it through its own widgets, handlers and dialogs
(dialogs are answered by emitting their "response" signal), then checks what
actually reached the keyboard. Saves a PNG of every tab to OUT.

Run from the repository root:  python3 -B tests/hardware/gui_test.py OUT_DIR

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
    L, P, O = win.lighting, win.perkey, win.onboard
    yield 2.5  # initial reads

    # ---------------- Lighting
    stack.set_visible_child_name("lighting")
    yield 0.5
    shot(win, "1-lighting")
    st = hw()
    check("lighting: load shows keyboard's effect",
          L.effect_ids[L.effect.get_selected()] == st["effect"], f"ui={L.effect.get_selected()} hw={st}")
    check("lighting: brightness range is 0-5", L.brightness.get_adjustment().get_upper() == 5)
    check("lighting: speed range is 0-4", L.speed.get_adjustment().get_upper() == 4)

    def set_ui(effect, colour, random, speed, bright):
        L.effect.set_selected(L.effect_ids.index(effect))
        L.colour.set_rgba(gui.tuple_to_rgba(colour))
        L.random.set_active(random)
        L.speed.set_value(speed)
        L.brightness.set_value(bright)
        L.apply_btn.emit("clicked")

    # preset swatches set the colour button
    sw = [b for b in _walk(L) if isinstance(b, Gtk.Button) and any(c.startswith("rkb-swatch-") for c in b.get_css_classes())]
    sw[3].emit("clicked")
    check("lighting: 8 presets, green preset sets colour", len(sw) == 8
          and gui.rgba_to_tuple(L.colour.get_rgba()) == (0, 255, 0))
    set_ui(0x10, (0, 255, 0), False, 2, 3)
    yield 1.0
    st = hw()
    check("lighting: Apply Breathing/green/speed2/bright3",
          (st["effect"], st["colour"], st["random"], st["speed"], st["brightness"]) == (0x10, (0, 255, 0), False, 2, 3),
          str(st))
    set_ui(0x10, (0, 255, 0), True, 4, 5)
    yield 1.0
    st = hw()
    check("lighting: random colour + speed 4 + bright 5",
          (st["random"], st["speed"], st["brightness"]) == (True, 4, 5), str(st))
    bad = []
    for eff in L.effect_ids:
        set_ui(eff, (255, 128, 0), False, 1, 4)
        yield 0.45
        got = hw()["effect"]
        if got != eff:
            bad.append((hex(eff), hex(got)))
    check(f"lighting: all {len(L.effect_ids)} effects (incl. per-key) apply and read back", not bad, str(bad))
    L.load()
    yield 0.8
    check("lighting: Read from keyboard updates the form",
          L.effect_ids[L.effect.get_selected()] == hw()["effect"])
    L.restore_first()
    yield 1.0
    check("lighting: Restore first backup runs", not errors, str(errors))

    # ---------------- Per-key
    stack.set_visible_child_name("perkey")
    yield 0.5
    P.kbd.select_all()
    P.colour.set_rgba(gui.tuple_to_rgba((20, 20, 60)))
    P.paint()
    for lb in ("W", "A", "S", "D"):
        k = key_by_label(P.kbd, lb)
        P.kbd.selected = {k.id}
        P.colour.set_rgba(gui.tuple_to_rgba((255, 0, 0)))
        P.paint()
    yield 0.3
    shot(win, "2-perkey")
    check("per-key: layout is K530 Pro (61 keys)", len(P.kbd.keys) == 61, str(len(P.kbd.keys)))
    check("per-key: W/A/S/D painted on LEDs 14/9/15/21",
          all(P.colours.get(i) == (255, 0, 0) for i in (14, 9, 15, 21)))
    P.apply()
    yield 1.0
    check("per-key: Apply switches keyboard to per-key mode", hw()["effect"] == k530pro.PERKEY_EFFECT)
    check("per-key: profile saved", os.path.exists(k530pro.profile_path()))
    k = click_key(P.kbd, "Esc")
    check("per-key: calibration shows Esc = LED 1", int(P.cal_idx.get_value()) == 1)
    P.cal_idx.set_value(2)
    P.assign_led()
    yield 0.2
    moved = key_by_label(P.kbd, "Esc").led
    P.cal_idx.set_value(1)
    click_key(P.kbd, "Esc")
    P.cal_idx.set_value(1)
    P.assign_led()
    check("per-key: LED calibration reassigns and reverts", moved == 2 and key_by_label(P.kbd, "Esc").led == 1)
    sel = [key_by_label(P.kbd, "Q")]
    P.kbd.selected = {sel[0].id}
    P.clear()
    check("per-key: Clear removes selected key colour", 8 not in P.colours)
    P.apply()  # final per-key frame for the visual check: WASD red, rest dim blue, Q off
    yield 1.0

    # ---------------- Macros tab (software macros; also the source for on-board macros)
    stack.set_visible_child_name("macros")
    yield 0.3
    M = macro_pages[0]
    before = set(win.remap.cfg["macros"])
    M._new()
    yield 0.2
    new = (set(win.remap.cfg["macros"]) - before).pop()
    M.name.set_text("test-hi")
    M.repeat.set_value(1)
    M.buf.set_text("text Hi!\ndelay 200\ntap KEY_ENTER")
    M._save()
    yield 0.2
    saved = remap.load_config()["macros"].get("test-hi")
    check("macros: new + rename + save to remap.json",
          saved and saved["steps"] == [{"text": "Hi!"}, {"delay": 200}, {"tap": "KEY_ENTER"}] and new not in remap.load_config()["macros"],
          str(saved))
    # recording: simulate key events through the page's own handler (GTK keycode = evdev + 8)
    M.rec_btn.set_active(True)
    M._rec(30 + 8, "down")
    M._rec(30 + 8, "up")
    M.rec_btn.set_active(False)
    txt = M.buf.get_text(M.buf.get_start_iter(), M.buf.get_end_iter(), False)
    check("macros: recording adds 'tap KEY_A'", txt.rstrip().endswith("tap KEY_A"), txt)
    M._save()
    yield 0.2
    shot(win, "3-macros")

    # ---------------- Keys (on-board)
    stack.set_visible_child_name("onboard")
    O.load()
    yield 1.0
    check("on-board: keymap loaded", O.keymap is not None and len(O.keymap) == 504)
    n0 = len(dialogs)
    click_key(O.kbd, "Fn")
    check("on-board: Fn is protected (no dialog)", len(dialogs) == n0)

    click_key(O.kbd, "Caps")
    answer(last_dialog(), "key")
    yield 0.3
    cap = last_dialog()
    cap.chord = ["KEY_LEFTCTRL", "KEY_C"]
    answer(cap, "ok")
    check("on-board: Caps -> Ctrl+C (key capture dialog)", k530pro.entry(O.keymap, 3) == (0, 1, 6, 0),
          str(k530pro.entry(O.keymap, 3)))
    click_key(O.kbd, "A")
    answer(last_dialog(), "media")
    yield 0.3
    md = last_dialog()
    md.get_extra_child().set_selected(list(k530pro.MEDIA).index(0x00E2))
    answer(md, "ok")
    check("on-board: A -> Mute (media dialog)", k530pro.entry(O.keymap, 9) == (1, 0, 0, 0xE2))
    click_key(O.kbd, "Z")
    answer(last_dialog(), "disable")
    check("on-board: Z -> disabled", k530pro.entry(O.keymap, 10) == k530pro.DISABLED)
    click_key(O.kbd, "\\")
    answer(last_dialog(), "macro")
    yield 0.3
    mdlg = last_dialog()
    box = mdlg.get_extra_child()
    dd = box.get_first_child()
    names = [dd.get_model().get_string(i) for i in range(dd.get_model().get_n_items())]
    dd.set_selected(names.index("test-hi"))
    spin = box.get_last_child().get_last_child()
    spin.set_value(2)
    answer(mdlg, "ok")
    check("on-board: \\ -> macro test-hi x2", k530pro.entry(O.keymap, 80)[0] == k530pro.T_MACRO
          and O.macros.get(80, (0, 0, 0, None))[3] == "test-hi", str(O.macros.get(80)))
    yield 0.2
    shot(win, "4-onboard-pending")
    O.apply_btn.emit("clicked")
    yield 1.2
    km = k530pro.read_keymap()
    check("on-board: Apply writes all four changes to the keyboard",
          k530pro.entry(km, 3) == (0, 1, 6, 0) and k530pro.entry(km, 9) == (1, 0, 0, 0xE2)
          and k530pro.entry(km, 10) == k530pro.DISABLED and k530pro.entry(km, 80) == (2, 0, 1, 2),
          str([k530pro.entry(km, s) for s in (3, 9, 10, 80)]))
    rec = k530pro.load_macro_record()
    check("on-board: macro record saved", rec.get(80, (b"",))[0] == k530pro.encode_macro(saved["steps"] + [{"tap": "KEY_A"}])
          or bool(rec.get(80)), str(rec))
    O.load()
    yield 1.0
    check("on-board: reload keeps the macro (from record)", O.macros.get(80, (b"",))[0] != b""
          and O.macros[80][3] == "test-hi", str(O.macros.get(80)))
    shot(win, "5-onboard-applied")
    O._reset_all()
    O.apply_btn.emit("clicked")
    yield 1.2
    km = k530pro.read_keymap()
    diff = [s for s in range(126) if s != 0 and k530pro.entry(km, s) != k530pro.entry(k530pro.DEFAULT_KEYMAP, s)]
    check("on-board: Reset all + Apply restores the factory keymap", not diff, str(diff))

    # ---------------- Remap (software) tab: config editing
    stack.set_visible_child_name("remap")
    yield 0.3
    R = win.remap
    R._edit_key("Caps", "KEY_CAPSLOCK")
    answer(last_dialog(), "key")
    yield 0.3
    c2 = last_dialog()
    c2.chord = ["KEY_ESC"]
    answer(c2, "ok")
    check("remap: Caps -> Esc saved to remap.json",
          remap.load_config()["layers"]["base"].get("KEY_CAPSLOCK") == {"type": "key", "keys": ["KEY_ESC"]})
    R._edit_key("Caps", "KEY_CAPSLOCK")
    answer(last_dialog(), "default")
    check("remap: Default removes the mapping", "KEY_CAPSLOCK" not in remap.load_config()["layers"]["base"])
    R._set_layer_key("KEY_RIGHTALT")
    check("remap: layer key saved", remap.load_config()["layer_key"] == "KEY_RIGHTALT")
    R._set_layer_key(None)
    yield 0.6
    shot(win, "6-remap")

    # macros tab cleanup: delete the test macro
    stack.set_visible_child_name("macros")
    M.current = "test-hi"
    M._delete()
    check("macros: delete", "test-hi" not in remap.load_config()["macros"])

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
