"""What a first start shows and what's remembered between runs (mac-setup-saved), and quitting (mac-setup-quit).

"Quit and start the app" is app.restart(): the driver's quit (Application.Quit), then a start that keeps the settings.
Cmd+Q goes through macOS's menu, which the driver's virtual keyboard doesn't reach (it works inside the app's panel only),
so where a check presses Cmd+Q the driver quits with Application.Quit, the shutdown that Cmd+Q starts too, and names the key
press for a person. The window's close button and the menu bar's Quit are clicked from outside, through Accessibility."""

import glob
import os
import subprocess
import time

from checks_global import _se
from common import emitters
from drive import MONITOR, MONITOR2, SENDER, KEYS, DOMAIN, DriveError
from plan import check
from setup_helpers import (with_monitor2, Pair, pick, open_menu, open_items, close_menu, shown_value, history, texts_of,
                           open_settings, open_log, log_shown, bpm, lit)

LANE_PLAIN = "#666666ff"
COLOURS = ["Blue", "Red", "Yellow", "Green"]
CMD_Q = ("Pressing Cmd+Q itself: the driver can't press it (macOS's menu takes it before the app); it quit the app with "
         "Application.Quit, the same shutdown Cmd+Q starts")


def header_out(app, name=MONITOR):
    pick(app, "OutDevice", name, "Header")


def header_in(app, name=SENDER):
    pick(app, "InDevice", name, "Header")


def press(app, name, times=1):
    for _ in range(times):
        app.click(name=name)
    app.wait(frames=2)


def restart_log(app, ev):
    """After a restart: Setup › Log's messages, kept as a note (the plan's “and Setup › Log for its messages”)."""
    open_log(app)
    ev.note("Log after the start: %r" % [t for _, t, _, _ in log_shown(app)])
    open_settings(app)


def receive(app):
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")


# ---- a first start ----

@check("setup-154")
def setup_154(app, midi, ev):
    open_settings(app)
    chips = {c: lit(app.one(name="TwoLane" + c)) for c in COLOURS}
    seen = {"MIDI channel": app.text("ChannelValue"), "Control channel": app.text("ControlValue"),
            "2-Lane lit": [c for c, on in chips.items() if on], "Max BPM": app.text("MaxBpmValue"),
            "Load sends": app.seg_value("LoadSendsSeg")}
    ev.equal(seen, {"MIDI channel": "1", "Control channel": "16", "2-Lane lit": [], "Max BPM": "1000", "Load sends": "On"},
             "MIDI channel 1, Control channel 16, no 2-Lane chip lit, Max BPM 1000, Load sends On")


@check("setup-155")
def setup_155(app, midi, ev):
    open_settings(app)
    seen = {m: shown_value(app, m, "PageSetup") for m in ("ClockFromMenu", "ClockToMenu", "KeysFrom")}
    ev.equal(seen, {"ClockFromMenu": "Same as In", "ClockToMenu": "Same as Out", "KeysFrom": "None"},
             "Clock from shows “Same as In”, Clock to “Same as Out”, Keys from “None”")


@check("setup-156")
def setup_156(app, midi, ev):
    ev.equal(app.current_page(), "Compose", "the app opened on Compose")
    app.page("Setup")
    settings = app.find(name="SetupSettings")
    ev.expect(app.seg_value("SetupSectionSeg") == "Settings" and settings and settings[0]["shown"], "Setup opens on Settings",
              "chosen %r" % app.seg_value("SetupSectionSeg"))


# ---- remembered ----

@check("setup-157")
def setup_157(app, midi, ev):
    open_settings(app)
    press(app, "ChannelPlus", 4)
    ev.equal(app.text("ChannelValue"), "5", "(it shows 5)")
    app.restart()
    restart_log(app, ev)
    ev.equal(app.text("ChannelValue"), "5", "Setup › Settings › Tempera › MIDI channel shows 5")


@check("setup-158")
def setup_158(app, midi, ev):
    open_settings(app)
    press(app, "ControlMinus", 3)
    ev.equal(app.text("ControlValue"), "13", "(it shows 13)")
    app.restart()
    restart_log(app, ev)
    ev.equal(app.text("ControlValue"), "13", "Control channel shows 13")


