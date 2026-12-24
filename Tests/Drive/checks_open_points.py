"""The checks for the points of behaviour settled with the user on 2026-12-23 (draft Docs/test-plan/drafts/points.json):
switches that go straight to the option picked, Play after a move, one Stop, quitting, slow files, Undo of all a Load
replaced, what's locked while armed, takes that keep their numbers, a latched run as one step, a Random count drag as one
frame, Undo of Sound values and what's already empty. The helpers are the areas' own.

As in checks_play.py, the frame playback starts on is already on the Tempera, so nothing arrives for it at Play.
"""

import time

from common import colour_at, emitters, out_monitor, test_frames, wait_readout
from drive import now_ns
from plan import check
from checks_play import (BEAT_MS, arrivals, order, gaps_ms, near, press_watch, frame_readout, frame_numbers, history,
                         go_to_frame, loop_on, range_box, bpm)
from checks_play_loop import direction, finished, make_range, wait_arrival_of
from checks_play_clock import mode as clock_mode, realtime, pulses
from checks_compose import canvas, canvas_step, load, new_messages, setup_settings
from checks_sound import (BLUE_VOLUME, RED_VOLUME, FILTER_CUTOFF, cc_text, short, wait_quiet, sound_page, show_section,
                          value_text, is_highlighted, knob_at_left, drag_slider, per_frame, goto_frame, new_frames)
from checks_sound_frames import cc40, five_frames, play_looping, wait_frame
from checks_record_takes import click_row, message_after, outlined, ready, take
from checks_transform import blue_column, circle, draw, kind, press, setting
from keys_helpers import capture, click_key, key_classes, key_text, open_keys, says
import record_helpers as rec

BEAT = BEAT_MS / 1000


# ======================================================================================================================
# Play
# ======================================================================================================================

def frames_ready(app, n=4):
    out_monitor(app)
    test_frames(app, n)


def play_until(app, midi, n, after=0):
    """► Play, then waits for test frame n to arrive (as the (after+1)th arrival or later); the mark taken before Play."""
    if app.current_page() != "Play":
        app.page("Play")
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrival_of(midi, m, n, after=after, timeout=8)
    return m


def arrived_since(midi, mark, t):
    return [k for k, at in arrivals(midi, mark) if at > t]


@check("points-1")
def points_1(app, midi, ev):
    frames_ready(app)
    app.page("Play")
    before = history(app)
    m = play_until(app, midi, 2)
    app.seg("DirectionSeg", "Ping-pong")
    t = now_ns()
    ended = finished(app, 5 * BEAT + 1)
    ev.equal(arrived_since(midi, m, t), [3, 4, 3, 2], "Frames 3, 4, 3 and 2 arrive next")
    ev.expect(ended, "then “Playback Finished”", history(app)[-3:])
    said = new_messages(app, before)
    ev.expect("Ping-pong: forwards, then back" in said and "Playing backwards" not in said,
              "The message line said “Ping-pong: forwards, then back”, and never “Playing backwards”", said)


@check("points-2")
def points_2(app, midi, ev):
    frames_ready(app)
    make_range(app, 2, 4)
    go_to_frame(app, 2)
    loop_on(app)
    m = play_until(app, midi, 3)
    app.seg("DirectionSeg", "Ping-pong")
    t = now_ns()
    app.wait(seconds=4 * BEAT + 0.2)
    ev.equal(arrived_since(midi, m, t)[:4], [4, 3, 2, 3], "Frame 4 arrives next, then 3, 2 and 3")


@check("points-3")
def points_3(app, midi, ev):
    frames_ready(app)
    loop_on(app)
    clock_mode(app, "Send")
    m = play_until(app, midi, 2)
    before = history(app)
    app.seg("ClockModeSeg", "Internal")
    t = now_ns()
    app.wait(seconds=3 * BEAT + 0.2)
    said = new_messages(app, before)
    ev.expect("Clock Internal, Start/Stop ON" in said and "Clock Receive, Start/Stop ON" not in said,
              "The message line says “Clock Internal, Start/Stop ON”, and never “Clock Receive, Start/Stop ON”", said)
    after = [(k, at) for k, at in arrivals(midi, m) if at > t]
    ev.expect(order(after)[:3] == [3, 4, 1] and near(gaps_ms(after)[:2], BEAT_MS, 12),
              "Frames 3, 4 and 1 go on arriving, a beat apart", "%r, %r ms apart" % (order(after), gaps_ms(after)))


def paused_on_3(app, midi):
    frames_ready(app)
    clock_mode(app, "Send")
    play_until(app, midi, 3)
    app.click(name="PlayPause")
    app.wait(seconds=0.3)


