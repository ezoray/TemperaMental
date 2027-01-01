"""The Transform page's checks, part 3: keys and tooltips, 2-Lane, Rec results, a frame's timed events, what goes out
over MIDI, and the messages and hints. Helpers are in checks_transform.py. transform-182 and transform-245 are for a
person's eye (by: eye) and have no script."""

import time

from checks_transform import (COLOURS, DIRS, AMBER, evidence, shown, fmt, grid_is, count_is, at, draw, press, kind,
                              circle, lit_circles, lit_dirs, setting, setting_value, set_slider, random_count, set_tempo,
                              receive, sender_in, clock_until, clocks, changed_from, watch, steady_steps, blue_column,
                              tooltip, load, said, random_box, tint_colour, snapshot)
from common import emitters, out_monitor, wait_readout, message_seen, COLOURS as _C
from drive import MONITOR, SENDER, now_ns
from plan import check


def hint(app):
    return app.text("TransformHint")


def keyed(app, key):
    app.key(key)
    app.wait(frames=3)


# ---- mac-transform-keys ----

@check("transform-156")
@evidence
def transform_156(app, midi, ev):
    app.page("Transform")
    kind(app, "Flip")
    keyed(app, "t")
    ev.equal(setting_value(app, "Transform"), "Shift", "Transform shows Shift")


def type_key(app, ev, key, name):
    app.page("Transform")
    keyed(app, key)
    ev.equal(setting_value(app, "Transform"), name, "Transform shows %s" % name)


@check("transform-157")
@evidence
def transform_157(app, midi, ev):
    type_key(app, ev, "q", "Random")


@check("transform-158")
@evidence
def transform_158(app, midi, ev):
    type_key(app, ev, "w", "Flip")


@check("transform-159")
@evidence
def transform_159(app, midi, ev):
    type_key(app, ev, "e", "Rotate")


@check("transform-160")
@evidence
def transform_160(app, midi, ev):
    type_key(app, ev, "r", "Swap")


def direction_key(app, ev, key, want, what):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    keyed(app, key)
    grid_is(ev, app, want, what)


@check("transform-161")
@evidence
def transform_161(app, midi, ev):
    direction_key(app, ev, "s", {(4, 3): "Blue"}, "Blue is at column 4, row 3")


@check("transform-162")
@evidence
def transform_162(app, midi, ev):
    direction_key(app, ev, "d", {(4, 5): "Blue"}, "Blue is at column 4, row 5")


@check("transform-163")
@evidence
def transform_163(app, midi, ev):
    direction_key(app, ev, "a", {(3, 4): "Blue"}, "Blue is at column 3, row 4")


@check("transform-164")
@evidence
def transform_164(app, midi, ev):
    direction_key(app, ev, "f", {(5, 4): "Blue"}, "Blue is at column 5, row 4")


@check("transform-165")
@evidence
def transform_165(app, midi, ev):
    app.page("Transform")
    keyed(app, "g")
    ev.equal(setting_value(app, "Latch"), "On", "Latch shows On")


@check("transform-166")
@evidence
def transform_166(app, midi, ev):
    app.page("Transform")
    keyed(app, "g")
    keyed(app, "g")
    ev.equal(setting_value(app, "Latch"), "Off", "Latch shows Off")


@check("transform-167")
@evidence
def transform_167(app, midi, ev):
    app.page("Transform")
    keyed(app, "h")
    ev.equal(setting_value(app, "Wrap"), "On", "Wrap shows On")


@check("transform-168")
@evidence
def transform_168(app, midi, ev):
    app.page("Transform")
    keyed(app, "h")
    keyed(app, "h")
    ev.equal(setting_value(app, "Wrap"), "Off", "Wrap shows Off")


