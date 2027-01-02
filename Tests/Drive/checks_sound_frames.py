"""The Sound page's checks that work with frames, notes and files (draft Docs/test-plan/drafts/sound.json): Send all
at a frame, Frame (a frame's own sound changes, Undo, playback), Arm, Hold, Load sends, loading and saving, and the
readouts a file changes. The helpers are in checks_sound.py.
"""

import time

from checks_sound import (BLUE_VOLUME, RED_VOLUME, FILTER_CUTOFF, TRACK1, DAMPER, cc_text, short, wait_quiet,
                          sound_page, show_section, shown_section, value_text, is_highlighted, drag_slider, damper,
                          damper_lit, sound_target, readout, help_text, history, tooltip_after_rest, frame_shown,
                          goto_frame, new_frames, unset_state)
from common import out_monitor, message_seen
from drive import MONITOR, SENDER, now_ns
from plan import check

FRAME_HELP = ("Frame: a change goes into frame %d and lasts until a later frame changes it. Right-click unsets a "
              "highlighted value in this frame, Shift + right-click in every frame.")
EMITTERS_HELP = ("Changed values are sent in real time and saved with the sequence. - means not set: the Tempera can't "
                 "report its own. Right-click a slider to unset it.")


def in_sender(app):
    """Choose the sender as In (top right)."""
    if app.text("InDevice") != SENDER:
        app.choose("InDevice", SENDER)


def watched(r, name="Message"):
    return r.get("watched", {}).get(name, [])


def said(app, r, text, timeout=5.0):
    """Whether the message line showed a text while a command ran (watched), or shows it within a while after."""
    if text in watched(r):
        return True
    return message_seen(app, text, timeout) == text


def amber(app, index):
    """A highlighted value's background (amber when set in this frame)."""
    return app.one(cls="sound-value", within={"name": "Sound%d" % index, "hidden": True}, hidden=True)["bg"]


def cc40(midi, mark):
    """The CC 40 messages since a mark: (time in ns, value)."""
    return [(m.t, int(m.text.split()[3])) for m in midi.since(mark) if m.text.startswith("CC 40 = ")]


# ---- Send all at a frame ----

@check("sound-130")
def sound_130(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    new_frames(app, 1)
    ev.equal(frame_shown(app), (2, 2), "(step 3: frame 2 shows)")
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 50)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="SendAll", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.equal(got, [cc_text(40, 50)], "CC 40 = 50 arrives on channel 1 (frame 2's value, not the sequence's 100), and no other CC")
    ev.expect("Sent 1 Sound value" in watched(r), "The message line says “Sent 1 Sound value”", watched(r))


# ---- Frame ----

@check("sound-131")
def sound_131(app, midi, ev):
    sound_page(app)
    r = app.click(text="Frame", within={"name": "SoundTargetSeg"}, watch=["Message"], watchFrames=10)
    on = app.one(text="Frame", within={"name": "SoundTargetSeg"})
    ev.expect(app.seg_value("SoundTargetSeg") == "Frame" and on["tint"] == "#8994a6ff", "Frame is lit (grey-blue)",
              "lit: %r, its tint %s" % (app.seg_value("SoundTargetSeg"), on["tint"]))
    ev.expect("Frame: changes go into frame 1" in watched(r),
              "The message line says “Frame: changes go into frame 1”", watched(r))
    ev.equal(app.text("UnsetAll"), "Unset frame", "The button beside Send all reads “Unset frame”")
    ev.equal(help_text(app), FRAME_HELP % 1, "The help line says “%s”" % (FRAME_HELP % 1))


@check("sound-132")
def sound_132(app, midi, ev):
    sound_page(app)
    sound_target(app, "Frame")
    r = app.click(text="Sequence", within={"name": "SoundTargetSeg"}, watch=["Message"], watchFrames=10)
    ev.expect("Sequence: changes are for the whole sequence" in watched(r),
              "The message line says “Sequence: changes are for the whole sequence”", watched(r))
    ev.equal(app.text("UnsetAll"), "Unset all", "The button beside Send all reads “Unset all”")
    ev.equal(help_text(app), EMITTERS_HELP, "The help line is the Emitters one again (“Changed values are sent in real time …”)")


@check("sound-133")
def sound_133(app, midi, ev):
    sound_page(app)
    sound_target(app, "Frame")
    app.restart()
    if app.current_page() != "Sound":
        sound_page(app)
    ev.equal(app.seg_value("SoundTargetSeg"), "Sequence", "The switch shows Sequence")


@check("sound-134")
def sound_134(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    sound_target(app, "Frame")
    app.wait(seconds=0.3)
    m = midi.mark()
    drag_slider(app, BLUE_VOLUME, 60)
    got = wait_quiet(midi, m)
    values = [int(t.split()[3]) for t in got if t.startswith("CC 40 = ") and t.endswith(" ch1")]
    ev.expect(len(values) == len(got) and values and values[-1] == 60 and len(set(values)) == len(values),
              "CC 40 messages arrive on channel 1, the last one CC 40 = 60, each value once", short(got))
    ev.expect(value_text(app, BLUE_VOLUME) == "60" and is_highlighted(app, BLUE_VOLUME) and
              amber(app, BLUE_VOLUME) == "#f0a330ff",
              "Blue's Volume reads 60 on an amber background (set in this frame)",
              "reads %r, highlighted %r, background %s" % (value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME),
                                                          amber(app, BLUE_VOLUME)))
    ev.equal((readout(app, "SET"), app.last()), ("0 / 101", ("Blue volume", "60")),
             "SET still shows “0 / 101”; LAST shows “Blue volume” and, under it, “60”")


def reads_plain(ev, app, index, value, what):
    """A value read without the highlight."""
    seen = (value_text(app, index), is_highlighted(app, index))
    ev.equal(seen, (str(value), False), what)