@check("points-4")
def points_4(app, midi, ev):
    paused_on_3(app, midi)
    ev.equal(frame_readout(app), "3 / 4", "(paused on frame 3)")
    app.click(name="FrameStart")
    app.wait(seconds=0.3)
    m = midi.mark()
    shown = frame_numbers(press_watch(app, 1.3 * BEAT, name="PlayPause")["ReadoutValue0"])
    ev.equal(realtime(midi, m), ["Start"], "The monitor gets Start, not Continue")
    ev.equal(shown[:2], [1, 2], "Frame 1 is played first, then frame 2")


@check("points-5")
def points_5(app, midi, ev):
    paused_on_3(app, midi)
    app.click(name="FrameNext")
    app.wait(frames=3)
    app.click(name="FramePrev")
    app.wait(seconds=0.3)
    ev.equal(frame_readout(app), "3 / 4", "(frame 3 again)")
    m = midi.mark()
    shown = frame_numbers(press_watch(app, 1.3 * BEAT, name="PlayPause")["ReadoutValue0"])
    ev.equal(realtime(midi, m), ["Continue"], "The monitor gets Continue, not Start")
    ev.equal(shown[:2], [3, 4], "Frame 3 is played first, then frame 4")


@check("points-6")
def points_6(app, midi, ev):
    frames_ready(app)
    go_to_frame(app, 2)
    app.page("Play")
    app.click(name="PlayPause")
    ended = finished(app, 4 * BEAT + 1)
    ev.expect(ended and frame_readout(app) == "4 / 4", "(playback ended on frame 4)", frame_readout(app))
    ev.shot("ended")
    m = midi.mark()
    seen = app.click(name="Stop", watch=["Message"], watchFrames=10)["watched"]["Message"]
    app.wait(seconds=0.4)
    ev.expect(order(arrivals(midi, m)) == [2] and frame_readout(app) == "2 / 4",
              "Frame 2 arrives and the Frame readout shows 2 / 4", "%r, %s" % (order(arrivals(midi, m)), frame_readout(app)))
    ev.expect("Playback Stopped" in seen, "The message line says “Playback Stopped”", seen)
    ev.equal(app.one(name="Stop")["enabled"], False, "Stop is dimmed")


@check("points-7")
def points_7(app, midi, ev):
    frames_ready(app)
    go_to_frame(app, 4)
    app.page("Play")
    app.click(name="PlayPause")
    ended = finished(app, 3 * BEAT + 1)
    ev.expect(ended, "(“Playback Finished”)", history(app)[-2:])
    ev.equal(app.one(name="Stop")["enabled"], False, "Stop is dimmed: there is nowhere to go back to")


@check("points-8")
def points_8(app, midi, ev):
    frames_ready(app)
    make_range(app, 3, 4)
    go_to_frame(app, 1)
    loop_on(app)
    m = play_until(app, midi, 4, after=4)     # 2, 3, 4, 3, 4
    ev.note("arrived before Stop: %r" % order(arrivals(midi, m)))
    m2 = midi.mark()
    app.click(name="Stop")
    app.wait(seconds=0.4)
    ev.expect(order(arrivals(midi, m2)) == [1] and frame_readout(app) == "1 / 4",
              "Frame 1 arrives and the Frame readout shows 1 / 4", "%r, %s" % (order(arrivals(midi, m2)), frame_readout(app)))


@check("points-9")
def points_9(app, midi, ev):
    frames_ready(app)
    loop_on(app)
    play_until(app, midi, 2)
    app.click(name="FrameEnd")
    app.wait(seconds=BEAT / 2)
    ev.equal(frame_readout(app), "4 / 4", "(playing frame 4)")
    app.click(name="Stop")
    app.wait(seconds=0.3)
    ev.equal(frame_readout(app), "1 / 4", "The Frame readout shows 1 / 4, where playback started")


QUIT = ("Cmd+Q is the system's menu, which the driver can't press: the driver's quit (Application.Quit, as Cmd+Q does) "
        "stands in for it")


def quit_app(app, ev):
    ev.note(QUIT)
    app.stop()
    time.sleep(0.5)


@check("points-10")
def points_10(app, midi, ev):
    frames_ready(app)
    loop_on(app)
    clock_mode(app, "Send")
    app.wait(seconds=0.3)
    play_until(app, midi, 2)
    m = midi.mark()
    quit_app(app, ev)
    got = midi.since(m, clock=True)
    texts = [x.text for x in got]
    ev.equal(realtime(midi, m), ["Stop"], "The monitor gets Stop, once")
    after = texts[texts.index("Stop") + 1:] if "Stop" in texts else None
    ev.expect(after is not None and "Clock" not in after, "and no Clock after it", "after Stop: %r" % after)


