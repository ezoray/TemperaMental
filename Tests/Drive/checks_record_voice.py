"""The record area's checks, sections mac-record-notes, mac-record-clock, mac-record-voice and mac-record-click (draft
Docs/test-plan/drafts/record.json). Shared steps in record_helpers.py."""

import time

from drive import SENDER, KEYS, MONITOR, now_ns
from plan import check
from common import out_monitor, colour_at, emitters
from record_helpers import (CONTROL, ports, record_page, fkey, setup_settings, trigger, mode, start_from, length, count_in,
                            touch_starts, quantise, loop, title, state, poll, wait_title, wait_state, wait_take, watch,
                            readout, classes, enabled, record_lit, flashes, set_tempo, frame_total, log_texts, in_order,
                            draw, tempera_place, on_at, off_at, next_dot, lit_dot, take_rows, tooltip, first)
import record_helpers as rh

BEAT_READOUT = "ReadoutValue1"    # the Record page's second readout


def key(app, *names):
    for n in names:
        app.key(n)
        app.wait(frames=3)


def session_start(app):
    """When the take running now started (its trigger), in ns on the helper's clock."""
    s = app.get("FrameSequenceManager:RecordingSession")
    return int(s["StartTimestamp"]) * 100


def play_from_first(app, midi, seconds, loop_on=False):
    """Z (and Loop › On), then Space; returns (when frame 1 started in ns, the monitor's messages over some seconds)."""
    key(app, "z")
    if loop_on:
        loop(app, True)
    m = midi.mark()
    app.key("space")
    app.wait(seconds=0.25)
    t_play = int(app.get("MetronomeManager:beatTimestamp")) * 100
    app.wait(seconds=max(0.0, seconds - 0.25))
    return t_play, midi.since(m)


def rel(messages, t0):
    return [(round((x.t - t0) / 1e6), x.text) for x in messages]


def voice_text(app):
    return app.text("CheckVoiceText")


# ---- mac-record-notes ----

def now_take(app, n, bpm=None):
    ports(app)
    if bpm:
        set_tempo(app, bpm)
    record_page(app)
    trigger(app, "Now")
    length(app, n)


@check("record-163")
def note_at_its_moment(app, midi, ev):
    now_take(app, 2, bpm=30)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    t0 = session_start(app)
    on_at(SENDER, midi, t0 + 500_000_000, 62, 90, 1)
    off_at(SENDER, midi, t0 + 1_000_000_000, 62, 1)
    wait_take(app, 8.0)
    t_play, got = play_from_first(app, midi, 2.6)
    on = first(got, "Note On 62 (D4) v90 ch1")
    off = first(got, "Note Off 62 (D4) ch1")
    seen = rel(got, t_play)
    ev.expect(on is not None and abs((on.t - t_play) / 1e6 - 500) <= 60,
              "The monitor gets Note On 62 (D4) velocity 90 on channel 1 about 0.5 s into frame 1", repr(seen))
    ev.expect(on is not None and off is not None and abs((off.t - on.t) / 1e6 - 500) <= 60,
              "… and Note Off 62 about 0.5 s later", "%s ms" % (round((off.t - on.t) / 1e6) if on and off else None))


@check("record-164")
def note_on_its_channel(app, midi, ev):
    now_take(app, 1)
    app.key("y")
    midi.note_on(SENDER, 64, 100, 3)
    off_at(SENDER, midi, now_ns() + 100_000_000, 64, 3)
    wait_take(app, 4.0)
    t_play, got = play_from_first(app, midi, 1.0)
    texts = [x.text for x in got]
    ev.expect(in_order(texts, ["Note On 64 (E4) v100 ch3", "Note Off 64 (E4) ch3"]),
              "The monitor gets Note On 64 (E4) velocity 100 on channel 3, then its Note Off on channel 3", repr(rel(got, t_play)))


@check("record-165")
def held_at_start(app, midi, ev):
    now_take(app, 2)
    midi.note_on(SENDER, 62, 80, 1)
    app.wait(seconds=0.2)
    app.key("y")
    poll(app, lambda: readout(app, "BEAT"), lambda b: b == "2", 2.0)
    midi.note_off(SENDER, 62, 1)
    wait_take(app, 4.0)
    key(app, "z")
    ev.equal(readout(app, "NOTES"), "1", "Frame 1's Notes readout shows 1")


@check("record-166")
def held_at_end(app, midi, ev):
    now_take(app, 2, bpm=60)
    app.key("y")
    midi.note_on(SENDER, 62, 100, 1)
    wait_take(app, 6.0)
    midi.note_off(SENDER, 62, 1)
    app.wait(seconds=0.2)
    t_play, got = play_from_first(app, midi, 2.5)
    on = first(got, "Note On 62 (D4) v100 ch1")
    off = first(got, "Note Off 62 (D4) ch1")
    seen = rel(got, t_play)
    # the note is sent once Y has been handled, so it lands a little after the take's start (about 0.1 s, a tick
    # count of about 12 at 60 BPM) and plays back there: allowed up to 200 ms
    ev.expect(on is not None and abs(on.t - t_play) < 200e6, "The monitor gets Note On 62 at frame 1's start (within "
              "200 ms: the note reached the app a moment after Y)", repr(seen))
    ev.expect(off is not None and on is not None and off.t > on.t and off.t - t_play <= 2_030_000_000,
              "… and Note Off 62 by the end of frame 2 (2 s): nothing is left sounding", repr(seen))