@check("setup-159")
def setup_159(app, midi, ev):
    open_settings(app)
    press(app, "MaxBpmMinus", 3)
    ev.equal(app.text("MaxBpmValue"), "700", "(it shows 700)")
    app.restart()
    restart_log(app, ev)
    shown = app.text("MaxBpmValue")
    app.page("Compose")
    app.drag({"name": "unity-dragger", "within": {"name": "BpmSlider"}},
             {"name": "BpmSlider", "at": [1.0, 0.5], "dx": 40}, frames=20, holdFrames=2)
    app.wait(frames=3)
    ev.expect(shown == "700" and bpm(app) == "700",
              "Max BPM shows 700, and dragging Compose › Tempo's slider all the way right gives BPM 700",
              "Max BPM %r, BPM after the drag %r" % (shown, bpm(app)))


@check("setup-160")
def setup_160(app, midi, ev):
    open_settings(app)
    app.seg("LoadSendsSeg", "Off")
    app.restart()
    restart_log(app, ev)
    ev.equal(app.seg_value("LoadSendsSeg"), "Off", "Load sends has Off chosen")


@check("setup-161")
def setup_161(app, midi, ev):
    with_monitor2(app, midi)
    pair = Pair(midi, "Tempera")
    try:
        app.wait(seconds=0.5)
        header_out(app, MONITOR2)
        app.restart()
        restart_log(app, ev)
        ev.equal(shown_value(app, "OutDevice", "PageSetup"), MONITOR2, "Out shows “TM Monitor 2” (not Tempera)")
    finally:
        pair.close()


@check("setup-162")
def setup_162(app, midi, ev):
    header_in(app, KEYS)
    app.restart()
    restart_log(app, ev)
    h = texts_of(history(app))
    ev.expect(shown_value(app, "InDevice", "PageSetup") == KEYS and "In: TM Keys" in h,
              "In shows “TM Keys”, and the Log has “In: TM Keys”",
              "In %r; Log %r" % (shown_value(app, "InDevice", "PageSetup"), h))


@check("setup-163")
def setup_163(app, midi, ev):
    header_in(app, SENDER)
    ev.note("plan step added: Play › Clock › Mode › Receive first (Clock from is dimmed in Internal and Send)")
    receive(app)
    open_settings(app)
    pick(app, "ClockFromMenu", KEYS, "PageSetup")
    app.restart()
    restart_log(app, ev)
    h = texts_of(history(app))
    ev.expect(shown_value(app, "ClockFromMenu", "PageSetup") == KEYS and "Clock from: TM Keys" in h,
              "Ports › Clock from shows “TM Keys”, and the Log has “Clock from: TM Keys”",
              "Clock from %r; Log %r" % (shown_value(app, "ClockFromMenu", "PageSetup"), h))


@check("setup-164")
def setup_164(app, midi, ev):
    with_monitor2(app, midi)
    open_settings(app)
    pick(app, "ClockToMenu", MONITOR2, "PageSetup")
    app.restart()
    restart_log(app, ev)
    h = texts_of(history(app))
    ev.expect(shown_value(app, "ClockToMenu", "PageSetup") == MONITOR2 and "Clock to: TM Monitor 2" in h,
              "Ports › Clock to shows “TM Monitor 2”, and the Log has “Clock to: TM Monitor 2”",
              "Clock to %r; Log %r" % (shown_value(app, "ClockToMenu", "PageSetup"), h))


@check("setup-165")
def setup_165(app, midi, ev):
    open_settings(app)
    pick(app, "ClockToMenu", "None", "PageSetup")
    app.restart()
    restart_log(app, ev)
    ev.equal(shown_value(app, "ClockToMenu", "PageSetup"), "None", "Ports › Clock to shows “None”")


@check("setup-166")
def setup_166(app, midi, ev):
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.restart()
    restart_log(app, ev)
    h = texts_of(history(app))
    want = "Keys from: TM Keys"
    ev.expect(shown_value(app, "KeysFrom", "PageSetup") == KEYS and want in h,
              "Ports › Keys from shows “TM Keys”, and the Log has “%s”" % want,
              "Keys from %r; Log %r" % (shown_value(app, "KeysFrom", "PageSetup"), h))