@check("points-11")
def points_11(app, midi, ev):
    frames_ready(app)
    loop_on(app)
    clock_mode(app, "Send")
    app.seg("StartStopSeg", "Off")
    app.wait(seconds=0.3)
    m = play_until(app, midi, 2)
    quit_app(app, ev)
    ev.expect(len(pulses(midi, m)) > 12 and realtime(midi, m) == [], "The monitor gets no Start, Stop or Continue at any time",
              "%d Clocks, %r" % (len(pulses(midi, m)), realtime(midi, m)))


@check("points-12")
def points_12(app, midi, ev):
    frames_ready(app)
    clock_mode(app, "Send")
    app.wait(seconds=0.3)
    m = play_until(app, midi, 2)
    app.click(name="PlayPause")
    app.wait(seconds=0.4)
    ev.equal(realtime(midi, m), ["Start", "Stop"], "(Pause sent Stop)")
    m2 = midi.mark()
    quit_app(app, ev)
    ev.equal(realtime(midi, m2), [], "No other Stop arrives")


# ======================================================================================================================
# Files
# ======================================================================================================================

def tempo(app):
    return app.text("BpmValue", within={"name": "PageCompose"})


def frame_count(app):
    return (frame_readout(app) or "").split("/")[-1].strip()


def two_canvas_steps(app):
    canvas_step(app)
    canvas_step(app)


def volume_60(app):
    """F5, Blue's Volume dragged to 60, then F1."""
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 60)
    app.key("f1")
    app.wait(frames=3)


def sound_reads(app):
    """What Blue's Volume and Filter cutoff read on the Sound page."""
    sound_page(app)
    return value_text(app, BLUE_VOLUME), value_text(app, FILTER_CUTOFF)


def undo(app):
    r = app.key("cmd+z", watch=["Message"], watchFrames=20)
    app.wait(frames=3)
    return r["watched"]["Message"]


def redo(app):
    r = app.key("cmd+shift+z", watch=["Message"], watchFrames=20)
    app.wait(frames=3)
    return r["watched"]["Message"]


@check("points-13")
def points_13(app, midi, ev):
    said = load(app, "Slow.mid")
    ev.equal(tempo(app), "10", "Tempo shows 10")
    want = "File BPM 5 is below the minimum, setting to 10"
    ev.expect(want in said and app.status() == want, "The message line says “%s”" % want, "%r; said %r" % (app.status(), said))
    ev.equal(frame_readout(app), "1 / 8", "FRAME shows “1 / 8”")


@check("points-14")
def points_14(app, midi, ev):
    setup_settings(app)
    app.seg("LoadSendsSeg", "Off")
    app.key("f1")
    app.wait(frames=3)
    load(app, "Pattern.mid")
    ev.equal(canvas(app), "5", "Compose › Canvas shows 5")
    lines = rec.log_texts(app)
    ev.expect("File's canvas is 5, not sent" in lines, "The log (Setup › Log) has “File's canvas is 5, not sent”", lines[-6:])


def replaced_by_load(app, ev):
    """The steps the Undo and Redo of a Load share: 4 frames, 100 BPM, canvas 2, range 1 – 3, Blue's Volume 60, then
    Pattern.mid."""
    for _ in range(3):
        app.key("k")
        app.wait(frames=2)
    rec.set_tempo(app, 100)
    two_canvas_steps(app)
    make_range(app, 1, 3)
    volume_60(app)
    was = (frame_count(app), tempo(app), canvas(app), range_box(app))
    ev.equal(was, ("4", "100", "2", "Loop 1 – 3 of 4"), "(before the Load: 4 frames, 100 BPM, canvas 2, range 1 – 3)")
    load(app, "Pattern.mid")
    loaded = (frame_count(app), tempo(app), canvas(app), range_box(app))
    ev.equal(loaded, ("8", "90", "5", "Loop 2 – 4 of 8"), "(loaded: 8 frames, 90 BPM, canvas 5, range 2 – 4)")


@check("points-15")
def points_15(app, midi, ev):
    replaced_by_load(app, ev)
    said = undo(app)
    ev.equal((frame_count(app), tempo(app), canvas(app)), ("4", "100", "2"),
             "The Frame readout's total is 4, Tempo shows 100 and Compose › Canvas shows 2")
    ev.equal(range_box(app), "Loop 1 – 3 of 4", "The range box reads “Loop 1 – 3 of 4”")
    ev.equal(sound_reads(app), ("60", "-"), "On the Sound page Blue's Volume reads 60 and Filter cutoff “-”")
    ev.note("the message line: %r" % said)


