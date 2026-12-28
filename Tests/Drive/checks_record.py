"""The record area's checks, sections mac-record-status and mac-record-button (draft Docs/test-plan/drafts/record.json).
The other sections are in checks_record_*.py; shared steps in record_helpers.py."""

import time

from drive import SENDER, KEYS, MONITOR
from plan import check
from common import out_monitor, colour_at, emitters
from record_helpers import (CONTROL, ports, record_page, setup_settings, fkey, trigger, mode, length, count_in, title,
                            state, poll, wait_title, wait_state, wait_take, watch, readout, classes, enabled, record_lit, set_tempo, take_rows, tooltip, place_note, draw, tempera_place, on_at,
                            off_at)
import record_helpers as rh


# ---- mac-record-status ----

@check("record-1")
def status_not_ready(app, midi, ev):
    out_monitor(app)
    record_page(app)
    ev.equal(title(app), "Not ready", "Status shows “Not ready”")
    ev.equal([app.text("CheckInMark"), app.text("CheckInText")], ["!", "Choose the Tempera as In (top right)"],
             "Its first line shows “!” and “Choose the Tempera as In (top right)”")


def in_heard(app):
    """Whether the app hears In: what the Status line and the Record button both go by."""
    return "In heard" if app.get("RecordEventController:IsInputListening") else "In not heard"


@check("record-2")
def status_ready(app, midi, ev):
    # the steps as written, then the same reading after five more starts (In is remembered): the Status line used to take
    # whichever of the app's two input routers it found first, so in some starts it stayed Not ready
    record_page(app)
    app.choose("InDevice", SENDER)
    shown = wait_title(app, "Ready", 2.0)
    ev.equal(shown, "Ready", "Status shows “Ready”")
    ev.equal([app.text("CheckInMark"), app.text("CheckInText")], ["✓", "Listening to TM Sender on Control channel 16"],
             "Its first line shows “✓” and “Listening to TM Sender on Control channel 16”")
    starts = []
    for _ in range(5):
        app.restart()
        poll(app, lambda: app.text("InDevice"), lambda t: t == SENDER, 3.0)
        record_page(app)
        starts.append((wait_title(app, "Ready", 1.5), app.text("CheckInText"), in_heard(app)))
    ev.expect(all(s[0] == "Ready" for s in starts),
              "Status shows “Ready” with In set in every start (5 more starts, In remembered)", repr(starts))


@check("record-3")
def status_port_gone(app, midi, ev):
    ports(app)
    record_page(app)
    ev.equal(title(app), "Ready", "(Status shows “Ready” before)")
    midi.remove(SENDER)
    shown = wait_title(app, "Not ready", 4.0)
    ev.equal([shown, app.text("CheckInText")], ["Not ready", "Choose the Tempera as In (top right)"],
             "Status shows “Not ready” and the first line “Choose the Tempera as In (top right)”")


@check("record-4")
def status_no_in(app, midi, ev):
    record_page(app)
    lines = [(app.text(m), app.text(t)) for m, t in (("CheckInMark", "CheckInText"), ("CheckVoiceMark", "CheckVoiceText"))]
    shown = [e.get("text") for e in app.find(cls="check-text", within={"name": "PageRecord"})]
    ev.equal(lines, [("!", "Choose the Tempera as In (top right)"), ("!", "No note is playing: the Tempera will be silent")],
             "“Choose the Tempera as In (top right)” and “No note is playing: the Tempera will be silent”, both with “!”")
    ev.equal(shown, [t for _, t in lines], "Status has two lines, one about In and one about notes")


@check("record-5")
def status_control_follows(app, midi, ev):
    ports(app)
    setup_settings(app)
    app.click(name="ControlMinus")
    app.wait(frames=3)
    record_page(app)
    ev.equal(app.text("CheckInText"), "Listening to TM Sender on Control channel 15",
             "Status's first line reads “Listening to TM Sender on Control channel 15”")


def voice_line(app):
    return [app.text("CheckVoiceMark"), app.text("CheckVoiceText")]


def wait_voice(app, text, timeout=2.0):
    """Waits for the voice line's text, then reads mark and text again a frame later (both change in one Update)."""
    poll(app, lambda: app.text("CheckVoiceText"), lambda v: v == text, timeout)
    app.wait(frames=2)
    return voice_line(app)