@check("sound-136")
def sound_136(app, midi, ev):
    out_monitor(app)
    new_frames(app, 2)
    goto_frame(app, 1)
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 60)
    goto_frame(app, 3)
    ev.equal(frame_shown(app), (3, 3), "(step 4: frame 3 shows)")
    reads_plain(ev, app, BLUE_VOLUME, 60, "Blue's Volume reads 60 without the amber highlight")


@check("sound-137")
def sound_137(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    sound_target(app, "Frame")
    reads_plain(ev, app, BLUE_VOLUME, 100, "Blue's Volume reads 100 without the amber highlight")


@check("sound-138")
def sound_138(app, midi, ev):
    new_frames(app, 1)
    sound_page(app)
    sound_target(app, "Frame")
    ev.equal(help_text(app), FRAME_HELP % 2, "(step 3: the help line names frame 2)")
    goto_frame(app, 1)
    ev.expect(help_text(app).startswith("Frame: a change goes into frame 1 and "),
              "The help line now says “Frame: a change goes into frame 1 and …”", help_text(app))


def five_frames(app, ev):
    """Steps 2–4 of the Frame checks with five frames: 60 at frame 1, 110 at frame 5 (ends at frame 5)."""
    out_monitor(app)
    new_frames(app, 4)
    goto_frame(app, 1)
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 60)
    goto_frame(app, 5)
    drag_slider(app, BLUE_VOLUME, 110)
    ok = frame_shown(app) == (5, 5) and value_text(app, BLUE_VOLUME) == "110"
    ev.expect(ok, "(steps 2–4: five frames, Blue's Volume 60 at frame 1 and 110 at frame 5)",
              "frame %r, reads %r" % (frame_shown(app), value_text(app, BLUE_VOLUME)))


@check("sound-139")
def sound_139(app, midi, ev):
    five_frames(app, ev)
    wait_quiet(midi, 0)
    m = midi.mark()
    goto_frame(app, 1)
    got = wait_quiet(midi, m, quiet=0.5)
    ev.equal(got, [cc_text(40, 60)], "CC 40 = 60 arrives on channel 1, once")
    ev.equal((value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME)), ("60", True),
             "Blue's Volume reads 60, highlighted")


@check("sound-140")
def sound_140(app, midi, ev):
    five_frames(app, ev)
    goto_frame(app, 1)
    wait_quiet(midi, 0, quiet=0.5)
    m = midi.mark()
    goto_frame(app, 3)
    app.wait(seconds=0.7)
    ev.equal(midi.texts(m), [], "No CC arrives at the monitor")
    reads_plain(ev, app, BLUE_VOLUME, 60, "Blue's Volume reads 60, not highlighted")


@check("sound-141")
def sound_141(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    drag_slider(app, RED_VOLUME, 80)
    new_frames(app, 2)
    ev.equal(frame_shown(app), (3, 3), "(step 3: frame 3 shows)")
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 50)
    wait_quiet(midi, 0)
    m = midi.mark()
    goto_frame(app, 1)
    got = wait_quiet(midi, m, quiet=0.5)
    ev.expect(cc_text(40, 100) in got, "CC 40 = 100 arrives on channel 1", short(got))
    ev.expect(not any(t.startswith("CC 56 ") for t in got), "No CC 56 (Red volume, which no frame changes) arrives",
              short(got))


@check("sound-142")
def sound_142(app, midi, ev):
    out_monitor(app)
    new_frames(app, 2)
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 50)
    wait_quiet(midi, 0)
    m = midi.mark()
    goto_frame(app, 1)
    app.wait(seconds=0.7)
    ev.equal(midi.texts(m), [], "No CC arrives at the monitor (the Tempera keeps 50)")
    ev.equal(value_text(app, BLUE_VOLUME), "-", "Blue's Volume reads “-”")


@check("sound-143")
def sound_143(app, midi, ev):
    five_frames(app, ev)
    sound_target(app, "Sequence")
    wait_quiet(midi, 0)
    m = midi.mark()
    goto_frame(app, 1)
    got = wait_quiet(midi, m, quiet=0.5)
    ev.expect(cc_text(40, 60) in got, "CC 40 = 60 arrives on channel 1", short(got))


def two_frames_50(app, ev):
    """Blue's Volume 100 for the sequence, then frame 2 with Frame chosen and Blue's Volume 50 (steps 2–4)."""
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    new_frames(app, 1)
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 50)
    ok = frame_shown(app) == (2, 2) and value_text(app, BLUE_VOLUME) == "50" and is_highlighted(app, BLUE_VOLUME)
    ev.expect(ok, "(steps 2–4: frame 2 sets Blue's Volume 50, highlighted)",
              "frame %r, reads %r" % (frame_shown(app), value_text(app, BLUE_VOLUME)))


@check("sound-144")
def sound_144(app, midi, ev):
    two_frames_50(app, ev)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="UnsetAll", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.expect(cc_text(40, 100) in got, "CC 40 = 100 arrives on channel 1", short(got))
    reads_plain(ev, app, BLUE_VOLUME, 100, "Blue's Volume reads 100, not highlighted")
    ev.expect("Sound changes taken out of frame 2" in watched(r),
              "The message line says “Sound changes taken out of frame 2”", watched(r))


@check("sound-145")
def sound_145(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    sound_target(app, "Frame")
    app.wait(seconds=0.3)
    m = midi.mark()
    r = app.click(name="UnsetAll", watch=["Message"], watchFrames=20)
    app.wait(seconds=0.7)
    ev.expect("Frame 1 has no sound changes" in watched(r) and midi.texts(m) == [],
              "The message line says “Frame 1 has no sound changes”; nothing arrives at the monitor",
              "message line %r; monitor %r" % (watched(r), midi.texts(m)))


@check("sound-146")
def sound_146(app, midi, ev):
    two_frames_50(app, ev)
    drag_slider(app, RED_VOLUME, 70)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="Sound%d" % BLUE_VOLUME, button="right", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.expect(cc_text(40, 100) in got, "CC 40 = 100 arrives on channel 1", short(got))
    seen = (value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME), value_text(app, RED_VOLUME),
            is_highlighted(app, RED_VOLUME))
    ev.equal(seen, ("100", False, "70", True),
             "Blue's Volume reads 100, not highlighted; Red's Volume still reads 70, highlighted")
    ev.expect("Blue volume unset in frame 2" in watched(r), "The message line says “Blue volume unset in frame 2”",
              watched(r))