@check("points-16")
def points_16(app, midi, ev):
    replaced_by_load(app, ev)
    undo(app)
    said = redo(app)
    ev.equal((frame_count(app), tempo(app), canvas(app)), ("8", "90", "5"),
             "The Frame readout's total is 8, Tempo shows 90 and Compose › Canvas shows 5")
    ev.equal(range_box(app), "Loop 2 – 4 of 8", "The range box reads “Loop 2 – 4 of 8”")
    ev.equal(sound_reads(app), ("100", "80"), "On the Sound page Blue's Volume reads 100 and Filter cutoff 80")
    ev.note("the message line: %r" % said)


def undone_load(app, midi):
    """Canvas 2, Blue's Volume 60, Pattern.mid loaded, two seconds; then what Cmd+Z sends."""
    two_canvas_steps(app)
    volume_60(app)
    load(app, "Pattern.mid")
    app.wait(seconds=2)
    m = midi.mark()
    undo(app)
    app.wait(seconds=1.5)
    return midi.texts(m)


def sound_ccs(texts):
    return [t for t in texts if t.startswith("CC") and t.split()[1] not in ("10", "11", "12")]


@check("points-17")
def points_17(app, midi, ev):
    out_monitor(app)
    got = undone_load(app, midi)
    rest = [t for t in got if t.startswith("Program") or t in sound_ccs(got)]
    ev.equal(rest, ["Program 1 ch1", "CC 40 = 60 ch1"],
             "For Cmd+Z the monitor gets Program Change 1 (canvas 2) and then CC 40 = 60, and no other Sound CC")
    ev.note("everything that arrived: %s" % short(got))


@check("points-18")
def points_18(app, midi, ev):
    out_monitor(app)
    setup_settings(app)
    app.seg("LoadSendsSeg", "Off")
    app.key("f1")
    app.wait(frames=3)
    got = undone_load(app, midi)
    others = [t for t in got if t.startswith("Program") or t in sound_ccs(got)]
    ev.expect(not others, "For Cmd+Z no Program Change arrives, and no CC other than 10, 11 and 12", short(got))
    ev.equal(canvas(app), "2", "Compose › Canvas shows 2")


@check("points-19")
def points_19(app, midi, ev):
    load(app, "Pattern.mid", button="Append")
    ev.equal(frame_count(app), "9", "(9 frames after Append)")
    rec.set_tempo(app, 100)
    two_canvas_steps(app)
    said = undo(app)
    ev.equal(frame_readout(app), "1 / 1", "The Frame readout shows “1 / 1”")
    ev.equal((tempo(app), canvas(app)), ("100", "2"), "Tempo still shows 100 and Compose › Canvas 2")
    ev.note("the message line: %r" % said)


def range_and_delete(app, ev):
    test_frames(app, 4)
    make_range(app, 2, 4)
    go_to_frame(app, 3)
    app.click(name="Delete")
    app.wait(frames=4)
    ev.equal(range_box(app), "Loop 2 – 3 of 3", "(the range after the deletion: “Loop 2 – 3 of 3”)")


@check("points-20")
def points_20(app, midi, ev):
    range_and_delete(app, ev)
    undo(app)
    ev.equal(range_box(app), "Loop 2 – 4 of 4", "The range box reads “Loop 2 – 4 of 4”")


@check("points-21")
def points_21(app, midi, ev):
    test_frames(app, 4)
    make_range(app, 2, 4)
    app.click(name="DeleteAll")
    app.wait(frames=4)
    ev.equal(range_box(app), "Loop all frames", "(after Delete all frames: “Loop all frames”)")
    undo(app)
    ev.equal(range_box(app), "Loop 2 – 4 of 4", "The range box reads “Loop 2 – 4 of 4”")


@check("points-22")
def points_22(app, midi, ev):
    range_and_delete(app, ev)
    make_range(app, 1, 2)
    undo(app)
    ev.equal(range_box(app), "Loop 1 – 2 of 4", "The range box reads “Loop 1 – 2 of 4”")


# ======================================================================================================================
# Record
# ======================================================================================================================

ARMED_WITH = ["RecordModeSeg", "RecordTriggerSeg", "RecordStartSeg", "RecordLengthSeg"]


def switch_enabled(app, name):
    """Whether any of a switch's options can be pressed."""
    return any(e["enabled"] for e in app.find(cls="seg-opt", within={"name": name}))


