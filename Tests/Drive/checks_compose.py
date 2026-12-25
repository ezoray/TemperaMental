"""Compose (Docs/test-plan/drafts/compose.json): drawing, 2-Lane / mute / recording, frame commands, the frame bar and
readouts, the Sequence strip and the canvas. Follow Tempera and the files are in checks_compose_files.py, which uses the
helpers here. Checks scripted earlier (checks_first.py, checks_drag.py) aren't repeated."""

import os
import struct
import subprocess
import tempfile
import time

from common import TINTS, COLOURS, out_monitor, cell_number, message_seen, lit
from drive import SENDER, DriveError, now_ns
from plan import check

KEY = {"Blue": "1", "Red": "2", "Yellow": "3", "Green": "4"}
GREY = "#666666ff"


# ---- what the screen shows ----

def grid(app):
    """What every cell of the grid shows, from its tint: {(column, row): "Blue" … , None for plain grey, or the tint itself
    (a 2-Lane lane's tint, a muted colour)}."""
    out = {}
    for e in app.tree(within={"name": "Grid"}):
        n = e.get("name") or ""
        if len(n) == 6 and n.startswith("Cell"):
            out[(int(n[4]) + 1, 8 - int(n[5]))] = TINTS.get(e["tint"], e["tint"])
    return out


def placed(app):
    """The cells the grid shows an emitter in: {(column, row): colour}."""
    return {k: v for k, v in grid(app).items() if v in COLOURS}


def show(cells):
    return ", ".join("%s at column %d, row %d" % (v, c, r) for (c, r), v in sorted(cells.items())) or "an empty grid"


def frame_readout(app):
    return app.readouts().get("FRAME")


def settled(app, fn, want, timeout=3.0):
    """Reads fn() every couple of frames until it gives want or the time is up; returns what it gave last."""
    end = time.time() + timeout
    while True:
        v = fn()
        if v == want or time.time() > end:
            return v
        app.wait(frames=2)


def keys(app, *ks, **kw):
    r = app.key(*ks, **kw)
    app.wait(frames=2)
    return r


def draw(app, colour, column, row):
    """The plan's "Draw <colour> at <cell>": the colour's key, then a click on the cell."""
    keys(app, KEY[colour])
    app.click_cell(column, row)


def numbered(app, n):
    """Click column 1, row 1 (frame 1); then for each next frame press K and click column k, row 1. Ends on frame n."""
    app.click_cell(1, 1)
    for k in range(2, n + 1):
        keys(app, "k")
        app.click_cell(k, 1)


def press_k(app, times):
    keys(app, *["k"] * times)


def sequence(app):
    """Every frame's start emitters, from the app: [{(column, row): colour}, …]."""
    out = []
    for snap in app.get("FrameManager:PublishedSequence") or []:
        out.append(cells_of(snap["StartGroups"]))
    return out


