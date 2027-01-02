"""Rec moves (Docs/test-plan/drafts/moves.json): a Sound slider's move recorded into the frames as they play."""

import os
import time

from checks_sound import (BLUE_VOLUME, RED_VOLUME, cc_text, drag_slider, frame_shown, goto_frame, help_text,
                          is_highlighted, knob, place_of, sound_page, sound_target, tooltip_after_rest, value_text, wait_quiet)
from checks_sound_frames import cc40, in_sender, load, play_looping, save, wait_frame, watched
from checks_global import resize
from common import out_monitor, test_frames
from plan import check

OWN = [20, 40, 60, 80]
HELP = ("Rec moves: while playing, moves go into the frames as they pass; stopped, into the current frame. "
        "Right-click unsets a value in this frame, Shift + right-click in every frame.")


def four_frames(app, bpm=60):
    """Steps 2-4: test frames 1-4, each with a Blue volume of its own, at 60 BPM, frame 1 shown and Rec moves chosen."""
    test_frames(app, 4)
    app.call("MidiTempoManager:SetBpm", bpm)
    sound_page(app)
    sound_target(app, "Frame")
    for n, value in enumerate(OWN, 1):
        goto_frame(app, n)
        drag_slider(app, BLUE_VOLUME, value, frames=6, settle=0.05)
    goto_frame(app, 1)
    sound_target(app, "Rec moves")


def volumes(app, index=BLUE_VOLUME):
    """What the slider reads at each frame, stopped; a value that's the frame's own ends with *."""
    got = []
    for n in range(1, frame_shown(app)[1] + 1):
        goto_frame(app, n)
        got.append(value_text(app, index) + ("*" if is_highlighted(app, index) else ""))
    return got


def own(*values):
    return ["%d*" % v for v in values]


def take(app, index=BLUE_VOLUME):
    """Presses a slider's knob and keeps it; returns a function that moves it to a value."""
    d, c = knob(app, index)
    y = d[1] + d[3] / 2
    app.press(x=d[0] + d[2] / 2, y=y)
    return lambda value, frames=15: app.move(x=place_of(c, d, value), y=y, frames=frames)


def wait_stopped(app, timeout=8.0):
    until = time.time() + timeout
    while app.get("FrameSequenceManager:State") == "Playing" and time.time() < until:
        app.wait(frames=3)
    app.wait(frames=5)


def changes(app, frame):
    """A frame's own changes of Blue's volume, as (tick, value)."""
    events = app.get("FrameManager:PublishedSequence[%d].Events" % (frame - 1))
    return [(e["Tick"], e["Value"]) for e in events if e["IsControl"] and e["ControlNumber"] == 40]


@check("moves-1")
def moves_1(app, midi, ev):
    sound_page(app)
    r = app.click(text="Rec moves", within={"name": "SoundTargetSeg"}, watch=["Message"], watchFrames=10)
    lit = app.one(text="Rec moves", within={"name": "SoundTargetSeg"})
    ev.expect(app.seg_value("SoundTargetSeg") == "Rec moves" and lit["tint"] == "#e5484dff", "Rec moves is lit red", lit["tint"])
    ev.expect("Rec moves: play, then move a slider" in watched(r), "The message line says “Rec moves: play, then move a slider”", watched(r))
    ev.equal(app.text("UnsetAll"), "Unset frame", "The button beside Send all reads “Unset frame”")
    ev.equal(help_text(app), HELP, "The help line says what it does")
    ev.shot("rec-moves")


@check("moves-2")
def moves_2(app, midi, ev):
    out_monitor(app)
    four_frames(app)
    wait_quiet(midi, 0)
    app.click(name="PlayPause")
    app.wait(seconds=0.2)
    m = midi.mark()
    to = take(app)
    to(110)
    wait_frame(app, 3)
    app.wait(seconds=0.2)
    held = [v for _, v in cc40(midi, m)]
    app.release()
    m = midi.mark()
    wait_stopped(app)
    after = [v for _, v in cc40(midi, m)]
    ev.equal(volumes(app), own(110, 110, 110, 80), "Frames 1, 2 and 3 end at 110, highlighted; frame 4 still reads 80")
    ev.expect(held and held == sorted(held) and held[-1] == 110, "While held, only the hand's values arrived (no 40 or 60 on its own)", held)
    ev.expect(after[:1] == [80], "CC 40 = 80 arrived as frame 4 started", after)


