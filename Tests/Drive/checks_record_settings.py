"""The record area's checks, sections mac-record-settings and mac-record-timing (draft Docs/test-plan/drafts/record.json).
Shared steps in record_helpers.py."""

import time

from drive import SENDER, KEYS, MONITOR, now_ns
from plan import check
from common import out_monitor, colour_at, emitters
from record_helpers import (CONTROL, ports, record_page, fkey, trigger, mode, start_from, length, count_in, touch_starts,
                            quantise, loop, title, state, poll, wait_title, wait_state, wait_take, watch, readout, classes,
                            enabled, record_lit, set_tempo, frame_total, log_texts, in_order, draw, tempera_place, on_at,
                            off_at, next_dot, cell)
import record_helpers as rh


def seg_is(app, name, option):
    return app.seg_value(name) == option


# ---- mac-record-settings ----

@check("record-45")
def settings_start(app, midi, ev):
    record_page(app)
    rec = {n: app.seg_value(n) for n in ("RecordModeSeg", "RecordTriggerSeg", "RecordStartSeg", "RecordLengthSeg")}
    ev.equal(rec, {"RecordModeSeg": "Replace", "RecordTriggerSeg": "Either", "RecordStartSeg": "Clear", "RecordLengthSeg": "Off"},
             "Recording shows Mode Replace, Trigger Either, Start from Clear, Length Off lit")
    timing = {n: app.seg_value(n) for n in ("CountInSeg", "TouchStartSeg", "QuantiseSeg", "KeepHoldSeg")}
    ev.equal(timing, {"CountInSeg": "Off", "TouchStartSeg": "On the beat", "QuantiseSeg": "Off", "KeepHoldSeg": "On"},
             "Timing shows Count-in Off, Touch starts On the beat, Quantise Off; Voice shows Keep in take On")


@check("record-46")
def settings_message(app, midi, ev):
    record_page(app)
    trigger(app, "Touch")
    ev.equal(app.seg_value("RecordTriggerSeg"), "Touch", "Touch is lit")
    ev.equal(app.status(), "Record Touch, Replace, Clear", "The message line shows “Record Touch, Replace, Clear”")


def kept(app, ev, seg, option, what):
    record_page(app)
    app.seg(seg, option)
    app.wait(frames=3)
    app.restart()
    record_page(app)
    ev.equal(app.seg_value(seg), option, what)


@check("record-47")
def kept_overdub(app, midi, ev):
    kept(app, ev, "RecordModeSeg", "Overdub", "Mode shows Overdub lit")


@check("record-48")
def kept_now(app, midi, ev):
    kept(app, ev, "RecordTriggerSeg", "Now", "Trigger shows Now lit")


@check("record-49")
def kept_keep(app, midi, ev):
    kept(app, ev, "RecordStartSeg", "Keep", "Start from shows Keep lit")


@check("record-50")
def kept_64(app, midi, ev):
    kept(app, ev, "RecordLengthSeg", "64", "Length shows 64 lit")


def length_take(app, midi, ev, n):
    ports(app)
    set_tempo(app, 600)
    record_page(app)
    trigger(app, "Now")
    length(app, n)
    app.key("y")
    wait_take(app, 3 + n * 0.1 * 2)
    total = frame_total(app)
    lines = log_texts(app)
    want = "Take 1: Replace, %d frame%s" % (n, "" if n == 1 else "s")
    ev.equal(total, str(n), "The Frame readout's total is %d" % n)
    ev.expect(want in lines, "… and the log (Setup › Log) has “%s”" % want, repr([l for l in lines if l.startswith("Take")]))


@check("record-51")
def length_1(app, midi, ev):
    length_take(app, midi, ev, 1)


@check("record-52")
def length_2(app, midi, ev):
    length_take(app, midi, ev, 2)


@check("record-53")
def length_4(app, midi, ev):
    length_take(app, midi, ev, 4)


@check("record-54")
def length_8(app, midi, ev):
    length_take(app, midi, ev, 8)


@check("record-55")
def length_16(app, midi, ev):
    length_take(app, midi, ev, 16)


@check("record-56")
def length_32(app, midi, ev):
    length_take(app, midi, ev, 32)


@check("record-57")
def length_64(app, midi, ev):
    length_take(app, midi, ev, 64)


