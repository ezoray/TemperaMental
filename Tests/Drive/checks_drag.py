"""Drawing and erasing by dragging, and the Sequence strip (2026-12-21, with the fixes for gaps in a fast drag and the
strip drawn over Drawing's hint)."""

from common import colour_at
from plan import check


def row(app, r):
    return [colour_at(app, c, r) for c in range(1, 9)]


def shown(cells):
    return " ".join(x or "·" for x in cells)


def cell(c, r):
    return {"name": "Cell%d%d" % (c - 1, 8 - r)}


def stroke(app, c0, r0, c1, r1, frames=30, mods=None, button=None):
    app.drag(cell(c0, r0), cell(c1, r1), frames=frames, mods=mods, holdFrames=2, button=button)
    app.wait(frames=3)


def expect_row(ev, app, r, want, what):
    got = row(app, r)
    ev.expect(got == want, what, shown(got))


@check("compose-22")
def compose_22(app, midi, ev):
    stroke(app, 1, 1, 8, 1, frames=60)
    expect_row(ev, app, 1, ["Blue"] * 8, "row 1 holds Blue in all 8 columns")
    ev.equal(app.readouts()["EMITTERS"], "8", "Emitters shows “8”")


@check("compose-25")
def compose_25(app, midi, ev):
    stroke(app, 1, 1, 4, 1)
    app.key("cmd+z", watch=["Message"])
    app.wait(frames=3)
    expect_row(ev, app, 1, [None] * 8, "all four emitters are gone")
    ev.equal(app.status(), "Undo: Drawing", "the message line shows “Undo: Drawing”")


def erase_case(app, ev, **how):
    stroke(app, 1, 1, 8, 1)
    stroke(app, 1, 1, 4, 1, **how)
    expect_row(ev, app, 1, [None] * 4 + ["Blue"] * 4, "columns 1 to 4 empty, 5 to 8 still Blue")


@check("compose-30")
def compose_30(app, midi, ev):
    erase_case(app, ev, button="right")


@check("compose-33")
def compose_33(app, midi, ev):
    erase_case(app, ev, mods=["cmd"])


@check("compose-35")
def compose_35(app, midi, ev):
    erase_case(app, ev, mods=["ctrl"])


@check("compose-39")
def compose_39(app, midi, ev):
    stroke(app, 1, 1, 8, 1)
    app.seg("ToolSeg", "Erase")
    stroke(app, 1, 1, 4, 1)
    expect_row(ev, app, 1, [None] * 4 + ["Blue"] * 4, "columns 1 to 4 empty, 5 to 8 still Blue")


@check("compose-43")
def compose_43(app, midi, ev):
    app.key("k")
    app.key("k")
    app.drag({"name": "unity-dragger", "within": {"name": "FrameSlider"}}, cell(8, 4), frames=40, holdFrames=2)
    app.wait(frames=3)
    ev.equal(app.readouts()["EMITTERS"], "0", "no emitter appears: Emitters shows “0”")


@check("compose-44")
def compose_44(app, midi, ev):
    app.drag({"name": "DrawRed"}, cell(2, 8), frames=40, holdFrames=2)
    app.wait(frames=3)
    ev.equal(app.readouts()["EMITTERS"], "0", "no emitter appears: Emitters shows “0”")


@check("compose-47")
def compose_47(app, midi, ev):
    x, y, w, h = app.one(**cell(1, 6))["rect"]
    app.drag({"x": x - 5, "y": y + h / 2}, cell(4, 6), frames=30, holdFrames=2)
    app.wait(frames=3)
    expect_row(ev, app, 6, ["Blue"] * 4 + [None] * 4, "columns 1 to 4 of row 6 hold Blue")


@check("compose-62")
def compose_62(app, midi, ev):
    app.page("Setup")
    app.click(name="TwoLaneGreen")
    app.key("f1")
    app.wait(frames=3)
    stroke(app, 1, 4, 8, 4)
    expect_row(ev, app, 4, ["Blue"] * 6 + ["Green"] * 2, "columns 1–6 Blue, 7 and 8 Green")


# ---- the strip ----

def strip(app, page="PageCompose"):
    """The strip's places on a page: (number shown, ringed, rect of its picture)."""
    out = []
    for e in app.tree(all=True):
        if page in e["path"] and "seq-cell" in e["cls"].split():
            out.append(e)
    thumbs = [e for e in app.tree(all=True) if page in e["path"] and "seq-thumb" in e["cls"].split()]
    numbers = [e for e in app.tree(all=True) if page in e["path"] and "seq-number" in e["cls"].split()]
    return [{"number": n.get("text") or "", "ringed": "seq-cell--current" in c["cls"].split(),
             "empty": "seq-cell--empty" in c["cls"].split(), "thumb": t["rect"]}
            for c, t, n in zip(out, thumbs, numbers)]


@check("compose-167")
def compose_167(app, midi, ev):
    app.key("k")
    app.key("k")
    app.wait(frames=3)
    s = strip(app)
    ev.equal([p["number"] for p in s], ["1", "2", "3", "", "", "", ""], "pictures 1, 2, 3, then four empty places")
    ev.equal([p["number"] for p in s if p["ringed"]], ["3"], "picture 3 is ringed")
    # not in the plan: the thumbnails are square, whatever height the window leaves them
    sizes = sorted(set((round(p["thumb"][2]), round(p["thumb"][3])) for p in s))
    ev.expect(len(sizes) == 1 and sizes[0][0] == sizes[0][1], "(added) every picture square and the same size",
              repr(sizes))
    ev.shot("strip")


@check("compose-173")
def compose_173(app, midi, ev):
    app.key("k")
    app.key("k")
    app.wait(frames=3)
    cells = [e for e in app.tree(all=True) if "PageCompose" in e["path"] and "seq-cell" in e["cls"].split()]
    x, y, w, h = cells[5]["rect"]
    app.click(x=x + w / 2, y=y + h / 2)
    app.wait(frames=3)
    ev.equal(app.readouts()["FRAME"], "3 / 3", "the Frame readout still shows “3 / 3”")


@check("compose-177")
def compose_177(app, midi, ev):
    app.key("k")
    app.key("k")
    app.key("x")
    app.key("f2")
    app.wait(frames=3)
    s = strip(app, "PagePlay")
    ev.equal([p["number"] for p in s][:3], ["1", "2", "3"], "pictures 1 to 3")
    ev.equal([p["number"] for p in s if p["ringed"]], ["2"], "picture 2 ringed")
    ev.equal(app.one(name="SequenceCaption", within={"name": "PagePlay"}).get("text"), "SEQUENCE  ·  2 OF 3",
             "the caption “SEQUENCE  ·  2 OF 3”")
    buttons = [n for n in ("MoveEarlier", "MoveLater", "DeleteAll") if app.exists(name=n, within={"name": "PagePlay"})]
    ev.equal(buttons, [], "no Move earlier, Move later or Delete all frames on Play")
    # added: Play's columns aren't covered by its strip either
    strip_top = app.one(name="SequenceStrip", within={"name": "PagePlay"})["rect"][1]
    bottoms = [e["rect"][1] + e["rect"][3] for e in app.tree(all=True)
               if "PagePlay" in e["path"] and e["shown"] and "section" in e["cls"].split() and "sequence-strip" not in e["cls"]]
    ev.expect(max(bottoms) <= strip_top, "(added) the strip starts below every section of Play's columns",
              "sections end at %.0f, the strip starts at %.0f" % (max(bottoms), strip_top))
    ev.shot("play")