@check("record-167")
def notes_counted(app, midi, ev):
    now_take(app, 1)
    app.key("y")
    midi.note_on(SENDER, 62, 100, 1)
    off_at(SENDER, midi, now_ns() + 100_000_000, 62, 1)
    wait_take(app, 4.0)
    lines = log_texts(app)
    want = "Take 1: Replace, 1 frame, 2 events"
    ev.expect(want in lines, "The log has “%s”" % want, repr([l for l in lines if l.startswith("Take")]))


@check("record-168")
def notes_overdubbed(app, midi, ev):
    ports(app)
    key(app, "k", "z")
    record_page(app)
    mode(app, "Overdub")
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    midi.note_on(SENDER, 62, 100, 1)
    off_at(SENDER, midi, now_ns() + 100_000_000, 62, 1)
    app.wait(seconds=0.2)
    key(app, "y", "b", "b", "z")
    ev.equal(readout(app, "NOTES"), "1", "Frame 1's Notes readout shows 1")


@check("record-169")
def live_note_not_doubled(app, midi, ev):
    now_take(app, 1)
    app.key("y")
    midi.note_on(SENDER, 62, 100, 1)
    off_at(SENDER, midi, now_ns() + 100_000_000, 62, 1)
    wait_take(app, 4.0)
    midi.note_on(SENDER, 62, 100, 1)
    app.wait(seconds=0.2)
    try:
        t_play, got = play_from_first(app, midi, 1.0)
    finally:
        midi.note_off(SENDER, 62, 1)
    ev.expect(not any(x.text.startswith("Note On 62") for x in got),
              "The monitor gets no Note On 62 from the app while the sender holds it", repr(rel(got, t_play)))


@check("record-170")
def note_again_keeps_order(app, midi, ev):
    now_take(app, 1)
    app.key("y")
    t = now_ns() + 30_000_000
    on_at(SENDER, midi, t, 62, 100, 1)
    off_at(SENDER, midi, t + 1_000_000, 62, 1)
    on_at(SENDER, midi, t + 2_000_000, 62, 100, 1)
    off_at(SENDER, midi, t + 202_000_000, 62, 1)
    wait_take(app, 4.0)
    t_play, got = play_from_first(app, midi, 1.0)
    notes = [x.text for x in got if "62" in x.text]
    ev.equal(notes, ["Note On 62 (D4) v100 ch1", "Note Off 62 (D4) ch1", "Note On 62 (D4) v100 ch1", "Note Off 62 (D4) ch1"],
             "The monitor gets Note On 62, Note Off 62, Note On 62, Note Off 62 in that order")


# ---- mac-record-clock ----

def receive(app, frames=1):
    """Step 1, frames (K, then Z), and Play › Clock › Mode › Receive (Clock from is the same as In)."""
    ports(app)
    if frames > 1:
        key(app, *(["k"] * (frames - 1) + ["z"]))
    fkey(app, "f2")
    app.seg("ClockModeSeg", "Receive")
    app.wait(frames=3)


def titles_beats(app, t_ref, seconds):
    """(ms from t_ref, Status title, Beat readout, Frame readout) each time one changes."""
    seen = []
    until = time.time() + seconds
    while time.time() < until:
        v = (title(app), readout(app, "BEAT"), readout(app, "FRAME"))
        # Status refreshes ten times a second and says plain "Recording" until it has the take's first beat: not a state
        # of its own, so it's left out (if it stayed, no “Recording beat 1” would be seen)
        if v[0] != "Recording" and (not seen or seen[-1][1:] != v):
            seen.append((round((now_ns() - t_ref) / 1e6),) + v)
        app.wait(frames=1)
    return seen


@check("record-171")
def receive_start_begins(app, midi, ev):
    receive(app)
    record_page(app)
    trigger(app, "Start")
    key(app, "y")
    t0 = now_ns() + 500_000_000
    try:
        midi.clock(SENDER, 120, beats=4, start=t0, transport_start=True)
        # what Status had shown by so many ms from the first Clock
        shown = [(ms, rh.shown_until(app, t0 + ms * 1_000_000)["RecordStatusTitle"]) for ms in (-100, 150, 380, 650, 880, 1150)]
    finally:
        midi.cancel(SENDER)
    by = dict(shown)
    ev.expect(all(t.startswith("Armed") for t in by[-100]) and by[150][-1:] == ["Recording beat 1"],
              "Status shows “Recording beat 1” with the first Clock", "shown by ms from the first Clock: %r" % shown)
    ev.expect(by[380] == ["Recording beat 1"] and by[650][-1:] == ["Recording beat 2"] and by[880] == ["Recording beat 2"]
              and by[1150][-1:] == ["Recording beat 3"],
              "… then counts a beat every 24 Clocks (500 ms at 120 BPM)", repr(shown))


