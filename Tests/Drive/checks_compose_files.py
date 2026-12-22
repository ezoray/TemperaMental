"""Compose (Docs/test-plan/drafts/compose.json): Follow Tempera and the files (Load, Append, Save). Helpers are in
checks_compose.py. Files are loaded through the driver's stand-in for the dialog (what Load does after its dialog);
saved files go to the drive build's own folder (app.save_path), not Tests/Files/out, so nothing it writes is in
~/Documents."""

import time

from common import COLOURS, lit
from drive import SENDER, now_ns
from plan import check
from checks_compose import (PATTERN_1, after, draw, calm, canvas, canvas_step, frame_readout, goto_frame, grid, history,
                            keys, load, locked, new_messages, no_new, pictures, placed, ports, programs, record_now,
                            said, setup_log, setup_settings, show, strip, tooltip, two_lane, numbers, ringed, settled)


def sender_on(midi, note, velocity=100, channel=16, wait=None, app=None):
    midi.note_on(SENDER, note, velocity, channel)
    if app is not None:
        app.wait(seconds=wait or 0.4)


def marked(app):
    return [c for c in COLOURS if lit(app.one(name="Draw" + c))]


def follow_value(app):
    return app.seg_value("FollowSeg")


def loop_on(app):
    """Compose › Audition › Loop › On."""
    app.click(text="On", within={"name": "LoopSeg", "within": {"name": "PageCompose"}})
    app.wait(frames=2)


def tempo(app, page="PageCompose"):
    return app.text("BpmValue", within={"name": page})


def sound_set(app):
    """F5, then the Sound page's Set readout."""
    keys(app, "f5")
    app.wait(frames=3)
    return app.readouts().get("SET")


def log_lines(app):
    """Setup › Log's lines (F6, then F6 again until it shows), all of them in order."""
    setup_log(app)
    return [e.get("text") for e in app.find(cls="log-text", hidden=True)]


# Pattern.mid as Tests/Files/make.py writes it: each frame's start emitters, and the Emitters, Events and Notes readouts
PATTERN_STARTS = [
    {(1, 1): "Blue", (2, 1): "Red"}, {(1, 1): "Blue"}, {(1, 1): "Blue"}, {(8, 8): "Green"},
    {(5, 1): "Blue"}, {(6, 1): "Yellow"}, {(7, 1): "Red"}, {(8, 1): "Blue"}]
PATTERN_COUNTS = [("2", "0", "0"), ("1", "2", "1"), ("1", "2", "0"), ("1", "0", "0"),
                  ("1", "0", "1"), ("1", "0", "1"), ("1", "0", "0"), ("1", "0", "0")]


def walk(app, n):
    """Z, then C n − 1 times: each frame's Emitters, Events and Notes readouts."""
    keys(app, "z")
    out = []
    for i in range(n):
        r = app.readouts()
        out.append((r["EMITTERS"], r["EVENTS"], r["NOTES"]))
        if i < n - 1:
            keys(app, "c")
    return out


def strip_pictures(app, ev, label, count):
    """Every frame's picture (for up to 14 frames): the strip read at the first frame and at the last."""
    keys(app, "z")
    app.wait(frames=4)
    pics = pictures(app, ev, label + "-first")
    if count > 7:
        keys(app, "v")
        app.wait(frames=4)
        pics.update(pictures(app, ev, label + "-last"))
    return [pics.get(n) for n in range(1, count + 1)]


def save(app, name):
    path = app.save_path(name)
    said_now = load(app, button="Save", path=path)
    return path, said_now


def fresh(app):
    """Start afresh, in the middle of a check: quit, wipe its settings, start."""
    app.stop()
    app.fresh = True
    app.start()


# =====================================================================================================================
# mac-compose-follow
# =====================================================================================================================

@check("compose-192")
def compose_192(app, midi, ev):
    ev.equal(follow_value(app), "On", "Compose › Drawing › Follow Tempera has On lit")


@check("compose-193")
def compose_193(app, midi, ev):
    ports(app)
    sender_on(midi, 0, app=app)
    ev.equal(placed(app), {(1, 1): "Blue"}, "a Blue emitter appears at column 1, row 1")
    ev.equal(app.readouts()["EMITTERS"], "1", "the Emitters readout shows “1”")


@check("compose-194")
def compose_194(app, midi, ev):
    ports(app)
    got = after(app, midi, lambda: sender_on(midi, 0), 2.0)
    ev.note("grid: %s" % show(placed(app)))
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds")


@check("compose-195")
def compose_195(app, midi, ev):
    ports(app)
    sender_on(midi, 97, app=app)
    ev.equal(marked(app), ["Red"], "the Red circle is marked as the draw colour")
    ev.equal(app.text("ClearColour"), "Clear Red", "Compose › Drawing › Clear colour reads “Clear Red”")