def cells_of(groups):
    out = {}
    for colour, g in enumerate(groups):
        bits = int(g)
        for i in range(64):
            if bits >> i & 1:
                out[(i // 8 + 1, i % 8 + 1)] = COLOURS[colour]
    return out


# ---- messages ----

def history(app):
    """Everything the message line has said (Setup › Log's list), oldest first."""
    return [e["Text"] for e in (app.get("LogMan:History") or [])]


def new_messages(app, before):
    """Messages said since `before` (a history() taken earlier). The history keeps its last 100."""
    now = history(app)
    if len(before) < 100:
        return now[len(before):]
    # full: the new ones are what follows the longest end of `before` that starts `now`
    for k in range(len(before), -1, -1):
        if now[:k] == before[len(before) - k:]:
            return now[k:]
    return now


def said(app, text, timeout=2.0):
    """Waits for the message line to show text; returns what it showed last."""
    return message_seen(app, text, timeout)


def tooltip(app, **element):
    """Hovers over an element for a second; the tooltips shown."""
    app.move(**element)
    app.wait(seconds=1.0)
    return [e.get("text") for e in app.find(cls="tooltip--shown")]


# ---- the monitor ----

def calm(app, seconds=0.4):
    app.wait(seconds=seconds)


def after(app, midi, action, seconds=0.6):
    """What reaches the monitor from an action: marks, acts, waits, reads."""
    m = midi.mark()
    action()
    app.wait(seconds=seconds)
    return midi.texts(m)


def ports(app, sender=True, record=False, ev=None):
    """Choose the sender as In (if asked) and the monitor as Out (top right). (record, ev: unused, kept for callers.)"""
    out_monitor(app)
    if sender and app.text("InDevice") != SENDER:
        app.choose("InDevice", SENDER)
    calm(app)


# ---- pages and settings ----

def setup_settings(app):
    app.page("Setup")
    if app.seg_value("SetupSectionSeg") != "Settings":
        app.seg("SetupSectionSeg", "Settings")


def setup_log(app):
    """F6, then F6 again until Setup › Log is shown; the Log's lines."""
    keys(app, "f6")
    for _ in range(3):
        if app.seg_value("SetupSectionSeg") == "Log":
            break
        keys(app, "f6")
    app.wait(frames=4)
    return [e.get("text") for e in app.find(cls="log-text")]


def two_lane(app, colour, compose=True):
    """Setup › Settings › Tempera › 2-Lane › <colour>, then F1."""
    setup_settings(app)
    app.click(name="TwoLane" + colour)
    app.wait(frames=2)
    if compose:
        keys(app, "f1")


def midi_channel_up(app):
    """Setup › Settings › Tempera › MIDI channel + once (2), then F1."""
    setup_settings(app)
    app.click(name="ChannelPlus")
    app.wait(frames=2)
    keys(app, "f1")


def record_now(app, trigger="Now"):
    """Record › Recording › Trigger › <trigger>, F1, then Record (bottom right); the recorder's state then."""
    app.page("Record")
    app.seg("RecordTriggerSeg", trigger)
    keys(app, "f1")
    app.click(name="RecordTransport")
    want = "Recording" if trigger == "Now" else "Armed"
    return settled(app, lambda: app.get("MidiRecorder:State"), want)


def locked(app, names, within=None):
    """Which of the named controls can't be used (dimmed: not enabled), and which can."""
    out = {}
    for n in names:
        spec = {"name": n}
        if within:
            spec["within"] = {"name": within}
        found = app.find(**spec)
        out[n] = None if not found else not found[0]["enabled"]
    return out


# ---- the frame slider ----

def slider_parts(app, name="FrameSlider"):
    whole = app.one(name=name)
    dragger = app.one(name="unity-dragger", within={"name": name})
    track = app.one(name="unity-drag-container", within={"name": name})
    return whole, dragger, track


def knob_end(app, name="FrameSlider"):
    """Where the slider's knob sits: "left", "right" or "middle", from its place on the track."""
    _, d, t = slider_parts(app, name)
    left = d["rect"][0] - t["rect"][0]
    right = (t["rect"][0] + t["rect"][2]) - (d["rect"][0] + d["rect"][2])
    return "left" if left <= 1.5 else "right" if right <= 1.5 else "middle"


def slider_point(app, value, name):
    """The point on a slider's track where the knob's centre sits for a value."""
    whole, d, t = slider_parts(app, name)
    low, high = whole["range"]
    dw = d["rect"][2]
    x = t["rect"][0] + dw / 2 + (value - low) / float(high - low) * (t["rect"][2] - dw)
    return x, d["rect"][1] + d["rect"][3] / 2


def goto_frame(app, n):
    """Goes to frame n by dragging the frame slider near it, then C or X the rest of the way."""
    x, y = slider_point(app, n, "FrameSlider")
    app.drag({"name": "unity-dragger", "within": {"name": "FrameSlider"}}, {"x": x, "y": y}, frames=20, holdFrames=2)
    app.wait(frames=3)
    for _ in range(12):
        shown = int(frame_readout(app).split("/")[0])
        if shown == n:
            return
        keys(app, *(["c"] * (n - shown) if n > shown else ["x"] * (shown - n)))


# ---- the Sequence strip ----

def strip(app, page="PageCompose"):
    """The strip's seven places: number shown, ringed, empty, enabled, and the rect of each picture."""
    els = app.tree(within={"name": page}, all=True)
    cells = [e for e in els if "seq-cell" in e["cls"].split()]
    thumbs = [e for e in els if "seq-thumb" in e["cls"].split()]
    numbers = [e for e in els if "seq-number" in e["cls"].split()]
    out = []
    for c, t, n in zip(cells, thumbs, numbers):
        cls = c["cls"].split()
        out.append({"number": n.get("text") or "", "ringed": "seq-cell--current" in cls, "empty": "seq-cell--empty" in cls,
                    "enabled": c["enabled"], "rect": c["rect"], "thumb": t["rect"]})
    return out


def numbers(places):
    return [p["number"] for p in places if p["number"]]


def ringed(places):
    return [p["number"] for p in places if p["ringed"]]


SWATCH = {None: (0x2E, 0x31, 0x37), "Blue": (0x01, 0x86, 0xFF), "Red": (0xFF, 0x00, 0x00), "Yellow": (0xFF, 0xEB, 0x04),
          "Green": (0x00, 0xFF, 0x00)}


def read_bmp(path):
    """A BMP's pixels (sips writes 32-bit with bit fields, top-down): a function (x, y) -> (r, g, b)."""
    d = open(path, "rb").read()
    off = struct.unpack_from("<I", d, 10)[0]
    _, w, h, _, bpp, comp = struct.unpack_from("<IiiHHI", d, 14)
    masks = struct.unpack_from("<III", d, 54) if comp == 3 else (0xFF0000, 0xFF00, 0xFF)
    top_down, h = h < 0, abs(h)
    stride = ((w * bpp + 31) // 32) * 4
    size = bpp // 8

    def channel(v, m):
        return (v & m) >> ((m & -m).bit_length() - 1) if m else 0

    def px(x, y):
        x, y = max(0, min(w - 1, x)), max(0, min(h - 1, y))
        i = off + (y if top_down else h - 1 - y) * stride + x * size
        v = int.from_bytes(d[i:i + size], "little")
        return tuple(channel(v, m) for m in masks)
    return px


def nearest(rgb):
    best, dist = None, 1e9
    for name, ref in SWATCH.items():
        dd = sum((a - b) ** 2 for a, b in zip(rgb, ref))
        if dd < dist:
            best, dist = name, dd
    return best if dist < 40 * 40 * 3 else "#%02x%02x%02x" % rgb


def pictures(app, ev, label, page="PageCompose"):
    """What each strip picture shows, read from the pixels of a picture of the window: {frame number: {(column, row):
    colour}}. Each picture is drawn as 8 × 8 squares (FrameUIManager.DrawThumb) inside the thumbnail's border."""
    places = [p for p in strip(app, page) if p["number"]]
    path = ev.shot(label)
    ping = app.send("ping")
    scale = ping["screen"][0] / float(ping["panel"][0])
    x0 = min(p["thumb"][0] for p in places)
    y0 = min(p["thumb"][1] for p in places)
    x1 = max(p["thumb"][0] + p["thumb"][2] for p in places)
    y1 = max(p["thumb"][1] + p["thumb"][3] for p in places)
    cx, cy = int(x0 * scale), int(y0 * scale)
    cw, ch = int((x1 - x0) * scale) + 2, int((y1 - y0) * scale) + 2
    fd, bmp = tempfile.mkstemp(suffix=".bmp")
    os.close(fd)
    try:
        subprocess.run(["sips", "-c", str(ch), str(cw), "--cropOffset", str(cy), str(cx), "-s", "format", "bmp", path,
                        "--out", bmp], check=True, capture_output=True)
        px = read_bmp(bmp)
    finally:
        pass
    out = {}
    for p in places:
        tx, ty, tw, th = p["thumb"]
        # the border: 2 all round on the ringed one, else 2 at the top and 1 at the bottom (Studio.uss .seq-thumb)
        bl, bt, br, bb = (2, 2, 2, 2) if p["ringed"] else (0, 2, 0, 1)
        ax, ay, aw, ah = tx + bl, ty + bt, tw - bl - br, th - bt - bb
        pitch_x, pitch_y = (aw - 1) / 8.0, (ah - 1) / 8.0
        size = min(pitch_x, pitch_y) - 2
        cells = {}
        for col in range(8):
            for row in range(8):
                sx = (ax + 1 + col * pitch_x + size / 2) * scale - cx
                sy = (ay + 1 + row * pitch_y + size / 2) * scale - cy
                colour = nearest(px(int(round(sx)), int(round(sy))))
                if colour is not None:
                    cells[(col + 1, row + 1)] = colour
        out[int(p["number"])] = cells
    try:
        os.remove(bmp)
    except OSError:
        pass
    return out


# =====================================================================================================================
# mac-compose-drawing
# =====================================================================================================================

def circle_draws(app, ev, circle, column, row, first=None):
    if first:
        app.click(name="Draw" + first)
        app.wait(frames=2)
    app.click(name="Draw" + circle)
    app.wait(frames=2)
    app.click_cell(column, row)
    got = placed(app)
    ev.expect(got == {(column, row): circle}, "a %s emitter appears at column %d, row %d" % (circle, column, row), show(got))


@check("compose-4")
def compose_4(app, midi, ev):
    circle_draws(app, ev, "Red", 2, 1)


@check("compose-6")
def compose_6(app, midi, ev):
    circle_draws(app, ev, "Green", 4, 1)


@check("compose-7")
def compose_7(app, midi, ev):
    circle_draws(app, ev, "Blue", 1, 2, first="Green")


def key_draws(app, ev, colour, column, row, first=None):
    if first:
        keys(app, KEY[first])
    keys(app, KEY[colour])
    app.click_cell(column, row)
    got = placed(app)
    ev.expect(got == {(column, row): colour}, "a %s emitter appears at column %d, row %d" % (colour, column, row), show(got))


@check("compose-9")
def compose_9(app, midi, ev):
    key_draws(app, ev, "Yellow", 3, 2)


@check("compose-10")
def compose_10(app, midi, ev):
    key_draws(app, ev, "Green", 4, 2)


@check("compose-11")
def compose_11(app, midi, ev):
    key_draws(app, ev, "Blue", 1, 3, first="Green")


@check("compose-13")
def compose_13(app, midi, ev):
    ports(app, sender=False)
    got = after(app, midi, lambda: app.click(name="DrawRed"), 1.0)
    ev.equal(got, ["CC 10 = 1 ch1"], "the monitor receives CC 10 = 1 on channel 1, and nothing else")


@check("compose-14")
def compose_14(app, midi, ev):
    ports(app, sender=False)
    app.click(name="DrawRed")
    calm(app)
    got = after(app, midi, lambda: keys(app, "2"), 2.0)
    ev.equal(got, [], "nothing more arrives at the monitor within 2 seconds of pressing 2")


@check("compose-15")
def compose_15(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    calm(app)
    got = after(app, midi, lambda: app.click_cell(2, 1))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 11 = 8 ch1"], "after the second click: CC 10 = 0, then CC 11 = 8, both on channel 1")


@check("compose-16")
def compose_16(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "2")
    app.click_cell(1, 1)
    got = placed(app)
    ev.expect(got == {(1, 1): "Red"}, "column 1, row 1 holds a Red emitter, and no Blue", show(got))
    ev.equal(app.readouts()["EMITTERS"], "1", "the Emitters readout shows “1”")


@check("compose-17")
def compose_17(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    keys(app, "2")
    calm(app)
    got = after(app, midi, lambda: app.click_cell(1, 1))
    ev.equal(got, ["CC 10 = 1 ch1", "CC 11 = 0 ch1"], "after the last click: CC 10 = 1, then CC 11 = 0, on channel 1, and no CC 12")


@check("compose-18")
def compose_18(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(1, 1, button="right")
    got = placed(app)
    ev.expect(got == {}, "column 1, row 1 is empty", show(got))
    ev.equal(app.readouts()["EMITTERS"], "0", "the Emitters readout shows “0”")


@check("compose-19")
def compose_19(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(3, 4)
    calm(app)
    got = after(app, midi, lambda: app.click_cell(3, 4, button="right"), 1.0)
    ev.equal(got, ["CC 12 = 19 ch1"], "after the right-click: CC 12 = 19 on channel 1, and nothing else")


@check("compose-21")
def compose_21(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(4, 4, button="right")
    keys(app, "cmd+z")
    got = placed(app)
    ev.expect(got == {}, "column 1, row 1 is empty", show(got))
    ev.equal(said(app, "Undo: Drawing"), "Undo: Drawing", "the message line shows “Undo: Drawing”")


@check("compose-24")
def compose_24(app, midi, ev):
    x, y = app.cell_point(5, 5)
    app.press(x=x, y=y)
    app.wait(seconds=1.0)
    app.release()
    app.wait(frames=3)
    got = placed(app)
    ev.expect(got == {(5, 5): "Blue"}, "column 5, row 5 holds a Blue emitter", show(got))
    ev.equal(app.readouts()["EMITTERS"], "1", "the Emitters readout shows “1”")


@check("compose-26")
def compose_26(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(2, 1)
    keys(app, "cmd+z")
    got = placed(app)
    ev.expect((2, 1) not in got, "column 2, row 1 is empty", show(got))
    ev.expect(got.get((1, 1)) == "Blue", "column 1, row 1 still holds its Blue emitter", show(got))


@check("compose-27")
def compose_27(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "cmd+z")
    keys(app, "cmd+shift+z")
    got = placed(app)
    ev.expect(got == {(1, 1): "Blue"}, "column 1, row 1 holds a Blue emitter again", show(got))
    ev.equal(said(app, "Redo: Drawing"), "Redo: Drawing", "the message line shows “Redo: Drawing”")


@check("compose-28")
def compose_28(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(2, 1)
    app.click_cell(2, 1)
    keys(app, "cmd+z")
    got = placed(app)
    ev.expect((2, 1) not in got, "column 2, row 1 is empty (the undo took back the placement, not the repeat click)", show(got))
    ev.expect(got.get((1, 1)) == "Blue", "column 1, row 1 still holds its Blue emitter", show(got))


@check("compose-29")
def compose_29(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    calm(app)
    got = after(app, midi, lambda: app.click_cell(1, 1), 2.0)
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds of the second click")


@check("compose-31")
def compose_31(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(1, 1, mods=["cmd"])
    got = placed(app)
    ev.expect(got == {}, "column 1, row 1 is empty", show(got))


@check("compose-32")
def compose_32(app, midi, ev):
    app.click_cell(1, 1, mods=["cmd"])
    got = placed(app)
    ev.expect(got == {}, "column 1, row 1 is empty", show(got))
    ev.equal(app.readouts()["EMITTERS"], "0", "the Emitters readout shows “0”")


@check("compose-34")
def compose_34(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(1, 1, mods=["ctrl"])
    got = placed(app)
    ev.expect(got == {}, "column 1, row 1 is empty", show(got))


@check("compose-36")
def compose_36(app, midi, ev):
    app.seg("ToolSeg", "Erase")
    ev.equal(app.seg_value("ToolSeg"), "Erase", "Erase is lit and Draw isn't")
    ev.equal(said(app, "Erase on: click or drag to remove"), "Erase on: click or drag to remove",
             "the message line shows “Erase on: click or drag to remove”")


@check("compose-37")
def compose_37(app, midi, ev):
    app.click_cell(1, 1)
    app.seg("ToolSeg", "Erase")
    app.click_cell(1, 1)
    got = placed(app)
    ev.expect(got == {}, "column 1, row 1 is empty", show(got))


@check("compose-38")
def compose_38(app, midi, ev):
    app.seg("ToolSeg", "Erase")
    app.click_cell(1, 1)
    got = placed(app)
    ev.expect(got == {}, "column 1, row 1 is empty", show(got))
    ev.equal(app.readouts()["EMITTERS"], "0", "the Emitters readout shows “0”")


@check("compose-41")
def compose_41(app, midi, ev):
    keys(app, "o")
    keys(app, "o")
    ev.equal(app.seg_value("ToolSeg"), "Draw", "Compose › Drawing › Tool › Draw is lit")
    ev.equal(said(app, "Erase off"), "Erase off", "the message line shows “Erase off”")


@check("compose-42")
def compose_42(app, midi, ev):
    app.seg("ToolSeg", "Erase")
    app.seg("ToolSeg", "Draw")
    app.click_cell(1, 1)
    got = placed(app)
    ev.expect(got == {(1, 1): "Blue"}, "a Blue emitter appears at column 1, row 1", show(got))


@check("compose-45")
def compose_45(app, midi, ev):
    # press on the Tempo slider's knob, then left across the window onto the grid and along row 5
    knob = {"name": "unity-dragger", "within": {"name": "BpmSlider"}}
    app.press(**knob)
    x8, y5 = app.cell_point(8, 5)
    x1, _ = app.cell_point(1, 5)
    app.move(x=x8, y=y5, frames=30)
    app.release(x=x1, y=y5, frames=20)
    app.wait(frames=3)
    got = placed(app)
    ev.expect(got == {}, "no emitter appears on the grid", show(got))
    ev.equal(app.readouts()["EMITTERS"], "0", "the Emitters readout shows “0”")
    ev.note("Tempo after the drag: %s" % app.text("BpmValue"))


# compose-46 (M442) is not scripted: the driver hands UI Toolkit its pointer event at once and the Input System the
# mouse a frame later, the reverse of real input, so the In menu has closed before MouseManager sees the press and
# picks the grid (it drew at column 4, row 4). It needs a click that reaches UI Toolkit after the Input System.
def compose_46(app, midi, ev):
    app.click(name="InDevice")
    app.wait(frames=4)
    opened = len(app.find(cls="unity-base-dropdown__item"))
    app.click_cell(4, 4)
    app.wait(frames=3)
    still = len(app.find(cls="unity-base-dropdown__item"))
    ev.expect(opened > 0 and still == 0, "the list closes", "items shown: %d with the list open, %d after the click" % (opened, still))
    got = placed(app)
    ev.expect((4, 4) not in got and app.readouts()["EMITTERS"] == "0",
              "no emitter appears at column 4, row 4; the Emitters readout shows “0”",
              "%s; Emitters %s" % (show(got), app.readouts()["EMITTERS"]))


@check("compose-48")
def compose_48(app, midi, ev):
    got = locked(app, ["Undo", "Redo"])
    ev.equal(got, {"Undo": True, "Redo": True}, "Undo (↩) and Redo (↪) in the header are locked")


@check("compose-49")
def compose_49(app, midi, ev):
    for i in range(101):
        app.click_cell(1, 1, button="right" if i % 2 else None)
    ev.note("after the 101 presses: %s" % show(placed(app)))
    keys(app, *["cmd+z"] * 101)
    got = placed(app)
    ev.expect(got == {(1, 1): "Blue"}, "column 1, row 1 holds a Blue emitter: the first click is older than the 100 steps kept",
              show(got))
    ev.equal(locked(app, ["Undo"])["Undo"], True, "Undo (↩) is locked")


@check("compose-50")
def compose_50(app, midi, ev):
    ports(app, sender=False)
    midi_channel_up(app)
    calm(app)
    got = after(app, midi, lambda: app.click_cell(1, 1))
    ev.equal(got, ["CC 10 = 0 ch2", "CC 11 = 0 ch2"], "the monitor receives CC 10 = 0, then CC 11 = 0, both on channel 2")


@check("compose-52")
def compose_52(app, midi, ev):
    ev.equal(tooltip(app, name="DrawRed"), ["Draw Red   ·   2"], "a tooltip reads “Draw Red   ·   2”")


@check("compose-53")
def compose_53(app, midi, ev):
    ev.equal(tooltip(app, name="ToolSeg"), ["Draw or erase   ·   O"], "a tooltip reads “Draw or erase   ·   O”")


# =====================================================================================================================
# mac-compose-lanes
# =====================================================================================================================

@check("compose-54")
def compose_54(app, midi, ev):
    two_lane(app, "Blue", compose=False)
    shown = [c for c in COLOURS if lit(app.one(name="TwoLane" + c))]
    ev.equal(shown, ["Blue"], "the Blue chip is lit; Red, Yellow and Green aren't")


def lane_draw(app, ev, lane, colour, column, row, want):
    two_lane(app, lane)
    if colour != "Blue":
        keys(app, KEY[colour])
    app.click_cell(column, row)
    got = placed(app)
    ev.expect(got == {(column, row): want}, "column %d, row %d holds a %s emitter" % (column, row, want), show(got))


@check("compose-56")
def compose_56(app, midi, ev):
    lane_draw(app, ev, "Blue", "Red", 2, 3, "Blue")


@check("compose-57")
def compose_57(app, midi, ev):
    ports(app, sender=False)
    two_lane(app, "Blue")
    keys(app, "2")
    calm(app)
    got = after(app, midi, lambda: app.click_cell(2, 3))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 11 = 10 ch1"], "after the click: CC 10 = 0, then CC 11 = 10, both on channel 1")


@check("compose-58")
def compose_58(app, midi, ev):
    lane_draw(app, ev, "Blue", "Red", 3, 3, "Red")


@check("compose-59")
def compose_59(app, midi, ev):
    lane_draw(app, ev, "Red", "Blue", 3, 1, "Red")


@check("compose-60")
def compose_60(app, midi, ev):
    lane_draw(app, ev, "Yellow", "Blue", 6, 8, "Yellow")


@check("compose-61")
def compose_61(app, midi, ev):
    lane_draw(app, ev, "Green", "Blue", 7, 1, "Green")


@check("compose-63")
def compose_63(app, midi, ev):
    setup_settings(app)
    app.click(name="TwoLaneBlue")
    app.wait(frames=2)
    app.click(name="TwoLaneBlue")
    app.wait(frames=2)
    keys(app, "f1")
    keys(app, "2")
    app.click_cell(2, 3)
    g = grid(app)
    ev.expect(g[(2, 3)] == "Red", "column 2, row 3 holds a Red emitter", show(placed(app)))
    tints = sorted(set(v for (c, r), v in g.items() if c <= 2 and v not in COLOURS))
    ev.expect(tints == [None], "columns 1 and 2 are no longer tinted (their empty cells plain grey)", repr(tints))


@check("compose-64")
def compose_64(app, midi, ev):
    ports(app, sender=False)
    two_lane(app, "Blue")
    app.click_cell(1, 1)
    keys(app, "2")
    calm(app)
    got = after(app, midi, lambda: app.click_cell(1, 1), 2.0)
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds of the last click: the cell already holds the lane's Blue")


@check("compose-65")
def compose_65(app, midi, ev):
    two_lane(app, "Blue")
    app.click_cell(1, 1)
    keys(app, "2")
    app.click_cell(1, 1)
    keys(app, "cmd+z")
    got = placed(app)
    ev.expect(got == {}, "column 1, row 1 is empty: the undo took back the first click", show(got))
    ev.note("message line after Cmd+Z: %r" % app.status())


@check("compose-66")
def compose_66(app, midi, ev):
    keys(app, "2")
    app.click_cell(1, 1)
    two_lane(app, "Blue")
    got = placed(app)
    ev.expect(got == {(1, 1): "Red"}, "column 1, row 1 still holds a Red emitter", show(got))


@check("compose-67")
def compose_67(app, midi, ev):
    two_lane(app, "Blue", compose=False)
    app.restart()
    setup_settings(app)
    shown = [c for c in COLOURS if lit(app.one(name="TwoLane" + c))]
    ev.equal(shown, [], "on Setup › Settings, no 2-Lane chip is lit")
    keys(app, "f1")
    tints = sorted(set(v for (c, r), v in grid(app).items() if c <= 2), key=repr)
    ev.expect(tints == [None], "columns 1 and 2 of the grid aren't tinted", repr(tints))


@check("compose-70")
def compose_70(app, midi, ev):
    ports(app, sender=False)
    keys(app, "option+1")
    calm(app)
    got = after(app, midi, lambda: app.click_cell(1, 1), 2.0)
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds of the click")
    ev.note("Play › Mute › Blue: %s" % app.find(name="MuteBlue", hidden=True)[0]["cls"])


@check("compose-71")
def compose_71(app, midi, ev):
    ports(app, record=True, ev=ev)
    state = record_now(app)
    ev.note("recorder: %s" % state)
    calm(app, 0.6)
    got = after(app, midi, lambda: app.click_cell(4, 4), 1.5)
    ev.expect((4, 4) not in placed(app), "no emitter is placed at column 4, row 4", show(placed(app)))
    from_click = [t for t in got if t in ("CC 11 = 27 ch1",) or t.startswith("CC 10")]
    ev.expect(state == "Recording" and not from_click, "nothing arrives at the monitor because of the click",
              "recorder %s; after the click: %r" % (state, got))


@check("compose-72")
def compose_72(app, midi, ev):
    ports(app, record=True, ev=ev)
    state = record_now(app)
    ev.equal(state, "Recording", "(step 4) recording starts")
    got = locked(app, ["New", "Duplicate", "ClearFrame", "Copy", "Paste", "Delete"])
    ev.expect(all(got.values()), "Compose › Frames › New, Duplicate, Clear, Copy, Paste and Delete are locked", repr(got))
    tool = {"ToolSeg": not app.one(name="ToolSeg")["enabled"], "ClearColour": not app.one(name="ClearColour")["enabled"]}
    ev.expect(all(tool.values()), "Compose › Drawing › Tool and Clear colour are locked", repr(tool))
    got = locked(app, ["MoveEarlier", "MoveLater", "DeleteAll"])
    ev.expect(all(got.values()), "the Sequence strip's ◀ Move earlier, Move later ► and Delete all frames are locked", repr(got))


@check("compose-73")
def compose_73(app, midi, ev):
    ports(app, record=True, ev=ev)
    press_k(app, 2)
    keys(app, "z")
    state = record_now(app)
    ev.equal(state, "Recording", "(step 5) recording starts")
    got = locked(app, ["FrameStart", "FramePrev", "FrameSlider", "FrameNext", "FrameEnd"])
    ev.expect(all(got.values()), "Start, Prev, the frame slider, Next and End under the grid are locked", repr(got))
    pics = [p for p in strip(app) if p["number"]]
    ev.expect(pics and not any(p["enabled"] for p in pics), "the Sequence strip's pictures are locked",
              "pictures %r enabled: %r" % (numbers(pics), [p["enabled"] for p in pics]))


@check("compose-74")
def compose_74(app, midi, ev):
    ports(app, record=True, ev=ev)
    state = record_now(app)
    ev.equal(state, "Recording", "(step 4) recording starts")
    app.click(name="DrawRed")
    app.wait(frames=3)
    marked = [c for c in COLOURS if lit(app.one(name="Draw" + c))]
    ev.equal(marked, ["Red"], "the Red circle is marked as the draw colour")


@check("compose-75")
def compose_75(app, midi, ev):
    ports(app, record=True, ev=ev)
    state = record_now(app)
    ev.equal(state, "Recording", "(step 4) recording starts")
    got = locked(app, ["Load", "Append", "Save"])
    ev.expect(all(got.values()), "Load…, Append… and Save… in Compose's row are locked", repr(got))
    ev.equal(not app.one(name="FollowSeg")["enabled"], True, "Compose › Drawing › Follow Tempera is locked")


# =====================================================================================================================
# mac-compose-frames
# =====================================================================================================================

def load(app, name=None, button="Load", path=None, answer="file"):
    """Load… / Append… (or Save… with path) through the driver's stand-in dialog; waits for the app to say what it did.
    answer None cancels the dialog. Returns the messages said meanwhile."""
    before = history(app)
    if answer is None:
        app.dialogs([None])
    else:
        app.dialogs([path or app.stage(name)])
    app.click(name=button)
    end = time.time() + 4
    while time.time() < end:
        app.wait(frames=3)
        said_now = new_messages(app, before)
        if answer is None and time.time() > end - 3:
            return said_now
        if any(s.startswith(("Loaded ", "Appended ", "File saved", "No frames", "Couldn't ")) for s in said_now):
            app.wait(frames=6)
            return new_messages(app, before)
    return new_messages(app, before)


PATTERN_1 = {(1, 1): "Blue", (2, 1): "Red"}


def to_counts(app):
    r = app.readouts()
    return r.get("EVENTS"), r.get("NOTES")


def step_to_events(app):
    """Steps with C to the first frame whose Events and Notes readouts are both above 0; returns the readouts there."""
    for _ in range(10):
        r = app.readouts()
        if r["EVENTS"] not in ("0", None) and r["NOTES"] not in ("0", None):
            return r
        keys(app, "c")
    return app.readouts()


@check("compose-76")
def compose_76(app, midi, ev):
    app.click_cell(1, 1)
    app.click(name="New")
    app.wait(frames=3)
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(show(placed(app)), "an empty grid", "the grid is empty")


@check("compose-77")
def compose_77(app, midi, ev):
    keys(app, "k")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")


@check("compose-78")
def compose_78(app, midi, ev):
    keys(app, "k")
    ev.equal(said(app, "New frame"), "New frame", "the message line shows “New frame”")


@check("compose-79")
def compose_79(app, midi, ev):
    numbered(app, 2)
    keys(app, "k", "z")
    keys(app, "k")
    ev.equal(frame_readout(app), "2 / 4", "the Frame readout shows “2 / 4”")
    ev.equal(show(placed(app)), "an empty grid", "the grid is empty")


@check("compose-80")
def compose_80(app, midi, ev):
    numbered(app, 2)
    keys(app, "k", "z")
    keys(app, "k", "c")
    ev.equal(frame_readout(app), "3 / 4", "the Frame readout shows “3 / 4”")
    ev.equal(placed(app), {(2, 1): "Blue"}, "the grid shows the Blue emitter at column 2, row 1 (the old frame 2)")


@check("compose-81")
def compose_81(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    calm(app)
    got = after(app, midi, lambda: keys(app, "k"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 12 = 0 ch1"], "after K the monitor receives CC 10 = 0, then CC 12 = 0, both on channel 1")


@check("compose-82")
def compose_82(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "k")
    keys(app, "cmd+z")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")
    ev.equal(said(app, "Undo: New frame"), "Undo: New frame", "the message line shows “Undo: New frame”")


@check("compose-83")
def compose_83(app, midi, ev):
    keys(app, "k")
    keys(app, "cmd+z")
    keys(app, "cmd+shift+z")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(said(app, "Redo: New frame"), "Redo: New frame", "the message line shows “Redo: New frame”")


@check("compose-84")
def compose_84(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(2, 2)
    app.click(name="Duplicate")
    app.wait(frames=3)
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(placed(app), {(1, 1): "Blue", (2, 2): "Blue"},
             "the grid shows Blue emitters at column 1, row 1 and column 2, row 2")


@check("compose-85")
def compose_85(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "j")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")


@check("compose-86")
def compose_86(app, midi, ev):
    keys(app, "j")
    ev.equal(said(app, "Frame duplicated"), "Frame duplicated", "the message line shows “Frame duplicated”")


@check("compose-87")
def compose_87(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    calm(app)
    got = after(app, midi, lambda: keys(app, "j"), 2.0)
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds of J")


@check("compose-88")
def compose_88(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    r = step_to_events(app)
    ev.note("copied frame %s: Events %s, Notes %s" % (r["FRAME"], r["EVENTS"], r["NOTES"]))
    ev.expect(r["EVENTS"] != "0" and r["NOTES"] != "0", "(step 3) a frame with Events and Notes above 0", repr(r))
    keys(app, "j")
    after_j = app.readouts()
    ev.equal((after_j["EVENTS"], after_j["NOTES"]), (r["EVENTS"], r["NOTES"]),
             "the Events and Notes readouts show the same counts as the frame copied (on %s)" % after_j["FRAME"])


@check("compose-89")
def compose_89(app, midi, ev):
    keys(app, "j")
    keys(app, "cmd+z")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    ev.equal(said(app, "Undo: Duplicate"), "Undo: Duplicate", "the message line shows “Undo: Duplicate”")


@check("compose-90")
def compose_90(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(2, 1)
    app.click(name="ClearFrame")
    app.wait(frames=3)
    ev.equal(show(placed(app)), "an empty grid", "the grid is empty")
    r = app.readouts()
    ev.equal((r["EMITTERS"], r["FRAME"]), ("0", "1 / 1"), "the Emitters readout shows “0”; the Frame readout still shows “1 / 1”")


@check("compose-91")
def compose_91(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "l")
    ev.equal(show(placed(app)), "an empty grid", "the grid is empty")


@check("compose-92")
def compose_92(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "l")
    ev.equal(said(app, "Frame cleared"), "Frame cleared", "the message line shows “Frame cleared”")


@check("compose-93")
def compose_93(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    r = step_to_events(app)
    ev.expect(r["EVENTS"] != "0" and r["NOTES"] != "0", "(step 3) a frame with Events and Notes above 0", repr(r))
    keys(app, "l")
    r = app.readouts()
    ev.equal((r["EVENTS"], r["NOTES"], r["EMITTERS"]), ("0", "0", "0"), "the Events, Notes and Emitters readouts show “0”")


@check("compose-94")
def compose_94(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    app.click_cell(2, 1)
    calm(app)
    got = after(app, midi, lambda: keys(app, "l"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 12 = 0 ch1", "CC 12 = 8 ch1"],
             "after L the monitor receives CC 10 = 0, CC 12 = 0, then CC 12 = 8, all on channel 1")


@check("compose-95")
def compose_95(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "l")
    keys(app, "cmd+z")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")
    ev.equal(said(app, "Undo: Clear frame"), "Undo: Clear frame", "the message line shows “Undo: Clear frame”")


@check("compose-96")
def compose_96(app, midi, ev):
    app.click(name="Copy")
    app.wait(frames=3)
    ev.equal(said(app, "Frame copied"), "Frame copied", "the message line shows “Frame copied”")


@check("compose-97")
def compose_97(app, midi, ev):
    app.click_cell(1, 1)
    app.click(name="Copy")
    app.wait(frames=2)
    keys(app, "k")
    app.click(name="Paste")
    app.wait(frames=3)
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")


@check("compose-98")
def compose_98(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "cmd+c")
    keys(app, "k")
    keys(app, "cmd+v")
    ev.equal((frame_readout(app), placed(app)), ("2 / 2", {(1, 1): "Blue"}),
             "the grid shows the Blue emitter at column 1, row 1 on frame 2")


@check("compose-99")
def compose_99(app, midi, ev):
    keys(app, "cmd+c")
    keys(app, "k")
    keys(app, "cmd+v")
    ev.equal(said(app, "Frame pasted"), "Frame pasted", "the message line shows “Frame pasted”")


@check("compose-100")
def compose_100(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "cmd+c")
    keys(app, "k")
    draw(app, "Red", 3, 3)
    keys(app, "cmd+v")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows only the Blue emitter at column 1, row 1; column 3, row 3 is empty")


@check("compose-101")
def compose_101(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "cmd+c")
    app.click_cell(2, 1)
    keys(app, "k")
    keys(app, "cmd+v")
    ev.equal((frame_readout(app), placed(app)), ("2 / 2", {(1, 1): "Blue"}), "frame 2 shows only the Blue emitter at column 1, row 1")


@check("compose-102")
def compose_102(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "cmd+c")
    keys(app, "k")
    keys(app, "cmd+v")
    keys(app, "k")
    keys(app, "cmd+v")
    ev.equal((frame_readout(app), placed(app)), ("3 / 3", {(1, 1): "Blue"}), "frame 3 shows the Blue emitter at column 1, row 1")


@check("compose-103")
def compose_103(app, midi, ev):
    app.click_cell(1, 1)
    app.click(name="Paste")
    want = "Nothing copied yet: copy a frame first"
    ev.equal(said(app, want), want, "the message line says “%s”" % want)
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid still shows the Blue emitter at column 1, row 1")


@check("compose-104")
def compose_104(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    keys(app, "cmd+c")
    keys(app, "k")
    calm(app)
    got = after(app, midi, lambda: keys(app, "cmd+v"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 11 = 0 ch1"], "after Cmd+V the monitor receives CC 10 = 0, then CC 11 = 0, both on channel 1")


@check("compose-105")
def compose_105(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "cmd+c")
    keys(app, "k")
    keys(app, "cmd+v")
    keys(app, "cmd+z")
    ev.equal((frame_readout(app), placed(app)), ("2 / 2", {}), "frame 2 is empty again")
    ev.equal(said(app, "Undo: Paste"), "Undo: Paste", "the message line shows “Undo: Paste”")


@check("compose-106")
def compose_106(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "cmd+c")
    keys(app, "cmd+z")
    ev.equal(placed(app), {}, "column 1, row 1 is empty")
    ev.equal(said(app, "Undo: Drawing"), "Undo: Drawing", "the message line shows “Undo: Drawing”")


@check("compose-107")
def compose_107(app, midi, ev):
    numbered(app, 2)
    app.click(name="Delete")
    app.wait(frames=3)
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")


@check("compose-108")
def compose_108(app, midi, ev):
    keys(app, "k")
    keys(app, "backspace")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")


@check("compose-109")
def compose_109(app, midi, ev):
    keys(app, "k")
    keys(app, "backspace")
    ev.equal(said(app, "Frame deleted"), "Frame deleted", "the message line shows “Frame deleted”")


@check("compose-110")
def compose_110(app, midi, ev):
    numbered(app, 3)
    keys(app, "z")
    keys(app, "backspace")
    ev.equal(frame_readout(app), "1 / 2", "the Frame readout shows “1 / 2”")
    ev.equal(placed(app), {(2, 1): "Blue"}, "the grid shows the Blue emitter at column 2, row 1")


@check("compose-111")
def compose_111(app, midi, ev):
    numbered(app, 3)
    keys(app, "x")
    keys(app, "backspace")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(placed(app), {(3, 1): "Blue"}, "the grid shows the Blue emitter at column 3, row 1")


@check("compose-112")
def compose_112(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "backspace")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    ev.equal(placed(app), {}, "the grid is empty")


@check("compose-113")
def compose_113(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "backspace")
    keys(app, "cmd+z")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")
    ev.equal(said(app, "Undo: Delete frame"), "Undo: Delete frame", "the message line shows “Undo: Delete frame”")


@check("compose-114")
def compose_114(app, midi, ev):
    numbered(app, 3)
    keys(app, "x")
    keys(app, "backspace")
    keys(app, "cmd+z")
    ev.equal(frame_readout(app), "2 / 3", "the Frame readout shows “2 / 3”")
    ev.equal(placed(app), {(2, 1): "Blue"}, "the grid shows the Blue emitter at column 2, row 1")


@check("compose-115")
def compose_115(app, midi, ev):
    ports(app, sender=False)
    numbered(app, 2)
    calm(app)
    got = after(app, midi, lambda: keys(app, "backspace"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 11 = 0 ch1", "CC 12 = 8 ch1"],
             "after Backspace the monitor receives CC 10 = 0, CC 11 = 0, then CC 12 = 8, all on channel 1")


@check("compose-116")
def compose_116(app, midi, ev):
    numbered(app, 2)
    keys(app, "k")
    app.click(name="DeleteAll")
    app.wait(frames=3)
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    ev.equal(placed(app), {}, "the grid is empty")


@check("compose-117")
def compose_117(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "k", "k")
    keys(app, "cmd+backspace")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    ev.equal(placed(app), {}, "the grid is empty")


@check("compose-118")
def compose_118(app, midi, ev):
    keys(app, "k", "k")
    keys(app, "cmd+backspace")
    ev.equal(said(app, "All frames deleted"), "All frames deleted", "the message line shows “All frames deleted”")


@check("compose-119")
def compose_119(app, midi, ev):
    numbered(app, 3)
    keys(app, "x")
    keys(app, "cmd+backspace")
    keys(app, "cmd+z")
    ev.equal(frame_readout(app), "2 / 3", "the Frame readout shows “2 / 3”")
    ev.equal(placed(app), {(2, 1): "Blue"}, "the grid shows the Blue emitter at column 2, row 1")
    ev.equal(said(app, "Undo: Delete all"), "Undo: Delete all", "the message line shows “Undo: Delete all”")


@check("compose-120")
def compose_120(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    draw(app, "Red", 2, 1)
    calm(app)
    got = after(app, midi, lambda: keys(app, "cmd+backspace"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 12 = 0 ch1", "CC 10 = 1 ch1", "CC 12 = 8 ch1"],
             "after Cmd+Backspace the monitor receives CC 10 = 0, CC 12 = 0, CC 10 = 1, then CC 12 = 8, all on channel 1")


@check("compose-121")
def compose_121(app, midi, ev):
    numbered(app, 2)
    keys(app, "z")
    app.click(name="MoveLater")
    app.wait(frames=3)
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")


@check("compose-122")
def compose_122(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "k")
    keys(app, "z")
    keys(app, "shift+c")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")


@check("compose-123")
def compose_123(app, midi, ev):
    keys(app, "k", "z")
    keys(app, "shift+c")
    ev.equal(said(app, "Frame moved to 2"), "Frame moved to 2", "the message line shows “Frame moved to 2”")


@check("compose-124")
def compose_124(app, midi, ev):
    keys(app, "k")
    app.click_cell(2, 1)
    app.click(name="MoveEarlier")
    app.wait(frames=3)
    ev.equal(frame_readout(app), "1 / 2", "the Frame readout shows “1 / 2”")
    ev.equal(placed(app), {(2, 1): "Blue"}, "the grid shows the Blue emitter at column 2, row 1")
    ev.equal(said(app, "Frame moved to 1"), "Frame moved to 1", "the message line shows “Frame moved to 1”")


@check("compose-125")
def compose_125(app, midi, ev):
    keys(app, "k")
    app.click_cell(2, 1)
    keys(app, "shift+x")
    ev.equal(frame_readout(app), "1 / 2", "the Frame readout shows “1 / 2”")
    ev.equal(placed(app), {(2, 1): "Blue"}, "the grid shows the Blue emitter at column 2, row 1")


def no_new(app, ev, before, what="no new message appears"):
    app.wait(seconds=0.5)
    got = new_messages(app, before)
    ev.expect(got == [], what, "new messages: %r" % got)


FIRST_FRAME, LAST_FRAME = "That's the first frame", "That's the last frame"


@check("compose-126")
def compose_126(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "k", "z")
    keys(app, "shift+x")
    ev.equal(said(app, FIRST_FRAME), FIRST_FRAME, "the message line says “%s”" % FIRST_FRAME)
    ev.equal((frame_readout(app), placed(app)), ("1 / 2", {(1, 1): "Blue"}),
             "the Frame readout shows “1 / 2” and the grid still shows column 1, row 1")


@check("compose-127")
def compose_127(app, midi, ev):
    keys(app, "k", "z")
    keys(app, "shift+x")
    keys(app, "cmd+z")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    ev.equal(said(app, "Undo: New frame"), "Undo: New frame", "the message line shows “Undo: New frame”")


@check("compose-128")
def compose_128(app, midi, ev):
    keys(app, "k")
    app.click_cell(2, 1)
    keys(app, "shift+c")
    ev.equal(said(app, LAST_FRAME), LAST_FRAME, "the message line says “%s”" % LAST_FRAME)
    ev.equal((frame_readout(app), placed(app)), ("2 / 2", {(2, 1): "Blue"}),
             "the Frame readout shows “2 / 2” and the grid still shows column 2, row 1")


@check("compose-129")
def compose_129(app, midi, ev):
    app.click_cell(1, 1)
    app.wait(seconds=0.3)
    before = history(app)
    keys(app, "shift+c", "shift+x")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    app.wait(seconds=0.3)
    ev.equal(new_messages(app, before), [LAST_FRAME, FIRST_FRAME],
             "the message line says “%s”, then “%s”" % (LAST_FRAME, FIRST_FRAME))


@check("compose-130")
def compose_130(app, midi, ev):
    numbered(app, 2)
    keys(app, "z", "shift+c")
    keys(app, "cmd+z")
    ev.equal(frame_readout(app), "1 / 2", "the Frame readout shows “1 / 2”")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid shows the Blue emitter at column 1, row 1")
    ev.equal(said(app, "Undo: Move frame"), "Undo: Move frame", "the message line shows “Undo: Move frame”")


@check("compose-131")
def compose_131(app, midi, ev):
    ports(app, sender=False)
    numbered(app, 2)
    keys(app, "z")
    calm(app, 0.6)
    got = after(app, midi, lambda: keys(app, "shift+c"), 2.0)
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds of Shift+C: the frame shown is the same")


@check("compose-132")
def compose_132(app, midi, ev):
    keys(app, "3")
    ev.equal(app.text("ClearColour"), "Clear Yellow", "Compose › Drawing › Clear colour reads “Clear Yellow”")


@check("compose-133")
def compose_133(app, midi, ev):
    app.click_cell(1, 1)
    draw(app, "Red", 2, 1)
    keys(app, "1")
    app.click(name="ClearColour")
    app.wait(frames=3)
    ev.equal(placed(app), {(2, 1): "Red"}, "column 1, row 1 is empty; column 2, row 1 still holds its Red emitter")


@check("compose-134")
def compose_134(app, midi, ev):
    app.click_cell(1, 1)
    draw(app, "Red", 2, 1)
    keys(app, "shift+l")
    ev.equal(placed(app), {(1, 1): "Blue"}, "column 2, row 1 is empty; column 1, row 1 still holds its Blue emitter")


@check("compose-135")
def compose_135(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "shift+l")
    ev.equal(said(app, "Blue cleared from frame 1"), "Blue cleared from frame 1",
             "the message line shows “Blue cleared from frame 1”")


@check("compose-136")
def compose_136(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "2")
    keys(app, "shift+l")
    ev.equal(said(app, "No Red in this frame"), "No Red in this frame", "the message line shows “No Red in this frame”")
    ev.equal(placed(app), {(1, 1): "Blue"}, "column 1, row 1 still holds its Blue emitter")


@check("compose-137")
def compose_137(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    draw(app, "Red", 2, 1)
    keys(app, "1")
    calm(app)
    got = after(app, midi, lambda: keys(app, "shift+l"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 12 = 0 ch1"],
             "after Shift+L the monitor receives CC 10 = 0, then CC 12 = 0, both on channel 1, and nothing for column 2, row 1")


@check("compose-138")
def compose_138(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "shift+l")
    keys(app, "cmd+z")
    ev.equal(placed(app), {(1, 1): "Blue"}, "column 1, row 1 holds its Blue emitter again")
    ev.equal(said(app, "Undo: Clear Blue"), "Undo: Clear Blue", "the message line shows “Undo: Clear Blue”")


@check("compose-139")
def compose_139(app, midi, ev):
    ev.equal(tooltip(app, name="Paste"), ["Paste frame   ·   Cmd+V"], "a tooltip reads “Paste frame   ·   Cmd+V”")


@check("compose-140")
def compose_140(app, midi, ev):
    ev.equal(tooltip(app, name="DeleteAll"), ["Delete all frames   ·   Cmd+Backspace"],
             "a tooltip reads “Delete all frames   ·   Cmd+Backspace”")


# =====================================================================================================================
# mac-compose-framebar
# =====================================================================================================================

@check("compose-141")
def compose_141(app, midi, ev):
    labels = [app.one(name="ReadoutLabel%d" % i) for i in range(4)]
    values = [app.text("ReadoutValue%d" % i) for i in range(4)]
    order = sorted(range(4), key=lambda i: labels[i]["rect"][0])
    ev.equal([labels[i].get("text") for i in order], ["FRAME", "EMITTERS", "EVENTS", "NOTES"],
             "the readouts are labelled “FRAME”, “EMITTERS”, “EVENTS” and “NOTES”, left to right")
    ev.equal([values[i] for i in order], ["1 / 1", "0", "0", "0"], "they show “1 / 1”, “0”, “0” and “0”")


def bar_step(app, ev, before_keys, button=None, key=None, want_frame=None, want_cell=None):
    numbered(app, 3)
    if before_keys:
        keys(app, *before_keys)
    if button:
        app.click(name=button)
        app.wait(frames=3)
    if key:
        keys(app, key)
    ev.equal(frame_readout(app), want_frame, "the Frame readout shows “%s”" % want_frame)
    if want_cell:
        ev.equal(placed(app), {want_cell: "Blue"}, "the grid shows the Blue emitter at column %d, row %d" % want_cell)


@check("compose-142")
def compose_142(app, midi, ev):
    bar_step(app, ev, ["z"], button="FrameNext", want_frame="2 / 3", want_cell=(2, 1))


@check("compose-143")
def compose_143(app, midi, ev):
    bar_step(app, ev, ["z"], key="c", want_frame="2 / 3")


@check("compose-144")
def compose_144(app, midi, ev):
    bar_step(app, ev, [], button="FramePrev", want_frame="2 / 3", want_cell=(2, 1))


@check("compose-145")
def compose_145(app, midi, ev):
    bar_step(app, ev, [], key="x", want_frame="2 / 3")


@check("compose-146")
def compose_146(app, midi, ev):
    bar_step(app, ev, [], button="FrameStart", want_frame="1 / 3", want_cell=(1, 1))


@check("compose-147")
def compose_147(app, midi, ev):
    bar_step(app, ev, [], key="z", want_frame="1 / 3")


@check("compose-148")
def compose_148(app, midi, ev):
    bar_step(app, ev, ["z"], button="FrameEnd", want_frame="3 / 3", want_cell=(3, 1))


@check("compose-149")
def compose_149(app, midi, ev):
    bar_step(app, ev, ["z"], key="v", want_frame="3 / 3")


@check("compose-150")
def compose_150(app, midi, ev):
    ports(app, sender=False)
    numbered(app, 3)
    keys(app, "z")
    calm(app, 0.6)
    got = after(app, midi, lambda: keys(app, "x", "z"), 2.0)
    ev.equal(frame_readout(app), "1 / 3", "the Frame readout still shows “1 / 3”")
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds")


@check("compose-151")
def compose_151(app, midi, ev):
    ports(app, sender=False)
    numbered(app, 3)
    calm(app, 0.6)
    got = after(app, midi, lambda: keys(app, "c", "v"), 2.0)
    ev.equal(frame_readout(app), "3 / 3", "the Frame readout still shows “3 / 3”")
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds")


def hold_button(app, name, seconds, within=None):
    spec = {"name": name}
    if within:
        spec["within"] = {"name": within}
    app.press(**spec)
    app.wait(seconds=seconds)
    app.release()
    app.wait(frames=3)


def frame_no(app):
    return int(frame_readout(app).split("/")[0])


@check("compose-152")
def compose_152(app, midi, ev):
    press_k(app, 9)
    keys(app, "z")
    hold_button(app, "FrameNext", 1.0)
    ev.expect(frame_no(app) > 2, "the Frame readout shows a frame later than 2", frame_readout(app))


@check("compose-153")
def compose_153(app, midi, ev):
    press_k(app, 9)
    hold_button(app, "FramePrev", 1.0)
    ev.expect(frame_no(app) < 9, "the Frame readout shows a frame earlier than 9", frame_readout(app))


@check("compose-154")
def compose_154(app, midi, ev):
    press_k(app, 9)
    keys(app, "z")
    app.key("c", holdMs=1000)
    app.wait(frames=3)
    ev.expect(frame_no(app) > 2, "the Frame readout shows a frame later than 2", frame_readout(app))


def drag_knob(app, value, name="FrameSlider"):
    x, y = slider_point(app, value, name)
    app.drag({"name": "unity-dragger", "within": {"name": name}}, {"x": x, "y": y}, frames=20, holdFrames=2)
    app.wait(frames=3)


@check("compose-155")
def compose_155(app, midi, ev):
    press_k(app, 4)
    keys(app, "z")
    _, _, track = slider_parts(app)
    app.drag({"name": "unity-dragger", "within": {"name": "FrameSlider"}},
             {"x": track["rect"][0] + track["rect"][2] + 20, "y": track["rect"][1] + track["rect"][3] / 2}, frames=20)
    app.wait(frames=3)
    ev.equal(frame_readout(app), "5 / 5", "the Frame readout shows “5 / 5”")


@check("compose-156")
def compose_156(app, midi, ev):
    press_k(app, 4)
    keys(app, "z")
    _, _, track = slider_parts(app)
    app.drag({"name": "unity-dragger", "within": {"name": "FrameSlider"}},
             {"x": track["rect"][0] + track["rect"][2] / 2, "y": track["rect"][1] + track["rect"][3] / 2}, frames=20)
    app.wait(frames=3)
    ev.equal(frame_readout(app), "3 / 5", "the Frame readout shows “3 / 5”")


@check("compose-157")
def compose_157(app, midi, ev):
    press_k(app, 4)
    keys(app, "z")
    ev.equal(knob_end(app), "left", "the frame slider's knob is at its left end")


@check("compose-158")
def compose_158(app, midi, ev):
    numbered(app, 2)
    keys(app, "k")
    keys(app, "cmd+z")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    ev.equal(placed(app), {(2, 1): "Blue"}, "the grid shows the Blue emitter at column 2, row 1")
    ev.equal(knob_end(app), "right", "the frame slider's knob is at its right end")


@check("compose-159")
def compose_159(app, midi, ev):
    press_k(app, 9)
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    ev.equal(frame_readout(app), "1 / 8", "the Frame readout shows “1 / 8”")
    ev.equal(knob_end(app), "left", "the frame slider's knob is at its left end")
    ev.equal(placed(app), PATTERN_1, "the grid shows Pattern.mid's frame 1 (Blue at column 1, row 1; Red at column 2, row 1)")


@check("compose-160")
def compose_160(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    app.click_cell(2, 2)
    keys(app, "j")
    app.click_cell(2, 2, button="right")
    app.click_cell(3, 3)
    calm(app)
    got = after(app, midi, lambda: keys(app, "x"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 11 = 9 ch1", "CC 12 = 18 ch1"],
             "after X the monitor receives CC 10 = 0, CC 11 = 9, then CC 12 = 18, all on channel 1, and nothing for column 1, row 1")


@check("compose-161")
def compose_161(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    keys(app, "j")
    draw(app, "Red", 1, 1)
    calm(app)
    got = after(app, midi, lambda: keys(app, "x"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 11 = 0 ch1"],
             "after X the monitor receives CC 10 = 0, then CC 11 = 0, both on channel 1, and no CC 12")


@check("compose-162")
def compose_162(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    keys(app, "j")
    calm(app)
    got = after(app, midi, lambda: keys(app, "x"), 2.0)
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds of X")


@check("compose-163")
def compose_163(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    keys(app, "v", "k")
    ev.equal(app.text("LoopRange"), "Loop 2 – 4 of 9", "the box beside All frames reads “Loop 2 – 4 of 9”")


@check("compose-164")
def compose_164(app, midi, ev):
    keys(app, "k", "k")
    ev.equal(app.text("LoopRange"), "Loop all frames", "the box beside All frames reads “Loop all frames”")


@check("compose-165")
def compose_165(app, midi, ev):
    ev.equal(tooltip(app, name="FrameNext"), ["Next frame   ·   C"], "a tooltip reads “Next frame   ·   C”")


@check("compose-166")
def compose_166(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    seen = []
    for _ in range(8):
        r = app.readouts()
        seen.append((r["FRAME"], r["EVENTS"], r["NOTES"]))
        if r["NOTES"] != "0":
            break
        keys(app, "c")
    ev.note("stepped through: %r" % seen)
    # Pattern.mid's frame 2 (Tests/Files/make.py): Note On 60 at tick 0, Yellow placed at 24, Note Off at 48, removed at 72
    frame, events, notes = seen[-1]
    ev.equal(frame, "2 / 8", "(step 3) the first frame of Pattern.mid with notes is frame 2")
    ev.equal(events, "2", "the Events readout shows that frame's number of timed emitter events (frame 2: a placement and a removal, 2)")
    ev.equal(notes, "1", "the Notes readout shows its number of Note Ons (frame 2: 1)")


# =====================================================================================================================
# mac-compose-strip
# =====================================================================================================================

@check("compose-168")
def compose_168(app, midi, ev):
    keys(app, "k", "k", "x")
    ev.equal(app.text("SequenceCaption"), "SEQUENCE  ·  2 OF 3", "the strip's caption reads “SEQUENCE  ·  2 OF 3”")


@check("compose-169")
def compose_169(app, midi, ev):
    press_k(app, 9)
    keys(app, "z", "c", "c", "c", "c")
    s = strip(app)
    ev.equal(numbers(s), [str(n) for n in range(2, 9)], "the strip shows pictures 2 to 8")
    ev.equal((ringed(s), s[3]["number"]), (["5"], "5"), "picture 5, the middle one, is ringed")


@check("compose-170")
def compose_170(app, midi, ev):
    press_k(app, 9)
    keys(app, "z")
    s = strip(app)
    ev.equal(numbers(s), [str(n) for n in range(1, 8)], "the strip shows pictures 1 to 7")
    ev.equal((ringed(s), s[0]["number"]), (["1"], "1"), "picture 1, the first, is ringed")


@check("compose-171")
def compose_171(app, midi, ev):
    press_k(app, 9)
    s = strip(app)
    ev.equal(numbers(s), [str(n) for n in range(4, 11)], "the strip shows pictures 4 to 10")
    ev.equal((ringed(s), s[6]["number"]), (["10"], "10"), "picture 10, the last, is ringed")


@check("compose-172")
def compose_172(app, midi, ev):
    press_k(app, 9)
    keys(app, "z", "c", "c", "c", "c")
    target = [p for p in strip(app) if p["number"] == "8"]
    ev.expect(target, "(step 4) picture 8 is in the strip", repr(numbers(strip(app))))
    r = target[0]["thumb"]
    app.click(x=r[0] + r[2] / 2, y=r[1] + r[3] / 2)
    app.wait(frames=4)
    ev.equal(frame_readout(app), "8 / 10", "the Frame readout shows “8 / 10”")
    ev.equal(ringed(strip(app)), ["8"], "picture 8 is ringed")


@check("compose-174")
def compose_174(app, midi, ev):
    draw(app, "Red", 8, 8)
    app.wait(frames=4)
    pics = pictures(app, ev, "strip")
    ev.equal(pics.get(1), {(8, 8): "Red"}, "picture 1 in the strip shows a Red square in its bottom-right corner")


@check("compose-175")
def compose_175(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "k")
    draw(app, "Yellow", 4, 5)
    keys(app, "z")
    app.wait(frames=4)
    pics = pictures(app, ev, "strip")
    ev.equal(pics.get(1), {(1, 1): "Blue"}, "picture 1 shows a Blue square at its top-left corner and nothing else")
    ev.equal(pics.get(2), {(4, 5): "Yellow"}, "picture 2 shows a Yellow square at column 4, row 5 and nothing else")


# =====================================================================================================================
# mac-compose-canvas
# =====================================================================================================================

def canvas(app, page="PageCompose"):
    return app.text("CanvasValue", within={"name": page})


def canvas_step(app, up=True, page="PageCompose"):
    app.click(name="CanvasUp" if up else "CanvasDown", within={"name": page})
    app.wait(frames=2)


def programs(midi, mark):
    return [(m.t, m.text) for m in midi.since(mark) if m.text.startswith("Program")]


@check("compose-178")
def compose_178(app, midi, ev):
    ev.equal(canvas(app), "-", "Compose › Canvas shows “-”")


@check("compose-179")
def compose_179(app, midi, ev):
    canvas_step(app)
    ev.equal(canvas(app), "1", "Compose › Canvas shows “1”")
    ev.equal(app.text("SoundStatus"), "Canvas 1", "the status line shows “Canvas 1”")


@check("compose-180")
def compose_180(app, midi, ev):
    ports(app, sender=False)
    m = midi.mark()
    app.click(name="CanvasUp", within={"name": "PageCompose"})
    clicked = now_ns()
    app.wait(seconds=2.0)
    got = programs(midi, m)
    ev.equal([t for _, t in got], ["Program 0 ch1"], "the monitor receives Program Change 0 (canvas 1) on channel 1, once")
    if got:
        delay = (got[0][0] - clicked) / 1e9
        ev.expect(0.6 <= delay <= 1.0, "about 0.75 seconds later", "%.3f s after the click" % delay)


@check("compose-181")
def compose_181(app, midi, ev):
    canvas_step(app)
    app.wait(seconds=1.0)
    ev.equal(said(app, "Canvas 1 sent"), "Canvas 1 sent", "the message line shows “Canvas 1 sent”")


@check("compose-182")
def compose_182(app, midi, ev):
    ports(app, sender=False)
    m = midi.mark()
    started = time.time()
    for _ in range(3):
        app.click(name="CanvasUp", within={"name": "PageCompose"})
    clicked = now_ns()
    took = time.time() - started
    app.wait(seconds=2.0)
    ev.note("the three clicks took %.2f s" % took)
    ev.equal(canvas(app), "3", "Compose › Canvas shows “3”")
    got = programs(midi, m)
    ev.equal([t for _, t in got], ["Program 2 ch1"], "the monitor receives one Program Change, 2 (canvas 3), on channel 1, and no other")
    if got:
        delay = (got[0][0] - clicked) / 1e9
        ev.expect(0.6 <= delay <= 1.0, "about 0.75 seconds after the third click", "%.3f s" % delay)


@check("compose-183")
def compose_183(app, midi, ev):
    ports(app, sender=False)
    m = midi.mark()
    canvas_step(app)
    app.wait(seconds=1.0)
    ev.expect([t for _, t in programs(midi, m)] == ["Program 0 ch1"], "(step 3) Program Change 0 arrives",
              repr(midi.texts(m)))
    got = after(app, midi, lambda: canvas_step(app, up=False), 2.0)
    ev.equal(canvas(app), "-", "Compose › Canvas shows “-”")
    ev.equal(got, [], "nothing more arrives at the monitor within 2 seconds")


@check("compose-184")
def compose_184(app, midi, ev):
    ports(app, sender=False)
    calm(app)
    got = after(app, midi, lambda: canvas_step(app, up=False), 2.0)
    ev.equal(canvas(app), "-", "Compose › Canvas shows “-”")
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds")


@check("compose-185")
def compose_185(app, midi, ev):
    hold_button(app, "CanvasUp", 1.0, within="PageCompose")
    shown = canvas(app)
    ev.expect(shown.isdigit() and int(shown) > 2, "Compose › Canvas shows a number above 2", shown)


@check("compose-186")
def compose_186(app, midi, ev):
    ports(app, sender=False)
    m = midi.mark()
    app.press(name="CanvasUp", within={"name": "PageCompose"})
    end = time.time() + 30
    while canvas(app) != "128" and time.time() < end:
        app.wait(seconds=0.5)
    app.release()
    app.wait(seconds=1.0)
    ev.expect([t for _, t in programs(midi, m)] == ["Program 127 ch1"],
              "(step 3) Program Change 127 came once, after the hold", repr([t for _, t in programs(midi, m)]))
    got = after(app, midi, lambda: canvas_step(app), 2.0)
    ev.equal(canvas(app), "128", "Compose › Canvas still shows “128”")
    ev.equal(got, [], "nothing more arrives at the monitor within 2 seconds")


@check("compose-187")
def compose_187(app, midi, ev):
    canvas_step(app)
    canvas_step(app)
    keys(app, "f2")
    ev.equal(canvas(app, "PagePlay"), "2", "Play › Canvas shows “2”")


@check("compose-188")
def compose_188(app, midi, ev):
    keys(app, "f2")
    for _ in range(3):
        canvas_step(app, page="PagePlay")
    keys(app, "f1")
    ev.equal(canvas(app), "3", "Compose › Canvas shows “3”")


@check("compose-189")
def compose_189(app, midi, ev):
    ports(app, sender=False)
    midi_channel_up(app)
    m = midi.mark()
    app.click(name="CanvasUp", within={"name": "PageCompose"})
    clicked = now_ns()
    app.wait(seconds=2.0)
    got = programs(midi, m)
    ev.equal([t for _, t in got], ["Program 0 ch2"], "the monitor receives Program Change 0 on channel 2")
    if got:
        delay = (got[0][0] - clicked) / 1e9
        ev.expect(0.6 <= delay <= 1.0, "about 0.75 seconds later", "%.3f s" % delay)


@check("compose-190")
def compose_190(app, midi, ev):
    canvas_step(app)
    canvas_step(app)
    app.restart()
    ev.equal(canvas(app), "-", "Compose › Canvas shows “-”")


@check("compose-191")
def compose_191(app, midi, ev):
    ev.equal(tooltip(app, name="CanvasUp", within={"name": "PageCompose"}), ["Canvas up"], "a tooltip reads “Canvas up”, with no key")