def locked(app):
    return [n for n in ARMED_WITH if not switch_enabled(app, n)]


def try_option(app, seg, option):
    """Clicks where an option is, dimmed or not."""
    x, y, w, h = app.one(text=option, within={"name": seg})["rect"]
    app.click(x=x + w / 2, y=y + h / 2)
    app.wait(frames=2)


@check("points-23")
def points_23(app, midi, ev):
    ready(app)
    rec.trigger(app, "Touch")
    before = {n: app.seg_value(n) for n in ARMED_WITH}
    app.click(name="RecordTransport")
    armed = rec.wait_state(app, "Armed", 2.0)
    app.wait(frames=3)
    ev.shot("armed")
    ev.equal((armed, locked(app)), ("Armed", ARMED_WITH), "All four switches are dimmed")
    for seg, option in (("RecordModeSeg", "Overdub"), ("RecordTriggerSeg", "Now"), ("RecordStartSeg", "Keep"),
                        ("RecordLengthSeg", "4")):
        try_option(app, seg, option)
    after = {n: app.seg_value(n) for n in ARMED_WITH}
    ev.expect(after == before == {"RecordModeSeg": "Replace", "RecordTriggerSeg": "Touch", "RecordStartSeg": "Clear",
                                  "RecordLengthSeg": "Off"} and rec.state(app) == "Armed",
              "the clicks change nothing: Replace, Touch, Clear and Off stay lit, and it stays armed",
              "%r, %s" % (after, rec.state(app)))
    others = ["LoopSeg", "CountInSeg", "TouchStartSeg", "QuantiseSeg", "HoldSeg", "KeepHoldSeg"]
    dimmed = [n for n in others if not switch_enabled(app, n)]
    # Count-in counts nothing in for a touch, so with Trigger Touch it's dimmed whether armed or not
    ev.expect(dimmed in ([], ["CountInSeg"]), "Loop, Touch starts, Quantise and the Voice section aren't dimmed", "dimmed: %r" % dimmed)


@check("points-24")
def points_24(app, midi, ev):
    ready(app)
    rec.trigger(app, "Now")
    rec.length(app, 4)
    app.click(name="RecordTransport")
    rec.wait_state(app, "Recording", 2.0)
    app.wait(frames=3)
    during = (rec.state(app), locked(app))
    ev.shot("recording")
    ev.equal(during, ("Recording", ARMED_WITH), "While it records, Mode, Trigger, Start from and Length are dimmed")
    rec.wait_state(app, "Idle", 6.0)
    app.wait(frames=3)
    ev.equal(locked(app), [], "Once the take has ended none of them is")


@check("points-25")
def points_25(app, midi, ev):
    ready(app)
    rec.trigger(app, "Touch")
    app.click(name="RecordTransport")
    rec.wait_state(app, "Armed", 2.0)
    app.wait(frames=3)
    ev.equal(locked(app), ARMED_WITH, "(armed: the four are dimmed)")
    app.click(name="RecordTransport")
    rec.wait_state(app, "Idle", 2.0)
    app.wait(frames=3)
    ev.equal(locked(app), [], "Mode, Trigger, Start from and Length aren't dimmed")


def two_takes(app):
    ready(app)
    take(app, 1)
    take(app, 2)


def takes_state(app):
    return outlined(rec.take_rows(app)), rec.frame_total(app)


def in_sight(app, ev, which):
    app.wait(frames=3)
    ev.expect(rec.take_in_sight(app), "%s: the outlined take is in sight in the list" % which,
              "list %s, row %s" % (app.one(name="TakeList")["rect"], app.one(cls="take--shown")["rect"]))


@check("points-26")
def points_26(app, midi, ev):
    two_takes(app)
    click_row(app, 1)
    app.wait(frames=3)
    ev.equal(takes_state(app), (["1"], "1"), "(Take 1's row clicked: it is outlined, 1 frame)")
    undo(app)
    ev.equal(takes_state(app), (["2"], "2"), "Cmd+Z: Take 2 is outlined, and the Frame readout's total is 2")
    in_sight(app, ev, "Cmd+Z")
    ev.shot("undone")
    redo(app)
    ev.equal(takes_state(app), (["1"], "1"), "Cmd+Shift+Z: Take 1 is outlined, and the total is 1")
    in_sight(app, ev, "Cmd+Shift+Z")


@check("points-27")
def points_27(app, midi, ev):
    two_takes(app)
    undo(app)
    ev.equal(takes_state(app), (["1"], "1"), "The first Cmd+Z: Take 1 is outlined, and the Frame readout's total is 1")
    undo(app)
    ev.equal(outlined(rec.take_rows(app)), ["0"], "The second: “Before recording” is outlined")


