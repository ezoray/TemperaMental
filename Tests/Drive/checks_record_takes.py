"""The record area's checks, section mac-record-takes (draft Docs/test-plan/drafts/record.json). Shared steps in
record_helpers.py."""

import time

from drive import SENDER, KEYS, MONITOR, now_ns
from plan import check
from common import out_monitor, colour_at, emitters
from record_helpers import (CONTROL, ports, record_page, fkey, trigger, mode, length, loop, title, state, poll, wait_title,
                            wait_state, wait_take, watch, readout, classes, enabled, set_tempo, frame_total, log_texts,
                            in_order, tempera_place, take_rows, no_takes_text, tooltip)

HINT = "No takes yet. Each recording from the Tempera becomes a take you can go back to."


def key(app, *names):
    for n in names:
        app.key(n)
        app.wait(frames=3)


def take(app, n):
    """Recording › Trigger › Now, Length › n, then Y; wait for “Ready”."""
    trigger(app, "Now")
    length(app, n)
    app.key("y")
    return wait_take(app, 6.0 + n * 0.5)


def ready(app):
    ports(app)
    record_page(app)


def message_after(app, action, want, timeout=1.0):
    """Does something, then reads the message line until it shows want (or the time is up)."""
    action()
    return poll(app, lambda: app.status(), lambda s: s == want, timeout)


def outlined(rows):
    return [r[0] for r in rows if r[3]]


@check("record-224")
def takes_empty(app, midi, ev):
    record_page(app)
    ev.equal(no_takes_text(app), HINT, "Takes shows “%s”" % HINT)


@check("record-225")
def first_take_rows(app, midi, ev):
    ready(app)
    take(app, 2)
    rows = take_rows(app)
    ev.equal([r[:3] for r in rows], [("0", "Before recording", "Before the first take"), ("1", "Take 1", "Replace, 2 frames")],
             "Takes has two rows: 0 “Before recording” / “Before the first take”, and 1 “Take 1” / “Replace, 2 frames”")
    ev.equal(outlined(rows), ["1"], "Take 1's row is outlined")


@check("record-227")
def take_in_log(app, midi, ev):
    ready(app)
    take(app, 2)
    lines = log_texts(app)
    ev.expect("Take 1: Replace, 2 frames" in lines, "The log (Setup › Log) has “Take 1: Replace, 2 frames”", repr(lines[-5:]))


@check("record-228")
def earlier_no_takes(app, midi, ev):
    record_page(app)
    shown = message_after(app, lambda: app.click(name="TakesEarlier"), "No takes yet: record one first")
    ev.equal(shown, "No takes yet: record one first", "The message line shows “No takes yet: record one first”")


@check("record-229")
def earlier_before(app, midi, ev):
    ready(app)
    take(app, 2)
    shown = message_after(app, lambda: app.click(name="TakesEarlier"), "Before the first take")
    app.wait(frames=3)
    ev.equal(frame_total(app), "1", "The Frame readout's total is 1 again")
    ev.equal(outlined(take_rows(app)), ["0"], "… row 0 is outlined")
    ev.equal(shown, "Before the first take", "… and the message line shows “Before the first take”")


@check("record-230")
def later_again(app, midi, ev):
    ready(app)
    take(app, 2)
    app.click(name="TakesEarlier")
    app.wait(frames=3)
    shown = message_after(app, lambda: app.click(name="TakesLater"), "Take 1 of 1: Replace, 2 frames")
    app.wait(frames=3)
    ev.equal(frame_total(app), "2", "The Frame readout's total is 2")
    ev.equal(outlined(take_rows(app)), ["1"], "… Take 1 is outlined")
    ev.equal(shown, "Take 1 of 1: Replace, 2 frames", "… and the message line shows “Take 1 of 1: Replace, 2 frames”")


@check("record-231")
def earlier_at_first(app, midi, ev):
    ready(app)
    take(app, 1)
    app.click(name="TakesEarlier")
    app.wait(frames=3)
    before = (frame_total(app), take_rows(app), readout(app, "FRAME"))
    shown = message_after(app, lambda: app.click(name="TakesEarlier"), "That's the first take")
    app.wait(frames=3)
    after = (frame_total(app), take_rows(app), readout(app, "FRAME"))
    ev.equal(shown, "That's the first take", "The second press shows “That's the first take”")
    ev.equal(after, before, "… and nothing changes")


