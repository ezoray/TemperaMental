"""The arrows area (Docs/test-plan/drafts/arrows.json): ◀ ▶ step through the frames and ▲ ▼ change the BPM, beside those
actions' own keys."""

from keys_helpers import frame_bar, frame_readout, key_text, new_frames, open_keys, press, rebind, scroll_to
from plan import check
from setup_helpers import close_menu, open_items

SECONDS = {"SelectPrevious": "◀  or", "SelectNext": "►  or", "PlaybackMinusBpm": "▼  or", "PlaybackPlusBpm": "▲  or"}


def bpm(app):
    return app.text("BpmValue")


def tempo(app):
    """The BPM whatever the page (Sound and Setup have no Tempo)."""
    return app.get("MidiTempoManager:bpm")


def seconds_shown(app):
    """The arrows beside the keys in Setup › Keys: {row: text}, only the rows that have one."""
    return {e["name"][:-len("KeySecond")]: e["text"] for e in app.tree(all=True)
            if e["name"].endswith("KeySecond") and e.get("text")}


@check("arrows-1")
def arrows_1(app, midi, ev):
    new_frames(app, 1)
    got = []
    for i, page in enumerate(app.PAGES):
        press(app, "f%d" % (i + 1), frames=5)
        row = [page]
        for key, read in (("left", frame_readout), ("right", frame_readout), ("up", tempo), ("down", tempo)):
            press(app, key, frames=5)
            row.append(read(app))
        got.append(row)
    ev.equal(got, [[page, "1 / 2", "2 / 2", 129, 128] for page in app.PAGES],
             "on every page the frame goes to 1 and back to 2, and the BPM to 129 and back to 128")


@check("arrows-2")
def arrows_2(app, midi, ev):
    new_frames(app, 7)
    frame_bar(app, "FrameStart")
    press(app, "right", holdMs=600, frames=5)
    frame = frame_readout(app)
    press(app, "up", holdMs=600, frames=5)
    ev.expect(frame in ["%d / 8" % n for n in range(3, 7)], "the frame ends on 3 to 6", frame)
    ev.expect(bpm(app) in ["130", "131", "132", "133"], "the BPM ends on 130 to 133", bpm(app))


@check("arrows-3")
def arrows_3(app, midi, ev):
    new_frames(app, 1)
    for key in ("left", "up"):
        for modifier in ("shift", "cmd", "alt"):
            press(app, "%s+%s" % (modifier, key), frames=5)
    ev.equal(frame_readout(app), "2 / 2", "Frame still shows “2 / 2”")
    ev.equal(bpm(app), "128", "Tempo still shows 128")


@check("arrows-4")
def arrows_4(app, midi, ev):
    app.click(name="OutDevice", within={"name": "Header"})
    app.wait(frames=5)
    ev.expect(open_items(app), "(step) the Out menu is open", open_items(app))
    press(app, "down", "down", "up", frames=5)
    ev.expect(open_items(app), "(step) it's still open after the arrows", open_items(app))
    ev.equal(bpm(app), "128", "while the menu is open, Tempo still shows 128")
    close_menu(app)
    app.wait(frames=5)
    ev.expect(not open_items(app), "(step) Escape closes it", open_items(app))
    press(app, "up", frames=5)
    ev.equal(bpm(app), "129", "once it's closed, Up arrow makes it 129")


@check("arrows-5")
def arrows_5(app, midi, ev):
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.wait(seconds=0.5)
    before = bpm(app)
    arrow, key = press(app, "up", frames=10), press(app, "]", frames=10)
    ev.note("the messages: %r, %r" % (arrow.logged, key.logged))
    ev.expect(arrow.logged and arrow.logged == key.logged, "both give the same message", (arrow.logged, key.logged))
    ev.equal(bpm(app), before, "the BPM stays as it was")


@check("arrows-6")
def arrows_6(app, midi, ev):
    open_keys(app)
    ev.equal(seconds_shown(app), SECONDS, "Previous, Next, BPM down and BPM up have their arrow, and no other row has one")
    tree = app.tree(all=True)
    rect = {e["name"]: e["rect"] for e in tree if e.get("name")}
    ends = {}
    for name, r in rect.items():
        if name.endswith("KeyButton"):
            column = round(rect[name[:-len("Button")]][0])
            ends.setdefault(column, set()).add(round(r[0] + r[2], 1))
    ev.expect(all(max(e) - min(e) <= 1 for e in ends.values()), "every key ends in line with the others in its column", ends)
    for row in SECONDS:
        text, key, line = rect[row + "KeySecond"], rect[row + "KeyButton"], rect[row + "Key"]
        ev.expect(abs(key[0] - text[0] - text[2] - 8) <= 1 and abs(text[1] + text[3] / 2 - key[1] - key[3] / 2) <= 1,
                  "%s: the arrow is 8 px before its key, on its middle" % row, (text, key, line))
    ev.shot("keys")


@check("arrows-7")
def arrows_7(app, midi, ev):
    open_keys(app)
    rebind(app, "SelectNext", "9")
    ev.equal((seconds_shown(app).get("SelectNext"), key_text(app, "SelectNext")), (SECONDS["SelectNext"], "9"),
             "Next still reads “► or” before its new key 9")
    app.page("Compose")
    new_frames(app, 1)
    frame_bar(app, "FrameStart")
    got = []
    for key in ("right", "left", "9"):
        press(app, key, frames=5)
        got.append(frame_readout(app))
    ev.equal(got, ["2 / 2", "1 / 2", "2 / 2"], "Frame shows “2 / 2”, “1 / 2”, then “2 / 2”")


@check("arrows-8")
def arrows_8(app, midi, ev):
    open_keys(app)
    rebind(app, "PlaybackLoop", "right")
    ev.note("Loop's key reads %r" % key_text(app, "PlaybackLoop"))
    ev.expect("SelectNext" not in seconds_shown(app), "after step 2 Next no longer has “► or”", seconds_shown(app))
    app.page("Compose")
    new_frames(app, 1)
    frame_bar(app, "FrameStart")
    press(app, "right", frames=5)
    ev.equal((app.seg_value("LoopSeg"), frame_readout(app)), ("On", "1 / 2"), "after step 4 Loop is on and Frame still shows “1 / 2”")
    app.restart()
    before = frame_readout(app)
    press(app, "right", frames=5)
    ev.equal((app.seg_value("LoopSeg"), frame_readout(app)), ("On", before), "after step 5 Loop is on again, and the frame hasn't changed")
    open_keys(app)
    scroll_to(app, "PlaybackLoop")
    app.click(name="PlaybackLoopKeyReset")
    app.wait(frames=3)
    ev.equal(seconds_shown(app), SECONDS, "after step 6 Next has “► or” again")