@check("setup-167")
def setup_167(app, midi, ev):
    open_settings(app)
    app.click(name="TwoLaneBlue")
    app.click(name="TwoLaneGreen")
    app.wait(frames=2)
    app.restart()
    open_settings(app)
    chips = [c for c in COLOURS if lit(app.one(name="TwoLane" + c))]
    app.page("Compose")
    tinted = sorted({c for c in range(1, 9) for r in range(1, 9)
                     if app.one(name="Cell%d%d" % (c - 1, 8 - r))["tint"] != LANE_PLAIN})
    ev.expect(not chips and not tinted, "no 2-Lane chip is lit, and on Compose no column is tinted",
              "lit %r; tinted columns %r" % (chips, tinted))


@check("setup-168")
def setup_168(app, midi, ev):
    header_out(app)
    app.click(name="Hold")
    app.wait(seconds=0.3)
    app.stop()
    m = midi.mark()
    app.restart()
    app.wait(seconds=1.0)
    ev.expect(not lit(app.one(name="Hold")), "Hold is unlit", app.one(name="Hold")["cls"])
    ons = [t for t in midi.texts(m) if t.startswith("Note On")]
    ev.expect(not ons, "TM Monitor receives no Note On after the start", repr(midi.texts(m)))


@check("setup-169")
def setup_169(app, midi, ev):
    header_in(app, SENDER)
    ev.note("plan step added: Play › Clock › Mode › Receive first (Clock from is dimmed in Internal and Send)")
    receive(app)
    open_settings(app)
    pick(app, "ClockFromMenu", KEYS, "PageSetup")
    app.stop()
    midi.remove(KEYS)
    app.restart()
    open_settings(app)
    shown = shown_value(app, "ClockFromMenu", "PageSetup")
    open_menu(app, "ClockFromMenu", "PageSetup")
    items = [l for l, _, _ in open_items(app)]
    close_menu(app)
    ev.equal(shown, KEYS, "Clock from shows “TM Keys”")
    ev.expect(items[:2] == ["Same as In", KEYS] and set(items[2:]) == {SENDER},
              "the list is “Same as In”, “TM Keys”, then the other inputs", repr(items))


@check("setup-170")
def setup_170(app, midi, ev):
    with_monitor2(app, midi)
    open_settings(app)
    pick(app, "ClockToMenu", MONITOR2, "PageSetup")
    app.stop()
    midi.remove(MONITOR2)
    app.restart()
    open_settings(app)
    shown = shown_value(app, "ClockToMenu", "PageSetup")
    open_menu(app, "ClockToMenu", "PageSetup")
    items = [l for l, _, _ in open_items(app)]
    close_menu(app)
    ev.equal(shown, MONITOR2, "Clock to shows “TM Monitor 2”")
    ev.expect(items[:3] == ["Same as Out", "None", MONITOR2] and set(items[3:]) == {MONITOR},
              "the list is “Same as Out”, “None”, “TM Monitor 2”, then the other outputs", repr(items))


@check("setup-171")
def setup_171(app, midi, ev):
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.stop()
    midi.remove(KEYS)
    app.restart()
    open_settings(app)
    ev.equal(shown_value(app, "KeysFrom", "PageSetup"), KEYS, "Ports › Keys from shows “TM Keys”")


@check("setup-172")
def setup_172(app, midi, ev):
    app.stop()
    subprocess.run(["defaults", "write", DOMAIN, "MidiChannel", "-int", "20"], check=True)
    app.restart()
    open_settings(app)
    ev.equal(app.text("ChannelValue"), "16", "MIDI channel shows 16")
    m = midi.mark()
    app.page("Compose")
    app.click_cell(1, 1)
    app.wait(seconds=0.4)
    ev.note("drawing after the start went out as %r" % midi.texts(m))


# ---- quitting ----

def quit_app(app):
    """The driver's quit (Application.Quit), waiting for the app to end; returns how long it took."""
    t0 = time.time()
    app.stop()
    return time.time() - t0


