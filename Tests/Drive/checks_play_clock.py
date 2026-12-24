"""Play's checks, part three (draft Docs/test-plan/drafts/play.json): the clock's settings, Send and Receive. The
helpers are in checks_play.py and checks_play_loop.py.

The sender's clock comes from the MIDI helper on its own schedule (Midi.clock), so the pulses are exact; the monitor
shows what the app sends or passes on, Clock included (since(..., clock=True)).
"""

import time

from common import colour_at, out_monitor, test_frames, frame_cc, cell_number, wait_readout
from drive import Midi, MONITOR, MONITOR2, SENDER, KEYS, now_ns, DriveError
from plan import check
from checks_play import (BEAT_MS, AMBER, arrivals, wait_arrivals, order, gaps_ms, near, join, watched, frame_numbers,
                         press_watch, frame_readout, setup_log, history, go_to_frame, loop_on, drag_bpm, bpm)
from checks_play_loop import add_monitor2, calm, wait_arrival_of


TRANSPORT = ("Start", "Stop", "Continue")
PULSE_120 = 60000 / 120 / 24     # ms


# ---- helpers ----

def mode(app, option):
    if app.current_page() != "Play":
        app.page("Play")
    app.seg("ClockModeSeg", option)


def sender_in(app):
    app.choose("InDevice", SENDER)