@check("moves-3")
def moves_3(app, midi, ev):
    out_monitor(app)
    four_frames(app)
    app.click(name="PlayPause")
    app.wait(seconds=0.1)
    to = take(app)
    to(70)
    value = app.one(cls="sound-value", within={"name": "Sound%d" % BLUE_VOLUME})
    status = app.text("RecordStatus")
    ev.shot("held")
    app.release()
    app.wait(frames=5)
    after = app.one(cls="sound-value", within={"name": "Sound%d" % BLUE_VOLUME})
    ev.expect(value["bg"] == "#e5484dff", "While it's held its value is on red", value["bg"])
    ev.equal(status, "Rec moves", "The status line's right end says “Rec moves”")
    ev.expect(after["bg"] != "#e5484dff", "Once let go it's no longer red", after["bg"])


@check("moves-4")
def moves_4(app, midi, ev):
    out_monitor(app)
    four_frames(app)
    app.click(name="PlayPause")
    drag_slider(app, BLUE_VOLUME, 110, frames=25, settle=0)
    wait_stopped(app)
    recorded = [v for _, v in changes(app, 1)]
    goto_frame(app, 1)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="PlayPause", watch=["Message"], watchFrames=1)
    shown = []
    for _ in range(12):
        shown.append(int(value_text(app, BLUE_VOLUME)))
        app.wait(frames=2)
    wait_stopped(app)
    got = [v for _, v in cc40(midi, m)]
    rise = got[:got.index(110) + 1] if 110 in got else got
    ev.expect(len(rise) >= 4 and rise == sorted(rise) and set(rise) <= set(recorded) and got[len(rise):][:3] == [40, 60, 80],
              "CC 40 rises to 110 in several steps, then 40, 60 and 80 arrive", "recorded %s, arrived %s" % (recorded, got))
    ev.expect(len(set(shown)) >= 3, "The slider moves with them", shown)


@check("moves-5")
def moves_5(app, midi, ev):
    out_monitor(app)
    four_frames(app)
    app.click(name="PlayPause")
    to = take(app)
    to(110)
    wait_frame(app, 2)
    app.wait(seconds=0.1)
    app.release()
    wait_stopped(app)
    made = volumes(app)
    r = app.key("cmd+z", watch=["Message"], watchFrames=10)
    ev.expect("Undo: Blue volume move" in watched(r), "The message line says “Undo: Blue volume move”", watched(r))
    ev.expect(made == own(110, 110, 60, 80), "(the move was made)", made)
    ev.equal(volumes(app), own(*OWN), "The frames read 20, 40, 60 and 80 again")


@check("moves-6")
def moves_6(app, midi, ev):
    out_monitor(app)
    four_frames(app)
    play_looping(app, ev)
    for index, value in ((BLUE_VOLUME, 110), (RED_VOLUME, 90)):
        wait_frame(app, 1, 6)
        wait_frame(app, 2)
        drag_slider(app, index, value, frames=8, settle=0)
    app.click(name="Stop")
    app.wait(frames=5)
    ev.equal(volumes(app), own(20, 110, 60, 80), "Frame 2 has Blue's Volume 110; frames 1, 3 and 4 keep theirs")
    ev.equal(volumes(app, RED_VOLUME)[1], "90*", "Frame 2 has Red's Volume 90, highlighted")


@check("moves-7")
def moves_7(app, midi, ev):
    out_monitor(app)
    four_frames(app)
    goto_frame(app, 2)
    drag_slider(app, BLUE_VOLUME, 100)
    ev.equal(volumes(app), own(20, 100, 60, 80), "Frame 2 reads 100, highlighted; the others are as they were")


@check("moves-8")
def moves_8(app, midi, ev):
    out_monitor(app)
    four_frames(app)
    r = app.click(name="Sound%d" % BLUE_VOLUME, button="right", mods=["shift"], watch=["Message"], watchFrames=10)
    ev.expect("Blue volume unset in every frame" in watched(r), "The message line says “Blue volume unset in every frame”", watched(r))
    ev.equal(volumes(app), ["-"] * 4, "No frame has a value of its own")
    app.key("cmd+z")
    app.wait(frames=5)
    ev.equal(volumes(app), own(*OWN), "After Cmd+Z the frames read 20, 40, 60 and 80 again")


