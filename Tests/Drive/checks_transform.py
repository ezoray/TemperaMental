"""The Transform page's checks (draft transform.json), part 1: the transform types, Shift's edges and Wrap, Random, and the
colours taking part; with the helpers the other Transform modules (checks_transform_modes.py, checks_transform_more.py)
share. transform-148 is in checks_first.py.

Readings: the grid as drawn (each cell's tint, `shown`), what the frame holds (common.emitters), the readouts and the
message line. A latched transform steps on the clock's beats while stopped: the checks that need to know which beat
does what follow the clock from the sender (Play › Clock › Mode › Receive), where nothing steps until Clock arrives."""

import functools
import time

from common import emitters, out_monitor, wait_readout, message_seen, lit, cell_number
from drive import MONITOR, SENDER, DriveError
from plan import check

COLOURS = ["Blue", "Red", "Yellow", "Green"]
DRAW_KEY = {"Blue": "1", "Red": "2", "Yellow": "3", "Green": "4"}
DIRS = {"Up": "DirUp", "Down": "DirDown", "Left": "DirLeft", "Right": "DirRight"}
# the emitter colours' tints (GridConfig) without their alpha: a muted colour is drawn at 0.3 alpha
EMITTER_RGB = {"#0186ff": "Blue", "#ff0000": "Red", "#ffeb04": "Yellow", "#00ff00": "Green"}
AMBER = "#f0a330"


# ---- evidence ----

def evidence(fn):
    """A picture of the window when an expectation wasn't met (put under @check)."""
    @functools.wraps(fn)
    def run(app, midi, ev):
        fn(app, midi, ev)
        if any(not item["ok"] for item in ev.items):
            try:
                ev.shot("seen")
            except Exception:
                pass
    return run


# ---- the grid ----

def tint_colour(tint):
    """The colour a cell's tint shows: a colour's name, "<colour> dimmed" for a muted one, None for an empty cell (grey,
    or a 2-Lane lane's tint)."""
    rgb, alpha = tint[:7].lower(), tint[7:9].lower()
    if rgb in EMITTER_RGB:
        return EMITTER_RGB[rgb] if alpha == "ff" else EMITTER_RGB[rgb] + " dimmed"
    return None


def shown(app):
    """What the grid shows: {(column, row): colour} for every cell with an emitter."""
    out = {}
    for e in app.tree(within={"name": "Grid"}):
        name = e.get("name") or ""
        if name.startswith("Cell") and len(name) == 6:
            colour = tint_colour(e["tint"])
            if colour:
                out[(int(name[4]) + 1, 8 - int(name[5]))] = colour
    return out


def fmt(cells):
    """{(c, r): colour} as words."""
    if not cells:
        return "the grid is empty"
    return ", ".join("%s at column %d, row %d" % (colour, c, r) for (c, r), colour in sorted(cells.items()))


def grid_is(ev, app, want, what):
    seen = shown(app)
    return ev.expect(seen == want, what, fmt(seen))


def count_is(ev, app, n, what=None):
    return ev.equal(app.readouts().get("EMITTERS"), str(n), what or "Emitters shows %d" % n)


def at(app, column, row):
    return shown(app).get((column, row))


# ---- steps as the plan writes them ----

def draw(app, colour, *cells):
    """Draw <colour> at the cells: its key (1–4) picks the draw colour, then a click on each cell."""
    app.key(DRAW_KEY[colour])
    app.wait(frames=2)
    for c, r in cells:
        app.click_cell(c, r)


def press(app, direction, times=1, watch=False):
    """Direction › <direction> pressed (clicked); with watch, the message line's texts meanwhile."""
    seen = []
    for _ in range(times):
        r = app.click(name=DIRS[direction], watch=["Message"] if watch else None, watchFrames=8 if watch else None)
        if watch:
            seen += (r.get("watched") or {}).get("Message", [])
        app.wait(frames=3)
    return seen


def kind(app, name):
    """Transform › <Shift | Random | Flip | Rotate | Swap>."""
    app.seg("TransformTypeSeg", name)
    app.wait(frames=2)


def circle(app, *colours):
    """Clicks the circles in Transform › Colours taking part."""
    for colour in colours:
        app.click(name="Transform" + colour)
        app.wait(frames=2)


def lit_circles(app):
    return [c for c in COLOURS if "emitter--dim" not in app.one(name="Transform" + c)["cls"].split()]


def lit_dirs(app):
    return [d for d, name in DIRS.items() if "btn--on" in app.one(name=name)["cls"].split()]