@check("compose-196")
def compose_196(app, midi, ev):
    ports(app)
    got = after(app, midi, lambda: sender_on(midi, 97), 2.0)
    ev.note("marked: %r" % marked(app))
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds")


@check("compose-197")
def compose_197(app, midi, ev):
    ports(app)
    keys(app, "3")
    sender_on(midi, 96, app=app)
    ev.equal(marked(app), ["Blue"], "the Blue circle is marked as the draw colour")


@check("compose-198")
def compose_198(app, midi, ev):
    ports(app)
    sender_on(midi, 98, app=app)
    ev.equal(marked(app), ["Yellow"], "the Yellow circle is marked as the draw colour")


@check("compose-199")
def compose_199(app, midi, ev):
    ports(app)
    sender_on(midi, 99, app=app)
    ev.equal(marked(app), ["Green"], "the Green circle is marked as the draw colour")


@check("compose-200")
def compose_200(app, midi, ev):
    ports(app)
    sender_on(midi, 97, app=app)
    sender_on(midi, 14, app=app)
    ev.equal(placed(app), {(2, 3): "Red"}, "a Red emitter appears at column 2, row 3")


@check("compose-201")
def compose_201(app, midi, ev):
    ports(app)
    keys(app, "4")
    sender_on(midi, 40, app=app)
    ev.equal(placed(app), {(4, 5): "Blue"},
             "a Blue emitter appears at column 4, row 5 (Blue is the Tempera's selected colour until it sends another)")


@check("compose-202")
def compose_202(app, midi, ev):
    ports(app)
    sender_on(midi, 91, app=app)
    ev.equal(placed(app), {(8, 8): "Blue"}, "a Blue emitter appears at column 8, row 8")


@check("compose-203")
def compose_203(app, midi, ev):
    ports(app)
    sender_on(midi, 40, app=app)
    ev.expect(placed(app) == {(4, 5): "Blue"}, "(step 3) the emitter appears", show(placed(app)))
    midi.note_off(SENDER, 40, 16)
    app.wait(seconds=0.4)
    ev.equal(placed(app), {}, "column 4, row 5 is empty")
    ev.equal(app.readouts()["EMITTERS"], "0", "the Emitters readout shows “0”")


@check("compose-204")
def compose_204(app, midi, ev):
    ports(app)
    sender_on(midi, 40, app=app)
    ev.expect(placed(app) == {(4, 5): "Blue"}, "(step 3) the emitter appears", show(placed(app)))
    sender_on(midi, 40, velocity=0, app=app)
    ev.equal(placed(app), {}, "column 4, row 5 is empty")


