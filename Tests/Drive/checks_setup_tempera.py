"""Setup › Settings › Tempera (mac-setup-tempera: MIDI channel, Control channel, 2-Lane) and Setup › Settings › App
(mac-setup-app: Max BPM, Load sends, and how Max BPM bounds the tempo elsewhere)."""

import time

from common import colour_at, emitters
from drive import MONITOR, SENDER, KEYS
from plan import check
from setup_helpers import (pick, open_settings, watched, wait_status, tooltip, bpm, history, texts_of, lit)

AMBER = "#f0a330ff"          # Studio.uss --on
PLAIN = "#666666ff"          # GridConfig DefaultBgTileColor
LANE = {"Blue": "#59668cff", "Red": "#735959ff", "Yellow": "#737359ff", "Green": "#597359ff"}   # BgTile<colour>


def header_out(app, name=MONITOR):
    pick(app, "OutDevice", name, "Header")


def header_in(app, name=SENDER):
    pick(app, "InDevice", name, "Header")


def press(app, name, times=1, watch=None):
    r = None
    for _ in range(times):
        r = app.click(name=name, watch=watch)
    app.wait(frames=2)
    return r


def away(app):
    """The pointer off the controls (so nothing is drawn hovered)."""
    app.move(name="AppTitle")


def nothing_said(app, ev, r):
    """The press changed nothing, so the status line keeps the page's hint."""
    hint = "Set these once to match your Tempera"
    ev.expect(all(t == hint for t in watched(r)) and app.status() == hint,
              "nothing is said: the status line still reads “%s”" % hint, "shown %r, now %r" % (watched(r), app.status()))


# ---- MIDI channel ----

@check("setup-36")
def setup_36(app, midi, ev):
    open_settings(app)
    r = press(app, "ChannelPlus", watch=["Message"])
    ev.equal(app.text("ChannelValue"), "2", "MIDI channel shows 2")
    want = "MIDI channel: 2"
    ev.expect(want in watched(r), "the status line reads “%s”" % want, repr(watched(r)))


@check("setup-37")
def setup_37(app, midi, ev):
    open_settings(app)
    r = press(app, "ChannelMinus", watch=["Message"])
    ev.equal(app.text("ChannelValue"), "1", "MIDI channel still shows 1")
    nothing_said(app, ev, r)


@check("setup-38")
def setup_38(app, midi, ev):
    open_settings(app)
    press(app, "ChannelPlus", 15)
    ev.equal(app.text("ChannelValue"), "16", "(it shows 16 after 15 presses)")
    press(app, "ChannelPlus")
    ev.equal(app.text("ChannelValue"), "16", "MIDI channel still shows 16")


@check("setup-39")
def setup_39(app, midi, ev):
    open_settings(app)
    app.press(name="ChannelPlus")
    app.wait(seconds=2.0)
    app.release()
    app.wait(frames=3)
    ev.equal(app.text("ChannelValue"), "2", "MIDI channel shows 2")


@check("setup-40")
def setup_40(app, midi, ev):
    header_out(app)
    open_settings(app)
    press(app, "ChannelPlus")
    ev.equal(app.text("ChannelValue"), "2", "(it shows 2)")
    app.page("Compose")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click_cell(2, 3)
    app.wait(seconds=0.5)
    got = midi.texts(m)
    on2 = [t for t in got if t.endswith("ch2")]
    ok = on2 and on2[-1] == "CC 11 = 10 ch2" and all(t in ("CC 10 = 0 ch2", "CC 11 = 10 ch2") for t in on2)
    ev.expect(ok, "the monitor receives CC 11 = 10 on channel 2, after CC 10 = 0 on channel 2 if a colour select is sent", repr(got))
    ev.expect(not any(t.endswith("ch1") for t in got), "nothing arrives on channel 1", repr(got))


@check("setup-41")
def setup_41(app, midi, ev):
    header_out(app)
    app.click(name="Hold")
    app.wait(seconds=0.3)
    open_settings(app)
    m = midi.mark()
    press(app, "ChannelPlus")
    app.wait(seconds=0.4)
    got = midi.texts(m)
    ev.equal(got, ["Note Off 60 (C4) ch1", "Note On 60 (C4) v100 ch2"],
             "the monitor receives Note Off 60 (C4) on channel 1, then Note On 60 (C4) velocity 100 on channel 2")


