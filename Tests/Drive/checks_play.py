"""Play's checks (draft Docs/test-plan/drafts/play.json): transport, display, events, tempo. The loop, Mute and Hold
sections are in checks_play_loop.py, the clock's in checks_play_clock.py; the helpers all three share are here.

The monitor only gets what changes on the Tempera: the frame playback starts on is already showing there (it was sent
when it became the current frame), so nothing arrives for it at Play. The checks read the frames played from the
Frame readout and the frames sent from the monitor (test frame k arrives as Blue placed at column k, row 1: CC 11 =
8(k-1)).
"""

import time

from common import (colour_at, emitters, out_monitor, test_frames, frame_cc, cell_number, wait_readout,
                    wait_frame_arrives, message_seen, lit)
from drive import MONITOR, MONITOR2, SENDER, KEYS, now_ns, DriveError
from plan import check

BEAT_MS = 60000 / 128          # a beat at the 128 BPM a fresh start has
AMBER = "#f0a330ff"            # --on in Studio.uss: anything that's on


# ---- what arrives at the monitor ----

def arrivals(midi, mark, frames=8, port=MONITOR):
    """Test frames arriving since a mark: [(frame, ns)], frame k being Blue placed at column k, row 1."""
    cells = {cell_number(k, 1): k for k in range(1, frames + 1)}
    return [(cells[m.bytes[2]], m.t) for m in midi.since(mark, port)
            if len(m.bytes) == 3 and m.bytes[0] == 0xB0 and m.bytes[1] == 11 and m.bytes[2] in cells]


def wait_arrivals(midi, mark, count, timeout=6.0, frames=8, port=MONITOR):
    until = time.time() + timeout
    while True:
        got = arrivals(midi, mark, frames, port)
        if len(got) >= count or time.time() > until:
            return got
        time.sleep(0.02)


def order(got):
    return [k for k, _ in got]


def gaps_ms(got):
    return [round((b - a) / 1e6, 1) for (_, a), (_, b) in zip(got, got[1:])]


def near(values, want, tolerance):
    return bool(values) and all(abs(v - want) <= tolerance for v in values)


def texts_between(midi, mark, t0=None, t1=None, port=MONITOR, clock=False):
    return [m.text for m in midi.since(mark, port, clock) if (t0 is None or m.t >= t0) and (t1 is None or m.t < t1)]


# ---- what the window shows ----

def join(a, b):
    out = list(a)
    for v in b:
        if not out or out[-1] != v:
            out.append(v)
    return out


def watched(app, seconds, *names):
    """Every text the named elements showed over some seconds (each change once)."""
    r = app.send("wait", seconds=seconds, watch=list(names), watchFrames=1, _timeout=seconds + 30)
    return r["watched"]


def frame_numbers(values):
    return [int(v.split("/")[0]) for v in values if v and "/" in v]


def press_watch(app, seconds, names=("ReadoutValue0",), key=None, **click):
    """Presses a button (or a key) and watches elements from that moment for some seconds after. "_t" holds when the
    press was sent and when it had been done (ns): a click takes a few frames, so the press lies between them."""
    names = list(names)
    t0 = now_ns()
    if key:
        a = app.key(key, watch=names, watchFrames=1)["watched"]
    else:
        a = app.click(watch=names, watchFrames=1, **click)["watched"]
    t1 = now_ns()
    b = watched(app, seconds, *names) if seconds > 0 else {n: [] for n in names}
    out = {n: join(a.get(n, []), b.get(n, [])) for n in names}
    out["_t"] = (t0, t1)
    return out


def after_press(t, window, ms, slack=25):
    """Whether a moment t (ns) is ms after a press made somewhere in window (from press_watch's "_t")."""
    return window[0] + (ms - slack) * 1e6 <= t <= window[1] + (ms + slack) * 1e6


def since_press(t, window):
    """ms from the press (taken as the middle of its window) to t, for the record."""
    return round((t - (window[0] + window[1]) / 2) / 1e6)


def play_watch(app, seconds, key=None):
    """► Play (or a key), then the frames the Frame readout showed: [2, 3, 4, …]."""
    return frame_numbers(press_watch(app, seconds, key=key, name="PlayPause")["ReadoutValue0"])


def frame_readout(app):
    return app.readouts().get("FRAME")


def tooltip(app, **element):
    """Hovers over an element for a second; the tooltip shown then."""
    app.move(**element)
    app.wait(seconds=1.0)
    shown = [e.get("text") for e in app.find(cls="tooltip--shown")]
    return shown[0] if len(shown) == 1 else shown


def setup_log(app):
    """The entries Setup › Log lists, oldest first."""
    app.page("Setup")
    app.seg("SetupSectionSeg", "Log")
    app.wait(frames=5)
    return [e.get("text") for e in app.find(cls="log-text")]


def history(app):
    """The log as the app keeps it (LogMan.History), for when the message line has moved on."""
    return [e.get("Text") for e in app.get("LogMan:History") or []]


def go_to_frame(app, n):
    """Frame bar › Start, then Next to frame n."""
    app.click(name="FrameStart")
    app.wait(frames=2)
    for _ in range(n - 1):
        app.click(name="FrameNext")
        app.wait(frames=2)
    app.wait(frames=3)


def loop_on(app):
    if app.current_page() != "Play":
        app.page("Play")
    app.seg("LoopSeg", "On")


def wait_play_frame(app, midi, mark, n, timeout=6.0, frames=8):
    """Waits for test frame n to arrive at the monitor."""
    until = time.time() + timeout
    while time.time() < until:
        if n in order(arrivals(midi, mark, frames)):
            return True
        time.sleep(0.01)
    return False


def start_and_wait(app, midi, n, frames=8, key=None):
    """► Play (or a key), then waits for test frame n to arrive; returns the mark taken before Play."""
    m = midi.mark()
    if key:
        app.key(key)
    else:
        app.click(name="PlayPause")
    wait_play_frame(app, midi, m, n, frames=frames)
    return m


def range_box(app):
    return app.text("LoopRange")


# ---- the Tempo section ----

def bpm(app):
    return int(app.text("BpmValue"))


def slider_x(app, value):
    """Where the Tempo slider's dragger sits for a value (panel x), from the tracker and the slider's range."""
    s = app.one(name="BpmSlider")
    lo, hi = s["range"]
    tracker = app.one(name="unity-tracker", within={"name": "BpmSlider"})
    dragger = app.one(name="unity-dragger", within={"name": "BpmSlider"})
    x, y, w, h = tracker["rect"]
    dw = dragger["rect"][2]
    f = (value - lo) / (hi - lo)
    return x + dw / 2 + f * (w - dw), dragger["rect"][1] + dragger["rect"][3] / 2


def drag_slider_to(app, x):
    d = app.one(name="unity-dragger", within={"name": "BpmSlider"})
    dx, dy, dw, dh = d["rect"]
    app.drag({"x": dx + dw / 2, "y": dy + dh / 2}, {"x": x, "y": dy + dh / 2}, frames=12, holdFrames=2)
    app.wait(frames=3)


def drag_bpm(app, value):
    """Drags the Tempo slider to a BPM (as near as a drag gets), then − / + to it, as the plan's steps say."""
    for _ in range(3):
        x, _ = slider_x(app, value)
        drag_slider_to(app, x)
        if abs(bpm(app) - value) <= 15:
            break
    for _ in range(40):
        now = bpm(app)
        if now == value:
            break
        app.click(name="BpmPlus" if now < value else "BpmMinus", holdFrames=1)
        app.wait(frames=1)
    return bpm(app)


def drag_bpm_end(app, right):
    t = app.one(name="unity-tracker", within={"name": "BpmSlider"})["rect"]
    drag_slider_to(app, t[0] + t[2] + 40 if right else t[0] - 40)
    return bpm(app)


# ---- files ----

def load(app, name, frames=None):
    """Compose › Load…, answering the dialog with Tests/Files/<name>."""
    if app.current_page() != "Compose":
        app.page("Compose")
    app.dialogs([app.stage(name)])
    app.click(name="Load")
    until = time.time() + 5
    while time.time() < until:
        f = frame_readout(app) or ""
        if frames is None or f.endswith("/ %d" % frames):
            break
        app.wait(frames=3)
    app.wait(seconds=0.3)


def load_pattern(app):
    load(app, "Pattern.mid", frames=8)


# ======================================================================================================================
# Play › transport
# ======================================================================================================================

