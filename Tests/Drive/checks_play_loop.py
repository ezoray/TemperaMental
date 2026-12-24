"""Play's checks, part two (draft Docs/test-plan/drafts/play.json): the loop and the loop range, Mute and Hold. The
helpers are in checks_play.py.

As there, the frame playback starts on is already on the Tempera, so nothing arrives for it at Play: the frames played
are read from the Frame readout, the frames sent from the monitor (test frame k arrives as CC 11 = 8(k-1)).
"""

import time

from common import colour_at, emitters, out_monitor, test_frames, frame_cc, cell_number, wait_readout
from drive import MONITOR, MONITOR2, now_ns, DriveError
from plan import check
from checks_play import (BEAT_MS, AMBER, arrivals, wait_arrivals, order, gaps_ms, join, watched, frame_numbers,
                         press_watch, frame_readout, tooltip, setup_log, history, go_to_frame, loop_on,
                         wait_play_frame, range_box, load_pattern)


# ---- helpers ----

def play_frames(app, midi, beats, key=None):
    """► Play (or a key) and let it run some beats: (frames the Frame readout showed, frames that arrived)."""
    m = midi.mark()
    r = press_watch(app, beats * BEAT_MS / 1000 + 0.25, key=key, name="PlayPause")
    return frame_numbers(r["ReadoutValue0"]), order(arrivals(midi, m))


def direction(app, option):
    if app.current_page() != "Play":
        app.page("Play")
    app.seg("DirectionSeg", option)


def finished(app, timeout=3.0):
    """Waits for playback to end by itself; whether the log says “Playback Finished” and ► Play is back."""
    until = time.time() + timeout
    while time.time() < until:
        if "Playback Finished" in history(app) and app.text("PlayPause") == "► Play":
            return True
        time.sleep(0.05)
    return False


def make_range(app, start, end):
    """Loop start on one frame, Loop end on another (frame bar)."""
    go_to_frame(app, start)
    app.click(name="LoopStart")
    app.wait(frames=2)
    go_to_frame(app, end)
    app.click(name="LoopEnd")
    app.wait(frames=2)


def wait_arrival_of(midi, mark, n, after=0, timeout=6.0):
    """Waits for test frame n to arrive as the (after+1)th arrival or later; returns the arrivals so far."""
    until = time.time() + timeout
    while time.time() < until:
        got = arrivals(midi, mark)
        if n in order(got)[after:]:
            return got
        time.sleep(0.005)
    return arrivals(midi, mark)


def struck(app, name):
    """Whether a Mute circle is struck through: its line shown, the circle dimmed."""
    circle = app.one(name=name)
    line = app.find(cls="mute-strike", within={"name": name})
    return bool(line) and "emitter--muted" in circle["cls"].split()


def mute_state(app):
    return {c: struck(app, "Mute" + c) for c in ("Blue", "Red", "Yellow", "Green")}


def draw(app, colour, column, row):
    if app.current_page() != "Compose":
        app.page("Compose")
    app.click(name="Draw" + colour)
    app.wait(frames=2)
    app.click_cell(column, row)


def calm(app, midi, seconds=0.4):
    """Lets what's queued go out; a mark after it."""
    app.wait(seconds=seconds)
    return midi.mark()


def add_monitor2(app, midi):
    """Another output: TM Monitor 2, once the app lists it."""
    midi.output(MONITOR2)
    until = time.time() + 4
    while time.time() < until:
        if MONITOR2 in (app.one(name="OutDevice").get("choices") or []):
            return
        app.wait(seconds=0.2)
    raise DriveError("the Out menu never listed " + MONITOR2)


def notes(midi, mark, port=MONITOR):
    return [m.text for m in midi.since(mark, port) if (m.bytes[0] & 0xE0) == 0x80]


# ======================================================================================================================
# Play › loop
# ======================================================================================================================