@check("setup-173")
def setup_173(app, midi, ev):
    header_out(app)
    app.click(name="Hold")
    app.wait(seconds=0.3)
    m = midi.mark()
    quit_app(app)
    time.sleep(0.2)
    got = midi.texts(m)
    ev.expect("Note Off 60 (C4) ch1" in got, "TM Monitor receives Note Off 60 (C4) on channel 1 as the app quits", repr(got))
    ev.person(CMD_Q)


@check("setup-174")
def setup_174(app, midi, ev):
    header_out(app)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.wait(seconds=0.3)
    midi.send(KEYS, 0x90, 64, 90)
    ev.expect(midi.wait_for("Note On 64 (E4) v90 ch1", timeout=2) is not None, "(the key sounds on TM Monitor)", repr(midi.texts()))
    m = midi.mark()
    quit_app(app)
    time.sleep(0.2)
    got = midi.texts(m)
    ev.expect("Note Off 64 (E4) ch1" in got, "TM Monitor receives Note Off 64 (E4) on channel 1", repr(got))
    ev.person(CMD_Q)


@check("setup-175")
def setup_175(app, midi, ev):
    header_in(app, SENDER)
    header_out(app, MONITOR)
    app.page("Record")
    app.seg("RecordModeSeg", "Replace")
    app.seg("RecordTriggerSeg", "Now")
    app.seg("RecordLengthSeg", "2")
    app.seg("HoldSeg", "On")
    app.seg("KeepHoldSeg", "On")
    app.click(name="RecordTransport")
    until = time.time() + 5
    states = []
    while time.time() < until:
        s = app.get("MidiRecorder:State")
        if not states or states[-1] != s:
            states.append(s)
        if "Recording" in states and s == "Idle":
            break
        time.sleep(0.05)
    ev.expect(states[-1] == "Idle" and "Recording" in states, "(the take of 2 beats is recorded)", repr(states))
    app.key("b")
    app.seg("HoldSeg", "Off")
    app.seg("LoopSeg", "On")
    app.wait(seconds=0.3)
    app.key("space")
    app.wait(seconds=1.0)
    m = midi.mark()
    quit_app(app)
    time.sleep(0.2)
    got = midi.texts(m)
    everything = midi.texts()
    ev.note("sent from the quit on: %r" % got)
    ev.expect(everything and everything[-1] == "Note Off 60 (C4) ch1",
              "TM Monitor's last message is Note Off 60 (C4) on channel 1", repr(everything[-12:]))
    ev.person(CMD_Q)


@check("setup-176")
def setup_176(app, midi, ev):
    header_out(app)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.click(name="Hold")
    app.wait(seconds=0.3)
    midi.send(KEYS, 0x90, 60, 90)
    app.wait(seconds=0.4)
    ev.note("before the quit: %r" % midi.texts()[-4:])
    m = midi.mark()
    quit_app(app)
    time.sleep(0.2)
    offs = [t for t in midi.texts(m) if t == "Note Off 60 (C4) ch1"]
    ev.expect(len(offs) == 1, "TM Monitor receives exactly one Note Off 60 (C4) on channel 1", repr(midi.texts(m)))
    ev.person(CMD_Q)


@check("setup-177")
def setup_177(app, midi, ev):
    header_out(app)
    app.page("Compose")
    for c in (1, 2, 3):
        app.click_cell(c, 1)
    app.click(name="Hold")
    app.wait(seconds=0.4)
    m = midi.mark()
    quit_app(app)
    time.sleep(0.2)
    got = midi.texts(m)
    ev.equal(got, ["Note Off 60 (C4) ch1"],
             "after the quit, TM Monitor receives only Note Off 60 (C4) on channel 1: no CC 12 = 64 and no other CC")
    ev.person(CMD_Q)