@check("points-28")
def points_28(app, midi, ev):
    rec.ports(app)
    ev.equal(rec.many_takes(app, 21), 21, "(21 takes recorded)")
    in_sight(app, ev, "Take 21 recorded")
    ev.shot("last-take")
    click_row(app, 2)
    app.wait(frames=3)
    ev.equal(outlined(rec.take_rows(app)), ["2"], "(Take 2's row clicked)")
    shown = message_after(app, lambda: app.click(name="TakesEarlier"), "Before the first take")
    ev.equal((outlined(rec.take_rows(app)), shown), (["0"], "Before the first take"),
             "◀ outlines “Before recording”, and the message line shows “Before the first take”")
    in_sight(app, ev, "◀")
    want = "Take 2 of 21: Replace, 1 frame"
    shown = message_after(app, lambda: app.click(name="TakesLater"), want)
    ev.equal((outlined(rec.take_rows(app)), shown), (["2"], want), "► outlines Take 2, and the message line shows “%s”" % want)


# ======================================================================================================================
# Transform
# ======================================================================================================================

def latch_right(app):
    """Settings › Latch › On, then Direction › Right ►."""
    setting(app, "Latch", "On")
    press(app, "Right")


def wait_blue(app, column, timeout=8.0):
    """Waits until Blue (row 1) is at a column or past it; the column it is at then."""
    until = time.time() + timeout
    while time.time() < until:
        at = blue_column(app, 1)
        if isinstance(at, int) and at >= column:
            return at
        app.wait(frames=1)
    return blue_column(app, 1)


def shift_right_latched(app):
    draw(app, "Blue", (1, 1))
    app.page("Transform")
    kind(app, "Shift")
    setting(app, "Rate", "Beat")
    latch_right(app)


@check("points-29")
def points_29(app, midi, ev):
    shift_right_latched(app)
    app.key("2")
    wait_blue(app, 3)
    app.key("f5")
    app.wait(frames=3)
    app.key("f3")
    app.wait(frames=3)
    wait_blue(app, 4)
    setting(app, "Overlap", "Over")
    reached = wait_blue(app, 6)
    setting(app, "Latch", "Off")
    app.wait(frames=3)
    ev.note("reached column %s; unlatched at column %s" % (reached, blue_column(app, 1)))
    said = undo(app)
    ev.equal(emitters(app), {(1, 1): "Blue"}, "Blue is back at column 1, row 1")
    ev.expect("Undo: transform" in said, "The message line says “Undo: transform”", said)


@check("points-30")
def points_30(app, midi, ev):
    draw(app, "Blue", (1, 1))
    app.page("Transform")
    circle(app, "Red")
    kind(app, "Shift")
    setting(app, "Rate", "Beat")
    latch_right(app)
    wait_blue(app, 3)
    draw(app, "Red", (8, 8))
    app.wait(frames=2)
    at = blue_column(app, 1)
    red = colour_at(app, 8, 8)
    wait_blue(app, 6)
    setting(app, "Latch", "Off")
    app.wait(frames=3)
    ev.note("Blue at column %s when Red (%s) was drawn, at %s when unlatched" % (at, red, blue_column(app, 1)))
    undo(app)
    # a beat can fall between the click and the reading: then Blue was one column earlier
    first = emitters(app)
    column = blue_column(app, 1)
    ev.expect(at in (3, 4) and column in (at - 1, at) and first == {(column, 1): "Blue", (8, 8): "Red"},
              "The first Cmd+Z: Blue is where it was when Red was drawn (column 3 or 4), and Red is still there", first)
    undo(app)
    second = emitters(app)
    ev.equal(second, {(column, 1): "Blue"}, "The second: Red is gone, and Blue stays where it is")
    undo(app)
    ev.equal(emitters(app), {(1, 1): "Blue"}, "The third: Blue is at column 1, row 1")


@check("points-31")
def points_31(app, midi, ev):
    shift_right_latched(app)
    wait_blue(app, 3)
    setting(app, "Latch", "Off")
    app.wait(frames=3)
    ended = blue_column(app, 1)
    latch_right(app)
    wait_blue(app, ended + 2)
    setting(app, "Latch", "Off")
    app.wait(frames=3)
    ev.note("the first run ended at column %s, the second at %s" % (ended, blue_column(app, 1)))
    undo(app)
    ev.equal(emitters(app), {(ended, 1): "Blue"}, "Blue is back where the first run ended")