@check("record-172")
def receive_continue_after_spp(app, midi, ev):
    receive(app, frames=4)
    record_page(app)
    trigger(app, "Start")
    key(app, "y")
    t0 = now_ns() + 150_000_000
    try:
        midi.send_at(SENDER, t0 - 3_000_000, 0xF2, 8, 0)
        midi.send_at(SENDER, t0 - 2_000_000, 0xFB)
        midi.clock(SENDER, 120, beats=2, start=t0)
        seen = titles_beats(app, t0, 0.6)
    finally:
        midi.cancel(SENDER)
    at_rec = [(t, f) for ms, t, b, f in seen if t == "Recording beat 1"]
    ev.expect(at_rec and at_rec[0][1] == "3 / 4", "Status shows “Recording beat 1” and the Frame readout shows 3 / 4", repr(seen))


@check("record-173")
def receive_stop_ends(app, midi, ev):
    receive(app)
    record_page(app)
    trigger(app, "Start")
    key(app, "y")
    t0 = now_ns() + 150_000_000
    try:
        midi.clock(SENDER, 120, beats=2, start=t0, transport_start=True)
        midi.send_at(SENDER, t0 + 1_010_000_000, 0xFC)
        seen = titles_beats(app, t0, 1.6)
    finally:
        midi.cancel(SENDER)
    rows = take_rows(app)
    ev.expect(any(t.startswith("Recording") for _, t, _, _ in seen) and title(app) == "Ready", "Status shows “Ready”",
              "%r; now %r" % (seen, title(app)))
    ev.expect(any(r[1] == "Take 1" for r in rows), "… and Takes has a new row", repr(rows))


@check("record-174")
def receive_no_count_in(app, midi, ev):
    record_page(app)
    trigger(app, "Start")
    count_in(app, "1 bar")    # before Receive, which dims it
    receive(app)
    record_page(app)
    key(app, "y")
    t0 = now_ns() + 500_000_000
    try:
        midi.clock(SENDER, 120, beats=3, start=t0, transport_start=True)
        names = ("RecordStatusTitle", BEAT_READOUT)
        first, rest = rh.shown_until(app, t0 + 150_000_000, names), rh.shown_until(app, t0 + 1_200_000_000, names)
    finally:
        midi.cancel(SENDER)
    ev.expect(first["RecordStatusTitle"][-1:] == ["Recording beat 1"], "The take starts with the first Clock",
              "shown by 150 ms after it: %r" % first)
    ev.expect(not any(b.startswith("In ") for b in first[BEAT_READOUT] + rest[BEAT_READOUT]),
              "… the Beat readout never shows “In 4”", "%r, then %r" % (first, rest))


@check("record-175")
def receive_now_no_count_in(app, midi, ev):
    record_page(app)
    trigger(app, "Now")
    count_in(app, "1 bar")    # before Receive, which dims it
    receive(app)
    record_page(app)
    t0 = now_ns() + 50_000_000
    try:
        midi.clock(SENDER, 120, beats=24, start=t0)
        app.wait(seconds=0.6)
        names = ("RecordStatusTitle", BEAT_READOUT)
        first = app.key("y", watch=list(names), watchFrames=8)["watched"]    # to 8 frames after the press
        rest = rh.shown_until(app, now_ns() + 1_000_000_000, names)
    finally:
        midi.cancel(SENDER)
    ev.expect(any(t == "Recording beat 1" for t in first["RecordStatusTitle"])
              and not any(t.startswith("Armed") for t in rest["RecordStatusTitle"]),
              "Status leaves “Armed” at once and shows “Recording beat 1” with the next Clock",
              "shown within 8 frames of Y: %r, then %r" % (first, rest))
    ev.expect(not any(b.startswith("In ") for b in first[BEAT_READOUT] + rest[BEAT_READOUT]),
              "… the Beat readout never shows “In 4”", "%r, then %r" % (first, rest))


@check("record-176")
def receive_touch_at_press(app, midi, ev):
    receive(app)
    t0 = now_ns() + 50_000_000
    try:
        midi.clock(SENDER, 30, beats=6, start=t0)
        record_page(app)
        trigger(app, "Touch")
        key(app, "y")
        dot, t_beat = next_dot(app, 5.0)
        if t_beat is None:
            ev.note("no beat dot lit within 5 s while armed in Receive (stopped); the touch was sent 2.5 s into the "
                    "clock instead, 1 s after the clock's own second beat counted from its first pulse")
            t_beat = t0 + 1_500_000_000
        t_send = max(t_beat + 1_000_000_000, now_ns() + 150_000_000)
        tempera_place(midi, 1, 1, at=t_send)
        before = rh.shown_until(app, t_send - 60_000_000)["RecordStatusTitle"]
        after = rh.shown_until(app, t_send + 200_000_000)["RecordStatusTitle"]
    finally:
        midi.cancel(SENDER)
    ev.expect(not any(t.startswith("Recording") for t in before) and after[-1:] == ["Recording beat 1"],
              "Status shows “Recording beat 1” at once, not at the next beat",
              "%r before the touch, %r by 200 ms after it (the next beat is about 1 s after it)" % (before, after))


