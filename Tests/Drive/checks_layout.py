"""The checks added with the layout's last changes (draft Docs/test-plan/drafts/layout.json): the column Compose and Play
share, the dot beside a transform that runs, the settings that are dimmed where they'd do nothing, In: None, and ports
that won't open or are missing. Where each control lies on its page is in checks_global.py (global-59 to global-65).

layout-19 (leaving full screen) and layout-20 (Windows) are for a person."""

import os
import subprocess
import tempfile
import time

from checks_compose import read_bmp
from checks_global import blue_column, section_rect
from checks_setup_devices import tempera_note
from checks_transform import AMBER, draw, evidence, kind, press, setting, setting_value
from common import colour_at, emitters, out_monitor
from drive import KEYS, MONITOR, SENDER
from plan import check
from setup_helpers import (Pair, afresh, click_item, history, menu_index, menu_list, open_menu, pick, shown_value, texts_of,
                           tooltip, wait_history, wait_status, watched)


# ---- the column Compose and Play share ----

@check("layout-1")
def layout_1(app, midi, ev):
    app.page("Compose")
    r = app.click(text="Reverse", within={"name": "DirectionSeg"}, watch=["Message"], watchFrames=10)
    ev.expect("Direction: Reverse" in watched(r), "The message line says “Direction: Reverse”", watched(r))
    lit = {}
    for page in ("Compose", "Play"):
        app.page(page)
        x, y, w, h = section_rect(app, page, "PLAYBACK")
        seg = app.one(name="DirectionSeg", within={"name": "Page" + page})["rect"]
        lit[page] = (app.seg_value("DirectionSeg"), x <= seg[0] <= x + w and y <= seg[1] <= y + h)
    ev.equal(lit, {"Compose": ("Reverse", True), "Play": ("Reverse", True)},
             "Reverse is lit in Playback on Compose and on Play")


HELP = "Send drives Clock to; Receive follows Clock from."
WARNING = "! Nothing goes out until you choose where"


def sections(app, page):
    return {tuple(round(v, 1) for v in e["rect"]) for e in app.tree(within={"name": "Page" + page}, all=True)
            if "section" in e["cls"].split() and e["shown"]}


def text_shown(app, name):
    """An element's text where it's shown, None where it isn't."""
    found = app.find(name=name, within={"name": "PagePlay"})
    return found[0].get("text") if found else None


@check("layout-2")
def layout_2(app, midi, ev):
    app.page("Play")
    before = sections(app, "Play")
    helped = text_shown(app, "ClockHelp")
    app.seg("ClockModeSeg", "Send")
    app.choose("ClockToMenu", "None")
    app.wait(frames=4)
    menu = app.one(name="ClockToMenu")["rect"]
    warning = app.one(name="ClockToWarning")["rect"] if app.find(name="ClockToWarning") else (0, 0, 0, 0)
    ev.equal(helped, HELP, "(the help line shows before)")
    ev.expect(text_shown(app, "ClockToWarning") == WARNING and 0 <= warning[1] - menu[1] - menu[3] < 12,
              "“%s” shows under Clock to" % WARNING, "%r, %.1f under the menu" % (text_shown(app, "ClockToWarning"), warning[1] - menu[1] - menu[3]))
    ev.equal(text_shown(app, "ClockHelp"), None, "the help line “%s” is gone" % HELP)
    after = sections(app, "Play")
    ev.expect(after == before and len(before) == 6, "Every section of the page is where it was, at the same size",
              "%d sections; moved: %s" % (len(before), sorted(before ^ after)))


@check("layout-3")
def layout_3(app, midi, ev):
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    app.choose("ClockToMenu", "None")
    app.wait(frames=4)
    ev.equal(text_shown(app, "ClockToWarning"), WARNING, "(step 2: the warning shows)")
    app.choose("ClockToMenu", "Same as Out")
    app.wait(frames=4)
    ev.equal((text_shown(app, "ClockToWarning"), text_shown(app, "ClockHelp")), (None, HELP),
             "The warning is gone and “%s” shows again" % HELP)


# ---- a transform that runs ----