@check("record-232")
def later_at_last(app, midi, ev):
    ready(app)
    take(app, 1)
    shown = message_after(app, lambda: app.click(name="TakesLater"), "That's the last take")
    ev.equal(shown, "That's the last take", "The message line shows “That's the last take”")


@check("record-233")
def minus_key(app, midi, ev):
    ready(app)
    take(app, 1)
    fkey(app, "f1")
    shown = message_after(app, lambda: app.key("-"), "Before the first take")
    ev.equal(shown, "Before the first take", "The message line shows “Before the first take”")


@check("record-234")
def equals_key(app, midi, ev):
    ready(app)
    take(app, 1)
    app.click(name="TakesEarlier")
    app.wait(frames=3)
    fkey(app, "f2")
    shown = message_after(app, lambda: app.key("="), "Take 1 of 1: Replace, 1 frame")
    ev.equal(shown, "Take 1 of 1: Replace, 1 frame", "The message line shows “Take 1 of 1: Replace, 1 frame”")


@check("record-235")
def arrow_tooltips(app, midi, ev):
    record_page(app)
    earlier = tooltip(app, "TakesEarlier")
    app.move(x=20, y=20)
    app.wait(seconds=0.3)
    later = tooltip(app, "TakesLater")
    ev.expect(earlier and earlier[0].startswith("Earlier take") and earlier[0].rstrip().endswith("-"),
              "◀'s tooltip reads “Earlier take” with the − key", repr(earlier))
    ev.expect(later and later[0].startswith("Later take") and later[0].rstrip().endswith("="),
              "… ►'s “Later take” with the = key", repr(later))


def two_takes(app):
    ready(app)
    take(app, 1)
    take(app, 2)


def click_row(app, number):
    """Clicks a take's row where it shows: Takes is a short scrolling list (about 1½ rows), so a row's centre can lie
    below the list's visible part; the click goes to the middle of the visible part, scrolling the list first if
    less than 8 px of the row shows."""
    for attempt in range(6):
        view = app.one(name="TakeList")["rect"]
        for r in app.find(cls="take", within={"name": "TakeList"}):
            labels = [e.get("text") for e in app.find(type="Label", within={"name": r["name"]})]
            if labels and labels[0] == str(number):
                x, y, w, h = r["rect"]
                top, bottom = max(y, view[1]), min(y + h, view[1] + view[3])
                if bottom - top >= 8:
                    return app.click(x=x + w / 2, y=(top + bottom) / 2)
                app.scroll(dy=-60 if y > view[1] else 60, x=view[0] + view[2] / 2, y=view[1] + view[3] / 2)
                app.wait(frames=3)
                break
        else:
            raise AssertionError("no row %s in Takes" % number)
    raise AssertionError("row %s of Takes never showed" % number)


@check("record-236")
def click_take_row(app, midi, ev):
    two_takes(app)
    shown = message_after(app, lambda: click_row(app, 1), "Take 1 of 2: Replace, 1 frame")
    app.wait(frames=3)
    ev.equal(outlined(take_rows(app)), ["1"], "Take 1 is outlined")
    ev.equal(frame_total(app), "1", "… the Frame readout's total is 1")
    ev.equal(shown, "Take 1 of 2: Replace, 1 frame", "… and the message line shows “Take 1 of 2: Replace, 1 frame”")


@check("record-237")
def takes_refused_while_recording(app, midi, ev):
    ready(app)
    take(app, 1)
    length(app, "Off")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    shown = message_after(app, lambda: app.click(name="TakesEarlier"), "Stop recording to change takes")
    seen = watch(app, lambda: state(app), 0.8)
    ev.equal(shown, "Stop recording to change takes", "The message line shows “Stop recording to change takes”")
    ev.equal(seen, ["Recording"], "… and the take goes on recording")


@check("record-238")
def take_keeps_frame(app, midi, ev):
    ready(app)
    take(app, 4)
    key(app, "z")
    app.key("y")
    wait_take(app, 6.0)
    key(app, "z", "c", "c")
    before = readout(app, "FRAME")
    app.click(name="TakesEarlier")
    app.wait(frames=3)
    ev.equal(before, "3 / 4", "(frame 3 of take 2's four)")
    ev.equal(outlined(take_rows(app)), ["1"], "Take 1 is shown")
    ev.equal(readout(app, "FRAME"), "3 / 4", "… and the Frame readout shows 3 / 4")