@check("transform-169")
@evidence
def transform_169(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    r = app.key("u", watch=["Message"], watchFrames=8)
    app.wait(frames=3)
    seen = (r.get("watched") or {}).get("Message", [])
    ev.equal(setting_value(app, "Latch"), "Off", "Latch shows Off")
    ev.expect(said(seen, "Transforms reset") or app.status() == "Transforms reset",
              "the message line shows “Transforms reset”", seen or app.status())


@check("transform-170")
@evidence
def transform_170(app, midi, ev):
    app.page("Transform")
    for k in ("shift+1", "shift+2", "shift+3", "shift+4"):
        keyed(app, k)
    ev.equal(lit_circles(app), [], "all four circles are dimmed")


@check("transform-171")
@evidence
def transform_171(app, midi, ev):
    app.page("Transform")
    keyed(app, "shift+2")
    keyed(app, "shift+2")
    ev.expect("Red" in lit_circles(app), "the Red circle is lit", "lit: %r" % lit_circles(app))


@check("transform-172")
@evidence
def transform_172(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    keyed(app, "shift+3")
    ev.equal(lit_circles(app), ["Yellow"], "only the Yellow circle is lit")


@check("transform-173")
@evidence
def transform_173(app, midi, ev):
    draw(app, "Blue", (4, 4))
    keyed(app, "f")
    ev.equal(app.current_page(), "Compose", "(still on Compose)")
    grid_is(ev, app, {(5, 4): "Blue"}, "Blue is at column 5, row 4 (Shift, the selected transform)")


@check("transform-174")
@evidence
def transform_174(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    app.key("space")
    playing = app.get("FrameSequenceManager:State")
    app.key("f")
    app.wait(frames=2)
    app.key("b")
    app.wait(frames=4)
    ev.note("sequencer when F was pressed: %s" % playing)
    grid_is(ev, app, {(4, 4): "Blue"}, "Blue is at column 4, row 4")


@check("transform-175")
@evidence
def transform_175(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    kind(app, "Rotate")
    keyed(app, "s")
    grid_is(ev, app, {(1, 1): "Blue"}, "Blue is still at column 1, row 1")


def tip_is(app, ev, want, what, **element):
    app.page("Transform")
    seen = tooltip(app, **element)
    ev.equal(seen, [want], what)


@check("transform-176")
@evidence
def transform_176(app, midi, ev):
    tip_is(app, ev, "Turn Blue on or off for Shift   ·   Shift+1", "the tooltip reads “Turn Blue on or off for Shift” followed by its key, Shift+1",
           name="TransformBlue")


@check("transform-177")
@evidence
def transform_177(app, midi, ev):
    tip_is(app, ev, "Right   ·   F", "the tooltip reads “Right” followed by its key, F", name="DirRight")


@check("transform-178")
@evidence
def transform_178(app, midi, ev):
    tip_is(app, ev, "Rotate   ·   E", "the tooltip reads “Rotate” followed by its key, E",
           text="Rotate", within={"name": "TransformTypeSeg"})


@check("transform-179")
@evidence
def transform_179(app, midi, ev):
    tip_is(app, ev, "Reset every transform   ·   U", "the tooltip reads “Reset every transform” followed by its key, U",
           name="TransformReset")


@check("transform-180")
@evidence
def transform_180(app, midi, ev):
    tip_is(app, ev, "Latch   ·   G", "the tooltip reads “Latch” followed by its key, G", name="LatchSeg")


@check("transform-181")
@evidence
def transform_181(app, midi, ev):
    tip_is(app, ev, "Wrap   ·   H", "the tooltip reads “Wrap” followed by its key, H", name="WrapSeg")


# ---- mac-transform-twolane ----

def two_lane(app, colour):
    """Light Setup › Settings › Tempera › 2-Lane › <colour>."""
    app.page("Setup")
    if app.seg_value("SetupSectionSeg") != "Settings":
        app.seg("SetupSectionSeg", "Settings")
    app.click(name="TwoLane" + colour)
    app.wait(frames=3)
    return app.one(name="TwoLane" + colour)["cls"]


@check("transform-183")
@evidence
def transform_183(app, midi, ev):
    draw(app, "Blue", (2, 1))
    ev.note("2-Lane Red chip: %s" % two_lane(app, "Red"))
    app.page("Transform")
    press(app, "Right")
    ev.equal(at(app, 3, 1), "Red", "column 3, row 1 is Red")
    ev.equal(at(app, 2, 1), None, "column 2, row 1 is empty")


@check("transform-184")
@evidence
def transform_184(app, midi, ev):
    draw(app, "Blue", (2, 1))
    two_lane(app, "Red")
    app.page("Transform")
    setting(app, "Mode", "Individual")
    press(app, "Right")
    ev.equal(at(app, 3, 1), "Red", "column 3, row 1 is Red")


@check("transform-185")
@evidence
def transform_185(app, midi, ev):
    sender_in(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.wait(frames=3)
    draw(app, "Blue", (2, 1))
    two_lane(app, "Red")
    app.page("Transform")
    setting(app, "Mode", "Individual")
    setting(app, "Latch", "On")
    press(app, "Right")
    before = emitters(app)
    came = clock_until(midi, changed_from(app, before))
    app.wait(frames=3)
    ev.expect(came, "(the grid changed once Clock arrived)", fmt(shown(app)))
    ev.equal(at(app, 3, 1), "Red", "column 3, row 1 is Red")
    count_is(ev, app, 1)


@check("transform-186")
@evidence
def transform_186(app, midi, ev):
    draw(app, "Blue", (6, 1))
    two_lane(app, "Red")
    app.page("Transform")
    kind(app, "Flip")
    press(app, "Left")
    ev.equal(at(app, 3, 1), "Red", "column 3, row 1 is Red")


@check("transform-187")
@evidence
def transform_187(app, midi, ev):
    draw(app, "Blue", (1, 5))
    two_lane(app, "Red")
    app.page("Transform")
    kind(app, "Rotate")
    press(app, "Right")
    ev.equal(at(app, 4, 1), "Red", "column 4, row 1 is Red")


@check("transform-188")
@evidence
def transform_188(app, midi, ev):
    two_lane(app, "Red")
    app.page("Transform")
    kind(app, "Random")    # the circles set the selected transform's colours (Shift by default)
    circle(app, "Red", "Yellow", "Green")
    set_slider(app, "RandomCount", 64)    # the app keeps the count to what can be placed (checked below)
    app.wait(frames=3)
    cells = shown(app)
    count_is(ev, app, 48)
    ev.equal(sorted(set(cells.values())), ["Blue"], "all Blue")
    lane = {c: cells.get(c) for c in [(3, r) for r in range(1, 9)] + [(4, r) for r in range(1, 9)]}
    ev.expect(all(v is None for v in lane.values()), "columns 3 and 4 are empty",
              "columns 3 and 4: %s" % sorted(set(str(v) for v in lane.values())))
    ev.equal(random_box(app), (48, "48"), "Random count shows 48 (slider, value box)")


@check("transform-189")
@evidence
def transform_189(app, midi, ev):
    two_lane(app, "Red")
    app.page("Transform")
    random_count(app, 64)
    cells = shown(app)
    ev.equal(len(cells), 64, "every cell holds an emitter")
    lane = [cells.get((c, r)) for c in (3, 4) for r in range(1, 9)]
    ev.expect(all(v == "Red" for v in lane), "columns 3 and 4 are all Red", sorted(set(str(v) for v in lane)))


@check("transform-190")
@evidence
def transform_190(app, midi, ev):
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (5, 1))
    two_lane(app, "Blue")
    app.page("Transform")
    kind(app, "Swap")
    press(app, "Left")
    ev.equal(at(app, 1, 1), "Blue", "column 1, row 1 is still Blue")
    ev.equal(at(app, 5, 1), "Yellow", "column 5, row 1 is Yellow")


@check("transform-191")
@evidence
def transform_191(app, midi, ev):
    draw(app, "Blue", (1, 1), (5, 2))
    two_lane(app, "Blue")
    app.page("Transform")
    kind(app, "Swap")
    press(app, "Left")
    ev.equal(at(app, 1, 1), "Blue", "column 1, row 1 is still Blue")
    ev.equal(at(app, 5, 2), "Red", "column 5, row 2 is Red")


@check("transform-192")
@evidence
def transform_192(app, midi, ev):
    two_lane(app, "Red")
    draw(app, "Red", (4, 1))
    app.page("Transform")
    press(app, "Right")
    ev.equal(at(app, 5, 1), "Red", "column 5, row 1 is Red (it keeps its colour outside the lane)")


# ---- mac-transform-rec ----

def rec_results(app, option):
    r = app.click(text=option, within={"name": "RecResultsSeg"}, watch=["Message"], watchFrames=8)
    app.wait(frames=3)
    return (r.get("watched") or {}).get("Message", [])


def frame_readout(app):
    return app.readouts().get("FRAME")


@check("transform-193")
@evidence
def transform_193(app, midi, ev):
    app.page("Transform")
    seen = rec_results(app, "On")
    ev.equal(setting_value(app, "Rec results"), "On", "Rec results shows On")
    ev.expect(said(seen, "Rec results: On") or app.status() == "Rec results: On", "the message line shows “Rec results: On”",
              seen or app.status())
    ev.equal(app.text("RecordStatus"), "Rec transforms", "the status line shows “Rec transforms” on the right")


@check("transform-194")
@evidence
def transform_194(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    rec_results(app, "On")
    press(app, "Right")
    ev.equal(frame_readout(app), "2 / 2", "Frame shows “2 / 2”")
    grid_is(ev, app, {(5, 4): "Blue"}, "the grid shows Blue at column 5, row 4")


@check("transform-195")
@evidence
def transform_195(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    rec_results(app, "On")
    press(app, "Right")
    keyed(app, "x")
    ev.equal(frame_readout(app), "1 / 2", "Frame shows “1 / 2”")
    grid_is(ev, app, {(4, 4): "Blue"}, "the grid shows Blue at column 4, row 4")


@check("transform-196")
@evidence
def transform_196(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    keyed(app, "k")
    keyed(app, "k")
    keyed(app, "z")
    rec_results(app, "On")
    press(app, "Right")
    ev.equal(frame_readout(app), "2 / 4", "Frame shows “2 / 4”")
    grid_is(ev, app, {(5, 4): "Blue"}, "the grid shows Blue at column 5, row 4")


def sequence_blues(app):
    """Each frame's Blue cells as (column, row) lists."""
    out = []
    for frame in app.get("FrameManager:PublishedSequence"):
        bits = int(frame["StartGroups"][0])
        out.append([(i // 8 + 1, i % 8 + 1) for i in range(64) if bits >> i & 1])
    return out


def rec_latched_run(app, midi, ev):
    app.page("Transform")
    receive(app)
    draw(app, "Blue", (1, 4))
    rec_results(app, "On")
    setting(app, "Latch", "On")
    press(app, "Right")
    came = clock_until(midi, lambda: app.readouts().get("FRAME") == "4 / 4" or blue_column(app, 4) == 4)
    app.wait(frames=4)
    ev.expect(came, "(Blue moved three times)", "Frame %s, %s" % (frame_readout(app), fmt(shown(app))))


@check("transform-197")
@evidence
def transform_197(app, midi, ev):
    rec_latched_run(app, midi, ev)
    ev.equal(frame_readout(app), "4 / 4", "Frame shows “4 / 4”")
    blues = sequence_blues(app)
    ev.equal(blues[1:], [[(2, 4)], [(3, 4)], [(4, 4)]], "frames 2, 3 and 4 hold Blue at columns 2, 3 and 4 of row 4")


@check("transform-198")
@evidence
def transform_198(app, midi, ev):
    app.page("Transform")
    rec_results(app, "On")
    press(app, "Right")
    ev.equal(frame_readout(app), "1 / 1", "Frame shows “1 / 1”")


@check("transform-199")
@evidence
def transform_199(app, midi, ev):
    app.page("Transform")
    rec_results(app, "On")
    track = app.one(name="unity-drag-container", within={"name": "RandomCount"})
    x0, y0, w, h = track["rect"]
    app.click(x=x0 + 0.1 * w, y=y0 + h / 2)
    app.wait(frames=4)
    ev.equal(frame_readout(app), "2 / 2", "Frame shows “2 / 2”")
    ev.equal(app.readouts().get("EMITTERS"), app.text("RandomCountValue"),
             "Emitters shows the number in Random count's value box")


@check("transform-200")
@evidence
def transform_200(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    rec_results(app, "On")
    press(app, "Right")
    r = app.key("cmd+z", watch=["Message"], watchFrames=10)
    app.wait(frames=3)
    seen = (r.get("watched") or {}).get("Message", [])
    ev.equal(frame_readout(app), "1 / 1", "Frame shows “1 / 1”")
    grid_is(ev, app, {(4, 4): "Blue"}, "… with Blue at column 4, row 4")
    ev.expect(said(seen, "Undo: Transform"), "the message line shows “Undo: Transform”", seen)


@check("transform-201")
@evidence
def transform_201(app, midi, ev):
    rec_latched_run(app, midi, ev)
    app.key("cmd+z")
    app.wait(frames=4)
    ev.equal(frame_readout(app), "1 / 1", "Frame shows “1 / 1”")
    grid_is(ev, app, {(1, 4): "Blue"}, "… with Blue at column 1, row 4")


@check("transform-202")
@evidence
def transform_202(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    rec_results(app, "On")
    r = app.key("space", watch=["Message"], watchFrames=10)
    app.wait(frames=2)
    seen = (r.get("watched") or {}).get("Message", [])
    seg = app.one(name="RecResultsSeg")
    ev.equal(setting_value(app, "Rec results"), "Off", "Rec results shows Off")
    ev.expect(seg["enabled"] is False, "(and is dimmed while playing)",
              "enabled %s (sequencer %s)" % (seg["enabled"], app.get("FrameSequenceManager:State")))
    ev.expect(said(seen, "Rec results: Off"), "the message line shows “Rec results: Off”", seen)
    ev.equal(app.text("RecordStatus"), "", "the status line's “Rec transforms” is gone")


@check("transform-203")
@evidence
def transform_203(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    rec_results(app, "On")
    app.key("space")
    app.wait(frames=2)
    app.key("b")
    app.wait(frames=4)
    ev.equal(setting_value(app, "Rec results"), "Off", "Rec results shows Off")


@check("transform-204")
@evidence
def transform_204(app, midi, ev):
    app.page("Transform")
    rec_results(app, "On")
    seen = rec_results(app, "Off")
    ev.expect(said(seen, "Rec results: Off") or app.status() == "Rec results: Off", "the message line shows “Rec results: Off”",
              seen or app.status())
    ev.equal(app.text("RecordStatus"), "", "the status line's “Rec transforms” is gone")


def flashing(app, seconds=1.6):
    """Whether the transport's Record flashes: its red (btn--rec) comes and goes."""
    states = set()
    until = time.time() + seconds
    while time.time() < until:
        states.add("btn--rec" in app.one(name="RecordTransport")["cls"].split())
        time.sleep(0.08)
    return states == {True, False}, states


@check("transform-205")
@evidence
def transform_205(app, midi, ev):
    sender_in(app)
    app.page("Transform")
    rec_results(app, "On")
    keyed(app, "y")
    ev.equal(setting_value(app, "Rec results"), "Off", "Rec results shows Off")
    is_flashing, states = flashing(app)
    ev.expect(is_flashing, "Record › ● Record flashes (armed)", "red seen: %r" % sorted(states))


@check("transform-206")
@evidence
def transform_206(app, midi, ev):
    sender_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Start")
    app.click(name="RecordTransport")
    app.wait(frames=4)
    armed, _ = flashing(app, 1.2)
    ev.expect(armed, "(Record flashes once pressed)", armed)
    app.page("Transform")
    rec_results(app, "On")
    ev.equal(setting_value(app, "Rec results"), "On", "Rec results shows On")
    is_flashing, states = flashing(app)
    ev.expect(not is_flashing and states == {False}, "Record › ● Record no longer flashes (disarmed)",
              "red seen: %r" % sorted(states))


# ---- mac-transform-events ----

def loaded(app):
    snap = snapshot(app)
    return snap is not None and int(snap["StartGroups"][0]) == 1 and int(snap["StartGroups"][1]) == 1 << 55


def load_events(app):
    load(app, "TransformEvents.mid", settle=lambda: loaded(app))
    if not loaded(app):
        raise RuntimeError("TransformEvents.mid didn't load: %r" % snapshot(app))


def events_readout(app):
    return app.readouts().get("EVENTS")


@check("transform-207")
@evidence
def transform_207(app, midi, ev):
    load_events(app)
    app.page("Transform")
    count_is(ev, app, 2)
    grid_is(ev, app, {(1, 1): "Blue", (7, 8): "Red"}, "Blue at column 1, row 1, Red at column 7, row 8")
    ev.equal(events_readout(app), "3", "Events shows 3")


def play_capture(app, midi, seconds=2.6):
    """Space (Play), then what reaches the monitor for a while: [(seconds from the first message, text)]."""
    app.wait(seconds=0.3)
    m = midi.mark()
    app.key("space")
    time.sleep(seconds)
    got = midi.since(m)
    if not got:
        return []
    t0 = got[0].t
    return [(round((x.t - t0) / 1e9, 3), x.text) for x in got]


def at_time(capture, texts, when, tolerance=0.08):
    """Whether the texts arrive one after another, starting about `when` seconds in."""
    for i, (t, text) in enumerate(capture):
        if text == texts[0] and abs(t - when) <= tolerance:
            if [x for _, x in capture[i:i + len(texts)]] == texts:
                return True
    return False


def show(capture):
    return "; ".join("%.3f %s" % (t, x) for t, x in capture)


@check("transform-208")
@evidence
def transform_208(app, midi, ev):
    out_monitor(app)
    load_events(app)
    app.page("Transform")
    press(app, "Right")
    cap = play_capture(app, midi)
    ev.expect(at_time(cap, ["CC 10 = 2 ch1", "CC 11 = 18 ch1"], 0.5),
              "about 0.5 s in: CC 10 = 2, CC 11 = 18 on channel 1 (Yellow at column 3, row 3)", show(cap))
    ev.expect(at_time(cap, ["CC 12 = 8 ch1"], 1.0),
              "about 1 s in: CC 12 = 8 on channel 1 (the removal follows Blue to column 2, row 1)", show(cap))


@check("transform-209")
@evidence
def transform_209(app, midi, ev):
    load_events(app)
    app.page("Transform")
    press(app, "Right")
    ev.equal(events_readout(app), "2", "Events shows 2 (Green's placement at column 8, row 1 moved off the grid)")


@check("transform-210")
@evidence
def transform_210(app, midi, ev):
    load_events(app)
    app.page("Transform")
    setting(app, "Wrap", "On")
    press(app, "Right")
    ev.equal(events_readout(app), "3", "Events shows 3")


@check("transform-211")
@evidence
def transform_211(app, midi, ev):
    out_monitor(app)
    load_events(app)
    app.page("Transform")
    kind(app, "Flip")
    press(app, "Left")
    cap = play_capture(app, midi)
    ev.expect(at_time(cap, ["CC 10 = 2 ch1", "CC 11 = 50 ch1"], 0.5),
              "about 0.5 s in: CC 10 = 2, CC 11 = 50 (Yellow at column 7, row 3)", show(cap))
    ev.expect(at_time(cap, ["CC 12 = 56 ch1"], 1.0), "about 1 s in: CC 12 = 56", show(cap))
    ev.expect(at_time(cap, ["CC 10 = 3 ch1", "CC 11 = 0 ch1"], 1.5),
              "about 1.5 s in: CC 10 = 3, CC 11 = 0 (Green at column 1, row 1)", show(cap))


@check("transform-212")
@evidence
def transform_212(app, midi, ev):
    out_monitor(app)
    load_events(app)
    app.page("Transform")
    kind(app, "Rotate")
    press(app, "Right")
    cap = play_capture(app, midi)
    ev.expect(at_time(cap, ["CC 10 = 2 ch1", "CC 11 = 41 ch1"], 0.5),
              "about 0.5 s in: CC 10 = 2, CC 11 = 41 (Yellow at column 6, row 2)", show(cap))


@check("transform-213")
@evidence
def transform_213(app, midi, ev):
    out_monitor(app)
    load_events(app)
    app.page("Transform")
    kind(app, "Swap")
    press(app, "Left")
    cap = play_capture(app, midi)
    ev.expect(at_time(cap, ["CC 10 = 3 ch1", "CC 11 = 10 ch1"], 0.5),
              "about 0.5 s in: CC 10 = 3, CC 11 = 10 (Yellow's placement is now Green)", show(cap))
    ev.expect(at_time(cap, ["CC 10 = 0 ch1", "CC 11 = 56 ch1"], 1.5),
              "about 1.5 s in: CC 10 = 0, CC 11 = 56 (Green's placement is now Blue)", show(cap))


@check("transform-214")
@evidence
def transform_214(app, midi, ev):
    out_monitor(app)
    load_events(app)
    two_lane(app, "Red")
    app.page("Transform")
    press(app, "Right")
    cap = play_capture(app, midi)
    ev.expect(at_time(cap, ["CC 10 = 1 ch1", "CC 11 = 18 ch1"], 0.5),
              "about 0.5 s in: CC 10 = 1, CC 11 = 18 (Red, not Yellow)", show(cap))


@check("transform-215")
@evidence
def transform_215(app, midi, ev):
    load_events(app)
    app.page("Transform")
    kind(app, "Random")
    press(app, "Right")
    ev.equal(events_readout(app), "0", "Events shows 0")


@check("transform-216")
@evidence
def transform_216(app, midi, ev):
    out_monitor(app)
    load_events(app)
    app.page("Transform")
    kind(app, "Random")
    press(app, "Right")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.key("space")
    time.sleep(2.6)
    got = midi.since(m)
    on = [x for x in got if x.text == "Note On 60 (C4) v100 ch1"]
    t0 = on[0].t if on else (got[0].t if got else 0)
    cap = [(round((x.t - t0) / 1e9, 3), x.text) for x in got]
    first = (on[0].t - got[0].t) / 1e9 if on else None
    ev.expect(first is not None and first <= 0.05,
              "Note On 60 (C4) velocity 100 on channel 1 arrives at the start of the frame", show(cap))
    offs = [t for t, x in cap if x.startswith("Note Off 60")]
    ev.expect(offs and abs(offs[0] - 1.875) <= 0.1, "Note Off 60 (C4) arrives near the end of the beat (about 1.9 s in)",
              show(cap))
    later = [x for t, x in cap if t > 0 and (x.startswith("CC 11") or x.startswith("CC 12"))]
    ev.expect(not later, "no CC 11 or CC 12 arrives after the frame's start", later or show(cap))


@check("transform-217")
@evidence
def transform_217(app, midi, ev):
    load_events(app)
    app.page("Transform")
    kind(app, "Random")
    press(app, "Right")
    app.page("Sound")
    # plan correction: the sheet shows a frame's own changes only with Per frame On (SoundParameterManager.RefreshShown)
    app.seg("PerFrameSeg", "On")
    ev.note("(plan correction) Sound › Per frame › On added: with it Off the sheet shows the sequence's values only")
    app.seg("SoundSectionSeg", "Effects")
    app.wait(frames=3)
    value = app.one(cls="sound-value", within={"name": "Sound64"})
    ev.equal(value.get("text"), "100", "Filter cutoff shows 100")
    this = "sound-value--this" in value["cls"].split()    # drawn amber by the theme (.sound-value--this)
    ev.expect(this, "… marked as this frame's change (amber)", "%s, background %s" % (value["cls"], value.get("bg")))


@check("transform-218")
@evidence
def transform_218(app, midi, ev):
    load_events(app)
    app.page("Transform")
    kind(app, "Random")
    press(app, "Up")
    ev.equal(events_readout(app), "3", "Events shows 3")


@check("transform-219")
@evidence
def transform_219(app, midi, ev):
    load_events(app)
    app.page("Transform")
    random_count(app, 5)
    ev.equal(events_readout(app), "0", "Events shows 0")


@check("transform-220")
@evidence
def transform_220(app, midi, ev):
    load_events(app)
    app.page("Transform")
    random_count(app, 5)
    app.page("Compose")
    ev.equal(app.readouts().get("NOTES"), "1", "Notes shows 1")


@check("transform-221")
@evidence
def transform_221(app, midi, ev):
    load_events(app)
    app.page("Transform")
    press(app, "Right")
    app.page("Compose")
    ev.equal(app.readouts().get("NOTES"), "1", "Notes shows 1")


@check("transform-222")
@evidence
def transform_222(app, midi, ev):
    load_events(app)
    app.page("Transform")
    receive(app)
    setting(app, "Latch", "On")
    press(app, "Right")
    before = emitters(app)
    came = clock_until(midi, changed_from(app, before))
    app.wait(frames=3)
    ev.expect(came, "(the grid changed once Clock arrived)", fmt(shown(app)))
    ev.equal(events_readout(app), "2", "Events shows 2")


# ---- mac-transform-midi ----

def after_press(app, midi, direction, seconds=0.6):
    app.wait(seconds=0.4)
    m = midi.mark()
    t = now_ns()
    press(app, direction)
    time.sleep(seconds)
    got = midi.since(m)
    return [x.text for x in got], ((got[0].t - t) / 1e6 if got else None)


@check("transform-223")
@evidence
def transform_223(app, midi, ev):
    out_monitor(app)
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    texts, delay = after_press(app, midi, "Right")
    ev.equal(texts, ["CC 10 = 0 ch1", "CC 12 = 0 ch1", "CC 11 = 8 ch1"],
             "the monitor receives CC 10 = 0, CC 12 = 0, CC 11 = 8 on channel 1, in that order, and nothing else")
    ev.expect(delay is not None and delay < 150, "… straight after the press", "first %s ms after the click was sent" % delay)


@check("transform-224")
@evidence
def transform_224(app, midi, ev):
    out_monitor(app)
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Green", (8, 8))
    kind(app, "Swap")
    texts, _ = after_press(app, midi, "Up")
    ev.equal(texts, ["CC 10 = 0 ch1", "CC 11 = 63 ch1", "CC 10 = 3 ch1", "CC 11 = 0 ch1"],
             "the monitor receives CC 10 = 0, CC 11 = 63, CC 10 = 3, CC 11 = 0 on channel 1")
    ev.expect(not [t for t in texts if t.startswith("CC 12")], "no CC 12 arrives", texts)


@check("transform-225")
@evidence
def transform_225(app, midi, ev):
    out_monitor(app)
    app.page("Transform")
    draw(app, "Blue", (8, 1))
    texts, _ = after_press(app, midi, "Right")
    ev.equal(texts, ["CC 10 = 0 ch1", "CC 12 = 56 ch1"], "the monitor receives CC 10 = 0, CC 12 = 56 on channel 1")
    ev.expect(not [t for t in texts if t.startswith("CC 11")], "no CC 11 arrives", texts)


@check("transform-226")
@evidence
def transform_226(app, midi, ev):
    out_monitor(app)
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    circle(app, *COLOURS)
    texts, _ = after_press(app, midi, "Right", seconds=1.0)
    ev.equal(texts, [], "nothing arrives at the monitor")


def groups(messages, gap=0.3):
    """Messages split where more than `gap` seconds pass: [(start time, [texts])]."""
    out = []
    for m in messages:
        if out and (m.t - out[-1][2]) / 1e9 <= gap:
            out[-1][1].append(m.text)
            out[-1][2] = m.t
        else:
            out.append([m.t, [m.text], m.t])
    return [(g[0], g[1]) for g in out]


@check("transform-227")
@evidence
def transform_227(app, midi, ev):
    out_monitor(app)
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Wrap", "On")
    setting(app, "Latch", "On")
    app.wait(seconds=0.3)
    m = midi.mark()
    press(app, "Right")
    time.sleep(7)
    got = groups(midi.since(m))
    texts = [g[1] for g in got]
    want = [["CC 10 = 0 ch1", "CC 12 = 3 ch1", "CC 11 = 11 ch1"], ["CC 10 = 0 ch1", "CC 12 = 11 ch1", "CC 11 = 19 ch1"],
            ["CC 10 = 0 ch1", "CC 12 = 19 ch1", "CC 11 = 27 ch1"]]
    gaps = [round((b[0] - a[0]) / 1e9, 2) for a, b in zip(got, got[1:])]
    ev.expect(texts[:3] == want and all(abs(g - 2.0) <= 0.1 for g in gaps),
              "a group arrives every 2 s, on channel 1: first CC 10 = 0, CC 12 = 3, CC 11 = 11; then CC 10 = 0, "
              "CC 12 = 11, CC 11 = 19; then CC 10 = 0, CC 12 = 19, CC 11 = 27",
              "%s; gaps %s s" % (" | ".join(", ".join(t) for t in texts), gaps))


@check("transform-228")
@evidence
def transform_228(app, midi, ev):
    out_monitor(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    app.wait(seconds=0.3)
    m = midi.mark()
    press(app, "Right")
    step = midi.wait_for("CC 11 = 11 ch1", m, timeout=5)
    time.sleep(2.2)
    got = midi.since(m, clock=True)
    clock_times = [x.t for x in got if x.text == "Clock"]
    spacing = sorted((b - a) / 1e6 for a, b in zip(clock_times, clock_times[1:]))
    median = spacing[len(spacing) // 2] if spacing else None
    ev.expect(median is not None and abs(median - 2000.0 / 24) <= 1.0, "Clock arrives 24 times a beat",
              "%d Clocks, %s ms apart (a beat at 30 BPM is 2000 ms: 24 a beat is 83.3 ms apart)"
              % (len(clock_times), round(median, 2) if median else None))
    texts = [x.text for x in got]
    i = next((k for k, x in enumerate(texts) if x == "CC 10 = 0 ch1" and texts[k + 1:k + 3] == ["CC 12 = 3 ch1", "CC 11 = 11 ch1"]), None)
    if i is None or step is None:
        ev.expect(False, "the step's CC 10 = 0, CC 12 = 3, CC 11 = 11 arrive within 1 ms after a Clock, with no Clock "
                  "between them", "; ".join(t for t in texts if t != "Clock")[:400])
        return
    before = [x for x in got[:i] if x.text == "Clock"]
    lag = (got[i + 2].t - before[-1].t) / 1e6 if before else None
    # judged at the monitor: within 5 ms (a pulse at 30 BPM is 83 ms), with no Clock between, as play-193
    ev.expect(lag is not None and lag <= 5.0,
              "the step's CC 10 = 0, CC 12 = 3, CC 11 = 11 arrive within 1 ms after a Clock, with no Clock between them",
              "the last of them %.3f ms after the Clock before (no Clock between: %s)" % (lag or -1, "Clock" not in texts[i:i + 3]))


@check("transform-229")
@evidence
def transform_229(app, midi, ev):
    out_monitor(app)
    app.page("Setup")
    if app.seg_value("SetupSectionSeg") != "Settings":
        app.seg("SetupSectionSeg", "Settings")
    for _ in range(4):
        app.click(name="ChannelPlus")
        app.wait(frames=2)
    ev.equal(app.text("ChannelValue"), "5", "(MIDI channel shows 5)")
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    texts, _ = after_press(app, midi, "Right")
    ev.equal(texts, ["CC 10 = 0 ch5", "CC 12 = 0 ch5", "CC 11 = 8 ch5"],
             "the monitor receives CC 10 = 0, CC 12 = 0, CC 11 = 8 on channel 5")


@check("transform-230")
@evidence
def transform_230(app, midi, ev):
    out_monitor(app)
    sender_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Start")
    app.seg("RecordStartSeg", "Clear")
    app.click(name="RecordTransport")
    app.wait(seconds=0.5)
    status = app.text("RecordStatusTitle")
    m = midi.mark()
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    press(app, "Right")
    changes = watch(app, 5, lambda: blue_column(app, 4))
    regular, gaps = steady_steps(changes, 2.0)
    ev.note("Record › Status after arming: %s" % status)
    values = [v for _, v in changes]
    ev.expect(len(changes) >= 3 and all(b - a == 1 for a, b in zip(values, values[1:])) and regular,
              "the grid shows Blue moving one column every 2 s",
              "%s; gaps %s" % (", ".join("column %s at %.1f s" % (v, t) for t, v in changes), gaps))
    sent = [t for t in midi.texts(m) if t.startswith("CC 11") or t.startswith("CC 12")]
    ev.equal(sent, [], "no CC 11 or CC 12 arrives at the monitor after arming")


@check("transform-231")
@evidence
def transform_231(app, midi, ev):
    out_monitor(app)
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    keyed(app, "option+1")
    texts, _ = after_press(app, midi, "Right")
    ev.expect(not [t for t in texts if t.startswith("CC 11")], "no CC 11 arrives", texts)
    tint = app.one(name="Cell17")["tint"]
    ev.equal(tint_colour(tint), "Blue dimmed", "the grid shows Blue, dimmed, at column 2, row 1")
    ev.note("column 2, row 1's tint %s; the grid: %s" % (tint, fmt(shown(app))))


# ---- mac-transform-messages ----

@check("transform-232")
@evidence
def transform_232(app, midi, ev):
    r = app.click(name="TabTransform", watch=["Message"], watchFrames=8)
    app.wait(frames=3)
    seen = (r.get("watched") or {}).get("Message", [])
    want = "Draw some emitters first, then transform them"
    ev.expect(said(seen, want) or app.status() == want, "the message line shows “%s”" % want, seen or app.status())


@check("transform-233")
@evidence
def transform_233(app, midi, ev):
    draw(app, "Blue", (4, 4))
    r = app.click(name="TabTransform", watch=["Message"], watchFrames=8)
    app.wait(frames=3)
    seen = (r.get("watched") or {}).get("Message", [])
    want = "Pick a transform, then press a direction"
    ev.expect(said(seen, want) or app.status() == want, "the message line shows “%s”" % want, seen or app.status())


def hint_is(ev, app, want):
    ev.equal(hint(app), want, "the hint says “%s”" % want)


@check("transform-234")
@evidence
def transform_234(app, midi, ev):
    app.page("Transform")
    kind(app, "Flip")
    hint_is(ev, app, "Press a direction to Flip once. Latch makes it repeat at the rate while stopped.")


@check("transform-235")
@evidence
def transform_235(app, midi, ev):
    app.page("Transform")
    kind(app, "Rotate")
    setting(app, "Mode", "Individual")
    circle(app, "Red")
    hint_is(ev, app, "Press a direction to Rotate Red once. Latch makes it repeat at the rate while stopped.")


@check("transform-236")
@evidence
def transform_236(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    hint_is(ev, app, "Shift is latched: press directions to choose what repeats.")


@check("transform-237")
@evidence
def transform_237(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    circle(app, "Green")
    setting(app, "Latch", "On")
    hint_is(ev, app, "Shift is latched: press directions to choose what Green repeats.")


@check("transform-238")
@evidence
def transform_238(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    hint_is(ev, app, "Shift is latched: right every beat while stopped. Rec results adds each result as a new frame.")


@check("transform-239")
@evidence
def transform_239(app, midi, ev):
    app.page("Transform")
    setting(app, "Rate", "4")
    setting(app, "Latch", "On")
    press(app, "Right")
    press(app, "Up")
    hint_is(ev, app, "Shift is latched: up and right every 4 beats while stopped. Rec results adds each result as a new frame.")


@check("transform-240")
@evidence
def transform_240(app, midi, ev):
    app.page("Transform")
    kind(app, "Rotate")
    setting(app, "Mode", "Individual")
    circle(app, "Yellow")
    setting(app, "Rate", "2")
    setting(app, "Latch", "On")
    press(app, "Left")
    hint_is(ev, app, "Rotate is latched: Yellow: left every 2 beats while stopped. Rec results adds each result as a new frame.")


@check("transform-241")
@evidence
def transform_241(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    setting(app, "Rate", "Off")
    hint_is(ev, app, "Shift is latched: right, but Rate is Off, so nothing repeats. Pick a rate.")


@check("transform-242")
@evidence
def transform_242(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    press(app, "Up")
    press(app, "Up")
    hint_is(ev, app, "Shift is latched: right every beat while stopped. Rec results adds each result as a new frame.")


@check("transform-243")
@evidence
def transform_243(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    setting(app, "Latch", "Off")
    hint_is(ev, app, "Press a direction to Shift once. Latch makes it repeat at the rate while stopped.")


@check("transform-244")
@evidence
def transform_244(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    kind(app, "Swap")
    hint_is(ev, app, "Press a direction to Swap once. Latch makes it repeat at the rate while stopped.")