@check("sound-147")
def sound_147(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    sound_target(app, "Frame")
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="Sound%d" % BLUE_VOLUME, button="right", watch=["Message"], watchFrames=20)
    app.wait(seconds=0.7)
    ev.expect("Frame 1 doesn't change Blue volume" in watched(r),
              "The message line says “Frame 1 doesn't change Blue volume”", watched(r))
    ev.expect(value_text(app, BLUE_VOLUME) == "100" and midi.texts(m) == [],
              "Blue's Volume still reads 100 and nothing arrives at the monitor",
              "reads %r; monitor %r" % (value_text(app, BLUE_VOLUME), midi.texts(m)))


@check("sound-148")
def sound_148(app, midi, ev):
    two_frames_50(app, ev)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.key("cmd+z", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.expect("Undo: Sound in frame" in watched(r), "The message line says “Undo: Sound in frame”", watched(r))
    reads_plain(ev, app, BLUE_VOLUME, 100, "Blue's Volume reads 100, not highlighted")
    ev.expect(cc_text(40, 100) in got, "CC 40 = 100 arrives on channel 1", short(got))


@check("sound-149")
def sound_149(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 100)
    ev.equal(value_text(app, BLUE_VOLUME), "100", "(step 3: Blue's Volume reads 100)")
    r = app.key("cmd+z", watch=["Message"], watchFrames=20)
    ev.equal(value_text(app, BLUE_VOLUME), "-", "Blue's Volume reads “-” again")
    ev.expect("Undo: Sound in frame" in watched(r), "The message line says “Undo: Sound in frame”", watched(r))


@check("sound-150")
def sound_150(app, midi, ev):
    two_frames_50(app, ev)
    app.key("cmd+z")
    app.wait(frames=5)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.key("cmd+shift+z", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.expect("Redo: Sound in frame" in watched(r), "The message line says “Redo: Sound in frame”", watched(r))
    ev.equal((value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME)), ("50", True),
             "Blue's Volume reads 50, highlighted")
    ev.expect(cc_text(40, 50) in got, "CC 40 = 50 arrives on channel 1", short(got))


@check("sound-151")
def sound_151(app, midi, ev):
    two_frames_50(app, ev)
    app.click(name="UnsetAll")
    app.wait(frames=5)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.key("cmd+z", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.expect("Undo: Unset frame" in watched(r), "The message line says “Undo: Unset frame”", watched(r))
    ev.equal((value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME)), ("50", True),
             "Blue's Volume reads 50, highlighted")
    ev.expect(cc_text(40, 50) in got, "CC 40 = 50 arrives on channel 1", short(got))


# ---- Frame while playing ----

def bpm(app):
    """The tempo, read on the Play page."""
    return float(app.text("BpmValue"))


def play_looping(app, ev, sound=True):
    """Steps 5–6: go to frame 1, Play › Playback › Loop › On, then ► Play (from the Sound page's transport when the
    check goes on there). Returns (the beat in ns, when Play was pressed)."""
    goto_frame(app, 1)
    app.page("Play")
    app.seg("LoopSeg", "On")
    beat = 60e9 / bpm(app)
    if sound:
        sound_page(app)
    t = now_ns()
    app.click(name="PlayPause")
    return beat, t


def wait_frame(app, n, timeout=5.0):
    """Waits until the FRAME readout shows frame n (while playing)."""
    until = time.time() + timeout
    while time.time() < until:
        if frame_shown(app)[0] == n:
            return True
    return False


def beats_between(a, b, beat):
    return (b - a) / beat


@check("sound-152")
def sound_152(app, midi, ev):
    five_frames(app, ev)
    goto_frame(app, 1)
    wait_quiet(midi, 0, quiet=0.5)
    m = midi.mark()
    beat, t0 = play_looping(app, ev, sound=False)
    app.wait(seconds=10.6 * beat / 1e9)
    app.click(name="Stop")
    got = cc40(midi, m)
    seen = ["%d at beat %.2f" % (v, (t - t0) / beat) for t, v in got]
    # frames 1..5 start at beats 0..4, then frame 1 again at 5, frame 5 at 9, frame 1 at 10 (Play pressed a frame or
    # two before beat 0)
    tens = [t for t, v in got if v == 110]
    sixes = [t for t, v in got if v == 60]
    ok110 = len(tens) == 2 and all(abs((t - t0) / beat - want) < 0.25 for t, want in zip(tens, (4, 9)))
    ok60 = len(sixes) == 2 and all(abs(beats_between(a, b, beat) - 1) < 0.08 for a, b in zip(tens, sixes))
    ev.expect(ok110, "CC 40 = 110 arrives as frame 5 starts", "CC 40 (value at beats after Play): %s" % seen)
    ev.expect(ok60, "CC 40 = 60 arrives as frame 1 starts again on each loop", "%s" % seen)
    ev.expect(len(got) == 4 and set(v for _, v in got) == {60, 110}, "No CC 40 arrives at frames 2, 3 and 4", "%s" % seen)


def drag_in_frame_2(app, midi, ev):
    """Steps 2–7 of the drags while playing: five frames, Loop On, ► Play, and Blue's Volume dragged to 30 as soon as
    frame 2 shows. Returns (beat, the drag's start, its end, the mark before it)."""
    five_frames(app, ev)
    beat, t0 = play_looping(app, ev)
    if not wait_frame(app, 2):
        ev.expect(False, "(frame 2 plays)", "the FRAME readout never showed frame 2")
    m = midi.mark()
    start = now_ns()
    drag_slider(app, BLUE_VOLUME, 30, frames=6, settle=0)
    end = now_ns()
    return beat, start, end, m


@check("sound-153")
def sound_153(app, midi, ev):
    beat, start, end, m = drag_in_frame_2(app, midi, ev)
    app.wait(seconds=2.5 * beat / 1e9)
    app.click(name="Stop")
    got = cc40(midi, m)
    # the drag's own messages: those before frame 5 (110) or Stop (60) sets the value again
    drag = []
    for t, v in got:
        if drag and v in (60, 110) and t > end:
            break
        drag.append((t, v))
    seen = ["%d at %+.0f ms" % (v, (t - start) / 1e6) for t, v in got]
    ok = bool(drag) and (drag[0][0] - start) / 1e6 < 250 and drag[-1][1] == 30
    ev.expect(ok, "CC 40 messages arrive straight away, the last CC 40 = 30",
              "after the drag began (it took %.0f ms): %s" % ((end - start) / 1e6, seen))


@check("sound-154")
def sound_154(app, midi, ev):
    beat, start, end, m = drag_in_frame_2(app, midi, ev)
    app.wait(seconds=4 * beat / 1e9)
    app.click(name="Stop")
    got = cc40(midi, m)
    seen = ["%d at %+.0f ms" % (v, (t - start) / 1e6) for t, v in got]
    # the drag's own values up to 30, then nothing until frame 5 sets 110; frame 1, a beat later, sets 60
    values = [v for _, v in got]
    at = values.index(30) if 30 in values else -1
    rest = got[at + 1:]
    ok = at >= 0 and [v for _, v in rest[:2]] == [110, 60] and (rest[0][0] - end) / beat > 1.5 and \
        abs(beats_between(rest[0][0], rest[1][0], beat) - 1) < 0.08
    ev.expect(ok, "No CC 40 arrives at frames 3 and 4: it stays at 30. CC 40 = 110 arrives as frame 5 starts, and CC 40 = 60 "
                  "as frame 1 comes round again",
              "after the drag began (it took %.0f ms; a beat is %.0f ms): %s" % ((end - start) / 1e6, beat / 1e6, seen))


@check("sound-155")
def sound_155(app, midi, ev):
    drag_in_frame_2(app, midi, ev)
    app.wait(seconds=0.3)
    app.click(name="Stop")
    app.wait(frames=5)
    seen = []
    for n in (2, 3, 4):
        goto_frame(app, n)
        seen.append((frame_shown(app)[0], value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME)))
    ev.equal(seen, [(n, "60", False) for n in (2, 3, 4)],
             "Blue's Volume reads 60 without the highlight at each of them (no frame took the 30)")