@check("record-177")
def send_touch_after_beat(app, midi, ev):
    ports(app)
    set_tempo(app, 30)
    fkey(app, "f2")
    app.seg("ClockModeSeg", "Send")
    record_page(app)
    trigger(app, "Touch")
    key(app, "y")
    dot, t_beat = next_dot(app, 5.0)
    t_send = t_beat + 300_000_000
    m = midi.mark()
    tempera_place(midi, 1, 1, at=t_send)
    seen = titles_beats(app, t_send, (t_send - now_ns()) / 1e9 + 2.3)
    starts = [x for x in midi.since(m, clock=True) if x.text == "Start"]
    # the readings come a few hundred ms apart (sometimes more), so the moment is taken from the monitor's Start (next
    # expectation); here: nothing shows recording before 1.5 s, the first reading that does (title, or the Beat
    # readout, which can update a frame before the title) is within 2.4 s, and the first title is “Recording beat 1”
    rec = [ms for ms, t, b, _ in seen if t.startswith("Recording") or (b not in ("-", None, ""))]
    titles = [t for _, t, _, _ in seen if t.startswith("Recording")]
    ev.expect(rec and 1500 <= rec[0] <= 2400 and titles and titles[0] == "Recording beat 1",
              "Status stays armed for about 1.7 s and shows “Recording beat 1” at the next beat", "ms from the touch: %r" % seen)
    ev.expect(starts and abs((starts[0].t - t_send) / 1e6 - 1700) <= 60,
              "… when the monitor gets Start", "Start %r ms after the touch" % [round((s.t - t_send) / 1e6) for s in starts])


@check("record-178")
def send_start_take(app, midi, ev):
    ports(app)
    fkey(app, "f2")
    app.seg("ClockModeSeg", "Send")
    record_page(app)
    trigger(app, "Start")
    key(app, "y")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.key("space")
    seen = titles_beats(app, now_ns(), 1.2)
    got = midi.since(m, clock=True)
    start = first(got, "Start")
    clocks = [x.t for x in got if x.text == "Clock" and start and x.t >= start.t]
    gaps = [(b - a) / 1e6 for a, b in zip(clocks, clocks[1:])]
    before = [x.text for x in got if start and x.t < start.t and x.text in ("Clock", "Start", "Continue", "Stop")]
    # In Send the app sends Clock all the time, stopped too, so Clocks come before Start: what matters is that Start
    # comes before the take's Clocks and before no Stop or Continue.
    ev.expect(start is not None and not [t for t in before if t != "Clock"], "The monitor gets Start first (ahead of the "
              "take's Clocks; Send's Clock runs while stopped too)", repr(before[-5:]))
    ev.expect(len(gaps) > 20 and all(abs(g - 60000 / 128 / 24) < 2 for g in gaps),
              "… then Clock 24 a beat (19.5 ms apart at 128 BPM)",
              "%d Clocks, gaps %.2f–%.2f ms" % (len(clocks), min(gaps) if gaps else 0, max(gaps) if gaps else 0))
    ev.expect(any(t == "Recording beat 1" for _, t, _, _ in seen), "… as the take starts", repr(seen[:3]))


# ---- mac-record-voice ----

def hold(app, on=True):
    app.seg("HoldSeg", "On" if on else "Off")
    app.wait(frames=3)


@check("record-179")
def hold_on(app, midi, ev):
    ports(app)
    record_page(app)
    m = midi.mark()
    hold(app, True)
    app.wait(seconds=0.2)
    ev.equal(midi.texts(m), ["Note On 60 (C4) v100 ch1"], "The monitor gets Note On 60 (C4) velocity 100 on channel 1")
    ev.equal(app.status(), "Hold: On (C4)", "The message line shows “Hold: On (C4)”")


@check("record-180")
def hold_off(app, midi, ev):
    ports(app)
    record_page(app)
    hold(app, True)
    app.wait(seconds=0.2)
    m = midi.mark()
    hold(app, False)
    app.wait(seconds=0.2)
    ev.equal(midi.texts(m), ["Note Off 60 (C4) ch1"], "The monitor gets Note Off 60 (C4) on channel 1")
    ev.equal(app.status(), "Hold: Off", "… and the message line shows “Hold: Off”")


@check("record-181")
def hold_transport_lit(app, midi, ev):
    ports(app)
    record_page(app)
    hold(app, True)
    ev.expect("btn--on" in classes(app, "Hold"), "The transport's Hold (bottom right) is lit amber", classes(app, "Hold"))
    ev.equal(app.text("SoundStatus"), "Hold", "… and the status line shows “Hold”")


@check("record-182")
def transport_hold_sets_seg(app, midi, ev):
    ports(app)
    record_page(app)
    app.click(name="Hold")
    app.wait(frames=3)
    ev.equal(app.seg_value("HoldSeg"), "On", "Voice › Hold shows On lit")


@check("record-183")
def note_up(app, midi, ev):
    ports(app)
    record_page(app)
    app.click(name="HoldNoteUp")
    app.wait(frames=3)
    ev.equal(app.text("HoldNoteValue"), "C#4", "Note shows C#4")
    ev.equal(app.status(), "Hold note: C#4", "… and the message line “Hold note: C#4”")


@check("record-184")
def note_down(app, midi, ev):
    ports(app)
    record_page(app)
    app.click(name="HoldNoteDown")
    app.wait(frames=3)
    ev.equal(app.text("HoldNoteValue"), "B3", "Note shows B3")