@check("record-58")
def length_off(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    app.wait(seconds=60 / 128 * 6)
    shown = title(app)
    ev.expect(shown in ("Recording beat 6", "Recording beat 7"),
              "Status still shows “Recording beat 6” (or 7): it hasn't stopped by itself", shown)


@check("record-59")
def length_changed_while_recording(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    length(app, 4)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    length(app, 1)
    pressed_in = readout(app, "BEAT")
    seen = watch(app, lambda: title(app), 60 / 128 * 4 + 0.5)
    lines = log_texts(app)
    ev.expect("Recording beat 4 of 4" in seen, "The take goes on to “Recording beat 4 of 4”",
              "Length › 1 pressed during beat %s; titles %r" % (pressed_in, seen))
    ev.expect("Take 1: Replace, 4 frames" in lines, "… and the log then has “Take 1: Replace, 4 frames”",
              repr([l for l in lines if l.startswith("Take")]))


def arm_texts(app, midi, presses=1, wait=0.5):
    """Presses Y (once or twice) and returns what the monitor got meanwhile."""
    m = midi.mark()
    for _ in range(presses):
        app.key("y")
        app.wait(frames=3)
    app.wait(seconds=wait)
    return midi.texts(m)


@check("record-60")
def clear_when_armed(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    app.wait(seconds=0.3)
    ev.equal(arm_texts(app, midi), ["CC 12 = 64 ch1"], "The monitor gets CC 12 = 64 on channel 1 and nothing else")


@check("record-61")
def clear_disarm_puts_back(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    app.key("y")
    app.wait(seconds=0.3)
    ev.equal(arm_texts(app, midi), ["CC 10 = 0 ch1", "CC 11 = 0 ch1"], "The monitor gets CC 10 = 0 then CC 11 = 0 on channel 1")


@check("record-62")
def send_when_armed(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    start_from(app, "Send")
    app.wait(seconds=0.3)
    ev.equal(arm_texts(app, midi), ["CC 12 = 64 ch1", "CC 10 = 0 ch1", "CC 11 = 0 ch1"],
             "The monitor gets CC 12 = 64, then CC 10 = 0 and CC 11 = 0, on channel 1")


@check("record-63")
def send_disarm_nothing(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    start_from(app, "Send")
    app.key("y")
    app.wait(seconds=0.3)
    ev.equal(arm_texts(app, midi), [], "The monitor gets nothing on the second press (the frame is already there)")


@check("record-64")
def keep_when_armed(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    start_from(app, "Keep")
    app.wait(seconds=0.3)
    ev.equal(arm_texts(app, midi), [], "The monitor gets nothing")


@check("record-65")
def keep_disarm_nothing(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    start_from(app, "Keep")
    app.wait(seconds=0.3)
    ev.equal(arm_texts(app, midi, presses=2), [], "The monitor gets nothing on either press")


@check("record-66")
def overdub_ignores_start_from(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    mode(app, "Overdub")
    app.wait(seconds=0.3)
    ev.equal(arm_texts(app, midi), [], "The monitor gets nothing")


@check("record-67")
def arm_while_playing(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    app.key("k")
    app.wait(frames=2)
    draw(app, "Red", 3, 1)
    record_page(app)
    loop(app, True)
    app.click(name="FrameStart")    # plan correction: from the last frame with Loop on, playback stops at its first beat
    app.wait(frames=3)
    app.key("space")
    app.wait(seconds=1.0)
    m = midi.mark()
    app.key("y")
    app.wait(seconds=60 / 128 * 3)
    got = midi.texts(m)
    ev.expect("CC 12 = 64 ch1" not in got, "The monitor gets no CC 12 = 64 at the press", repr(got))
    ev.expect("CC 11 = 0 ch1" in got and "CC 11 = 16 ch1" in got and app.get("FrameSequenceManager:State") == "Playing",
              "… the frames go on playing as before", "%r; playback %s" % (got, app.get("FrameSequenceManager:State")))


@check("record-68")
def clear_drawing_not_sent(app, midi, ev):
    ports(app)
    record_page(app)
    app.key("y")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click_cell(4, 4)
    app.wait(seconds=0.3)
    ev.equal(colour_at(app, 4, 4), "Blue", "Blue appears at column 4, row 4 on the grid")
    ev.equal(midi.texts(m), [], "The monitor gets nothing")


@check("record-69")
def clear_frame_change_not_sent(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    app.key("k")
    app.wait(frames=2)
    app.key("x")
    app.wait(frames=2)
    record_page(app)
    app.key("y")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.key("c")
    app.wait(seconds=0.3)
    ev.equal(readout(app, "FRAME"), "2 / 2", "The Frame readout shows 2 / 2")
    ev.equal(midi.texts(m), [], "The monitor gets nothing")


@check("record-70")
def clear_disarm_sends_drawn(app, midi, ev):
    ports(app)
    record_page(app)
    app.key("y")
    app.wait(seconds=0.3)
    app.click_cell(4, 4)
    app.wait(seconds=0.2)
    ev.equal(arm_texts(app, midi), ["CC 10 = 0 ch1", "CC 11 = 27 ch1"], "The monitor gets CC 10 = 0 then CC 11 = 27 on channel 1")


@check("record-71")
def send_drawing_sent(app, midi, ev):
    ports(app)
    record_page(app)
    start_from(app, "Send")
    app.key("y")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click_cell(4, 4)
    app.wait(seconds=0.3)
    got = midi.texts(m)
    ev.expect(got in (["CC 11 = 27 ch1"], ["CC 10 = 0 ch1", "CC 11 = 27 ch1"]),
              "The monitor gets CC 11 = 27 on channel 1 (with CC 10 = 0 before it if Blue wasn't selected)", repr(got))


@check("record-72")
def clear_after_playing(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    app.key("k")
    app.wait(frames=2)
    record_page(app)
    trigger(app, "Touch")
    app.key("y")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.key("space")
    t_space = now_ns()
    stopped = None
    until = time.time() + 60 / 128 * 2
    while time.time() < until:
        if stopped is None and app.get("FrameSequenceManager:State") != "Playing":
            stopped = now_ns()
        app.wait(frames=1)
    t_b = now_ns()
    app.key("b")
    app.wait(seconds=0.4)
    msgs = midi.since(m)
    clears = [round((x.t - t_space) / 1e6) for x in msgs if x.text == "CC 12 = 64 ch1"]
    ev.expect(bool(clears), "After the Stop the monitor gets CC 12 = 64 on channel 1",
              "CC 12 = 64 at %r ms after Space; playback stopped by itself at %s ms; B pressed at %d ms; all: %r" % (
                  clears, round((stopped - t_space) / 1e6) if stopped else None, round((t_b - t_space) / 1e6),
                  [x.text for x in msgs]))
    if stopped and clears:
        ev.note("playback ended by itself at the last frame before B; the clear came %d ms after Space" % clears[0])


def mute_red_and_send(app):
    ports(app)
    app.click_cell(1, 1)
    draw(app, "Red", 3, 1)
    fkey(app, "f2")
    app.click(name="MuteRed")
    app.wait(frames=3)
    record_page(app)
    start_from(app, "Send")


@check("record-73")
def send_muted_not_sent(app, midi, ev):
    mute_red_and_send(app)
    app.wait(seconds=0.3)
    got = arm_texts(app, midi)
    ev.equal(got, ["CC 12 = 64 ch1", "CC 10 = 0 ch1", "CC 11 = 0 ch1"],
             "The monitor gets CC 12 = 64, CC 10 = 0, CC 11 = 0 on channel 1")
    ev.expect("CC 11 = 16 ch1" not in got, "… and no CC 11 = 16", repr(got))


@check("record-74")
def send_muted_in_take(app, midi, ev):
    mute_red_and_send(app)
    trigger(app, "Now")
    length(app, 1)
    app.key("y")
    wait_take(app, 4.0)
    app.key("z")
    app.wait(frames=4)
    ev.equal(emitters(app), {(1, 1): "Blue", (3, 1): "Red"}, "(frame 1 holds Blue at column 1, row 1 and Red at column 3, row 1)")
    ev.equal(colour_at(app, 1, 1), "Blue", "The grid shows Blue at column 1, row 1")
    red = app.one(name="Cell27")["tint"]
    ev.expect(red.startswith("#ff0000") and red[-2:] != "ff", "… and Red (dimmed, muted) at column 3, row 1",
              "tint %s (Red is #ff0000ff, muted alpha 0.3)" % red)
    ev.shot("grid")


@check("record-75")
def mode_next_arm(app, midi, ev):
    ports(app)
    record_page(app)
    mode(app, "Overdub")
    trigger(app, "Now")
    app.key("y")
    shown = poll(app, lambda: app.text("RecordStatus"), lambda t: t == "Rec Overdub", 1.0)
    ev.equal(shown, "Rec Overdub", "The status line shows “Rec Overdub”")


# ---- mac-record-timing ----

@check("record-76")
def kept_count_in(app, midi, ev):
    kept(app, ev, "CountInSeg", "1 bar", "Count-in shows 1 bar lit")


@check("record-77")
def kept_touch_starts(app, midi, ev):
    kept(app, ev, "TouchStartSeg", "At the press", "Touch starts shows At the press lit")


@check("record-78")
def kept_quantise(app, midi, ev):
    kept(app, ev, "QuantiseSeg", "1/8", "Quantise shows 1/8 lit")


@check("record-79")
def touch_dims_count_in(app, midi, ev):
    record_page(app)
    trigger(app, "Touch")
    app.click(text="1 bar", within={"name": "CountInSeg"})
    app.wait(frames=3)
    ev.expect(not enabled(app, "CountInSeg") and app.seg_value("CountInSeg") == "Off",
              "Timing › Count-in is dimmed and can't be pressed",
              "enabled %r, lit %r after a click on 1 bar" % (enabled(app, "CountInSeg"), app.seg_value("CountInSeg")))
    ev.expect(enabled(app, "TouchStartSeg"), "Touch starts is enabled", enabled(app, "TouchStartSeg"))


@check("record-80")
def start_dims_touch_starts(app, midi, ev):
    record_page(app)
    trigger(app, "Start")
    ev.expect(not enabled(app, "TouchStartSeg"), "Timing › Touch starts is dimmed", enabled(app, "TouchStartSeg"))
    ev.expect(enabled(app, "CountInSeg"), "Count-in is enabled", enabled(app, "CountInSeg"))


@check("record-81")
def now_dims_touch_starts(app, midi, ev):
    record_page(app)
    trigger(app, "Now")
    ev.expect(not enabled(app, "TouchStartSeg"), "Timing › Touch starts is dimmed", enabled(app, "TouchStartSeg"))
    ev.expect(enabled(app, "CountInSeg"), "Count-in is enabled", enabled(app, "CountInSeg"))


@check("record-82")
def either_both_enabled(app, midi, ev):
    record_page(app)
    ev.equal(app.seg_value("RecordTriggerSeg"), "Either", "Trigger is Either")
    ev.expect(enabled(app, "CountInSeg") and enabled(app, "TouchStartSeg"), "… and both Timing › Count-in and Touch starts are enabled",
              "Count-in %r, Touch starts %r" % (enabled(app, "CountInSeg"), enabled(app, "TouchStartSeg")))


def beat_and_title(app, seconds):
    seen, t0 = [], time.time()
    while time.time() - t0 < seconds:
        v = (readout(app, "BEAT"), title(app))
        if not seen or seen[-1][1:] != v:
            seen.append((round(time.time() - t0, 2),) + v)
        app.wait(frames=1)
    return seen


def start_count_in(app, bars="1 bar", trig="Start"):
    ports(app)
    record_page(app)
    trigger(app, trig)
    count_in(app, bars)
    app.key("y")
    app.wait(frames=3)


@check("record-83")
def count_in_1_bar(app, midi, ev):
    start_count_in(app)
    app.key("space")
    seen = beat_and_title(app, 60 / 128 * 5 + 0.3)
    beats = [b for _, b, _ in seen]
    ev.expect(in_order(beats, ["In 4", "In 3", "In 2", "In 1", "1"]),
              "The Beat readout shows “In 4”, “In 3”, “In 2”, “In 1”, one a beat, then 1", repr(seen))
    # Status says plain "Recording" for a frame or two, until the take's first beat is counted
    at_one = [t for _, b, t in seen if b == "1" and t != "Recording"]
    ev.expect(at_one and at_one[0] == "Recording beat 1", "… as Status turns to “Recording beat 1”", repr(seen))
    first = {}
    for s, b, _ in seen:
        first.setdefault(b, s)
    times = [first[b] for b in ("In 3", "In 2", "In 1", "1") if b in first]
    gaps = [round(b - a, 2) for a, b in zip(times, times[1:])]
    ev.expect(all(abs(g - 60 / 128) < 0.15 for g in gaps), "(one a beat: 469 ms apart)", repr(gaps))


@check("record-84")
def count_in_2_bars(app, midi, ev):
    start_count_in(app, "2 bars")
    app.key("space")
    seen = beat_and_title(app, 60 / 128 * 9 + 0.3)
    beats = [b for _, b, _ in seen]
    ev.expect(in_order(beats, ["In 8", "In 7", "In 6", "In 5", "In 4", "In 3", "In 2", "In 1", "1"]),
              "The Beat readout counts down from “In 8” to “In 1”", repr(beats))
    ev.expect(any(t.startswith("Recording") for _, b, t in seen if b == "1"), "… then recording starts", repr(seen[-3:]))


@check("record-85")
def count_in_status_line(app, midi, ev):
    start_count_in(app)
    app.key("space")
    seen = watch(app, lambda: (readout(app, "BEAT"), app.text("RecordStatus")), 60 / 128 * 3)
    during = [s for b, s in seen if b and b.startswith("In ")]
    ev.expect(during and all(s == "Count-in" for s in during),
              "During the count-in the status line under the readouts shows “Count-in”", repr(seen))


@check("record-86")
def count_in_sends_nothing(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    trigger(app, "Start")
    count_in(app, "1 bar")
    m0 = midi.mark()
    app.key("y")
    app.wait(seconds=0.4)
    ev.equal(midi.texts(m0), ["CC 12 = 64 ch1"], "(at Y the monitor gets CC 12 = 64)")
    m = midi.mark()
    app.key("space")
    seen = watch(app, lambda: readout(app, "BEAT"), 60 / 128 * 4 + 0.3)
    m_end = midi.mark()
    during = [x.text for x in midi.since(m)[:max(0, m_end - m)]]
    ev.expect(in_order(seen, ["In 4", "In 1"]), "(the count-in ran)", repr(seen))
    ev.equal(midi.texts(m), [], "During the four count-in beats the monitor gets nothing")


@check("record-87")
def count_in_clock_start(app, midi, ev):
    ports(app)
    fkey(app, "f2")
    app.seg("ClockModeSeg", "Send")
    app.wait(frames=3)
    record_page(app)
    trigger(app, "Start")
    count_in(app, "1 bar")
    app.key("y")
    app.wait(seconds=0.5)
    m = midi.mark()
    app.key("space")
    seen, t0 = [], now_ns()
    while now_ns() - t0 < (60 / 128 * 5.5) * 1e9:
        b = readout(app, "BEAT")
        if not seen or seen[-1][1] != b:
            seen.append((now_ns(), b))
        app.wait(frames=1)
    got = midi.since(m, clock=True)
    starts = [x.t for x in got if x.text == "Start"]
    left_in1 = [t for t, b in seen if b == "1"]
    clocks_before = [x for x in got if x.text == "Clock" and starts and x.t < starts[0]]
    ev.expect(len(clocks_before) >= 90, "The monitor gets Clock through the count-in",
              "%d Clocks before Start (4 beats = 96)" % len(clocks_before))
    # The readout is polled about every 0.2 s, so Start is judged against the readings around it: after the last
    # reading of “In 1” and no later than the first reading of “1” (plus 50 ms), and at least 3.5 beats after Space.
    in1 = [t for t, b in seen if b == "In 1"]
    ok = (len(starts) == 1 and left_in1 and in1 and in1[-1] < starts[0] <= left_in1[0] + 50e6
          and starts[0] - t0 >= 3.5 * 60 / 128 * 1e9)
    ev.expect(ok, "… and Start only when the Beat readout leaves “In 1”",
              "Start %s ms after Space; readout last showed In 1 at %s ms and 1 at %s ms; transport: %r" % (
                  [round((s - t0) / 1e6) for s in starts], [round((t - t0) / 1e6) for t in in1][-1:],
                  [round((t - t0) / 1e6) for t in left_in1][:1],
                  [x.text for x in got if x.text in ("Start", "Stop", "Continue")]))


@check("record-89")
def now_count_in(app, midi, ev):
    start_count_in(app, "1 bar", "Now")
    seen = beat_and_title(app, 60 / 128 * 5)
    beats = [b for _, b, _ in seen]
    ev.expect(in_order(beats, ["In 4", "In 3", "In 2", "In 1", "1"]), "The Beat readout counts “In 4” to “In 1”, then the take starts",
              repr(seen))
    lines = log_texts(app)
    ev.expect("Recording after the count-in (Replace)" in lines, "… the log has “Recording after the count-in (Replace)”",
              repr(lines[-6:]))


@check("record-90")
def count_in_called_off(app, midi, ev):
    start_count_in(app)
    app.key("space")
    poll(app, lambda: readout(app, "BEAT"), lambda b: b == "In 3", 2.0)
    m = midi.mark()
    app.key("y")
    app.wait(frames=3)
    seen = watch(app, lambda: (readout(app, "BEAT"), state(app), app.get("FrameSequenceManager:State")), 60 / 128 * 4 + 0.3)
    n, lits = rh.flashes(app, 0.8)
    ev.expect(n == 0 and lits == [False], "● Record stops flashing", repr(lits))
    ev.equal(app.text("PlayPause"), "► Play", "► Play shows Play again")
    ev.expect(all(s[1] == "Idle" and s[2] != "Playing" for s in seen[1:]) and all(not (s[0] or "").isdigit() for s in seen),
              "… and nothing starts after the count-in", repr(seen))
    ev.equal(midi.texts(m), [], "The monitor gets nothing after the press")


@check("record-91")
def count_in_paused(app, midi, ev):
    start_count_in(app)
    app.key("space")
    poll(app, lambda: readout(app, "BEAT"), lambda b: b == "In 3", 2.0)
    app.key("space")
    app.wait(frames=4)
    ev.equal(readout(app, "BEAT"), "-", "The Beat readout goes back to “-”")
    ev.equal(title(app), "Armed: waiting for Play", "Status still shows “Armed: waiting for Play”")
    n, lits = rh.flashes(app, 1.2)
    ev.expect(n >= 2, "● Record still flashes", repr(lits))


@check("record-92")
def count_in_touch_ignored(app, midi, ev):
    ports(app)
    record_page(app)
    count_in(app, "1 bar")
    app.key("y")
    app.wait(frames=3)
    app.key("space")
    poll(app, lambda: readout(app, "BEAT"), lambda b: b == "In 3", 2.0)
    tempera_place(midi, 1, 1)
    seen = beat_and_title(app, 60 / 128 * 3.5)
    beats = [b for _, b, _ in seen]
    ev.expect(in_order(beats, ["In 3", "In 2", "In 1", "1"]), "The count-in carries on to “In 1”", repr(seen))
    # the readout and the title are read one after the other, so the reading at the boundary can pair the last “In 1”
    # with the take's first title: that last In 1 reading, when “1” follows it, is left out
    rows = list(seen)
    if len(rows) >= 2 and rows[-1][1] != "In 1":
        last_in = max(i for i, (_, b, _) in enumerate(rows) if b and b.startswith("In ")) if any(b and b.startswith("In ") for _, b, _ in rows) else None
        if last_in is not None and rows[last_in][1] == "In 1" and last_in + 1 < len(rows) and rows[last_in + 1][1] == "1":
            rows = rows[:last_in] + rows[last_in + 1:]
    before = [t for _, b, t in rows if b and b.startswith("In ")]
    ev.expect(all(not t.startswith("Recording") for t in before) and any(t.startswith("Recording") for _, b, t in seen if b == "1"),
              "… the take starts only after it", repr(seen))


@check("record-93")
def count_in_placement_start(app, midi, ev):
    ports(app)
    record_page(app)
    count_in(app, "1 bar")
    length(app, 1)
    app.key("y")
    app.wait(frames=3)
    app.key("space")
    poll(app, lambda: readout(app, "BEAT"), lambda b: b == "In 3", 2.0)
    tempera_place(midi, 1, 1)
    wait_take(app, 6.0)
    app.key("z")
    app.wait(frames=4)
    ev.equal(colour_at(app, 1, 1), "Blue", "The grid shows Blue at column 1, row 1")
    ev.equal(readout(app, "EVENTS"), "0", "… and the Events readout shows 0")


@check("record-94")
def either_touch_no_count_in(app, midi, ev):
    ports(app)
    record_page(app)
    count_in(app, "1 bar")
    touch_starts(app, "At the press")
    app.key("y")
    app.wait(frames=3)
    tempera_place(midi, 1, 1)
    seen = beat_and_title(app, 1.0)
    ev.expect(seen and any(t == "Recording beat 1" for s, _, t in seen if s < 0.3),
              "Status shows “Recording beat 1” straight away", repr(seen))
    ev.expect(all(b != "In 4" for _, b, _ in seen), "… the Beat readout never shows “In 4”", repr(seen))


def titles_from(app, t_ref, seconds):
    """Status titles with when each first showed, in ms from t_ref (ns)."""
    seen = []
    until = time.time() + seconds
    while time.time() < until:
        t = title(app)
        if not seen or seen[-1][1] != t:
            seen.append((round((now_ns() - t_ref) / 1e6), t))
        app.wait(frames=1)
    return seen


def touch_after_dot(app, midi, after_s, setup):
    """Tempo 30; the Touch trigger and setup(app); Y; then after_s seconds after a beat dot lights the sender places Blue
    at column 1, row 1. Returns (send time, beat time) in ns."""
    ports(app)
    set_tempo(app, 30)
    record_page(app)
    trigger(app, "Touch")
    setup(app)
    app.key("y")
    app.wait(frames=3)
    dot, t_beat = next_dot(app, 5.0)
    t_send = t_beat + int(after_s * 1e9)
    tempera_place(midi, 1, 1, at=t_send)
    return t_send, t_beat


@check("record-95")
def on_beat_late_touch(app, midi, ev):
    t_send, t_beat = touch_after_dot(app, midi, 1.5, lambda a: None)
    seen = titles_from(app, t_send, 1.6 + (t_send - now_ns()) / 1e9)
    armed_until = [ms for ms, t in seen if t.startswith("Recording")]
    ev.expect(armed_until and 350 <= armed_until[0] <= 700 and
              all(t == "Armed: waiting for a touch" for ms, t in seen if ms < armed_until[0]),
              "Status stays “Armed: waiting for a touch” for about half a second and turns to “Recording beat 1” as the next dot lights",
              "titles (ms from the touch): %r" % seen)
    # the title reads “Recording” for a frame or two before the beat is numbered: the first numbered one is judged
    first = [t for ms, t in seen if t.startswith("Recording beat")]
    ev.expect(first and first[0] == "Recording beat 1", "(it turns to “Recording beat 1”)",
              repr([t for ms, t in seen if t.startswith("Recording")][:3]))


def loop_gaps(app, midi, a="CC 12 = 0 ch1", b="CC 11 = 0 ch1", passes=2, beat=2.0, frames=2):
    """Z, Recording › Loop › On and Space; returns for each a the ms to the next b, while it loops."""
    app.key("z")
    app.wait(frames=3)
    loop(app, True)
    m = midi.mark()
    app.key("space")
    app.wait(seconds=beat * frames * passes + 0.5)
    got = midi.since(m)
    gaps = []
    for i, x in enumerate(got):
        if x.text == a:
            nxt = next((y for y in got[i + 1:] if y.text in (a, b)), None)
            if nxt is not None and nxt.text == b:
                gaps.append(round((nxt.t - x.t) / 1e6, 1))
    return gaps, [(round((x.t - got[0].t) / 1e6), x.text) for x in got] if got else []


@check("record-96")
def on_beat_early_touch(app, midi, ev):
    touch_after_dot(app, midi, 0.5, lambda a: length(a, 2))
    wait_take(app, 8.0)
    gaps, got = loop_gaps(app, midi)
    ev.expect(gaps and all(abs(g - 500) <= 40 for g in gaps),
              "From the second pass, CC 11 = 0 arrives about 500 ms after frame 1 starts (its CC 12 = 0), not at once",
              "gaps %r ms; monitor %r" % (gaps, got))


@check("record-97")
def at_press_touch(app, midi, ev):
    t_send, _ = touch_after_dot(app, midi, 1.5, lambda a: touch_starts(a, "At the press"))
    seen = titles_from(app, t_send, 1.0 + (t_send - now_ns()) / 1e9)
    rec = [ms for ms, t in seen if t.startswith("Recording beat")]    # (a bare “Recording” comes a frame before)
    ev.expect(rec and rec[0] <= 150 and [t for ms, t in seen if t.startswith("Recording beat")][0] == "Recording beat 1",
              "Status turns to “Recording beat 1” at once", "titles (ms from the touch): %r" % seen)


@check("record-98")
def at_press_start_of_frame(app, midi, ev):
    touch_after_dot(app, midi, 0.5, lambda a: (length(a, 2), touch_starts(a, "At the press")))
    wait_take(app, 8.0)
    gaps, got = loop_gaps(app, midi)
    ev.expect(gaps and all(g <= 20 for g in gaps),
              "From the second pass, CC 11 = 0 arrives with frame 1's CC 12 = 0, at the same moment",
              "gaps %r ms; monitor %r" % (gaps, got))


def quantised_take(app, midi, option):
    ports(app)
    set_tempo(app, 30)
    record_page(app)
    trigger(app, "Now")
    length(app, 2)
    quantise(app, option)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    t0 = int(app.get("FrameSequenceManager:RecordingSession")["StartTimestamp"]) * 100
    return t0


def quantise_check(app, midi, ev, option, want_ms, what):
    t0 = quantised_take(app, midi, option)
    tempera_place(midi, 1, 1, at=t0 + 350_000_000)
    wait_take(app, 8.0)
    gaps, got = loop_gaps(app, midi)
    ev.expect(gaps and all(abs(g - want_ms) <= 40 for g in gaps), what, "gaps %r ms; monitor %r" % (gaps, got))


@check("record-99")
def quantise_off(app, midi, ev):
    quantise_check(app, midi, ev, "Off", 350, "From the second pass, CC 11 = 0 arrives about 350 ms after frame 1's CC 12 = 0")


@check("record-100")
def quantise_32(app, midi, ev):
    quantise_check(app, midi, ev, "1/32", 250, "From the second pass, CC 11 = 0 arrives about 250 ms after frame 1's CC 12 = 0")


@check("record-101")
def quantise_16(app, midi, ev):
    quantise_check(app, midi, ev, "1/16", 500, "From the second pass, CC 11 = 0 arrives about 500 ms after frame 1's CC 12 = 0")


@check("record-102")
def quantise_8(app, midi, ev):
    quantise_check(app, midi, ev, "1/8", 0, "From the second pass, CC 11 = 0 arrives with frame 1's CC 12 = 0, at the same moment")


@check("record-103")
def quantise_note_off(app, midi, ev):
    t0 = quantised_take(app, midi, "1/8")
    on_at(SENDER, midi, t0 + 350_000_000, 62, 100, 1)
    off_at(SENDER, midi, t0 + 1_350_000_000, 62, 1)
    wait_take(app, 8.0)
    app.key("z")
    app.wait(frames=3)
    m = midi.mark()
    app.key("space")
    app.wait(seconds=0.3)
    t_play = int(app.get("MetronomeManager:beatTimestamp")) * 100
    app.wait(seconds=2.0)
    got = midi.since(m)
    on = rh.first(got, "Note On 62 (D4) v100 ch1")
    off = rh.first(got, "Note Off 62 (D4) ch1")
    seen = [(round((x.t - t_play) / 1e6), x.text) for x in got]
    ev.expect(on is not None and abs(on.t - t_play) < 30e6, "The monitor gets Note On 62 (D4) on channel 1 at frame 1's start",
              "ms from frame 1's beat: %r" % seen)
    ev.expect(on is not None and off is not None and abs((off.t - on.t) / 1e6 - 1350) <= 50,
              "… and Note Off 62 about 1.35 s later", "%s ms" % (round((off.t - on.t) / 1e6) if on and off else None))


@check("record-104")
def quantise_while_recording(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    quantise(app, "1/8")
    ev.equal(app.seg_value("QuantiseSeg"), "1/8", "Quantise shows 1/8 lit")
    ev.equal(app.status(), "Record Now, Replace, Clear", "The message line shows “Record Now, Replace, Clear”")