@check("setup-42")
def setup_42(app, midi, ev):
    header_out(app)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    press(app, "ChannelPlus", 2)
    ev.equal(app.text("ChannelValue"), "3", "(it shows 3)")
    app.wait(seconds=0.3)
    m = midi.mark()
    midi.send(KEYS, 0x90, 64, 90)
    got = midi.wait_for("Note On 64 (E4) v90 ch3", m, timeout=2)
    ev.expect(got is not None, "the monitor receives Note On 64 (E4) velocity 90 on channel 3", repr(midi.texts(m)))


@check("setup-43")
def setup_43(app, midi, ev):
    header_out(app)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.wait(seconds=0.3)
    midi.send(KEYS, 0x90, 64, 90)
    app.wait(seconds=0.3)
    press(app, "ChannelPlus")
    app.wait(seconds=0.3)
    m = midi.mark()
    midi.send(KEYS, 0x80, 64, 0)
    app.wait(seconds=0.5)
    got = midi.texts(m)
    ev.expect("Note Off 64 (E4) ch1" in got, "the monitor receives Note Off 64 (E4) on channel 1", repr(got))


@check("setup-44")
def setup_44(app, midi, ev):
    header_out(app)
    open_settings(app)
    press(app, "ChannelPlus")
    app.page("Compose")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="CanvasUp")
    app.wait(seconds=1.0)
    got = midi.wait_for("Program 0 ch2", m, timeout=1.0)
    ev.expect(got is not None, "the monitor receives Program Change 0 on channel 2", repr(midi.texts(m)))
    ev.equal(app.text("CanvasValue"), "1", "the canvas shows 1")


# ---- Control channel ----

@check("setup-45")
def setup_45(app, midi, ev):
    open_settings(app)
    r = press(app, "ControlMinus", watch=["Message"])
    ev.equal(app.text("ControlValue"), "15", "Control channel shows 15")
    want = "Control channel: 15"
    ev.expect(want in watched(r), "the status line reads “%s”" % want, repr(watched(r)))


@check("setup-46")
def setup_46(app, midi, ev):
    open_settings(app)
    r = press(app, "ControlPlus", watch=["Message"])
    ev.equal(app.text("ControlValue"), "16", "Control channel still shows 16")
    nothing_said(app, ev, r)


@check("setup-47")
def setup_47(app, midi, ev):
    open_settings(app)
    press(app, "ControlMinus", 15)
    ev.equal(app.text("ControlValue"), "1", "(it shows 1 after 15 presses)")
    press(app, "ControlMinus")
    ev.equal(app.text("ControlValue"), "1", "Control channel still shows 1")


def tempera_note(midi, note, channel=16, velocity=100):
    midi.send(SENDER, 0x90 | (channel - 1), note, velocity)


@check("setup-48")
def setup_48(app, midi, ev):
    header_in(app)
    app.wait(seconds=0.3)
    tempera_note(midi, 14)
    app.wait(seconds=0.5)
    ev.equal(colour_at(app, 2, 3), "Blue", "a Blue emitter appears at column 2, row 3 of the grid")


@check("setup-49")
def setup_49(app, midi, ev):
    header_in(app)
    open_settings(app)
    press(app, "ControlMinus")
    ev.equal(app.text("ControlValue"), "15", "(it shows 15)")
    app.wait(seconds=0.3)
    tempera_note(midi, 14, channel=16)
    app.wait(seconds=0.6)
    ev.equal(emitters(app), {}, "the grid stays empty")


@check("setup-50")
def setup_50(app, midi, ev):
    header_in(app)
    open_settings(app)
    press(app, "ControlMinus")
    app.wait(seconds=0.3)
    tempera_note(midi, 14, channel=15)
    app.wait(seconds=0.6)
    app.page("Compose")
    ev.equal(colour_at(app, 2, 3), "Blue", "a Blue emitter appears at column 2, row 3 of the grid")


