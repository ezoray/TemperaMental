"""The keys area (Docs/test-plan/drafts/keys.json), part 2: Setup › Keys (the list, changing keys, clashes, keys kept
over a restart), tooltips that name keys, and the file buttons, which have none. Part 1 is checks_keys.py."""

import json
import subprocess
import time

from common import out_monitor
from drive import DOMAIN
from keys_helpers import (press, click_seen, says, quiet, not_said, wait_until, open_keys, key_button, key_text,
                          key_classes, reset_shown, scroll_to, click_key, clash_lines, clash_buttons, under_row, all_keys,
                          changed_rows, capture, rebind, tooltip_after, history)
from plan import check

TAP, STOP, LOOP, COPY = "PlaybackTap", "PlaybackStop", "PlaybackLoop", "CreateCopy"

# the list as the plan gives it: (heading, [(row name, shown name, default key)])
LIST = [
    ("PLAYBACK", [("PlaybackPlayPause", "Play / pause", "Space"), ("PlaybackStop", "Stop", "B"), ("PlaybackLoop", "Loop", "N"),
                  ("PlaybackReverse", "Direction", "M"), ("PlaybackMinusBpm", "BPM down", "["),
                  ("PlaybackPlusBpm", "BPM up", "]"), ("PlaybackLoopStart", "Loop start", ","),
                  ("PlaybackLoopEnd", "Loop end", "."), ("PlaybackLoopClear", "All frames", "/"), ("PlaybackTap", "Tap", "P"),
                  ("PlaybackClick", "Click", "Shift+P")]),
    ("PAGES", [("PageCompose", "Compose", "F1"), ("PagePlay", "Play", "F2"), ("PageTransform", "Transform", "F3"),
               ("PageRecord", "Record", "F4"), ("PageSound", "Sound", "F5"), ("PageSetup", "Setup", "F6")]),
    ("DRAW", [("EmitterBlue", "Blue", "1"), ("EmitterRed", "Red", "2"), ("EmitterYellow", "Yellow", "3"),
              ("EmitterGreen", "Green", "4")]),
    ("FRAMES", [("SelectStart", "Start", "Z"), ("SelectPrevious", "Previous", "X"), ("SelectNext", "Next", "C"),
                ("SelectEnd", "End", "V"), ("CreateNew", "New", "K"), ("CreateDuplicate", "Duplicate", "J"),
                ("CreateClear", "Clear", "L"), ("CreateDelete", "Delete", "Backspace"), ("CreateCopy", "Copy", "Cmd+C"),
                ("CreatePaste", "Paste", "Cmd+V"), ("CreateDeleteAll", "Delete all", "Cmd+Backspace")]),
    ("EDIT", [("EditUndo", "Undo", "Cmd+Z"), ("EditRedo", "Redo", "Cmd+Shift+Z"), ("EditErase", "Erase", "O"),
              ("EditClearColour", "Clear colour", "Shift+L"), ("EditMoveEarlier", "Move earlier", "Shift+X"),
              ("EditMoveLater", "Move later", "Shift+C")]),
    ("RECORD", [("TransformRecord", "Record", "Y"), ("TakesEarlier", "Earlier take", "-"), ("TakesLater", "Later take", "=")]),
    ("TRANSFORM", [("TransformShift", "Shift", "T"), ("TransformSwap", "Swap", "R"), ("TransformRotate", "Rotate", "E"),
                   ("TransformFlip", "Flip", "W"), ("TransformRandom", "Random", "Q"), ("TransformLatch", "Latch", "G"),
                   ("TransformWrap", "Wrap", "H"), ("TransformOverlap", "Overlap", "I"), ("TransformReset", "Reset", "U"),
                   ("DirectionUp", "Up", "S"), ("DirectionDown", "Down", "D"), ("DirectionLeft", "Left", "A"),
                   ("DirectionRight", "Right", "F"),
                   ("TransformEmitterBlue", "Blue", "Shift+1"), ("TransformEmitterRed", "Red", "Shift+2"),
                   ("TransformEmitterYellow", "Yellow", "Shift+3"), ("TransformEmitterGreen", "Green", "Shift+4")]),
    ("MUTE", [("MuteBlue", "Blue", "Option+1"), ("MuteRed", "Red", "Option+2"), ("MuteYellow", "Yellow", "Option+3"),
              ("MuteGreen", "Green", "Option+4")]),
]
DEFAULTS = {row: key for _, rows in LIST for row, _, key in rows}