@check("record-185")
def note_moves_held(app, midi, ev):
    ports(app)
    record_page(app)
    hold(app, True)
    app.wait(seconds=0.2)
    m = midi.mark()
    app.click(name="HoldNoteUp")
    app.wait(seconds=0.2)
    ev.equal(midi.texts(m), ["Note Off 60 (C4) ch1", "Note On 61 (C#4) v100 ch1"],
             "The monitor gets Note Off 60 then Note On 61 (C#4) velocity 100 on channel 1")


def hold_button(app, name, seconds):
    """Holds a button down for some seconds; returns the Note values seen with their times (s from the press)."""
    app.press(name=name)
    t0 = time.time()
    seen = []
    while time.time() - t0 < seconds:
        v = app.text("HoldNoteValue")
        if not seen or seen[-1][1] != v:
            seen.append((round(time.time() - t0, 2), v))
        app.wait(frames=1)
    app.release()
    app.wait(frames=3)
    return seen


@check("record-186")
def note_repeats(app, midi, ev):
    ports(app)
    record_page(app)
    seen = hold_button(app, "HoldNoteDown", 2.0)
    steps = len(seen) - 1
    later = [t for t, _ in seen[2:]]
    rate = (len(later) - 1) / (later[-1] - later[0]) if len(later) > 2 and later[-1] > later[0] else 0
    ev.expect(steps >= 8 and 6 <= rate <= 14, "Note steps down several times (about ten a second after the first), not just once",
              "%d steps, %.1f a second after the first; %r" % (steps, rate, seen))


@check("record-187")
def note_stops_low(app, midi, ev):
    ports(app)
    record_page(app)
    seen = hold_button(app, "HoldNoteDown", 8.0)
    before = app.text("HoldNoteValue")
    app.click(name="HoldNoteDown")
    app.wait(frames=3)
    after = app.text("HoldNoteValue")
    ev.equal(before, "C-1", "Note shows C-1 (held until it stopped changing)")
    ev.equal(after, "C-1", "… and the last press changes nothing")
    ev.note("values seen while held: %r … %r" % (seen[:3], seen[-3:]))


@check("record-188")
def note_stops_high(app, midi, ev):
    ports(app)
    record_page(app)
    seen = hold_button(app, "HoldNoteUp", 9.0)
    before = app.text("HoldNoteValue")
    app.click(name="HoldNoteUp")
    app.wait(frames=3)
    after = app.text("HoldNoteValue")
    ev.equal(before, "G9", "Note shows G9 (held until it stopped changing)")
    ev.equal(after, "G9", "… and the last press changes nothing")
    ev.note("values seen while held: %r … %r" % (seen[:3], seen[-3:]))


@check("record-189")
def note_kept_hold_not(app, midi, ev):
    ports(app)
    record_page(app)
    app.click(name="HoldNoteUp")
    app.wait(frames=2)
    app.click(name="HoldNoteUp")
    app.wait(frames=2)
    hold(app, True)
    app.wait(frames=3)
    app.restart()
    record_page(app)
    ev.equal(app.text("HoldNoteValue"), "D4", "Note shows D4")
    ev.equal(app.seg_value("HoldSeg"), "Off", "… and Hold shows Off")


@check("record-190")
def note_same_on_sound(app, midi, ev):
    ports(app)
    record_page(app)
    app.click(name="HoldNoteUp")
    app.wait(frames=3)
    fkey(app, "f5")
    if app.seg_value("SoundSectionSeg") != "Tracks":
        app.seg("SoundSectionSeg", "Tracks")
        app.wait(frames=3)
    ev.equal(app.text("HoldNoteValue"), "C#4", "Hold › Note there shows C#4 too")


@check("record-191")
def hold_follows_channel(app, midi, ev):
    ports(app)
    record_page(app)
    hold(app, True)
    setup_settings(app)
    app.wait(seconds=0.2)
    m = midi.mark()
    app.click(name="ChannelPlus")
    app.wait(seconds=0.3)
    got = [t for t in midi.texts(m) if "Note" in t]
    ev.equal(got, ["Note Off 60 (C4) ch1", "Note On 60 (C4) v100 ch2"],
             "The monitor gets Note Off 60 on channel 1, then Note On 60 velocity 100 on channel 2")