def drag_random(app, frm, to):
    """Drags Random count's knob, over about a second; the value it ends on."""
    track = app.one(name="unity-drag-container", within={"name": "RandomCount"})["rect"]
    knob = app.one(name="unity-dragger", within={"name": "RandomCount"})["rect"]
    y = track[1] + track[3] / 2
    at = lambda value: track[0] + knob[2] / 2 + value / 64.0 * (track[2] - knob[2])
    app.drag({"x": at(frm), "y": y}, {"x": at(to), "y": y}, frames=60, holdFrames=2)
    app.wait(frames=5)
    return app.text("RandomCountValue")


def random_recorded(app):
    app.page("Transform")
    kind(app, "Random")
    setting(app, "Rec results", "On")
    return drag_random(app, 0, 30)


@check("points-32")
def points_32(app, midi, ev):
    first = random_recorded(app)
    ev.expect((frame_readout(app), app.readouts().get("EMITTERS")) == ("2 / 2", first) and 25 <= int(first) <= 35,
              "After the first drag the Frame readout shows 2 / 2, and Emitters the number in Random count's value box",
              "%s, Emitters %s, count %s" % (frame_readout(app), app.readouts().get("EMITTERS"), first))
    second = drag_random(app, int(first), 50)
    ev.expect((frame_readout(app), app.readouts().get("EMITTERS")) == ("3 / 3", second) and 45 <= int(second) <= 55,
              "After the second it shows 3 / 3, and Emitters the new number",
              "%s, Emitters %s, count %s" % (frame_readout(app), app.readouts().get("EMITTERS"), second))


@check("points-33")
def points_33(app, midi, ev):
    random_recorded(app)
    ev.equal(frame_readout(app), "2 / 2", "(2 / 2 after the drag)")
    said = undo(app)
    ev.equal((frame_readout(app), emitters(app)), ("1 / 1", {}), "The Frame readout shows 1 / 1 and the grid is empty")
    ev.note("the message line: %r" % said)


# ======================================================================================================================
# Sound
# ======================================================================================================================

def volumes(app, midi, *values):
    """The monitor as Out, F5, then Blue's Volume dragged to each value; a mark once all is quiet."""
    out_monitor(app)
    sound_page(app)
    for v in values:
        drag_slider(app, BLUE_VOLUME, v)
    wait_quiet(midi, 0)
    return midi.mark()


@check("points-34")
def points_34(app, midi, ev):
    m = volumes(app, midi, 100, 60)
    said = undo(app)
    got = wait_quiet(midi, m)
    ev.expect("Undo: Blue volume" in said, "The message line says “Undo: Blue volume”", said)
    ev.equal((value_text(app, BLUE_VOLUME), got), ("100", [cc_text(40, 100)]), "Blue's Volume reads 100, and CC 40 = 100 arrives")


@check("points-35")
def points_35(app, midi, ev):
    m = volumes(app, midi, 60)
    undo(app)
    got = wait_quiet(midi, m, quiet=0.6)
    ev.expect(value_text(app, BLUE_VOLUME) == "-" and knob_at_left(app, BLUE_VOLUME),
              "Blue's Volume reads “-”, its knob at the left", value_text(app, BLUE_VOLUME))
    ev.equal(got, [], "Nothing arrives at the monitor")


@check("points-36")
def points_36(app, midi, ev):
    volumes(app, midi, 100, 60)
    undo(app)
    wait_quiet(midi, 0)
    m = midi.mark()
    said = redo(app)
    got = wait_quiet(midi, m)
    ev.expect("Redo: Blue volume" in said, "The message line says “Redo: Blue volume”", said)
    ev.equal((value_text(app, BLUE_VOLUME), got), ("60", [cc_text(40, 60)]), "Blue's Volume reads 60, and CC 40 = 60 arrives")


@check("points-37")
def points_37(app, midi, ev):
    volumes(app, midi, 60)
    app.click(name="Sound%d" % BLUE_VOLUME, button="right")
    app.wait(frames=4)
    ev.equal(value_text(app, BLUE_VOLUME), "-", "(right-clicked: “-”)")
    m = midi.mark()
    undo(app)
    got = wait_quiet(midi, m)
    ev.equal((value_text(app, BLUE_VOLUME), got), ("60", [cc_text(40, 60)]), "Blue's Volume reads 60, and CC 40 = 60 arrives")