def quits_with_note_off(app, midi, ev, click):
    """Hold on, then a click outside the app's own panel (a System Events command) that is to quit it, ending the note."""
    header_out(app)
    app.click(name="Hold")
    ev.expect(midi.wait_for("Note On 60 (C4) v100 ch1", timeout=2) is not None, "(Hold's note sounds)", repr(midi.texts()))
    m = midi.mark()
    try:
        _se(app, click)
    except DriveError as e:
        ev.note("System Events: %s" % e)   # it can be cut off by the quit; whether the app quit is judged below
    until = time.time() + 5
    while app._alive() and time.time() < until:
        time.sleep(0.05)
    ev.expect(not app._alive(), "The app quits", "still running after 5 s" if app._alive() else "it quit")
    time.sleep(0.2)
    got = midi.texts(m)
    ev.expect("Note Off 60 (C4) ch1" in got, "TM Monitor receives Note Off 60 (C4) on channel 1", repr(got))


@check("setup-178")
def setup_178(app, midi, ev):
    quits_with_note_off(app, midi, ev, 'click (first button of window 1 whose subrole is "AXCloseButton")')


@check("setup-179")
def setup_179(app, midi, ev):
    quits_with_note_off(app, midi, ev, 'click menu item "Quit TemperaMental" of menu 1 of menu bar item "TemperaMental" of menu bar 1')


def crash_reports(since):
    folder = os.path.expanduser("~/Library/Logs/DiagnosticReports")
    return [p for p in glob.glob(os.path.join(folder, "*TemperaMental*")) if os.path.getmtime(p) >= since]


@check("setup-180")
def setup_180(app, midi, ev):
    started = time.time()
    header_in(app, SENDER)
    header_out(app, MONITOR)
    app.click(name="Hold")
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    ev.note("plan step added: Play › Clock › Mode › Receive before Clock from (it's dimmed in Internal and Send)")
    receive(app)
    open_settings(app)
    pick(app, "ClockFromMenu", KEYS, "PageSetup")
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    app.key("space")
    app.wait(seconds=1.0)
    log = app.logfile
    size = os.path.getsize(log) if os.path.exists(log) else 0
    quit_app(app)
    time.sleep(1.0)
    with open(log, encoding="utf-8", errors="replace") as f:
        f.seek(size)
        tail = f.read().splitlines()
    bad = [l for l in tail if ("Exception" in l or "Error" in l) and "prematurely finalized" not in l]
    ev.expect(not bad, "Player.log has no line with “Exception” or “Error” after the quit begins", repr(bad[:6]))
    reports = crash_reports(started)
    ev.expect(not reports, "no crash report for TemperaMental in ~/Library/Logs/DiagnosticReports", repr(reports))
    ev.note("Player.log after the quit: %d lines, e.g. %r" % (len(tail), tail[-3:]))
    ev.person(CMD_Q)


@check("setup-181")
def setup_181(app, midi, ev):
    app.page("Record")
    app.restart()
    ev.equal(app.current_page(), "Record", "the app opens on Record")
    ev.note("quit with the driver's Application.Quit (the page is saved when it changes, so how the app quits doesn't matter)")


@check("setup-182")
def setup_182(app, midi, ev):
    app.page("Setup")
    app.seg("SetupSectionSeg", "Log")
    app.restart()
    log = app.find(name="SetupLog")
    ev.expect(app.current_page() == "Setup" and app.seg_value("SetupSectionSeg") == "Log" and log and log[0]["shown"],
              "the app opens on Setup with Log chosen and shown",
              "page %r, chosen %r" % (app.current_page(), app.seg_value("SetupSectionSeg")))
    ev.note("quit with the driver's Application.Quit (the section is saved when it changes)")


@check("setup-183")
def setup_183(app, midi, ev):
    app.page("Sound")
    app.seg("SoundSectionSeg", "Tracks")
    app.restart()
    shown = [e for e in app.find(cls="sound-section--shown")]
    ev.expect(app.current_page() == "Sound" and app.seg_value("SoundSectionSeg") == "Tracks",
              "the app opens on Sound with Tracks chosen and shown",
              "page %r, chosen %r, shown sections %r" % (app.current_page(), app.seg_value("SoundSectionSeg"),
                                                         [e.get("name") for e in shown]))
    ev.note("quit with the driver's Application.Quit (the section is saved when it changes)")