def setting(app, name, option):
    """Transform › Settings › <Mode | Rate | Latch | Wrap | Overlap | Rec results> › option."""
    seg = {"Mode": "TransformModeSeg", "Rate": "RateSeg", "Latch": "LatchSeg", "Wrap": "WrapSeg",
           "Overlap": "OverlapSeg", "Rec results": "RecResultsSeg"}[name]
    app.seg(seg, option)
    app.wait(frames=2)


def setting_value(app, name):
    seg = {"Mode": "TransformModeSeg", "Rate": "RateSeg", "Latch": "LatchSeg", "Wrap": "WrapSeg",
           "Overlap": "OverlapSeg", "Rec results": "RecResultsSeg", "Transform": "TransformTypeSeg"}[name]
    return app.seg_value(seg)


def amber(app, seg, option):
    """Whether a switch's option is lit amber (its background is the theme's --on)."""
    e = app.one(text=option, within={"name": seg})
    return "seg-opt--on" in e["cls"].split() and (e.get("bg") or "").lower().startswith(AMBER), e.get("bg")


def set_slider(app, name, value):
    """Sets a slider by clicking its track where the value lies (one click, as a user does); returns its value."""
    slider = app.one(name=name)
    lo, hi = slider["range"]
    track = app.one(name="unity-drag-container", within={"name": name})
    knob = app.one(name="unity-dragger", within={"name": name})
    x0, y0, w, h = track["rect"]
    kw = knob["rect"][2]
    x = x0 + kw / 2 + (value - lo) / float(hi - lo) * (w - kw)
    app.click(x=x, y=y0 + h / 2)
    app.wait(frames=3)
    return app.one(name=name)["value"]


def random_count(app, n):
    """Set Transform › Random count to n."""
    got = set_slider(app, "RandomCount", n)
    app.wait(frames=3)
    if got != n:
        raise DriveError("Random count came out at %r, not %d" % (got, n))


def set_tempo(app, bpm):
    """Set Tempo to bpm with the Tempo section: the slider, then − / + for the last steps."""
    set_slider(app, "BpmSlider", bpm)
    for _ in range(6):
        value = int(app.text("BpmValue"))
        if value == bpm:
            break
        app.click(name="BpmPlus" if value < bpm else "BpmMinus")
        app.wait(frames=2)
    if app.text("BpmValue") != str(bpm):
        raise DriveError("Tempo shows %s, not %d" % (app.text("BpmValue"), bpm))


def undo(app):
    """Cmd+Z; the message line's texts meanwhile."""
    r = app.key("cmd+z", watch=["Message"], watchFrames=10)
    app.wait(frames=2)
    return (r.get("watched") or {}).get("Message", [])


def redo(app):
    r = app.key("cmd+shift+z", watch=["Message"], watchFrames=10)
    app.wait(frames=2)
    return (r.get("watched") or {}).get("Message", [])


def said(texts, text):
    return text in texts


# ---- the clock from the sender ----

def sender_in(app):
    """Choose the sender as In."""
    if app.text("InDevice") != SENDER:
        app.choose("InDevice", SENDER)