def dots(app):
    """The types with a dot, each with the dot's place: {type: (how far right of the option's middle, how far from its
    middle down, whether it's inside the option, its colour)}."""
    app.wait(frames=4)
    options = app.find(cls="seg-opt", within={"name": "TransformTypeSeg"})
    found = [e for e in app.tree(within={"name": "TransformTypeSeg"}, all=True) if "running-dot" in e["cls"].split()]
    out = {}
    for option, dot in zip(options, found):
        (x, y, w, h), (dx, dy, dw, dh) = option["rect"], dot["rect"]
        if "running-dot--shown" in dot["cls"].split() and dw > 0:
            out[option["text"]] = (round(dx + dw / 2 - x - w / 2, 1), round(dy + dh / 2 - y - h / 2, 1),
                                   x < dx and dx + dw < x + w, (dot.get("bg") or "").lower())
    return out


def only_dots(app, ev, types, what):
    """These types have an amber dot right of their names, level with them, and the others none."""
    seen = dots(app)
    return ev.expect(sorted(seen) == sorted(types) and all(r > 8 and abs(d) <= 1 and inside and colour.startswith(AMBER)
                                                           for r, d, inside, colour in seen.values()), what,
                     "dots (right of the middle by, below it by, inside the option, colour): %r" % seen)


def latch_right(app, type_name=None):
    """Settings › Latch › On, then Direction › Right ►, with a type chosen first if one is named."""
    if type_name:
        kind(app, type_name)
    setting(app, "Latch", "On")
    press(app, "Right")


@check("layout-4")
@evidence
def layout_4(app, midi, ev):
    draw(app, "Blue", (1, 4))
    app.page("Transform")
    latch_right(app)
    kind(app, "Flip")
    only_dots(app, ev, ["Shift"], "An amber dot shows right of Shift's name, and none by the others")
    names = [e["text"] for e in sorted(app.find(cls="seg-opt", within={"name": "TransformTypeSeg"}), key=lambda e: e["rect"][0])]
    ev.equal(names, ["Shift", "Swap", "Rotate", "Flip", "Random"], "From left to right they read Shift, Swap, Rotate, Flip, Random")
    ev.shot("dot")
    columns = []
    until = time.time() + 1.8
    while time.time() < until:
        column = blue_column(app, row=4)
        if not columns or column != columns[-1]:
            columns.append(column)
    steps = [b - a for a, b in zip(columns, columns[1:]) if a and b]
    ev.expect(len(steps) >= 2 and set(steps) == {1}, "Blue goes on moving right on each beat", "its columns meanwhile: %r" % columns)


def switch_picture(app, ev, label):
    """The Transform switch as a picture shows it: (width, height, pixel(i, j), screen pixels a panel point, its rect)."""
    ping = app.send("ping")
    scale = ping["screen"][0] / float(ping["panel"][0])
    rect = app.one(name="TransformTypeSeg")["rect"]
    left, top, right, bottom = [int(round(v * scale)) for v in (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])]
    fd, bmp = tempfile.mkstemp(suffix=".bmp")
    os.close(fd)
    subprocess.run(["sips", "-c", str(bottom - top), str(right - left), "--cropOffset", str(top), str(left), "-s", "format", "bmp",
                    ev.shot(label), "--out", bmp], check=True, capture_output=True)
    pixel = read_bmp(bmp)
    seen = [[pixel(i, j) for i in range(right - left)] for j in range(bottom - top)]
    os.remove(bmp)
    return seen, scale, rect