@check("setup-51")
def setup_51(app, midi, ev):
    app.choose("InDevice", SENDER)
    open_settings(app)
    press(app, "ControlMinus")
    app.page("Record")
    ev.equal(app.text("CheckInText"), "Listening to TM Sender on Control channel 15",
             "Status's first line reads “Listening to TM Sender on Control channel 15”")


# ---- 2-Lane ----

COLOURS = ["Blue", "Red", "Yellow", "Green"]


@check("setup-52")
def setup_52(app, midi, ev):
    open_settings(app)
    before = app.status()
    r = press(app, "TwoLaneBlue", watch=["Message"])
    away(app)
    app.wait(frames=3)
    chips = {c: app.one(name="TwoLane" + c) for c in COLOURS}
    ev.expect(lit(chips["Blue"]) and chips["Blue"]["tint"] == AMBER and not any(lit(chips[c]) for c in COLOURS[1:]),
              "the Blue chip lights amber; Red, Yellow and Green stay unlit",
              "; ".join("%s %s %s" % (c, "lit" if lit(e) else "unlit", e["tint"]) for c, e in chips.items()))
    ev.expect(watched(r) == [before] and app.status() == before, "no message appears on the status line",
              "the status line showed %r" % watched(r))


def lane_tints(app):
    """Each column's tints of the empty cells: {column: set of tints}."""
    out = {}
    for c in range(1, 9):
        out[c] = {app.one(name="Cell%d%d" % (c - 1, 8 - r))["tint"] for r in range(1, 9)}
    return out


def lane_case(app, ev, colour):
    open_settings(app)
    press(app, "TwoLane" + colour)
    app.page("Compose")
    tints = lane_tints(app)
    lane = COLOURS.index(colour) * 2 + 1
    own = {lane, lane + 1}
    ok = all(tints[c] == {LANE[colour]} for c in own) and all(tints[c] == {PLAIN} for c in tints if c not in own)
    ev.expect(ok, "the empty cells of columns %d and %d are tinted %s-grey (%s); the other columns plain grey (%s)"
              % (lane, lane + 1, colour.lower(), LANE[colour], PLAIN),
              "; ".join("col %d %s" % (c, "/".join(sorted(t))) for c, t in tints.items()))


@check("setup-53")
def setup_53(app, midi, ev):
    lane_case(app, ev, "Blue")


@check("setup-54")
def setup_54(app, midi, ev):
    lane_case(app, ev, "Red")


@check("setup-55")
def setup_55(app, midi, ev):
    lane_case(app, ev, "Yellow")


@check("setup-56")
def setup_56(app, midi, ev):
    lane_case(app, ev, "Green")


@check("setup-57")
def setup_57(app, midi, ev):
    open_settings(app)
    press(app, "TwoLaneBlue", 2)
    away(app)
    app.page("Compose")
    chip = app.find(name="TwoLaneBlue", hidden=True)[0]
    ev.expect(not lit(chip), "the Blue chip is unlit", chip["cls"])
    tints = lane_tints(app)
    ev.expect(tints[1] == {PLAIN} and tints[2] == {PLAIN}, "columns 1 and 2 are plain grey like the rest",
              "col 1 %s, col 2 %s" % (tints[1], tints[2]))


@check("setup-58")
def setup_58(app, midi, ev):
    header_out(app)
    open_settings(app)
    press(app, "TwoLaneBlue")
    app.page("Compose")
    app.key("2")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click_cell(1, 1)
    app.wait(seconds=0.5)
    ev.equal(colour_at(app, 1, 1), "Blue", "the emitter at column 1, row 1 is Blue")
    ev.equal(midi.texts(m), ["CC 10 = 0 ch1", "CC 11 = 0 ch1"],
             "for the click, the monitor receives CC 10 = 0 (select Blue) then CC 11 = 0 on channel 1")


@check("setup-59")
def setup_59(app, midi, ev):
    app.key("2")
    app.click_cell(1, 1)
    open_settings(app)
    press(app, "TwoLaneBlue")
    app.page("Compose")
    ev.equal(colour_at(app, 1, 1), "Red", "the emitter at column 1, row 1 is still Red")


