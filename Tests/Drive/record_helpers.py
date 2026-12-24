"""Helpers for the record area's checks (checks_record*.py): the Record page's controls and readings, and the plan's
terms for recording (the sender plays the Tempera, the keyboard is Keys from).

The Tempera's Control channel is 16: notes 96–99 select Blue, Red, Yellow, Green; note (c − 1) × 12 + (r − 1) places at
column c, row r and its Note Off removes it. Notes on other channels are the Overlay Keyboard's.
"""

import time

from drive import SENDER, KEYS, MONITOR, now_ns, DriveError
from common import out_monitor, colour_at, emitters

CONTROL = 16
SELECT = {"Blue": 96, "Red": 97, "Yellow": 98, "Green": 99}


def place_note(column, row):
    """The Control-channel note that places at column c, row r."""
    return (column - 1) * 12 + (row - 1)


def cell(column, row):
    return (column - 1) * 8 + (row - 1)


# ---- Record's In router (see record-2 and record-27) ----

def ports(app):
    """Choose the sender as In and the monitor as Out (top right)."""
    app.choose("InDevice", SENDER)
    out_monitor(app)
    app.wait(frames=3)


def fkey(app, key):
    app.key(key)
    app.wait(frames=3)


def record_page(app):
    """Open the Record page (F4)."""
    fkey(app, "f4")


def setup_settings(app):
    """Open Setup › Settings (F6)."""
    fkey(app, "f6")
    if app.seg_value("SetupSectionSeg") != "Settings":
        app.seg("SetupSectionSeg", "Settings")
        app.wait(frames=2)


# ---- settings ----

def setting(app, seg, option):
    app.seg(seg, option)
    app.wait(frames=1)


def trigger(app, option):
    setting(app, "RecordTriggerSeg", option)


def mode(app, option):
    setting(app, "RecordModeSeg", option)


def start_from(app, option):
    setting(app, "RecordStartSeg", option)


def length(app, option):
    setting(app, "RecordLengthSeg", str(option))


def count_in(app, option):
    setting(app, "CountInSeg", option)


def touch_starts(app, option):
    setting(app, "TouchStartSeg", option)


def quantise(app, option):
    setting(app, "QuantiseSeg", option)


def loop(app, on=True):
    setting(app, "LoopSeg", "On" if on else "Off")


def set_tempo(app, bpm):
    """Set the tempo: a click on Tempo's slider near the value, then − or + until it shows it."""
    s = app.one(name="BpmSlider")
    lo, hi = s["range"]
    x, y, w, h = s["rect"]
    frac = (bpm - lo) / float(hi - lo)
    app.click(x=x + 7 + frac * (w - 14), y=y + h / 2)
    app.wait(frames=2)
    for _ in range(60):
        shown = int(app.text("BpmValue"))
        if shown == bpm:
            return shown
        app.click(name="BpmPlus" if shown < bpm else "BpmMinus")
        app.wait(frames=1)
    return int(app.text("BpmValue"))


# ---- reading ----

def title(app):
    return app.text("RecordStatusTitle")


def state(app):
    return app.get("MidiRecorder:State")


def poll(app, read, ok, timeout=5.0):
    """Reads until ok(value) or the time is up; returns the last value read."""
    until = time.time() + timeout
    while True:
        value = read()
        if ok(value) or time.time() > until:
            return value
        app.wait(frames=1)


def wait_title(app, want, timeout=5.0):
    wants = want if isinstance(want, (list, tuple, set)) else [want]
    return poll(app, lambda: title(app), lambda t: t in wants, timeout)


def shown_until(app, t_end, names=("RecordStatusTitle",)):
    """Every text the named elements show, frame by frame, until a moment (ns, the helper's clock): {name: [texts]}. One
    command, so nothing is missed and the moment is good to a few frames; separate readings can be 350 ms apart."""
    seconds = max(0.02, (t_end - now_ns()) / 1e9)
    return app.send("wait", seconds=seconds, watch=list(names), watchFrames=1, _timeout=seconds + 30)["watched"]


def wait_state(app, want, timeout=5.0):
    return poll(app, lambda: state(app), lambda s: s == want, timeout)


def wait_take(app, timeout=20.0):
    """Waits for a take to begin (if it hasn't) and end ("wait for Status to show Ready": read from the recorder, as the
    idle title depends on the Status line's router); returns the recorder's state."""
    wait_state(app, "Recording", 3.0)
    s = wait_state(app, "Idle", timeout)
    app.wait(frames=2)
    return s


def many_takes(app, n):
    """The first n takes, one beat each at 1000 BPM (set here, with Trigger Now and Length 1); how many were made. Each is
    waited for by its number: one that short can begin and end between two readings of the recorder's state."""
    set_tempo(app, 1000)
    record_page(app)
    trigger(app, "Now")
    length(app, 1)
    made = 0
    for number in range(1, n + 1):
        app.key("y")
        made = poll(app, lambda: app.get("TakeManager:Last"), lambda last: last == number, 3.0)
        wait_state(app, "Idle", 3.0)
    app.wait(frames=3)
    return made


