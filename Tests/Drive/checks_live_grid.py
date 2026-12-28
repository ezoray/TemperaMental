"""The grid and the Tempera while a take runs: what's played shows at once and for the whole of its beat, and the app doesn't
take it off the Tempera before the beat is over (draft Docs/test-plan/drafts/live.json). Shared steps in record_helpers.py.

Moments are in ns by the helper's clock, which the monitor's messages are timed by too."""

import time

from drive import SENDER, now_ns
from plan import check
from common import colour_at
from record_helpers import (ports, record_page, set_tempo, mode, trigger, touch_starts, quantise, next_dot, draw, poll, readout,
                            state, wait_state, tempera_place, on_at, off_at, msgs, first)

S = 1_000_000_000


def until(t):
    time.sleep(max(0.0, (t - now_ns()) / S))


def set_up(app, how, begins, bpm, frames=4, red=True, clock="Send", starts=None, step=None):
    """The steps before the take: the ports, empty frames (Red at column 8, row 8 in the first) or, with frames None,
    Pattern.mid's frame 2; the clock's mode (None leaves it Internal); the tempo (None in Receive) and Record's settings."""
    ports(app)
    if frames is None:
        app.dialogs([app.stage("Pattern.mid")])
        app.click(name="Load")
        poll(app, lambda: readout(app, "FRAME"), lambda f: (f or "").endswith("/ 8"))
        app.key("c")
    else:
        if red:
            draw(app, "Red", 8, 8)
        for _ in range(frames - 1):
            app.key("k")
            app.wait(frames=2)
        app.key("z")
    app.wait(frames=3)
    if clock:
        app.page("Play")
        app.seg("ClockModeSeg", clock)
    record_page(app)
    if bpm:
        set_tempo(app, bpm)
    mode(app, how)
    trigger(app, begins)
    if starts:
        touch_starts(app, starts)
    if step:
        quantise(app, step)


def begin(app, midi, key="y"):
    """Presses a key that starts playback; the first beat's moment, from the Start the monitor gets."""
    mark = midi.mark()
    app.key(key)
    return midi.wait_for("Start", mark).t


def touch(midi, column=1, row=1):
    """The sender plays a cell now; the moment."""
    t = now_ns()
    tempera_place(midi, column, row)
    return t


def seen(app, start, end, column=1, row=1):
    """Every colour a cell shows between two moments, without repeats."""
    until(start)
    colours = []
    while not colours or now_ns() < end:
        c = colour_at(app, column, row)
        if not colours or colours[-1] != c:
            colours.append(c)
    return colours


def taken_off(midi, mark, t, cell=0):
    """How long after t the app first took a cell off the Tempera (s); None if it hasn't."""
    m = first(msgs(midi, mark), "CC 12 = %d ch1" % cell)
    return None if m is None else round((m.t - t) / S, 3)


def about(s, wanted):
    return s is not None and wanted - 0.05 <= s <= wanted + 0.1


# ---- the touch that begins the take ----

@check("live-1")
def replace_first_touch(app, midi, ev):
    set_up(app, "Replace", "Touch", 30, clock=None, starts="At the press")
    app.key("y")
    wait_state(app, "Armed", 2.0)
    t = touch(midi)
    ev.equal(seen(app, t + 0.3 * S, t + 1.9 * S), ["Blue"], "Blue at column 1, row 1 from 0.3 s after the touch to the end of its beat")
    ev.equal(seen(app, t + 2.15 * S, t + 3 * S), ["Blue"], "Blue there in the second beat")


@check("live-2")
def overdub_first_touch(app, midi, ev):
    set_up(app, "Overdub", "Touch", 30, clock=None, starts="At the press")
    app.key("y")
    wait_state(app, "Armed", 2.0)
    mark = midi.mark()
    t = touch(midi)
    before = seen(app, t + 0.3 * S, t + S)
    ev.equal(colour_at(app, 8, 8), "Red", "Frame 1's Red at column 8, row 8 a second after the touch")
    ev.equal((before, seen(app, t + 1.1 * S, t + 1.9 * S)), (["Blue"], ["Blue"]),
             "Blue at column 1, row 1 from 0.3 s after the touch to the end of its beat")
    until(t + 2.4 * S)
    off = taken_off(midi, mark, t)
    ev.expect(about(off, 2.0), "The first CC 12 = 0 as the second beat begins, 2 s after the touch", off)