@check("play-1")
def play_1(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.click(name="FrameNext")
    app.wait(seconds=0.4)
    m = midi.mark()
    r = press_watch(app, 1.8, name="PlayPause")
    shown = frame_numbers(r["ReadoutValue0"])
    got = arrivals(midi, m)
    ev.note("frame 2 is already on the Tempera when Play is pressed (it was sent by Next), so nothing arrives for it")
    ev.equal(order(got), [3, 4], "frame 2 plays at once (nothing is sent: it's showing already), then frames 3 and 4 "
                                 "arrive in turn")
    ev.expect(got and after_press(got[0][1], r["_t"], BEAT_MS),
              "frame 3 arrives a beat after Play (469 ms)", "%s ms after the press" % (since_press(got[0][1], r["_t"]) if got else None))
    ev.expect(near(gaps_ms(got), BEAT_MS, 5), "one a beat (469 ms apart)", "gaps %r ms" % gaps_ms(got))
    ev.equal(shown[:3], [2, 3, 4], "the Frame readout shows 2 / 4, then 3 / 4, then 4 / 4")


@check("play-2")
def play_2(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    r = press_watch(app, 0.3, names=("Message",), name="PlayPause")
    b = app.one(name="PlayPause")
    ev.equal(b.get("text"), "Pause", "the button reads “Pause”")
    ev.expect("btn--on" in b["cls"].split() and b["bg"] == AMBER, "it is lit amber", "%s, background %s" % (b["cls"], b["bg"]))
    ev.expect("Playing" in r["Message"], "the message line says “Playing”", r["Message"])


@check("play-3")
def play_3(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = app.key("space", watch=["PlayPause", "ReadoutValue0"], watchFrames=10)["watched"]
    shown = frame_numbers(join(r["ReadoutValue0"], watched(app, 1.6, "ReadoutValue0")["ReadoutValue0"]))
    got = arrivals(midi, m)
    ev.equal(shown[:4], [1, 2, 3, 4], "frames 1, 2, 3 and 4 play in turn (the Frame readout)")
    ev.equal(order(got), [2, 3, 4], "frames 2, 3 and 4 arrive in turn (frame 1 is on the Tempera already)")
    ev.expect(near(gaps_ms(got), BEAT_MS, 5), "one a beat", "gaps %r ms" % gaps_ms(got))
    ev.expect("Pause" in r["PlayPause"], "the button reads “Pause”", r["PlayPause"])


@check("play-5")
def play_5(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    start_and_wait(app, midi, 2)
    r = app.key("space", watch=["Message"], watchFrames=10)["watched"]
    m = midi.mark()
    app.wait(seconds=1.2)
    later = order(arrivals(midi, m))
    ev.expect(not later, "no more frames arrive", "after Space: %r" % later)
    ev.equal(frame_readout(app), "2 / 4", "the Frame readout stays on 2 / 4")
    ev.expect("Paused" in r["Message"] or app.status() == "Paused",
              "the message line says “Paused”", r["Message"] + [app.status()])


@check("play-6")
def play_6(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    start_and_wait(app, midi, 3)
    app.click(name="PlayPause")
    app.wait(seconds=0.5)
    m = midi.mark()
    r = press_watch(app, 1.0, names=("ReadoutValue0", "Message"), name="PlayPause")
    got = arrivals(midi, m)
    early = [k for k, t in got if t < r["_t"][1] + 250e6]
    ev.expect(not early, "nothing new arrives for the first beat (the Tempera already shows frame 3)",
              "in the first 250 ms after Play: %r" % early)
    ev.expect(got and got[0][0] == 4 and after_press(got[0][1], r["_t"], BEAT_MS),
              "then frame 4 arrives (a beat after Play)",
              repr([(k, since_press(t, r["_t"])) for k, t in got]))
    ev.equal(frame_numbers(r["ReadoutValue0"])[:2], [3, 4], "the Frame readout stays on 3 / 4, then shows 4 / 4")
    ev.expect("Playing" in r["Message"], "the message line says “Playing”", r["Message"])


@check("play-9")
def play_9(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.click(name="FrameNext")
    start_and_wait(app, midi, 3)
    app.click(name="PlayPause")
    app.wait(seconds=0.3)
    m = midi.mark()
    r = press_watch(app, 0.4, names=("Message",), name="Stop")
    ev.equal(frame_readout(app), "2 / 4", "the Frame readout shows 2 / 4")
    ev.expect(frame_cc(2) in midi.texts(m), "frame 2 arrives at the monitor", midi.texts(m))
    ev.expect("Stopped" in r["Message"], "the message line says “Stopped”", r["Message"])


@check("play-10")
def play_10(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    start_and_wait(app, midi, 2)
    m = midi.mark()
    r = app.key("b", watch=["Message"], watchFrames=10)["watched"]
    app.wait(seconds=1.2)
    ev.equal(order(arrivals(midi, m)), [1], "frame 1 arrives, and after that no more frames do")
    ev.equal(frame_readout(app), "1 / 4", "the Frame readout shows 1 / 4")
    ev.expect("Stopped" in r["Message"], "the message line says “Stopped”", r["Message"])


@check("play-12")
def play_12(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    start_and_wait(app, midi, 3)
    app.click(name="Stop")
    app.wait(seconds=0.4)
    m = midi.mark()
    r = press_watch(app, 1.7, name="PlayPause")
    shown = frame_numbers(r["ReadoutValue0"])
    got = arrivals(midi, m)
    early = [k for k, t in got if t < r["_t"][1] + 250e6]
    ev.expect(not early and shown[:1] == [1], "frame 1 is played first (the readout stays 1 / 4 for a beat)",
              "readout %r; within 250 ms: %r" % (shown, early))
    ev.equal(shown[:3], [1, 2, 3], "then frame 2, then frame 3 (the Frame readout)")
    ev.note("arrivals after Play: %r, gaps %r ms" % (order(got), gaps_ms(got)))


@check("play-13")
def play_13(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.click(name="FrameNext")
    app.click(name="FrameNext")
    app.wait(seconds=0.4)
    m = midi.mark()
    r = press_watch(app, 1.6, names=("ReadoutValue0", "Message"), name="PlayPause")
    app.wait(seconds=0.4)
    got = arrivals(midi, m)
    ev.equal(frame_numbers(r["ReadoutValue0"]), [3, 4], "frames 3 and 4 play (the Frame readout)")
    ev.equal(order(got), [4], "then nothing more arrives (frame 3 was showing already; frame 4 arrives a beat later)")
    ev.expect("Finished" in r["Message"] and app.status() == "Finished",
              "the message line says “Finished”", r["Message"])
    b = app.one(name="PlayPause")
    ev.expect(b.get("text") == "► Play" and "btn--on" not in b["cls"].split(), "► Play reads “► Play” and isn't lit",
              "%s, %s" % (b.get("text"), b["cls"]))
    ev.equal(app.one(name="Stop")["enabled"], True, "and Stop isn't dimmed (it goes back to frame 3)")
    ev.equal(frame_readout(app), "4 / 4", "the Frame readout stays on 4 / 4")


@check("play-14")
def play_14(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    m0 = start_and_wait(app, midi, 2)
    t2 = arrivals(midi, m0)[-1][1]
    m = midi.mark()
    t0 = now_ns()
    app.click(name="FrameNext")
    got = wait_arrivals(midi, m, 2, timeout=2)
    ev.expect(got[:1] and got[0][0] == 3 and (got[0][1] - t0) / 1e6 < 150 and (got[0][1] - t2) / 1e6 < BEAT_MS - 50,
              "frame 3 arrives straight away (well inside the beat)",
              "%r; %.0f ms after Next was pressed, %.0f ms after frame 2" % (
                  order(got), (got[0][1] - t0) / 1e6 if got else -1, (got[0][1] - t2) / 1e6 if got else -1))
    ev.expect(len(got) > 1 and got[1][0] == 4 and abs((got[1][1] - got[0][1]) / 1e6 - BEAT_MS) <= 5,
              "then frame 4 a full beat later", "%r, gaps %r ms" % (order(got), gaps_ms(got)))


@check("play-15")
def play_15(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.click(name="FrameNext")
    loop_on(app)
    start_and_wait(app, midi, 3)
    m = midi.mark()
    app.click(name="FrameStart")
    got = wait_arrivals(midi, m, 5, timeout=3.5)
    ev.note("after frame bar › Start: %r" % order(got))
    seq = order(got)
    ok = seq[:5] == [1, 2, 3, 4, 2]
    ev.expect(ok, "after frame 4, frame 2 plays (where playback started), not frame 1",
              "frames arriving after Start: %r" % seq)


@check("play-16")
def play_16(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    start_and_wait(app, midi, 2)
    app.click(name="PlayPause")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="FrameNext")
    app.wait(seconds=0.4)
    at_next = order(arrivals(midi, m))
    m2 = midi.mark()
    r = press_watch(app, 0.9, name="PlayPause")
    got = arrivals(midi, m2)
    ev.equal(at_next, [3], "frame 3 arrived when Next was pressed")
    early = [k for k, t in got if t < r["_t"][1] + 250e6]
    ev.expect(not early and frame_numbers(r["ReadoutValue0"])[:1] == [3],
              "after Play the readout stays on 3 / 4 for a beat", "readout %r, in the first 250 ms %r" % (r["ReadoutValue0"], early))
    ev.expect(got[:1] and got[0][0] == 4 and after_press(got[0][1], r["_t"], BEAT_MS), "then frame 4 arrives",
              repr([(k, since_press(t, r["_t"])) for k, t in got]))


@check("play-17")
def play_17(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    midi.remove(MONITOR)
    app.wait(seconds=1.0)
    play, stop, hold = (app.one(name=n) for n in ("PlayPause", "Stop", "Hold"))
    ev.equal((play["enabled"], stop["enabled"], hold["enabled"]), (True, False, False),
             "► Play can be pressed; Stop (nothing has been played) and Hold are dimmed")
    log = setup_log(app)
    ev.expect("Device disconnected: TM Monitor" in log, "Setup › Log lists “Device disconnected: TM Monitor”", log[-6:])


@check("play-18")
def play_18(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    midi.remove(MONITOR)
    app.wait(seconds=1.0)
    r = press_watch(app, 4 * BEAT_MS / 1000 + 0.3, names=("ReadoutValue0", "PlayPause"), key="space")
    ev.equal(frame_numbers(r["ReadoutValue0"]), [1, 2, 3, 4], "the Frame readout counts 1 / 4 to 4 / 4")
    ev.expect("Pause" in r["PlayPause"], "► Play reads “Pause” meanwhile", r["PlayPause"])
    cells = [column for column in range(1, 9) if colour_at(app, column, 1) == "Blue"]
    ev.equal(cells, [4], "the grid shows the playing frame's emitter (at the end, frame 4's)")
    app.click(name="Stop")
    app.wait(seconds=0.2)
    ev.equal(frame_readout(app), "1 / 4", "after Stop the Frame readout is back on 1 / 4")


@check("play-19")
def play_19(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    start_and_wait(app, midi, 2)
    midi.remove(MONITOR)
    app.wait(seconds=0.6)
    a = frame_readout(app)
    app.wait(seconds=1.0)
    b = frame_readout(app)
    ev.expect(a == b, "the Frame readout stops moving", "%s, then %s a second later" % (a, b))
    play = app.one(name="PlayPause")
    ev.expect(play.get("text") == "► Play" and play["enabled"], "► Play reads “► Play” and can be pressed",
              "%s, enabled %s" % (play.get("text"), play["enabled"]))
    log = setup_log(app)
    i = log.index("Device disconnected: TM Monitor") if "Device disconnected: TM Monitor" in log else -1
    ev.expect(i >= 0 and "Stopped" in log[i + 1:],
              "Setup › Log lists “Device disconnected: TM Monitor”, then “Stopped”", log[-6:])


@check("play-20")
def play_20(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    midi.remove(MONITOR)
    app.wait(seconds=1.0)
    app.click(name="PlayPause")
    app.wait(seconds=0.6)
    m = midi.mark()
    midi.output(MONITOR)
    app.wait(seconds=1.0)
    ev.note("Out after the port came back, before choosing it: %r" % app.text("OutDevice"))
    out_monitor(app)
    app.wait(seconds=2.2)
    ev.expect(app.text("PlayPause") == "Pause" and app.one(name="Hold")["enabled"],
              "playback goes on, and Hold is enabled again",
              "play button %r, Hold enabled %s" % (app.text("PlayPause"), app.one(name="Hold")["enabled"]))
    got = midi.texts(m)
    ev.equal(got[:1], ["CC 12 = 64 ch1"], "the monitor gets CC 12 = 64 on channel 1 first")
    frames = [k for k, _ in arrivals(midi, m)]
    ev.expect(len(frames) >= 4 and all(b == a % 4 + 1 for a, b in zip(frames, frames[1:])), "then the frames, in order", frames)


@check("play-21")
def play_21(app, midi, ev):
    out_monitor(app)
    r = press_watch(app, 0.3, names=("Message",), name="TabPlay")
    ev.expect("Space plays from the current frame" in r["Message"],
              "the message line says “Space plays from the current frame”", r["Message"])


@check("play-22")
def play_22(app, midi, ev):
    out_monitor(app)
    a = tooltip(app, name="PlayPause")
    app.move(name="FrameSlider")
    app.wait(seconds=0.3)
    b = tooltip(app, name="Stop")
    ev.equal(a, "Play   ·   Space", "► Play's tooltip reads “Play   ·   Space”")
    ev.equal(b, "Stop   ·   B", "Stop's reads “Stop   ·   B”")


@check("play-23")
def play_23(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    start_and_wait(app, midi, 2)
    ev.equal(tooltip(app, name="PlayPause"), "Pause   ·   Space", "the tooltip reads “Pause   ·   Space”")


@check("play-24")
def play_24(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.page("Transform")
    app.seg("TransformTypeSeg", "Shift")
    app.seg("LatchSeg", "On")
    app.click(name="DirRight")
    lit_before = [d for d in ("DirUp", "DirDown", "DirLeft", "DirRight") if lit(app.one(name=d))]
    ev.note("before Play: Latch %s, lit directions %r (Play pressed before Shift's first beat, so frame 1 is still as "
            "drawn)" % (app.seg_value("LatchSeg"), lit_before))
    m = midi.mark()
    r = press_watch(app, 2.2, name="PlayPause")
    latch = app.seg_value("LatchSeg")
    dirs = [d for d in ("DirUp", "DirDown", "DirLeft", "DirRight") if lit(app.one(name=d))]
    ev.equal(latch, "Off", "Transform › Settings › Latch shows Off")
    ev.equal(dirs, [], "no direction is lit")
    placed = [t for t in midi.texts(m) if t.startswith("CC 11")]
    ev.equal(frame_numbers(r["ReadoutValue0"])[:4], [1, 2, 3, 4], "frames 1, 2, 3, 4 play (the Frame readout)")
    ev.equal(placed, [frame_cc(2), frame_cc(3), frame_cc(4)],
             "the frames play unchanged: 2, 3 and 4 arrive as drawn (frame 1 is showing already), nothing shifted")


# ======================================================================================================================
# Play › display
# ======================================================================================================================

import os as _os
import struct as _struct
import subprocess as _subprocess
import tempfile as _tempfile


def strip_places(app, page="PagePlay"):
    """The strip's seven places on a page: number shown, ringed, empty, enabled, rects."""
    els = app.tree(within={"name": page}, all=True)
    cells = [e for e in els if "seq-cell" in e["cls"].split()]
    thumbs = [e for e in els if "seq-thumb" in e["cls"].split()]
    numbers = [e for e in els if "seq-number" in e["cls"].split()]
    out = []
    for c, t, n in zip(cells, thumbs, numbers):
        cls = c["cls"].split()
        out.append({"number": n.get("text") or "", "ringed": "seq-cell--current" in cls,
                    "empty": "seq-cell--empty" in cls, "enabled": c["enabled"], "rect": c["rect"], "thumb": t["rect"]})
    return out


def caption(app):
    return app.one(name="SequenceCaption", within={"name": "PagePlay"}).get("text")


def click_place(app, place):
    x, y, w, h = place["rect"]
    app.click(x=x + w / 2, y=y + h / 2)
    app.wait(frames=3)


SWATCH = {None: (0x2E, 0x31, 0x37), "Blue": (0x01, 0x86, 0xFF), "Red": (0xFF, 0x00, 0x00), "Yellow": (0xFF, 0xEB, 0x04),
          "Green": (0x00, 0xFF, 0x00)}


def read_bmp(path):
    """A BMP's pixels (as sips writes them): a function (x, y) -> (r, g, b). (As checks_compose reads them.)"""
    d = open(path, "rb").read()
    off = _struct.unpack_from("<I", d, 10)[0]
    _, w, h, _, bpp, comp = _struct.unpack_from("<IiiHHI", d, 14)
    masks = _struct.unpack_from("<III", d, 54) if comp == 3 else (0xFF0000, 0xFF00, 0xFF)
    top_down, h = h < 0, abs(h)
    stride = ((w * bpp + 31) // 32) * 4
    size = bpp // 8

    def channel(v, m):
        return (v & m) >> ((m & -m).bit_length() - 1) if m else 0

    def px(x, y):
        x, y = max(0, min(w - 1, x)), max(0, min(h - 1, y))
        i = off + (y if top_down else h - 1 - y) * stride + x * size
        v = int.from_bytes(d[i:i + size], "little")
        return tuple(channel(v, m) for m in masks)
    return px


def nearest(rgb):
    best, dist = None, 1e9
    for name, ref in SWATCH.items():
        dd = sum((a - b) ** 2 for a, b in zip(rgb, ref))
        if dd < dist:
            best, dist = name, dd
    return best if dist < 40 * 40 * 3 else "#%02x%02x%02x" % rgb


def strip_pictures(app, ev, label, page="PagePlay"):
    """What each strip picture shows, from a picture of the window: {frame number: {(column, row): colour}}. Each is
    drawn as 8 × 8 squares inside the thumbnail's border (FrameUIManager.DrawThumb)."""
    places = [p for p in strip_places(app, page) if p["number"]]
    path = ev.shot(label)
    ping = app.send("ping")
    scale = ping["screen"][0] / float(ping["panel"][0])
    x0 = min(p["thumb"][0] for p in places)
    y0 = min(p["thumb"][1] for p in places)
    x1 = max(p["thumb"][0] + p["thumb"][2] for p in places)
    y1 = max(p["thumb"][1] + p["thumb"][3] for p in places)
    cx, cy = int(x0 * scale), int(y0 * scale)
    cw, ch = int((x1 - x0) * scale) + 2, int((y1 - y0) * scale) + 2
    fd, bmp = _tempfile.mkstemp(suffix=".bmp")
    _os.close(fd)
    try:
        _subprocess.run(["sips", "-c", str(ch), str(cw), "--cropOffset", str(cy), str(cx), "-s", "format", "bmp", path,
                         "--out", bmp], check=True, capture_output=True)
        px = read_bmp(bmp)
    finally:
        pass
    out = {}
    for p in places:
        tx, ty, tw, th = p["thumb"]
        bl, bt, br, bb = (2, 2, 2, 2) if p["ringed"] else (0, 2, 0, 1)
        ax, ay, aw, ah = tx + bl, ty + bt, tw - bl - br, th - bt - bb
        pitch_x, pitch_y = (aw - 1) / 8.0, (ah - 1) / 8.0
        size = min(pitch_x, pitch_y) - 2
        cells = {}
        for col in range(8):
            for row in range(8):
                sx = (ax + 1 + col * pitch_x + size / 2) * scale - cx
                sy = (ay + 1 + row * pitch_y + size / 2) * scale - cy
                colour = nearest(px(int(round(sx)), int(round(sy))))
                if colour is not None:
                    cells[(col + 1, row + 1)] = colour
        out[int(p["number"])] = cells
    try:
        _os.remove(bmp)
    except OSError:
        pass
    return out


@check("play-25")
def play_25(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.readouts()
    ev.equal(list(r.keys()), ["FRAME", "BEAT", "EMITTERS", "NOTES"],
             "the four readouts are headed “FRAME”, “BEAT”, “EMITTERS” and “NOTES”")
    ev.equal(list(r.values()), ["1 / 1", "-", "0", "0"], "showing “1 / 1”, “-”, “0” and “0”")


@check("play-26")
def play_26(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    r = press_watch(app, 6 * BEAT_MS / 1000 + 0.2, names=("ReadoutValue1",), name="PlayPause")
    beats = [v for v in r["ReadoutValue1"] if v != "-"]
    ev.equal(beats[:6], ["1.1", "1.2", "1.3", "1.4", "2.1", "2.2"], "Beat shows 1.1, 1.2, 1.3, 1.4, 2.1, 2.2 in turn")


@check("play-27")
def play_27(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    app.click(name="PlayPause")
    app.wait(seconds=2 * BEAT_MS / 1000)
    before = app.readouts().get("BEAT")
    app.click(name="PlayPause")
    app.wait(frames=5)
    ev.note("Beat before Pause: %r" % before)
    ev.equal(app.readouts().get("BEAT"), "-", "the Beat readout shows “-”")


@check("play-28")
def play_28(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    app.click(name="PlayPause")
    until = time.time() + 3
    seen = None
    while time.time() < until:
        seen = app.readouts().get("BEAT")
        if seen == "1.3":
            break
        time.sleep(0.02)
    ev.note("Beat when Start was pressed: %r" % seen)
    r = press_watch(app, 1.2 * BEAT_MS / 1000 + 0.1, names=("ReadoutValue1",), name="FrameStart")
    after = r["ReadoutValue1"]
    after = after[after.index("1.3") + 1:] if "1.3" in after else after
    ev.equal(after[:2], ["1.1", "1.2"], "the Beat readout shows 1.1, then 1.2")


@check("play-29")
def play_29(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    go_to_frame(app, 3)
    app.click_cell(3, 2)
    app.click(name="FrameStart")
    app.wait(frames=3)
    app.page("Play")
    app.click(name="PlayPause")
    seen = {}
    until = time.time() + 4 * BEAT_MS / 1000 + 0.3
    while time.time() < until:
        r = app.readouts()
        f = r.get("FRAME", "")
        if "/" in f:
            seen.setdefault(int(f.split("/")[0]), set()).add(r.get("EMITTERS"))
        time.sleep(0.03)
    got = {k: sorted(v) for k, v in sorted(seen.items())}
    ev.equal(got, {1: ["1"], 2: ["1"], 3: ["2"], 4: ["1"]}, "Emitters shows 1 on frames 1, 2 and 4 and 2 on frame 3")


@check("play-31")
def play_31(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    app.click(name="PlayPause")
    samples = []
    until = time.time() + 5 * BEAT_MS / 1000
    while time.time() < until:
        lit_dots = app.find(cls="beat-dot--lit")
        samples.append(tuple((e["name"], e["bg"]) for e in lit_dots))
        time.sleep(0.03)
    many = [s for s in samples if len(s) > 1]
    names = join([], [s[0][0] for s in samples if len(s) == 1])
    # a class change shows in the colour a frame later (styles are resolved at the next update), so a dot's colour is
    # read from samples where the same dot was already lit in the one before
    colours = sorted(set(s[0][1] for p, s in zip(samples, samples[1:]) if len(s) == 1 and len(p) == 1
                         and p[0][0] == s[0][0]))
    ev.expect(not many, "one dot is lit at a time", "%d samples with more than one: %r" % (len(many), many[:2]))
    ev.equal(colours, [AMBER], "amber")
    ev.equal(names[:5], ["BeatDot0", "BeatDot1", "BeatDot2", "BeatDot3", "BeatDot0"],
             "the first on beat 1, the second on beat 2, … the fourth on beat 4, the first again on beat 5")


@check("play-32")
def play_32(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    app.click(name="PlayPause")
    app.wait(seconds=3 * BEAT_MS / 1000)
    during = [e["name"] for e in app.find(cls="beat-dot--lit")]
    app.click(name="Stop")
    app.wait(seconds=1.0)
    ev.note("lit while playing: %r" % during)
    ev.equal([e["name"] for e in app.find(cls="beat-dot--lit")], [], "no dot is lit")


@check("play-33")
def play_33(app, midi, ev):
    out_monitor(app)
    test_frames(app, 8)
    app.page("Play")
    go_to_frame(app, 4)
    s = strip_places(app)
    ev.equal([p["number"] for p in s], ["1", "2", "3", "4", "5", "6", "7"], "the strip shows seven frames, 1 to 7")
    ev.equal([p["number"] for p in s if p["ringed"]], ["4"], "with frame 4 ringed")
    ev.equal(caption(app), "SEQUENCE  ·  4 OF 8", "its caption reads “SEQUENCE  ·  4 OF 8”")
    pics = strip_pictures(app, ev, "strip")
    want = {k: {(k, 1): "Blue"} for k in range(1, 8)}
    ev.equal(pics, want, "each thumbnail shows its Blue emitter in its own column")


@check("play-34")
def play_34(app, midi, ev):
    out_monitor(app)
    test_frames(app, 8)
    app.page("Play")
    app.click(name="FrameEnd")
    app.wait(frames=3)
    s = strip_places(app)
    ev.equal([p["number"] for p in s], ["2", "3", "4", "5", "6", "7", "8"], "the strip shows frames 2 to 8")
    ev.expect(s and s[-1]["ringed"] and [p["number"] for p in s if p["ringed"]] == ["8"],
              "with frame 8 ringed at the right end", repr([(p["number"], p["ringed"]) for p in s]))
    ev.equal(caption(app), "SEQUENCE  ·  8 OF 8", "the caption reads “SEQUENCE  ·  8 OF 8”")


@check("play-35")
def play_35(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.page("Play")
    s = strip_places(app)
    ev.equal([p["number"] for p in s], ["1", "2", "3", "4", "", "", ""],
             "the strip shows frames 1 to 4 on the left and three empty places after them")
    ev.equal([p["empty"] for p in s], [False] * 4 + [True] * 3, "(the last three are drawn as empty places)")
    clicked = []
    for p in s[4:]:
        click_place(app, p)
        clicked.append(frame_readout(app))
    ev.equal(clicked, ["1 / 4"] * 3, "that can't be clicked: clicking each leaves the Frame readout on 1 / 4")


@check("play-36")
def play_36(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    app.click(name="PlayPause")
    samples = []
    until = time.time() + 5 * BEAT_MS / 1000
    while time.time() < until:
        els = app.tree(within={"name": "PagePlay"}, all=True)
        ring = [e for e in els if "seq-cell--current" in e["cls"].split()]
        cap = [e.get("text") for e in els if e["name"] == "SequenceCaption"]
        nums = [e for e in els if "seq-number" in e["cls"].split()]
        cells = [e for e in els if "seq-cell" in e["cls"].split()]
        ringed_no = [n.get("text") for c, n in zip(cells, nums) if "seq-cell--current" in c["cls"].split()]
        samples.append((tuple(ringed_no), cap[0] if cap else None))
        time.sleep(0.03)
    rings = join([], [s[0] for s in samples])
    caps = join([], [s[1] for s in samples])
    mismatch = [s for s in samples if len(s[0]) != 1 or s[1] != "SEQUENCE  ·  %s OF 4" % (s[0][0] if s[0] else "?")]
    ev.equal([r[0] for r in rings if len(r) == 1][:5], ["1", "2", "3", "4", "1"],
             "the ring moves from frame to frame one beat at a time")
    ev.equal(caps[:5], ["SEQUENCE  ·  %d OF 4" % n for n in (1, 2, 3, 4, 1)],
             "the caption reads “SEQUENCE  ·  n OF 4” for the playing frame")
    ev.expect(len(mismatch) <= 1, "(the caption and the ring agree on each read)", "%d of %d reads differ: %r" % (
        len(mismatch), len(samples), mismatch[:3]))


@check("play-37")
def play_37(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.page("Play")
    app.wait(seconds=0.3)
    m = midi.mark()
    click_place(app, strip_places(app)[2])
    app.wait(seconds=0.3)
    s = strip_places(app)
    ev.equal(frame_readout(app), "3 / 4", "the Frame readout shows 3 / 4")
    ev.equal([p["number"] for p in s if p["ringed"]], ["3"], "the ring is on frame 3")
    ev.expect(frame_cc(3) in midi.texts(m), "frame 3 arrives at the monitor", midi.texts(m))


@check("play-38")
def play_38(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="PlayPause")
    # frame 1 is on the Tempera already, so nothing arrives for it: it's playing once Play has been pressed
    ev.note("frame 1 doesn't arrive (it's showing already): the strip is clicked during frame 1's beat, just after Play")
    place = strip_places(app)[3]
    t0 = now_ns()
    click_place(app, place)
    t1 = now_ns()
    got = wait_arrivals(midi, m, 2, timeout=2.5)
    ev.expect(got[:1] and got[0][0] == 4 and got[0][1] <= t1 + 50e6, "frame 4 arrives straight away",
              repr([(k, round((t - t0) / 1e6)) for k, t in got]))
    ev.expect(len(got) > 1 and got[1][0] == 1 and abs((got[1][1] - got[0][1]) / 1e6 - BEAT_MS) <= 5,
              "then frame 1 a beat later (Loop returns to frame 1, where playback started)",
              "%r, gaps %r ms" % (order(got), gaps_ms(got)))


# ======================================================================================================================
# Play › events (Pattern.mid: 90 BPM, 8 frames; see Tests/Files/make.py)
# ======================================================================================================================

def find_seq(midi, mark, seq, port=MONITOR, after=None):
    """The first message of a run of consecutive messages described as seq, since a mark (and after a moment)."""
    ms = [m for m in midi.since(mark, port) if after is None or m.t >= after]
    for i in range(len(ms) - len(seq) + 1):
        if [m.text for m in ms[i:i + len(seq)]] == list(seq):
            return ms[i]
    return None


def wait_seq(midi, mark, seq, timeout=3.0, port=MONITOR, after=None):
    until = time.time() + timeout
    while True:
        m = find_seq(midi, mark, seq, port, after)
        if m or time.time() > until:
            return m
        time.sleep(0.01)


def pattern_at(app, frame, slow=True, loop=False):
    """Start afresh's monitor, Pattern.mid loaded, Tempo at 20 BPM (if slow), on a frame; Loop on if asked."""
    out_monitor(app)
    load_pattern(app)
    if slow:
        got = drag_bpm(app, 20)
        if got != 20:
            raise DriveError("Tempo stayed at %s" % got)
    if loop:
        loop_on(app)
    go_to_frame(app, frame)
    app.wait(seconds=0.4)


def notes_of(midi, mark, note, port=MONITOR):
    return [(m.text, m.t) for m in midi.since(mark, port) if (m.bytes[0] & 0xE0) == 0x80 and m.bytes[1] == note]


SLOW_BEAT_MS = 3000.0           # 20 BPM


@check("play-39")
def play_39(app, midi, ev):
    pattern_at(app, 3)
    m = midi.mark()
    r = press_watch(app, 0, names=("ReadoutValue0",), name="PlayPause")
    app.wait(seconds=1.1)
    before = colour_at(app, 2, 3)
    hit = wait_seq(midi, m, ["CC 10 = 1 ch1", "CC 11 = 10 ch1"], timeout=1.5)
    grid = colour_at(app, 2, 3)
    when = since_press(hit.t, r["_t"]) if hit else None
    ev.expect(hit is not None and after_press(hit.t, r["_t"], 0.5 * SLOW_BEAT_MS, slack=100),
              "about 1.5 s after frame 3's start the monitor gets CC 10 = 1, CC 11 = 10 on channel 1",
              "%s ms after Play; %r" % (when, midi.texts(m)[:8]))
    ev.expect(before is None and grid == "Red", "the grid shows the Red emitter appear at that moment",
              "column 2, row 3: %r 1.1 s in, %r once the CCs had arrived" % (before, grid))


@check("play-40")
def play_40(app, midi, ev):
    pattern_at(app, 3)
    m = midi.mark()
    r = press_watch(app, 0, names=("ReadoutValue0",), name="PlayPause")
    app.wait(seconds=1.9)
    before = colour_at(app, 1, 1)
    hit = wait_seq(midi, m, ["CC 12 = 0 ch1"], timeout=1.5)
    grid = colour_at(app, 1, 1)
    when = since_press(hit.t, r["_t"]) if hit else None
    ev.expect(hit is not None and after_press(hit.t, r["_t"], 0.75 * SLOW_BEAT_MS, slack=100),
              "about 2.25 s after frame 3's start the monitor gets CC 12 = 0 on channel 1",
              "%s ms after Play; %r" % (when, midi.texts(m)[:8]))
    ev.expect(before == "Blue" and grid is None, "and Blue goes from column 1, row 1 on the grid",
              "column 1, row 1: %r 1.9 s in, %r after the CC" % (before, grid))


@check("play-41")
def play_41(app, midi, ev):
    pattern_at(app, 3, loop=True)
    m = midi.mark()
    app.click(name="PlayPause")
    red = wait_seq(midi, m, ["CC 10 = 1 ch1", "CC 11 = 10 ch1"], timeout=3)
    app.wait(seconds=0.3)
    ev.note("Red placed at %s; Stop pressed about 2 s into frame 3" % ("yes" if red else "no"))
    m2 = midi.mark()
    app.click(name="Stop")
    app.wait(seconds=0.5)
    got = midi.texts(m2)
    ev.equal(got, ["CC 10 = 1 ch1", "CC 12 = 10 ch1"], "the monitor gets CC 10 = 1, CC 12 = 10 (the Red emitter removed)")
    ev.expect(colour_at(app, 1, 1) == "Blue" and colour_at(app, 2, 3) is None,
              "the grid shows frame 3's start: Blue at column 1, row 1, no Red",
              "column 1, row 1: %r; column 2, row 3: %r" % (colour_at(app, 1, 1), colour_at(app, 2, 3)))


@check("play-42")
def play_42(app, midi, ev):
    pattern_at(app, 3)
    m = midi.mark()
    app.click(name="PlayPause")
    gone = wait_seq(midi, m, ["CC 12 = 0 ch1"], timeout=3.5)
    app.wait(seconds=0.2)
    ev.note("Pause pressed about 2.5 s into frame 3 (after both events: %s)" % ("yes" if gone else "no"))
    m2 = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=0.5)
    got = midi.texts(m2)
    ev.expect(find_seq(midi, m2, ["CC 10 = 0 ch1", "CC 11 = 0 ch1"]) and find_seq(midi, m2, ["CC 10 = 1 ch1", "CC 12 = 10 ch1"])
              and len(got) == 4,
              "the monitor gets the Red at cell 10 removed and Blue placed back at cell 0 (CC 10 = 0, CC 11 = 0 and "
              "CC 10 = 1, CC 12 = 10)", got)
    ev.expect(colour_at(app, 1, 1) == "Blue" and colour_at(app, 2, 3) is None,
              "the grid shows Blue at column 1, row 1 and no Red",
              "column 1, row 1: %r; column 2, row 3: %r" % (colour_at(app, 1, 1), colour_at(app, 2, 3)))


@check("play-43")
def play_43(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.choose("InDevice", SENDER)
    got = drag_bpm(app, 20)
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    if not wait_play_frame(app, midi, m, 2, timeout=4):
        raise DriveError("frame 2 didn't arrive")
    app.wait(seconds=0.4)
    midi.note_on(SENDER, 97, 100, channel=16)
    midi.note_on(SENDER, 14, 100, channel=16)
    app.wait(seconds=0.6)
    grid = {(c, r): colour_at(app, c, r) for c, r in ((2, 1), (2, 3))}
    frame2 = emitters(app)
    readout = frame_readout(app)
    m2 = midi.mark()
    app.click(name="Stop")
    app.wait(seconds=0.5)
    ev.note("BPM %s; Frame readout before Stop %s" % (got, readout))
    ev.expect(grid == {(2, 1): "Blue", (2, 3): None} and frame2 == {(2, 1): "Blue"},
              "the grid and frame 2 are unchanged while playing (Follow doesn't apply during playback)",
              "grid %r; frame 2 holds %r" % (grid, frame2))
    ev.expect(find_seq(midi, m2, ["CC 10 = 1 ch1", "CC 12 = 10 ch1"]),
              "on Stop the monitor gets CC 10 = 1, CC 12 = 10", midi.texts(m2))
    ev.expect(order(arrivals(midi, m2)) == [1] and len(midi.texts(m2)) == 5, "along with the change back to frame 1",
              midi.texts(m2))


@check("play-44")
def play_44(app, midi, ev):
    pattern_at(app, 5)
    m = midi.mark()
    r = press_watch(app, 0, names=("ReadoutValue0",), name="PlayPause")
    app.wait(seconds=2.0)
    got = notes_of(midi, m, 64)
    ev.expect(got[:1] and got[0][0] == "Note On 64 (E4) v90 ch1" and got[0][1] <= r["_t"][1] + 50e6,
              "at frame 5's start the monitor gets Note On 64 (E4) velocity 90 on channel 1",
              repr([(t, since_press(at, r["_t"])) for t, at in got]))
    ev.expect(len(got) > 1 and got[1][0] == "Note Off 64 (E4) ch1" and abs((got[1][1] - got[0][1]) / 1e6 - 1500) <= 20,
              "and 1.5 s later Note Off 64 (E4) on channel 1",
              repr([(t, round((at - got[0][1]) / 1e6)) for t, at in got]))


@check("play-45")
def play_45(app, midi, ev):
    pattern_at(app, 6, slow=False)
    m = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=2.8)
    got = notes_of(midi, m, 67)
    beat = 60000 / 90
    ev.expect(got[:1] and got[0][0] == "Note On 67 (G4) v80 ch1", "Note On 67 (G4) velocity 80 on channel 1 at frame 6's "
              "start", repr([t for t, _ in got]))
    ev.expect(len(got) == 2 and got[1][0] == "Note Off 67 (G4) ch1" and abs((got[1][1] - got[0][1]) / 1e6 - 2 * beat) <= 10,
              "Note Off 67 (G4) at frame 8's start, and no other note message for it",
              repr([(t, round((at - got[0][1]) / 1e6)) for t, at in got]))


@check("play-46")
def play_46(app, midi, ev):
    pattern_at(app, 7, slow=False)
    m = midi.mark()
    r = press_watch(app, 0, names=("ReadoutValue0",), name="PlayPause")
    app.wait(seconds=0.4)
    got = notes_of(midi, m, 67)
    ev.expect(got[:1] and got[0][0] == "Note On 67 (G4) v80 ch1" and got[0][1] <= r["_t"][1] + 50e6,
              "with frame 7's start the monitor gets Note On 67 (G4) velocity 80 on channel 1 (on since frame 6)",
              repr([(t, since_press(at, r["_t"])) for t, at in got]))


@check("play-47")
def play_47(app, midi, ev):
    pattern_at(app, 6, slow=False)
    m = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=0.9)
    ev.note("Pause pressed during frame %s" % frame_readout(app))
    m2 = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=0.5)
    ev.expect("Note Off 67 (G4) ch1" in midi.texts(m2), "the monitor gets Note Off 67 (G4) on channel 1", midi.texts(m2))


@check("play-48")
def play_48(app, midi, ev):
    pattern_at(app, 6, slow=False)
    m = midi.mark()
    app.click(name="PlayPause")
    wait_readout(app, "FRAME", "7 / 8", timeout=2)
    app.wait(seconds=0.2)
    ev.note("Stop pressed during frame %s" % frame_readout(app))
    m2 = midi.mark()
    app.click(name="Stop")
    app.wait(seconds=0.5)
    ev.expect("Note Off 67 (G4) ch1" in midi.texts(m2), "the monitor gets Note Off 67 (G4) on channel 1", midi.texts(m2))


@check("play-49")
def play_49(app, midi, ev):
    out_monitor(app)
    load_pattern(app)
    app.page("Play")
    go_to_frame(app, 6)
    app.click(name="LoopStart")
    app.click(name="FrameNext")
    app.click(name="LoopEnd")
    app.wait(frames=3)
    ev.note("range box: %r" % range_box(app))
    app.seg("LoopSeg", "On")
    go_to_frame(app, 6)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = press_watch(app, 1.7, name="PlayPause")
    shown = frame_numbers(r["ReadoutValue0"])
    got = [t for t, _ in notes_of(midi, m, 67)]
    ev.note("frames played: %r; notes for 67: %r" % (shown, got))
    ev.expect(shown[:3] == [6, 7, 6] and got[:3] == ["Note On 67 (G4) v80 ch1", "Note Off 67 (G4) ch1", "Note On 67 (G4) v80 ch1"],
              "at the return to frame 6 the monitor gets Note Off 67 (G4), then Note On 67 (G4) velocity 80, on channel 1",
              repr(got))


@check("play-50")
def play_50(app, midi, ev):
    pattern_at(app, 6, slow=False)
    app.click(name="PlayPause")
    wait_readout(app, "FRAME", "7 / 8", timeout=2)
    m = midi.mark()
    ev.note("Cmd+Q is the system's menu, which the driver can't press: the driver's quit (Application.Quit, as Cmd+Q "
            "does) stands in for it, during frame 7")
    app.stop()
    time.sleep(0.5)
    ev.expect("Note Off 67 (G4) ch1" in midi.texts(m), "the monitor gets Note Off 67 (G4) on channel 1 as the app quits",
              midi.texts(m))


@check("play-51")
def play_51(app, midi, ev):
    pattern_at(app, 6, slow=False)
    m = midi.mark()
    r = press_watch(app, 1.8, name="PlayPause")
    beat = 60000 / 90
    cc24 = [(m_.text, m_.t) for m_ in midi.since(m) if m_.bytes[0] == 0xB0 and m_.bytes[1] == 24]
    ev.expect(cc24[:1] and cc24[0][0] == "CC 24 = 100 ch1" and after_press(cc24[0][1], r["_t"], beat, slack=40),
              "with frame 7's start the monitor gets CC 24 = 100 on channel 1 (Filter cutoff)",
              repr([(t, since_press(at, r["_t"])) for t, at in cc24]))
    ev.expect(len(cc24) == 1, "nothing more for CC 24 at frame 8", repr([t for t, _ in cc24]))
    ev.note("frames played: %r" % frame_numbers(r["ReadoutValue0"]))


@check("play-52")
def play_52(app, midi, ev):
    out_monitor(app)
    load_pattern(app)
    app.page("Play")
    app.click(name="AllFrames")
    app.seg("LoopSeg", "On")
    go_to_frame(app, 6)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = press_watch(app, 2.4, name="PlayPause")
    shown = frame_numbers(r["ReadoutValue0"])
    cc24 = [(m_.text, m_.t) for m_ in midi.since(m) if m_.bytes[0] == 0xB0 and m_.bytes[1] == 24]
    beat = 60000 / 90
    ev.note("frames played: %r; CC 24: %r" % (shown, [(t, since_press(at, r["_t"])) for t, at in cc24]))
    back = [t for t, at in cc24 if after_press(at, r["_t"], 3 * beat, slack=40)]
    ev.expect(shown[:4] == [6, 7, 8, 6] and back == ["CC 24 = 80 ch1"],
              "at the return to frame 6 the monitor gets CC 24 = 80 on channel 1", repr(back))


@check("play-53")
def play_53(app, midi, ev):
    out_monitor(app)
    load_pattern(app)
    app.page("Play")
    go_to_frame(app, 5)
    ev.equal(app.readouts().get("NOTES"), "1", "the Notes readout shows 1")


# ======================================================================================================================
# Play › tempo
# ======================================================================================================================

def slider_value(app):
    return app.one(name="BpmSlider").get("value")


def slider_place(app):
    """Where the dragger sits along its track, 0 to 1."""
    t = app.one(name="unity-tracker", within={"name": "BpmSlider"})["rect"]
    d = app.one(name="unity-dragger", within={"name": "BpmSlider"})["rect"]
    return round((d[0] - t[0]) / max(1.0, t[2] - d[2]), 3)


def setup_max_bpm(app, presses):
    app.page("Setup")
    app.seg("SetupSectionSeg", "Settings")
    for _ in range(presses):
        app.click(name="MaxBpmMinus")
        app.wait(frames=2)
    return app.text("MaxBpmValue")


def taps(app):
    """The tap times the app kept (seconds), for judging what a run of taps should give."""
    return [float(t) for t in (app.get("PlaybackUIManager:taps") or [])]


def tap_bpm(times, top=1000):
    """What the app's rule gives for these taps: 60 / the average gap of the last five, rounded, 10 to Max BPM."""
    last = times[-5:]
    if len(last) < 2:
        return None
    beat = (last[-1] - last[0]) / (len(last) - 1)
    return max(10, min(top, int(round(60 / beat))))


def tap_twice(app, gap_frames=30, key=False):
    """Two taps gap_frames apart (30 frames = 0.5 s at the app's 60 frames a second), in one driver command so nothing
    comes between them: Tap clicked with the button held, or P held."""
    if key:
        return app.key("p", "p", holdMs=(gap_frames - 4) * 1000 / 60.0 - 8, watch=["Message"], watchFrames=10)
    return app.click(name="Tap", count=2, holdFrames=gap_frames - 2, watch=["Message"], watchFrames=10)


def tap_run(app, first_gap, more, gap_frames=30):
    """One tap, then `more` taps gap_frames apart, the first of them first_gap seconds after the first tap. The later
    taps come from one driver command (exact frames apart); the first gap depends on when that command starts, so it's
    aimed at from the first tap's time as the app kept it."""
    app.click(name="Tap", holdFrames=2)
    sent = time.time()
    first = taps(app)[-1]
    now_app = float(app.get("UnityEngine.Time:realtimeSinceStartup"))
    # the app's clock and ours: the first tap was (now_app - first) seconds before that read
    tap_at = time.time() - (now_app - first)
    start = tap_at + first_gap - (gap_frames + 1) / 60.0 - 0.008
    time.sleep(max(0.0, start - time.time()))
    return app.click(name="Tap", count=more, holdFrames=gap_frames - 2, watch=["Message"], watchFrames=10)


@check("play-54")
def play_54(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.click(name="BpmMinus")
    app.wait(frames=3)
    ev.equal(bpm(app), 127, "the BPM shows 127")
    ev.equal(slider_value(app), 127, "the slider moves with it (its value is 127)")


@check("play-55")
def play_55(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.click(name="BpmPlus")
    app.wait(frames=3)
    ev.equal(bpm(app), 129, "the BPM shows 129")


@check("play-56")
def play_56(app, midi, ev):
    out_monitor(app)
    app.key("[")
    app.wait(frames=3)
    ev.equal(bpm(app), 127, "the BPM shows 127")


@check("play-57")
def play_57(app, midi, ev):
    out_monitor(app)
    app.key("]")
    app.wait(frames=3)
    ev.equal(bpm(app), 129, "the BPM shows 129")


@check("play-58")
def play_58(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    t0 = time.time()
    app.press(name="BpmMinus", holdFrames=1)
    seen = []
    while time.time() - t0 < 1.3:
        seen.append((round(time.time() - t0, 2), bpm(app)))
        time.sleep(0.02)
    app.release()
    app.wait(seconds=0.3)
    final = bpm(app)
    first_drop = next((t for t, v in seen if v < 127), None)
    ev.note("BPM while held (s, BPM): %r" % seen[::4])
    ev.expect(first_drop is not None and 0.25 <= first_drop <= 0.6,
              "after a short pause (0.3 s) the BPM keeps falling", "it first fell below 127 at %s s" % first_drop)
    ev.expect(115 <= final <= 119, "about ten a second: it ends near 117 (128 less about 11)", "ends at %d" % final)


@check("play-59")
def play_59(app, midi, ev):
    out_monitor(app)
    app.key("]", holdMs=1300)
    app.wait(seconds=0.2)
    final = bpm(app)
    ev.expect(137 <= final <= 141, "the BPM keeps rising after a short pause, ending near 139", "ends at %d" % final)


@check("play-60")
def play_60(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    low = drag_bpm_end(app, right=False)
    high = drag_bpm_end(app, right=True)
    ev.equal(low, 10, "at the left end the BPM shows 10")
    ev.equal(high, 1000, "at the right end 1000")


@check("play-61")
def play_61(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    low = drag_bpm_end(app, right=False)
    ev.note("after dragging to the left end: %d" % low)
    app.click(name="BpmMinus")
    app.wait(frames=3)
    ev.equal(bpm(app), 10, "the BPM stays at 10")


@check("play-62")
def play_62(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    high = drag_bpm_end(app, right=True)
    ev.note("after dragging to the right end: %d" % high)
    app.click(name="BpmPlus")
    app.wait(frames=3)
    ev.equal(bpm(app), 1000, "the BPM stays at 1000")


@check("play-63")
def play_63(app, midi, ev):
    out_monitor(app)
    ev.note("Max BPM now %s" % setup_max_bpm(app, 2))
    app.page("Play")
    ev.equal(drag_bpm_end(app, right=True), 800, "the BPM shows 800")


@check("play-64")
def play_64(app, midi, ev):
    out_monitor(app)
    got = drag_bpm(app, 600)
    ev.note("BPM dragged to %d; Max BPM now %s" % (got, setup_max_bpm(app, 5)))
    app.page("Play")
    app.wait(frames=3)
    ev.equal(bpm(app), 500, "the BPM shows 500 (no higher than Max BPM)")
    ev.note("the slider: value %s, range %r" % (slider_value(app), app.one(name="BpmSlider").get("range")))


@check("play-65")
def play_65(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    ev.note("BPM %d" % drag_bpm(app, 60))
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    got = wait_arrivals(midi, m, 4, timeout=6)
    ev.note("frames arriving: %r" % order(got))
    ev.expect(len(got) >= 3 and near(gaps_ms(got), 1000, 5), "frames arrive 1000 ms apart (within a few ms)",
              "gaps %r ms" % gaps_ms(got))


@check("play-66")
def play_66(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    ev.note("BPM %d" % drag_bpm(app, 60))
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrivals(midi, m, 2, timeout=4)
    ev.note("BPM now %d" % drag_bpm(app, 120))
    t_done = now_ns()
    app.wait(seconds=2.2)
    after = [(k, t) for k, t in arrivals(midi, m) if t > t_done]
    ev.note("frames after the drag: %r, gaps %r ms" % (order(after), gaps_ms(after)))
    ev.expect(len(after) >= 3 and near(gaps_ms(after), 500, 5), "from the next frame on, frames arrive 500 ms apart",
              "gaps %r ms" % gaps_ms(after))


@check("play-67")
def play_67(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    for _ in range(3):
        app.click(name="BpmPlus")
        app.wait(frames=2)
    here = slider_place(app)
    seen = {}
    for page in ("Compose", "Transform", "Record"):
        app.page(page)
        seen[page] = (bpm(app), slider_value(app), slider_place(app))
    ev.equal({p: v[0] for p, v in seen.items()}, {"Compose": 131, "Transform": 131, "Record": 131}, "each shows 131")
    ev.expect(all(v[1] == 131 and abs(v[2] - here) <= 0.005 for v in seen.values()),
              "with its slider at the same place", "Play's dragger at %.3f of its track; others %r" % (here, seen))


@check("play-68")
def play_68(app, midi, ev):
    out_monitor(app)
    for _ in range(5):
        app.key("]")
    app.wait(frames=3)
    ev.note("before quitting: %d" % bpm(app))
    app.restart()
    ev.equal(bpm(app), 128, "the BPM shows 128")


@check("play-69")
def play_69(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.click(name="Tap", watch=["Message"], watchFrames=10)
    ev.expect("Tap again to set the BPM" in r["watched"]["Message"], "the message line says “Tap again to set the BPM”",
              r["watched"]["Message"])
    ev.equal(bpm(app), 128, "the BPM stays 128")


def judge_taps(app, ev, want, words, watched_messages, top=1000):
    times = taps(app)
    gaps = [round((b - a) * 1000, 1) for a, b in zip(times, times[1:])]
    rule = tap_bpm(times, top)
    shown = bpm(app)
    ev.note("the app's tap times gave gaps of %r ms, which its rule makes %s BPM" % (gaps, rule))
    # The driver's taps land a few ms off the aimed gaps, so the app is judged by its rule applied to the tap times it
    # measured, and the result must be within 3 BPM of the plan's figure.
    ev.expect(shown == rule and abs(shown - want) <= 3, "the BPM shows %d%s" % (want, words),
              "%d (the rule on the measured gaps gives %s)" % (shown, rule))
    return shown, rule


@check("play-70")
def play_70(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = tap_twice(app)
    shown, _ = judge_taps(app, ev, 120, "", r["watched"]["Message"])
    ev.expect("Tap: %d BPM" % shown in r["watched"]["Message"], "the message line says “Tap: 120 BPM” (the BPM shown)",
              r["watched"]["Message"])


@check("play-71")
def play_71(app, midi, ev):
    out_monitor(app)
    r = tap_twice(app, key=True)
    shown, _ = judge_taps(app, ev, 120, "", r["watched"]["Message"])
    ev.expect("Tap: %d BPM" % shown in r["watched"]["Message"], "the message line says “Tap: 120 BPM” (the BPM shown)",
              r["watched"]["Message"])


@check("play-72")
def play_72(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    tap_twice(app)
    first, rule = bpm(app), tap_bpm(taps(app))
    ev.note("after two taps: %d (their own times make it %s)" % (first, rule))
    app.wait(seconds=3)
    r = app.click(name="Tap", watch=["Message"], watchFrames=10)
    ev.expect("Tap again to set the BPM" in r["watched"]["Message"], "the message line says “Tap again to set the BPM”",
              r["watched"]["Message"])
    # a frame that comes late puts the driver's two taps further apart (532 ms made 113 once): what they gave has to stay,
    # and it isn't the 128 of a fresh start
    ev.expect(first == rule != 128 and bpm(app) == first, "the BPM stays 120", "%d after the two taps, %d after the third" % (
        first, bpm(app)))


@check("play-73")
def play_73(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    # the second tap 1 s after the first, then four more 0.5 s apart (30 frames)
    tap_run(app, 1.0, 5)
    judge_taps(app, ev, 120, " (the first, 1 s gap is no longer counted)", [])


@check("play-74")
def play_74(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    # the first gap is aimed at, the rest are exact: try again (after the 2 s that clears the taps) if it missed by much
    for attempt in range(3):
        r = tap_run(app, 1.0, 4)
        times = taps(app)
        if len(times) == 5 and abs((times[1] - times[0]) - 1.0) <= 0.006:
            break
        ev.note("attempt %d: the first gap was %.1f ms; tapping again" % (attempt + 1, (times[1] - times[0]) * 1000))
        app.wait(seconds=2.3)
    shown, rule = judge_taps(app, ev, 96, "", r["watched"]["Message"])
    ev.expect("Tap: %d BPM" % shown in r["watched"]["Message"], "the message line says “Tap: 96 BPM” (the BPM shown)",
              r["watched"]["Message"])


@check("play-75")
def play_75(app, midi, ev):
    out_monitor(app)
    ev.note("Max BPM %s" % setup_max_bpm(app, 8))
    app.page("Play")
    r = app.click(name="Tap", count=3, holdFrames=10, watch=["Message"], watchFrames=10)
    judge_taps(app, ev, 200, "", r["watched"]["Message"], top=200)
    ev.expect("Tap: 200 BPM" in r["watched"]["Message"], "the message line says “Tap: 200 BPM”", r["watched"]["Message"])


@check("play-76")
def play_76(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.click(text="On", within={"name": "ClickSeg"}, watch=["Message"], watchFrames=10)
    seen = {}
    for page in ("Compose", "Play", "Transform", "Record"):
        app.page(page)
        on = app.one(text="On", within={"name": "ClickSeg"})
        seen[page] = (app.seg_value("ClickSeg"), on["bg"])
    ev.equal(seen, {p: ("On", AMBER) for p in ("Compose", "Play", "Transform", "Record")},
             "Click › On is lit amber on every Tempo section (Compose, Play, Transform, Record)")
    ev.expect("Click: On" in r["watched"]["Message"], "the message line says “Click: On”", r["watched"]["Message"])


@check("play-77")
def play_77(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClickSeg", "On")
    r = app.click(text="Off", within={"name": "ClickSeg"}, watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("ClickSeg"), "Off", "Click › Off is lit")
    ev.expect("Click: Off" in r["watched"]["Message"], "the message line says “Click: Off”", r["watched"]["Message"])


@check("play-78")
def play_78(app, midi, ev):
    out_monitor(app)
    r = app.key("shift+p", watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("ClickSeg"), "On", "Tempo › Click shows On")
    ev.expect("Click: On" in r["watched"]["Message"], "the message line says “Click: On”", r["watched"]["Message"])


@check("play-79")
def play_79(app, midi, ev):
    out_monitor(app)
    app.key("shift+p")
    app.wait(frames=3)
    ev.note("before quitting: %s" % app.seg_value("ClickSeg"))
    app.restart()
    ev.equal(app.seg_value("ClickSeg"), "On", "Tempo › Click shows On")


@check("play-82")
def play_82(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    got = []
    for name in ("BpmMinus", "BpmPlus", "Tap"):
        got.append(tooltip(app, name=name))
        app.move(name="FrameSlider")
        app.wait(seconds=0.3)
    ev.equal(got, ["BPM down   ·   [ or ▼", "BPM up   ·   ] or ▲", "Tap the tempo   ·   P"],
             "the tooltips read “BPM down   ·   [ or ▼”, “BPM up   ·   ] or ▲” and “Tap the tempo   ·   P”")


@check("play-83")
def play_83(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    ev.equal(tooltip(app, name="ClickSeg"), "Click on each beat   ·   Shift+P",
             "a tooltip reads “Click on each beat   ·   Shift+P”")


@check("play-221")
def play_221(app, midi, ev):
    out_monitor(app)
    app.dialogs([app.stage("Fast.mid")])
    r = app.click(name="Load", watch=["Message"], watchFrames=30)
    app.wait(seconds=0.3)
    ev.equal(bpm(app), 1000, "the BPM shows 1000")
    want = "File BPM 1200 exceeds maximum, setting to 1000"
    ev.expect(want in r["watched"]["Message"], "the message line says “%s”" % want, r["watched"]["Message"])