@check("setup-60")
def setup_60(app, midi, ev):
    header_in(app)
    open_settings(app)
    press(app, "TwoLaneBlue")
    app.wait(seconds=0.3)
    tempera_note(midi, 97)
    app.wait(seconds=0.1)
    tempera_note(midi, 0)
    app.wait(seconds=0.6)
    app.page("Compose")
    ev.equal(colour_at(app, 1, 1), "Blue", "a Blue emitter appears at column 1, row 1")


def help_lines(app, ev, cap, notes):
    within = {"name": "SetupSettings"}
    caps = [e.get("text") for e in app.find(cls="cap", within=within)]
    ev.expect(cap in caps, "the group is headed “%s”" % cap, repr(caps))
    labels = app.find(cls="field-label", within=within)
    shown_notes = app.find(cls="setting-note", within=within)
    for label, note in notes.items():
        l = next((e for e in labels if e.get("text") == label), None)
        nearest = None
        if l is not None:
            below = [e for e in shown_notes if e["rect"][1] > l["rect"][1] and abs(e["rect"][0] - l["rect"][0]) < 200]
            nearest = min(below, key=lambda e: e["rect"][1]).get("text") if below else None
        ev.expect(nearest == note, "under %s: “%s”" % (label, note), "the note under %s reads %r" % (label, nearest))


@check("setup-61")
def setup_61(app, midi, ev):
    open_settings(app)
    help_lines(app, ev, "TEMPERA", {
        "MIDI channel": "The Tempera listens on it for the app's CCs and notes.",
        "Control channel": "The Tempera sends its emitter placements on it (its Control MIDI channel).",
        "2-Lane": "Light a colour as on the Tempera: emitters placed or moved into its two columns become that colour.",
    })


@check("setup-62")
def setup_62(app, midi, ev):
    open_settings(app)
    ev.equal(tooltip(app, name="ChannelPlus"), ["MIDI channel up"], "a tooltip reads “MIDI channel up”, with no key")


@check("setup-63")
def setup_63(app, midi, ev):
    open_settings(app)
    ev.equal(tooltip(app, name="TwoLaneGreen"), ["2-Lane for this colour"], "a tooltip reads “2-Lane for this colour”")


# ---- App: Max BPM and Load sends ----

@check("setup-64")
def setup_64(app, midi, ev):
    open_settings(app)
    r = press(app, "MaxBpmMinus", watch=["Message"])
    ev.equal(app.text("MaxBpmValue"), "900", "Max BPM shows 900")
    want = "Max BPM: 900"
    ev.expect(want in watched(r), "the status line reads “%s”" % want, repr(watched(r)))


@check("setup-65")
def setup_65(app, midi, ev):
    open_settings(app)
    press(app, "MaxBpmPlus")
    ev.equal(app.text("MaxBpmValue"), "1000", "Max BPM still shows 1000")


@check("setup-66")
def setup_66(app, midi, ev):
    open_settings(app)
    press(app, "MaxBpmMinus", 8)
    ev.equal(app.text("MaxBpmValue"), "200", "(it shows 200 after 8 presses)")
    press(app, "MaxBpmMinus")
    ev.equal(app.text("MaxBpmValue"), "200", "Max BPM still shows 200")


def slider_right(app):
    """Drags Tempo's slider (the shown one) all the way right, and past its end."""
    app.drag({"name": "unity-dragger", "within": {"name": "BpmSlider"}},
             {"name": "BpmSlider", "at": [1.0, 0.5], "dx": 40}, frames=20, holdFrames=2)
    app.wait(frames=3)


def slider_to(app, value):
    """Drags Tempo's slider until the BPM shows a value (a drag to the right place, then − / + for the last steps, as a
    user would)."""
    s = app.one(name="BpmSlider")
    low, high = s["range"]
    x, y, w, h = app.one(name="unity-drag-container", within={"name": "BpmSlider"})["rect"]
    fx = (value - low) / (high - low)
    app.drag({"name": "unity-dragger", "within": {"name": "BpmSlider"}}, {"x": x + fx * w, "y": y + h / 2}, frames=20, holdFrames=2)
    app.wait(frames=3)
    for _ in range(30):
        shown = int(bpm(app))
        if shown == value:
            break
        app.click(name="BpmPlus" if shown < value else "BpmMinus")
        app.wait(frames=2)
    return bpm(app)


