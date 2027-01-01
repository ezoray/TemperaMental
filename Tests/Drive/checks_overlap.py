"""Overlap (Docs/test-plan/drafts/overlap.json): what becomes of an emitter that a transform moves onto another colour's
(Delete, Under, Over), the small brackets that mark covered emitters, and how frames, files and the monitor treat them.

A covered emitter is read as a user sees it, from the small brackets in its cell (`marks`); the emitter that shows is the
cell's own colour (checks_transform.shown). The rules are tested in depth in the Editor (Tests/Harnesses/OverlapHarness.cs): here
they're followed through the page's own buttons and keys."""

import itertools
import os
import re
import subprocess
import tempfile

from checks_compose import nearest, read_bmp
from checks_global import resize
from checks_transform import (EMITTER_RGB, evidence, shown, fmt, draw, press, kind, circle, setting, random_count,
                              receive, clocks, tooltip, count_is)
from checks_transform_more import hint, two_lane
from common import out_monitor, message_seen, wait_readout
from plan import check

UNDER, OVER, DELETE = "Under", "Over", "Delete"


# ---- readings ----

def marks(app):
    """The covered emitters' small brackets: {(column, row): [colour, …]}, from the outermost set in, which is from front
    to back ("<colour> dimmed" for a muted one)."""
    out = {}
    for e in app.tree(within={"name": "Grid"}, all=True):
        cell = re.search(r"/Cell(\d)(\d)$", e["path"])
        colour = EMITTER_RGB.get(e["tint"][:7].lower())
        if not cell or not e["shown"] or not colour or "covered-mark" not in e["cls"].split():
            continue
        name = colour if e["tint"][7:9].lower() == "ff" else colour + " dimmed"
        out.setdefault((int(cell.group(1)) + 1, 8 - int(cell.group(2))), []).append(name)
    return out


def words(cells, covered):
    text = fmt(cells)
    for (c, r), colours in sorted(covered.items()):
        text += "; at column %d, row %d small brackets in %s" % (c, r, " and inside them ".join(colours))
    return text if covered else text + "; no small brackets"


def frame_is(ev, app, cells, covered, what):
    """The grid shows these emitters and just these small brackets."""
    app.wait(frames=2)
    seen, seen_marks = shown(app), marks(app)
    return ev.expect(seen == cells and seen_marks == covered, what, words(seen, seen_marks))