def receive(app):
    """Choose the sender as In, set Play › Clock › Mode › Receive (no clock arrives, so nothing steps yet), and come
    back to Transform."""
    sender_in(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.wait(frames=3)
    app.page("Transform")


def clock_until(midi, done, beats=12, bpm=120):
    """From the clock source, Clock at bpm until done() is true, then stop; whether it came true."""
    midi.clock(SENDER, bpm=bpm, beats=beats)
    until = time.time() + beats * 60.0 / bpm + 1.0
    try:
        while time.time() < until:
            if done():
                return True
            time.sleep(0.01)
        return done()
    finally:
        midi.cancel(SENDER)
        time.sleep(0.05)


def clocks(midi, n, bpm=120):
    """From the clock source, n Clocks at bpm; returns when they've all gone (and a little after)."""
    midi.clock(SENDER, bpm=bpm, beats=n / 24.0)
    time.sleep(0.02 + n * 60.0 / bpm / 24 + 0.4)


def changed_from(app, before):
    return lambda: emitters(app) != before


# ---- watching ----

def watch(app, seconds, read):
    """Reads something for a while; returns [(seconds since the start, value)] at the start and at each change."""
    t0 = time.time()
    last = read()
    seen = [(0.0, last)]
    while time.time() - t0 < seconds:
        value = read()
        if value != last:
            seen.append((round(time.time() - t0, 2), value))
            last = value
        time.sleep(0.02)
    return seen


def after_beat(app, timeout=5.0):
    """Waits for the app's own clock (Internal) to pass a beat, so what's pressed next has nearly a whole beat to be read
    in: latched transforms step on beats that run on while stopped, and one can fall between a press and its reading."""
    beat = app.get("ClockEngine:lastStepTick")
    until = time.time() + timeout
    while app.get("ClockEngine:lastStepTick") == beat:
        if time.time() > until:
            raise DriveError("the clock passed no beat in %g s" % timeout)
        time.sleep(0.01)


def steady_steps(changes, period, tolerance=0.25):
    """Whether the changes after the first come `period` seconds apart."""
    times = [t for t, _ in changes[1:]]
    gaps = [round(b - a, 2) for a, b in zip(times, times[1:])]
    return all(abs(g - period) <= tolerance for g in gaps), gaps


def blue_column(app, row):
    """The column of the one Blue emitter in a row (None when there is none)."""
    cols = [c for (c, r), colour in emitters(app).items() if r == row and colour == "Blue"]
    return cols[0] if len(cols) == 1 else (None if not cols else tuple(sorted(cols)))


def tooltip(app, **element):
    """Hovers over an element for a second; the tooltips shown."""
    app.move(**element)
    app.wait(seconds=1.0)
    return [e.get("text") for e in app.find(cls="tooltip--shown")]


def load(app, name, settle=None):
    """Load Tests/Files/<name> (Compose › Load), answering the file dialog with the staged copy."""
    app.dialogs([app.stage(name)])
    app.page("Compose")
    app.click(name="Load")
    app.wait(frames=5)
    until = time.time() + 5
    while settle is not None and not settle() and time.time() < until:
        app.wait(frames=2)


def snapshot(app):
    """The current frame as the app holds it: start groups and events."""
    return app.get("FrameManager:PublishedCurrentFrame")


# ======================================================================================================================
# ---- mac-transform-types ----

@check("transform-1")
@evidence
def transform_1(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    press(app, "Up")
    grid_is(ev, app, {(4, 3): "Blue"}, "the Blue emitter is at column 4, row 3, and column 4, row 4 is empty")
    count_is(ev, app, 1)


@check("transform-2")
@evidence
def transform_2(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    press(app, "Down")
    grid_is(ev, app, {(4, 5): "Blue"}, "the Blue emitter is at column 4, row 5, and column 4, row 4 is empty")


@check("transform-3")
@evidence
def transform_3(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    press(app, "Left")
    grid_is(ev, app, {(3, 4): "Blue"}, "the Blue emitter is at column 3, row 4, and column 4, row 4 is empty")


@check("transform-4")
@evidence
def transform_4(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    press(app, "Right")
    grid_is(ev, app, {(5, 4): "Blue"}, "the Blue emitter is at column 5, row 4, and column 4, row 4 is empty")


def four_colours(app, cells=((1, 1), (2, 1), (3, 1), (4, 1))):
    for colour, cell in zip(COLOURS, cells):
        draw(app, colour, cell)


@check("transform-5")
@evidence
def transform_5(app, midi, ev):
    app.page("Transform")
    four_colours(app, ((1, 1), (3, 2), (5, 3), (7, 4)))
    press(app, "Right")
    grid_is(ev, app, {(2, 1): "Blue", (4, 2): "Red", (6, 3): "Yellow", (8, 4): "Green"},
            "Blue is at column 2, row 1, Red at column 4, row 2, Yellow at column 6, row 3 and Green at column 8, row 4")
    count_is(ev, app, 4)


@check("transform-6")
@evidence
def transform_6(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    kind(app, "Random")
    press(app, "Right")
    count_is(ev, app, 2)
    ev.equal(at(app, 4, 4), "Blue", "column 4, row 4 is still Blue")


@check("transform-7")
@evidence
def transform_7(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4), (5, 5))
    kind(app, "Random")
    press(app, "Left")
    count_is(ev, app, 1)
    cells = sorted([at(app, 4, 4), at(app, 5, 5)], key=str)
    ev.expect(cells == ["Blue", None], "one of the two cells is still Blue, the other empty",
              "column 4, row 4: %s; column 5, row 5: %s" % (at(app, 4, 4), at(app, 5, 5)))


@check("transform-8")
@evidence
def transform_8(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    kind(app, "Random")
    seen = press(app, "Up", watch=True)
    ev.expect(said(seen, "Random emitters +2"), "the message line shows “Random emitters +2”", seen)
    grid_is(ev, app, {(4, 4): "Blue"}, "the grid is unchanged: Blue at column 4, row 4 only")


@check("transform-9")
@evidence
def transform_9(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    press(app, "Up", times=2)
    seen = press(app, "Down", watch=True)
    ev.expect(said(seen, "Random emitters +2"), "the message line shows “Random emitters +2”", seen)


@check("transform-10")
@evidence
def transform_10(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 3))
    kind(app, "Flip")
    press(app, "Left")
    grid_is(ev, app, {(8, 1): "Blue", (7, 3): "Red"}, "Blue is at column 8, row 1 and Red at column 7, row 3; columns 1 and 2 are empty")


@check("transform-11")
@evidence
def transform_11(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 3))
    kind(app, "Flip")
    press(app, "Right")
    grid_is(ev, app, {(8, 1): "Blue", (7, 3): "Red"}, "Blue is at column 8, row 1 and Red at column 7, row 3")


@check("transform-12")
@evidence
def transform_12(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 3))
    kind(app, "Flip")
    press(app, "Up")
    grid_is(ev, app, {(1, 8): "Blue", (2, 6): "Red"}, "Blue is at column 1, row 8 and Red at column 2, row 6")


@check("transform-13")
@evidence
def transform_13(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 3))
    kind(app, "Flip")
    press(app, "Down")
    grid_is(ev, app, {(1, 8): "Blue", (2, 6): "Red"}, "Blue is at column 1, row 8 and Red at column 2, row 6")


@check("transform-14")
@evidence
def transform_14(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 1))
    kind(app, "Rotate")
    press(app, "Right")
    grid_is(ev, app, {(8, 1): "Blue", (8, 2): "Red"}, "Blue is at column 8, row 1 and Red at column 8, row 2")


@check("transform-15")
@evidence
def transform_15(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 1))
    kind(app, "Rotate")
    press(app, "Left")
    grid_is(ev, app, {(1, 8): "Blue", (1, 7): "Red"}, "Blue is at column 1, row 8 and Red at column 1, row 7")


@check("transform-16")
@evidence
def transform_16(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    kind(app, "Rotate")
    enabled = {d: app.one(name=n)["enabled"] for d, n in DIRS.items()}
    ev.expect(not enabled["Up"] and not enabled["Down"], "▲ Up and ▼ Down are dimmed", enabled)
    before = shown(app)
    app.click(name="DirUp")
    app.click(name="DirDown")
    app.wait(frames=3)
    ev.expect(shown(app) == before, "… and can't be pressed (clicking them changes nothing)", fmt(shown(app)))
    ev.expect(enabled["Left"] and enabled["Right"], "◀ Left and Right ► can be pressed", enabled)


@check("transform-17")
@evidence
def transform_17(app, midi, ev):
    app.page("Transform")
    four_colours(app)
    kind(app, "Swap")
    press(app, "Left")
    grid_is(ev, app, {(1, 1): "Red", (2, 1): "Yellow", (3, 1): "Green", (4, 1): "Blue"},
            "column 1, row 1 is Red, column 2 Yellow, column 3 Green and column 4 Blue (all in row 1)")


@check("transform-18")
@evidence
def transform_18(app, midi, ev):
    app.page("Transform")
    four_colours(app)
    kind(app, "Swap")
    press(app, "Right")
    grid_is(ev, app, {(1, 1): "Green", (2, 1): "Blue", (3, 1): "Red", (4, 1): "Yellow"},
            "column 1, row 1 is Green, column 2 Blue, column 3 Red and column 4 Yellow (all in row 1)")


@check("transform-19")
@evidence
def transform_19(app, midi, ev):
    app.page("Transform")
    four_colours(app)
    kind(app, "Swap")
    press(app, "Up")
    grid_is(ev, app, {(1, 1): "Green", (2, 1): "Red", (3, 1): "Yellow", (4, 1): "Blue"},
            "column 1, row 1 is Green and column 4, row 1 Blue; Red (column 2) and Yellow (column 3) are unchanged")


@check("transform-20")
@evidence
def transform_20(app, midi, ev):
    app.page("Transform")
    four_colours(app)
    kind(app, "Swap")
    press(app, "Down")
    grid_is(ev, app, {(1, 1): "Blue", (2, 1): "Yellow", (3, 1): "Red", (4, 1): "Green"},
            "column 2, row 1 is Yellow and column 3, row 1 Red; Blue (column 1) and Green (column 4) are unchanged")


@check("transform-21")
@evidence
def transform_21(app, midi, ev):
    app.page("Transform")
    press(app, "Right")
    # the plan expected "Nothing to undo", which ↩ only says when pressed while enabled (corrected: see the report)
    ev.equal(app.one(name="Undo")["enabled"], False, "↩ Undo stays dimmed (there is nothing to undo)")
    seen = undo(app)
    ev.expect(not [t for t in seen if t.startswith("Undo:")], "Cmd+Z does nothing: no “Undo:” message appears", seen)
    grid_is(ev, app, {}, "the grid stays empty")


@check("transform-22")
@evidence
def transform_22(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    press(app, "Right")
    seen = undo(app)
    grid_is(ev, app, {(4, 4): "Blue"}, "Blue is back at column 4, row 4 and column 5, row 4 is empty")
    ev.expect(said(seen, "Undo: transform"), "the message line shows “Undo: transform”", seen)


@check("transform-23")
@evidence
def transform_23(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    press(app, "Right", times=2)
    undo(app)
    grid_is(ev, app, {(5, 4): "Blue"}, "Blue is at column 5, row 4 (one press undone, not both)")


@check("transform-24")
@evidence
def transform_24(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    press(app, "Right")
    undo(app)
    seen = redo(app)
    grid_is(ev, app, {(5, 4): "Blue"}, "Blue is at column 5, row 4")
    ev.expect(said(seen, "Redo: transform"), "the message line shows “Redo: transform”", seen)


# ---- mac-transform-shift ----

def off_edge(app, ev, cell, direction, extra=None):
    app.page("Transform")
    draw(app, "Blue", cell)
    press(app, direction)
    grid_is(ev, app, {}, "the grid is empty")
    if extra:
        extra()


@check("transform-25")
@evidence
def transform_25(app, midi, ev):
    off_edge(app, ev, (8, 4), "Right", lambda: count_is(ev, app, 0))


@check("transform-26")
@evidence
def transform_26(app, midi, ev):
    off_edge(app, ev, (1, 4), "Left")


@check("transform-27")
@evidence
def transform_27(app, midi, ev):
    off_edge(app, ev, (4, 1), "Up")


@check("transform-28")
@evidence
def transform_28(app, midi, ev):
    off_edge(app, ev, (4, 8), "Down")


def wrapped(app, ev, cell, direction, want, what):
    app.page("Transform")
    draw(app, "Blue", cell)
    setting(app, "Wrap", "On")
    press(app, direction)
    grid_is(ev, app, want, what)


@check("transform-29")
@evidence
def transform_29(app, midi, ev):
    wrapped(app, ev, (8, 4), "Right", {(1, 4): "Blue"}, "Blue is at column 1, row 4")


@check("transform-30")
@evidence
def transform_30(app, midi, ev):
    wrapped(app, ev, (1, 4), "Left", {(8, 4): "Blue"}, "Blue is at column 8, row 4")


@check("transform-31")
@evidence
def transform_31(app, midi, ev):
    wrapped(app, ev, (4, 1), "Up", {(4, 8): "Blue"}, "Blue is at column 4, row 8")


@check("transform-32")
@evidence
def transform_32(app, midi, ev):
    wrapped(app, ev, (4, 8), "Down", {(4, 1): "Blue"}, "Blue is at column 4, row 1")


@check("transform-33")
@evidence
def transform_33(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4), (8, 4))
    setting(app, "Wrap", "On")
    press(app, "Right")
    grid_is(ev, app, {(5, 4): "Blue", (1, 4): "Blue"}, "Blue is at column 5, row 4 and column 1, row 4")
    count_is(ev, app, 2)


def latched_step(app, midi, ev, draws, directions, want, what, kind_name=None, wrap=False):
    """The plan's diagonal / two-direction steps: Receive with no clock, draw, (type), (Wrap On), Latch On, the
    directions, then Clock until the grid first changes."""
    app.page("Transform")
    receive(app)
    for colour, cells in draws:
        draw(app, colour, *cells)
    if kind_name:
        kind(app, kind_name)
    if wrap:
        setting(app, "Wrap", "On")
    setting(app, "Latch", "On")
    for d in directions:
        press(app, d)
    before = emitters(app)
    changed = clock_until(midi, changed_from(app, before))
    app.wait(frames=3)
    ev.expect(changed, "(the grid changed once Clock arrived)", fmt(shown(app)))
    grid_is(ev, app, want, what)


@check("transform-34")
@evidence
def transform_34(app, midi, ev):
    latched_step(app, midi, ev, [("Blue", [(4, 4)])], ["Up", "Right"], {(5, 3): "Blue"},
                 "Blue is at column 5, row 3 (one cell up and one right in the same step)")


@check("transform-35")
@evidence
def transform_35(app, midi, ev):
    latched_step(app, midi, ev, [("Blue", [(8, 1)])], ["Up", "Right"], {(1, 8): "Blue"}, "Blue is at column 1, row 8",
                 wrap=True)


@check("transform-36")
@evidence
def transform_36(app, midi, ev):
    latched_step(app, midi, ev, [("Blue", [(8, 4)])], ["Up", "Right"], {}, "the grid is empty")


@check("transform-37")
@evidence
def transform_37(app, midi, ev):
    latched_step(app, midi, ev, [("Blue", [(1, 1)])], ["Left", "Up"], {(8, 8): "Blue"}, "Blue is at column 8, row 8",
                 kind_name="Flip")


@check("transform-38")
@evidence
def transform_38(app, midi, ev):
    latched_step(app, midi, ev, [("Blue", [(1, 1)]), ("Red", [(2, 1)]), ("Yellow", [(3, 1)]), ("Green", [(4, 1)])],
                 ["Left", "Up"], {(1, 1): "Red", (2, 1): "Yellow", (3, 1): "Blue", (4, 1): "Green"},
                 "column 1, row 1 is Red, column 2 Yellow, column 3 Blue and column 4 Green", kind_name="Swap")


@check("transform-39")
@evidence
def transform_39(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    hold = 0.5
    app.press(name="DirRight")
    t0 = time.time()
    app.wait(seconds=hold)
    app.release(name="DirRight")
    held = time.time() - t0
    app.wait(frames=3)
    column = blue_column(app, 4)
    # one move at the press, then one at each of 0.3, 0.4, 0.5 s …: judged from the measured hold time (the commands'
    # own latency makes the hold run longer than asked), allowing one move either way for where the release lands
    # the plan held it for 1 s, which runs Blue off the grid (corrected to half a second: see the transform report)
    moves = 1 + (int((held - 0.3) / 0.1 + 1e-6) + 1 if held >= 0.3 else 0)
    want = [c for c in (moves, moves + 1, moves + 2) if c <= 8]    # column 1 + moves, ± one move
    ev.expect(column is not None and column in want and column >= 3,
              "Blue has moved several columns (one at once, then one every 0.1 s after 0.3 s)",
              "held %.2f s (%d moves expected, column %s ± 1): Blue is at column %s, row 4 (%s)"
              % (held, moves, 1 + moves, column, fmt(shown(app))))
    app.wait(seconds=0.6)
    ev.equal(blue_column(app, 4), column, "it stops when the button is let go")


# ---- mac-transform-random ----

@check("transform-40")
@evidence
def transform_40(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    kind(app, "Random")
    press(app, "Up", times=2)
    press(app, "Right")
    count_is(ev, app, 4)
    ev.equal(at(app, 4, 4), "Blue", "column 4, row 4 is still Blue")


@check("transform-41")
@evidence
def transform_41(app, midi, ev):
    app.page("Transform")
    random_count(app, 10)
    kind(app, "Random")
    press(app, "Up", times=2)
    press(app, "Left")
    count_is(ev, app, 7)


@check("transform-42")
@evidence
def transform_42(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    seen = press(app, "Down", watch=True)
    ev.expect(said(seen, "Random emitters +1"), "the message line shows “Random emitters +1”", seen)


@check("transform-43")
@evidence
def transform_43(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    app.press(name="DirUp")
    app.wait(seconds=8)
    app.release(name="DirUp")
    app.wait(frames=3)
    seen = press(app, "Up", watch=True)
    ev.expect(said(seen, "Random emitters +64"), "the message line shows “Random emitters +64”", seen)


@check("transform-44")
@evidence
def transform_44(app, midi, ev):
    app.page("Transform")
    random_count(app, 63)
    kind(app, "Random")
    press(app, "Up", times=2)
    press(app, "Right")
    count_is(ev, app, 64)
    ev.equal(len(shown(app)), 64, "every cell holds an emitter")


@check("transform-45")
@evidence
def transform_45(app, midi, ev):
    app.page("Transform")
    random_count(app, 64)
    kind(app, "Random")
    press(app, "Right")
    seen = undo(app)
    count_is(ev, app, 0, "Emitters shows 0 (Cmd+Z undid the Random count, as the press left nothing to undo)")
    ev.note("messages at Cmd+Z: %r" % seen)


@check("transform-46")
@evidence
def transform_46(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    press(app, "Left")
    # the plan expected "Nothing to undo", which ↩ only says when pressed while enabled (corrected: see the report)
    ev.equal(app.one(name="Undo")["enabled"], False, "↩ Undo stays dimmed (there is nothing to undo)")
    seen = undo(app)
    ev.expect(not [t for t in seen if t.startswith("Undo:")], "Cmd+Z does nothing: no “Undo:” message appears", seen)
    grid_is(ev, app, {}, "the grid stays empty")


def random_box(app):
    return app.one(name="RandomCount")["value"], app.text("RandomCountValue")


@check("transform-47")
@evidence
def transform_47(app, midi, ev):
    app.page("Transform")
    random_count(app, 10)
    count_is(ev, app, 10)
    ev.equal(app.text("RandomCountValue"), "10", "the value box beside the slider shows 10")


@check("transform-48")
@evidence
def transform_48(app, midi, ev):
    app.page("Transform")
    random_count(app, 10)
    random_count(app, 4)
    count_is(ev, app, 4)


@check("transform-49")
@evidence
def transform_49(app, midi, ev):
    app.page("Transform")
    random_count(app, 10)
    random_count(app, 0)
    grid_is(ev, app, {}, "the grid is empty")
    count_is(ev, app, 0)


@check("transform-50")
@evidence
def transform_50(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1), (2, 1))
    app.key("k")
    app.wait(frames=3)
    ev.equal(random_box(app), (0, "0"), "Transform › Random count shows 0 (slider, value box)")


@check("transform-51")
@evidence
def transform_51(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1), (2, 1))
    app.key("k")
    app.wait(frames=3)
    app.key("x")
    app.wait(frames=3)
    ev.equal(random_box(app), (2, "2"), "Transform › Random count shows 2 (slider, value box)")


@check("transform-52")
@evidence
def transform_52(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1), (2, 1), (3, 1))
    ev.equal(random_box(app), (3, "3"), "Transform › Random count's slider and value box show 3")


@check("transform-53")
@evidence
def transform_53(app, midi, ev):
    app.page("Transform")
    set_tempo(app, 30)
    kind(app, "Random")
    setting(app, "Latch", "On")
    seen = press(app, "Up", watch=True)
    ev.expect(said(seen, "Random emitters +2"), "the message line shows “Random emitters +2” at once", seen)
    ev.expect("Up" not in lit_dirs(app), "▲ Up isn't lit", "lit: %r" % lit_dirs(app))


def count_now(app):
    return int(app.readouts().get("EMITTERS") or -1)


@check("transform-54")
@evidence
def transform_54(app, midi, ev):
    app.page("Transform")
    set_tempo(app, 30)
    kind(app, "Random")
    setting(app, "Latch", "On")
    press(app, "Right")
    changes = watch(app, 8, lambda: count_now(app))
    values = [v for _, v in changes]
    ok_steps = all(b - a == 1 for a, b in zip(values, values[1:]))
    regular, gaps = steady_steps(changes, 2.0)
    ev.expect(ok_steps and len(values) >= 4 and regular, "Emitters goes up by 1 every 2 s",
              "Emitters over 8 s: %s; gaps %s" % (", ".join("%s at %.1f s" % (v, t) for t, v in changes), gaps))


@check("transform-55")
@evidence
def transform_55(app, midi, ev):
    app.page("Transform")
    set_tempo(app, 30)
    random_count(app, 2)
    kind(app, "Random")
    setting(app, "Latch", "On")
    press(app, "Left")
    changes = watch(app, 8, lambda: count_now(app))
    values = [v for _, v in changes]
    regular, gaps = steady_steps(changes, 2.0)
    ev.expect(values == [2, 1, 0] and regular and changes[-1][0] < 5.0,
              "Emitters goes down by 1 every 2 s to 0, then stays at 0",
              "Emitters over 8 s: %s; gaps %s" % (", ".join("%s at %.1f s" % (v, t) for t, v in changes), gaps))


@check("transform-56")
@evidence
def transform_56(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    press(app, "Up", times=2)
    kind(app, "Shift")
    kind(app, "Random")
    seen = press(app, "Up", watch=True)
    ev.expect(said(seen, "Random emitters +4"), "the message line shows “Random emitters +4”", seen)


# ---- mac-transform-colours ----

@check("transform-57")
@evidence
def transform_57(app, midi, ev):
    app.page("Transform")
    ev.equal(lit_circles(app), COLOURS, "the four circles in Colours taking part are lit, none dimmed")


@check("transform-58")
@evidence
def transform_58(app, midi, ev):
    app.page("Transform")
    circle(app, "Red")
    ev.equal(lit_circles(app), ["Blue", "Yellow", "Green"], "the Red circle is dimmed; Blue, Yellow and Green stay lit")


@check("transform-59")
@evidence
def transform_59(app, midi, ev):
    app.page("Transform")
    circle(app, "Red", "Red")
    ev.expect("Red" in lit_circles(app), "the Red circle is lit again", "lit: %r" % lit_circles(app))


@check("transform-60")
@evidence
def transform_60(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (1, 3))
    circle(app, "Red")
    press(app, "Right")
    grid_is(ev, app, {(2, 1): "Blue", (1, 3): "Red"}, "Blue is at column 2, row 1; Red is still at column 1, row 3")


@check("transform-61")
@evidence
def transform_61(app, midi, ev):
    app.page("Transform")
    setting(app, "Overlap", "Delete")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 1))
    circle(app, "Red")
    press(app, "Right")
    grid_is(ev, app, {(2, 1): "Red"}, "Red is still at column 2, row 1; Blue is gone: column 1, row 1 is empty")
    count_is(ev, app, 1)


@check("transform-62")
@evidence
def transform_62(app, midi, ev):
    app.page("Transform")
    setting(app, "Overlap", "Delete")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (8, 1))
    kind(app, "Flip")
    circle(app, "Red")
    press(app, "Left")
    grid_is(ev, app, {(8, 1): "Red"}, "Red is still at column 8, row 1; Blue is gone")
    count_is(ev, app, 1)


@check("transform-63")
@evidence
def transform_63(app, midi, ev):
    app.page("Transform")
    setting(app, "Overlap", "Delete")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (8, 1))
    kind(app, "Rotate")
    circle(app, "Red")
    press(app, "Right")
    grid_is(ev, app, {(8, 1): "Red"}, "Red is still at column 8, row 1; Blue is gone")
    count_is(ev, app, 1)


@check("transform-64")
@evidence
def transform_64(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    circle(app, *COLOURS)
    press(app, "Right")
    grid_is(ev, app, {(4, 4): "Blue"}, "Blue is still at column 4, row 4")


@check("transform-65")
@evidence
def transform_65(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    circle(app, "Blue", "Yellow", "Green")
    press(app, "Up", times=4)
    press(app, "Right")
    count_is(ev, app, 5)
    colours = sorted(set(shown(app).values()))
    ev.equal(colours, ["Red"], "all five are Red")


@check("transform-66")
@evidence
def transform_66(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 1))
    kind(app, "Random")
    circle(app, "Blue")
    press(app, "Left")
    grid_is(ev, app, {(1, 1): "Blue"}, "Blue is still at column 1, row 1; Red is gone")


@check("transform-67")
@evidence
def transform_67(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 1), (3, 1))
    kind(app, "Random")    # the circles set the selected transform's colours (Shift by default)
    circle(app, "Red")
    set_slider(app, "RandomCount", 0)    # the app keeps the count to what can stay (checked below)
    app.wait(frames=3)
    grid_is(ev, app, {(2, 1): "Red", (3, 1): "Red"}, "the two Red emitters are still there and Blue is gone")
    ev.equal(random_box(app), (2, "2"), "Random count shows 2 (slider, value box)")


@check("transform-68")
@evidence
def transform_68(app, midi, ev):
    app.page("Transform")
    four_colours(app)
    kind(app, "Swap")
    circle(app, "Red", "Green")
    press(app, "Left")
    grid_is(ev, app, {(1, 1): "Yellow", (2, 1): "Red", (3, 1): "Blue", (4, 1): "Green"},
            "column 1, row 1 is Yellow and column 3, row 1 Blue; Red (column 2) and Green (column 4) are unchanged")


@check("transform-69")
@evidence
def transform_69(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 1))
    kind(app, "Swap")
    circle(app, "Red", "Yellow", "Green")
    press(app, "Left")
    grid_is(ev, app, {(1, 1): "Blue", (2, 1): "Red"}, "Blue is still at column 1, row 1 and Red at column 2, row 1")


@check("transform-70")
@evidence
def transform_70(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Green", (4, 1))
    kind(app, "Swap")
    circle(app, "Green")
    press(app, "Up")
    grid_is(ev, app, {(1, 1): "Blue", (4, 1): "Green"}, "Blue is still at column 1, row 1 and Green at column 4, row 1")


@check("transform-71")
@evidence
def transform_71(app, midi, ev):
    app.page("Transform")
    circle(app, "Red")
    kind(app, "Flip")
    ev.equal(lit_circles(app), COLOURS, "all four circles are lit (Flip's own colours)")


@check("transform-72")
@evidence
def transform_72(app, midi, ev):
    app.page("Transform")
    circle(app, "Red")
    kind(app, "Flip")
    kind(app, "Shift")
    ev.equal(lit_circles(app), ["Blue", "Yellow", "Green"], "the Red circle is dimmed and the other three lit")
