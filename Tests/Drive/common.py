"""Helpers the check scripts share: the plan's terms (Start afresh, test frames, cells) as steps and readings."""

import time

from drive import MONITOR, DriveError

# the grid's tints for each colour (GridConfig), as the driver reads them
TINTS = {"#666666ff": None, "#0186ffff": "Blue", "#ff0000ff": "Red", "#ffeb04ff": "Yellow", "#00ff00ff": "Green"}
COLOURS = ["Blue", "Red", "Yellow", "Green"]


def colour_at(app, column, row):
    """The colour shown at a cell (None for empty), from its tint."""
    tint = app.one(name="Cell%d%d" % (column - 1, 8 - row))["tint"]
    return TINTS.get(tint, tint)


def emitters(app):
    """What the frame holds, from the app itself: {(column, row): colour}."""
    groups = app.get("FrameManager:PublishedCurrentFrame")["StartGroups"]
    out = {}
    for c, g in enumerate(groups):
        bits = int(g)
        for i in range(64):
            if bits >> i & 1:
                out[(i // 8 + 1, i % 8 + 1)] = COLOURS[c]
    return out


def cell_number(column, row):
    return (column - 1) * 8 + (row - 1)


def out_monitor(app):
    """Choose the monitor as Out (top right)."""
    if app.text("OutDevice") != MONITOR:
        app.choose("OutDevice", MONITOR)


def test_frames(app, n):
    """The plan's test frames 1–n: frame k holds one Blue emitter at column k, row 1; ends on frame 1."""
    app.click_cell(1, 1)
    for k in range(2, n + 1):
        app.click(name="New")
        app.wait(frames=2)
        app.click_cell(k, 1)
    app.click(name="FrameStart")
    app.wait(frames=3)


def frame_cc(n):
    """What the monitor shows when test frame n arrives: Blue placed at its cell."""
    return "CC 11 = %d ch1" % cell_number(n, 1)


def wait_readout(app, label, value, timeout=5.0):
    """Waits until a readout shows a value; returns what it shows then."""
    until = time.time() + timeout
    while True:
        shown = app.readouts().get(label)
        if shown == value or time.time() > until:
            return shown
        app.wait(frames=1)


def wait_frame_arrives(midi, n, mark, timeout=5.0):
    return midi.wait_for(frame_cc(n), mark, timeout=timeout)


def message_seen(app, text, timeout=2.0):
    """Waits for the message line to show a text (it can be replaced soon after); returns the last seen."""
    until = time.time() + timeout
    seen = None
    while time.time() < until:
        seen = app.status()
        if seen == text:
            return seen
        app.wait(frames=1)
    return seen


def lit(element):
    return any(c in element["cls"].split() for c in ("seg-opt--on", "btn--on", "emitter--selected"))