def measured(app, ev, label, column, row, colours):
    """A cell's small brackets as a picture of the window shows them, in screen pixels: how thick each line is and how wide
    each gap (left, right, above and below each set, from the outermost in), and how many pixels are neither a line nor
    the background."""
    ping = app.send("ping")
    scale = ping["screen"][0] / float(ping["panel"][0])
    x, y, w, h = app.one(name="Cell%d%d" % (column - 1, 8 - row))["rect"]
    left, top, right, bottom = [int(round(v * scale)) for v in (x, y, x + w, y + h)]
    w, h = right - left, bottom - top
    fd, bmp = tempfile.mkstemp(suffix=".bmp")
    os.close(fd)
    subprocess.run(["sips", "-c", str(h), str(w), "--cropOffset", str(top), str(left), "-s", "format", "bmp", ev.shot(label),
                    "--out", bmp], check=True, capture_output=True)
    pixel = read_bmp(bmp)
    os.remove(bmp)
    seen = [[nearest(pixel(i, j)) for i in range(w)] for j in range(h)]

    def runs(line):
        return [(colour, len(list(same))) for colour, same in itertools.groupby(line)]

    def down(i):
        return runs(line[i] for line in seen)

    lines, gaps = [], []
    across = runs(seen[h // 2])
    for n, colour in enumerate(colours):
        at = 2 * n + 3                       # after the cell's edge, its own bracket and a gap, then a line and a gap a set
        lines += [across[at][1], across[-1 - at][1]]
        gaps += [across[at - 1][1], across[-at][1]]
        beside = sum(length for _, length in across[:at + 1])        # the first column past this set's upright
        # down through an arm of the set round this one, then the middle of this one's upright: the arm can end a pixel
        # before the upright's last column, and the upright's first one has its corners cut
        column_down = down(beside - 1 - across[at][1] // 2)
        place = [c for c, _ in column_down].index(colour)
        gaps += [column_down[place - 1][1], column_down[place + 1][1]]
        arms = [length for c, length in down(beside) if c == colour]
        lines += [arms[0], arms[-1]]
    return lines, gaps, sum(str(c).startswith("#") for line in seen for c in line)


def overlap(app, option):
    app.seg("OverlapSeg", option)
    app.wait(frames=2)


# ---- steps ----

def only(app, *colours):
    """Leaves only these colours taking part (all four do after a fresh start)."""
    circle(app, *[c for c in ("Blue", "Red", "Yellow", "Green") if c not in colours])


def red_and_blue(app, option=UNDER):
    """Red at column 2, row 3 with Blue on its right; only Red taking part."""
    app.page("Transform")
    overlap(app, option)
    draw(app, "Red", (2, 3))
    draw(app, "Blue", (3, 3))
    only(app, "Red")


def red_under_blue(app):
    red_and_blue(app)
    press(app, "Right")


UNDER_BLUE = ({(3, 3): "Blue"}, {(3, 3): ["Red"]})


# ---- mac-overlap-rules ----

@check("overlap-1")
@evidence
def overlap_1(app, midi, ev):
    app.page("Transform")
    ev.equal(app.seg_value("OverlapSeg"), OVER, "Overlap shows Over")


@check("overlap-2")
@evidence
def overlap_2(app, midi, ev):
    red_and_blue(app)
    press(app, "Right")
    frame_is(ev, app, *UNDER_BLUE, "column 3, row 3 is still Blue, with small red brackets inside; column 2, row 3 is empty")
    count_is(ev, app, 1)


@check("overlap-3")
@evidence
def overlap_3(app, midi, ev):
    red_and_blue(app)
    press(app, "Right", times=2)
    frame_is(ev, app, {(3, 3): "Blue", (4, 3): "Red"}, {}, "Blue is at column 3, row 3 and Red at column 4, row 3, with no small brackets")
    count_is(ev, app, 2)


@check("overlap-4")
@evidence
def overlap_4(app, midi, ev):
    red_and_blue(app, OVER)
    press(app, "Right")
    frame_is(ev, app, {(3, 3): "Red"}, {(3, 3): ["Blue"]}, "column 3, row 3 is Red, with small blue brackets; column 2, row 3 is empty")


@check("overlap-5")
@evidence
def overlap_5(app, midi, ev):
    red_and_blue(app, OVER)
    press(app, "Right", times=2)
    frame_is(ev, app, {(3, 3): "Blue", (4, 3): "Red"}, {}, "Blue shows again at column 3, row 3; Red is at column 4, row 3; no small brackets")


@check("overlap-6")
@evidence
def overlap_6(app, midi, ev):
    red_and_blue(app, DELETE)
    press(app, "Right", times=2)
    frame_is(ev, app, {(3, 3): "Blue"}, {}, "only Blue is left, at column 3, row 3, with no small brackets: Red was deleted")


@check("overlap-7")
@evidence
def overlap_7(app, midi, ev):
    app.page("Transform")
    draw(app, "Red", (1, 1))
    draw(app, "Blue", (8, 1))
    kind(app, "Flip")
    only(app, "Red")
    press(app, "Right")
    frame_is(ev, app, {(8, 1): "Red"}, {(8, 1): ["Blue"]}, "(step) Red is over Blue at column 8, row 1")
    press(app, "Right")
    frame_is(ev, app, {(1, 1): "Red", (8, 1): "Blue"}, {}, "Red is back at column 1, row 1, Blue at column 8, row 1; no small brackets")


@check("overlap-8")
@evidence
def overlap_8(app, midi, ev):
    app.page("Transform")
    draw(app, "Red", (1, 1))
    draw(app, "Blue", (8, 1))
    kind(app, "Rotate")
    only(app, "Red")
    press(app, "Right")
    frame_is(ev, app, {(8, 1): "Red"}, {(8, 1): ["Blue"]}, "(step) Red is over Blue at column 8, row 1")
    press(app, "Right")
    frame_is(ev, app, {(8, 1): "Blue", (8, 8): "Red"}, {}, "Blue is at column 8, row 1 and Red at column 8, row 8; no small brackets")


PATTERN = {(1, 2): "Red", (2, 2): "Red", (5, 2): "Red", (3, 2): "Blue", (6, 2): "Blue", (4, 2): "Green"}


@check("overlap-9")
@evidence
def overlap_9(app, midi, ev):
    app.page("Transform")
    receive(app)
    for colour in ("Red", "Blue", "Green"):
        draw(app, colour, *[cell for cell, c in PATTERN.items() if c == colour])
    only(app, "Red")
    setting(app, "Wrap", "On")
    setting(app, "Latch", "On")
    press(app, "Right")
    clocks(midi, 24)
    app.wait(frames=3)
    ev.expect(bool(marks(app)), "(step) after a beat some are covered", words(shown(app), marks(app)))
    clocks(midi, 24 * 7)
    app.wait(frames=3)
    frame_is(ev, app, PATTERN, {}, "after eight beats the pattern is exactly as it was drawn, with no small brackets")


@check("overlap-10")
@evidence
def overlap_10(app, midi, ev):
    app.page("Transform")
    receive(app)
    draw(app, "Blue", (4, 4))
    draw(app, "Red", (2, 4))
    setting(app, "Mode", "Individual")
    setting(app, "Latch", "On")
    press(app, "Left")
    circle(app, "Red")
    press(app, "Right")
    clocks(midi, 24)
    frame_is(ev, app, {(3, 4): "Blue"}, {(3, 4): ["Red"]}, "(step) they meet at column 3, row 4: Blue shows, with small red brackets")
    clocks(midi, 24)
    frame_is(ev, app, {(2, 4): "Blue", (4, 4): "Red"}, {}, "Blue is at column 2, row 4 and Red at column 4, row 4; no small brackets")


@check("overlap-11")
@evidence
def overlap_11(app, midi, ev):
    app.page("Transform")
    overlap(app, UNDER)
    draw(app, "Red", (2, 3))
    draw(app, "Yellow", (3, 2))
    draw(app, "Blue", (3, 3))
    setting(app, "Mode", "Individual")
    circle(app, "Red")
    press(app, "Right")
    circle(app, "Yellow")
    press(app, "Down")
    frame_is(ev, app, {(3, 3): "Blue"}, {(3, 3): ["Red", "Yellow"]}, "column 3, row 3 is Blue, with small red brackets inside and smaller yellow ones inside those")
    ev.equal(hint(app).split(". ", 1)[-1], "2 covered emitters show again when the way is clear.", "(added) the hint counts two")


@check("overlap-12")
@evidence
def overlap_12(app, midi, ev):
    red_under_blue(app)
    kind(app, "Swap")
    press(app, "Down")
    frame_is(ev, app, {(3, 3): "Blue"}, {(3, 3): ["Yellow"]}, "column 3, row 3 is still Blue, and its small brackets are yellow now")


@check("overlap-13")
@evidence
def overlap_13(app, midi, ev):
    red_under_blue(app)
    kind(app, "Random")
    random_count(app, 0)
    frame_is(ev, app, {}, {}, "the grid is empty, with no small brackets")


@check("overlap-14")
@evidence
def overlap_14(app, midi, ev):
    app.page("Transform")
    overlap(app, UNDER)
    draw(app, "Red", (7, 3))
    draw(app, "Blue", (8, 3))
    only(app, "Red")
    press(app, "Right")
    frame_is(ev, app, {(8, 3): "Blue"}, {(8, 3): ["Red"]}, "(step) Red is under Blue at column 8, row 3")
    press(app, "Right")
    frame_is(ev, app, {(8, 3): "Blue"}, {}, "only Blue is left, at column 8, row 3, with no small brackets")


@check("overlap-15")
@evidence
def overlap_15(app, midi, ev):
    red_under_blue(app)
    circle(app, "Blue", "Red")   # Blue alone takes part from here on
    press(app, "Down")
    frame_is(ev, app, {(3, 3): "Red", (3, 4): "Blue"}, {}, "Red shows at column 3, row 3 and Blue is at column 3, row 4; no small brackets")


@check("overlap-16")
@evidence
def overlap_16(app, midi, ev):
    red_under_blue(app)
    overlap(app, DELETE)
    frame_is(ev, app, *UNDER_BLUE, "(step) choosing Delete changes nothing yet")
    ev.equal(hint(app).split(". ", 1)[-1], "With Overlap at Delete, the next change deletes the 1 covered emitter.",
             "(step) the hint says what the next change does")
    circle(app, "Blue", "Red")   # Blue alone takes part from here on
    press(app, "Down")
    frame_is(ev, app, {(3, 4): "Blue"}, {}, "only Blue is left, at column 3, row 4, with no small brackets")


# ---- mac-overlap-lanes ----

@check("overlap-17")
@evidence
def overlap_17(app, midi, ev):
    two_lane(app, "Blue")
    app.page("Transform")
    draw(app, "Red", (3, 1))
    only(app, "Red")
    press(app, "Left")
    frame_is(ev, app, {(2, 1): "Blue"}, {(2, 1): ["Red"]}, "column 2, row 1 is Blue, the lane's colour, with small red brackets")


@check("overlap-18")
@evidence
def overlap_18(app, midi, ev):
    two_lane(app, "Blue")
    app.page("Transform")
    draw(app, "Red", (3, 1))
    only(app, "Red")
    setting(app, "Wrap", "On")
    press(app, "Left", times=3)
    frame_is(ev, app, {(8, 1): "Red"}, {}, "column 8, row 1 is Red again, with no small brackets")


# ---- mac-overlap-keep ----

@check("overlap-19")
@evidence
def overlap_19(app, midi, ev):
    red_under_blue(app)
    draw(app, "Green", (3, 3))
    frame_is(ev, app, {(3, 3): "Green"}, {}, "column 3, row 3 is Green, with no small brackets")
    press(app, "Right")
    frame_is(ev, app, {(3, 3): "Green"}, {}, "(added) and Red doesn't come out at the next press")


@check("overlap-20")
@evidence
def overlap_20(app, midi, ev):
    red_under_blue(app)
    app.click_cell(3, 3, button="right")
    frame_is(ev, app, {}, {}, "the cell is empty, with no small brackets")


@check("overlap-21")
@evidence
def overlap_21(app, midi, ev):
    red_under_blue(app)
    app.click_cell(3, 3, button="right")
    app.key("cmd+z")
    frame_is(ev, app, *UNDER_BLUE, "Blue is back at column 3, row 3, with its small red brackets")
    press(app, "Right")
    frame_is(ev, app, {(3, 3): "Blue", (4, 3): "Red"}, {}, "(added) and Red comes out at the next press")


@check("overlap-22")
@evidence
def overlap_22(app, midi, ev):
    red_under_blue(app)
    app.key("cmd+z")
    frame_is(ev, app, {(2, 3): "Red", (3, 3): "Blue"}, {}, "Red is back at column 2, row 3, Blue at column 3, row 3; no small brackets")


@check("overlap-23")
@evidence
def overlap_23(app, midi, ev):
    red_under_blue(app)
    app.key("j")
    ev.equal(wait_readout(app, "FRAME", "2 / 2"), "2 / 2", "(step) the copy is frame 2")
    frame_is(ev, app, *UNDER_BLUE, "the copy has Blue at column 3, row 3 with small red brackets")
    press(app, "Right")
    frame_is(ev, app, {(3, 3): "Blue", (4, 3): "Red"}, {}, "(added) its Red comes out at the next press")
    app.key("x")
    frame_is(ev, app, *UNDER_BLUE, "(added) and frame 1 is as it was")


@check("overlap-24")
@evidence
def overlap_24(app, midi, ev):
    red_under_blue(app)
    app.key("cmd+c")
    app.key("k")
    app.wait(frames=2)
    app.key("cmd+v")
    ev.equal(app.readouts().get("FRAME"), "2 / 2", "(step) on the new frame")
    frame_is(ev, app, *UNDER_BLUE, "frame 2 has Blue at column 3, row 3 with small red brackets")


@check("overlap-25")
@evidence
def overlap_25(app, midi, ev):
    red_under_blue(app)
    app.key("2")
    app.key("shift+l")
    frame_is(ev, app, {(3, 3): "Blue"}, {}, "Blue is still at column 3, row 3, with no small brackets")


@check("overlap-26")
@evidence
def overlap_26(app, midi, ev):
    red_under_blue(app)
    app.key("1")
    app.key("shift+l")
    frame_is(ev, app, {(3, 3): "Red"}, {}, "column 3, row 3 is Red now, with no small brackets")


@check("overlap-27")
@evidence
def overlap_27(app, midi, ev):
    red_and_blue(app)
    setting(app, "Rec results", "On")
    press(app, "Right", times=2)
    ev.equal(app.readouts().get("FRAME"), "3 / 3", "(step) three frames")
    frame_is(ev, app, {(3, 3): "Blue", (4, 3): "Red"}, {}, "frame 3 has Red at column 4, row 3 and no small brackets")
    app.key("x")
    frame_is(ev, app, *UNDER_BLUE, "frame 2 has Blue at column 3, row 3 with small red brackets")


def save_then_load(app, name):
    """Save, start afresh and load the file again."""
    path = app.save_path(name)
    app.dialogs([path])
    app.page("Compose")
    app.click(name="Save")
    app.wait(frames=5)
    app.restart()
    app.dialogs([path])
    app.page("Compose")
    app.click(name="Load")
    app.wait(frames=8)


@check("overlap-28")
@evidence
def overlap_28(app, midi, ev):
    red_under_blue(app)
    save_then_load(app, "overlap.mid")
    frame_is(ev, app, *UNDER_BLUE, "column 3, row 3 is Blue with small red brackets")
    app.page("Transform")
    only(app, "Red")
    press(app, "Right")
    frame_is(ev, app, {(3, 3): "Blue", (4, 3): "Red"}, {}, "(added) and Red comes out at the next press")


@check("overlap-29")
@evidence
def overlap_29(app, midi, ev):
    red_under_blue(app)
    app.key("k")
    app.wait(frames=2)
    draw(app, "Green", (6, 6))
    app.key("x")
    app.page("Play")
    app.seg("LoopSeg", "On")
    app.key("space")
    seen = []
    for _ in range(400):
        now = (shown(app), marks(app))
        if not seen or seen[-1] != now:
            seen.append(now)
        if len(seen) >= 4:
            break
        app.wait(frames=1)
    app.key("b")
    want = [UNDER_BLUE, ({(6, 6): "Green"}, {})]
    # a reading taken across a beat can mix the two frames, so what's asked is that both were seen whole
    ev.expect(all(w in seen for w in want), "frame 1 shows Blue with its small red brackets, frame 2 Green with none, by turns",
              " | ".join(words(*s) for s in seen))


# ---- mac-overlap-sends ----

def sent_by_press(app, midi, direction="Right"):
    mark = midi.mark()
    press(app, direction)
    app.wait(seconds=0.15)
    return [t for t in midi.texts(mark) if t.startswith("CC 1")]


@check("overlap-30")
@evidence
def overlap_30(app, midi, ev):
    out_monitor(app)
    red_and_blue(app)
    app.wait(seconds=0.2)
    ev.equal(sent_by_press(app, midi), ["CC 10 = 1 ch1", "CC 12 = 10 ch1"], "Red is taken off cell 10, and nothing else is sent")


@check("overlap-31")
@evidence
def overlap_31(app, midi, ev):
    out_monitor(app)
    red_under_blue(app)
    app.wait(seconds=0.2)
    ev.equal(sent_by_press(app, midi), ["CC 10 = 1 ch1", "CC 11 = 26 ch1"], "Red is placed at cell 26, and nothing else is sent")


@check("overlap-32")
@evidence
def overlap_32(app, midi, ev):
    out_monitor(app)
    red_and_blue(app, OVER)
    press(app, "Right")
    app.wait(seconds=0.2)
    ev.equal(sent_by_press(app, midi), ["CC 10 = 0 ch1", "CC 11 = 18 ch1", "CC 10 = 1 ch1", "CC 11 = 26 ch1"],
             "Blue is placed at cell 18 again and Red at cell 26")


# ---- mac-overlap-switch ----

SAYS = {DELETE: "Overlap: Delete",
        UNDER: "Overlap: Under",
        OVER: "Overlap: Over"}


def option_says(option, first=None):
    def run(app, midi, ev):
        app.page("Transform")
        if first:
            overlap(app, first)
        overlap(app, option)
        ev.equal(message_seen(app, SAYS[option]), SAYS[option], "the message line says “%s”" % SAYS[option])
        ev.equal(app.seg_value("OverlapSeg"), option, "Overlap shows %s" % option)
    return evidence(run)


check("overlap-33")(option_says(OVER, first=UNDER))
check("overlap-34")(option_says(DELETE))
check("overlap-35")(option_says(UNDER))


@check("overlap-36")
@evidence
def overlap_36(app, midi, ev):
    app.page("Transform")
    seen = [app.seg_value("OverlapSeg")]
    for _ in range(3):
        app.key("i")
        app.wait(frames=3)
        seen.append(app.seg_value("OverlapSeg"))
    ev.equal(seen, [OVER, DELETE, UNDER, OVER], "Overlap goes from Over to Delete, Under and Over again")


@check("overlap-37")
@evidence
def overlap_37(app, midi, ev):
    app.page("Compose")
    app.key("i")
    ev.equal(message_seen(app, SAYS[DELETE]), SAYS[DELETE], "the message line says “%s”" % SAYS[DELETE])
    app.page("Transform")
    ev.equal(app.seg_value("OverlapSeg"), DELETE, "(added) and Transform's switch shows Delete")


@check("overlap-38")
@evidence
def overlap_38(app, midi, ev):
    app.page("Transform")
    overlap(app, UNDER)
    app.restart()
    ev.equal((app.current_page(), app.seg_value("OverlapSeg")), ("Transform", UNDER), "Overlap shows Under")


@check("overlap-39")
@evidence
def overlap_39(app, midi, ev):
    app.page("Transform")
    overlap(app, UNDER)
    app.click(name="TransformReset")
    app.wait(frames=3)
    ev.equal(app.seg_value("OverlapSeg"), UNDER, "Overlap still shows Under")


def option_tip(option, text):
    def run(app, midi, ev):
        app.page("Transform")
        ev.equal(tooltip(app, text=option, within={"name": "OverlapSeg"}), [text], "the tooltip reads “%s”" % text)
    return evidence(run)


check("overlap-40")(option_tip(DELETE, "An emitter that lands on another is deleted   ·   I"))
check("overlap-41")(option_tip(UNDER, "An emitter that lands on another goes under it   ·   I"))
check("overlap-42")(option_tip(OVER, "An emitter that lands on another goes over it   ·   I"))


@check("overlap-43")
@evidence
def overlap_43(app, midi, ev):
    red_under_blue(app)
    want = "Press a direction to Shift once. 1 covered emitter shows again when the way is clear."
    ev.equal(hint(app), want, "the hint says “%s”" % want)


@check("overlap-44")
@evidence
def overlap_44(app, midi, ev):
    app.page("Transform")
    draw(app, "Red", (2, 3), (2, 4))
    draw(app, "Blue", (3, 3), (3, 4))
    only(app, "Red")
    press(app, "Right")
    want = "Press a direction to Shift once. 2 covered emitters show again when the way is clear."
    ev.equal(hint(app), want, "the hint says “%s”" % want)
    app.click_cell(3, 4, button="right")
    app.wait(frames=2)
    ev.equal(hint(app), want.replace("2 covered emitters show", "1 covered emitter shows"), "(added) and counts one after the other cell is erased")


@check("overlap-45")
@evidence
def overlap_45(app, midi, ev):
    red_under_blue(app)
    app.key("option+2")
    app.wait(frames=3)
    ev.equal(marks(app), {(3, 3): ["Red dimmed"]}, "the small red brackets at column 3, row 3 are dimmed")
    app.key("option+2")
    app.wait(frames=3)
    ev.equal(marks(app), {(3, 3): ["Red"]}, "(added) and lit again when Red isn't muted")


@check("overlap-46")
@evidence
def overlap_46(app, midi, ev):
    app.page("Transform")
    overlap(app, UNDER)
    draw(app, "Red", (2, 3))
    draw(app, "Yellow", (3, 2))
    draw(app, "Green", (3, 4))
    draw(app, "Blue", (3, 3))
    setting(app, "Mode", "Individual")
    for colour, direction in (("Red", "Right"), ("Yellow", "Down"), ("Green", "Up")):
        circle(app, colour)
        press(app, direction)
    colours = ["Red", "Yellow", "Green"]
    frame_is(ev, app, {(3, 3): "Blue"}, {(3, 3): colours},
             "column 3, row 3 is Blue, with small red brackets inside, yellow ones inside those and green ones inside those")
    # the last is half the one before: only the scale changes, and nothing is laid out again
    for width, height in ((1024, 768), (640, 400), (1440, 854), (720, 427)):
        resize(app, width, height, settle=0.3)
        lines, gaps, blurred = measured(app, ev, "%d-wide" % width, 3, 3, colours)
        ev.expect(len(set(lines)) == 1 and len(set(gaps)) == 1 and not blurred,
                  "at %d × %d points they're sharp, with every line as thick as the next and every gap as wide" % (width, height),
                  "lines of %s and gaps of %s pixels, %d pixels blurred" % (sorted(set(lines)), sorted(set(gaps)), blurred))


@check("overlap-48")
@evidence
def overlap_48(app, midi, ev):
    app.page("Transform")
    overlap(app, UNDER)
    draw(app, "Red", (2, 3))
    draw(app, "Yellow", (3, 2))
    draw(app, "Blue", (3, 3))
    setting(app, "Mode", "Individual")
    for colour, direction in (("Red", "Right"), ("Yellow", "Down")):
        circle(app, colour)
        press(app, direction)
    frame_is(ev, app, {(3, 3): "Blue"}, {(3, 3): ["Red", "Yellow"]}, "(step) column 3, row 3 is Blue, with small red brackets inside and yellow ones inside those")
    circle(app, "Blue")
    press(app, "Up")
    frame_is(ev, app, {(3, 2): "Blue", (3, 3): "Red"}, {(3, 3): ["Yellow"]},
             "Blue is at column 3, row 2, and column 3, row 3 is Red now, with small yellow brackets inside")


@check("overlap-47")
@evidence
def overlap_47(app, midi, ev):
    out_monitor(app)
    red_under_blue(app)
    app.wait(seconds=0.2)
    mark = midi.mark()
    app.key("option+1")
    app.wait(seconds=0.15)
    ev.equal([t for t in midi.texts(mark) if t.startswith("CC 1")], ["CC 10 = 0 ch1", "CC 12 = 18 ch1"],
             "Blue is taken off cell 18, and nothing else is sent: the covered Red isn't placed")