@check("sound-156")
def sound_156(app, midi, ev):
    five_frames(app, ev)
    beat, t0 = play_looping(app, ev)
    app.wait(seconds=0.6)
    before = value_text(app, BLUE_VOLUME)
    m = midi.mark()
    r = app.click(name="Sound%d" % BLUE_VOLUME, button="right", watch=["Message"], watchFrames=20)
    after = value_text(app, BLUE_VOLUME)
    app.wait(seconds=5.5 * beat / 1e9)
    app.click(name="Stop")
    app.wait(frames=5)
    got = midi.texts(m)
    goto_frame(app, 1)
    ev.expect("Stop playback to change a frame's sound" in watched(r),
              "The message line says “Stop playback to change a frame's sound”", watched(r))
    ev.expect(after != "-" and value_text(app, BLUE_VOLUME) == "60" and is_highlighted(app, BLUE_VOLUME) and
              all(t in (cc_text(40, 60), cc_text(40, 110)) for t in got),
              "Blue's Volume keeps its value; nothing arrives at the monitor but the frames' own messages",
              "reads %r before the right-click, %r after; at frame 1 after Stop %r (highlighted %r); monitor %s"
              % (before, after, value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME), short(got)))


@check("sound-157")
def sound_157(app, midi, ev):
    five_frames(app, ev)
    play_looping(app, ev)
    app.wait(seconds=0.6)
    r = app.click(name="UnsetAll", watch=["Message"], watchFrames=20)
    app.click(name="Stop")
    ev.expect("Stop playback to change a frame's sound" in watched(r),
              "The message line says “Stop playback to change a frame's sound”", watched(r))


# ---- Arm ----

def arm_lit(app, n):
    return "arm--on" in app.one(name="Arm%d" % n, hidden=True)["cls"].split()


def arms_lit(app):
    return [n for n in range(1, 9) if arm_lit(app, n)]


def tracks(app):
    sound_page(app)
    show_section(app, "Tracks")


def arm_notes(note, channel):
    names = {100: "E7", 103: "G7", 107: "B7"}
    return ["Note On %d (%s) v127 ch%d" % (note, names[note], channel), "Note Off %d (%s) ch%d" % (note, names[note], channel)]