@check("compose-205")
def compose_205(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    midi.note_off(SENDER, 12, 16)
    app.wait(seconds=0.4)
    keys(app, "cmd+z")
    ev.equal(placed(app), {}, "column 1, row 1 is empty: the undo took back the click, as the Note Off made no step")


@check("compose-206")
def compose_206(app, midi, ev):
    ports(app)
    sender_on(midi, 8)
    sender_on(midi, 92, app=app)
    ev.equal(placed(app), {}, "the grid stays empty")
    ev.equal(app.readouts()["EMITTERS"], "0", "the Emitters readout shows “0”")


@check("compose-207")
def compose_207(app, midi, ev):
    ports(app)
    sender_on(midi, 0, channel=1, app=app)
    ev.equal(placed(app), {}, "the grid stays empty")


@check("compose-208")
def compose_208(app, midi, ev):
    ports(app)
    setup_settings(app)
    app.click(name="ControlMinus")
    app.wait(frames=2)
    ev.note("Control channel: %s" % app.text("ControlValue"))
    keys(app, "f1")
    sender_on(midi, 0, channel=15, app=app)
    ev.equal(placed(app), {(1, 1): "Blue"}, "a Blue emitter appears at column 1, row 1")


@check("compose-209")
def compose_209(app, midi, ev):
    ports(app)
    app.click_cell(1, 1)
    sender_on(midi, 0, app=app)
    keys(app, "cmd+z")
    ev.equal(placed(app), {}, "column 1, row 1 is empty")
    ev.equal(said(app, "Undo: drawing"), "Undo: drawing", "the message line shows “Undo: drawing” (the Tempera's repeat made no step)")


@check("compose-210")
def compose_210(app, midi, ev):
    ports(app)
    sender_on(midi, 0)
    time.sleep(1.0)
    sender_on(midi, 12, app=app)
    ev.expect(placed(app) == {(1, 1): "Blue", (2, 1): "Blue"}, "(step 3) both emitters appear", show(placed(app)))
    keys(app, "cmd+z")
    ev.equal(placed(app), {}, "column 1, row 1 and column 2, row 1 are both empty")
    ev.equal(said(app, "Undo: Tempera edit"), "Undo: Tempera edit", "the message line shows “Undo: Tempera edit”")


@check("compose-211")
def compose_211(app, midi, ev):
    ports(app)
    sender_on(midi, 0)
    time.sleep(3.0)
    sender_on(midi, 12, app=app)
    keys(app, "cmd+z")
    ev.equal(placed(app), {(1, 1): "Blue"}, "column 2, row 1 is empty; column 1, row 1 still holds its Blue emitter")


@check("compose-212")
def compose_212(app, midi, ev):
    ports(app)
    sender_on(midi, 0, app=app)
    calm(app)
    got = after(app, midi, lambda: keys(app, "cmd+z"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 12 = 0 ch1"], "after Cmd+Z the monitor receives CC 10 = 0, then CC 12 = 0, both on channel 1")


@check("compose-213")
def compose_213(app, midi, ev):
    ports(app)
    two_lane(app, "Red")
    sender_on(midi, 96)
    sender_on(midi, 24, app=app)
    ev.equal(placed(app), {(3, 1): "Red"}, "a Red emitter appears at column 3, row 1")


@check("compose-214")
def compose_214(app, midi, ev):
    app.seg("FollowSeg", "Off")
    ev.equal(follow_value(app), "Off", "Off is lit")
    ev.equal(said(app, "Control channel 16, Follow Tempera OFF"), "Control channel 16, Follow Tempera OFF",
             "the message line shows “Control channel 16, Follow Tempera OFF”")


@check("compose-215")
def compose_215(app, midi, ev):
    ports(app)
    app.seg("FollowSeg", "Off")
    sender_on(midi, 0, app=app)
    ev.equal(placed(app), {}, "the grid stays empty")
    ev.equal(app.readouts()["EMITTERS"], "0", "the Emitters readout shows “0”")


@check("compose-216")
def compose_216(app, midi, ev):
    ports(app)
    app.seg("FollowSeg", "Off")
    sender_on(midi, 97, app=app)
    ev.equal(marked(app), ["Blue"], "the Blue circle is still marked as the draw colour")


@check("compose-217")
def compose_217(app, midi, ev):
    ports(app)
    app.seg("FollowSeg", "Off")
    sender_on(midi, 97, app=app)
    got = after(app, midi, lambda: app.click(name="DrawRed"), 2.0)
    ev.equal(got, [], "nothing arrives at the monitor within 2 seconds of the click")


@check("compose-218")
def compose_218(app, midi, ev):
    ports(app)
    app.seg("FollowSeg", "Off")
    sender_on(midi, 0, app=app)
    got = after(app, midi, lambda: keys(app, "k"))
    ev.equal(got, ["CC 10 = 0 ch1", "CC 12 = 0 ch1"], "after K the monitor receives CC 10 = 0, then CC 12 = 0, both on channel 1")


@check("compose-219")
def compose_219(app, midi, ev):
    ports(app)
    app.seg("FollowSeg", "Off")
    app.seg("FollowSeg", "On")
    sender_on(midi, 0, app=app)
    ev.equal(placed(app), {(1, 1): "Blue"}, "a Blue emitter appears at column 1, row 1")


@check("compose-220")
def compose_220(app, midi, ev):
    app.seg("FollowSeg", "Off")
    app.restart()
    ev.equal(follow_value(app), "Off", "Compose › Drawing › Follow Tempera has Off lit")


def playing(app):
    return app.get("FrameSequenceManager:State")


@check("compose-221")
def compose_221(app, midi, ev):
    ports(app)
    keys(app, "k")
    loop_on(app)
    app.click(name="FrameStart")    # plan correction: from the last frame with Loop on, playback stops at its first beat
    app.wait(frames=3)
    keys(app, "space")
    app.wait(seconds=0.3)
    ev.note("playback after Space: %s" % playing(app))
    sender_on(midi, 0, app=app)
    ev.note("playback when the note was sent: %s" % playing(app))
    keys(app, "b")
    app.wait(frames=4)
    ev.equal((show(placed(app)), app.readouts()["EMITTERS"]), ("an empty grid", "0"),
             "the grid is empty and the Emitters readout shows “0”: the placement went into no frame")


@check("compose-222")
def compose_222(app, midi, ev):
    ports(app, sender=False)
    keys(app, "k")
    loop_on(app)
    app.click(name="FrameStart")    # plan correction: from the last frame with Loop on, playback stops at its first beat
    app.wait(frames=3)
    keys(app, "space")
    app.wait(seconds=1.0)
    ev.note("playback a second after Space: %s" % playing(app))
    ev.equal(not app.one(name="FollowSeg")["enabled"], True, "Compose › Drawing › Follow Tempera is locked")


@check("compose-223")
def compose_223(app, midi, ev):
    ports(app)
    state = record_now(app, trigger="Start")
    ev.equal(state, "Armed", "(step 4) Record flashes, armed")
    sender_on(midi, 0, app=app)
    ev.equal(placed(app), {}, "the grid stays empty")
    ev.equal(app.readouts()["EMITTERS"], "0", "the Emitters readout shows “0”")


# =====================================================================================================================
# mac-compose-files
# =====================================================================================================================

@check("compose-224")
def compose_224(app, midi, ev):
    keys(app, "k", "k")
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    ev.equal(frame_readout(app), "1 / 8", "the Frame readout shows “1 / 8”")
    s = strip(app)
    ev.equal((numbers(s), ringed(s)), ([str(n) for n in range(1, 8)], ["1"]),
             "the Sequence strip shows pictures 1 to 7 with picture 1 ringed")


@check("compose-225")
def compose_225(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    ev.equal(tempo(app), "90", "Compose › Tempo shows 90")


@check("compose-226")
def compose_226(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    ev.equal(canvas(app), "5", "Compose › Canvas shows “5”")
    ev.equal(app.text("SoundStatus"), "Canvas 5", "the status line shows “Canvas 5”")


@check("compose-227")
def compose_227(app, midi, ev):
    ports(app, sender=False)
    m = midi.mark()
    started = now_ns()
    load(app, "Pattern.mid")
    app.wait(seconds=1.5)
    got = programs(midi, m)
    ev.equal([t for _, t in got], ["Program 4 ch1"], "the monitor receives Program Change 4 on channel 1, only once")
    if got:
        delay = (got[0][0] - started) / 1e9
        ev.expect(delay < 0.5, "straight after the dialog closes, without the usual three-quarter-second wait",
                  "%.3f s after Load was pressed" % delay)


@check("compose-228")
def compose_228(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    ev.equal(app.text("LoopRange"), "Loop 2 – 4 of 8", "the box beside All frames reads “Loop 2 – 4 of 8”")


@check("compose-229")
def compose_229(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Pattern.mid"))
    ev.equal(sound_set(app), "3 / 101", "the Sound page's Set readout shows “3 / 101”")


def loaded_lines(app):
    """The Log's lines, less the Setup page's own hint that opening the Log adds at the end."""
    lines = log_lines(app)
    while lines and lines[-1] == "Set these once to match your Tempera":
        lines = lines[:-1]
    return lines


@check("compose-230")
def compose_230(app, midi, ev):
    load(app, "Pattern.mid")
    lines = loaded_lines(app)
    want = ["File loaded", "Canvas 5 sent", "Loop range 2 to 4", "File's sound settings sent (3)"]
    ev.equal(lines[-4:], want, "Setup › Log's last lines read “File loaded”, “Canvas 5 sent”, “Loop range 2 to 4”, "
                               "then “File's sound settings sent (3)”")
    ev.note("the Log's last lines: %r" % lines[-8:])


@check("compose-231")
def compose_231(app, midi, ev):
    ports(app, sender=False)
    m = midi.mark()
    load(app, "Pattern.mid")
    app.wait(seconds=1.5)
    got = midi.texts(m)
    ev.note("received: %r" % got)
    for text in ("CC 40 = 100 ch1", "CC 24 = 80 ch1", "CC 30 = 90 ch1"):
        ev.equal(got.count(text), 1, "the monitor receives %s once" % text)


@check("compose-232")
def compose_232(app, midi, ev):
    ports(app, sender=False)
    setup_settings(app)
    app.seg("LoadSendsSeg", "Off")
    keys(app, "f1")
    calm(app)
    m = midi.mark()
    load(app, "Pattern.mid")
    app.wait(seconds=1.5)
    got = midi.texts(m)
    ev.note("received: %r" % got)
    ev.expect("Program 4 ch1" in got, "the monitor receives Program Change 4", repr(got))
    others = [t for t in got if t.startswith("CC") and t.split()[1] not in ("10", "11", "12")]
    ev.expect(any(t.startswith("CC 11") for t in got) and not others,
              "the monitor receives frame 1's CC 10, CC 11 and CC 12, and no other CC", "other CCs: %r" % others)


@check("compose-233")
def compose_233(app, midi, ev):
    setup_settings(app)
    app.seg("LoadSendsSeg", "Off")
    keys(app, "f1")
    said_now = load(app, "Pattern.mid")
    ev.note("Load said: %r" % said_now)
    ev.equal(said(app, "File has 3 sound settings"), "File has 3 sound settings",
             "the message line shows “File has 3 sound settings”")


@check("compose-234")
def compose_234(app, midi, ev):
    setup_settings(app)
    app.seg("LoadSendsSeg", "Off")
    keys(app, "f1")
    load(app, "Pattern.mid")
    ev.equal(sound_set(app), "3 / 101", "the Sound page's Set readout shows “3 / 101”")


@check("compose-235")
def compose_235(app, midi, ev):
    ports(app, sender=False)
    calm(app)
    m = midi.mark()
    load(app, "showreel.mid")
    app.wait(seconds=1.5)
    got = midi.texts(m)
    first = app.get("FrameManager:PublishedSequence[0].StartGroups")
    want = []
    for colour, g in enumerate(first):
        bits = int(g)
        if bits:
            want.append("CC 10 = %d ch1" % colour)
            want += ["CC 11 = %d ch1" % i for i in range(64) if bits >> i & 1]
    ev.note("frame 1 of showreel.mid as loaded: %r" % first)
    ev.equal(got, want, "on channel 1, a CC 10 for each colour in showreel.mid's frame 1, each followed by a CC 11 for each "
                        "of that colour's cells, and nothing for a colour the frame doesn't use")


@check("compose-236")
def compose_236(app, midi, ev):
    ev.note("Load said: %r" % load(app, "showreel.mid"))
    ev.equal(frame_readout(app), "1 / 413", "the Frame readout shows “1 / 413”")
    ev.equal(tempo(app), "400", "Compose › Tempo shows 400")


@check("compose-237")
def compose_237(app, midi, ev):
    canvas_step(app)
    canvas_step(app)
    load(app, "showreel.mid")
    ev.equal(canvas(app), "-", "Compose › Canvas shows “-”")


@check("compose-238")
def compose_238(app, midi, ev):
    load(app, "Pattern.mid")
    app.wait(seconds=0.5)
    said_now = load(app, "showreel.mid")
    ev.note("the second Load said: %r" % said_now)
    ev.equal(app.text("LoopRange"), "Loop all frames", "the box beside All frames reads “Loop all frames”")
    ev.equal(said(app, "Loop range: all frames"), "Loop range: all frames", "the message line shows “Loop range: all frames”")


@check("compose-239")
def compose_239(app, midi, ev):
    load(app, "Pattern.mid")
    load(app, "showreel.mid")
    ev.equal(sound_set(app), "0 / 101", "the Sound page's Set readout shows “0 / 101”")


@check("compose-240")
def compose_240(app, midi, ev):
    ev.note("Load said: %r" % load(app, "pacman.mid"))
    ev.equal(frame_readout(app), "1 / 58", "the Frame readout shows “1 / 58”")
    ev.equal(tempo(app), "400", "Compose › Tempo shows 400")


@check("compose-241")
def compose_241(app, midi, ev):
    two_lane(app, "Blue")
    load(app, "Pattern.mid")
    ev.equal(placed(app), PATTERN_1,
             "frame 1's Red emitter at column 2, row 1 stays Red (as when loaded with 2-Lane off)")


@check("compose-242")
def compose_242(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Resaved480.mid"))
    ev.equal((frame_readout(app), tempo(app), canvas(app)), ("1 / 8", "90", "5"),
             "the Frame readout shows “1 / 8”, Compose › Tempo shows 90 and Compose › Canvas shows “5”")
    ev.equal(walk(app, 8), PATTERN_COUNTS,
             "stepping with C, each frame's Emitters, Events and Notes readouts match Pattern.mid's")


@check("compose-243")
def compose_243(app, midi, ev):
    ev.note("Load said: %r" % load(app, "SplitTracks.mid"))
    ev.equal((frame_readout(app), tempo(app), canvas(app)), ("1 / 8", "90", "5"),
             "the Frame readout shows “1 / 8”, Compose › Tempo shows 90 and Compose › Canvas shows “5”")
    ev.equal(strip_pictures(app, ev, "strip", 8), PATTERN_STARTS,
             "each frame's picture in the Sequence strip matches Pattern.mid's")


@check("compose-244")
def compose_244(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "k")
    said_now = load(app, "Song.mid")
    ev.note("Load said: %r" % said_now)
    ev.equal(said(app, "No frames in that file, so nothing changed"), "No frames in that file, so nothing changed",
             "the message line shows “No frames in that file, so nothing changed”")
    ev.equal((frame_readout(app), tempo(app)), ("2 / 2", "128"), "the Frame readout still shows “2 / 2”, Compose › Tempo still shows 128")


@check("compose-245")
def compose_245(app, midi, ev):
    ports(app, sender=False)
    calm(app)
    m = midi.mark()
    load(app, "Song.mid")
    app.wait(seconds=2.0)
    ev.equal(midi.texts(m), [], "nothing arrives at the monitor within 2 seconds")


@check("compose-246")
def compose_246(app, midi, ev):
    said_now = load(app, "NoFrames.mid")
    ev.note("Load said: %r" % said_now)
    ev.equal(said(app, "No frames in that file, so nothing changed"), "No frames in that file, so nothing changed",
             "the message line shows “No frames in that file, so nothing changed”")
    ev.equal(tempo(app), "128", "Compose › Tempo still shows 128")


@check("compose-247")
def compose_247(app, midi, ev):
    app.click_cell(1, 1)
    said_now = load(app, "NotMidi.mid")
    ev.note("Load said: %r" % [s[:200] for s in said_now])
    line = app.status()
    ev.expect(line.startswith("Failed to load midi file"), "the message line shows an error beginning “Failed to load midi file”",
              line[:300])
    ev.equal((placed(app), frame_readout(app)), ({(1, 1): "Blue"}, "1 / 1"),
             "the grid still shows the Blue emitter at column 1, row 1 and the Frame readout “1 / 1”")


@check("compose-248")
def compose_248(app, midi, ev):
    ev.note("Load said: %r" % load(app, "Fast.mid"))
    ev.equal(tempo(app), "1000", "Compose › Tempo shows 1000")


@check("compose-249")
def compose_249(app, midi, ev):
    load(app, "Fast.mid")
    shown = app.status()
    lines = loaded_lines(app)
    ev.note("the Log's last lines: %r" % lines[-8:])
    want = ["File loaded", "Canvas 5 sent", "Loop range 2 to 4", "File's sound settings sent (3)",
            "File BPM 1200 exceeds maximum, setting to 1000"]
    ev.equal(lines[-5:], want, "Setup › Log's last lines read “File loaded”, the canvas, loop range and Sound messages, "
                               "then “File BPM 1200 exceeds maximum, setting to 1000”")
    ev.equal(shown, want[-1], "the status line shows the BPM message: nothing covers it")


@check("compose-250")
def compose_250(app, midi, ev):
    setup_settings(app)
    for _ in range(12):
        if app.text("MaxBpmValue") == "300":
            break
        app.click(name="MaxBpmMinus")
        app.wait(frames=2)
    ev.expect(app.text("MaxBpmValue") == "300", "(step 2) Max BPM shows 300", app.text("MaxBpmValue"))
    keys(app, "f1")
    load(app, "showreel.mid")
    ev.equal(tempo(app), "300", "Compose › Tempo shows 300")


@check("compose-251")
def compose_251(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "k")
    load(app, "Pattern.mid")
    keys(app, "cmd+z")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”: the frames before the Load are back")
    ev.equal(said(app, "Undo: Load"), "Undo: Load", "the message line shows “Undo: Load”")


@check("compose-252")
def compose_252(app, midi, ev):
    load(app, "Pattern.mid")
    keys(app, "cmd+z")
    keys(app, "cmd+shift+z")
    ev.equal(frame_readout(app), "1 / 8", "the Frame readout shows “1 / 8”")
    ev.equal(said(app, "Redo: Load"), "Redo: Load", "the message line shows “Redo: Load”")


def latch_shift_right(app, ev):
    app.click_cell(4, 4)
    keys(app, "t", "g", "f")
    app.wait(seconds=1.2)
    moved = placed(app)
    ev.expect(moved and (4, 4) not in moved, "(step 3) the emitter moves right each beat", show(moved))


@check("compose-253")
def compose_253(app, midi, ev):
    latch_shift_right(app, ev)
    load(app, "Pattern.mid")
    keys(app, "f3")
    ev.equal(app.seg_value("LatchSeg"), "Off", "Transform › Settings › Latch has Off lit")
    first = placed(app)
    app.wait(seconds=1.5)
    ev.equal((first, placed(app)), (PATTERN_1, PATTERN_1), "frame 1 of Pattern.mid stays still on the grid")


@check("compose-254")
def compose_254(app, midi, ev):
    app.click_cell(1, 1)
    ev.note("Append said: %r" % load(app, "Pattern.mid", button="Append"))
    ev.equal(frame_readout(app), "2 / 9", "the Frame readout shows “2 / 9”")
    ev.equal(placed(app), PATTERN_1, "the grid shows Pattern.mid's frame 1")


@check("compose-255")
def compose_255(app, midi, ev):
    said_now = load(app, "Pattern.mid", button="Append")
    ev.note("Append said: %r" % said_now)
    ev.equal(said(app, "8 frames appended"), "8 frames appended", "the message line shows “8 frames appended”")


@check("compose-256")
def compose_256(app, midi, ev):
    load(app, "Pattern.mid", button="Append")
    ev.equal(tempo(app), "128", "Compose › Tempo still shows 128")


@check("compose-257")
def compose_257(app, midi, ev):
    ports(app, sender=False)
    m = midi.mark()
    canvas_step(app)
    canvas_step(app)
    app.wait(seconds=1.0)
    ev.expect([t for _, t in programs(midi, m)] == ["Program 1 ch1"], "(step 3) Program Change 1 arrives",
              repr([t for _, t in programs(midi, m)]))
    m = midi.mark()
    load(app, "Pattern.mid", button="Append")
    app.wait(seconds=1.5)
    ev.equal(canvas(app), "2", "Compose › Canvas still shows “2”")
    ev.equal(programs(midi, m), [], "no Program Change arrives at the monitor")


@check("compose-258")
def compose_258(app, midi, ev):
    load(app, "Pattern.mid")
    load(app, "Pattern.mid", button="Append")
    ev.equal(app.text("LoopRange"), "Loop 2 – 4 of 16", "the box beside All frames reads “Loop 2 – 4 of 16”")


@check("compose-259")
def compose_259(app, midi, ev):
    ports(app, sender=False)
    calm(app)
    m = midi.mark()
    load(app, "Pattern.mid", button="Append")
    app.wait(seconds=1.0)
    ev.equal(sound_set(app), "0 / 101", "the Sound page's Set readout shows “0 / 101”")
    got = midi.texts(m)
    others = [t for t in got if t.startswith("CC") and t.split()[1] not in ("10", "11", "12")]
    ev.equal(others, [], "no CC other than 10, 11 and 12 arrived at the monitor")


@check("compose-260")
def compose_260(app, midi, ev):
    app.click_cell(1, 1)
    load(app, "Pattern.mid", button="Append")
    keys(app, "cmd+z")
    ev.equal((frame_readout(app), placed(app)), ("1 / 1", {(1, 1): "Blue"}),
             "the Frame readout shows “1 / 1” and the grid shows the Blue emitter at column 1, row 1")
    ev.equal(said(app, "Undo: Append"), "Undo: Append", "the message line shows “Undo: Append”")


@check("compose-261")
def compose_261(app, midi, ev):
    said_now = load(app, "Song.mid", button="Append")
    ev.note("Append said: %r" % said_now)
    ev.equal(said(app, "No frames in that file, so nothing changed"), "No frames in that file, so nothing changed",
             "the message line shows “No frames in that file, so nothing changed”")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout still shows “1 / 1”")


@check("compose-262")
def compose_262(app, midi, ev):
    latch_shift_right(app, ev)
    load(app, "Pattern.mid", button="Append")
    keys(app, "f3")
    ev.equal(app.seg_value("LatchSeg"), "Off", "Transform › Settings › Latch has Off lit")


@check("compose-263")
def compose_263(app, midi, ev):
    app.click_cell(1, 1)
    path, said_now = save(app, "Saved.mid")
    ev.note("Save said: %r (saved as %s)" % (said_now, path))
    ev.equal(said(app, "File saved"), "File saved", "the message line shows “File saved”")


@check("compose-264")
def compose_264(app, midi, ev):
    app.click_cell(1, 1)
    keys(app, "k")
    draw(app, "Red", 8, 8)
    keys(app, "k")
    path, said_now = save(app, "Frames.mid")
    ev.note("Save said: %r" % said_now)
    fresh(app)
    load(app, path=path)
    ev.equal((frame_readout(app), placed(app)), ("1 / 3", {(1, 1): "Blue"}),
             "the Frame readout shows “1 / 3” and the grid shows the Blue emitter at column 1, row 1")
    pics = pictures(app, ev, "strip")
    ev.equal((pics.get(2), pics.get(3)), ({(8, 8): "Red"}, {}),
             "the Sequence strip shows frame 2 with a Red square at its bottom-right and frame 3 empty")


def set_tempo(app, bpm, page="PageCompose"):
    """Compose › Tempo's slider near the value, then − or + until it shows it."""
    from checks_compose import slider_point
    x, y = slider_point(app, bpm, "BpmSlider")
    app.drag({"name": "unity-dragger", "within": {"name": "BpmSlider"}}, {"x": x, "y": y}, frames=20, holdFrames=2)
    app.wait(frames=3)
    for _ in range(40):
        shown = int(float(tempo(app, page)))
        if shown == bpm:
            break
        app.click(name="BpmMinus" if shown > bpm else "BpmPlus", within={"name": page})
        app.wait(frames=2)
    return tempo(app, page)


@check("compose-265")
def compose_265(app, midi, ev):
    keys(app, "k", "k", "k")
    ev.note("tempo set to %s" % set_tempo(app, 150))
    for _ in range(3):
        canvas_step(app)
    keys(app, "x", "x", ",", "c", ".")
    ev.note("loop box before saving: %s" % app.text("LoopRange"))
    path, said_now = save(app, "Settings.mid")
    ev.note("Save said: %r" % said_now)
    fresh(app)
    load(app, path=path)
    ev.equal(tempo(app), "150", "Compose › Tempo shows 150")
    ev.equal(canvas(app), "3", "Compose › Canvas shows “3”")
    ev.equal(app.text("LoopRange"), "Loop 2 – 3 of 4", "the box beside All frames reads “Loop 2 – 3 of 4”")


@check("compose-266")
def compose_266(app, midi, ev):
    load(app, "Pattern.mid")
    path, said_now = save(app, "Pattern-again.mid")
    ev.note("Save said: %r" % said_now)
    fresh(app)
    load(app, path=path)
    ev.equal((frame_readout(app), tempo(app), canvas(app), app.text("LoopRange")), ("1 / 8", "90", "5", "Loop 2 – 4 of 8"),
             "the Frame readout shows “1 / 8”, Compose › Tempo 90, Compose › Canvas “5”, the loop box “Loop 2 – 4 of 8”")
    ev.equal(walk(app, 8), PATTERN_COUNTS, "stepping with C, each frame's Emitters, Events and Notes readouts match Pattern.mid's")
    ev.equal(sound_set(app), "3 / 101", "the Sound page's Set readout matches Pattern.mid's (3 / 101)")


@check("compose-267")
def compose_267(app, midi, ev):
    load(app, "showreel.mid")
    frames = [1, 100, 206, 413]
    before = {}
    for n in frames:
        goto_frame(app, n)
        before[n] = pictures(app, ev, "before-%d" % n).get(n)
    path, said_now = save(app, "showreel-2.mid")
    ev.note("Save said: %r" % said_now)
    fresh(app)
    load(app, path=path)
    ev.equal((frame_readout(app), tempo(app)), ("1 / 413", "400"), "the Frame readout shows “1 / 413” and Compose › Tempo 400")
    after_ = {}
    for n in frames:
        goto_frame(app, n)
        after_[n] = pictures(app, ev, "after-%d" % n).get(n)
    ev.note("pictures of showreel.mid: %r" % {n: len(v or {}) for n, v in before.items()})
    ev.equal(after_, before, "each frame's picture in the Sequence strip matches showreel.mid's (frames 1, 100, 206 and 413)")


@check("compose-268")
def compose_268(app, midi, ev):
    app.click_cell(1, 1)
    save(app, "Undo.mid")
    keys(app, "cmd+z")
    ev.equal(placed(app), {}, "column 1, row 1 is empty")
    ev.equal(said(app, "Undo: drawing"), "Undo: drawing", "the message line shows “Undo: drawing”")


@check("compose-269")
def compose_269(app, midi, ev):
    app.click_cell(1, 1)
    app.wait(seconds=0.3)
    before = history(app)
    load(app, button="Save", answer=None)
    asked = app.dialogs()
    ev.note("dialogs asked: %r" % asked)
    no_new(app, ev, before, "the message line shows no new message")
    ev.equal(placed(app), {(1, 1): "Blue"}, "the grid still shows the Blue emitter at column 1, row 1")


@check("compose-270")
def compose_270(app, midi, ev):
    ports(app, sender=False)
    app.click_cell(1, 1)
    keys(app, "k")
    calm(app, 0.6)
    before = history(app)
    m = midi.mark()
    load(app, answer=None)
    app.wait(seconds=1.0)
    ev.note("dialogs asked: %r" % app.dialogs())
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout still shows “2 / 2”")
    no_new(app, ev, before)
    ev.equal(midi.texts(m), [], "nothing arrives at the monitor")


@check("compose-271")
def compose_271(app, midi, ev):
    app.wait(seconds=0.3)
    before = history(app)
    load(app, button="Append", answer=None)
    ev.note("dialogs asked: %r" % app.dialogs())
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout still shows “1 / 1”")
    no_new(app, ev, before)


@check("compose-272")
def compose_272(app, midi, ev):
    app.dialogs([None], clear=True)
    app.hold("shift")
    app.wait(frames=3)
    app.click(name="Load")
    app.wait(frames=10)
    app.hold()
    app.wait(seconds=0.5)
    asked = app.dialogs(clear=True)
    ev.equal(asked, [], "no dialog opened")


@check("compose-273")
def compose_273(app, midi, ev):
    keys(app, "k")
    loop_on(app)
    app.click(name="FrameStart")    # plan correction: from the last frame with Loop on, playback stops at its first beat
    app.wait(frames=3)
    keys(app, "space")
    app.wait(seconds=1.0)
    ev.note("playback a second after Space: %s" % playing(app))
    got = locked(app, ["Load", "Append", "Save"])
    ev.expect(all(got.values()), "Load…, Append… and Save… in Compose's row are locked", repr(got))


@check("compose-274")
def compose_274(app, midi, ev):
    keys(app, "k")
    loop_on(app)
    app.click(name="FrameStart")    # plan correction: from the last frame with Loop on, playback stops at its first beat
    app.wait(frames=3)
    keys(app, "space")
    app.wait(seconds=1.0)
    keys(app, "space")
    app.wait(seconds=0.5)
    ev.note("playback after the second Space: %s" % playing(app))
    got = locked(app, ["Load", "Append", "Save"])
    ev.expect(all(got.values()), "Load…, Append… and Save… in Compose's row are locked", repr(got))


@check("compose-275")
def compose_275(app, midi, ev):
    ev.equal(tooltip(app, name="Append"), ["Add a .mid file's frames at the end"],
             "a tooltip reads “Add a .mid file's frames at the end”, with no key")


@check("compose-276")
def compose_276(app, midi, ev):
    setup_settings(app)
    app.seg("LoadSendsSeg", "Off")
    app.restart()
    setup_settings(app)
    ev.equal(app.seg_value("LoadSendsSeg"), "Off", "Setup › Settings › App › Load sends has Off lit")


@check("compose-277")
def compose_277(app, midi, ev):
    setup_settings(app)
    app.seg("LoadSendsSeg", "Off")
    ev.equal(said(app, "Loading a file doesn't send its sound settings"), "Loading a file doesn't send its sound settings",
             "the message line shows “Loading a file doesn't send its sound settings”")
