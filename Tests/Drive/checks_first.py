"""The first checks scripted (2026-12-21): drawing on Compose, Stop and Pause on Play, two keys and Transform's Reset all."""

import time

from common import (colour_at, emitters, out_monitor, test_frames, frame_cc, wait_readout, wait_frame_arrives,
                    message_seen, lit)
from drive import MONITOR
from plan import check


# ---- Compose › drawing ----

@check("compose-1")
def compose_1(app, midi, ev):
    app.click_cell(1, 1)
    ev.equal(colour_at(app, 1, 1), "Blue", "a Blue emitter at column 1, row 1")
    ev.equal(app.readouts()["EMITTERS"], "1", "Emitters shows “1”")


@check("compose-2")
def compose_2(app, midi, ev):
    for c in (1, 2, 3):
        app.click_cell(c, 1)
    ev.equal(app.readouts()["EMITTERS"], "3", "Emitters shows “3”")


@check("compose-3")
def compose_3(app, midi, ev):
    out_monitor(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click_cell(1, 1)
    app.wait(seconds=0.5)
    ev.equal(midi.texts(m), ["CC 10 = 0 ch1", "CC 11 = 0 ch1"], "CC 10 = 0, then CC 11 = 0, on channel 1, and nothing else")


@check("compose-5")
def compose_5(app, midi, ev):
    app.click(name="DrawYellow")
    app.click_cell(3, 1)
    ev.equal(colour_at(app, 3, 1), "Yellow", "a Yellow emitter at column 3, row 1")


@check("compose-8")
def compose_8(app, midi, ev):
    app.key("2")
    app.click_cell(2, 2)
    ev.equal(colour_at(app, 2, 2), "Red", "a Red emitter at column 2, row 2")


@check("compose-12")
def compose_12(app, midi, ev):
    app.key("3")
    app.wait(frames=2)
    marked = [c for c in ("Blue", "Red", "Yellow", "Green") if lit(app.one(name="Draw" + c))]
    ev.equal(marked, ["Yellow"], "only the Yellow circle is marked as the draw colour")


@check("compose-20")
def compose_20(app, midi, ev):
    out_monitor(app)
    app.click_cell(1, 1)
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click_cell(4, 4, button="right")
    app.wait(seconds=2)
    ev.equal(midi.texts(m), [], "nothing arrives at the monitor within 2 seconds")


@check("compose-23")
def compose_23(app, midi, ev):
    # a tenth of a second: 6 frames at 60 frames a second
    app.drag({"name": "Cell07"}, {"name": "Cell77"}, frames=6, holdFrames=1)
    app.wait(frames=3)
    row = [colour_at(app, c, 1) for c in range(1, 9)]
    ev.expect(row == ["Blue"] * 8, "row 1 holds Blue in all 8 columns, no cell missed",
              " ".join(x or "·" for x in row))


@check("compose-40")
def compose_40(app, midi, ev):
    app.key("o")
    app.wait(frames=2)
    ev.equal(app.seg_value("ToolSeg"), "Erase", "Tool › Erase is lit")
    ev.equal(message_seen(app, "Erase on: click or drag to remove"), "Erase on: click or drag to remove",
             "the message line shows “Erase on: click or drag to remove”")


@check("compose-51")
def compose_51(app, midi, ev):
    want = "Pick a colour above the grid, then click or drag on it. Cmd-drag erases; right-click removes one."
    hint = app.one(textHas="Pick a colour above the grid")
    ev.equal(hint.get("text"), want, "the hint reads “%s”" % want)
    # and all of it shows: nothing else (the Sequence section below, say) lies over the hint's box
    x, y, w, h = hint["rect"]
    sections = [e for e in app.tree(all=True) if e["shown"] and "section" in e["cls"].split()]
    own = min((e for e in sections if e["rect"][0] <= x + 1 <= e["rect"][0] + e["rect"][2]
               and e["rect"][1] <= y + 1 <= e["rect"][1] + e["rect"][3]), key=lambda e: e["rect"][2] * e["rect"][3])
    over = [e for e in sections if e is not own and e["rect"][1] < y + h and e["rect"][1] + e["rect"][3] > y
            and e["rect"][0] < x + w and e["rect"][0] + e["rect"][2] > x and not (e["rect"][1] <= y and e["rect"][1] + e["rect"][3] >= y + h)]
    bottom = min([own["rect"][1] + own["rect"][3]] + [e["rect"][1] for e in over])
    ev.expect(y + h <= bottom, "the whole hint shows inside Drawing (nothing cut off or covered)",
              "the hint's text runs to y %.0f; it's visible to y %.0f%s" % (y + h, bottom,
              " (%s starts there)" % ", ".join(e.get("text") or e["name"] or "a section" for e in over) if over else ""))
    ev.shot("drawing")


# ---- Play › transport ----

def play_to_frame(app, midi, n, of=4, loop=True, start_on=1):
    out_monitor(app)
    test_frames(app, of)
    for _ in range(start_on - 1):
        app.click(name="FrameNext")
    app.page("Play")
    if loop:
        app.seg("LoopSeg", "On")
    m = midi.mark()
    app.click(name="PlayPause")
    return wait_frame_arrives(midi, n, m, timeout=6)


@check("play-4")
def play_4(app, midi, ev):
    arrived = play_to_frame(app, midi, 3)
    app.click(name="PlayPause")
    m = midi.mark()
    app.wait(seconds=1.2)
    later = [t for t in midi.texts(m) if t.startswith("CC 11")]
    ev.expect(arrived is not None and not later, "no more frames arrive", "after Pause: %r" % later)
    ev.equal(app.readouts()["FRAME"], "3 / 4", "the Frame readout stays on 3 / 4")
    button = app.one(name="PlayPause")
    ev.equal(button.get("text"), "► Play", "the button reads “► Play”")
    ev.expect("btn--lead" in button["cls"].split() or lit(button), "it stays lit amber", button["cls"])
    ev.person("that ► Play is amber (its classes are listed above)")
    ev.equal(message_seen(app, "Playback Paused"), "Playback Paused", "the message line says “Playback Paused”")


@check("play-7")
def play_7(app, midi, ev):
    play_to_frame(app, midi, 3)
    app.click(name="Stop")
    m = midi.mark()
    app.wait(seconds=1.2)
    later = [t for t in midi.texts(m) if t.startswith("CC 11")]
    ev.expect(not later, "no more frames arrive", "after Stop: %r" % later)
    ev.equal(app.readouts()["FRAME"], "3 / 4", "the Frame readout stays on 3 / 4")
    ev.equal(app.one(name="PlayPause").get("text"), "► Play", "► Play reads “► Play”")
    ev.equal(message_seen(app, "Playback Stopped"), "Playback Stopped", "the message line says “Playback Stopped”")


@check("play-8")
def play_8(app, midi, ev):
    play_to_frame(app, midi, 4, start_on=2)
    app.click(name="Stop")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="Stop")
    app.wait(seconds=0.5)
    ev.equal(app.readouts()["FRAME"], "2 / 4", "the Frame readout shows 2 / 4")
    ev.expect(frame_cc(2) in midi.texts(m), "frame 2 arrives at the monitor", midi.texts(m))
    ev.equal(message_seen(app, "Playback Reset"), "Playback Reset", "the message line says “Playback Reset”")
    ev.equal(app.one(name="Stop")["enabled"], False, "Stop is dimmed")