@check("record-6")
def voice_silent(app, midi, ev):
    ports(app)
    record_page(app)
    ev.equal(voice_line(app), ["!", "No note is playing: the Tempera will be silent"],
             "Status's last line shows “!” and “No note is playing: the Tempera will be silent”")
    ev.expect("check-mark--missing" in classes(app, "CheckVoiceMark"), "(the “!” is drawn as missing)",
              classes(app, "CheckVoiceMark"))


@check("record-7")
def voice_hold(app, midi, ev):
    ports(app)
    record_page(app)
    app.seg("HoldSeg", "On")
    ev.equal(wait_voice(app, "Notes: Hold C4"), ["✓", "Notes: Hold C4"], "Status's last line shows “✓” and “Notes: Hold C4”")


@check("record-8")
def voice_tempera_note(app, midi, ev):
    ports(app)
    record_page(app)
    midi.note_on(SENDER, 62, 100, 1)
    ev.equal(wait_voice(app, "Notes: Tempera D4"), ["✓", "Notes: Tempera D4"],
             "Status's last line shows “✓” and “Notes: Tempera D4”")


@check("record-9")
def voice_hold_and_tempera(app, midi, ev):
    ports(app)
    record_page(app)
    app.seg("HoldSeg", "On")
    app.wait(frames=3)
    midi.note_on(SENDER, 62, 100, 1)
    ev.equal(wait_voice(app, "Notes: Hold C4, Tempera D4")[1], "Notes: Hold C4, Tempera D4",
             "Status's last line reads “Notes: Hold C4, Tempera D4”")


@check("record-10")
def voice_four_notes(app, midi, ev):
    ports(app)
    record_page(app)
    for n in (60, 62, 64, 65, 67):
        midi.note_on(SENDER, n, 100, 1)
    ev.equal(wait_voice(app, "Notes: Tempera C4 D4 E4 F4 …")[1], "Notes: Tempera C4 D4 E4 F4 …",
             "Status's last line reads “Notes: Tempera C4 D4 E4 F4 …”")


@check("record-11")
def voice_note_let_go(app, midi, ev):
    ports(app)
    record_page(app)
    midi.note_on(SENDER, 62, 100, 1)
    ev.equal(wait_voice(app, "Notes: Tempera D4")[1], "Notes: Tempera D4", "(the note shows while held)")
    midi.note_off(SENDER, 62, 1)
    ev.equal(wait_voice(app, "No note is playing: the Tempera will be silent"),
             ["!", "No note is playing: the Tempera will be silent"],
             "Status's last line goes back to “!” and “No note is playing: the Tempera will be silent”")


@check("record-12")
def voice_frames_notes(app, midi, ev):
    ports(app)
    set_tempo(app, 60)
    record_page(app)
    trigger(app, "Now")
    length(app, 2)
    app.key("y")
    midi.note_on(SENDER, 62, 100, 1)
    off_at(SENDER, midi, rh.now_ns() + 1_500_000_000, 62)
    ev.equal(wait_take(app, 6.0), "Idle", "(the take has ended: Status shows “Ready”)")
    app.key("z")
    app.wait(frames=3)
    app.key("space")
    seen = watch(app, lambda: (readout(app, "FRAME"), app.text("CheckVoiceText")), 0.8)
    in_frame1 = [v for f, v in seen if f and f.startswith("1 /")]
    ev.expect("Notes: the frames' notes" in in_frame1, "While frame 1 plays, Status's last line reads “Notes: the frames' notes”",
              repr(seen))