def waiting(app, row):
    return key_text(app, row) == "Press a key…" and "key--waiting" in key_classes(app, row)


def amber(app, row):
    return "key--changed" in key_classes(app, row)


def key_state(app, row):
    return "%s %r%s" % (row, key_text(app, row), " amber" if amber(app, row) else "") + (" ↺" if reset_shown(app, row) else "")


def plain(app, ev, row, want, what):
    """A row's key reads want, not amber and without ↺."""
    ok = key_text(app, row) == want and not amber(app, row) and not reset_shown(app, row)
    return ev.expect(ok, what, key_state(app, row))


def changed(app, ev, row, want, what):
    ok = key_text(app, row) == want and amber(app, row) and reset_shown(app, row)
    return ev.expect(ok, what, key_state(app, row))


def tap_now_9(app, ev):
    seen = rebind(app, TAP, "9")
    ev.expect(key_text(app, TAP) == "9", "(step) Tap's key is now 9", key_state(app, TAP))
    return seen


def clash_under(app, ev, row, text, what, buttons=True):
    lines = clash_lines(app)
    ok = len(lines) == 1 and lines[0]["text"] == text and under_row(app, row, lines[0]["rect"])
    if buttons:
        ok = ok and sorted(clash_buttons(app)) == ["Cancel", "Swap"]
    ev.expect(ok, what, "clash lines %r, buttons %r" % ([l["text"] for l in lines], clash_buttons(app)))


def tooltip(app, ev, want, what=None, under=None, **target):
    text, rect = tooltip_after(app, **target)
    ev.equal(text, want, what or "the tooltip reads “%s”" % want)
    if under:
        r = app.one(**under)["rect"] if isinstance(under, dict) else under
        # under the control, or above it where the window's bottom edge leaves no room (UiRoot.PlaceTooltip)
        ok = rect is not None and (abs(rect[1] - (r[1] + r[3] + 6)) <= 1.5 or abs(r[1] - (rect[1] + rect[3]) - 6) <= 1.5)
        ev.expect(ok, "(placing) the tooltip sits right under the control, or right above it at the window's bottom edge",
                  "tooltip %r, control %r" % (rect, r))
    return text, rect


# =====================================================================================================================
# mac-keys-list: Setup › Keys
# =====================================================================================================================

def column_of(x, xs):
    return min(range(len(xs)), key=lambda i: abs(xs[i] - x))


@check("keys-150")
def keys_150(app, midi, ev):
    open_keys(app)
    heads = [e for e in app.tree(all=True) if "key-group" in e["cls"].split()]
    xs = sorted({round(e["rect"][0]) for e in heads})
    cols = [[] for _ in xs]
    for e in sorted(heads, key=lambda e: e["rect"][1]):
        cols[column_of(e["rect"][0], xs)].append(e.get("text"))
    ev.equal(cols, [["PLAYBACK", "PAGES", "DRAW"], ["FRAMES", "EDIT", "RECORD"], ["TRANSFORM", "MUTE"]],
             "the first column has PLAYBACK, PAGES and DRAW; the second FRAMES, EDIT and RECORD; the third TRANSFORM and MUTE")


