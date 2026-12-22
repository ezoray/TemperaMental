"""The record area's checks, sections mac-record-replace, mac-record-overdub and mac-record-start (draft
Docs/test-plan/drafts/record.json). Shared steps in record_helpers.py."""

import time

from drive import SENDER, KEYS, MONITOR, now_ns
from plan import check
from common import out_monitor, colour_at, emitters
from record_helpers import (CONTROL, ports, record_page, fkey, trigger, mode, start_from, length, count_in, touch_starts,
                            quantise, loop, title, state, poll, wait_title, wait_state, wait_take, watch, readout, classes,
                            enabled, record_lit, set_tempo, frame_total, log_texts, in_order, draw, tempera_place,
                            tempera_remove, tempera_select, on_at, off_at, next_dot, take_rows, no_takes_text)
import record_helpers as rh


def during_beat(app, n, timeout=3.0):
    return poll(app, lambda: readout(app, "BEAT"), lambda b: b == str(n), timeout)


def during_frame(app, shown, timeout=3.0):
    return poll(app, lambda: readout(app, "FRAME"), lambda f: f == shown, timeout)


def key(app, *names):
    for n in names:
        app.key(n)
        app.wait(frames=3)


def now_take(app, n=None):
    """Step 1 and the Record page with Trigger › Now (and a length)."""
    ports(app)
    record_page(app)
    trigger(app, "Now")
    if n:
        length(app, n)


def sequencer(app):
    return app.get("FrameSequenceManager:State")


# ---- mac-record-replace ----

@check("record-105")
def replace_frame_a_beat(app, midi, ev):
    now_take(app)
    app.key("y")
    seen = watch(app, lambda: readout(app, "FRAME"), 60 / 128 * 3 - 0.1)
    ev.expect(in_order(seen, ["1 / 1", "2 / 2", "3 / 3"]), "The Frame readout goes 1 / 1, 2 / 2, 3 / 3, a frame added each beat",
              repr(seen))


@check("record-106")
def replace_grid_live(app, midi, ev):
    now_take(app)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    t = now_ns()
    tempera_place(midi, 1, 1)
    shown = poll(app, lambda: colour_at(app, 1, 1), lambda c: c == "Blue", 1.0)
    ms = round((now_ns() - t) / 1e6)
    ev.expect(shown == "Blue" and ms < 200, "Blue appears at column 1, row 1 on the grid as soon as it's sent",
              "%s after %d ms" % (shown, ms))