@check("record-14")
def armed_start(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Start")
    app.key("y")
    shown = wait_title(app, "Armed: waiting for Play", 1.0)
    ev.equal(shown, "Armed: waiting for Play", "Status shows “Armed: waiting for Play”")
    ev.expect("status-title--rec" in classes(app, "RecordStatusTitle"), "… in red (status-title--rec)",
              classes(app, "RecordStatusTitle"))


@check("record-15")
def armed_touch(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Touch")
    app.key("y")
    ev.equal(wait_title(app, "Armed: waiting for a touch", 1.0), "Armed: waiting for a touch",
             "Status shows “Armed: waiting for a touch”")


@check("record-16")
def armed_either(app, midi, ev):
    ports(app)
    record_page(app)
    app.key("y")
    ev.equal(wait_title(app, "Armed: waiting for Play or a touch", 1.0), "Armed: waiting for Play or a touch",
             "Status shows “Armed: waiting for Play or a touch”")


@check("record-17")
def armed_count_in(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    count_in(app, "1 bar")
    beat = 60 / 128     # seconds, at a fresh start's tempo
    name = "RecordStatusTitle"
    seen = app.key("y", watch=[name], watchFrames=2)["watched"][name]
    seen += app.send("wait", seconds=4.6 * beat, watch=[name], watchFrames=1, _timeout=40)["watched"][name]
    ev.note("titles: %r" % seen)
    counted = [t for i, t in enumerate(seen) if t not in ("Ready", "Armed", "Recording") and (i == 0 or t != seen[i - 1])]
    ev.equal(counted[:5], ["Counting in: 4", "Counting in: 3", "Counting in: 2", "Counting in: 1", "Recording beat 1"],
             "During the count-in Status shows “Counting in: 4” to “Counting in: 1”, then “Recording beat 1”")


def title_times(app, seconds):
    """Every Status title shown over some seconds, with when it first showed."""
    seen, t0 = [], time.time()
    while time.time() - t0 < seconds:
        t = title(app)
        if not seen or seen[-1][1] != t:
            seen.append((round(time.time() - t0, 3), t))
        app.wait(frames=1)
    return seen


def spacing_ok(times, beat, slack=0.15):
    gaps = [b - a for a, b in zip(times, times[1:])]
    return all(abs(g - beat) <= slack for g in gaps), gaps


@check("record-18")
def beats_no_length(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    seen = title_times(app, 60 / 128 * 3 + 0.3)
    texts = [t for _, t in seen]
    wanted = ["Recording beat 1", "Recording beat 2", "Recording beat 3"]
    ev.expect(rh.in_order(texts, wanted), "Status shows “Recording beat 1”, then “Recording beat 2”, “Recording beat 3”",
              repr(seen))
    times = [s for s, t in seen if t in wanted[1:]]
    ok, gaps = spacing_ok([s for s, t in seen if t in wanted], 60 / 128)
    ev.expect(ok, "… one a beat (128 BPM: 469 ms apart)", repr(gaps))


@check("record-19")
def beats_with_length(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    length(app, 4)
    app.key("y")
    seen = title_times(app, 60 / 128 * 4 + 0.8)
    texts = [t for _, t in seen]
    wanted = ["Recording beat 1 of 4", "Recording beat 2 of 4", "Recording beat 3 of 4", "Recording beat 4 of 4", "Ready"]
    ev.expect(rh.in_order(texts, wanted), "Status shows “Recording beat 1 of 4” up to “Recording beat 4 of 4”, then “Ready”",
              repr(seen))


@check("record-20")
def line_armed_trigger(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Touch")
    app.key("y")
    shown = poll(app, lambda: app.text("RecordStatus"), lambda t: t == "Armed: Touch", 1.0)
    ev.equal(shown, "Armed: Touch", "The status line under the readouts shows “Armed: Touch”")


@check("record-21")
def line_recording_mode(app, midi, ev):
    ports(app)
    record_page(app)
    mode(app, "Overdub")
    trigger(app, "Now")
    app.key("y")
    shown = poll(app, lambda: app.text("RecordStatus"), lambda t: t == "Rec Overdub", 1.0)
    ev.equal(shown, "Rec Overdub", "The status line under the readouts shows “Rec Overdub”")


@check("record-22")
def beat_readout(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    seen = watch(app, lambda: readout(app, "BEAT"), 60 / 128 * 2 + 0.2)
    ev.expect(rh.in_order(seen, ["1", "2"]), "The Beat readout shows 1, then 2", repr(seen))


@check("record-23")
def hint_no_in(app, midi, ev):
    record_page(app)
    ev.equal(app.status(), "Choose the Tempera as In to record", "The message line shows “Choose the Tempera as In to record”")


@check("record-24")
def hint_with_in(app, midi, ev):
    ports(app)
    fkey(app, "f1")
    record_page(app)
    want = "Press Record, then Play or touch the Tempera"
    ev.equal(app.status(), want, "The message line shows “%s” (Trigger %s)" % (want, app.seg_value("RecordTriggerSeg")))


# ---- mac-record-button ----

@check("record-25")
def button_no_in(app, midi, ev):
    out_monitor(app)
    record_page(app)
    app.click(name="RecordTransport")
    app.wait(frames=3)
    ev.equal(app.status(), "Choose the Tempera as In (top right) to record",
             "The message line shows “Choose the Tempera as In (top right) to record”")
    n, seen = rh.flashes(app, 1.0)
    ev.expect(n == 0 and seen == [False], "Record doesn't flash", repr(seen))
    ev.equal(title(app), "Not ready", "Status stays “Not ready”")


@check("record-26")
def key_no_in(app, midi, ev):
    out_monitor(app)
    fkey(app, "f1")
    app.key("y")
    app.wait(frames=3)
    ev.equal(app.status(), "Choose the Tempera as In (top right) to record",
             "The message line shows “Choose the Tempera as In (top right) to record”")


def arm_outcome(app):
    return state(app), app.status(), title(app), in_heard(app)


@check("record-27")
def button_arms(app, midi, ev):
    # the steps as written, then five more starts (In and Out remembered), pressing ● Record in each: the Record button
    # used to take whichever of the app's two input routers it found at its first press, so in some starts it refused
    ports(app)
    record_page(app)
    app.click(name="RecordTransport")
    app.wait(frames=3)
    ev.equal(app.status(), "Recording armed (Either, Replace)", "The message line shows “Recording armed (Either, Replace)”")
    ev.equal(title(app), "Armed: waiting for Play or a touch", "Status shows “Armed: waiting for Play or a touch”")
    starts = [arm_outcome(app)]
    for _ in range(5):
        app.restart()
        poll(app, lambda: app.text("InDevice"), lambda t: t == SENDER, 3.0)
        record_page(app)
        app.click(name="RecordTransport")
        app.wait(frames=3)
        starts.append(arm_outcome(app))
    ev.expect(all(s[0] == "Armed" for s in starts), "● Record arms in every start (6 starts, In remembered)", repr(starts))


@check("record-28")
def key_arms_elsewhere(app, midi, ev):
    ports(app)
    fkey(app, "f2")
    app.key("y")
    n, seen = rh.flashes(app, 1.2)
    ev.expect(n >= 2, "● Record starts flashing", repr(seen))
    ev.equal(app.status(), "Recording armed (Either, Replace)", "The message line shows “Recording armed (Either, Replace)”")


@check("record-29")
def flash_rate(app, midi, ev):
    ports(app)
    record_page(app)
    app.key("y")
    seen, t0 = [], time.time()
    while time.time() - t0 < 2.0:
        v = record_lit(app)
        if not seen or seen[-1][1] != v:
            seen.append((time.time() - t0, v))
        app.wait(frames=1)
    gaps = [round(b[0] - a[0], 3) for a, b in zip(seen[1:], seen[2:])]
    ev.expect(len(seen) >= 5 and all(0.2 <= g <= 0.5 for g in gaps),
              "● Record turns red and back about every third of a second", "changes at %r; gaps %r" % ([round(s[0], 2) for s in seen], gaps))


@check("record-30")
def second_press_disarms(app, midi, ev):
    ports(app)
    record_page(app)
    app.key("y")
    app.wait(frames=3)
    app.key("y")
    app.wait(frames=3)
    ev.equal(app.status(), "Recording disarmed", "The message line shows “Recording disarmed”")
    n, seen = rh.flashes(app, 1.0)
    ev.expect(n == 0 and seen == [False], "● Record stops flashing", repr(seen))
    ev.equal(title(app), "Ready", "Status shows “Ready”")


@check("record-31")
def red_while_recording(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    app.wait(frames=2)
    n, seen = rh.flashes(app, 2.0)
    ev.expect(n == 0 and seen == [True], "● Record is red and steady", repr(seen))
    ev.expect("status-title--rec" in classes(app, "RecordStatusTitle"), "Status is red", classes(app, "RecordStatusTitle"))


@check("record-33")
def press_stops_take(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    poll(app, lambda: readout(app, "BEAT"), lambda b: b == "3", 2.0)
    app.key("y")
    ev.equal(wait_title(app, "Ready", 2.0), "Ready", "Status shows “Ready”")
    ev.expect(not record_lit(app), "● Record goes back to its normal colour", classes(app, "RecordTransport"))
    rows = take_rows(app)
    ev.expect(any(r[1] == "Take 1" for r in rows), "Takes has a new row, “Take 1”", repr(rows))


@check("record-35")
def record_tooltip(app, midi, ev):
    ports(app)
    record_page(app)
    shown = tooltip(app, "RecordTransport")
    ev.expect(len(shown) == 1 and shown[0].startswith("Record from the Tempera") and shown[0].split()[-1] == "Y",
              "The tooltip reads “Record from the Tempera” followed by the key Y", repr(shown))


FRAME_BAR = ["LoopStart", "LoopEnd", "AllFrames", "FrameStart", "FramePrev", "FrameSlider", "FrameNext", "FrameEnd"]


@check("record-36")
def arming_locks_nothing(app, midi, ev):
    ports(app)
    record_page(app)
    app.key("y")
    app.wait(frames=3)
    ev.equal(state(app), "Armed", "(armed)")
    names = ["Save"] + FRAME_BAR + ["InDevice", "OutDevice"]
    states = {n: enabled(app, n) for n in names}
    ev.expect(all(states.values()), "Save…, the frame bar and the In and Out menus are all enabled", repr(states))


@check("record-37")
def recording_locks(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    app.wait(frames=3)
    ev.expect(not enabled(app, "Save"), "Takes › Save… is dimmed", enabled(app, "Save"))
    states = {n: enabled(app, n) for n in FRAME_BAR}
    ev.expect(not any(states.values()),
              "Under the grid, Loop start, Loop end, All frames, Start, Prev, the frame slider, Next and End are dimmed",
              repr(states))


@check("record-38")
def recording_leaves_usable(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    app.wait(frames=3)
    transport = {n: enabled(app, n) for n in ("PlayPause", "Stop", "RecordTransport", "Hold")}
    ev.expect(all(transport.values()) and app.text("PlayPause") == "Pause",
              "► Play (now Pause), Stop, ● Record and Hold are enabled", "%r, PlayPause shows %r" % (transport, app.text("PlayPause")))
    tempo = {n: enabled(app, n) for n in ("BpmMinus", "BpmPlus", "BpmSlider", "Tap", "LoopSeg", "InDevice", "OutDevice")}
    ev.expect(all(tempo.values()), "Tempo's −, +, slider and Tap, Recording › Loop and the In and Out menus are enabled",
              repr(tempo))
    colours = {n: enabled(app, n) for n in ("DrawBlue", "DrawRed", "DrawYellow", "DrawGreen")}
    ev.expect(all(colours.values()), "The four draw colours above the grid are enabled", repr(colours))


@check("record-39")
def recording_locks_compose(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    fkey(app, "f1")
    states = {n: enabled(app, n) for n in ("Load", "Append", "Save", "MoveEarlier", "MoveLater", "DeleteAll")}
    ev.expect(not any(states.values()),
              "Load…, Append… and Save… are dimmed, and so are Move earlier, Move later and Delete all frames", repr(states))


@check("record-40")
def recording_locks_clock(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    fkey(app, "f2")
    states = {n: enabled(app, n) for n in ("ClockModeSeg", "ClockToMenu", "ClockFromMenu", "StartStopSeg")}
    ev.expect(not any(states.values()), "The Clock section (Mode, Clock to, Clock from, Start/Stop) is dimmed", repr(states))


@check("record-41")
def recording_locks_undo(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    app.wait(frames=3)
    app.key("cmd+z")
    app.wait(frames=3)
    ev.expect(not enabled(app, "Undo") and not enabled(app, "Redo"), "↩ and ↪ are dimmed",
              "Undo %r, Redo %r" % (enabled(app, "Undo"), enabled(app, "Redo")))
    ev.equal(app.status(), "Stop recording to undo", "the message line says “Stop recording to undo”")


@check("record-42")
def recording_blocks_drawing(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    m = midi.mark()
    app.click_cell(4, 4)
    app.wait(seconds=0.3)
    ev.equal(colour_at(app, 4, 4), None, "Nothing is drawn there")
    cc11 = [t for t in midi.texts(m) if t.startswith("CC 11 ")]
    ev.equal(cc11, [], "The monitor gets no CC 11")


@check("record-43")
def locks_come_off(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    length(app, 1)
    app.key("y")
    ev.equal(wait_take(app, 4.0), "Idle", "(the take has ended: Status shows “Ready”)")
    app.wait(frames=3)
    states = {n: enabled(app, n) for n in ["Save"] + FRAME_BAR}
    ev.expect(all(states.values()), "Takes › Save… and the frame bar are enabled again", repr(states))


@check("record-44")
def armed_no_follow(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Start")     # with Either, a fresh start's, the touch begins the take, and the grid shows what's recorded
    app.key("y")
    app.wait(frames=3)
    tempera_place(midi, 1, 1)
    app.wait(seconds=0.6)     # over a beat: longer than a touch can wait to begin a take
    ev.equal(title(app), "Armed: waiting for Play", "(still armed)")
    ev.equal(colour_at(app, 1, 1), None, "Nothing appears on the grid at column 1, row 1")
    ev.equal(emitters(app), {}, "(the frame isn't changed while armed)")