@check("play-84")
def play_84(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("LoopSeg", "On")
    seen = {}
    for page, where in (("Play", "Playback"), ("Compose", "Audition"), ("Record", "Recording")):
        app.page(page)
        on = app.one(text="On", within={"name": "LoopSeg"})
        seen[where] = (app.seg_value("LoopSeg"), on["bg"])
    ev.equal(seen, {w: ("On", AMBER) for w in ("Playback", "Audition", "Recording")},
             "Loop › On is lit amber here, in Compose › Audition and in Record › Recording")


@check("play-85")
def play_85(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.key("n")
    app.wait(frames=3)
    first = app.seg_value("LoopSeg")
    app.key("n")
    app.wait(frames=3)
    ev.equal((first, app.seg_value("LoopSeg")), ("On", "Off"), "Loop shows Off again (it was On after the first press)")


@check("play-86")
def play_86(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.click(name="FrameNext")
    app.wait(frames=3)
    loop_on(app)
    shown, got = play_frames(app, midi, 7)
    ev.equal(shown[:7], [2, 3, 4, 2, 3, 4, 2], "Frames play 2, 3, 4, 2, 3, 4, 2: frame 1 never plays (the Frame readout)")
    ev.equal(got[:6], [3, 4, 2, 3, 4, 2], "(at the monitor 3, 4, 2, 3, 4, 2: frame 2 is already on the Tempera)")


@check("play-87")
def play_87(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    shown, got = play_frames(app, midi, 6)
    ev.equal(shown[:6], [1, 2, 3, 4, 1, 2], "Frames play 1, 2, 3, 4, 1, 2 (the Frame readout)")
    ev.equal(got[:5], [2, 3, 4, 1, 2], "(at the monitor 2, 3, 4, 1, 2: frame 1 is already on the Tempera)")


@check("play-88")
def play_88(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.click(name="FrameEnd")
    app.wait(frames=3)
    loop_on(app)
    shown, got = play_frames(app, midi, 3)
    ev.equal(shown, [4], "Frame 4 plays for a beat")
    ev.expect(finished(app), "then playback stops: “Playback Finished”", history(app)[-4:])
    ev.note("arrived: %r" % got)


@check("play-89")
def play_89(app, midi, ev):
    out_monitor(app)
    app.click_cell(1, 1)
    loop_on(app)
    t0 = time.time()
    shown, got = play_frames(app, midi, 3)
    ev.expect(finished(app), "Playback stops after one beat with “Playback Finished”", history(app)[-4:])
    ev.note("Frame readout: %r; arrived %r" % (shown, got))


@check("play-90")
def play_90(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrival_of(midi, m, 2, timeout=3)
    app.seg("LoopSeg", "Off")
    w = watched(app, 3 * BEAT_MS / 1000 + 0.3, "ReadoutValue0")
    ev.equal(order(arrivals(midi, m)), [2, 3, 4], "Frames 3 and 4 play (at the monitor, after frame 2)")
    ev.expect(finished(app), "then playback stops with “Playback Finished”", history(app)[-4:])
    ev.note("Frame readout after Loop Off: %r" % w["ReadoutValue0"])


@check("play-91")
def play_91(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.page("Play")
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrival_of(midi, m, 2, timeout=3)
    app.key("n")
    app.wait(seconds=4 * BEAT_MS / 1000 + 0.2)
    got = order(arrivals(midi, m))
    ev.equal(got[:5], [2, 3, 4, 1, 2], "After frame 4, frame 1 plays and playback carries on")
    ev.equal(app.text("PlayPause"), "Pause", "(still playing: the button reads Pause)")


@check("play-92")
def play_92(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.click(text="Reverse", within={"name": "DirectionSeg"}, watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("DirectionSeg"), "Reverse", "Reverse is lit")
    ev.expect("Playing backwards" in r["watched"]["Message"], "the message line says “Playing backwards”",
              r["watched"]["Message"])


@check("play-93")
def play_93(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.click(text="Ping-pong", within={"name": "DirectionSeg"}, watch=["Message"], watchFrames=10)
    app.wait(frames=3)
    ev.equal(app.seg_value("DirectionSeg"), "Ping-pong", "Ping-pong is lit")
    ev.expect(app.status() == "Ping-pong: forwards, then back",
              "the message line says “Ping-pong: forwards, then back”",
              "it showed %r, and now %r" % (r["watched"]["Message"], app.status()))
    ev.note("messages logged: %r" % history(app)[-3:])


@check("play-94")
def play_94(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("DirectionSeg", "Reverse")
    r = app.click(text="Forward", within={"name": "DirectionSeg"}, watch=["Message"], watchFrames=10)
    app.wait(frames=3)
    ev.equal(app.seg_value("DirectionSeg"), "Forward", "Forward is lit")
    ev.expect(app.status() == "Playing forwards", "the message line says “Playing forwards”",
              "it showed %r, and now %r" % (r["watched"]["Message"], app.status()))
    ev.note("messages logged: %r" % history(app)[-3:])


@check("play-95")
def play_95(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    lit_seq = []
    for _ in range(3):
        app.key("m")
        app.wait(frames=3)
        lit_seq.append(app.seg_value("DirectionSeg"))
    ev.equal(lit_seq, ["Reverse", "Ping-pong", "Forward"], "It lights Reverse, then Ping-pong, then Forward")


@check("play-96")
def play_96(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.click(name="FrameEnd")
    app.wait(frames=3)
    direction(app, "Reverse")
    shown, got = play_frames(app, midi, 5)
    ev.equal(shown[:4], [4, 3, 2, 1], "Frames play 4, 3, 2, 1 (the Frame readout)")
    ev.equal(got, [3, 2, 1], "(at the monitor 3, 2, 1: frame 4 is already on the Tempera)")
    ev.expect(finished(app), "then “Playback Finished”", history(app)[-4:])


@check("play-97")
def play_97(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 3)
    direction(app, "Reverse")
    app.seg("LoopSeg", "On")
    shown, got = play_frames(app, midi, 7)
    ev.equal(shown[:7], [3, 2, 1, 3, 2, 1, 3], "Frames play 3, 2, 1, 3, 2, 1, 3 (the Frame readout)")
    ev.equal(got[:6], [2, 1, 3, 2, 1, 3], "(at the monitor 2, 1, 3, 2, 1, 3: frame 3 is already on the Tempera)")


@check("play-98")
def play_98(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    direction(app, "Reverse")
    app.seg("LoopSeg", "On")
    shown, got = play_frames(app, midi, 3)
    ev.equal(shown, [1], "Frame 1 plays for one beat")
    ev.expect(finished(app), "then “Playback Finished”", history(app)[-4:])


@check("play-99")
def play_99(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    direction(app, "Ping-pong")
    app.seg("LoopSeg", "On")
    shown, got = play_frames(app, midi, 9)
    ev.equal(shown[:9], [1, 2, 3, 4, 3, 2, 1, 2, 3], "Frames play 1, 2, 3, 4, 3, 2, 1, 2, 3 (the Frame readout)")
    ev.equal(got[:8], [2, 3, 4, 3, 2, 1, 2, 3], "(at the monitor 2, 3, 4, 3, 2, 1, 2, 3: frame 1 is already on the "
                                                "Tempera)")


@check("play-100")
def play_100(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    direction(app, "Ping-pong")
    ev.note("Loop: %s" % app.seg_value("LoopSeg"))
    shown, got = play_frames(app, midi, 8)
    ev.equal(shown[:5], [2, 3, 4, 3, 2], "Frames play 2, 3, 4, 3, 2 (the Frame readout)")
    ev.equal(got, [3, 4, 3, 2], "(at the monitor 3, 4, 3, 2: frame 2 is already on the Tempera)")
    ev.expect(finished(app), "then “Playback Finished”", history(app)[-4:])
    ev.equal(frame_readout(app), "2 / 4", "with frame 2 showing")


@check("play-101")
def play_101(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    direction(app, "Ping-pong")
    app.seg("LoopSeg", "On")
    shown, got = play_frames(app, midi, 8)
    ev.equal(shown[:8], [2, 3, 4, 3, 2, 3, 4, 3], "Frames play 2, 3, 4, 3, 2, 3, 4, 3: frame 1 never plays (the Frame "
                                                 "readout)")
    ev.equal(got[:7], [3, 4, 3, 2, 3, 4, 3], "(at the monitor 3, 4, 3, 2, 3, 4, 3: frame 2 is already on the Tempera)")


@check("play-102")
def play_102(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    direction(app, "Ping-pong")
    app.seg("LoopSeg", "On")
    m = midi.mark()
    app.click(name="PlayPause")
    got = wait_arrival_of(midi, m, 3, after=2, timeout=4)
    app.click(name="Stop")
    app.wait(frames=5)
    ev.note("arrived before Stop: %r; Frame readout after Stop %s" % (order(got), frame_readout(app)))
    m2 = midi.mark()
    shown = frame_numbers(press_watch(app, 1.2 * BEAT_MS / 1000, name="PlayPause")["ReadoutValue0"])
    ev.equal(shown[:2], [2, 3], "Frame 2 plays, then frame 3 (forwards)")
    ev.equal(order(arrivals(midi, m2))[:1], [3], "(frame 3 arrives at the monitor)")


@check("play-103")
def play_103(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrival_of(midi, m, 2, timeout=3)
    before = len(history(app))
    app.seg("DirectionSeg", "Ping-pong")
    t = now_ns()
    app.wait(seconds=3 * BEAT_MS / 1000 + 0.2)
    after = [k for k, at in arrivals(midi, m) if at > t]
    ev.equal(after[:3], [3, 4, 3], "Frame 3 arrives next, then 4, then 3 (it turns at the end, not at once)")
    ev.note("messages logged by the press: %r" % history(app)[before:])


@check("play-104")
def play_104(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrival_of(midi, m, 3, timeout=3)
    app.key("m")
    t = now_ns()
    app.wait(seconds=2 * BEAT_MS / 1000 + 0.2)
    after = [k for k, at in arrivals(midi, m) if at > t]
    ev.equal(after[:2], [2, 1], "Frame 2 arrives next, then frame 1")


@check("play-105")
def play_105(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    r = app.click(name="LoopStart", watch=["Message"], watchFrames=10)
    ev.equal(range_box(app), "Loop 2 – 4 of 4", "The frame bar's range box reads “Loop 2 – 4 of 4”")
    ev.expect("Loop range 2 to 4" in r["watched"]["Message"], "The message line says “Loop range 2 to 4”",
              r["watched"]["Message"])


@check("play-106")
def play_106(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 3)
    r = app.click(name="LoopEnd", watch=["Message"], watchFrames=10)
    ev.equal(range_box(app), "Loop 1 – 3 of 4", "The range box reads “Loop 1 – 3 of 4”")
    ev.expect("Loop range 1 to 3" in r["watched"]["Message"], "the message line says “Loop range 1 to 3”",
              r["watched"]["Message"])


@check("play-107")
def play_107(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    make_range(app, 2, 3)
    ev.equal(range_box(app), "Loop 2 – 3 of 4", "The range box reads “Loop 2 – 3 of 4”")


@check("play-108")
def play_108(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 3)
    app.click(name="LoopStart")
    app.wait(frames=2)
    ev.note("after Loop start on 3: %r" % range_box(app))
    go_to_frame(app, 2)
    app.click(name="LoopEnd")
    app.wait(frames=2)
    ev.equal(range_box(app), "Loop 1 – 2 of 4", "The range box reads “Loop 1 – 2 of 4”")


@check("play-109")
def play_109(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    app.click(name="LoopEnd")
    app.wait(frames=2)
    ev.note("after Loop end on 2: %r" % range_box(app))
    go_to_frame(app, 3)
    app.click(name="LoopStart")
    app.wait(frames=2)
    ev.equal(range_box(app), "Loop 3 – 4 of 4", "The range box reads “Loop 3 – 4 of 4”")


@check("play-110")
def play_110(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    app.click(name="LoopStart")
    app.wait(frames=2)
    r = app.click(name="AllFrames", watch=["Message"], watchFrames=10)
    ev.equal(range_box(app), "Loop all frames", "The range box reads “Loop all frames”")
    ev.expect("Loop range: all frames" in r["watched"]["Message"], "the message line says “Loop range: all frames”",
              r["watched"]["Message"])


@check("play-111")
def play_111(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    app.key(",")
    app.wait(frames=3)
    ev.equal(range_box(app), "Loop 2 – 4 of 4", "The range box reads “Loop 2 – 4 of 4”")


@check("play-112")
def play_112(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 3)
    app.key(".")
    app.wait(frames=3)
    ev.equal(range_box(app), "Loop 1 – 3 of 4", "The range box reads “Loop 1 – 3 of 4”")


@check("play-113")
def play_113(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    app.click(name="LoopStart")
    app.wait(frames=2)
    app.key("/")
    app.wait(frames=3)
    ev.equal(range_box(app), "Loop all frames", "The range box reads “Loop all frames”")


@check("play-114")
def play_114(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    make_range(app, 2, 3)
    loop_on(app)
    go_to_frame(app, 2)
    shown, got = play_frames(app, midi, 6)
    ev.equal(shown[:6], [2, 3, 2, 3, 2, 3], "Frames play 2, 3, 2, 3, 2, 3 (the Frame readout)")
    ev.equal(got[:5], [3, 2, 3, 2, 3], "(at the monitor 3, 2, 3, 2, 3: frame 2 is already on the Tempera)")


@check("play-115")
def play_115(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    make_range(app, 2, 3)
    app.click(name="FrameStart")
    app.wait(frames=3)
    app.page("Play")
    ev.note("Loop: %s" % app.seg_value("LoopSeg"))
    shown, got = play_frames(app, midi, 6)
    ev.equal(shown[:4], [1, 2, 3, 4], "Frames play 1, 2, 3, 4 (the Frame readout)")
    ev.equal(got, [2, 3, 4], "(at the monitor 2, 3, 4: frame 1 is already on the Tempera)")
    ev.expect(finished(app), "then “Playback Finished”", history(app)[-4:])


@check("play-116")
def play_116(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    make_range(app, 2, 3)
    loop_on(app)
    go_to_frame(app, 1)
    shown, got = play_frames(app, midi, 6)
    ev.equal(shown[:6], [1, 2, 3, 2, 3, 2], "Frames play 1, 2, 3, 2, 3, 2 (the Frame readout)")
    ev.equal(got[:5], [2, 3, 2, 3, 2], "(at the monitor 2, 3, 2, 3, 2: frame 1 is already on the Tempera)")


@check("play-117")
def play_117(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    make_range(app, 2, 3)
    loop_on(app)
    go_to_frame(app, 4)
    shown, got = play_frames(app, midi, 5)
    ev.equal(shown[:5], [4, 2, 3, 2, 3], "Frames play 4, 2, 3, 2, 3 (the Frame readout)")
    ev.equal(got[:4], [2, 3, 2, 3], "(at the monitor 2, 3, 2, 3: frame 4 is already on the Tempera)")


@check("play-118")
def play_118(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    make_range(app, 2, 3)
    direction(app, "Reverse")
    app.seg("LoopSeg", "On")
    go_to_frame(app, 3)
    shown, got = play_frames(app, midi, 5)
    ev.equal(shown[:5], [3, 2, 3, 2, 3], "Frames play 3, 2, 3, 2, 3 (the Frame readout)")
    ev.equal(got[:4], [2, 3, 2, 3], "(at the monitor 2, 3, 2, 3: frame 3 is already on the Tempera)")


@check("play-119")
def play_119(app, midi, ev):
    out_monitor(app)
    test_frames(app, 5)
    make_range(app, 2, 4)
    direction(app, "Ping-pong")
    app.seg("LoopSeg", "On")
    go_to_frame(app, 2)
    shown, got = play_frames(app, midi, 7)
    ev.equal(shown[:7], [2, 3, 4, 3, 2, 3, 4], "Frames play 2, 3, 4, 3, 2, 3, 4: frames 1 and 5 never play (the Frame "
                                               "readout)")
    ev.equal(got[:6], [3, 4, 3, 2, 3, 4], "(at the monitor 3, 4, 3, 2, 3, 4: frame 2 is already on the Tempera)")


@check("play-120")
def play_120(app, midi, ev):
    out_monitor(app)
    test_frames(app, 5)
    make_range(app, 2, 3)
    direction(app, "Ping-pong")
    app.seg("LoopSeg", "On")
    go_to_frame(app, 4)
    shown, got = play_frames(app, midi, 8)
    ev.note("frames played: %r; arrived %r" % (shown[:8], got))
    reached = 2 in shown[:8] and 3 in shown[:8]
    tail = shown[3:8]
    ev.expect(reached and tail and all(k in (2, 3) for k in tail),
              "Playback reaches the range (frames 2 and 3) and then turns between them",
              "the Frame readout showed %r" % shown[:8])


@check("play-121")
def play_121(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 3)
    app.click(name="LoopStart")
    app.wait(frames=2)
    app.click(name="LoopEnd")
    app.wait(frames=2)
    ev.equal(range_box(app), "Loop 3 – 3 of 4", "(the range box reads “Loop 3 – 3 of 4”)")
    loop_on(app)
    go_to_frame(app, 1)
    shown, got = play_frames(app, midi, 5)
    ev.equal(shown[:3], [1, 2, 3], "Frames play 1, 2, 3 (the Frame readout)")
    ev.equal(got, [2, 3], "(at the monitor 2, 3: frame 1 is already on the Tempera)")
    ev.expect(finished(app), "then “Playback Finished”", history(app)[-4:])


@check("play-122")
def play_122(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrival_of(midi, m, 3, timeout=3)
    t = now_ns()
    app.key(",")
    w = watched(app, 3 * BEAT_MS / 1000 + 0.2, "ReadoutValue0")
    after = [k for k, at in arrivals(midi, m) if at > t]
    ev.equal(range_box(app), "Loop 3 – 4 of 4", "The range box reads “Loop 3 – 4 of 4”")
    ev.equal(after[:3], [4, 3, 4], "and playback goes 3, 4, 3, 4 (at the monitor, after frame 3: 4, 3, 4)")
    ev.note("Frame readout after the comma: %r" % w["ReadoutValue0"])


def range_after(app, at, button):
    out_monitor(app)
    test_frames(app, 4)
    make_range(app, 2, 3)
    go_to_frame(app, at)
    app.page("Compose")
    app.click(name=button)
    app.wait(frames=5)
    return range_box(app)


@check("play-123")
def play_123(app, midi, ev):
    ev.equal(range_after(app, 1, "New"), "Loop 3 – 4 of 5", "The range box reads “Loop 3 – 4 of 5”")


@check("play-124")
def play_124(app, midi, ev):
    ev.equal(range_after(app, 2, "New"), "Loop 2 – 4 of 5", "The range box reads “Loop 2 – 4 of 5”")


@check("play-125")
def play_125(app, midi, ev):
    ev.equal(range_after(app, 3, "New"), "Loop 2 – 3 of 5", "The range box reads “Loop 2 – 3 of 5”")


@check("play-126")
def play_126(app, midi, ev):
    ev.equal(range_after(app, 1, "Delete"), "Loop 1 – 2 of 3", "The range box reads “Loop 1 – 2 of 3”")


@check("play-127")
def play_127(app, midi, ev):
    ev.equal(range_after(app, 3, "Delete"), "Loop 2 – 2 of 3", "The range box reads “Loop 2 – 2 of 3”")


@check("play-128")
def play_128(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 2)
    app.click(name="LoopStart")
    app.wait(frames=2)
    app.click(name="LoopEnd")
    app.wait(frames=2)
    ev.note("range before: %r" % range_box(app))
    app.page("Compose")
    app.click(name="Delete")
    app.wait(frames=5)
    ev.equal(range_box(app), "Loop all frames", "The range box reads “Loop all frames”")


@check("play-129")
def play_129(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    make_range(app, 2, 3)
    app.page("Compose")
    app.click(name="DeleteAll")
    app.wait(frames=5)
    ev.note("Frame readout: %s" % frame_readout(app))
    ev.equal(range_box(app), "Loop all frames", "The range box reads “Loop all frames”")


@check("play-130")
def play_130(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.page("Play")
    app.seg("LoopSeg", "On")
    app.seg("DirectionSeg", "Reverse")
    make_range(app, 2, 3)
    ev.note("before quitting: Loop %s, Direction %s, %r" % (app.seg_value("LoopSeg"), app.seg_value("DirectionSeg"),
                                                             range_box(app)))
    app.restart()
    app.page("Play")
    ev.equal((app.seg_value("LoopSeg"), app.seg_value("DirectionSeg"), range_box(app)),
             ("Off", "Forward", "Loop all frames"), "Loop shows Off, Direction Forward, and the range box “Loop all "
                                                     "frames”")


@check("play-131")
def play_131(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    got = [tooltip(app, name="LoopSeg")]
    app.move(name="FrameSlider")
    app.wait(seconds=0.3)
    got.append(tooltip(app, name="DirectionSeg"))
    ev.equal(got, ["Loop   ·   N", "Next direction   ·   M"], "The tooltips read “Loop   ·   N” and “Next direction   ·   M”")


@check("play-132")
def play_132(app, midi, ev):
    out_monitor(app)
    got = []
    for name in ("LoopStart", "LoopEnd", "AllFrames"):
        got.append(tooltip(app, name=name))
        app.move(name="TabCompose")
        app.wait(seconds=0.3)
    ev.equal(got, ["Loop starts at this frame   ·   ,", "Loop ends at this frame   ·   .", "Loop all frames   ·   /"],
             "They read “Loop starts at this frame   ·   ,”, “Loop ends at this frame   ·   .” and “Loop all frames   ·   /”")


@check("play-133")
def play_133(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.page("Play")
    app.seg("LoopSeg", "On")
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrival_of(midi, m, 3, timeout=3)
    app.seg("DirectionSeg", "Reverse")
    app.click(name="Stop")
    app.wait(frames=5)
    ev.equal(frame_readout(app), "1 / 4", "The Frame readout shows 1 / 4, where playback started, not 3 / 4, where the "
                                          "direction changed")


# ======================================================================================================================
# Play › mute
# ======================================================================================================================

@check("play-134")
def play_134(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.click(name="MuteBlue")
    app.wait(frames=3)
    blue = app.one(name="MuteBlue")
    ev.equal(mute_state(app), {"Blue": True, "Red": False, "Yellow": False, "Green": False},
             "The blue circle has a line through it; the others don't")
    others = [app.one(name="Mute" + c)["opacity"] for c in ("Red", "Yellow", "Green")]
    ev.expect(blue["opacity"] < 1 and all(o == 1 for o in others), "the blue circle is dimmed; the others aren't",
              "opacity: blue %s, others %r" % (blue["opacity"], others))


@check("play-135")
def play_135(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.click(name="MuteBlue", watch=["Message"], watchFrames=10)
    ev.expect("Blue muted" in r["watched"]["Message"], "The message line says “Blue muted”", r["watched"]["Message"])


@check("play-136")
def play_136(app, midi, ev):
    out_monitor(app)
    app.click_cell(1, 1)
    app.click_cell(2, 1)
    app.page("Play")
    m = calm(app, midi)
    app.click(name="MuteBlue")
    app.wait(seconds=0.5)
    ev.equal(midi.texts(m), ["CC 10 = 0 ch1", "CC 12 = 0 ch1", "CC 12 = 8 ch1"],
             "The monitor gets CC 10 = 0, CC 12 = 0, CC 12 = 8 on channel 1, and nothing else")


@check("play-138")
def play_138(app, midi, ev):
    out_monitor(app)
    app.click_cell(1, 1)
    app.page("Play")
    app.click(name="MuteBlue")
    m = calm(app, midi)
    r = app.click(name="MuteBlue", watch=["Message"], watchFrames=10)
    app.wait(seconds=0.4)
    ev.equal(midi.texts(m), ["CC 10 = 0 ch1", "CC 11 = 0 ch1"],
             "After the second click the monitor gets CC 10 = 0, CC 11 = 0 on channel 1")
    ev.expect("Blue unmuted" in r["watched"]["Message"], "The message line says “Blue unmuted”", r["watched"]["Message"])
    ev.equal(struck(app, "MuteBlue"), False, "the circle is no longer struck through")


@check("play-139")
def play_139(app, midi, ev):
    out_monitor(app)
    app.click_cell(1, 1)
    m = calm(app, midi)
    app.key("option+1")
    app.wait(seconds=0.5)
    texts = midi.texts(m)
    app.page("Play")
    ev.equal(struck(app, "MuteBlue"), True, "Mute's blue circle is struck through")
    ev.equal(texts, ["CC 10 = 0 ch1", "CC 12 = 0 ch1"], "the monitor gets CC 10 = 0, CC 12 = 0")


@check("play-140")
def play_140(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    for k in ("2", "3", "4"):
        app.key("option+" + k)
        app.wait(frames=3)
    ev.equal(mute_state(app), {"Blue": False, "Red": True, "Yellow": True, "Green": True},
             "The red, yellow and green circles are struck through; the blue one isn't")
    log = setup_log(app)
    want = ["Red muted", "Yellow muted", "Green muted"]
    ev.expect(all(w in log for w in want), "Setup › Log lists “Red muted”, “Yellow muted”, “Green muted”", log[-6:])


@check("play-141")
def play_141(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.click(name="FrameNext")
    app.wait(frames=3)
    draw(app, "Red", 8, 8)
    app.click(name="FrameStart")
    app.wait(frames=3)
    app.page("Play")
    app.click(name="MuteBlue")
    app.seg("LoopSeg", "On")
    m = calm(app, midi)
    r = press_watch(app, 4 * BEAT_MS / 1000 + 0.1, name="PlayPause")
    t0 = r["_t"][0]
    msgs = [(x.text, x.t) for x in midi.since(m)]
    beat = BEAT_MS * 1e6
    at2 = [t for t, at in msgs if t0 + 0.5 * beat < at < t0 + 1.7 * beat]
    at3 = [t for t, at in msgs if t0 + 1.7 * beat < at < t0 + 2.7 * beat]
    ev.equal(at2, ["CC 10 = 1 ch1", "CC 11 = 63 ch1"], "As frame 2 starts the monitor gets only CC 10 = 1, CC 11 = 63 "
                                                       "(Red)")
    ev.equal(at3, ["CC 10 = 1 ch1", "CC 12 = 63 ch1"], "at frame 3 only CC 10 = 1, CC 12 = 63")
    blue = [t for t, _ in msgs if t.startswith("CC 11 =") and t != "CC 11 = 63 ch1"]
    ev.equal(blue, [], "No Blue CC 11 arrives")
    ev.equal(frame_numbers(r["ReadoutValue0"])[:4], [1, 2, 3, 4], "though the Frame readout steps 1 to 4")


@check("play-142")
def play_142(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.page("Play")
    app.click(name="MuteBlue")
    app.seg("LoopSeg", "On")
    app.wait(seconds=0.3)
    app.click(name="PlayPause")
    wait_readout(app, "FRAME", "3 / 4", timeout=3)
    m = midi.mark()
    t0 = now_ns()
    app.click(name="MuteBlue")
    t1 = now_ns()
    app.wait(seconds=0.3)
    got = [(x.text, round((x.t - t0) / 1e6)) for x in midi.since(m)]
    ev.expect([t for t, _ in got[:2]] == ["CC 10 = 0 ch1", "CC 11 = 16 ch1"] and got[1][1] <= (t1 - t0) / 1e6 + 50,
              "The monitor gets CC 10 = 0, CC 11 = 16 straight away (frame 3's Blue)", repr(got))


@check("play-143")
def play_143(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.click(name="MuteBlue")
    app.page("Compose")
    m = calm(app, midi)
    app.click_cell(3, 1)
    app.wait(seconds=0.4)
    tint = app.one(name="Cell%d%d" % (2, 7))["tint"]
    ev.expect(tint.startswith("#0186ff") and int(tint[7:9], 16) < 0xff,
              "The grid shows the Blue emitter, faint", "its tint %s" % tint)
    ev.equal(app.readouts().get("EMITTERS"), "1", "the Emitters readout shows 1")
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")


@check("play-144")
def play_144(app, midi, ev):
    out_monitor(app)
    draw(app, "Red", 3, 1)
    app.page("Play")
    app.click(name="MuteBlue")
    app.page("Compose")
    app.click(name="DrawBlue")
    m = calm(app, midi)
    app.click_cell(3, 1)
    app.wait(seconds=0.4)
    ev.equal(midi.texts(m), ["CC 12 = 16 ch1"], "The monitor gets CC 12 = 16 on channel 1 and no CC 11")


@check("play-145")
def play_145(app, midi, ev):
    out_monitor(app)
    for i, colour in enumerate(("Blue", "Red", "Yellow", "Green")):
        draw(app, colour, i + 1, 1)
    m = calm(app, midi)
    for k in ("1", "2", "3", "4"):
        app.key("option+" + k)
        app.wait(frames=3)
    app.wait(seconds=0.4)
    removes = sorted(t for t in midi.texts(m) if t.startswith("CC 12"))
    ev.equal(removes, sorted("CC 12 = %d ch1" % cell_number(c, 1) for c in (1, 2, 3, 4)),
             "All four emitters are removed at the monitor (a CC 12 for each cell)")
    tints = [app.one(name="Cell%d%d" % (c - 1, 7))["tint"] for c in (1, 2, 3, 4)]
    want = ["#0186ff", "#ff0000", "#ffeb04", "#00ff00"]
    ev.expect(all(t.startswith(w) and int(t[7:9], 16) < 0xff for t, w in zip(tints, want)),
              "the grid still shows all four, faint", "tints %r" % tints)
    ev.note("everything that arrived: %r" % midi.texts(m))


@check("play-146")
def play_146(app, midi, ev):
    out_monitor(app)
    app.key("option+1")
    app.wait(frames=3)
    app.page("Play")
    ev.note("before quitting: %r" % mute_state(app))
    app.restart()
    app.page("Play")
    ev.equal(mute_state(app), {"Blue": False, "Red": False, "Yellow": False, "Green": False},
             "No circle in Play › Mute is struck through")


@check("play-147")
def play_147(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    got = [tooltip(app, name="MuteBlue")]
    app.move(name="FrameSlider")
    app.wait(seconds=0.3)
    got.append(tooltip(app, name="MuteGreen"))
    ev.equal(got, ["Mute Blue   ·   Option+1", "Mute Green   ·   Option+4"],
             "They read “Mute Blue   ·   Option+1” and “Mute Green   ·   Option+4”")


# ======================================================================================================================
# Play › hold
# ======================================================================================================================

@check("play-148")
def play_148(app, midi, ev):
    out_monitor(app)
    m = calm(app, midi)
    r = app.click(name="Hold", watch=["Message"], watchFrames=10)
    app.wait(seconds=0.3)
    ev.equal(midi.texts(m), ["Note On 60 (C4) v100 ch1"], "The monitor gets Note On 60 (C4) velocity 100 on channel 1")
    ev.expect("btn--on" in app.one(name="Hold")["cls"].split(), "Hold is lit amber", app.one(name="Hold")["cls"])
    ev.expect("Holding note C4" in r["watched"]["Message"], "the message line says “Holding note C4”",
              r["watched"]["Message"])


@check("play-149")
def play_149(app, midi, ev):
    out_monitor(app)
    app.click(name="Hold")
    m = calm(app, midi)
    r = app.click(name="Hold", watch=["Message"], watchFrames=10)
    app.wait(seconds=0.3)
    ev.equal(midi.texts(m), ["Note Off 60 (C4) ch1"], "After the second press the monitor gets Note Off 60 (C4) on "
                                                     "channel 1")
    ev.expect("btn--on" not in app.one(name="Hold")["cls"].split(), "Hold isn't lit", app.one(name="Hold")["bg"])
    ev.expect("Hold off" in r["watched"]["Message"], "the message line says “Hold off”", r["watched"]["Message"])


@check("play-150")
def play_150(app, midi, ev):
    out_monitor(app)
    app.click(name="Hold")
    app.wait(frames=3)
    clock = app.one(name="ClockStatus")
    sound = app.one(name="SoundStatus")
    ev.equal(sound.get("text"), "Hold", "The status line shows “Hold”")
    ev.expect(sound["rect"][0] > clock["rect"][0] + clock["rect"][2] - 1, "after the clock text",
              "clock text %r at %r; Hold at %r" % (clock.get("text"), clock["rect"], sound["rect"]))


@check("play-151")
def play_151(app, midi, ev):
    out_monitor(app)
    load_pattern(app)
    app.click(name="Hold")
    app.wait(frames=3)
    ev.equal(app.text("SoundStatus"), "Canvas 5 · Hold", "The status line shows “Canvas 5 · Hold”")


@check("play-152")
def play_152(app, midi, ev):
    out_monitor(app)
    app.click(name="Hold")
    app.page("Setup")
    app.seg("SetupSectionSeg", "Settings")
    m = calm(app, midi)
    app.click(name="ChannelPlus")
    app.wait(seconds=0.4)
    got = notes(midi, m)
    ev.equal(got, ["Note Off 60 (C4) ch1", "Note On 60 (C4) v100 ch2"],
             "The monitor gets Note Off 60 (C4) on channel 1, then Note On 60 (C4) velocity 100 on channel 2")


@check("play-153")
def play_153(app, midi, ev):
    out_monitor(app)
    app.click(name="Hold")
    app.page("Record")
    m = calm(app, midi)
    r = app.click(name="HoldNoteUp", watch=["Message"], watchFrames=10)
    app.wait(seconds=0.3)
    ev.equal(notes(midi, m), ["Note Off 60 (C4) ch1", "Note On 61 (C#4) v100 ch1"],
             "The monitor gets Note Off 60 (C4), then Note On 61 (C#4) velocity 100, on channel 1")
    ev.expect("Hold note C#4" in r["watched"]["Message"], "The message line says “Hold note C#4”",
              r["watched"]["Message"])


@check("play-154")
def play_154(app, midi, ev):
    out_monitor(app)
    add_monitor2(app, midi)
    app.click(name="Hold")
    m = calm(app, midi)
    app.choose("OutDevice", MONITOR2)
    app.wait(seconds=0.4)
    ev.equal(notes(midi, m), ["Note Off 60 (C4) ch1"], "The monitor gets Note Off 60 (C4) on channel 1")
    ev.note("everything at the monitor: %r; at %s: %r" % (midi.texts(m), MONITOR2, midi.texts(m, port=MONITOR2)))


@check("play-155")
def play_155(app, midi, ev):
    out_monitor(app)
    add_monitor2(app, midi)
    app.choose("OutDevice", MONITOR2)
    app.click(name="Hold")
    m = calm(app, midi)
    app.choose("OutDevice", MONITOR)
    app.wait(seconds=0.5)
    got = midi.texts(m)
    ev.equal(got[:2], ["CC 12 = 64 ch1", "Note On 60 (C4) v100 ch1"],
             "The monitor gets CC 12 = 64, then Note On 60 (C4) velocity 100 on channel 1 (with the current frame)")
    ev.note("everything at the monitor: %r" % got)


@check("play-156")
def play_156(app, midi, ev):
    out_monitor(app)
    app.click(name="Hold")
    m = calm(app, midi)
    ev.note("Cmd+Q is the system's menu, which the driver can't press: the driver's quit (Application.Quit, as Cmd+Q "
            "does) stands in for it")
    app.stop()
    time.sleep(0.5)
    ev.expect("Note Off 60 (C4) ch1" in midi.texts(m), "The monitor gets Note Off 60 (C4) on channel 1 as the app quits",
              midi.texts(m))


@check("play-157")
def play_157(app, midi, ev):
    out_monitor(app)
    app.click(name="Hold")
    app.wait(seconds=0.3)
    app.stop()
    m = midi.mark()
    app.restart()
    app.wait(seconds=0.8)
    ev.expect("btn--on" not in app.one(name="Hold")["cls"].split(), "Hold isn't lit", app.one(name="Hold")["bg"])
    ev.expect(not [t for t in midi.texts(m) if t.startswith("Note On")], "no Note On arrives at the monitor",
              midi.texts(m))


@check("play-158")
def play_158(app, midi, ev):
    out_monitor(app)
    app.click_cell(1, 1)
    app.click(name="New")
    app.wait(frames=2)
    app.click_cell(2, 1)
    app.click(name="Hold")
    app.page("Play")
    app.seg("LoopSeg", "On")
    m = calm(app, midi)
    app.click(name="PlayPause")
    app.wait(seconds=2 * BEAT_MS / 1000)
    app.click(name="Stop")
    app.wait(seconds=0.6)
    ev.equal([t for t in notes(midi, m) if t.startswith("Note Off 60")], [], "No Note Off 60 arrives at the monitor")
    ev.equal(app.one(name="Hold")["bg"], AMBER, "Hold stays lit")


@check("play-159")
def play_159(app, midi, ev):
    out_monitor(app)
    load_pattern(app)
    app.page("Record")
    for _ in range(4):
        app.click(name="HoldNoteUp")
        app.wait(frames=2)
    ev.note("Hold note: %s" % app.text("HoldNoteValue"))
    app.click(name="Hold")
    go_to_frame(app, 5)
    m = calm(app, midi)
    app.click(name="PlayPause")
    app.wait(seconds=1.6)
    got = [t for t in notes(midi, m) if " 64 " in t]
    # plan correction: the sequencer doesn't double a note that's held live, Hold included (MidiRecorder.TrackNote →
    # FrameSequenceManager.SetLiveNotes; the NoteOn case skips a live note), so frame 5's Note On 64 isn't sent either
    ev.note("(plan correction) a frame's Note On of the note Hold holds isn't sent: the sequencer never doubles a live note")
    ev.expect(not [t for t in got if t.startswith("Note On 64")], "No second Note On 64 (E4) at frame 5's start (Hold "
              "already holds it)", got)
    ev.expect(not [t for t in got if t.startswith("Note Off 64")], "but no Note Off 64 at its half beat or after", got)
    ev.equal(app.one(name="Hold")["bg"], AMBER, "Hold stays lit")


@check("play-160")
def play_160(app, midi, ev):
    out_monitor(app)
    app.click(name="Hold")
    app.page("Record")
    ev.equal(app.seg_value("HoldSeg"), "On", "Voice › Hold shows On")


@check("play-161")
def play_161(app, midi, ev):
    out_monitor(app)
    ev.equal(tooltip(app, name="Hold"), "Hold a note on, to hear the Tempera", "The tooltip reads “Hold a note on, to "
                                                                              "hear the Tempera” (no key)")
