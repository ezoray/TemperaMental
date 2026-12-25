"""Helpers for the keys area's checks (checks_keys.py, checks_keys_list.py): a key press together with what the message
line showed and the Log kept meanwhile, the set-ups the locked-key checks share (recording, playing), Setup › Keys rows
and tooltips."""

import time

from common import colour_at, emitters, out_monitor, lit
from drive import MONITOR, SENDER, DriveError

COLOURS = ["Blue", "Red", "Yellow", "Green"]


# ---- what the message line says ----

def history(app):
    """Everything the message line has said since the start, oldest first (the Setup page's Log; temporary messages
    too, but not incoming MIDI). It holds the last 100."""
    return [h["Text"] for h in app.get("LogMan:History")]


class Seen:
    """What a press made the message line show: shown (every text it showed, the one before the press first), logged
    (messages logged meanwhile, in order) and the other watched elements' texts."""

    def __init__(self, before, shown, logged, watched):
        self.before, self.shown, self.logged, self.watched = before, shown, logged, watched

    @property
    def new(self):
        """Texts the line showed that it didn't show before the press."""
        return [t for t in self.shown if t != self.before]

    def __repr__(self):
        return "line showed %r; logged %r" % (self.shown, self.logged)


def press(app, *keys, frames=30, holdMs=None, extra=()):
    """Presses keys as key() does, watching the message line (and the elements named in extra) during the press and for
    frames frames after it."""
    before_text = app.status()
    before = history(app)
    r = app.key(*keys, holdMs=holdMs, watch=["Message"] + list(extra), watchFrames=frames)
    after = history(app)
    if len(before) >= 100:
        raise DriveError("the Log is full, so new messages can't be told apart")
    watched = r.get("watched", {})
    return Seen(before_text, watched.get("Message", []), after[len(before):], watched)


def click_seen(app, frames=30, extra=(), **kw):
    """A click as press() does a key: what the message line showed meanwhile."""
    before_text = app.status()
    before = history(app)
    r = app.click(watch=["Message"] + list(extra), watchFrames=frames, **kw)
    after = history(app)
    watched = r.get("watched", {})
    return Seen(before_text, watched.get("Message", []), after[len(before):], watched)


def says(ev, seen, text, what=None):
    """The message line showed text after the press (and it was logged then)."""
    ok = text in seen.logged and (text in seen.shown or text == seen.before)
    return ev.expect(ok, what or "the message line shows “%s”" % text, repr(seen))


def says_like(ev, seen, start, what):
    """A message starting with start was shown and logged."""
    hits = [t for t in seen.logged if t.startswith(start)]
    ok = bool(hits) and any(t in seen.shown for t in hits)
    return ev.expect(ok, what, repr(seen))


def quiet(ev, seen, what="no message appears"):
    """Nothing new on the message line and nothing logged."""
    return ev.expect(not seen.logged and not seen.new, what, repr(seen))


def not_said(ev, seen, text, what):
    """text wasn't shown or logged (other messages may have been)."""
    hit = [t for t in seen.logged + seen.new if text in t]
    return ev.expect(not hit, what, repr(seen))


# ---- waiting ----

def wait_until(app, read, want, timeout=3.0):
    """Reads (read()) until it gives want or the time is up; returns the last reading."""
    until = time.time() + timeout
    while True:
        got = read()
        if (got == want if not callable(want) else want(got)) or time.time() > until:
            return got
        app.wait(frames=2)


def frame_readout(app):
    return app.readouts().get("FRAME")


def wait_frame(app, value, timeout=3.0):
    return wait_until(app, lambda: frame_readout(app), value, timeout)


def record_status(app):
    return app.text("RecordStatus")


# ---- steps the checks share ----

def new_frames(app, n):
    """Click Compose › Frames › New n times."""
    for _ in range(n):
        app.click(name="New")
        app.wait(frames=2)


def frame_bar(app, name, times=1):
    """Start, Prev, Next or End under the grid (FrameStart, FramePrev, FrameNext, FrameEnd)."""
    for _ in range(times):
        app.click(name=name)
        app.wait(frames=2)


def sender_in(app, ev=None):
    """Choose the sender as In."""
    if app.text("InDevice") != SENDER:
        app.choose("InDevice", SENDER)