@check("setup-67")
def setup_67(app, midi, ev):
    open_settings(app)
    press(app, "MaxBpmMinus", 5)
    ev.equal(app.text("MaxBpmValue"), "500", "(it shows 500)")
    app.page("Compose")
    slider_right(app)
    ev.equal(bpm(app), "500", "Tempo's BPM shows 500")


@check("setup-68")
def setup_68(app, midi, ev):
    open_settings(app)
    press(app, "MaxBpmMinus", 8)
    app.page("Compose")
    slider_right(app)
    ev.equal(bpm(app), "200", "(BPM 200 at the slider's end)")
    press(app, "BpmPlus")
    ev.equal(bpm(app), "200", "Tempo's BPM still shows 200")


@check("setup-69")
def setup_69(app, midi, ev):
    ev.equal(slider_to(app, 600), "600", "(the BPM shows 600)")
    open_settings(app)
    press(app, "MaxBpmMinus", 5)
    ev.equal(app.text("MaxBpmValue"), "500", "(Max BPM shows 500)")
    app.page("Compose")
    ev.equal(bpm(app), "500", "Tempo's BPM shows 500")


@check("setup-70")
def setup_70(app, midi, ev):
    ev.equal(slider_to(app, 600), "600", "(the BPM shows 600)")
    open_settings(app)
    press(app, "MaxBpmMinus", 5)
    press(app, "MaxBpmPlus", 5)
    ev.equal(app.text("MaxBpmValue"), "1000", "(Max BPM shows 1000)")
    app.page("Compose")
    ev.equal(bpm(app), "500", "Tempo's BPM shows 500")


@check("setup-71")
def setup_71(app, midi, ev):
    open_settings(app)
    press(app, "MaxBpmMinus", 8)
    app.page("Compose")
    seen = []
    last = None
    for _ in range(4):
        if last is not None:
            time.sleep(max(0.0, 0.2 - (time.time() - last)))
        last = time.time()
        r = app.click(name="Tap", watch=["Message"], watchFrames=2)
        seen += watched(r)
    app.wait(frames=3)
    ev.equal(bpm(app), "200", "Tempo's BPM shows 200")
    ev.expect(app.status() == "Tap: 200 BPM", "the status line reads “Tap: 200 BPM”", "now %r (shown %r)" % (app.status(), seen))


@check("setup-73")
def setup_73(app, midi, ev):
    open_settings(app)
    app.click(text="Off", within={"name": "LoadSendsSeg"}, watch=["Message"])
    ev.equal(app.seg_value("LoadSendsSeg"), "Off", "Off is chosen")
    want = "Loading a file doesn't send its canvas or Sound values"
    ev.equal(wait_status(app, want), want, "the status line reads “%s”" % want)


@check("setup-74")
def setup_74(app, midi, ev):
    open_settings(app)
    app.seg("LoadSendsSeg", "Off")
    app.click(text="On", within={"name": "LoadSendsSeg"})
    app.wait(frames=2)
    away(app)
    app.wait(frames=3)
    on = app.one(text="On", within={"name": "LoadSendsSeg"})
    ev.expect(app.seg_value("LoadSendsSeg") == "On" and on["tint"] == AMBER, "On is chosen, lit amber",
              "chosen %r, tint %s" % (app.seg_value("LoadSendsSeg"), on["tint"]))
    want = "Loading a file sends its canvas and Sound values"
    ev.equal(wait_status(app, want), want, "the status line reads “%s”" % want)


@check("setup-77")
def setup_77(app, midi, ev):
    open_settings(app)
    help_lines(app, ev, "APP", {
        "Max BPM": "The top of the tempo range.",
        "Load sends": "Loading a file sends its canvas and Sound values to the Tempera.",
    })


@check("setup-78")
def setup_78(app, midi, ev):
    open_settings(app)
    ev.equal(tooltip(app, name="MaxBpmPlus"), ["Max BPM up"], "a tooltip reads “Max BPM up”, with no key")