@check("live-3")
def overdub_waits_for_beat(app, midi, ev):
    set_up(app, "Overdub", "Touch", 30, clock=None, starts="On the beat")
    app.key("y")
    wait_state(app, "Armed", 2.0)
    _, beat = next_dot(app)
    mark = midi.mark()
    tempera_place(midi, 1, 1, at=int(beat + 1.4 * S))
    beat += 2 * S
    ev.equal(seen(app, beat + 0.2 * S, beat + 1.9 * S), ["Blue"], "Blue at column 1, row 1 for the whole beat the take begins with")
    until(beat + 2.4 * S)
    off = taken_off(midi, mark, beat)
    ev.expect(about(off, 2.0), "The first CC 12 = 0 as the beat after it begins, 2 s after the take", off)


def punch_in(app, midi, ev, how):
    set_up(app, how, "Touch", 60, starts="On the beat")
    mark = midi.mark()
    t = begin(app, midi, "space")
    app.key("y")
    tempera_place(midi, 1, 1, at=int(t + 1.6 * S))
    ev.equal(seen(app, t + 2.15 * S, t + 2.9 * S), ["Blue"], "Blue at column 1, row 1 for the whole of the third beat")
    until(t + 3.4 * S)
    return taken_off(midi, mark, t)


@check("live-4")
def overdub_punch_in(app, midi, ev):
    off = punch_in(app, midi, ev, "Overdub")
    ev.expect(about(off, 3.0), "The first CC 12 = 0 with the fourth beat, 3 s after playback began", off)


@check("live-5")
def replace_punch_in(app, midi, ev):
    ev.equal(punch_in(app, midi, ev, "Replace"), None, "No CC 12 = 0 by 0.4 s into the fourth beat")
    ev.equal(colour_at(app, 1, 1), "Blue", "Blue still at column 1, row 1 then")


# ---- a take that's running ----

def just_after_beats(app, midi, ev, how):
    set_up(app, how, "Now", 60, frames=6, red=False)
    t = begin(app, midi)
    for n in range(1, 5):
        tempera_place(midi, n, 1, at=int(t + n * S) + 2_000_000)
    got = []
    for n in range(1, 5):
        until(t + (n + 0.3) * S)
        early = colour_at(app, n, 1)
        until(t + (n + 0.75) * S)
        got.append((early, colour_at(app, n, 1)))
    ev.equal(got, [("Blue", "Blue")] * 4, "Each touch on the grid 0.3 s and 0.75 s into its beat")


@check("live-6")
def replace_just_after_beats(app, midi, ev):
    just_after_beats(app, midi, ev, "Replace")


@check("live-7")
def overdub_just_after_beats(app, midi, ev):
    just_after_beats(app, midi, ev, "Overdub")


def then_note(app, midi, ev, how):
    set_up(app, how, "Now", 60, frames=3, red=False)
    t = begin(app, midi)
    tempera_place(midi, 1, 1, at=int(t + 1.2 * S))
    on_at(SENDER, midi, int(t + 1.45 * S), 60)
    off_at(SENDER, midi, int(t + 1.95 * S), 60)
    ev.equal(seen(app, t + 1.32 * S, t + 1.4 * S), ["Blue"], "Blue at column 1, row 1 before the note")
    ev.equal(seen(app, t + 1.55 * S, t + 1.9 * S), ["Blue"], "Blue there after it")


@check("live-8")
def replace_then_note(app, midi, ev):
    then_note(app, midi, ev, "Replace")


@check("live-9")
def overdub_then_note(app, midi, ev):
    then_note(app, midi, ev, "Overdub")


@check("live-10")
def overdub_own_event(app, midi, ev):
    set_up(app, "Overdub", "Now", 30, frames=None)
    t = begin(app, midi)
    tempera_place(midi, 2, 1, at=int(t + 0.2 * S))
    before = seen(app, t + 0.35 * S, t + 0.45 * S, 2, 1)
    between = seen(app, t + 0.65 * S, t + 1.3 * S, 2, 1)
    yellow = colour_at(app, 4, 4)
    after = seen(app, t + 1.65 * S, t + 1.85 * S, 2, 1)
    ev.equal((before, between, after), (["Blue"], ["Blue"], ["Blue"]),
             "Blue at column 2, row 1 before Yellow appears, while it's there and once it has gone")
    ev.equal((yellow, colour_at(app, 4, 4)), ("Yellow", None), "Yellow at column 4, row 4 between its two events, and not after them")