@check("layout-5")
def layout_5(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    app.move(name="DirRight")
    app.wait(seconds=0.4)
    before, scale, (x, y, _, _) = switch_picture(app, ev, "before")
    press(app, "Right")
    only_dots(app, ev, ["Shift"], "An amber dot shows right of Shift's name")
    app.wait(seconds=0.4)
    after, _, _ = switch_picture(app, ev, "after")
    dot = next(e for e in app.tree(within={"name": "TransformTypeSeg"}, all=True) if "running-dot--shown" in e["cls"].split())["rect"]
    # the dot's own pixels, and one round it for its soft edge
    left, top = (dot[0] - x) * scale - 1, (dot[1] - y) * scale - 1
    right, bottom = left + dot[2] * scale + 2, top + dot[3] * scale + 2
    changed = [(i, j) for j, (a, b) in enumerate(zip(before, after)) for i, (p, q) in enumerate(zip(a, b)) if p != q]
    elsewhere = [(i, j) for i, j in changed if not (left <= i <= right and top <= j <= bottom)]
    ev.expect(changed and not elsewhere, "The five names are where they were (nothing in the switch changed but where the dot is)",
              "%d pixels changed, %d of them away from the dot %s" % (len(changed), len(elsewhere), elsewhere[:6]))


@check("layout-6")
@evidence
def layout_6(app, midi, ev):
    app.page("Transform")
    latch_right(app)
    only_dots(app, ev, ["Shift"], "(step 3: Shift has its dot)")
    setting(app, "Rate", "Off")
    ev.equal(sorted(dots(app)), [], "No type has a dot")


@check("layout-7")
@evidence
def layout_7(app, midi, ev):
    out_monitor(app)
    app.page("Transform")
    latch_right(app)
    latch_right(app, "Flip")
    only_dots(app, ev, ["Shift", "Flip"], "(step 4: Shift and Flip have dots)")
    app.key("space")
    app.wait(frames=5)
    app.key("b")
    ev.equal(sorted(dots(app)), [], "No type has a dot")


@check("layout-8")
def layout_8(app, midi, ev):
    app.page("Transform")
    latch_right(app)
    seen = tooltip(app, text="Shift", within={"name": "TransformTypeSeg"})
    ev.equal(seen, ["Shift is latched: it repeats while stopped   ·   T"],
             "The tooltip reads “Shift is latched: it repeats while stopped   ·   T”")


# ---- settings that don't apply ----

def dimmed(app, field):
    """Whether a setting is dimmed: its switch and its label, (True, True) when both are."""
    parts = app.tree(within={"name": field}, all=True)
    label = next(e for e in parts if "field-label" in e["cls"].split())
    switch = next(e for e in parts if "seg" in e["cls"].split())
    return not switch["enabled"], not label["enabled"]


@check("layout-9")
def layout_9(app, midi, ev):
    app.page("Transform")
    seen = {}
    for name in ("Swap", "Rotate", "Flip", "Random"):
        kind(app, name)
        looks = dimmed(app, "WrapField")
        app.click(text="On", within={"name": "WrapSeg"})
        app.wait(frames=3)
        seen[name] = looks + (setting_value(app, "Wrap"),)
    ev.expect(all(v == (True, True, "Off") for v in seen.values()), "With the first four, Wrap is dimmed with its label and can't be pressed",
              "(switch dimmed, label dimmed, Wrap after a click on On): %r" % seen)
    kind(app, "Shift")
    looks = dimmed(app, "WrapField")
    app.click(text="On", within={"name": "WrapSeg"})
    app.wait(frames=3)
    ev.equal(looks + (setting_value(app, "Wrap"),), (False, False, "On"), "With Shift it can")


@check("layout-10")
def layout_10(app, midi, ev):
    app.page("Transform")
    kind(app, "Flip")
    r = app.key("h", watch=["Message"], watchFrames=10)
    ev.expect("Only Shift wraps" in watched(r), "The message line says “Only Shift wraps”", watched(r))
    ev.equal(setting_value(app, "Wrap"), "Off", "Wrap still shows Off")


def clock_mode(app, *options):
    app.page("Play")
    for option in options:
        app.seg("ClockModeSeg", option)
        app.wait(frames=3)


@check("layout-11")
def layout_11(app, midi, ev):
    clock_mode(app, "Receive")
    app.page("Record")
    ev.equal(app.seg_value("RecordTriggerSeg"), "Either", "(Trigger is Either)")
    ev.equal((dimmed(app, "CountInField"), dimmed(app, "TouchStartField")), ((True, True), (True, True)),
             "Timing › Count-in and Touch starts are dimmed with their labels")
    ev.equal(app.one(name="QuantiseSeg")["enabled"], True, "Quantise isn't")


@check("layout-12")
def layout_12(app, midi, ev):
    clock_mode(app, "Receive", "Internal")
    app.page("Record")
    ev.equal(app.seg_value("RecordTriggerSeg"), "Either", "(Trigger is Either)")
    ev.equal((dimmed(app, "CountInField"), dimmed(app, "TouchStartField")), ((False, False), (False, False)),
             "Neither Count-in nor Touch starts is dimmed")


# ---- In: None ----

def note_at_2_3(app, midi):
    """The sender places Blue at column 2, row 3, as the Tempera does; what the grid holds half a second later."""
    tempera_note(midi, 14)
    app.wait(seconds=0.5)
    return emitters(app)


@check("layout-13")
def layout_13(app, midi, ev):
    pick(app, "InDevice", SENDER)
    r = pick(app, "InDevice", "None", watch=["Message"], watchFrames=10)
    ev.equal(shown_value(app, "InDevice", "Header"), "None", "In shows “None”")
    ev.expect("In: None" in watched(r), "… and the message line said “In: None”", watched(r))
    ev.equal(note_at_2_3(app, midi), {}, "The grid stays empty")


@check("layout-14")
def layout_14(app, midi, ev):
    pick(app, "InDevice", SENDER)
    pick(app, "InDevice", "None")
    app.restart()
    app.wait(seconds=0.5)
    ev.equal(shown_value(app, "InDevice", "Header"), "None", "In shows “None”")
    h = texts_of(history(app))
    ev.expect(not any(t.startswith("In: ") for t in h), "… and Setup › Log has no “In: …”", h)


@check("layout-15")
def layout_15(app, midi, ev):
    afresh(app, midi, out=None)
    pick(app, "InDevice", "None")
    pair = Pair(midi, "Tempera")
    try:
        wait_history(app, "Out: Tempera")
        app.wait(seconds=0.5)
        first = shown_value(app, "OutDevice", "Header"), shown_value(app, "InDevice", "Header")
        app.restart()
        app.wait(seconds=0.5)
        second = shown_value(app, "OutDevice", "Header"), shown_value(app, "InDevice", "Header")
        ev.equal(first, ("Tempera", "None"), "After step 2 Out shows “Tempera” and In still “None”")
        ev.equal(second, ("Tempera", "None"), "After step 3 too")
    finally:
        pair.close()


@check("layout-16")
def layout_16(app, midi, ev):
    pick(app, "InDevice", "None")
    pick(app, "InDevice", SENDER)
    ev.equal(shown_value(app, "InDevice", "Header"), SENDER, "In shows “TM Sender”")
    ev.equal(note_at_2_3(app, midi), {(2, 3): "Blue"}, "… and a Blue emitter appears at column 2, row 3")
    ev.equal(colour_at(app, 2, 3), "Blue", "(on the grid)")


# ---- ports that won't open or aren't there ----

@check("layout-17")
def layout_17(app, midi, ev):
    pick(app, "InDevice", SENDER)
    before = len(history(app))
    open_menu(app, "InDevice", "Header")
    midi.remove(KEYS)
    time.sleep(0.6)
    r = click_item(app, KEYS, watch=["Message"], watchFrames=10)
    app.wait(seconds=0.3)
    failed = [t for t in texts_of(history(app))[before:] if t.startswith("Failed to open input TM Keys: ")]
    ev.expect(len(failed) == 1 and failed[0] in watched(r) + [app.status()], "The status line reads “Failed to open input TM Keys: …”, once",
              "in the Log: %r; on the line: %r" % (failed, watched(r)))
    ev.equal(shown_value(app, "InDevice", "Header"), SENDER, "… and In still shows “TM Sender”")
    ev.equal(note_at_2_3(app, midi), {(2, 3): "Blue"}, "A Blue emitter appears at column 2, row 3: the sender is still listened to")


@check("layout-18")
def layout_18(app, midi, ev):
    afresh(app, midi, remove=(MONITOR,))
    outputs = [name for kind_, name in midi.ports() if kind_ == "dst"]
    ev.expect(not outputs, "(the Mac has no MIDI output)", repr(outputs))
    status = wait_status(app, "No MIDI outputs detected", timeout=1.0)
    h = texts_of(history(app))
    ev.expect(status == "No MIDI outputs detected" and "No MIDI devices detected" not in h,
              "The status line reads “No MIDI outputs detected”, not “No MIDI devices detected”", "the line: %r; the Log: %r" % (status, h))
    out = menu_index(app, "OutDevice", "Header")[1]
    ev.equal((out.get("text"), out["enabled"]), ("Connect a device", False), "Out shows “Connect a device” and is dimmed")
    listed = [label for label, _ in menu_list(app, "InDevice", "Header")]
    ev.expect(SENDER in listed and KEYS in listed, "In's list has TM Sender and TM Keys", repr(listed))