def list_in_order(app):
    """The list as shown: each column top to bottom, as [(heading, [names])]."""
    tree = app.tree(all=True)
    items = [e for e in tree if "key-group" in e["cls"].split() or "key-name" in e["cls"].split()]
    xs = sorted({round(e["rect"][0]) for e in items if "key-group" in e["cls"].split()})
    out = []
    for i in range(len(xs)):
        col = sorted([e for e in items if column_of(e["rect"][0], xs) == i], key=lambda e: e["rect"][1])
        for e in col:
            if "key-group" in e["cls"].split():
                out.append((e.get("text"), []))
            elif out:
                out[-1][1].append(e.get("text"))
    return out


@check("keys-151")
def keys_151(app, midi, ev):
    open_keys(app)
    shown = list_in_order(app)
    want = [(h, [n for _, n, _ in rows]) for h, rows in LIST]
    ev.equal(sum(len(r) for _, r in shown), 62, "62 rows")
    for (h, names), got in zip(want, shown + [None] * (len(want) - len(shown))):
        ev.equal(got, (h, names), "%s: %s" % (h.capitalize(), ", ".join(names)))
    # scrolling through: the last row of each column comes into view
    view = app.one(name="KeyScroll")["rect"]
    seen_all = []
    for row in ("EmitterGreen", "CreateDeleteAll", "TransformRecord", "MuteGreen"):
        scroll_to(app, row)
        r = key_button(app, row)["rect"]
        seen_all.append(r[1] >= view[1] - 1 and r[1] + r[3] <= view[1] + view[3] + 1)
    ev.expect(all(seen_all), "(scrolling) every row can be scrolled into view", seen_all)


@check("keys-152")
def keys_152(app, midi, ev):
    open_keys(app)
    keys = all_keys(app)
    for h, rows in LIST:
        got = [keys.get(r) for r, _, _ in rows]
        ev.equal(got, [k for _, _, k in rows], "%s: %s" % (h.capitalize(), ", ".join(k for _, _, k in rows)))
    amber_rows, undo_rows = changed_rows(app)
    ev.expect(not amber_rows and not undo_rows, "no key is amber and no ↺ shows", "amber %r, ↺ %r" % (amber_rows, undo_rows))


@check("keys-153")
def keys_153(app, midi, ev):
    open_keys(app)
    want = ("Click a key, then press the new one, with Shift, Cmd or Option if you like. Escape cancels; ↺ puts a key "
            "back. Changed keys are amber.")
    ev.equal(app.text("KeysHelp"), want, "the line above the list reads “%s”" % want)


@check("keys-155")
def keys_155(app, midi, ev):
    open_keys(app)
    scroll_to(app, TAP)
    seen = click_seen(app, name=TAP + "KeyButton")
    ev.expect(waiting(app, TAP), "Tap's key reads “Press a key…”, marked as waiting", key_state(app, TAP))
    says(ev, seen, "Press a key for Tap. Escape cancels")


@check("keys-156")
def keys_156(app, midi, ev):
    open_keys(app)
    seen = rebind(app, TAP, "9")
    changed(app, ev, TAP, "9", "Tap's key reads 9, in amber, with ↺ beside it")
    says(ev, seen, "Tap is now 9")