# ---- Quantise ----

@check("live-11")
def quantised_to_next_beat(app, midi, ev):
    set_up(app, "Overdub", "Now", 60, step="1/8")
    mark = midi.mark()
    t = begin(app, midi)
    tempera_place(midi, 1, 1, at=int(t + 1.85 * S))
    ev.equal(seen(app, t + 1.93 * S, t + 1.95 * S), ["Blue"], "Blue at column 1, row 1 0.08 s after the touch")
    ev.equal(seen(app, t + 2.1 * S, t + 2.8 * S), ["Blue"], "Blue there for the whole of the third beat")
    ev.equal(readout(app, "FRAME"), "3 / 4", "in frame 3")
    until(t + 3.4 * S)
    off = taken_off(midi, mark, t)
    ev.expect(about(off, 3.0), "The first CC 12 = 0 with the fourth beat, 3 s after the take began", off)


@check("live-12")
def quantised_onto_own_event(app, midi, ev):
    set_up(app, "Overdub", "Now", 30, frames=None, step="1/16")
    mark = midi.mark()
    t = begin(app, midi)
    tempera_place(midi, 4, 4, at=int(t + 0.35 * S))
    ev.equal(seen(app, t + 0.45 * S, t + 1.4 * S, 4, 4), ["Blue"], "Blue at column 4, row 4 from 0.1 s after the touch, past the Yellow's moment (0.5 s)")
    ev.equal(seen(app, t + 1.65 * S, t + 1.85 * S, 4, 4), [None], "Nothing there once frame 2 has removed it (1.5 s)")
    m = first([x for x in msgs(midi, mark) if x.t < t + 1.9 * S], "CC 11 = 27 ch1")
    ev.equal(m and m.text, None, "No CC 11 = 27 in the beat")
    off = taken_off(midi, mark, t, 27)
    ev.expect(about(off, 1.5), "CC 12 = 27 1.5 s into it", off)


# ---- the end of a take ----

@check("live-13")
def ended_with_note_held(app, midi, ev):
    set_up(app, "Overdub", "Now", 30, frames=2, red=False)
    t = begin(app, midi)
    tempera_place(midi, 1, 1, at=int(t + 0.3 * S))
    on_at(SENDER, midi, int(t + 0.5 * S), 60)
    off_at(SENDER, midi, int(t + 2.7 * S), 60)
    until(t + 0.8 * S)
    app.key("y")
    ev.equal(wait_state(app, "Idle", 1.0), "Idle", "The take ended in its first beat")
    ev.equal(seen(app, t + 1.1 * S, t + 1.9 * S), ["Blue"], "Blue at column 1, row 1 until that beat is over")
    ev.equal(seen(app, t + 2.15 * S, t + 2.6 * S), [None], "Nothing there in the second")


@check("live-15")
def source_starts_again(app, midi, ev):
    set_up(app, "Overdub", "Start", None, clock="Receive", step="1/8")
    app.key("y")
    wait_state(app, "Armed", 2.0)
    mark = midi.mark()
    t = now_ns() + S // 2
    again = t + int(1.9 * S)
    try:
        midi.clock(SENDER, 60, beats=4, start=t, transport_start=True)
        tempera_place(midi, 1, 1, at=t + int(1.8 * S))
        midi.send_at(SENDER, again, 0xFA)
        until(t + 1.5 * S)
        ev.equal((state(app), readout(app, "FRAME")), ("Recording", "2 / 4"), "The take is in frame 2 half way through the second beat")
        ev.equal(seen(app, again + 0.2 * S, again + 0.8 * S), [None], "Nothing at column 1, row 1 once the source has started again")
        ev.equal((colour_at(app, 8, 8), readout(app, "FRAME"), state(app)), ("Red", "1 / 4", "Idle"),
                 "Frame 1 plays, with its Red, and the take has ended")
    finally:
        midi.cancel(SENDER)
    off = taken_off(midi, mark, again)
    ev.expect(off is not None and 0 <= off <= 0.15, "CC 12 = 0 as frame 1 begins, not a beat (1 s) later", off)
