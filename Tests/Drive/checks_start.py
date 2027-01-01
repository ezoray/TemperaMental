"""What a start does with the ports: Out is only ever the port last used or a Tempera, and the clock goes only where it's
meant to (draft Docs/test-plan/drafts/start.json). What a first start chooses is in checks_setup_devices.py."""

from checks_play_clock import AMBER, clock_status, pulses
from checks_setup_devices import OUT_EMPTY, SELECT, out_and_transport, wait_entry
from drive import KEYS, MONITOR, MONITOR2, SENDER
from plan import check
from setup_helpers import afresh, history, open_settings, pick, shown_value, texts_of, with_monitor2

STARTS = 3      # a clock pulse or two at a start is easily missed in one


# ---- which port is Out ----

def without_the_last_one(app, midi):
    """TM Monitor 2 is chosen as Out, then gone when the app starts again; returns where what arrives from then on begins."""
    with_monitor2(app, midi)
    pick(app, "OutDevice", MONITOR2)
    app.stop()
    midi.remove(MONITOR2)
    mark = midi.mark()
    app.restart()
    app.wait(seconds=0.6)
    return mark


@check("start-1")
def start_1(app, midi, ev):
    mark = without_the_last_one(app, midi)
    want = "TM Monitor 2 not found: choose a port as Out (top right)"
    ev.equal(app.status(), want, "The message line reads “%s”" % want)
    ev.equal(out_and_transport(app), OUT_EMPTY, "Out shows “Choose a device”, and Hold is dimmed; ► Play can be pressed")
    ev.equal(midi.texts(mark, clock=True), [], "Nothing arrives at TM Monitor")


@check("start-2")
def start_2(app, midi, ev):
    without_the_last_one(app, midi)
    before = len(history(app))
    midi.output(MONITOR2)
    entries = wait_entry(app, "Out: TM Monitor 2", after=before)
    app.wait(seconds=0.3)
    shown, play, _, hold = out_and_transport(app)
    ev.expect(shown == MONITOR2 and "Out: TM Monitor 2" in entries, "Out shows “TM Monitor 2”, and the Log has “Out: TM Monitor 2”",
              "Out shows %r; new in the Log: %r" % (shown, entries))
    ev.equal((play, hold), (True, True), "► Play and Hold can be pressed")


@check("start-3")
def start_3(app, midi, ev):
    afresh(app, midi, out=None)
    mark, before = midi.mark(), len(history(app))
    midi.output(MONITOR2)
    want = "Device connected: TM Monitor 2"
    entries = wait_entry(app, want, after=before)
    app.wait(seconds=0.5)
    ev.expect(want in entries and app.status() == want, "The message line reads “%s”" % want, "it reads %r; the Log: %r" % (app.status(), entries))
    ev.equal(shown_value(app, "OutDevice", "Header"), SELECT, "Out still shows “Choose a device”")
    ev.equal({port: midi.texts(mark, port=port, clock=True) for port in (MONITOR, MONITOR2)}, {MONITOR: [], MONITOR2: []},
             "Nothing arrives at either output")


@check("start-4")
def start_4(app, midi, ev):
    afresh(app, midi, outputs=(MONITOR2,), out=None)
    pick(app, "OutDevice", MONITOR2)
    app.restart()
    app.wait(seconds=0.5)
    shown, play, _, hold = out_and_transport(app)
    ev.equal(shown, MONITOR2, "Out shows “TM Monitor 2”")
    ev.equal((play, hold), (True, True), "► Play and Hold can be pressed")


# ---- the clock ----

def saved_send(app, clock_to):
    """Play › Clock › Mode › Send and a Clock to, as the next starts find them saved."""
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    app.choose("ClockToMenu", clock_to)


def clocks_at_starts(app, midi, *ports):
    """Quits and starts the app a few times; returns how many Clocks each port got at each start: {port: [counts]}."""
    counts = {port: [] for port in ports}
    for _ in range(STARTS):
        app.stop()
        mark = midi.mark()
        app.restart()
        app.wait(seconds=1.0)
        for port in ports:
            counts[port].append(len(pulses(midi, mark, port)))
    return counts


@check("start-5")
def start_5(app, midi, ev):
    saved_send(app, "None")
    counts = clocks_at_starts(app, midi, MONITOR)
    ev.equal(clock_status(app), "Clock to: none", "(the status line starts with “Clock to: none”)")
    ev.equal(counts[MONITOR], [0] * STARTS, "The monitor gets no Clock at any of the starts")


@check("start-6")
def start_6(app, midi, ev):
    with_monitor2(app, midi)
    saved_send(app, MONITOR2)
    counts = clocks_at_starts(app, midi, MONITOR, MONITOR2)
    ev.equal(counts[MONITOR], [0] * STARTS, "The monitor (Out) gets no Clock at any of the starts")
    ev.expect(min(counts[MONITOR2]) > 24, "TM Monitor 2 gets Clock at each", counts[MONITOR2])


@check("start-7")
def start_7(app, midi, ev):
    pick(app, "InDevice", SENDER)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.choose("ClockFromMenu", KEYS)
    app.stop()
    midi.clock(SENDER, bpm=300, beats=300)
    found = []
    for _ in range(STARTS):
        app.restart()
        app.wait(seconds=1.0)
        found += [t for t in texts_of(history(app)) if "MIDI clock" in t]
        app.stop()
    app.restart()
    app.wait(seconds=0.5)
    ev.equal((shown_value(app, "InDevice", "Header"), clock_status(app)), (SENDER, "No clock"),
             "In shows “TM Sender”, and the status line starts with “No clock”")
    midi.cancel(SENDER)
    ev.equal(found, [], "The Log has no “MIDI clock found” at any of the starts")


def warning(app, menu="ClockToWarning"):
    return [(e.get("text"), e.get("color")) for e in app.find(name=menu)]


NO_OUT = "! No Out chosen, so nothing goes out"


@check("start-8")
def start_8(app, midi, ev):
    afresh(app, midi, out=None)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    ev.equal(clock_status(app), "Clock to: no Out", "The status line starts with “Clock to: no Out”, not “Sending clock”")
    ev.equal(warning(app), [(NO_OUT, AMBER)], "In amber under Clock to: “%s”" % NO_OUT)


@check("start-9")
def start_9(app, midi, ev):
    afresh(app, midi, out=None)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    open_settings(app)
    before = warning(app), [e.get("text") for e in app.find(name="ClockToNote")]
    ev.equal(before, ([(NO_OUT, AMBER)], []), "After step 2, “%s” takes the place of the note under Clock to" % NO_OUT)
    mark = midi.mark()
    pick(app, "OutDevice", MONITOR)
    app.wait(seconds=0.6)
    ev.equal(clock_status(app), "Sending clock", "After step 3 the status line starts with “Sending clock”")
    ev.equal((warning(app), len(app.find(name="ClockToNote"))), ([], 1), "… the warning is gone, and the note is back")
    ev.expect(len(pulses(midi, mark)) > 12, "… and the monitor gets Clock", "%d Clocks" % len(pulses(midi, mark)))
    midi.remove(MONITOR)
    app.wait(seconds=1.0)
    ev.equal((clock_status(app), warning(app)), ("Clock to: no Out", [(NO_OUT, AMBER)]),
             "After step 4 the status line starts with “Clock to: no Out”, and the warning is back")