@check("record-239")
def undo_after_take_shown(app, midi, ev):
    ready(app)
    take(app, 2)
    app.click(name="TakesEarlier")
    app.wait(frames=3)
    ev.equal(frame_total(app), "1", "(◀ shows the frames before the take: total 1)")
    shown = message_after(app, lambda: app.key("cmd+z"), "Undo: Before the takes")
    app.wait(frames=3)
    ev.equal(frame_total(app), "2", "The Frame readout's total is 2 again")
    ev.equal(shown, "Undo: Before the takes", "… and the message line shows “Undo: Before the takes”")


@check("record-240")
def take_one_undo_step(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    app.wait(frames=3)
    record_page(app)
    trigger(app, "Now")
    app.key("y")
    wait_state(app, "Recording", 1.0)
    tempera_place(midi, 1, 2)
    app.wait(frames=3)
    key(app, "2", "3")
    app.click_cell(5, 5)
    app.wait(frames=3)
    app.key("y")
    poll(app, lambda: (state(app), app.text("PlayPause")), lambda v: v == ("Idle", "► Play"), 6.0)
    app.wait(frames=3)
    total_before = frame_total(app)
    shown = message_after(app, lambda: app.key("cmd+z"), "Undo: recording")
    app.wait(frames=3)
    ev.equal((frame_total(app), emitters(app)), ("1", {(1, 1): "Blue"}),
             "The frames are back as before the take (one frame with Blue at column 1, row 1)")
    ev.equal(shown, "Undo: recording", "… and the message line shows “Undo: recording”")
    ev.note("the take had %s frames" % total_before)


@check("record-241")
def step_before_take(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    app.wait(frames=3)
    record_page(app)
    take(app, 2)
    key(app, "cmd+z")
    first = (frame_total(app), emitters(app))
    key(app, "cmd+z")
    ev.equal(emitters(app), {}, "The second Cmd+Z takes back the drawing: the grid is empty")
    ev.equal(colour_at(app, 1, 1), None, "(the grid shows nothing at column 1, row 1)")
    ev.note("after the first Cmd+Z: total %s, %r" % first)


@check("record-242")
def new_take_on_end(app, midi, ev):
    two_takes(app)
    click_row(app, 1)
    app.wait(frames=3)
    take(app, 1)
    rows = take_rows(app)
    ev.equal([r[0] for r in rows], ["0", "1", "2", "3"], "Takes lists rows 0 to 3")
    ev.equal(outlined(rows), ["3"], "… with Take 3 outlined")
    ev.equal(frame_total(app), "1", "… the Frame readout's total is 1")


@check("record-243")
def twenty_takes(app, midi, ev):
    ports(app)
    set_tempo(app, 1000)
    record_page(app)
    trigger(app, "Now")
    length(app, 1)
    done = 0
    for i in range(21):
        app.key("y")
        if wait_take(app, 3.0) == "Idle":
            done += 1
    rows = take_rows(app)
    lines = log_texts(app)
    takes = [l for l in lines if l.startswith("Take ")]
    ev.equal(done, 21, "(21 takes recorded)")
    ev.equal([r[1] for r in rows], ["Before recording"] + ["Take %d" % n for n in range(1, 21)],
             "Takes lists “Before recording” and Take 1 to Take 20")
    ev.equal(outlined(rows), ["20"], "… with Take 20 outlined")
    ev.equal(takes[-1:], ["Take 20: Replace, 1 frame"], "… the log's newest take line is “Take 20: Replace, 1 frame”")


@check("record-244")
def takes_not_kept(app, midi, ev):
    ready(app)
    take(app, 1)
    app.restart()
    record_page(app)
    ev.equal(no_takes_text(app), HINT, "Takes shows “%s”" % HINT)


@check("record-245")
def save_locked_playing(app, midi, ev):
    ports(app)
    key(app, "k")
    record_page(app)
    loop(app, True)
    app.key("space")
    app.wait(frames=4)
    ev.equal(app.get("FrameSequenceManager:State"), "Playing", "(playing)")
    ev.expect(not enabled(app, "Save", within={"name": "PageRecord"}), "Takes › Save… is dimmed",
              app.one(name="Save", within={"name": "PageRecord"}))