@check("moves-9")
def moves_9(app, midi, ev):
    in_sender(app)
    out_monitor(app)
    four_frames(app, bpm=40)
    app.page("Record")
    app.seg("RecordModeSeg", "Overdub")
    app.seg("RecordTriggerSeg", "Now")
    app.click(name="RecordTransport")
    sound_page(app)
    state = app.get("MidiRecorder:State")
    m = midi.mark()
    d, c = knob(app, BLUE_VOLUME)
    y = d[1] + d[3] / 2
    r = app.send("drag", **{"from": {"x": d[0] + d[2] / 2, "y": y}, "to": {"x": place_of(c, d, 110), "y": y}, "frames": 8,
                            "watch": ["Message"], "watchFrames": 10})
    app.click(name="Stop")
    app.wait(frames=5)
    sent = [v for _, v in cc40(midi, m)]
    said = [e["Text"] for e in app.get("LogMan:History")]
    ev.expect(state == "Recording" and 110 in sent, "CC 40 = 110 arrives while it's moved (recording)", "%s, %s" % (state, sent))
    ev.expect("Sound moves aren't kept while recording from the Tempera" in said,
              "The message line says “Sound moves aren't kept while recording from the Tempera”", said[-5:])
    ev.equal(volumes(app), own(*OWN), "The frames still read 20, 40, 60 and 80")


@check("moves-10")
def moves_10(app, midi, ev):
    out_monitor(app)
    four_frames(app)
    app.click(name="PlayPause")
    drag_slider(app, BLUE_VOLUME, 110, frames=25, settle=0)
    wait_stopped(app)
    before = [changes(app, n) for n in range(1, 5)]
    path = app.save_path("Moves.mid")
    save(app, path)
    app.click(name="New")
    load(app, path)
    after = [changes(app, n) for n in range(1, 5)]
    ev.expect(os.path.exists(path) and len(before[0]) >= 4 and after == before, "The same changes at the same ticks",
              "before %s, after %s" % (before, after))


@check("moves-11")
def moves_11(app, midi, ev):
    sound_page(app)
    sound_target(app, "Rec moves")
    app.restart()
    if app.current_page() != "Sound":
        sound_page(app)
    ev.equal(app.seg_value("SoundTargetSeg"), "Sequence", "The switch shows Sequence")


@check("moves-12")
def moves_12(app, midi, ev):
    sound_page(app)
    got = [tooltip_after_rest(app, text=t, within={"name": "SoundTargetSeg"}) for t in ("Sequence", "Frame", "Rec moves")]
    ev.equal(got, [["Slider moves are for the whole sequence"], ["Slider moves go into the current frame"],
                   ["Slider moves go into the frames as they play"]], "Each says where a change goes")


@check("moves-13")
def moves_13(app, midi, ev):
    sound_page(app)
    sound_target(app, "Rec moves")
    for width, height in ((1024, 768), (640, 400)):
        resize(app, width, height)
        app.wait(seconds=0.5)
        rects = [app.one(name=n)["rect"] for n in ("SoundSectionSeg", "SendAll", "UnsetAll", "SoundTargetSeg")]
        gaps = [round(b[0] - a[0] - a[2], 1) for a, b in zip(rects, rects[1:])]
        cut = [e.get("text") for e in app.tree(within={"name": "PageSound"}) if e.get("elided")]
        help_rect, panel = app.one(name="SoundHelp")["rect"], app.one(name="PagePanel")["rect"]
        ev.expect(min(gaps) >= 7.5 and not cut, "%d × %d: the four stand clear of each other, every word in full" % (width, height),
                  "gaps %s, shortened %s" % (gaps, cut))
        ev.expect(help_rect[1] + help_rect[3] <= panel[1] + panel[3] + 0.5, "%d × %d: the help line is whole" % (width, height),
                  "ends at %.1f of %.1f" % (help_rect[1] + help_rect[3], panel[1] + panel[3]))
        ev.shot("%dx%d" % (width, height))