def overdub_running(app, ev, loop_start=False):
    """The locked-while-recording checks' steps 2–5: the sender as In, the monitor as Out, four frames, Record ›
    Recording › Mode › Overdub, Trigger › Now, Loop › On, then ● Record. Plan correction: the plan's steps record from
    frame 4 of 4, and with Loop on, playback from the last frame stops at its first beat (FrameSequenceManager: looping
    over a single frame stops playback), which ends the recording; so frame bar › Start first, as M183 does.
    loop_start: the variant with Prev twice, then Loop start (range 2 to 4) instead of Start."""
    sender_in(app, ev)
    out_monitor(app)
    new_frames(app, 3)
    if loop_start:
        frame_bar(app, "FramePrev", 2)
        app.click(name="LoopStart")
        app.wait(frames=2)
    else:
        frame_bar(app, "FrameStart")
    app.page("Record")
    app.seg("RecordModeSeg", "Overdub")
    app.seg("RecordTriggerSeg", "Now")
    app.seg("LoopSeg", "On")
    app.click(name="RecordTransport")
    status = wait_until(app, lambda: record_status(app), "Rec Overdub")
    ev.expect(status == "Rec Overdub", "(step) ● Record: the status line shows “Rec Overdub”", status)
    return status == "Rec Overdub"


def still_recording(ev, app, what="the recording carries on (the status line still shows “Rec Overdub”)"):
    app.wait(seconds=0.6)
    status = record_status(app)
    return ev.expect(status == "Rec Overdub" and app.one(name="PlayPause").get("text") == "Pause", what,
                     "status line %r, transport %r" % (status, app.one(name="PlayPause").get("text")))


def playing_two(app, ev, page="Transform", before_play=None, cell=None):
    """The locked-while-playing checks' steps: the monitor as Out, New (or a Blue emitter at column 4, row 4 and
    Duplicate), Loop on, a page, ► Play. Plan correction: frame bar › Start after New, as M183: played from the last
    frame with Loop on, playback stops at its first beat, which would unlock everything."""
    out_monitor(app)
    if cell:
        app.click_cell(*cell)
        app.click(name="Duplicate")
    else:
        app.click(name="New")
    app.wait(frames=2)
    frame_bar(app, "FrameStart")
    app.seg("LoopSeg", "On")
    app.page(page)
    if before_play:
        before_play()
    app.click(name="PlayPause")
    text = wait_until(app, lambda: app.one(name="PlayPause").get("text"), "Pause")
    ev.expect(text == "Pause", "(step) ► Play: playback runs (Pause shows)", text)


def still_playing(ev, app, what="(added) playback still runs after the key"):
    app.wait(seconds=0.6)
    text = app.one(name="PlayPause").get("text")
    return ev.expect(text == "Pause", what, text)


# ---- the screen ----

def draw_colour(app):
    """The circles above the grid marked as the draw colour."""
    return [c for c in COLOURS if "emitter--selected" in app.one(name="Draw" + c)["cls"].split()]


def enabled(app, name, **kw):
    return app.one(name=name, **kw)["enabled"]


def option(app, seg, text):
    """One option of a switch (its element)."""
    return app.one(text=text, within={"name": seg})


def page_shown(app):
    """The page shown (its tab lit and its page element shown)."""
    lit_tabs = [p for p in app.PAGES if "seg-opt--on" in app.one(name="Tab" + p)["cls"].split()]
    shown = [p for p in app.PAGES if app.exists(name="Page" + p)]
    return lit_tabs, shown


# ---- Setup › Keys ----

def open_keys(app):
    """Click the Setup tab, then the section switch's Keys."""
    app.page("Setup")
    app.seg("SetupSectionSeg", "Keys")
    app.wait(frames=3)


def key_button(app, row):
    """A row's key (row: the action as Map+Action, e.g. "PlaybackTap"), as the list shows it."""
    return app.one(name=row + "KeyButton", hidden=True)


def key_text(app, row):
    return key_button(app, row).get("text")


def key_classes(app, row):
    return key_button(app, row)["cls"].split()


def reset_shown(app, row):
    """Whether the row's ↺ shows."""
    return app.one(name=row + "KeyReset", hidden=True)["shown"]


def scroll_to(app, row):
    """Scrolls the key list until the row is inside its view (the list is taller than the page at 854 points)."""
    view = app.one(name="KeyScroll")["rect"]
    sign = 1
    for _ in range(20):
        r = key_button(app, row)["rect"]
        if r[1] >= view[1] - 1 and r[1] + r[3] <= view[1] + view[3] + 1:
            return True
        down = r[1] + r[3] > view[1] + view[3]
        app.scroll(name="KeyScroll", dy=(3 if down else -3) * sign)
        app.wait(frames=3)
        moved = key_button(app, row)["rect"][1] - r[1]
        if (down and moved > 0) or (not down and moved < 0):
            sign = -sign            # the wheel went the other way: turn it round
    return False


def click_key(app, row):
    """Clicks a row's key."""
    scroll_to(app, row)
    app.click(name=row + "KeyButton")
    app.wait(frames=3)


def clash_lines(app):
    """The red clash lines showing: [{"text", "rect"}] (only the row whose new key is another's has one); rect is the
    line's own box."""
    boxes = app.find(cls="key-clash--shown")
    labels = app.find(cls="key-clash-text")
    out = []
    for b in boxes:
        r = b["rect"]
        inside = [l.get("text") for l in labels if r[1] - 1 <= l["rect"][1] <= r[1] + r[3] and r[0] - 1 <= l["rect"][0] <= r[0] + r[2]]
        out.append({"text": inside[0] if inside else None, "rect": r})
    return out