def watch(app, read, seconds):
    """Every distinct value read over some seconds, in order."""
    seen = []
    until = time.time() + seconds
    while time.time() < until:
        v = read()
        if not seen or seen[-1] != v:
            seen.append(v)
        app.wait(frames=1)
    return seen


def readout(app, label):
    return app.readouts().get(label)


def frame_total(app):
    shown = readout(app, "FRAME") or ""
    return shown.split("/")[-1].strip()


def classes(app, name, **kw):
    return app.one(name=name, **kw)["cls"].split()


def enabled(app, name, **kw):
    return bool(app.one(name=name, **kw).get("enabled"))


def record_lit(app):
    return "btn--rec" in classes(app, "RecordTransport")


def flashes(app, seconds=2.0):
    """How often ● Record turned red or back over some seconds."""
    seen = watch(app, lambda: record_lit(app), seconds)
    return len(seen) - 1, seen


def lit_dot(app):
    for i in range(4):
        if "beat-dot--lit" in classes(app, "BeatDot%d" % i):
            return i
    return None


def next_dot(app, timeout=6.0):
    """Waits for a beat dot to light (another than the one lit now); returns (dot, the beat's time in ns). The time is the
    clock's own for that beat (the metronome's), on the helper's clock: Stopwatch ticks are 100 ns of CLOCK_UPTIME_RAW."""
    before = lit_dot(app)
    until = time.time() + timeout
    while time.time() < until:
        d = lit_dot(app)
        if d is not None and d != before:
            return d, int(app.get("MetronomeManager:beatTimestamp")) * 100
        before = d
        app.wait(frames=1)
    return None, None


def log_texts(app):
    """Setup › Log's messages, oldest first (opens Setup › Log, as a user reads it)."""
    fkey(app, "f6")
    if app.seg_value("SetupSectionSeg") != "Log":
        app.seg("SetupSectionSeg", "Log")
    app.wait(frames=4)
    return [e.get("text") for e in app.find(cls="log-text", within={"name": "LogList"})]


def in_order(lines, wanted):
    """True if the wanted lines appear in lines in that order (others may come between)."""
    i = 0
    for line in lines:
        if i < len(wanted) and line == wanted[i]:
            i += 1
    return i == len(wanted)


def take_rows(app):
    """Takes' rows: (number, text, detail, outlined)."""
    rows = []
    for r in app.find(cls="take", within={"name": "TakeList"}):
        t = [e.get("text") for e in app.find(type="Label", within={"name": r["name"]})]
        rows.append((t[0] if t else None, t[1] if len(t) > 1 else None, t[2] if len(t) > 2 else None,
                     "take--shown" in r["cls"].split()))
    return rows


def take_in_sight(app):
    """Whether the outlined take's row is wholly inside the list, which has room for about two and scrolls."""
    view = app.one(name="TakeList")["rect"]
    row = app.one(cls="take--shown", within={"name": "TakeList"})["rect"]
    return row[1] >= view[1] - 0.5 and row[1] + row[3] <= view[1] + view[3] + 0.5


def no_takes_text(app):
    found = app.find(name="NoTakes")
    return found[0].get("text") if found else None


def tooltip(app, name, **kw):
    app.move(name=name, **kw)
    app.wait(seconds=1.0)
    return [e.get("text") for e in app.find(cls="tooltip--shown")]


def draw(app, colour, column, row):
    """Draw a colour at a cell (picks the colour above the grid first)."""
    app.click(name="Draw" + colour)
    app.wait(frames=2)
    app.click_cell(column, row)


def tempera_place(midi, column, row, at=None):
    """The sender plays the Tempera: Note On at column c, row r on the Control channel."""
    note = place_note(column, row)
    if at:
        return midi.send_at(SENDER, at, 0x90 | (CONTROL - 1), note, 100)
    return midi.note_on(SENDER, note, 100, CONTROL)


def tempera_remove(midi, column, row, at=None):
    note = place_note(column, row)
    if at:
        return midi.send_at(SENDER, at, 0x80 | (CONTROL - 1), note, 0)
    return midi.note_off(SENDER, note, CONTROL)


def tempera_select(midi, colour):
    return midi.note_on(SENDER, SELECT[colour], 100, CONTROL)


def on_at(port, midi, t, note, velocity=100, channel=1):
    return midi.send_at(port, t, 0x90 | (channel - 1), note, velocity)


def off_at(port, midi, t, note, channel=1):
    return midi.send_at(port, t, 0x80 | (channel - 1), note, 0)


def msgs(midi, mark, port=MONITOR, clock=False):
    return midi.since(mark, port, clock)


def first(messages, text, after=None):
    for m in messages:
        if m.text == text and (after is None or m.t >= after):
            return m
    return None