@check("sound-158")
def sound_158(app, midi, ev):
    out_monitor(app)
    tracks(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = app.click(name="Arm1", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.equal(got, arm_notes(100, 16), "Note On 100 (E7) velocity 127 then Note Off 100 (E7) arrive on channel 16, and nothing else")
    ev.expect(arms_lit(app) == [1], "Arm 1 is lit red", "lit (arm--on, drawn red by the theme): %r" % arms_lit(app))
    ev.expect("Track 1 armed" in watched(r), "The message line says “Track 1 armed”", watched(r))


@check("sound-159")
def sound_159(app, midi, ev):
    out_monitor(app)
    tracks(app)
    app.click(name="Arm1")
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="Arm1", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.equal(got, arm_notes(100, 16), "Note On 100 (E7) velocity 127 then Note Off 100 (E7) arrive on channel 16 again")
    ev.equal(arms_lit(app), [], "Arm 1 is no longer lit")
    ev.expect("Track 1 disarmed" in watched(r), "The message line says “Track 1 disarmed”", watched(r))


@check("sound-160")
def sound_160(app, midi, ev):
    out_monitor(app)
    tracks(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = app.click(name="Arm8", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.equal(got, arm_notes(107, 16), "Note On 107 (B7) velocity 127 then Note Off 107 (B7) arrive on channel 16")
    ev.equal(arms_lit(app), [8], "Only Arm 8 is lit")
    ev.expect("Track 8 armed" in watched(r), "The message line says “Track 8 armed”", watched(r))


def sender_then_watch(app, midi, send, frames=60):
    """Sends from the sender and watches the message line while the app takes it in."""
    send()
    return app.send("wait", frames=1, watch=["Message"], watchFrames=frames)


@check("sound-161")
def sound_161(app, midi, ev):
    out_monitor(app)
    in_sender(app)
    tracks(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = sender_then_watch(app, midi, lambda: midi.note_on(SENDER, 103, 100, channel=16))
    app.wait(seconds=0.5)
    ev.equal(arms_lit(app), [4], "Arm 4 is lit")
    ev.expect(said(app, r, "Track 4 armed on the Tempera", timeout=6.0),
              "The message line says “Track 4 armed on the Tempera”", "%r, then %r" % (watched(r), app.status()))
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")


@check("sound-162")
def sound_162(app, midi, ev):
    out_monitor(app)
    in_sender(app)
    tracks(app)
    midi.note_on(SENDER, 103, 100, channel=16)
    app.wait(seconds=1.0)
    r = sender_then_watch(app, midi, lambda: midi.note_on(SENDER, 103, 100, channel=16))
    app.wait(seconds=0.5)
    ev.equal(arms_lit(app), [], "Arm 4 is no longer lit")
    ev.expect(said(app, r, "Track 4 disarmed on the Tempera", timeout=6.0),
              "The message line says “Track 4 disarmed on the Tempera”", "%r, then %r" % (watched(r), app.status()))


def no_arm_message(ev, app, before, r, what):
    new = [t for t in history(app)[len(before):] if "armed" in t]
    ev.expect(arms_lit(app) == [] and not new and not any("armed" in t for t in watched(r)), what,
              "lit: %r; new log entries about arming %r; message line %r" % (arms_lit(app), new, watched(r)))


@check("sound-163")
def sound_163(app, midi, ev):
    out_monitor(app)
    in_sender(app)
    tracks(app)
    before = history(app)
    r = sender_then_watch(app, midi, lambda: midi.note_off(SENDER, 103, channel=16))
    app.wait(seconds=0.5)
    no_arm_message(ev, app, before, r, "No Arm is lit and no arm message appears")


@check("sound-164")
def sound_164(app, midi, ev):
    out_monitor(app)
    in_sender(app)
    tracks(app)
    before = history(app)
    r = sender_then_watch(app, midi, lambda: midi.note_on(SENDER, 100, 100, channel=1))
    app.wait(seconds=0.5)
    no_arm_message(ev, app, before, r, "No Arm is lit and no arm message appears")


@check("sound-165")
def sound_165(app, midi, ev):
    out_monitor(app)
    in_sender(app)
    tracks(app)
    before = history(app)
    clicked = now_ns()
    app.click(name="Arm1")
    midi.note_on(SENDER, 100, 100, channel=16)
    sent = now_ns()
    r = app.send("wait", frames=1, watch=["Message"], watchFrames=60)
    app.wait(seconds=0.5)
    ev.note("the sender's note went %.0f ms after the click began" % ((sent - clicked) / 1e6))
    ev.expect(arms_lit(app) == [1], "Arm 1 stays lit", "lit: %r" % arms_lit(app))
    new = history(app)[len(before):]
    ev.expect("Track 1 disarmed on the Tempera" not in new and "Track 1 disarmed on the Tempera" not in watched(r),
              "No “Track 1 disarmed on the Tempera” appears", "new log entries %r" % new)


@check("sound-166")
def sound_166(app, midi, ev):
    out_monitor(app)
    in_sender(app)
    tracks(app)
    app.click(name="Arm1")
    app.wait(seconds=1.0)
    r = sender_then_watch(app, midi, lambda: midi.note_on(SENDER, 100, 100, channel=16))
    app.wait(seconds=0.5)
    ev.equal(arms_lit(app), [], "Arm 1 is no longer lit")
    ev.expect(said(app, r, "Track 1 disarmed on the Tempera", timeout=6.0),
              "The message line says “Track 1 disarmed on the Tempera”", "%r, then %r" % (watched(r), app.status()))


@check("sound-167")
def sound_167(app, midi, ev):
    out_monitor(app)
    app.page("Setup")
    app.click(name="ControlMinus")
    app.wait(frames=3)
    ev.equal(app.text("ControlValue"), "15", "(step 2: the Control channel shows 15)")
    tracks(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="Arm1")
    got = wait_quiet(midi, m)
    ev.equal(got, arm_notes(100, 15), "Note On 100 velocity 127 then Note Off 100 arrive on channel 15")


@check("sound-168")
def sound_168(app, midi, ev):
    app.page("Setup")
    app.click(name="ControlMinus")
    app.wait(frames=3)
    ev.equal(app.text("ControlValue"), "15", "(step 2: the Control channel shows 15)")
    tracks(app)
    want = ("Arm gets a track ready to record audio on the Tempera: it sends notes 100 to 107 on the Control channel "
            "(15). Lit means armed.")
    ev.equal(help_text(app), want, "The help line says “%s”" % want)


@check("sound-169")
def sound_169(app, midi, ev):
    out_monitor(app)
    tracks(app)
    app.click(name="Arm1")
    app.wait(frames=3)
    ev.equal(arms_lit(app), [1], "(step 2: Arm 1 is lit)")
    app.restart()
    if app.current_page() != "Sound":
        sound_page(app)
    show_section(app, "Tracks")
    ev.equal(arms_lit(app), [], "No Arm is lit")


@check("sound-170")
def sound_170(app, midi, ev):
    tracks(app)
    ev.equal(tooltip_after_rest(app, name="Arm3"), ["Arm track 3 on the Tempera"],
             "A tooltip says “Arm track 3 on the Tempera”")


# ---- Hold ----

def hold_note(app):
    return app.text("HoldNoteValue", within={"name": "SoundTracks"})


def hold_velocity(app):
    return app.text("VelocityValue", within={"name": "SoundTracks"})


@check("sound-172")
def sound_172(app, midi, ev):
    out_monitor(app)
    tracks(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = app.click(name="HoldNoteUp", watch=["Message"], watchFrames=20)
    app.wait(seconds=0.5)
    ev.equal(hold_note(app), "C#4", "Note reads C#4")
    ev.expect("Hold note: C#4" in watched(r), "The message line says “Hold note: C#4”", watched(r))
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")


@check("sound-173")
def sound_173(app, midi, ev):
    tracks(app)
    r = app.click(name="HoldNoteDown", watch=["Message"], watchFrames=20)
    ev.expect(hold_note(app) == "B3" and "Hold note: B3" in watched(r), "Note reads B3 and the message line says “Hold note: B3”",
              "reads %r; message line %r" % (hold_note(app), watched(r)))


@check("sound-174")
def sound_174(app, midi, ev):
    out_monitor(app)
    tracks(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = app.click(name="VelocityUp", watch=["Message"], watchFrames=20)
    app.wait(seconds=0.5)
    ev.equal(hold_velocity(app), "101", "Velocity reads 101")
    ev.expect("Hold velocity: 101" in watched(r), "The message line says “Hold velocity: 101”", watched(r))
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")


def press_hold(app, midi, ev, note="Note On 60 (C4) v100 ch1"):
    """Press Hold (bottom right); the Note On it sends."""
    m = midi.mark()
    app.click(name="Hold")
    got = wait_quiet(midi, m)
    ev.expect(note in got, "(Hold: %s arrives)" % note, short(got))
    return got


@check("sound-175")
def sound_175(app, midi, ev):
    out_monitor(app)
    press_hold(app, midi, ev)
    tracks(app)
    m = midi.mark()
    app.click(name="HoldNoteUp")
    got = wait_quiet(midi, m)
    ev.equal(got, ["Note Off 60 (C4) ch1", "Note On 61 (C#4) v100 ch1"],
             "Note Off 60 (C4) then Note On 61 (C#4) velocity 100 arrive on channel 1, and nothing else")


@check("sound-176")
def sound_176(app, midi, ev):
    out_monitor(app)
    press_hold(app, midi, ev)
    tracks(app)
    m = midi.mark()
    app.click(name="VelocityUp")
    got = wait_quiet(midi, m)
    ev.equal(got, ["Note Off 60 (C4) ch1", "Note On 60 (C4) v101 ch1"],
             "Note Off 60 (C4) then Note On 60 (C4) velocity 101 arrive on channel 1")


@check("sound-177")
def sound_177(app, midi, ev):
    out_monitor(app)
    tracks(app)
    app.click(name="HoldNoteUp")
    app.click(name="HoldNoteUp")
    app.wait(frames=3)
    ev.equal(hold_note(app), "D4", "(step 2: Note reads D4)")
    m = midi.mark()
    r = app.click(name="Hold", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.expect("Note On 62 (D4) v100 ch1" in got, "Note On 62 (D4) velocity 100 arrives on channel 1", short(got))
    ev.expect("Hold: On (D4)" in watched(r), "The message line says “Hold: On (D4)”", watched(r))


@check("sound-178")
def sound_178(app, midi, ev):
    tracks(app)
    for _ in range(3):
        app.click(name="HoldNoteUp")
    app.wait(frames=3)
    ev.equal(hold_note(app), "D#4", "(step 2: Note reads D#4)")
    app.restart()
    if app.current_page() != "Sound":
        sound_page(app)
    show_section(app, "Tracks")
    ev.equal(hold_note(app), "D#4", "Hold › Note reads D#4")


@check("sound-179")
def sound_179(app, midi, ev):
    tracks(app)
    app.click(name="VelocityDown")
    app.click(name="VelocityDown")
    app.wait(frames=3)
    ev.equal(hold_velocity(app), "98", "(step 2: Velocity reads 98)")
    app.restart()
    if app.current_page() != "Sound":
        sound_page(app)
    show_section(app, "Tracks")
    ev.equal(hold_velocity(app), "98", "Hold › Velocity reads 98")


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_number(name):
    """C4 is 60, C-1 is 0."""
    pitch = name.rstrip("-0123456789")
    return NOTE_NAMES.index(pitch) + (int(name[len(pitch):]) + 1) * 12


@check("sound-180")
def sound_180(app, midi, ev):
    tracks(app)
    app.press(name="HoldNoteUp")
    app.wait(seconds=1.5)
    app.release()
    app.wait(frames=3)
    seen = hold_note(app)
    ev.expect(note_number(seen) - 60 > 5, "Note has stepped up several notes in a row (more than five), not just one",
              "from C4 to %s (%d steps)" % (seen, note_number(seen) - 60))


def held_to_end(app, ev, button, seconds, reader, want, what):
    tracks(app)
    app.press(name=button)
    app.wait(seconds=seconds)
    app.release()
    app.wait(seconds=0.3)
    first = reader(app)
    before = history(app)
    r = app.click(name=button, watch=["Message"], watchFrames=20)
    app.wait(seconds=0.3)
    new = history(app)[len(before):]
    ev.expect(first == want and reader(app) == want and not new, what,
              "after holding %s for %g s it read %r; after one more click %r, new messages %r" % (
                  button, seconds, first, reader(app), new))


@check("sound-181")
def sound_181(app, midi, ev):
    held_to_end(app, ev, "HoldNoteDown", 8, hold_note, "C-1", "Note still reads C-1 and no new message appears")


@check("sound-182")
def sound_182(app, midi, ev):
    held_to_end(app, ev, "HoldNoteUp", 8, hold_note, "G9", "Note still reads G9 and no new message appears")


@check("sound-183")
def sound_183(app, midi, ev):
    held_to_end(app, ev, "VelocityDown", 12, hold_velocity, "1", "Velocity reads 1 and no new message appears")


@check("sound-184")
def sound_184(app, midi, ev):
    tracks(app)
    app.click(name="HoldNoteUp")
    app.wait(frames=3)
    app.key("f4")
    app.wait(frames=3)
    ev.equal(app.current_page(), "Record", "(F4 opens Record)")
    ev.equal(app.text("HoldNoteValue"), "C#4", "Record › Voice › Note reads C#4")


# ---- Load sends, loading and saving ----

def load_sends(app, option):
    """Setup › Settings › App › Load sends › Off / On."""
    if app.current_page() != "Setup":
        app.page("Setup")
    app.seg("LoadSendsSeg", option)


def load(app, path, append=False, watch=True):
    """Compose › Load… (or Append…) with a file: the dialog is answered with its path."""
    if app.current_page() != "Compose":
        app.page("Compose")
    app.dialogs([path])
    r = app.click(name="Append" if append else "Load", watch=["Message"] if watch else None, watchFrames=40)
    app.wait(seconds=0.5)
    return r


def save(app, path):
    if app.current_page() != "Compose":
        app.page("Compose")
    app.dialogs([path])
    app.click(name="Save")
    app.wait(seconds=0.5)


@check("sound-185")
def sound_185(app, midi, ev):
    app.key("f6")
    app.wait(frames=3)
    ev.equal(app.seg_value("LoadSendsSeg"), "On", "On is lit")


@check("sound-186")
def sound_186(app, midi, ev):
    app.page("Setup")
    r = app.click(text="Off", within={"name": "LoadSendsSeg"}, watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("LoadSendsSeg"), "Off", "Off is lit")
    want = "Loading a file doesn't send its canvas or Sound values"
    ev.expect(want in watched(r), "The message line says “%s”" % want, watched(r))


@check("sound-187")
def sound_187(app, midi, ev):
    load_sends(app, "Off")
    r = app.click(text="On", within={"name": "LoadSendsSeg"}, watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("LoadSendsSeg"), "On", "On is lit")
    want = "Loading a file sends its canvas and Sound values"
    ev.expect(want in watched(r), "The message line says “%s”" % want, watched(r))


@check("sound-188")
def sound_188(app, midi, ev):
    load_sends(app, "Off")
    app.restart()    # it reopens on Setup › Settings (F6 there would step to Keys)
    app.wait(frames=3)
    ev.equal(app.seg_value("LoadSendsSeg"), "Off", "Settings › App › Load sends shows Off")


@check("sound-189")
def sound_189(app, midi, ev):
    out_monitor(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = load(app, app.stage("Pattern.mid"))
    got = wait_quiet(midi, m, quiet=0.5)
    sound = [t for t in got if t.split()[:2] in (["CC", "40"], ["CC", "24"], ["CC", "30"])]
    ev.expect(sorted(sound) == sorted([cc_text(40, 100), cc_text(24, 80), cc_text(30, 90)]),
              "CC 40 = 100, CC 24 = 80 and CC 30 = 90 arrive on channel 1, once each",
              "CC 24 / 30 / 40: %r (of %d messages)" % (sound, len(got)))
    want = "Loaded 8 frames; sent canvas 5 and 3 Sound values"
    ev.expect(said(app, r, want), "The message line says “%s”" % want, watched(r))


@check("sound-190")
def sound_190(app, midi, ev):
    out_monitor(app)
    load_sends(app, "Off")
    app.wait(seconds=0.3)
    m = midi.mark()
    r = load(app, app.stage("Pattern.mid"))
    got = wait_quiet(midi, m, quiet=0.5)
    sound = [t for t in got if t.split()[:2] in (["CC", "40"], ["CC", "24"], ["CC", "30"])]
    frames = [t for t in got if t.split()[:2] in (["CC", "10"], ["CC", "11"], ["CC", "12"])]
    ev.expect(not sound and frames, "No CC 24, 30 or 40 arrives at the monitor (the frames' own CC 10, CC 11 and CC 12 still do)",
              "CC 24 / 30 / 40: %r; %d frame CCs" % (sound, len(frames)))
    ev.expect(said(app, r, "Loaded 8 frames; canvas 5 and 3 Sound values not sent"), "The message line says “Loaded 8 frames; canvas 5 and 3 Sound values not sent”", watched(r))


@check("sound-191")
def sound_191(app, midi, ev):
    out_monitor(app)
    load_sends(app, "Off")
    load(app, app.stage("Pattern.mid"))
    sound_page(app)
    if shown_section(app) != "Emitters":
        show_section(app, "Emitters")
    seen = {}
    for section in ("Emitters", "Effects", "Tracks"):
        show_section(app, section)
        seen[section] = unset_state(app, section)[1]
    want = {"Emitters": {BLUE_VOLUME: "100"}, "Effects": {FILTER_CUTOFF: "80"}, "Tracks": {TRACK1: "90"}}
    ev.equal(seen, want, "Blue's Volume reads 100; Effects › Filter cutoff 80; Tracks › Track 1 volume 90; everything else “-”")
    ev.equal((readout(app, "SET"), readout(app, "LAST")), ("3 / 101", "-"), "SET shows “3 / 101” and LAST “-”")


@check("sound-192")
def sound_192(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, RED_VOLUME, 50)
    wait_quiet(midi, 0)
    m = midi.mark()
    load(app, app.stage("Pattern.mid"))
    got = wait_quiet(midi, m, quiet=0.5)
    sound_page(app)
    ev.equal((value_text(app, RED_VOLUME), value_text(app, BLUE_VOLUME)), ("-", "100"),
             "Red's Volume reads “-”; Blue's Volume reads 100")
    ev.expect(not any(t.startswith("CC 56 ") for t in got), "No CC 56 arrives during the load", short(got))


@check("sound-193")
def sound_193(app, midi, ev):
    out_monitor(app)
    load(app, app.stage("Pattern.mid"))
    sound_page(app)
    sound_target(app, "Frame")
    wait_quiet(midi, 0, quiet=0.5)
    m = midi.mark()
    goto_frame(app, 3)
    got = wait_quiet(midi, m, quiet=0.5)
    ev.equal((frame_shown(app)[0], value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME)), (3, "40", True),
             "Blue's Volume reads 40, highlighted (at frame 3)")
    ev.expect(cc_text(40, 40) in got, "CC 40 = 40 arrives on channel 1", short(got))


@check("sound-194")
def sound_194(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 70)
    wait_quiet(midi, 0)
    m = midi.mark()
    before = history(app)
    load(app, app.stage("showreel.mid"))
    line = app.status()
    got = wait_quiet(midi, m, quiet=0.5)
    sound_page(app)
    new = history(app)[len(before):]
    ev.equal((value_text(app, BLUE_VOLUME), readout(app, "SET")), ("-", "0 / 101"),
             "Blue's Volume reads “-” and SET shows “0 / 101”")
    ev.expect(not any(t.startswith("CC 40 ") for t in got) and line == "Loaded 413 frames"
              and not any("Sound value" in t for t in new),
              "No CC 40 arrives, and the message line says “Loaded 413 frames”, with nothing about Sound values",
              "CC 40: %r; the line %r; messages %r" % ([t for t in got if t.startswith("CC 40 ")], line, new))


@check("sound-195")
def sound_195(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 70)
    wait_quiet(midi, 0)
    m = midi.mark()
    load(app, app.stage("Pattern.mid"), append=True)
    got = wait_quiet(midi, m, quiet=0.5)
    sound_page(app)
    ev.equal((value_text(app, BLUE_VOLUME), value_text(app, FILTER_CUTOFF), value_text(app, TRACK1)), ("70", "-", "-"),
             "Blue's Volume still reads 70; Filter cutoff and Track 1 volume read “-”")
    ev.expect(readout(app, "SET") == "1 / 101" and not any(t.startswith("CC 24 ") or t.startswith("CC 30 ") for t in got),
              "SET shows “1 / 101”; no CC 24 or 30 arrives",
              "SET %r; CC 24 / 30: %r" % (readout(app, "SET"), [t for t in got if t.split()[:2] in (["CC", "24"], ["CC", "30"])]))


@check("sound-196")
def sound_196(app, midi, ev):
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    show_section(app, "Effects")
    damper(app, "On")
    path = app.save_path("SoundRoundTrip.mid")
    save(app, path)
    sound_page(app)
    app.click(name="UnsetAll")
    app.wait(frames=3)
    ev.equal(readout(app, "SET"), "0 / 101", "(step 4: nothing is set)")
    load(app, path)
    sound_page(app)
    show_section(app, "Emitters")
    blue = value_text(app, BLUE_VOLUME)
    show_section(app, "Effects")
    ev.equal((blue, value_text(app, DAMPER), damper_lit(app)), ("100", "On", "On"),
             "Blue's Volume reads 100 and the Damper shows On")
    ev.equal(readout(app, "SET"), "2 / 101", "SET shows “2 / 101”")


@check("sound-197")
def sound_197(app, midi, ev):
    new_frames(app, 1)
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 50)
    path = app.save_path("FrameSound.mid")
    save(app, path)
    load(app, path)
    goto_frame(app, 2)
    sound_page(app)
    ev.equal(app.seg_value("SoundTargetSeg"), "Frame", "(the switch is still on Frame)")
    ev.equal((frame_shown(app)[0], value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME)), (2, "50", True),
             "Blue's Volume reads 50, highlighted (at frame 2)")


@check("sound-198")
def sound_198(app, midi, ev):
    out_monitor(app)
    in_sender(app)
    sound_page(app)
    sound_target(app, "Frame")
    drag_slider(app, BLUE_VOLUME, 90)
    app.page("Record")
    app.seg("RecordModeSeg", "Replace")
    app.seg("RecordTriggerSeg", "Now")
    app.seg("RecordLengthSeg", "1")
    m = midi.mark()
    r = app.click(name="RecordTransport", watch=["RecordStatusTitle"], watchFrames=2)
    # a Blue emitter placed on the Tempera: select Blue (note 96), place at track 1 row 1 (note 0)
    midi.note_on(SENDER, 96, 100, channel=16)
    midi.note_on(SENDER, 0, 100, channel=16)
    app.wait(seconds=1.5)
    status = app.text("RecordStatusTitle")
    if app.text("PlayPause") != "► Play":
        app.click(name="Stop")
    app.wait(frames=5)
    ev.note("Record's status while it ran: %r, after: %r; the frame count after: %r" % (watched(r, "RecordStatusTitle"), status,
                                                                                    frame_shown(app)))
    goto_frame(app, 1)
    sound_page(app)
    ev.equal((value_text(app, BLUE_VOLUME), is_highlighted(app, BLUE_VOLUME)), ("90", True),
             "Blue's Volume reads 90, highlighted")
    ev.note("frame 1's events after the take: %r" % (app.get("TemperaMental.Frames.FrameManager:PublishedCurrentFrame.Events"),))


# ---- readouts a file changes ----

@check("sound-202")
def sound_202(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 70)
    ev.equal(app.last(), ("Blue volume", "70"), "(step 2: LAST shows “Blue volume” and, under it, “70”)")
    load(app, app.stage("Pattern.mid"))
    sound_page(app)
    ev.equal((app.last(), readout(app, "SET")), (("", "-"), "3 / 101"), "LAST shows “-” with no name beside it, and SET “3 / 101”")