def clash_buttons(app):
    """The buttons showing in clash lines (Swap, Cancel)."""
    return [e.get("text") for e in app.find(cls="btn--tiny") if e.get("text") in ("Swap", "Cancel")]


def under_row(app, row, rect):
    """Whether a box sits right under a row of the key list (same column, its top at the row's bottom)."""
    r = app.one(name=row + "Key", hidden=True)["rect"]
    return abs(rect[1] - (r[1] + r[3])) <= 3 and abs(rect[0] - r[0]) <= 3


def all_keys(app):
    """Every row's key text, by row name."""
    return {e["name"][:-len("KeyButton")]: e.get("text") for e in app.tree(all=True) if e["name"].endswith("KeyButton")}


def changed_rows(app):
    """Rows whose key is amber (changed) or show ↺."""
    amber = [e["name"][:-len("KeyButton")] for e in app.tree(all=True)
             if e["name"].endswith("KeyButton") and "key--changed" in e["cls"].split()]
    undo = [e["name"][:-len("KeyReset")] for e in app.tree(all=True) if e["name"].endswith("KeyReset") and e["shown"]]
    return amber, undo


def capture(app, *keys):
    """Presses keys while a row waits for one (the capture is handled on the next frame)."""
    seen = press(app, *keys, frames=10)
    app.wait(frames=3)
    return seen


def rebind(app, row, *keys):
    """Click a row's key, then press the new one."""
    click_key(app, row)
    return capture(app, *keys)


# ---- tooltips ----

def tooltip_after(app, seconds=1.0, **target):
    """Rests the pointer on an element for a while; the tooltip's text (None if none shows) and its box."""
    app.move(frames=3, **target)
    app.wait(seconds=seconds)
    shown = app.find(cls="tooltip--shown")
    if not shown:
        return None, None
    return shown[0].get("text"), shown[0]["rect"]


def window_size(app):
    return app.send("ping")["panel"]


# ---- more steps ----

TINTS = {"#666666ff": None, "#0186ffff": "Blue", "#ff0000ff": "Red", "#ffeb04ff": "Yellow", "#00ff00ff": "Green"}


def grid_colours(app):
    """What the grid shows: {(column, row): colour} for every cell that isn't empty (from the cells' tints)."""
    out = {}
    for e in app.tree():
        n = e.get("name", "")
        if len(n) == 6 and n.startswith("Cell") and n[4:].isdigit():
            colour = TINTS.get(e.get("tint"), e.get("tint"))
            if colour:
                out[(int(n[4]) + 1, 8 - int(n[5]))] = colour
    return out


def sequence(app):
    """Every frame's start state, from the app: [{(column, row): colour}, …]."""
    out = []
    for snap in app.get("FrameManager:PublishedSequence"):
        frame = {}
        for c, g in enumerate(snap["StartGroups"]):
            bits = int(g)
            for i in range(64):
                if bits >> i & 1:
                    frame[(i // 8 + 1, i % 8 + 1)] = COLOURS[c]
        out.append(frame)
    return out


def flash_samples(app, count=12, every=0.1):
    """Whether ● Record is lit red, sampled count times every `every` seconds."""
    out = []
    for _ in range(count):
        out.append("btn--rec" in app.one(name="RecordTransport")["cls"].split())
        app.wait(seconds=every)
    return out


def start_note(app, ev, shows):
    """The plan correction most playing checks need: frame bar › Start before ► Play (see overdub_running)."""
    ev.note("plan correction: frame bar › Start added before playing (Frame shows “%s”); played from the last frame "
            "with Loop on, playback stops at its first beat by design" % shows)
    frame_bar(app, "FrameStart")


def one_take(app, ev):
    """The sender as In and the monitor as Out, Record › Recording › Trigger › Now, ● Record, 2 seconds, ● Record
    again (Takes lists Take 1). Returns the take's description ("Replace, 5 frames, 0 events")."""
    sender_in(app, ev)
    out_monitor(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Now")
    app.click(name="RecordTransport")
    status = wait_until(app, lambda: record_status(app), "Rec Replace")
    ev.expect(status == "Rec Replace", "(step) ● Record: the status line shows “Rec Replace”", status)
    app.wait(seconds=2)
    before = len(history(app))
    app.click(name="RecordTransport")
    done = wait_until(app, lambda: [t for t in history(app)[before:] if t.startswith("Take 1: ")], lambda x: bool(x))
    ev.expect(bool(done), "(step) ● Record again: Takes lists Take 1", done)
    return done[0][len("Take 1: "):] if done else None