@check("points-38")
def points_38(app, midi, ev):
    volumes(app, midi, 60)
    drag_slider(app, RED_VOLUME, 70)
    app.click(name="UnsetAll")
    app.wait(frames=4)
    ev.equal((value_text(app, BLUE_VOLUME), value_text(app, RED_VOLUME)), ("-", "-"), "(Unset all: both read “-”)")
    wait_quiet(midi, 0)
    m = midi.mark()
    said = undo(app)
    got = wait_quiet(midi, m)
    ev.expect("Undo: Unset all" in said, "The message line says “Undo: Unset all”", said)
    ev.equal((value_text(app, BLUE_VOLUME), value_text(app, RED_VOLUME), sorted(got)),
             ("60", "70", sorted([cc_text(40, 60), cc_text(56, 70)])),
             "Blue's Volume reads 60 and Red's 70; CC 40 = 60 and CC 56 = 70 arrive")


@check("points-39")
def points_39(app, midi, ev):
    app.click_cell(1, 1)
    sound_page(app)
    app.click(name="UnsetAll")
    app.wait(frames=4)
    said = undo(app)
    app.key("f1")
    app.wait(frames=3)
    ev.equal(emitters(app), {}, "The Blue emitter is gone: Cmd+Z took back the drawing")
    ev.note("the message line: %r" % said)


@check("points-40")
def points_40(app, midi, ev):
    app.click_cell(1, 1)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 60)
    undo(app)
    ev.equal((value_text(app, BLUE_VOLUME), emitters(app)), ("-", {(1, 1): "Blue"}),
             "The first Cmd+Z: Blue's Volume reads “-”, and the Blue emitter is still there")
    undo(app)
    ev.equal(emitters(app), {}, "The second: the emitter is gone")


@check("points-41")
def points_41(app, midi, ev):
    five_frames(app, ev)
    play_looping(app, ev)
    wait_frame(app, 2)
    drag_slider(app, BLUE_VOLUME, 30, frames=6, settle=0.05)
    m = midi.mark()
    at = frame_readout(app)
    app.click(name="Stop")
    app.wait(seconds=0.5)
    got = [v for _, v in cc40(midi, m)]
    ev.note("stopped on frame %s" % at)
    ev.equal((got[-1:], value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME)), ([60], "60", True),
             "CC 40 = 60 arrives, and Blue's Volume reads 60, highlighted (frame 1 sets it)")


# ======================================================================================================================
# A key with Ctrl, and what's already empty
# ======================================================================================================================

@check("points-42")
def points_42(app, midi, ev):
    open_keys(app)
    click_key(app, "PlaybackTap")
    seen = capture(app, "ctrl+9")
    says(ev, seen, "Keys can't use Ctrl on the Mac (hold Cmd instead), so Tap stays P")
    ev.expect(key_text(app, "PlaybackTap") == "P" and "key--changed" not in key_classes(app, "PlaybackTap"),
              "Tap's key reads P, not amber", key_text(app, "PlaybackTap"))


@check("points-43")
def points_43(app, midi, ev):
    app.click_cell(1, 1)
    app.key("k")
    app.wait(frames=3)
    want = "This frame is already empty"
    seen = app.key("l", watch=["Message"], watchFrames=20)["watched"]["Message"]
    ev.expect(want in seen, "For L the message line says “%s”" % want, seen)
    said = undo(app)
    ev.equal((frame_readout(app), emitters(app)), ("1 / 1", {(1, 1): "Blue"}),
             "Cmd+Z takes the new frame back: the Frame readout shows 1 / 1")
    ev.note("the message line: %r" % said)


ONE_EMPTY = "There's only one frame, and it's empty"


def cleared_only_frame(app):
    app.click_cell(1, 1)
    app.key("l")
    app.wait(frames=3)


def blue_back(app, ev):
    said = undo(app)
    ev.expect(emitters(app) == {(1, 1): "Blue"} and "Undo: Clear frame" in said,
              "Cmd+Z brings Blue back (“Undo: Clear frame”)", "%r, said %r" % (emitters(app), said))


@check("points-44")
def points_44(app, midi, ev):
    cleared_only_frame(app)
    seen = app.key("backspace", watch=["Message"], watchFrames=20)["watched"]["Message"]
    ev.expect(ONE_EMPTY in seen, "For Backspace the message line says “%s”" % ONE_EMPTY, seen)
    blue_back(app, ev)


@check("points-45")
def points_45(app, midi, ev):
    cleared_only_frame(app)
    seen = app.click(name="DeleteAll", watch=["Message"], watchFrames=20)["watched"]["Message"]
    ev.expect(ONE_EMPTY in seen, "For Delete all frames the message line says “%s”" % ONE_EMPTY, seen)
    blue_back(app, ev)