@check("keys-157")
def keys_157(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    app.page("Compose")
    says(ev, press(app, "9"), "Tap again to set the BPM")


@check("keys-158")
def keys_158(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    app.page("Compose")
    before = app.text("BpmValue")
    seen = press(app, "p")
    quiet(ev, seen)
    ev.equal(app.text("BpmValue"), before, "the tempo doesn't change")


@check("keys-159")
def keys_159(app, midi, ev):
    open_keys(app)
    click_key(app, TAP)
    capture(app, "shift")
    ev.expect(waiting(app, TAP), "Tap's key still reads “Press a key…”", key_state(app, TAP))


@check("keys-160")
def keys_160(app, midi, ev):
    open_keys(app)
    seen = rebind(app, TAP, "shift+option+k")
    ev.expect(key_text(app, TAP) == "Shift+Option+K" and amber(app, TAP), "Tap's key reads “Shift+Option+K”, in amber",
              key_state(app, TAP))
    says(ev, seen, "Tap is now Shift+Option+K")


@check("keys-161")
def keys_161(app, midi, ev):
    open_keys(app)
    rebind(app, TAP, "shift+option+k")
    ev.expect(key_text(app, TAP) == "Shift+Option+K", "(step) Tap's key is Shift+Option+K", key_state(app, TAP))
    app.page("Compose")
    says(ev, press(app, "shift+option+k"), "Tap again to set the BPM")


@check("keys-162")
def keys_162(app, midi, ev):
    open_keys(app)
    seen = rebind(app, COPY, "cmd+shift+c")
    ev.expect(key_text(app, COPY) == "Cmd+Shift+C" and amber(app, COPY), "Copy's key reads “Cmd+Shift+C”, in amber",
              key_state(app, COPY))
    says(ev, seen, "Copy is now Cmd+Shift+C")


@check("keys-163")
def keys_163(app, midi, ev):
    open_keys(app)
    rebind(app, COPY, "cmd+shift+c")
    ev.expect(key_text(app, COPY) == "Cmd+Shift+C", "(step) Copy's key is Cmd+Shift+C", key_state(app, COPY))
    app.page("Compose")
    first = press(app, "cmd+c")
    second = press(app, "cmd+shift+c")
    copied = (first.logged.count("Frame copied"), second.logged.count("Frame copied"))
    ev.expect(copied == (0, 1), "only one “Frame copied” message appears, after Cmd+Shift+C",
              "after Cmd+C %r; after Cmd+Shift+C %r" % (first.logged, second.logged))


@check("keys-164")
def keys_164(app, midi, ev):
    open_keys(app)
    before = all_keys(app)
    click_key(app, TAP)
    seen = capture(app, "esc")
    plain(app, ev, TAP, "P", "Tap's key reads P again, not amber, with no ↺")
    amber_rows, undo_rows = changed_rows(app)
    ev.expect(all_keys(app) == before and not amber_rows and not undo_rows, "nothing changes",
              "changed keys %r; amber %r; ↺ %r; %r" % ({k: v for k, v in all_keys(app).items() if before.get(k) != v},
                                                    amber_rows, undo_rows, seen))


@check("keys-165")
def keys_165(app, midi, ev):
    open_keys(app)
    click_key(app, TAP)
    app.click(name="KeysHelp")
    app.wait(frames=3)
    ev.expect(key_text(app, TAP) == "P" and not amber(app, TAP), "Tap's key reads P again, not amber", key_state(app, TAP))
    # and it no longer waits: a key pressed now is no new key for Tap
    press(app, "9")
    ev.equal(key_text(app, TAP), "P", "(added) a key pressed after the click doesn't become Tap's key")


@check("keys-166")
def keys_166(app, midi, ev):
    open_keys(app)
    click_key(app, TAP)
    ev.expect(waiting(app, TAP), "(step) Tap's key waits", key_state(app, TAP))
    click_key(app, TAP)
    ev.equal(key_text(app, TAP), "P", "Tap's key reads P again")
    press(app, "9")
    ev.equal(key_text(app, TAP), "P", "(added) it no longer waits: 9 pressed now changes nothing")


@check("keys-167")
def keys_167(app, midi, ev):
    open_keys(app)
    click_key(app, TAP)
    click_key(app, STOP)
    ev.expect(waiting(app, STOP) and key_text(app, TAP) == "P", "Stop's key reads “Press a key…” and Tap's reads P",
              "%s; %s" % (key_state(app, STOP), key_state(app, TAP)))


@check("keys-168")
def keys_168(app, midi, ev):
    open_keys(app)
    out_monitor(app)
    click_key(app, TAP)
    seen = capture(app, "space")
    app.wait(seconds=0.5)
    ev.expect(app.one(name="PlayPause").get("text") == "► Play" and "Playing" not in seen.logged,
              "nothing plays (► Play stays)", "%r; transport %r" % (seen, app.one(name="PlayPause").get("text")))
    clash_under(app, ev, TAP, "Space is Play / pause's key",
                "a red line under Tap's row reads “Space is Play / pause's key”, with Swap and Cancel")


@check("keys-169")
def keys_169(app, midi, ev):
    open_keys(app)
    click_key(app, TAP)
    capture(app, "f6")
    ev.expect(app.seg_value("SetupSectionSeg") == "Keys" and app.exists(name="SetupKeys"), "the Keys section stays shown",
              "section switch %r" % app.seg_value("SetupSectionSeg"))
    clash_under(app, ev, TAP, "F6 is the Setup page's key", "a red line under Tap's row reads “F6 is the Setup page's key”",
                buttons=False)


def refused(app, ev, chord, typed):
    open_keys(app)
    click_key(app, TAP)
    seen = capture(app, typed)
    says(ev, seen, "%s belongs to macOS, so Tap stays P" % chord)
    ev.expect(key_text(app, TAP) == "P" and not amber(app, TAP), "Tap's key reads P, not amber", key_state(app, TAP))
    ev.note("the driver's keyboard reaches only the app, so macOS itself never saw %s" % chord)


@check("keys-170")
def keys_170(app, midi, ev):
    refused(app, ev, "Cmd+Q", "cmd+q")


@check("keys-171")
def keys_171(app, midi, ev):
    refused(app, ev, "Cmd+H", "cmd+h")


@check("keys-172")
def keys_172(app, midi, ev):
    refused(app, ev, "Cmd+M", "cmd+m")


@check("keys-173")
def keys_173(app, midi, ev):
    refused(app, ev, "Cmd+Tab", "cmd+tab")


@check("keys-174")
def keys_174(app, midi, ev):
    open_keys(app)
    click_key(app, TAP)
    seen = capture(app, "p")
    says(ev, seen, "Tap is already P")
    ev.expect(key_text(app, TAP) == "P" and not amber(app, TAP), "Tap's key reads P, not amber", key_state(app, TAP))


def clash_n(app, ev):
    open_keys(app)
    click_key(app, TAP)
    return capture(app, "n")


@check("keys-175")
def keys_175(app, midi, ev):
    clash_n(app, ev)
    ev.expect(key_text(app, TAP) == "N" and "key--clash" in key_classes(app, TAP), "Tap's key reads N in red",
              "%s; classes %r" % (key_state(app, TAP), key_classes(app, TAP)))
    clash_under(app, ev, TAP, "N is Loop's key", "a red line under Tap's row reads “N is Loop's key”, with Swap and Cancel")


@check("keys-176")
def keys_176(app, midi, ev):
    clash_n(app, ev)
    seen = click_seen(app, text="Swap", cls="btn--tiny")
    app.wait(frames=3)
    ev.expect(key_text(app, TAP) == "N" and amber(app, TAP) and reset_shown(app, TAP) and
              key_text(app, LOOP) == "P" and amber(app, LOOP) and reset_shown(app, LOOP),
              "Tap's key reads N and Loop's reads P, both amber with ↺", "%s; %s" % (key_state(app, TAP), key_state(app, LOOP)))
    ev.equal(clash_lines(app), [], "the red line is gone")
    says(ev, seen, "Tap is now N, and Loop is P")


@check("keys-177")
def keys_177(app, midi, ev):
    clash_n(app, ev)
    app.click(text="Swap", cls="btn--tiny")
    app.wait(frames=3)
    ev.expect(key_text(app, LOOP) == "P", "(step) Loop's key is P", key_state(app, LOOP))
    app.page("Compose")
    press(app, "p")
    ev.equal(app.seg_value("LoopSeg"), "On", "Compose › Playback › Loop shows On")


@check("keys-178")
def keys_178(app, midi, ev):
    clash_n(app, ev)
    seen = click_seen(app, text="Cancel", cls="btn--tiny")
    app.wait(frames=3)
    ev.expect(key_text(app, TAP) == "P" and key_text(app, LOOP) == "N", "Tap's key reads P, Loop's N",
              "%s; %s" % (key_state(app, TAP), key_state(app, LOOP)))
    ev.equal(clash_lines(app), [], "the red line is gone")
    says(ev, seen, "Key change cancelled")


@check("keys-179")
def keys_179(app, midi, ev):
    clash_n(app, ev)
    click_key(app, STOP)
    ev.equal(clash_lines(app), [], "the red line under Tap's row is gone")
    ev.equal(key_text(app, TAP), "P", "Tap's key reads P")
    ev.expect(waiting(app, STOP), "Stop's reads “Press a key…”", key_state(app, STOP))


def clash_named(app, ev, typed, want):
    open_keys(app)
    click_key(app, TAP)
    capture(app, typed)
    lines = clash_lines(app)
    ev.equal([l["text"] for l in lines], [want], "the red line reads “%s”" % want)


@check("keys-180")
def keys_180(app, midi, ev):
    clash_named(app, ev, "1", "1 is Draw Blue's key")


@check("keys-181")
def keys_181(app, midi, ev):
    clash_named(app, ev, "shift+1", "Shift+1 is Transform Blue's key")


@check("keys-182")
def keys_182(app, midi, ev):
    clash_named(app, ev, "option+1", "Option+1 is Mute Blue's key")


@check("keys-183")
def keys_183(app, midi, ev):
    clash_named(app, ev, "y", "Y is Record's key")


@check("keys-184")
def keys_184(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    seen = click_seen(app, name=TAP + "KeyReset")
    app.wait(frames=3)
    plain(app, ev, TAP, "P", "Tap's key reads P, not amber, and its ↺ is hidden")
    says(ev, seen, "Tap is back to P")


@check("keys-185")
def keys_185(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    rebind(app, LOOP, "p")
    ev.expect(key_text(app, LOOP) == "P", "(step) Loop's key is P", key_state(app, LOOP))
    seen = click_seen(app, name=TAP + "KeyReset")
    app.wait(frames=3)
    ev.expect(key_text(app, TAP) == "P" and not amber(app, TAP) and key_text(app, LOOP) == "9" and amber(app, LOOP),
              "Tap's key reads P (not amber) and Loop's reads 9 (amber)", "%s; %s" % (key_state(app, TAP), key_state(app, LOOP)))
    says(ev, seen, "Tap is back to P, and Loop is 9")


def all_default(app, ev, what):
    keys = all_keys(app)
    wrong = {r: k for r, k in keys.items() if DEFAULTS.get(r) != k}
    amber_rows, undo_rows = changed_rows(app)
    ev.expect(not wrong and not amber_rows and not undo_rows and len(keys) == 62, what,
              "not default %r; amber %r; ↺ %r" % (wrong, amber_rows, undo_rows))


@check("keys-186")
def keys_186(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    rebind(app, COPY, "cmd+shift+c")
    seen = click_seen(app, name="ResetAllKeys")
    app.wait(frames=3)
    all_default(app, ev, "every key shows its default; none is amber and no ↺ shows")
    says(ev, seen, "Every key is back to its default")


def quit_and_start(app, ev):
    ev.note("“Quit the app (Cmd+Q)”: the driver's keyboard doesn't reach macOS, so the app was quit through the driver "
            "(Application.Quit, as the menu's Quit does) and started again with its saved settings")
    app.restart()


def setup_tab_after_start(app, ev):
    """Plan correction: the app reopens on the page it was left on, Setup here, and a click on the tab of the page
    already shown steps to the next section (Keys → Log) by design, so the tab is clicked only if Setup isn't shown."""
    if app.current_page() != "Setup":
        app.page("Setup")
    else:
        ev.note("(plan correction) the app reopened on Setup, so its tab wasn't clicked: that steps to the next section")


@check("keys-187")
def keys_187(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    quit_and_start(app, ev)
    setup_tab_after_start(app, ev)
    ev.expect(app.seg_value("SetupSectionSeg") == "Keys", "(step) Keys shows", app.seg_value("SetupSectionSeg"))
    app.page("Compose")
    says(ev, press(app, "9"), "Tap again to set the BPM")


@check("keys-188")
def keys_188(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    rebind(app, COPY, "cmd+shift+c")
    quit_and_start(app, ev)
    setup_tab_after_start(app, ev)
    ev.expect(app.seg_value("SetupSectionSeg") == "Keys", "(step) Keys shows", app.seg_value("SetupSectionSeg"))
    keys = all_keys(app)
    others = {r: k for r, k in keys.items() if r not in (TAP, COPY) and DEFAULTS.get(r) != k}
    ev.expect(key_text(app, TAP) == "9" and amber(app, TAP) and reset_shown(app, TAP) and
              key_text(app, COPY) == "Cmd+Shift+C" and amber(app, COPY) and reset_shown(app, COPY),
              "Tap's key reads 9 and Copy's Cmd+Shift+C, both amber with ↺", "%s; %s" % (key_state(app, TAP), key_state(app, COPY)))
    ev.expect(not others and len(keys) == 62, "every other key is its default", others)


@check("keys-189")
def keys_189(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    app.click(name="ResetAllKeys")
    app.wait(frames=3)
    quit_and_start(app, ev)
    app.page("Setup")
    app.seg("SetupSectionSeg", "Keys")
    amber_rows, _ = changed_rows(app)
    ev.expect(key_text(app, TAP) == "P" and not amber_rows, "Tap's key reads P and no key is amber",
              "%s; amber %r" % (key_state(app, TAP), amber_rows))


OLD = ('{"bindings":[{"action":"Playback/Tap","id":"a66d4df2-9e08-47a0-a0a0-1a71fa22331d","path":"<Keyboard>/9",'
       '"interactions":"","processors":""}]}')


def old_keys_start(app, ev):
    """Quit, set KeybindOverrides (KeyChords not set) in the drive build's own settings, start again."""
    app.stop()
    subprocess.run(["defaults", "delete", DOMAIN, "KeyChords"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["defaults", "write", DOMAIN, "KeybindOverrides", "-string", OLD], check=True)
    ev.note("KeybindOverrides set in the drive build's settings (%s) while it was quit" % DOMAIN)
    app.restart()


def saved(key):
    r = subprocess.run(["defaults", "read", DOMAIN, key], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


@check("keys-190")
def keys_190(app, midi, ev):
    old_keys_start(app, ev)
    open_keys(app)
    changed(app, ev, TAP, "9", "Tap's key reads 9, in amber, with ↺")


@check("keys-191")
def keys_191(app, midi, ev):
    old_keys_start(app, ev)
    open_keys(app)
    changed(app, ev, TAP, "9", "(step) Tap's key reads 9, carried over")
    app.click(name=TAP + "KeyReset")
    app.wait(frames=3)
    quit_and_start(app, ev)
    app.page("Setup")
    app.seg("SetupSectionSeg", "Keys")
    ev.expect(key_text(app, TAP) == "P" and not amber(app, TAP), "Tap's key reads P, not amber", key_state(app, TAP))
    ev.expect(saved("KeybindOverrides") is not None, "(as the plan says) KeybindOverrides is still saved",
              "KeybindOverrides %s; KeyChords %r" % ("saved" if saved("KeybindOverrides") else "gone", saved("KeyChords")))


# =====================================================================================================================
# mac-keys-tooltips
# =====================================================================================================================

@check("keys-192")
def keys_192(app, midi, ev):
    tooltip(app, ev, "Next frame   ·   C or ►", "a tooltip by Next reads “Next frame   ·   C or ►”", under={"name": "FrameNext"},
            name="FrameNext")


@check("keys-193")
def keys_193(app, midi, ev):
    out_monitor(app)
    tooltip(app, ev, "Play   ·   Space", name="PlayPause")


@check("keys-194")
def keys_194(app, midi, ev):
    app.click(name="New")
    app.wait(frames=2)
    tooltip(app, ev, "Undo   ·   Cmd+Z", name="Undo")


@check("keys-195")
def keys_195(app, midi, ev):
    app.click(name="New")
    app.wait(frames=2)
    app.click(name="Undo")
    app.wait(frames=2)
    tooltip(app, ev, "Redo   ·   Cmd+Shift+Z", name="Redo")


@check("keys-196")
def keys_196(app, midi, ev):
    app.page("Transform")
    tooltip(app, ev, "Random   ·   Q", text="Random", within={"name": "TransformTypeSeg"})


@check("keys-197")
def keys_197(app, midi, ev):
    app.page("Play")
    tooltip(app, ev, "Mute Blue   ·   Option+1", name="MuteBlue")


@check("keys-198")
def keys_198(app, midi, ev):
    tooltip(app, ev, "Delete all frames   ·   Cmd+Backspace", name="DeleteAll")


@check("keys-199")
def keys_199(app, midi, ev):
    app.page("Transform")
    tooltip(app, ev, "Up   ·   S", name="DirUp")


@check("keys-200")
def keys_200(app, midi, ev):
    tooltip(app, ev, "Loop   ·   N", name="LoopSeg")


@check("keys-201")
def keys_201(app, midi, ev):
    tooltip(app, ev, "Play page   ·   F2", name="TabPlay")


@check("keys-202")
def keys_202(app, midi, ev):
    tooltip(app, ev, "Record from the Tempera   ·   Y", name="RecordTransport")


@check("keys-204")
def keys_204(app, midi, ev):
    open_keys(app)
    tap_now_9(app, ev)
    app.page("Compose")
    tooltip(app, ev, "Tap the tempo   ·   9", name="Tap")


def unity_time(app):
    return app.get("UnityEngine.Time:unscaledTime")


@check("keys-205")
def keys_205(app, midi, ev):
    t_before = unity_time(app)
    app.move(name="FrameNext", frames=1)
    t_after = unity_time(app)
    shown_at = None
    while unity_time(app) - t_before < 1.5:
        if app.find(cls="tooltip--shown"):
            shown_at = unity_time(app)
            break
    ev.expect(shown_at is not None and 0.5 <= shown_at - t_after and shown_at - t_before <= 0.75,
              "the tooltip appeared about 0.6 s after the pointer stopped",
              "shown %s s after the pointer arrived (it arrived within %.3f s of the first reading)" %
              ("%.3f" % (shown_at - t_before) if shown_at else "never", t_after - t_before))
    r = app.one(name="FrameNext")["rect"]
    app.move(x=r[0] + r[2] / 2, y=r[1] - 40, frames=1)
    gone = not app.find(cls="tooltip--shown")
    ev.expect(gone, "it goes as soon as the pointer leaves", "still shown one frame after leaving: %s" % (not gone))


# =====================================================================================================================
# mac-keys-files: Load, Append and Save have no keys
# =====================================================================================================================

@check("keys-207")
def keys_207(app, midi, ev):
    open_keys(app)
    names = [e.get("text") for e in app.tree(all=True) if "key-name" in e["cls"].split()]
    ev.expect(len(names) == 62 and not set(names) & {"Load", "Append", "Save", "Load…", "Append…", "Save…"},
              "no row is named Load, Append or Save", "%d rows: %r" % (len(names), names))


@check("keys-208")
def keys_208(app, midi, ev):
    tooltip(app, ev, "Load a .mid file", "the tooltip reads “Load a .mid file”, with no key", name="Load")


@check("keys-209")
def keys_209(app, midi, ev):
    tooltip(app, ev, "Add a .mid file's frames at the end", "the tooltip reads “Add a .mid file's frames at the end”, with no key",
            name="Append")


@check("keys-210")
def keys_210(app, midi, ev):
    tooltip(app, ev, "Save as a .mid file", "(added) on Compose, Save…'s tooltip reads “Save as a .mid file”, with no key",
            name="Save")
    app.page("Record")
    tooltip(app, ev, "Save as a .mid file", "the tooltip reads “Save as a .mid file”, with no key", name="Save")