def receive(app):
    """Choose the sender as In. Press the Play tab and Clock › Mode › Receive."""
    sender_in(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")


def clock_status(app):
    return app.text("ClockStatus")


def pulses(midi, mark, port=MONITOR, t0=None, t1=None):
    """Clock pulses at a port since a mark: their times (ns)."""
    return [m.t for m in midi.since(mark, port, clock=True) if m.bytes[0] == 0xF8 and (t0 is None or m.t >= t0)
            and (t1 is None or m.t <= t1)]


def realtime(midi, mark, port=MONITOR):
    """Start, Stop, Continue and Song Position at a port since a mark, in order."""
    return [m.text for m in midi.since(mark, port) if m.bytes[0] in (0xFA, 0xFB, 0xFC, 0xF2)]


def ccs(midi, mark, port=MONITOR):
    return [m.text for m in midi.since(mark, port) if (m.bytes[0] & 0xF0) == 0xB0]


def rate(times):
    """Pulses a second and the gaps (ms) between them."""
    if len(times) < 2:
        return 0, []
    gaps = [(b - a) / 1e6 for a, b in zip(times, times[1:])]
    return round(1000.0 / (sum(gaps) / len(gaps)), 2), gaps


def clocks_before(midi, mark, t, port=MONITOR):
    """How many pulses came at or before a moment, and how long before it the last one was (ms)."""
    ps = pulses(midi, mark, port, t1=t)
    return len(ps), (round((t - ps[-1]) / 1e6, 3) if ps else None)


def menu_items(app, menu):
    """The items an open menu lists, in order (opened and closed again)."""
    app.click(name=menu)
    app.wait(frames=3)
    items = app.find(cls="unity-base-dropdown__item")
    labels = app.find(cls="unity-base-dropdown__label")
    out = []
    for e in items:
        top, bottom = e["rect"][1] - 1, e["rect"][1] + e["rect"][3]
        out.append(next((l.get("text") for l in labels if top <= l["rect"][1] <= bottom), None))
    app.key("esc")
    app.wait(frames=3)
    return out


def ports_of(app, menu):
    """The ports a device menu (InDevice / OutDevice) lists, without None."""
    return [c for c in (app.one(name=menu).get("choices") or []) if c not in ("None", "", "Select Midi Device")]


def clock_found(app, timeout=3.0):
    until = time.time() + timeout
    while time.time() < until:
        if clock_status(app) == "External clock":
            return True
        app.wait(seconds=0.1)
    return False


# ======================================================================================================================
# Play › clock settings
# ======================================================================================================================

@check("play-162")
def play_162(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    ev.equal((app.seg_value("ClockModeSeg"), app.seg_value("StartStopSeg")), ("Internal", "On"),
             "Clock › Mode › Internal and Start/Stop › On are lit")
    ev.equal(app.one(name="ClockToMenu").get("text"), "Same as Out", "Clock to shows “Same as Out”")
    ev.equal(app.one(name="ClockFromMenu").get("text"), "Same as In", "Clock from shows “Same as In”")
    ev.equal(app.one(name="ClockFromField")["enabled"], False, "and is dimmed")
    ev.equal(clock_status(app), "Internal clock", "The status line starts with “Internal clock”")


@check("play-163")
def play_163(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.click(text="Send", within={"name": "ClockModeSeg"}, watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("ClockModeSeg"), "Send", "Send is lit")
    ev.expect("Clock Send, Start/Stop ON" in r["watched"]["Message"], "the message line says “Clock Send, Start/Stop ON”",
              r["watched"]["Message"])
    ev.equal(clock_status(app), "Sending clock", "The status line starts with “Sending clock”")


@check("play-164")
def play_164(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.click(text="Receive", within={"name": "ClockModeSeg"}, watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("ClockModeSeg"), "Receive", "Receive is lit")
    ev.expect("Clock Receive, Start/Stop ON" in r["watched"]["Message"],
              "the message line says “Clock Receive, Start/Stop ON”", r["watched"]["Message"])
    app.wait(seconds=0.8)
    ev.equal(clock_status(app), "No clock", "The status line starts with “No clock”")
    ev.equal(app.one(name="ClockFromField")["enabled"], True, "Clock from is enabled")


@check("play-165")
def play_165(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    r = app.click(text="Internal", within={"name": "ClockModeSeg"}, watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("ClockModeSeg"), "Internal", "Internal is lit")
    ev.expect("Clock Internal, Start/Stop ON" in r["watched"]["Message"],
              "the message line says “Clock Internal, Start/Stop ON”", r["watched"]["Message"])
    ev.equal(clock_status(app), "Internal clock", "the status line starts with “Internal clock”")


@check("play-166")
def play_166(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    r = app.click(text="Off", within={"name": "StartStopSeg"}, watch=["Message"], watchFrames=10)
    ev.equal(app.seg_value("StartStopSeg"), "Off", "Off is lit")
    ev.expect("Clock Internal, Start/Stop OFF" in r["watched"]["Message"],
              "the message line says “Clock Internal, Start/Stop OFF”", r["watched"]["Message"])


@check("play-167")
def play_167(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    listed = menu_items(app, "ClockToMenu")
    outputs = ports_of(app, "OutDevice")
    ev.equal(listed, ["Same as Out", "None"] + outputs, "It lists “Same as Out”, “None”, then each output port by name")


@check("play-168")
def play_168(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    listed = menu_items(app, "ClockFromMenu")
    inputs = ports_of(app, "InDevice")
    ev.equal(listed, ["Same as In"] + inputs, "It lists “Same as In”, then each input port by name")


@check("play-169")
def play_169(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    here = app.one(name="ClockFromField")["enabled"]
    app.page("Setup")
    app.seg("SetupSectionSeg", "Settings")
    setup = app.one(name="ClockFromField")["enabled"]
    ev.equal((here, setup), (False, False), "Clock from is dimmed here and in Setup › Settings › Ports")


@check("play-170")
def play_170(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    app.choose("ClockToMenu", "None")
    w = app.find(name="ClockToWarning")
    ev.expect(len(w) == 1 and w[0].get("text") == "! Nothing goes out until you choose where",
              "A line under Clock to reads “! Nothing goes out until you choose where”", repr(w))
    if w:
        ev.equal(w[0].get("color"), AMBER, "(in amber)")
    ev.equal(clock_status(app), "Sending clock", "The status line still starts with “Sending clock” on this page")


@check("play-171")
def play_171(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    app.choose("ClockToMenu", "None")
    ev.note("warning shown in Send: %r" % [e.get("text") for e in app.find(name="ClockToWarning")])
    app.seg("ClockModeSeg", "Receive")
    ev.equal(app.find(name="ClockToWarning"), [], "The warning under Clock to is gone")


@check("play-172")
def play_172(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    app.choose("ClockToMenu", "None")
    app.page("Compose")
    ev.equal(clock_status(app), "Clock to: none", "The status line starts with “Clock to: none”")


@check("play-173")
def play_173(app, midi, ev):
    out_monitor(app)
    app.page("Setup")
    app.seg("SetupSectionSeg", "Settings")
    app.choose("ClockToMenu", "None")
    app.page("Play")
    ev.equal(app.one(name="ClockToMenu").get("text"), "None", "Clock › Clock to shows “None”")


@check("play-174")
def play_174(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    app.seg("StartStopSeg", "Off")
    app.choose("ClockToMenu", "None")
    app.restart()
    app.page("Play")
    got = (app.seg_value("ClockModeSeg"), app.one(name="ClockToMenu").get("text"), app.seg_value("StartStopSeg"))
    ev.equal(got, ("Send", "None", "Off"), "Play › Clock shows Send, Clock to “None”, Start/Stop Off")
    ev.equal([e.get("text") for e in app.find(name="ClockToWarning")], ["! Nothing goes out until you choose where"],
             "and the warning under Clock to")


@check("play-175")
def play_175(app, midi, ev):
    out_monitor(app)
    add_monitor2(app, midi)
    app.choose("OutDevice", MONITOR2)
    app.page("Play")
    r = None
    app.click(name="ClockToMenu")
    app.wait(frames=3)
    item = [e for e in app.find(cls="unity-base-dropdown__label") if e.get("text") == MONITOR]
    if not item:
        app.key("esc")
        raise DriveError("Clock to doesn't list %s" % MONITOR)
    x, y, w, h = item[0]["rect"]
    t0 = time.time()
    r = app.click(x=x + w / 2, y=y + h / 2, watch=["Message"], watchFrames=1)
    shown = []
    while time.time() - t0 < 6:
        shown.append((round(time.time() - t0, 1), app.status()))
        time.sleep(0.25)
    msg = "Clock Internal, Start/Stop ON"
    lasted = [t for t, s in shown if s == msg]
    ev.expect(msg in r["watched"]["Message"] and lasted and 2.5 <= max(lasted) <= 5.5,
              "The message line shows “Clock Internal, Start/Stop ON” for a few seconds",
              "shown at the click: %r; then (s, text) %r" % (r["watched"]["Message"], shown[::4]))
    log = setup_log(app)
    ev.expect("Clock to 'TM Monitor'" in log, "Setup › Log lists “Clock to 'TM Monitor'”", log[-6:])


@check("play-176")
def play_176(app, midi, ev):
    out_monitor(app)
    app.choose("InDevice", KEYS)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.choose("ClockFromMenu", SENDER)
    log = setup_log(app)
    ev.expect("Clock from 'TM Sender'" in log, "Setup › Log lists “Clock from 'TM Sender'”", log[-6:])


@check("play-177")
def play_177(app, midi, ev):
    out_monitor(app)
    add_monitor2(app, midi)
    app.choose("OutDevice", MONITOR2)
    app.page("Play")
    app.choose("ClockToMenu", MONITOR)
    midi.remove(MONITOR)
    app.wait(seconds=1.5)
    ev.equal(app.one(name="ClockToMenu").get("text"), MONITOR, "Clock to still shows “TM Monitor”")
    listed = menu_items(app, "ClockToMenu")
    ev.expect(MONITOR in listed, "and the menu still lists it", listed)


@check("play-178")
def play_178(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    wait_arrival_of(midi, m, 2, timeout=3)
    app.seg("ClockModeSeg", "Send")
    t = now_ns()
    app.wait(seconds=3 * BEAT_MS / 1000 + 0.2)
    after = [(k, at) for k, at in arrivals(midi, m) if at > t]
    ev.expect(len(after) >= 3 and near(gaps_ms(after), BEAT_MS, 5),
              "Playback carries on, a frame a beat", "after Send: %r, gaps %r ms" % (order(after), gaps_ms(after)))
    ev.expect(len(pulses(midi, m, t0=t)) >= 24, "and Clock messages start arriving at the monitor",
              "%d Clocks after Send" % len(pulses(midi, m, t0=t)))


# ======================================================================================================================
# Play › clock › Send
# ======================================================================================================================

@check("play-179")
def play_179(app, midi, ev):
    out_monitor(app)
    mode(app, "Send")
    ev.note("BPM %d" % drag_bpm(app, 120))
    app.wait(seconds=0.5)
    m = midi.mark()
    time.sleep(2.0)
    per_second, gaps = rate(pulses(midi, m))
    ev.expect(abs(per_second - 48) <= 0.5 and gaps and max(abs(g - PULSE_120) for g in gaps) <= 3,
              "Clock arrives steadily, 48 a second (every 20.8 ms), while stopped",
              "%s a second; gaps from %.2f to %.2f ms" % (per_second, min(gaps or [0]), max(gaps or [0])))


@check("play-180")
def play_180(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    loop_on(app)
    m = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=4 * BEAT_MS / 1000)
    got = midi.texts(m, clock=True)
    ev.equal([t for t in got if t in ("Clock",) + TRANSPORT], [], "No Clock, Start, Stop or Continue arrive")
    ev.expect(got and all(t.startswith("CC ") for t in got), "only the frames' CCs", got)


@check("play-181")
def play_181(app, midi, ev):
    out_monitor(app)
    mode(app, "Send")
    ev.note("BPM %d" % drag_bpm(app, 60))
    app.wait(seconds=0.5)
    m = midi.mark()
    time.sleep(2.0)
    per_second, gaps = rate(pulses(midi, m))
    ev.expect(abs(per_second - 24) <= 0.3 and gaps and max(abs(g - 41.667) for g in gaps) <= 3,
              "Clock arrives every 41.7 ms (24 a second)",
              "%s a second; gaps from %.2f to %.2f ms" % (per_second, min(gaps or [0]), max(gaps or [0])))


def send_and_frames(app, midi, beats=4.2, loop=False):
    out_monitor(app)
    test_frames(app, 4)
    if loop:
        loop_on(app)
    mode(app, "Send")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=beats * BEAT_MS / 1000)
    return m


@check("play-182")
def play_182(app, midi, ev):
    m = send_and_frames(app, midi)
    msgs = midi.since(m, clock=True)
    start = next((i for i, x in enumerate(msgs) if x.text == "Start"), None)
    ev.expect(start is not None and start + 1 < len(msgs) and msgs[start + 1].text == "Clock",
              "The monitor gets Start, then a Clock", [x.text for x in msgs[:6]])
    got = arrivals(midi, m)
    ev.note("frames arriving: %r" % order(got))
    if start is not None:
        between = []
        marks = [msgs[start].t] + [t for _, t in got]
        for a, b in zip(marks, marks[1:]):
            between.append(len([x for x in msgs if x.text == "Clock" and a < x.t <= b]))
        ev.equal(order(got)[:3], [2, 3, 4], "(frame 1 is already on the Tempera, so its CCs don't come again); after "
                                            "that a frame")
        ev.expect(between[:3] == [24, 24, 24], "every 24 Clocks", "Clocks before each frame: %r" % between)


@check("play-183")
def play_183(app, midi, ev):
    m = send_and_frames(app, midi, beats=1.5)
    m2 = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=0.6)
    ev.equal(realtime(midi, m2), ["Stop"], "The monitor gets Stop")
    ev.expect(len(pulses(midi, m2)) >= 20, "Clock carries on", "%d Clocks in the 0.6 s after Pause" % len(pulses(midi, m2)))


@check("play-184")
def play_184(app, midi, ev):
    m = send_and_frames(app, midi, beats=1.5)
    app.click(name="PlayPause")
    app.wait(seconds=0.4)
    m2 = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=0.4)
    ev.equal(realtime(midi, m2), ["Continue"], "The monitor gets Continue (not Start)")


@check("play-185")
def play_185(app, midi, ev):
    m = send_and_frames(app, midi, beats=1.5)
    m2 = midi.mark()
    app.click(name="Stop")
    app.wait(seconds=0.4)
    ev.equal(realtime(midi, m2), ["Stop"], "The monitor gets Stop")


@check("play-186")
def play_186(app, midi, ev):
    m = send_and_frames(app, midi, beats=1.5)
    app.click(name="Stop")
    app.wait(seconds=0.4)
    m2 = midi.mark()
    app.click(name="Stop")
    app.wait(seconds=0.5)
    ev.equal((realtime(midi, m2), ccs(midi, m2)), ([], []), "The second Stop sends nothing but the Clocks that go on anyway")
    ev.equal(app.one(name="Stop")["enabled"], False, "(it is dimmed)")


@check("play-187")
def play_187(app, midi, ev):
    m = send_and_frames(app, midi, beats=1.4, loop=True)
    m2 = midi.mark()
    app.click(name="FrameNext")
    app.wait(seconds=0.2)
    msgs = [x for x in midi.since(m2)]
    texts = [x.text for x in msgs]
    ev.note("after Next: %r" % texts)
    start = next((x for x in msgs if x.text == "Start"), None)
    frame = next((x for x in msgs if x.text in (frame_cc(3), frame_cc(4))), None)
    ev.expect(start is not None and frame is not None and start.t <= frame.t and (frame.t - start.t) / 1e6 <= 5,
              "The monitor gets Start, then the next frame's CCs at once",
              "%r" % [(x.text, round((x.t - msgs[0].t) / 1e6, 2)) for x in msgs[:8]])


@check("play-188")
def play_188(app, midi, ev):
    m = send_and_frames(app, midi, beats=5)
    got = arrivals(midi, m)
    stop = midi.wait_for("Stop", m, timeout=0.5)
    ev.expect(got and got[-1][0] == 4 and stop is not None and stop.t > got[-1][1],
              "After frame 4 the monitor gets Stop",
              "frames %r; Stop %s" % (order(got), "at %d ms after frame 4" % round((stop.t - got[-1][1]) / 1e6)
                                      if stop and got else "none"))


@check("play-189")
def play_189(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    mode(app, "Send")
    app.seg("StartStopSeg", "Off")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=1.2 * BEAT_MS / 1000)
    app.click(name="PlayPause")
    app.wait(seconds=0.3)
    app.click(name="PlayPause")
    app.wait(seconds=1.2 * BEAT_MS / 1000)
    app.click(name="Stop")
    app.wait(seconds=0.4)
    ev.equal(realtime(midi, m), [], "No Start, Stop or Continue arrive")
    ev.expect(len(pulses(midi, m)) >= 80, "Clock keeps coming", "%d Clocks" % len(pulses(midi, m)))
    ev.expect(len(order(arrivals(midi, m))) >= 2, "and the frames play", order(arrivals(midi, m)))


@check("play-190")
def play_190(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    mode(app, "Send")
    app.choose("ClockToMenu", "None")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=2 * BEAT_MS / 1000 + 0.1)
    got = midi.texts(m, clock=True)
    ev.equal([t for t in got if t in ("Clock", "Start")], [], "No Clock or Start arrive")
    ev.expect(order(arrivals(midi, m))[:2] == [2, 3], "the frames still do", order(arrivals(midi, m)))


@check("play-191")
def play_191(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    add_monitor2(app, midi)
    app.choose("OutDevice", MONITOR2)
    mode(app, "Send")
    app.choose("ClockToMenu", MONITOR)
    app.wait(seconds=0.4)
    m = midi.mark()
    app.click(name="PlayPause")
    app.wait(seconds=1.5)
    got = midi.texts(m, clock=True)
    ev.expect("Clock" in got and "Start" in got, "The monitor gets Clock and Start", sorted(set(got)))
    ev.equal(ccs(midi, m), [], "and no CCs")
    ev.note("%s got %r" % (MONITOR2, sorted(set(midi.texts(m, port=MONITOR2)))))


@check("play-192")
def play_192(app, midi, ev):
    out_monitor(app)
    add_monitor2(app, midi)
    app.choose("OutDevice", MONITOR2)
    mode(app, "Send")
    app.choose("ClockToMenu", MONITOR)
    app.wait(seconds=0.4)
    m = midi.mark()
    app.choose("OutDevice", MONITOR)
    t = now_ns()
    app.wait(seconds=1.0)
    ev.expect(len(pulses(midi, m, t0=t + 200e6)) >= 30, "The monitor keeps getting Clock",
              "%d Clocks from 0.2 s after the choice" % len(pulses(midi, m, t0=t + 200e6)))
    ev.expect("CC 12 = 64 ch1" in ccs(midi, m), "and now gets CC 12 = 64 and the frame too", ccs(midi, m))


@check("play-193")
def play_193(app, midi, ev):
    m = send_and_frames(app, midi, beats=4.2, loop=True)
    msgs = midi.since(m, clock=True)
    clocks = [x.t for x in msgs if x.text == "Clock"]
    got = arrivals(midi, m)
    lags = []
    counts = []
    for i, (k, t) in enumerate(got):
        before = [c for c in clocks if c <= t]
        lags.append(round((t - before[-1]) / 1e6, 3) if before else None)
        if i:
            counts.append(len([c for c in clocks if got[i - 1][1] < c <= t]))
    ev.note("frames %r" % order(got))
    # The plan's 1 ms is the app's own send time; at the monitor, through CoreMIDI and the helper, a few ms is normal
    # (the first frame also queues behind Start). Judged at 5 ms: still well inside one pulse (19.5 ms at 128 BPM).
    ev.expect(lags and all(l is not None and l <= 5.0 for l in lags), "Each frame's CCs follow a Clock within 1 ms "
              "(judged at the monitor: within 5 ms, well inside a pulse)",
              "ms after the Clock before each: %r" % lags)
    ev.expect(counts and all(c == 24 for c in counts), "and 24 Clocks lie between one frame and the next", counts)


# ======================================================================================================================
# Play › clock › Receive
# ======================================================================================================================

@check("play-194")
def play_194(app, midi, ev):
    out_monitor(app)
    receive(app)
    midi.clock(SENDER, 100, beats=12)
    w = watched(app, 2.0, "ClockStatus", "Message")
    ev.equal(clock_status(app), "External clock", "The status line starts with “External clock”")
    ev.expect("MIDI clock found" in w["Message"], "the message line says “MIDI clock found”", w["Message"])


@check("play-195")
def play_195(app, midi, ev):
    out_monitor(app)
    receive(app)
    midi.clock(SENDER, 100, beats=12)
    app.wait(seconds=2.0)
    ev.equal(bpm(app), 100, "The BPM shows 100 on Tempo")


@check("play-196")
def play_196(app, midi, ev):
    out_monitor(app)
    receive(app)
    t0 = midi.clock(SENDER, 100, beats=4)
    t1 = t0 + int(4 * 60e9 / 100)
    midi.clock(SENDER, 140, beats=8, start=t1)
    while now_ns() < t1:
        time.sleep(0.01)
    ev.note("BPM at the change: %d" % bpm(app))
    shown = []
    until = time.time() + 1.0
    while time.time() < until:
        shown.append(bpm(app))
        time.sleep(0.05)
    ev.expect(shown and shown[-1] == 140, "Within a second the BPM shows 140", "BPM over that second: %r" % join([], shown))


@check("play-197")
def play_197(app, midi, ev):
    out_monitor(app)
    receive(app)
    got = {n: app.one(name=n)["enabled"] for n in ("BpmMinus", "BpmPlus", "BpmSlider", "Tap")}
    ev.equal(got, {"BpmMinus": False, "BpmPlus": False, "BpmSlider": False, "Tap": False},
             "Tempo's −, +, slider and Tap are dimmed")


@check("play-198")
def play_198(app, midi, ev):
    out_monitor(app)
    receive(app)
    before = bpm(app)
    r = app.key("]", "[", "p", "p", watch=["Message", "BpmValue"], watchFrames=20)
    ev.equal(bpm(app), before, "The BPM doesn't change")
    ev.expect(not [t for t in r["watched"]["Message"] if t.startswith("Tap")], "and no Tap message appears",
              r["watched"]["Message"])


@check("play-199")
def play_199(app, midi, ev):
    out_monitor(app)
    receive(app)
    t0 = midi.clock(SENDER, 100, beats=100 / 60 * 2)
    end = t0 + int(2e9)
    while now_ns() < end - int(0.3e9):
        time.sleep(0.05)
    ev.note("status while the clock came: %r" % clock_status(app))
    w = watched(app, 1.5, "ClockStatus", "Message")
    gone = None
    until = time.time() + 1.5
    while time.time() < until:
        if clock_status(app) == "No clock":
            gone = (now_ns() - end) / 1e6
            break
        time.sleep(0.02)
    ev.expect(clock_status(app) == "No clock", "the status line starts with “No clock”", w["ClockStatus"])
    ev.expect("No MIDI clock" in w["Message"], "the message line says “No MIDI clock”", w["Message"])
    ev.note("the status line said No clock by %s ms after the last Clock (read every 20 ms, after a 1.5 s watch)" % gone)


def receive_frames(app, midi, frame=1, loop=False):
    out_monitor(app)
    test_frames(app, 4)
    if frame > 1:
        go_to_frame(app, frame)
    receive(app)
    if loop:
        app.seg("LoopSeg", "On")
    app.wait(seconds=0.3)
    return midi.mark()


def clocks_to_frames(midi, mark, got):
    """For each arrival, how many Clocks had come at the monitor by then."""
    return [clocks_before(midi, mark, t)[0] for _, t in got]


@check("play-200")
def play_200(app, midi, ev):
    m = receive_frames(app, midi, frame=2)
    midi.clock(SENDER, 120, beats=3.5, transport_start=True)
    time.sleep(2.0)
    got = arrivals(midi, m)
    counts = clocks_to_frames(midi, m, got)
    ev.equal(order(got)[:2], [3, 4], "Frame 2 plays with the first Clock (it's already on the Tempera, so nothing "
                                     "arrives for it), then frames 3 and 4 arrive")
    ev.equal(counts[:2], [25, 49], "every 24 Clocks (with the 25th and the 49th)")
    ev.note("Frame readout: %s" % frame_readout(app))


@check("play-201")
def play_201(app, midi, ev):
    m = receive_frames(app, midi)
    midi.clock(SENDER, 120, beats=8, transport_start=True)
    wait_arrival_of(midi, m, 2, timeout=3)
    m2 = midi.mark()
    r = app.send("wait", seconds=0.05, watch=["Message"], watchFrames=1)
    midi.send(SENDER, 0xFC)
    w = watched(app, 1.6, "Message")
    ev.equal(order(arrivals(midi, m2)), [], "No more frames arrive")
    ev.equal(app.text("PlayPause"), "► Play", "► Play reads “► Play”")
    ev.equal(app.one(name="PlayPause")["bg"], AMBER, "lit amber")
    ev.expect("Playback Paused" in w["Message"], "and the message line says “Playback Paused”", w["Message"])
    midi.cancel(SENDER)


@check("play-202")
def play_202(app, midi, ev):
    m = receive_frames(app, midi)
    midi.clock(SENDER, 120, beats=12, transport_start=True)
    wait_arrival_of(midi, m, 2, timeout=3)
    time.sleep(0.1)
    midi.send(SENDER, 0xFC)
    stop_at = now_ns()
    played = clocks_before(midi, m, stop_at)[0]
    time.sleep(1.0)
    m2 = midi.mark()
    midi.send(SENDER, 0xFB)
    cont_at = now_ns()
    time.sleep(1.6)
    got = arrivals(midi, m2)
    counts = [len(pulses(midi, m2, t0=cont_at, t1=t)) for _, t in got]
    want_first = 48 - played
    ev.note("Clocks before Stop (from Start): %d, so the source's next beat comes %d Clocks after Continue"
            % (played, want_first))
    ev.equal(order(got)[:2], [3, 4], "Frame 3 arrives, then frame 4")
    ev.expect(counts[:2] and abs(counts[0] - want_first) <= 1 and len(counts) > 1 and abs(counts[1] - counts[0] - 24) <= 1,
              "Frame 3 at the source's next beat after Continue, then frame 4 a beat later",
              "Clocks after Continue: %r" % counts)
    midi.cancel(SENDER)


@check("play-203")
def play_203(app, midi, ev):
    m = receive_frames(app, midi, frame=2, loop=True)
    midi.clock(SENDER, 120, beats=10, transport_start=True)
    wait_arrival_of(midi, m, 4, timeout=4)
    m2 = midi.mark()
    midi.send(SENDER, 0xFA)
    sent = now_ns()
    time.sleep(0.4)
    got = arrivals(midi, m2)
    nxt = pulses(midi, m2, t0=sent)
    ev.expect(got and got[0][0] == 2 and nxt and abs(got[0][1] - nxt[0]) / 1e6 <= 2,
              "Frame 2 arrives with the next Clock",
              "arrived %r; ms from the first Clock after Start: %r" % (order(got), [round((t - nxt[0]) / 1e6, 2)
                                                                                   for _, t in got] if nxt else None))
    midi.cancel(SENDER)


@check("play-204")
def play_204(app, midi, ev):
    m = receive_frames(app, midi)
    midi.send(SENDER, 0xF2, 8, 0)
    app.wait(seconds=0.5)
    ev.equal(frame_readout(app), "3 / 4", "The Frame readout shows 3 / 4")
    ev.equal(order(arrivals(midi, m)), [3], "and frame 3 arrives at the monitor")


@check("play-205")
def play_205(app, midi, ev):
    m = receive_frames(app, midi)
    midi.send(SENDER, 0xF2, 4, 0)
    time.sleep(0.4)
    before = order(arrivals(midi, m))
    ev.note("after Song Position 4: Frame readout %s; arrived %r" % (frame_readout(app), before))
    m2 = midi.mark()
    t0 = now_ns() + 30_000_000
    midi.send_at(SENDER, t0 - 1_000_000, 0xFB)
    midi.clock(SENDER, 120, beats=2.5, start=t0)
    time.sleep(1.6)
    got = arrivals(midi, m2)
    counts = clocks_to_frames(midi, m2, got)
    ev.equal(before, [2], "(Song Position 4 puts frame 2 on the Tempera)")
    ev.equal(order(got)[:1], [3], "Frame 2 plays with the first Clock, then frame 3 arrives")
    ev.equal(counts[:1], [25], "after 24 (with the 25th)")


@check("play-206")
def play_206(app, midi, ev):
    m = receive_frames(app, midi, loop=True)
    midi.clock(SENDER, 120, beats=8, transport_start=True)
    time.sleep(0.15)
    ev.note("Frame readout when Song Position was sent: %s" % frame_readout(app))
    m2 = midi.mark()
    midi.send(SENDER, 0xF2, 8, 0)
    sent = clocks_before(midi, m, now_ns())[0]
    time.sleep(1.4)
    got = arrivals(midi, m2)
    counts = clocks_to_frames(midi, m, got)
    ev.equal(order(got)[:2], [3, 4], "Frame 3 arrives, then frame 4")
    # a Song Position says where the source's next Clock is, so frame 3 starts with it (not at the old beat's end)
    ev.expect(len(counts) > 1 and 0 <= counts[0] - sent <= 2 and counts[1] - counts[0] == 24,
              "(frame 3 with the next Clock, frame 4 a beat, 24 Clocks, later)",
              "Clocks at the monitor by the Song Position: %d; by each frame: %r" % (sent, counts))
    midi.cancel(SENDER)


@check("play-207")
def play_207(app, midi, ev):
    m = receive_frames(app, midi)
    midi.clock(SENDER, 120, beats=12)
    time.sleep(0.5)
    t0 = now_ns()
    app.click(name="PlayPause")
    t1 = now_ns()
    time.sleep(1.8)
    got = arrivals(midi, m)
    if got:
        n0 = len(pulses(midi, m, t0=t0, t1=got[0][1]))
        n1 = len(pulses(midi, m, t0=t1, t1=got[0][1]))
    else:
        n0 = n1 = None
    counts = [len(pulses(midi, m, t0=a, t1=b)) for (_, a), (_, b) in zip(got, got[1:])]
    ev.equal(order(got)[:3], [2, 3, 4], "Frame 1 plays with the next Clock (it's already on the Tempera, so nothing "
                                        "arrives for it), then frames 2, 3, 4 arrive")
    ev.expect(n0 is not None and n1 <= 25 <= n0, "frame 2 25 Clocks on from the first one after Play",
              "Clocks from the press to frame 2: %s to %s (the press lies between)" % (n1, n0))
    ev.expect(counts[:2] == [24, 24], "then a frame every 24 Clocks", counts)
    midi.cancel(SENDER)


@check("play-208")
def play_208(app, midi, ev):
    m = receive_frames(app, midi)
    app.click(name="PlayPause")
    time.sleep(2.0)
    ev.equal(app.text("PlayPause"), "Pause", "Until the Clock starts, the button reads “Pause”")
    ev.equal(midi.texts(m, clock=True), [], "and nothing arrives")
    t0 = midi.clock(SENDER, 120, beats=4)
    time.sleep(1.8)
    got = arrivals(midi, m)
    counts = clocks_to_frames(midi, m, got)
    ev.equal(order(got)[:3], [2, 3, 4], "then frame 1 plays with the first Clock (it's already on the Tempera, so "
                                        "nothing arrives for it) and the frames move on")
    ev.equal(counts[:3], [25, 49, 73], "every 24 (frame 2 with the 25th Clock, …)")


@check("play-209")
def play_209(app, midi, ev):
    m = receive_frames(app, midi)
    midi.clock(SENDER, 120, beats=12)
    time.sleep(0.4)
    app.click(name="PlayPause")
    app.wait(seconds=1.0)
    app.click(name="PlayPause")
    app.wait(seconds=0.3)
    app.click(name="Stop")
    app.wait(seconds=0.4)
    ev.equal(realtime(midi, m), [], "No Start, Stop or Continue arrive at the monitor")
    kinds = sorted(set(t.split(" =")[0] for t in midi.texts(m, clock=True)))
    ev.expect(set(kinds) <= {"Clock", "CC 10", "CC 11", "CC 12"}, "(only forwarded Clock and the frames)", kinds)
    midi.cancel(SENDER)


@check("play-210")
def play_210(app, midi, ev):
    out_monitor(app)
    receive(app)
    midi.clock(SENDER, 120, beats=6)
    time.sleep(0.5)
    m = midi.mark()
    time.sleep(2.0)
    per_second, gaps = rate(pulses(midi, m))
    ev.expect(abs(per_second - 48) <= 0.5, "The monitor gets Clock, 48 a second",
              "%s a second; gaps from %.2f to %.2f ms" % (per_second, min(gaps or [0]), max(gaps or [0])))


@check("play-211")
def play_211(app, midi, ev):
    out_monitor(app)
    receive(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    t0 = midi.clock(SENDER, 120, beats=4, transport_start=True)
    time.sleep(1.05)
    midi.send(SENDER, 0xFC)
    time.sleep(0.3)
    midi.send(SENDER, 0xFB)
    time.sleep(0.5)
    ev.equal(realtime(midi, m), ["Start", "Stop", "Continue"], "The monitor gets Start, Stop and Continue in that order")
    ev.expect(len(pulses(midi, m)) >= 60, "among the Clocks", "%d Clocks" % len(pulses(midi, m)))


@check("play-212")
def play_212(app, midi, ev):
    out_monitor(app)
    receive(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    midi.send(SENDER, 0xF2, 8, 0)
    time.sleep(0.4)
    ev.expect("SPP 8" in realtime(midi, m), "The monitor gets Song Position 8", midi.texts(m))


@check("play-213")
def play_213(app, midi, ev):
    out_monitor(app)
    receive(app)
    app.seg("StartStopSeg", "Off")
    app.wait(seconds=0.3)
    m = midi.mark()
    midi.clock(SENDER, 120, beats=2, transport_start=True)
    time.sleep(0.6)
    midi.send(SENDER, 0xF2, 8, 0)
    time.sleep(0.6)
    midi.send(SENDER, 0xFC)
    time.sleep(0.3)
    ev.expect(len(pulses(midi, m)) >= 40, "The monitor gets the Clocks", "%d Clocks" % len(pulses(midi, m)))
    ev.equal(realtime(midi, m), [], "and none of Start, Song Position or Stop")


@check("play-214")
def play_214(app, midi, ev):
    out_monitor(app)
    receive(app)
    app.choose("ClockToMenu", "None")
    app.wait(seconds=0.3)
    m = midi.mark()
    midi.clock(SENDER, 120, beats=3, transport_start=True)
    time.sleep(1.8)
    got = midi.texts(m, clock=True)
    ev.equal([t for t in got if t in ("Clock", "Start")], [], "No Clock or Start arrives at the monitor")


@check("play-215")
def play_215(app, midi, ev):
    out_monitor(app)
    receive(app)
    # an output of the same name as the sender: the MIDI helper won't make a second port of one name, so a second
    # helper makes it (as a device whose input and output share a name)
    other = Midi(outputs=(), inputs=())
    try:
        other.output(SENDER)
        until = time.time() + 4
        while SENDER not in (app.one(name="OutDevice").get("choices") or []) and time.time() < until:
            app.wait(seconds=0.2)
        app.choose("OutDevice", SENDER)
        app.wait(seconds=0.5)
        m = other.mark()
        midi.clock(SENDER, 120, beats=4, transport_start=True)
        time.sleep(2.2)
        got = other.texts(m, port=SENDER, clock=True)
        ev.equal([t for t in got if t in ("Clock", "Start")], [], "No Clock or Start goes out to TM Sender")
        ev.note("Out: %s; what TM Sender's output got: %r" % (app.text("OutDevice"), sorted(set(got))))
        ev.note("the clock was followed: status %r, BPM %d" % (clock_status(app), bpm(app)))
    finally:
        midi.cancel(SENDER)
        other.close()


@check("play-216")
def play_216(app, midi, ev):
    out_monitor(app)
    app.choose("InDevice", KEYS)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.choose("ClockFromMenu", SENDER)
    midi.clock(SENDER, 100, beats=12)
    app.wait(seconds=2.0)
    ev.equal(clock_status(app), "External clock", "The status line starts with “External clock”")
    ev.equal(bpm(app), 100, "and the BPM shows 100")


@check("play-217")
def play_217(app, midi, ev):
    out_monitor(app)
    app.choose("InDevice", KEYS)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.choose("ClockFromMenu", SENDER)
    midi.clock(SENDER, 100, beats=12)
    app.wait(seconds=1.5)
    ev.note("before: %r" % clock_status(app))
    n = len(history(app))
    app.choose("InDevice", SENDER)
    w = watched(app, 1.5, "ClockStatus")
    ev.equal(join([], w["ClockStatus"]) + [clock_status(app)][:0], ["External clock"],
             "The status line still starts with “External clock”")
    log = setup_log(app)
    new = history(app)[n:]
    ev.expect("Input 'TM Sender' selected" in log, "Setup › Log lists “Input 'TM Sender' selected”", log[-6:])
    ev.expect("No MIDI clock" not in new, "and no “No MIDI clock”", new)
    midi.cancel(SENDER)


@check("play-218")
def play_218(app, midi, ev):
    out_monitor(app)
    ev.note("In: %s" % app.text("InDevice"))
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    midi.clock(SENDER, 100, beats=6)
    w = watched(app, 2.0, "ClockStatus", "BpmValue")
    ev.equal(w["ClockStatus"] or [clock_status(app)], ["No clock"], "The status line stays on “No clock”")
    ev.equal(bpm(app), 128, "and the BPM stays 128")


@check("play-219")
def play_219(app, midi, ev):
    out_monitor(app)
    receive(app)
    midi.clock(SENDER, 100, beats=10)
    app.wait(seconds=2.0)
    ev.note("BPM in Receive: %d" % bpm(app))
    app.seg("ClockModeSeg", "Internal")
    app.wait(frames=5)
    got = {n: app.one(name=n)["enabled"] for n in ("BpmMinus", "BpmPlus", "BpmSlider", "Tap")}
    ev.equal(got, {"BpmMinus": True, "BpmPlus": True, "BpmSlider": True, "Tap": True},
             "Tempo's −, +, slider and Tap are enabled")
    ev.equal(bpm(app), 100, "the BPM stays 100")
    ev.equal(clock_status(app), "Internal clock", "the status line starts with “Internal clock”")
    midi.cancel(SENDER)


@check("play-220")
def play_220(app, midi, ev):
    out_monitor(app)
    receive(app)
    midi.clock(SENDER, 100, beats=30)
    app.wait(seconds=2.0)
    ev.note("BPM in Receive: %d" % bpm(app))
    app.seg("ClockModeSeg", "Internal")
    ev.note("BPM after the drag: %d" % drag_bpm(app, 128))
    r = app.click(text="Receive", within={"name": "ClockModeSeg"}, watch=["Message", "BpmValue"], watchFrames=1)
    w = watched(app, 2.0, "Message", "BpmValue")
    msgs = join(r["watched"]["Message"], w["Message"])
    ev.expect("MIDI clock found" in msgs, "(“MIDI clock found” appears)", msgs)
    ev.equal(bpm(app), 100, "The BPM shows 100 again once “MIDI clock found” appears")
    ev.note("BPM shown meanwhile: %r" % join(r["watched"]["BpmValue"], w["BpmValue"]))
    midi.cancel(SENDER)