@check("record-107")
def replace_sends_nothing(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    key(app, "k")
    draw(app, "Red", 3, 1)
    key(app, "z")
    record_page(app)
    start_from(app, "Keep")
    trigger(app, "Now")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.key("y")
    wait_state(app, "Recording", 1.0)
    app.wait(seconds=60 / 128 * 3)
    ev.equal(state(app), "Recording", "(still recording)")
    ev.equal(midi.texts(m), [], "The monitor gets nothing while it records (frame 2's Red isn't sent)")


def first_beat_place(app, midi, n, extra=None):
    now_take(app, n)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_place(midi, 1, 1)
    if extra:
        extra()
    wait_take(app, 6.0)


@check("record-108")
def replace_placement_event(app, midi, ev):
    first_beat_place(app, midi, 2)
    key(app, "z")
    ev.equal(readout(app, "EVENTS"), "1", "The Events readout shows 1")
    ev.equal(emitters(app), {}, "… and the grid is empty (the frame starts clear)")
    ev.equal(colour_at(app, 1, 1), None, "(the grid shows nothing at column 1, row 1)")


@check("record-109")
def replace_next_frame_start(app, midi, ev):
    first_beat_place(app, midi, 2)
    key(app, "z", "c")
    ev.equal(colour_at(app, 1, 1), "Blue", "Frame 2 shows Blue at column 1, row 1")
    ev.equal(readout(app, "EVENTS"), "0", "… and the Events readout shows 0")


@check("record-110")
def replace_removal(app, midi, ev):
    now_take(app, 4)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_place(midi, 1, 1)
    during_beat(app, 2)
    tempera_remove(midi, 1, 1)
    wait_take(app, 6.0)
    key(app, "z", "c", "c")
    ev.equal([readout(app, "FRAME"), emitters(app)], ["3 / 4", {}], "Frame 3's grid is empty")
    key(app, "x")
    ev.equal([colour_at(app, 1, 1), readout(app, "EVENTS")], ["Blue", "1"],
             "Frame 2 (press X) shows Blue at column 1, row 1 with Events 1")


@check("record-111")
def replace_select(app, midi, ev):
    now_take(app, 2)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_select(midi, "Red")
    time.sleep(0.02)
    tempera_place(midi, 1, 1)
    wait_take(app, 6.0)
    key(app, "z")
    ev.equal(readout(app, "EVENTS"), "2", "The Events readout shows 2")
    key(app, "c")
    ev.equal(colour_at(app, 1, 1), "Red", "Frame 2 (press C) shows Red at column 1, row 1")


@check("record-112")
def replace_repeat_once(app, midi, ev):
    now_take(app, 2)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    t = now_ns() + 20_000_000
    tempera_place(midi, 1, 1, at=t)
    tempera_place(midi, 1, 1, at=t + 100_000_000)
    wait_take(app, 6.0)
    key(app, "z")
    ev.equal(readout(app, "EVENTS"), "1", "The Events readout shows 1")


@check("record-113")
def replace_adds_frames(app, midi, ev):
    ports(app)
    key(app, "k", "k", "z")
    record_page(app)
    trigger(app, "Now")
    length(app, 4)
    app.key("y")
    wait_take(app, 6.0)
    ev.equal(frame_total(app), "4", "The Frame readout's total is 4")


@check("record-114")
def replace_middle(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    key(app, "k")
    draw(app, "Red", 3, 1)
    key(app, "k")
    draw(app, "Yellow", 5, 1)
    key(app, "x")
    record_page(app)
    trigger(app, "Now")
    length(app, 1)
    app.key("y")
    wait_take(app, 4.0)
    key(app, "z")
    f1 = emitters(app)
    key(app, "c")
    f2 = emitters(app)
    key(app, "c")
    f3 = emitters(app)
    ev.equal([f1, f2, f3], [{(1, 1): "Blue"}, {}, {(5, 1): "Yellow"}],
             "Frame 1 still shows Blue; frame 2 (press C) is empty; frame 3 still shows Yellow")
    ev.equal(frame_total(app), "3", "The total stays 3")


@check("record-115")
def replace_message(app, midi, ev):
    now_take(app, 2)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    t = now_ns() + 10_000_000
    tempera_place(midi, 1, 1, at=t)
    tempera_place(midi, 2, 1, at=t + 100_000_000)
    wait_take(app, 6.0)
    lines = log_texts(app)
    ev.expect(in_order(lines, ["Recording", "Recorded 2 frames, 2 events", "Take 1: Replace, 2 frames"]),
              "The log has “Recording”, then “Recorded 2 frames, 2 events”, then “Take 1: Replace, 2 frames”", repr(lines[-8:]))


@check("record-116")
def replace_one_frame(app, midi, ev):
    now_take(app, 1)
    app.key("y")
    wait_take(app, 4.0)
    lines = log_texts(app)
    ev.expect("Take 1: Replace, 1 frame" in lines, "The log (Setup › Log) has “Take 1: Replace, 1 frame”", repr(lines[-5:]))


@check("record-117")
def replace_ends_on_beat(app, midi, ev):
    ports(app)
    set_tempo(app, 60)
    record_page(app)
    trigger(app, "Now")
    length(app, 2)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    t0 = int(app.get("FrameSequenceManager:RecordingSession")["StartTimestamp"]) * 100
    tempera_place(midi, 1, 1, at=t0 + 2_200_000_000)
    wait_take(app, 6.0)
    app.wait(seconds=max(0, (t0 + 2_400_000_000 - now_ns()) / 1e9))
    lines = log_texts(app)
    ev.expect("Recorded 2 frames, 0 events" in lines, "The placement isn't recorded: the log has “Recorded 2 frames, 0 events”",
              repr([l for l in lines if l.startswith("Recorded")]))


@check("record-118")
def replace_playback_finishes(app, midi, ev):
    now_take(app, 2)
    app.key("y")
    seen = watch(app, lambda: app.status(), 60 / 128 * 2 + 0.6)
    play_text = app.text("PlayPause")
    # The take's message and “Playback Finished” come in the same frame, so the line only ever shows the second; the
    # order is read from Setup › Log, which keeps both.
    log = rh.log_texts(app)
    ev.note("message line seen: %r; the Log's last lines %r" % (seen, log[-6:]))
    ev.expect(in_order(log, ["Take 1: Replace, 2 frames", "Playback Finished"]) or
              in_order(log, ["Recorded 2 frames, 0 events", "Playback Finished"]),
              "The message line shows “Playback Finished” after the take's message (order read from the Log)", repr(log[-6:]))
    ev.equal(play_text, "► Play", "… and ► Play shows Play")


@check("record-119")
def replace_loop_goes_on(app, midi, ev):
    now_take(app, 2)
    loop(app, True)
    app.key("y")
    seen = watch(app, lambda: (title(app), readout(app, "FRAME")), 60 / 128 * 4 + 0.2)
    after = []
    ended = False
    for t, f in seen:
        if ended:
            after.append(f)
        if t == "Recording beat 2 of 2":
            ended = True
    ev.expect(any(t.startswith("Recording beat 2 of 2") for t, _ in seen) and in_order([f for f in after], ["1 / 2", "2 / 2"]) and
              sequencer(app) == "Playing",
              "After “Recording beat 2 of 2” the take ends and playback goes on: the Frame readout shows 1 / 2, then 2 / 2", repr(seen))


@check("record-120")
def replace_pause_ends(app, midi, ev):
    now_take(app)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    app.wait(seconds=60 / 128 * 2)
    app.key("space")
    app.wait(frames=4)
    ev.expect(not record_lit(app) and state(app) == "Idle", "● Record goes back to normal",
              "%s, %r" % (state(app), classes(app, "RecordTransport")))
    msg = app.status()
    lines = log_texts(app)
    ev.equal(msg, "Playback Paused", "The message line shows “Playback Paused”")
    ev.expect("Take 1: Replace, 2 frames" in lines or "Take 1: Replace, 3 frames" in lines,
              "… and the log has “Take 1: Replace, 2 frames” (or 3)", repr([l for l in lines if l.startswith("Take")]))


@check("record-121")
def replace_stop_ends(app, midi, ev):
    now_take(app)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    app.wait(seconds=60 / 128 * 2)
    app.key("b")
    app.wait(frames=4)
    ev.expect(not record_lit(app), "● Record goes back to normal", classes(app, "RecordTransport"))
    ev.equal(wait_title(app, "Ready", 1.0), "Ready", "Status shows “Ready”")
    rows = take_rows(app)
    ev.expect(any(r[1] == "Take 1" for r in rows), "The take is in Takes", repr(rows))


def play_start_ns(app):
    """When the current playback's last beat came (the metronome's), in ns."""
    return int(app.get("MetronomeManager:beatTimestamp")) * 100


@check("record-122")
def punch_in_keeps_start(app, midi, ev):
    ports(app)
    set_tempo(app, 30)
    app.click_cell(1, 1)
    key(app, "k")
    draw(app, "Red", 3, 1)
    key(app, "z")
    record_page(app)
    trigger(app, "Touch")
    touch_starts(app, "At the press")
    loop(app, True)
    app.key("space")
    app.wait(frames=2)
    t_frame1 = play_start_ns(app)
    app.key("y")
    tempera_place(midi, 3, 3, at=t_frame1 + 1_000_000_000)
    wait_state(app, "Recording", 2.0)
    during_frame(app, "2 / 2", 3.0)
    app.wait(seconds=0.3)
    key(app, "y", "b", "b", "z")
    ev.equal(emitters(app), {(1, 1): "Blue"}, "Frame 1 still shows Blue at column 1, row 1")
    ev.equal(readout(app, "EVENTS"), "1", "… and its Events readout shows 1")


@check("record-123")
def punch_in_keeps_events(app, midi, ev):
    ports(app)
    set_tempo(app, 30)
    key(app, "k", "z")
    record_page(app)
    mode(app, "Overdub")
    trigger(app, "Touch")
    touch_starts(app, "At the press")
    loop(app, True)
    app.key("space")
    app.wait(frames=2)
    t1 = play_start_ns(app)
    app.key("y")
    tempera_place(midi, 1, 1, at=t1 + 500_000_000)
    wait_state(app, "Recording", 2.0)
    app.wait(seconds=0.2)
    key(app, "y", "b", "b")
    first = (state(app), emitters(app))
    mode(app, "Replace")
    key(app, "z", "space")
    app.wait(frames=2)
    t2 = play_start_ns(app)
    app.key("y")
    tempera_place(midi, 2, 1, at=t2 + 1_500_000_000)
    wait_state(app, "Recording", 3.0)
    during_frame(app, "2 / 2", 3.0)
    app.wait(seconds=0.3)
    key(app, "y", "b", "b", "z")
    ev.equal(readout(app, "EVENTS"), "2", "Frame 1's Events readout shows 2 (the earlier placement is kept with the new one)")
    ev.note("after the overdub: %r" % (first,))


@check("record-124")
def replace_loop_runs_past(app, midi, ev):
    ports(app)
    key(app, "k", "z")
    record_page(app)
    trigger(app, "Now")
    loop(app, True)
    app.key("space")
    during_frame(app, "2 / 2", 2.0)
    app.key("y")
    seen = watch(app, lambda: readout(app, "FRAME"), 60 / 128 * 2 + 0.2)
    ev.expect(in_order(seen, ["3 / 3", "4 / 4"]) and "1 / 2" not in seen and "1 / 3" not in seen,
              "The Frame readout shows 3 / 3, then 4 / 4: frames are added rather than going back to frame 1", repr(seen))


@check("record-125")
def replace_forwards_in_reverse(app, midi, ev):
    ports(app)
    key(app, "k", "k")
    fkey(app, "f2")
    app.seg("DirectionSeg", "Reverse")
    app.seg("LoopSeg", "On")
    record_page(app)
    trigger(app, "Now")
    app.key("space")
    during_frame(app, "2 / 3", 3.0)
    app.key("y")
    seen = watch(app, lambda: readout(app, "FRAME"), 60 / 128 * 2 + 0.2)
    nums = [int(f.split("/")[0]) for f in seen if f]
    ev.expect(in_order([f.split(" /")[0] for f in seen], ["3", "4"]) and nums == sorted(nums),
              "The Frame readout goes up (3, then 4), not down", repr(seen))


@check("record-126")
def replace_readouts_live(app, midi, ev):
    now_take(app)
    rh.set_tempo(app, 30)    # beat 1 lasts 2 s
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_place(midi, 1, 1)
    midi.note_on(SENDER, 62, 100, 1)
    seen = watch(app, lambda: tuple(app.readouts().get(r) for r in ("BEAT", "EVENTS", "NOTES")), 1.2)
    ev.expect(any(b == "1" and e == "1" and n == "1" for b, e, n in seen),
              "While beat 1 lasts, the Events readout shows 1 and Notes 1", repr(seen))


@check("record-127")
def replace_keeps_sound(app, midi, ev):
    ports(app)
    fkey(app, "f5")
    app.seg("PerFrameSeg", "On")
    if app.seg_value("SoundSectionSeg") != "Effects":
        app.seg("SoundSectionSeg", "Effects")
    app.wait(frames=3)
    s = app.one(type="SliderInt", within={"name": "Sound64"})
    x, y, w, h = s["rect"]
    app.click(x=x + w * 0.75, y=y + h / 2)
    app.wait(frames=3)
    before = app.one(cls="sound-value", within={"name": "Sound64"})
    record_page(app)
    trigger(app, "Now")
    length(app, 1)
    app.key("y")
    wait_take(app, 4.0)
    fkey(app, "f5")
    app.wait(frames=3)
    after = app.one(cls="sound-value", within={"name": "Sound64"})
    ev.expect(after.get("text") == before.get("text") and after.get("text") not in (None, "-") and
              "sound-value--this" in after["cls"].split(),
              "Frame 1's Filter cutoff still shows its value as this frame's change",
              "before %r %s; after %r %s" % (before.get("text"), before["cls"], after.get("text"), after["cls"]))


# ---- mac-record-overdub ----

def overdub_now(app, frames=2, blue_first=False, red_second=False, loop_on=False, n=None):
    ports(app)
    if blue_first:
        app.click_cell(1, 1)
    for k in range(frames - 1):
        key(app, "k")
        if red_second and k == 0:
            draw(app, "Red", 3, 1)
    key(app, "z")
    record_page(app)
    mode(app, "Overdub")
    trigger(app, "Now")
    if n:
        length(app, n)
    if loop_on:
        loop(app, True)


@check("record-128")
def overdub_plays(app, midi, ev):
    overdub_now(app, blue_first=True, red_second=True)
    app.wait(seconds=0.3)
    m = midi.mark()
    t_y = now_ns()
    app.key("y")
    app.wait(seconds=60 / 128 * 1.5)
    got = midi.since(m)
    texts = [x.text for x in got]
    ev.expect(in_order(texts, ["CC 12 = 0 ch1", "CC 10 = 1 ch1", "CC 11 = 16 ch1"]),
              "The monitor gets frame 2's change: CC 12 = 0, CC 10 = 1, CC 11 = 16 on channel 1", repr(texts))
    first = rh.first(got, "CC 12 = 0 ch1")
    ms = round((first.t - t_y) / 1e6) if first else None
    ev.expect(first is not None and 300 <= ms <= 700, "… on the second beat (about 469 ms after Y at 128 BPM)",
              "%s ms after Y was sent" % ms)


@check("record-129")
def overdub_to_frame_playing(app, midi, ev):
    overdub_now(app)
    app.key("y")
    during_frame(app, "2 / 2", 2.0)
    tempera_place(midi, 1, 1)
    app.wait(frames=3)
    key(app, "b", "b", "z", "c")
    ev.equal(readout(app, "EVENTS"), "1", "Frame 2's Events readout shows 1")
    key(app, "x")
    ev.equal(readout(app, "EVENTS"), "0", "Frame 1's (press X) shows 0")


@check("record-130")
def overdub_no_select(app, midi, ev):
    overdub_now(app)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_select(midi, "Red")
    app.wait(frames=3)
    key(app, "b", "b", "z")
    ev.equal(readout(app, "EVENTS"), "0", "Frame 1's Events readout shows 0")


@check("record-131")
def overdub_select_then_place(app, midi, ev):
    overdub_now(app)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_select(midi, "Red")
    time.sleep(0.02)
    tempera_place(midi, 1, 1)
    app.wait(frames=3)
    key(app, "b", "b", "z")
    ev.equal(readout(app, "EVENTS"), "1", "Frame 1's Events readout shows 1 (the placement; the select isn't added)")


@check("record-132")
def overdub_echo(app, midi, ev):
    overdub_now(app, blue_first=True)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_place(midi, 1, 1)
    app.wait(frames=3)
    app.key("y")
    wait_state(app, "Idle", 2.0)
    app.wait(frames=3)
    rows = take_rows(app)
    lines = log_texts(app)
    ev.expect("Overdubbed 0 events" in lines, "The log has “Overdubbed 0 events”", repr(lines[-5:]))
    ev.expect(rows and rows[-1][2] == "Overdub, 0 events", "… and Takes' new row reads “Overdub, 0 events”", repr(rows))


@check("record-133")
def overdub_layers(app, midi, ev):
    overdub_now(app, loop_on=True)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_place(midi, 1, 1)
    during_frame(app, "2 / 2", 2.0)
    during_frame(app, "1 / 2", 2.0)
    tempera_place(midi, 2, 1)
    app.wait(frames=3)
    key(app, "y", "b", "b", "z")
    ev.equal(readout(app, "EVENTS"), "2", "Frame 1's Events readout shows 2")


@check("record-134")
def overdub_ends_with_playback(app, midi, ev):
    overdub_now(app)
    app.key("y")
    seen = watch(app, lambda: app.status(), 60 / 128 * 3)
    rows = take_rows(app)
    lines = log_texts(app)
    ev.expect("Playback Finished" in seen, "After frame 2 the message line shows “Playback Finished”", repr(seen))
    ev.expect("Overdubbed 0 events" in lines, "… the log has “Overdubbed 0 events”", repr(lines[-5:]))
    ev.expect(any(r[2] == "Overdub, 0 events" for r in rows), "… and Takes lists “Overdub, 0 events”", repr(rows))


@check("record-135")
def overdub_length(app, midi, ev):
    overdub_now(app, frames=4, loop_on=True, n=2)
    app.key("y")
    seen = watch(app, lambda: (title(app), readout(app, "FRAME")), 60 / 128 * 4)
    ready = [i for i, (t, f) in enumerate(seen) if t == "Ready"]
    later = [f for t, f in seen[ready[0]:]] if ready else []
    ev.expect(ready and in_order(later, ["3 / 4", "4 / 4"]),
              "Status shows “Ready” after two beats while the Frame readout goes on to 3 / 4 and 4 / 4", repr(seen))


@check("record-136")
def overdub_one_event(app, midi, ev):
    overdub_now(app)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_place(midi, 1, 1)
    app.wait(frames=3)
    app.key("y")
    wait_state(app, "Idle", 2.0)
    app.wait(frames=3)
    rows = take_rows(app)
    ev.expect(rows and rows[-1][2] == "Overdub, 1 event", "Takes' new row reads “Overdub, 1 event”", repr(rows))


@check("record-137")
def overdub_removal(app, midi, ev):
    overdub_now(app, blue_first=True)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_remove(midi, 1, 1)
    app.wait(frames=3)
    key(app, "y", "b", "b", "z")
    ev.equal(emitters(app), {(1, 1): "Blue"}, "Frame 1 still shows Blue at its start")
    ev.equal(readout(app, "EVENTS"), "1", "… and its Events readout shows 1")


# ---- mac-record-start ----

def armed(app, trig=None, setup=None):
    ports(app)
    record_page(app)
    if trig:
        trigger(app, trig)
    if setup:
        setup(app)
    app.key("y")
    app.wait(frames=3)


@check("record-138")
def start_play_begins(app, midi, ev):
    armed(app, "Start")
    app.key("space")
    shown = wait_title(app, "Recording beat 1", 0.5)
    ev.equal(shown, "Recording beat 1", "Status shows “Recording beat 1” at once")
    ev.equal(app.text("RecordStatus"), "Rec Replace", "… and the status line “Rec Replace”")


@check("record-139")
def start_touch_no(app, midi, ev):
    armed(app, "Start")
    tempera_place(midi, 1, 1)
    seen = watch(app, lambda: title(app), 1.0)
    ev.equal(seen, ["Armed: waiting for Play"], "Status stays “Armed: waiting for Play”")


@check("record-140")
def touch_play_no(app, midi, ev):
    armed(app, "Touch")
    app.key("space")
    seen = watch(app, lambda: (sequencer(app), title(app)), 1.0)
    ev.expect(any(s == "Playing" for s, _ in seen), "Playback starts", repr(seen))
    ev.expect(all(t == "Armed: waiting for a touch" for _, t in seen), "… but Status stays “Armed: waiting for a touch”", repr(seen))


@check("record-141")
def touch_placement_begins(app, midi, ev):
    armed(app, "Touch", lambda a: touch_starts(a, "At the press"))
    tempera_place(midi, 1, 1)
    shown = wait_title(app, "Recording beat 1", 0.6)
    ev.equal(shown, "Recording beat 1", "Status shows “Recording beat 1”")
    lines = log_texts(app)
    ev.expect("Recording" in lines, "… and the log has “Recording”", repr(lines[-5:]))


@check("record-142")
def select_not_touch(app, midi, ev):
    armed(app, "Touch")
    tempera_select(midi, "Red")
    seen = watch(app, lambda: title(app), 1.0)
    ev.equal(seen, ["Armed: waiting for a touch"], "Status stays “Armed: waiting for a touch”")


def keep_touch_blue(app):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    start_from(app, "Keep")
    trigger(app, "Touch")
    app.key("y")
    app.wait(frames=3)


@check("record-143")
def shown_placement_not_touch(app, midi, ev):
    keep_touch_blue(app)
    tempera_place(midi, 1, 1)
    seen = watch(app, lambda: title(app), 1.0)
    ev.equal(seen, ["Armed: waiting for a touch"], "Status stays “Armed: waiting for a touch”")


@check("record-144")
def removal_not_touch(app, midi, ev):
    keep_touch_blue(app)
    tempera_remove(midi, 1, 1)
    seen = watch(app, lambda: title(app), 1.0)
    ev.equal(seen, ["Armed: waiting for a touch"], "Status stays “Armed: waiting for a touch”")


@check("record-145")
def note_is_touch(app, midi, ev):
    armed(app, "Touch", lambda a: touch_starts(a, "At the press"))
    midi.note_on(SENDER, 62, 100, 1)
    ev.equal(wait_title(app, "Recording beat 1", 0.6), "Recording beat 1", "Status shows “Recording beat 1”")


@check("record-146")
def either_play(app, midi, ev):
    armed(app)
    app.key("space")
    ev.equal(wait_title(app, "Recording beat 1", 0.6), "Recording beat 1", "Status shows “Recording beat 1”")


@check("record-147")
def either_touch(app, midi, ev):
    armed(app, None, lambda a: touch_starts(a, "At the press"))
    tempera_place(midi, 1, 1)
    ev.equal(wait_title(app, "Recording beat 1", 0.6), "Recording beat 1", "Status shows “Recording beat 1”")


@check("record-148")
def now_at_once(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    r = app.key("y", watch=["RecordStatusTitle"], watchFrames=4)
    first_title = title(app)    # read at once: beat 2 begins 0.47 s after the press at 128 BPM
    titles = (r.get("watched") or {}).get("RecordStatusTitle", [])
    lits = watch(app, lambda: record_lit(app), 0.8)
    shown = [t for t in list(titles) + [first_title] if str(t).startswith("Recording beat")]
    ev.equal(shown[0] if shown else first_title, "Recording beat 1", "Status shows “Recording beat 1”")
    ev.expect(lits == [True] and not any("Armed" in str(t) for t in titles),
              "… and ● Record is steady red, without flashing first", "lit %r; titles during the press %r" % (lits, titles))


@check("record-149")
def now_punch_in(app, midi, ev):
    ports(app)
    key(app, "k", "z")
    record_page(app)
    trigger(app, "Now")
    loop(app, True)
    app.key("space")
    during_frame(app, "2 / 2", 2.0)
    epoch = app.get("FrameSequenceManager:PlayEpoch")
    app.key("y")
    shown = poll(app, lambda: title(app), lambda t: t.startswith("Recording"), 0.4)
    seen = watch(app, lambda: readout(app, "FRAME"), 60 / 128 * 1.2)
    ev.expect(shown.startswith("Recording"), "Status shows “Recording” at once", shown)
    ev.expect(app.get("FrameSequenceManager:PlayEpoch") == epoch and in_order(seen, ["3 / 3"]) and "1 / 2" not in seen,
              "… and playback carries on without restarting", "epoch %r → %r; frames %r" % (
                  epoch, app.get("FrameSequenceManager:PlayEpoch"), seen))


@check("record-150")
def start_armed_while_playing(app, midi, ev):
    ports(app)
    key(app, "k", "z")
    record_page(app)
    trigger(app, "Start")
    loop(app, True)
    app.key("space")
    app.wait(frames=3)
    app.key("y")
    seen = watch(app, lambda: (sequencer(app), title(app)), 60 / 128 * 2)
    ev.expect(all(t == "Armed: waiting for Play" and s == "Playing" for s, t in seen[1:]),
              "Status stays “Armed: waiting for Play” while it plays", repr(seen))


def paused_on_frame_2(app, trig=None, setup=None, clock_send=False):
    ports(app)
    key(app, "k", "k", "z")
    if clock_send:
        fkey(app, "f2")
        app.seg("ClockModeSeg", "Send")
    record_page(app)
    if trig:
        trigger(app, trig)
    if setup:
        setup(app)
    app.key("space")
    during_frame(app, "2 / 3", 2.0)
    app.key("space")
    app.wait(frames=3)


@check("record-151")
def pause_start_take(app, midi, ev):
    paused_on_frame_2(app, "Start")
    key(app, "y")
    app.key("space")
    shown = wait_title(app, "Recording beat 1", 0.6)
    ev.equal([shown, readout(app, "FRAME")], ["Recording beat 1", "2 / 3"],
             "Status shows “Recording beat 1” and the Frame readout shows 2 / 3")


@check("record-152")
def pause_take_sends_start(app, midi, ev):
    paused_on_frame_2(app, "Start", clock_send=True)
    key(app, "y")
    m = midi.mark()
    app.key("space")
    app.wait(seconds=0.5)
    transport = [x.text for x in midi.since(m, clock=True) if x.text in ("Start", "Continue", "Stop")]
    ev.expect(transport[:1] == ["Start"] and "Continue" not in transport,
              "The monitor gets Start (not Continue) when Space is pressed", repr(transport))


@check("record-153")
def pause_either_take(app, midi, ev):
    paused_on_frame_2(app)
    key(app, "y")
    app.key("space")
    shown = wait_title(app, "Recording beat 1", 0.6)
    ev.equal([shown, readout(app, "FRAME")], ["Recording beat 1", "2 / 3"],
             "Status shows “Recording beat 1” and the Frame readout shows 2 / 3")


@check("record-154")
def pause_now_count_in(app, midi, ev):
    paused_on_frame_2(app, "Now", lambda a: count_in(a, "1 bar"))
    app.key("y")
    seen = watch(app, lambda: (readout(app, "BEAT"), title(app), readout(app, "FRAME")), 60 / 128 * 5)
    beats = [b for b, _, _ in seen]
    started = [f for b, t, f in seen if t.startswith("Recording")]
    ev.expect(in_order(beats, ["In 4", "In 3", "In 2", "In 1"]), "The Beat readout counts “In 4” to “In 1”", repr(seen))
    ev.expect(started and started[0] == "2 / 3", "… then the take starts with the Frame readout at 2 / 3", repr(seen))


def touch_then_stop(app, midi, stop_key, playing=True):
    ports(app)
    set_tempo(app, 30)
    if playing:
        key(app, "k", "z")
    record_page(app)
    trigger(app, "Touch")
    if playing:
        loop(app, True)
        app.key("space")
        app.wait(frames=3)
    app.key("y")
    app.wait(frames=3)
    dot, t_beat = next_dot(app, 5.0)
    t_send = t_beat + 1_500_000_000
    tempera_place(midi, 1, 1, at=t_send)
    # 50 ms after the touch: in the same frame the app can take the key first, and a touch after the pause starts a take
    while now_ns() < t_send + 50_000_000:
        time.sleep(0.002)
    app.key(stop_key)
    return t_send


@check("record-155")
def pause_calls_punch_in_off(app, midi, ev):
    touch_then_stop(app, midi, "space")
    seen = watch(app, lambda: title(app), 1.5)
    ev.equal(seen, ["Armed: waiting for a touch"], "Status stays “Armed: waiting for a touch”")
    ev.expect(not take_rows(app), "… and no take starts (nothing new in Takes)", repr(take_rows(app)) + " / " + repr(no_takes_text(app)))


@check("record-156")
def stop_calls_punch_in_off(app, midi, ev):
    touch_then_stop(app, midi, "b")
    seen = watch(app, lambda: (title(app), sequencer(app)), 1.5)
    ev.expect(all(t == "Armed: waiting for a touch" for t, _ in seen), "Status stays “Armed: waiting for a touch”", repr(seen))
    ev.expect(all(s != "Playing" for _, s in seen), "… and playback doesn't start again", repr(seen))


@check("record-157")
def stopped_touch_still_starts(app, midi, ev):
    touch_then_stop(app, midi, "b", playing=False)
    shown = wait_title(app, "Recording beat 1", 1.0)
    ev.equal(shown, "Recording beat 1", "The take starts on the next beat anyway: Status shows “Recording beat 1”")


@check("record-158")
def frame_chosen_after_arming(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    key(app, "k")
    draw(app, "Red", 3, 1)
    key(app, "z")
    record_page(app)
    start_from(app, "Keep")
    trigger(app, "Touch")
    touch_starts(app, "At the press")
    length(app, 1)
    key(app, "y", "c")
    app.wait(seconds=0.3)
    tempera_place(midi, 4, 5)
    wait_take(app, 4.0)
    key(app, "z", "c")
    f2 = (emitters(app), readout(app, "EVENTS"))
    key(app, "x")
    f1 = emitters(app)
    ev.equal(f2, ({(3, 1): "Red"}, "1"), "Frame 2 shows Red at column 3, row 1 and its Events readout shows 1")
    ev.equal(f1, {(1, 1): "Blue"}, "Frame 1 (press X) still shows only Blue")


@check("record-159")
def drawn_after_arming(app, midi, ev):
    ports(app)
    record_page(app)
    start_from(app, "Keep")
    trigger(app, "Touch")
    touch_starts(app, "At the press")
    length(app, 1)
    key(app, "y")
    app.click_cell(7, 1)
    app.wait(seconds=0.3)
    tempera_place(midi, 1, 1)
    wait_take(app, 4.0)
    key(app, "z")
    ev.equal(emitters(app), {(7, 1): "Blue"}, "Frame 1 shows Blue at column 7, row 1 (its start)")
    ev.equal(readout(app, "EVENTS"), "1", "… and its Events readout shows 1")


@check("record-160")
def clear_frame_after_arming(app, midi, ev):
    ports(app)
    key(app, "k")
    draw(app, "Red", 3, 1)
    key(app, "z")
    record_page(app)
    trigger(app, "Touch")
    touch_starts(app, "At the press")
    length(app, 1)
    key(app, "y", "c")
    app.wait(seconds=0.3)
    tempera_place(midi, 1, 1)
    wait_take(app, 4.0)
    key(app, "z", "c")
    ev.equal(emitters(app), {}, "Frame 2 shows no Red: its start is clear")
    ev.equal(readout(app, "EVENTS"), "1", "… with the one Blue event (Events 1)")


@check("record-161")
def lit_cell_still_counts(app, midi, ev):
    ports(app)
    set_tempo(app, 30)
    app.click_cell(1, 1)
    key(app, "k", "z")
    record_page(app)
    mode(app, "Overdub")
    trigger(app, "Touch")
    touch_starts(app, "At the press")
    loop(app, True)
    app.key("space")
    app.wait(frames=3)
    app.key("y")
    during_frame(app, "2 / 2", 3.0)
    app.wait(seconds=0.3)
    tempera_place(midi, 1, 1)
    shown = poll(app, lambda: title(app), lambda t: t.startswith("Recording"), 1.0)
    ev.expect(shown.startswith("Recording"),
              "Status turns to “Recording”: the placement was a touch, though that cell was lit when Record was pressed", shown)


@check("record-162")
def waiting_touch_recorded(app, midi, ev):
    ports(app)
    set_tempo(app, 30)
    record_page(app)
    trigger(app, "Touch")
    length(app, 2)
    app.key("y")
    app.wait(frames=3)
    dot, t_beat = next_dot(app, 5.0)
    tempera_place(midi, 1, 1, at=t_beat + 1_500_000_000)
    wait_take(app, 10.0)
    key(app, "z")
    ev.equal(readout(app, "EVENTS"), "1", "Frame 1's Events readout shows 1: the touch is recorded at the start of the take, not lost")