@check("record-192")
def hold_not_touch(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Touch")
    key(app, "y")
    hold(app, True)
    seen = watch(app, lambda: title(app), 1.0)
    ev.equal(seen, ["Armed: waiting for a touch"], "Status stays “Armed: waiting for a touch”")


@check("record-193")
def keep_in_take_on(app, midi, ev):
    ports(app)
    record_page(app)
    hold(app, True)
    trigger(app, "Now")
    length(app, 2)
    app.key("y")
    wait_take(app, 4.0)
    key(app, "z")
    ev.equal(readout(app, "NOTES"), "1", "Frame 1's Notes readout shows 1")


@check("record-194")
def kept_hold_plays(app, midi, ev):
    ports(app)
    record_page(app)
    hold(app, True)
    trigger(app, "Now")
    length(app, 2)
    app.key("y")
    wait_take(app, 4.0)
    hold(app, False)
    app.wait(seconds=0.2)
    t_play, got = play_from_first(app, midi, 1.6)
    on = first(got, "Note On 60 (C4) v100 ch1")
    off = first(got, "Note Off 60 (C4) ch1")
    seen = rel(got, t_play)
    ev.expect(on is not None and abs(on.t - t_play) < 30e6, "The monitor gets Note On 60 velocity 100 on channel 1 at frame 1's start",
              repr(seen))
    ev.expect(on is not None and off is not None and off.t > on.t and off.t - t_play <= 60000 / 128 * 2 * 1e6 + 30e6,
              "… and Note Off 60 by the end of frame 2", repr(seen))


@check("record-195")
def keep_in_take_off(app, midi, ev):
    ports(app)
    record_page(app)
    app.seg("KeepHoldSeg", "Off")
    hold(app, True)
    trigger(app, "Now")
    length(app, 2)
    app.key("y")
    wait_take(app, 4.0)
    key(app, "z")
    ev.equal(readout(app, "NOTES"), "0", "Frame 1's Notes readout shows 0")


@check("record-196")
def hold_off_during_take(app, midi, ev):
    ports(app)
    set_tempo(app, 30)
    record_page(app)
    hold(app, True)
    trigger(app, "Now")
    length(app, 2)
    app.key("y")
    wait_state(app, "Recording", 1.0)
    t0 = session_start(app)
    app.wait(seconds=max(0.0, (t0 + 1_000_000_000 - now_ns()) / 1e9))
    t_off = now_ns()
    hold(app, False)
    wait_take(app, 6.0)
    t_play, got = play_from_first(app, midi, 2.5)
    on = first(got, "Note On 60 (C4) v100 ch1")
    off = first(got, "Note Off 60 (C4) ch1")
    seen = rel(got, t_play)
    ev.expect(on is not None and abs(on.t - t_play) < 30e6, "The monitor gets Note On 60 at frame 1's start", repr(seen))
    ev.expect(on is not None and off is not None and abs((off.t - on.t) / 1e6 - (t_off - t0) / 1e6) <= 150,    # the switch's click lands 50–100 ms after t_off
              "… and Note Off 60 about 1 s later",
              "%s ms (Hold › Off pressed %d ms into the take)" % (round((off.t - on.t) / 1e6) if on and off else None,
                                                                 round((t_off - t0) / 1e6)))


@check("record-197")
def keep_off_kept(app, midi, ev):
    record_page(app)
    app.seg("KeepHoldSeg", "Off")
    app.wait(frames=3)
    app.restart()
    record_page(app)
    ev.equal(app.seg_value("KeepHoldSeg"), "Off", "Keep in take shows Off lit")


@check("record-198")
def overlay_tip(app, midi, ev):
    record_page(app)
    tip = "Overlay Keyboard: turn on Send MIDI notes on the Tempera to record it too."
    found = app.find(text=tip)
    keys_from = app.one(name="KeysFrom")
    ev.expect(bool(found) and found[0]["rect"][1] > keys_from["rect"][1] + keys_from["rect"][3] - 1,
              "Voice ends with “%s” (under Keys from)" % tip,
              "%r; Keys from at %r" % ([(e["path"], e["rect"]) for e in found], keys_from["rect"]))


def menu_open_items(app, name):
    app.click(name=name)
    app.wait(frames=4)
    items = app.find(cls="unity-base-dropdown__item")
    labels = app.find(cls="unity-base-dropdown__label")
    out = []
    for e in items:
        y0, y1 = e["rect"][1] - 1, e["rect"][1] + e["rect"][3]
        out.append(next((l.get("text") for l in labels if y0 <= l["rect"][1] <= y1), None))
    app.key("esc")
    app.wait(frames=3)
    return out


@check("record-199")
def keys_from_list(app, midi, ev):
    ports(app)
    record_page(app)
    items = menu_open_items(app, "KeysFrom")
    inputs = [p for p in app.one(name="InDevice")["choices"] if p not in ("Choose a device",)]
    ev.expect(items[:1] == ["None"] and KEYS in items and SENDER not in items,
              "The list shows None, then every input, including the keyboard, but not the sender",
              "list %r; In's inputs %r" % (items, inputs))


def keys_from(app, choice=KEYS):
    app.choose("KeysFrom", choice)
    app.wait(frames=4)


@check("record-200")
def keys_from_chosen(app, midi, ev):
    ports(app)
    record_page(app)
    keys_from(app)
    ev.equal(app.status(), "Keys from: TM Keys", "The message line shows “Keys from: TM Keys”")
    shown = poll(app, lambda: voice_text(app), lambda v: v.startswith("No note yet"), 1.0)
    ev.equal(shown, "No note yet: play TM Keys, or turn on Hold", "Status's last line reads “No note yet: play TM Keys, or turn on Hold”")


def keys_ready(app):
    ports(app)
    record_page(app)
    keys_from(app)
    app.wait(seconds=0.2)


@check("record-201")
def keys_note_on(app, midi, ev):
    keys_ready(app)
    m = midi.mark()
    midi.note_on(KEYS, 64, 90, 3)
    app.wait(seconds=0.3)
    ev.equal(midi.texts(m), ["Note On 64 (E4) v90 ch1"], "The monitor gets Note On 64 (E4) velocity 90 on channel 1")
    shown = poll(app, lambda: voice_text(app), lambda v: v == "Notes: TM Keys E4", 1.0)
    ev.equal(shown, "Notes: TM Keys E4", "Status's last line reads “Notes: TM Keys E4”")
    midi.note_off(KEYS, 64, 3)


@check("record-202")
def keys_note_off(app, midi, ev):
    keys_ready(app)
    m = midi.mark()
    midi.note_on(KEYS, 64, 90, 3)
    time.sleep(0.05)
    midi.note_off(KEYS, 64, 3)
    app.wait(seconds=0.3)
    ev.equal(midi.texts(m), ["Note On 64 (E4) v90 ch1", "Note Off 64 (E4) ch1"], "The monitor gets Note Off 64 on channel 1 after the Note On")


@check("record-203")
def keys_velocity_0(app, midi, ev):
    keys_ready(app)
    m = midi.mark()
    midi.note_on(KEYS, 64, 90, 3)
    time.sleep(0.05)
    midi.note_on(KEYS, 64, 0, 3)
    app.wait(seconds=0.3)
    ev.equal(midi.texts(m), ["Note On 64 (E4) v90 ch1", "Note Off 64 (E4) ch1"], "The monitor gets Note Off 64 on channel 1 for the second")


@check("record-204")
def keys_again(app, midi, ev):
    keys_ready(app)
    m = midi.mark()
    midi.note_on(KEYS, 64, 90, 3)
    time.sleep(0.05)
    midi.note_on(KEYS, 64, 90, 3)
    app.wait(seconds=0.3)
    ev.equal(midi.texts(m), ["Note On 64 (E4) v90 ch1", "Note Off 64 (E4) ch1", "Note On 64 (E4) v90 ch1"],
             "For the second, the monitor gets Note Off 64 then Note On 64 velocity 90 on channel 1")
    midi.note_off(KEYS, 64, 3)


@check("record-205")
def keys_off_alone(app, midi, ev):
    keys_ready(app)
    m = midi.mark()
    midi.note_off(KEYS, 64, 3)
    app.wait(seconds=0.3)
    ev.equal(midi.texts(m), [], "The monitor gets nothing")


@check("record-206")
def keys_off_own_channel(app, midi, ev):
    keys_ready(app)
    midi.note_on(KEYS, 64, 90, 3)
    app.wait(seconds=0.2)
    setup_settings(app)
    app.click(name="ChannelPlus")
    app.wait(seconds=0.2)
    m = midi.mark()
    midi.note_off(KEYS, 64, 3)
    app.wait(seconds=0.3)
    ev.equal(midi.texts(m), ["Note Off 64 (E4) ch1"], "The monitor gets Note Off 64 on channel 1")


@check("record-207")
def keys_none_releases(app, midi, ev):
    keys_ready(app)
    midi.note_on(KEYS, 64, 90, 3)
    app.wait(seconds=0.2)
    m = midi.mark()
    keys_from(app, "None")
    app.wait(seconds=0.2)
    ev.equal(midi.texts(m), ["Note Off 64 (E4) ch1"], "The monitor gets Note Off 64 on channel 1")
    ev.equal(app.status(), "Keys from: None", "… and the message line shows “Keys from: None”")
    midi.note_off(KEYS, 64, 3)


@check("record-208")
def keys_quit_releases(app, midi, ev):
    keys_ready(app)
    midi.note_on(KEYS, 64, 90, 3)
    app.wait(seconds=0.2)
    m = midi.mark()
    app.stop()
    time.sleep(0.5)
    ev.equal(midi.texts(m), ["Note Off 64 (E4) ch1"], "The monitor gets Note Off 64 on channel 1 before the app closes")
    ev.note("quit with the driver's quit command (Application.Quit, as the app's own Quit menu item does): the driver can't "
            "press Cmd+Q, which macOS handles in the menu bar")
    midi.note_off(KEYS, 64, 3)


@check("record-209")
def keys_dont_cut_hold(app, midi, ev):
    ports(app)
    record_page(app)
    hold(app, True)
    keys_from(app)
    app.wait(seconds=0.2)
    m = midi.mark()
    midi.note_on(KEYS, 60, 90, 3)
    time.sleep(0.1)
    midi.note_off(KEYS, 60, 3)
    app.wait(seconds=0.3)
    got = midi.texts(m)
    ev.expect("Note On 60 (C4) v90 ch1" in got, "The monitor gets Note On 60 velocity 90 on channel 1", repr(got))
    ev.expect(not any(t.startswith("Note Off 60") for t in got), "… but no Note Off 60: Hold still holds it", repr(got))


@check("record-210")
def keys_as_in(app, midi, ev):
    keys_ready(app)
    app.choose("InDevice", KEYS)
    app.wait(frames=4)
    record_page(app)
    shown = app.one(name="KeysFrom").get("text")
    lines = log_texts(app)
    ev.equal(shown, "None", "Voice › Keys from shows None")
    ev.expect("Keys from: None, as TM Keys is In" in lines, "… and the log has “Keys from: None, as TM Keys is In”",
              repr(lines[-6:]))


@check("record-211")
def keys_kept(app, midi, ev):
    keys_ready(app)
    app.restart()
    record_page(app)
    app.wait(seconds=0.3)
    ev.equal(app.one(name="KeysFrom").get("text"), KEYS, "Voice › Keys from shows TM Keys")
    m = midi.mark()
    midi.note_on(KEYS, 64, 90, 3)
    got = midi.wait_for("Note On 64 (E4) v90 ch1", m, timeout=1.0)
    midi.note_off(KEYS, 64, 3)
    ev.expect(got is not None, "… and a keyboard note reaches the monitor", repr(midi.texts(m)))


@check("record-212")
def keys_same_on_setup(app, midi, ev):
    keys_ready(app)
    setup_settings(app)
    ev.equal(app.one(name="KeysFrom").get("text"), KEYS, "Ports › Keys from shows TM Keys")


@check("record-213")
def keys_note_touch(app, midi, ev):
    ports(app)
    record_page(app)
    keys_from(app)
    trigger(app, "Touch")
    touch_starts(app, "At the press")
    key(app, "y")
    midi.note_on(KEYS, 64, 90, 3)
    shown = wait_title(app, "Recording beat 1", 0.6)
    midi.note_off(KEYS, 64, 3)
    ev.equal(shown, "Recording beat 1", "Status shows “Recording beat 1”")


@check("record-214")
def keys_recorded_app_channel(app, midi, ev):
    ports(app)
    record_page(app)
    keys_from(app)
    trigger(app, "Now")
    length(app, 1)
    app.key("y")
    midi.note_on(KEYS, 64, 90, 3)
    off_at(KEYS, midi, now_ns() + 100_000_000, 64, 3)
    app.wait(seconds=0.15)
    keys_from(app, "None")
    wait_take(app, 4.0)
    t_play, got = play_from_first(app, midi, 1.0)
    texts = [x.text for x in got]
    ev.expect(in_order(texts, ["Note On 64 (E4) v90 ch1", "Note Off 64 (E4) ch1"]),
              "The monitor gets Note On 64 velocity 90 and Note Off 64 on channel 1 from the take", repr(rel(got, t_play)))


# ---- mac-record-click ----

def dots_over(app, seconds):
    """(s, lit dot) each time the lit dot changes over some seconds."""
    seen, t0 = [], time.time()
    while time.time() - t0 < seconds:
        d = lit_dot(app)
        if not seen or seen[-1][1] != d:
            seen.append((round(time.time() - t0, 2), d))
        app.wait(frames=1)
    return seen


@check("record-215")
def dots_while_armed(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Touch")
    key(app, "y")
    ev.equal(app.seg_value("ClickSeg"), "Off", "(Click is Off)")
    seen = dots_over(app, 3.0)
    lits = [(t, d) for t, d in seen if d is not None]
    order_ok = all((b - a) % 4 == 1 for (_, a), (_, b) in zip(lits, lits[1:]))
    starts = [t for t, d in lits]
    gaps = [round(b - a, 2) for a, b in zip(starts, starts[1:])]
    ev.expect(len(lits) >= 5 and order_ok and all(abs(g - 60 / 128) < 0.12 for g in gaps),
              "The dots light one after another, one a beat, even with Click Off", "%r; gaps %r" % (seen, gaps))


@check("record-216")
def dots_dark_idle(app, midi, ev):
    ports(app)
    record_page(app)
    seen = dots_over(app, 3.0)
    ev.expect(all(d is None for _, d in seen), "None of the dots lights", repr(seen))


@check("record-217")
def dots_dark_after_disarm(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Touch")
    key(app, "y")
    app.wait(seconds=60 / 128 * 2)
    key(app, "y")
    seen = dots_over(app, 3.0)
    ev.expect(all(d is None for t, d in seen if t >= 1.0), "No dot lights after the first second", repr(seen))


@check("record-220")
def rec_results_off_by_arm(app, midi, ev):
    ports(app)
    fkey(app, "f3")
    app.seg("RecResultsSeg", "On")
    app.wait(frames=3)
    key(app, "y")
    ev.equal(app.seg_value("RecResultsSeg"), "Off", "Rec results shows Off")
    lines = log_texts(app)
    ev.expect(in_order(lines, ["Rec results: Off", "Recording armed (Either, Replace)"]),
              "… the log has “Rec results: Off”, then “Recording armed (Either, Replace)”", repr(lines[-6:]))


@check("record-221")
def rec_results_disarms(app, midi, ev):
    ports(app)
    record_page(app)
    key(app, "y")
    fkey(app, "f3")
    app.seg("RecResultsSeg", "On")
    app.wait(frames=3)
    record_page(app)
    n, lits = flashes(app, 1.0)
    ev.expect(n == 0 and lits == [False], "● Record stops flashing", repr(lits))
    lines = log_texts(app)
    ev.expect(in_order(lines, ["Recording disarmed", "Rec results: On"]), "… the log has “Recording disarmed”, then “Rec results: On”",
              repr(lines[-6:]))


@check("record-222")
def rec_transforms_status(app, midi, ev):
    ports(app)
    fkey(app, "f3")
    app.seg("RecResultsSeg", "On")
    app.wait(frames=3)
    ev.equal(app.text("RecordStatus"), "Rec transforms", "The status line under the readouts shows “Rec transforms”")


@check("record-223")
def rec_results_locked(app, midi, ev):
    ports(app)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    fkey(app, "f3")
    ev.expect(not enabled(app, "RecResultsSeg"), "Settings › Rec results is dimmed",
              "enabled %r; recorder %s" % (enabled(app, "RecResultsSeg"), state(app)))