@check("play-11")
def play_11(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.wait(seconds=0.3)
    m = midi.mark()
    app.key("b")
    app.wait(seconds=1)
    ev.equal(app.one(name="Stop")["enabled"], False, "Stop is dimmed")
    ev.equal(midi.texts(m), [], "nothing arrives at the monitor")
    ev.equal(app.readouts()["FRAME"], "1 / 4", "the Frame readout stays on 1 / 4")


# ---- keys ----

@check("keys-1")
def keys_1(app, midi, ev):
    out_monitor(app)
    app.click(name="New")
    # The plan's steps leave frame 2 of 2 current, and Play from the last frame with Loop on loops over that one frame,
    # which stops playback by design (FrameSequenceManager: "looping over a single frame stops playback"). Back to
    # frame 1 first, so the check tests what it means to: Space reaching Play from Setup.
    ev.note("plan step added: frame bar › Start (frame 1) after New; the plan's steps play from the last frame")
    app.click(name="FrameStart")
    app.seg("LoopSeg", "On")
    app.page("Setup")
    r = app.key("space", watch=["Message"], watchFrames=10)
    # every frame for four beats (at 128 BPM): two readings a second apart are two beats apart, the same frame of the two
    label = next(e["name"] for e in app.tree(within={"name": "Readouts"}, all=True) if e.get("text") == "FRAME")
    value = label.replace("Label", "Value")
    frames = app.send("wait", seconds=4 * 60 / 128, watch=[value], watchFrames=1)["watched"][value]
    ev.expect("Pause" in (app.one(name="PlayPause").get("text") or ""), "► Play changes to Pause",
              app.one(name="PlayPause").get("text"))
    ev.expect(len(frames) >= 4 and set(frames) == {"1 / 2", "2 / 2"} and all(a != b for a, b in zip(frames, frames[1:])),
              "the Frame readout steps on each beat", "%s over four beats" % ", ".join(frames))
    ev.expect("Playback Playing" in r["watched"]["Message"], "the message line shows “Playback Playing”",
              r["watched"]["Message"])


@check("keys-203")
def keys_203(app, midi, ev):
    seg = app.one(name="ClickSeg")
    app.move(name="ClickSeg")
    app.wait(seconds=1.0)
    shown = [e.get("text") for e in app.find(cls="tooltip--shown")]
    ev.equal(shown, ["Click on each beat   ·   Shift+P"], "a tooltip reads “Click on each beat   ·   Shift+P”")
    # and the key itself, which is bound to the same missing element
    app.key("shift+p")
    app.wait(frames=3)
    ev.equal(app.seg_value("ClickSeg"), "On", "(not in the plan) Shift+P turns Click on")


# ---- Transform ----

@check("transform-148")
def transform_148(app, midi, ev):
    app.page("Transform")
    app.seg("TransformModeSeg", "Individual")
    app.click(name="TransformRed")
    app.wait(frames=2)
    app.click(name="TransformReset")
    app.wait(frames=3)
    circles = {c: app.one(name="Transform" + c)["cls"] for c in ("Blue", "Red", "Yellow", "Green")}
    # in Individual mode the colour being edited is shown full, the others dimmed (emitter--dim)
    lit_circles = [c for c, cls in circles.items() if "emitter--dim" not in cls.split()]
    ev.expect(lit_circles == ["Blue"], "only the Blue circle is lit", "not dimmed: %r" % lit_circles)
    want = "Press a direction to Shift Blue once. Latch makes it repeat at the rate while stopped."
    ev.equal(app.text("TransformHint"), want, "the hint says “%s”" % want)
