"""Setup's devices (mac-setup-devices): what a start chooses, ports that come, go and come back, and ports that can't be
opened. The helper adds and removes its ports while the app runs; a check that needs other ports at the start (a pair
named Tempera, no outputs at all, TM Monitor 2) starts afresh again with them (setup_helpers.afresh)."""

import time

from checks_compose import load
from checks_play import drag_bpm, go_to_frame
from common import colour_at, emitters
from drive import MONITOR, MONITOR2, SENDER, KEYS
from plan import check
from setup_helpers import (afresh, with_monitor2, Pair, pick, open_menu, open_items, close_menu, click_item, shown_value,
                           value_anywhere, history, texts_of, open_settings, open_log, log_shown, wait_status, watched,
                           ends_with, wait_history, clock_count, lit, defaults_read)

SELECT = "Choose a device"
NONE_THERE = "Connect a device"
MONITOR3 = "TM Monitor 3"
RED = "#ff8a7a"              # .log-text--error


def header_out(app, name):
    pick(app, "OutDevice", name, "Header")


def header_in(app, name):
    pick(app, "InDevice", name, "Header")


def wait_until(fn, timeout=2.0, step=0.05):
    """Polls fn() until it's true or the time is up; returns its last value."""
    until = time.time() + timeout
    while True:
        v = fn()
        if v or time.time() > until:
            return v
        time.sleep(step)


def wait_entry(app, text, after=0, timeout=3.0):
    """Waits for a Log entry (among those after index `after`); returns the entries after `after`."""
    until = time.time() + timeout
    while True:
        h = texts_of(history(app))[after:]
        if text in h or time.time() > until:
            return h
        app.wait(frames=2)


def transport_state(app):
    return {n: app.one(name=n) for n in ("PlayPause", "Stop", "Hold")}


def tempera_note(midi, note, channel=16, velocity=100, port=SENDER):
    midi.send(port, 0x90 | (channel - 1), note, velocity)


def in_red(app, starts):
    """Opens Setup › Log and finds the entry beginning with `starts`: (text, red?)."""
    open_log(app)
    for t, text, cls, colour in log_shown(app):
        if text and text.startswith(starts):
            return text, ("log-text--error" in cls and (colour or "").lower().startswith(RED)), cls, colour
    return None, False, None, None


# ---- what a first start chooses ----

@check("setup-81")
def setup_81(app, midi, ev):
    pair = Pair(midi, "Tempera")
    try:
        afresh(app, midi)
        ev.equal(shown_value(app, "OutDevice", "Header"), "Tempera", "the header's Out shows “Tempera”")
        h = texts_of(history(app))
        ev.expect("Output 'Tempera' selected" in h, "the Log has “Output 'Tempera' selected”", repr(h))
    finally:
        pair.close()


@check("setup-82")
def setup_82(app, midi, ev):
    pair = Pair(midi, "Tempera")
    try:
        afresh(app, midi)
        ev.equal(shown_value(app, "InDevice", "Header"), "Tempera", "the header's In shows “Tempera”")
        h = texts_of(history(app))
        ev.expect("Input 'Tempera' selected" in h, "the Log has “Input 'Tempera' selected”", repr(h))
    finally:
        pair.close()


@check("setup-83")
def setup_83(app, midi, ev):
    ports = midi.ports()
    ev.note("ports on the Mac: %r" % (ports,))
    ev.expect(not any(name == "Tempera" for _, name in ports), "(no port is named “Tempera”)", repr(ports))
    open_menu(app, "OutDevice", "Header")
    items = [l for l, _, _ in open_items(app)]
    close_menu(app)
    first = next((l for l in items if l not in (SELECT, NONE_THERE)), None)
    ev.expect(first is not None and shown_value(app, "OutDevice", "Header") == first,
              "Out shows the first port in the list", "list %r, Out shows %r" % (items, shown_value(app, "OutDevice", "Header")))
    h = texts_of(history(app))
    ev.expect("Output '%s' selected" % first in h, "the Log has “Output '<that port>' selected”", repr(h))

    before = len(h)
    midi.remove(first)
    wait_entry(app, "Device disconnected: " + first, after=before)
    midi.output(first)
    wait_entry(app, "Output '%s' selected" % first, after=before)
    ev.equal(shown_value(app, "OutDevice", "Header"), first, "it goes and comes back, and is Out again")

    app.stop()
    midi.remove(first)
    midi.output(MONITOR2)
    midi.output(first)
    app.restart()
    open_menu(app, "OutDevice", "Header")
    items = [l for l, _, _ in open_items(app) if l not in (SELECT, NONE_THERE)]
    close_menu(app)
    ev.expect(items[0] == MONITOR2 and shown_value(app, "OutDevice", "Header") == first,
              "at the next start, with TM Monitor 2 listed before it, Out is still that port",
              "list %r, Out shows %r" % (items, shown_value(app, "OutDevice", "Header")))


@check("setup-84")
def setup_84(app, midi, ev):
    ports = midi.ports()
    ev.expect(not any(name == "Tempera" for _, name in ports), "(no port is named “Tempera”)", repr(ports))
    app.wait(seconds=0.3)
    tempera_note(midi, 14)
    app.wait(seconds=0.6)
    ev.equal(shown_value(app, "InDevice", "Header"), SELECT, "the header's In shows “Choose a device”")
    ev.equal(emitters(app), {}, "the grid stays empty")


@check("setup-85")
def setup_85(app, midi, ev):
    open_log(app)
    h = texts_of(history(app))
    names = sorted({name for _, name in midi.ports()})
    ev.note("ports on the Mac: %r" % names)
    selected = next((i for i, t in enumerate(h) if t.startswith("Output '") and t.endswith("' selected")), len(h))
    lines = [(i, t) for i, t in enumerate(h) if t.startswith("MIDI ports: ")]
    listed = lines[0][1][len("MIDI ports: "):].split(", ") if lines else []
    ev.expect(len(lines) == 1 and sorted(listed) == names and lines[0][0] < selected,
              "one “MIDI ports: …” entry with every MIDI port's name in it once, before “Output '…' selected”",
              "listed %r; entries %r" % (listed, h[:selected + 1]))
    ev.expect(not any(t.startswith("Device connected") for t in h), "no entry says “Device connected”", repr(h))
    shown = [text for _, text, _, _ in log_shown(app)]
    ev.expect(lines and lines[0][1] in shown, "(Setup › Log lists it)", repr(shown[:6]))


@check("setup-86")
def setup_86(app, midi, ev):
    afresh(app, midi, remove=(MONITOR, SENDER, KEYS))
    others = [p for p in midi.ports() if p[0] == "dst"]
    ev.note("ports left on the Mac: %r" % (midi.ports(),))
    ev.expect(not others, "(the Mac has no MIDI output)", repr(others))
    seen_status = app.status()
    h = texts_of(history(app))
    ev.expect(seen_status == "No MIDI devices detected", "the status line reads “No MIDI devices detected”",
              "the status line reads %r; the Log: %r" % (seen_status, h))
    out = menu_index_any(app, "OutDevice", "Header")
    ev.expect(out.get("text") == NONE_THERE and not out["enabled"], "Out shows “Connect a device” and is dimmed",
              "Out shows %r, enabled %r" % (out.get("text"), out["enabled"]))
    t = transport_state(app)
    ev.expect(not t["PlayPause"]["enabled"] and not t["Hold"]["enabled"], "Play and Hold are dimmed",
              "Play enabled %r, Hold enabled %r" % (t["PlayPause"]["enabled"], t["Hold"]["enabled"]))


def menu_index_any(app, menu, where):
    for e in app.find(name=menu):
        if where in e["path"]:
            return e
    return {}


# ---- choosing ----

@check("setup-87")
def setup_87(app, midi, ev):
    with_monitor2(app, midi)
    r = pick(app, "OutDevice", MONITOR2, "Header", watch=["Message"])
    want = "Output 'TM Monitor 2' selected"
    ev.expect(want in watched(r) and app.status() == want, "the status line reads “%s”" % want,
              "shown %r, now %r" % (watched(r), app.status()))


@check("setup-88")
def setup_88(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR)
    app.page("Compose")
    app.click_cell(1, 1)
    app.wait(seconds=0.3)
    m = midi.mark()
    header_out(app, MONITOR2)
    app.wait(seconds=0.5)
    got = midi.texts(m, port=MONITOR2)
    ev.equal(got, ["CC 12 = 64 ch1", "CC 10 = 0 ch1", "CC 11 = 0 ch1"],
             "TM Monitor 2 receives CC 12 = 64 (clear all) on channel 1, then CC 10 = 0 and CC 11 = 0 on channel 1")


@check("setup-89")
def setup_89(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR)
    app.click(name="Hold")
    app.wait(seconds=0.3)
    m = midi.mark()
    header_out(app, MONITOR2)
    app.wait(seconds=0.5)
    got = midi.texts(m, port=MONITOR)
    ev.expect("Note Off 60 (C4) ch1" in got, "TM Monitor receives Note Off 60 (C4) on channel 1", repr(got))


@check("setup-90")
def setup_90(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR)
    app.click(name="Hold")
    app.wait(seconds=0.3)
    m = midi.mark()
    header_out(app, MONITOR2)
    app.wait(seconds=0.5)
    got = midi.texts(m, port=MONITOR2)
    ev.expect("Note On 60 (C4) v100 ch1" in got, "TM Monitor 2 receives Note On 60 (C4) velocity 100 on channel 1", repr(got))
    ev.expect(lit(app.one(name="Hold")), "Hold stays lit", app.one(name="Hold")["cls"])

    # the frames' own note: Pattern's frame 6 turns G4 on and frame 8 ends it
    app.click(name="Hold")
    app.page("Compose")
    load(app, "Pattern.mid")
    slow = drag_bpm(app, 20)
    go_to_frame(app, 6)
    app.wait(seconds=0.3)
    m = midi.mark()
    app.click(name="PlayPause")
    on = midi.wait_for("Note On 67 (G4) v80 ch1", m, port=MONITOR2, timeout=2)
    app.wait(seconds=0.5)
    header_out(app, MONITOR)
    frame7 = midi.wait_for("CC 11 = 48 ch1", m, port=MONITOR, timeout=4)
    app.wait(seconds=0.4)
    old, new = midi.texts(m, port=MONITOR2), midi.texts(m, port=MONITOR)
    app.click(name="Stop")
    ev.expect(on is not None and "Note Off 67 (G4) ch1" in old, "changed while frame 6 plays, the old Out receives Note Off "
              "67 (G4)", "at %s BPM: %r" % (slow, [t for t in old if "Note" in t]))
    ev.expect(frame7 is not None and new.count("Note On 67 (G4) v80 ch1") == 1,
              "the new Out receives Note On 67 (G4) velocity 80, once, as frame 7 starts: frames 6 and 7 hold it",
              repr([t for t in new if "Note" in t or t == "CC 11 = 48 ch1"]))


@check("setup-91")
def setup_91(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.wait(seconds=0.3)
    midi.send(KEYS, 0x90, 64, 90)
    ev.expect(midi.wait_for("Note On 64 (E4) v90 ch1", timeout=2) is not None, "(the key sounds on TM Monitor)", repr(midi.texts()))
    m = midi.mark()
    header_out(app, MONITOR2)
    app.wait(seconds=0.5)
    got = midi.texts(m, port=MONITOR)
    ev.expect("Note Off 64 (E4) ch1" in got, "TM Monitor receives Note Off 64 (E4) on channel 1", repr(got))


@check("setup-92")
def setup_92(app, midi, ev):
    r = pick(app, "InDevice", SENDER, "Header", watch=["Message"])
    want = "Input 'TM Sender' selected"
    ev.expect(want in watched(r) and app.status() == want, "the status line reads “%s”" % want,
              "shown %r, now %r" % (watched(r), app.status()))


# ---- ports that go and come back ----

@check("setup-93")
def setup_93(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR2)
    midi.remove(MONITOR2)
    want = "Device disconnected: TM Monitor 2"
    ev.equal(wait_status(app, want), want, "the status line reads “%s”" % want)
    ev.equal(shown_value(app, "OutDevice", "Header"), SELECT, "Out shows “Choose a device”")
    lists = {}
    for e in app.find(name="OutDevice", hidden=True):
        lists[e["path"].split("/")[1] if "/" in e["path"] else e["path"]] = e.get("choices")
    ev.expect(all(MONITOR2 not in (c or []) for c in lists.values()), "TM Monitor 2 is no longer in the Out menus", repr(lists))
    open_menu(app, "OutDevice", "Header")
    items = [l for l, _, _ in open_items(app)]
    close_menu(app)
    ev.expect(MONITOR2 not in items, "(the header's Out list, opened, hasn't it)", repr(items))


@check("setup-94")
def setup_94(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR2)
    midi.remove(MONITOR2)
    wait_status(app, "Device disconnected: TM Monitor 2")
    app.wait(frames=3)
    t = transport_state(app)
    ev.expect(not any(e["enabled"] for e in t.values()), "Play, Stop and Hold are dimmed",
              "; ".join("%s enabled %r" % (n, e["enabled"]) for n, e in t.items()))
    for n in ("PlayPause", "Stop", "Hold"):
        app.click(name=n)
        app.wait(frames=3)
    app.key("space")
    app.wait(seconds=0.6)
    state = app.get("FrameSequenceManager:State")
    ev.expect(app.text("PlayPause") == "► Play" and state != "Playing" and not lit(app.one(name="Hold")),
              "they don't respond; Space does nothing",
              "play button %r, playback %r, Hold %s" % (app.text("PlayPause"), state, app.one(name="Hold")["cls"]))


@check("setup-95")
def setup_95(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR2)
    app.page("Compose")
    app.key("k")
    app.key("k")
    ev.note("plan step added: the frame bar's Start after K K, so playback starts on frame 1 (from the last frame with Loop "
            "on it would stop at once, by design)")
    app.click(name="FrameStart")
    app.page("Play")
    app.seg("LoopSeg", "On")
    app.key("space")
    seen = set()
    until = time.time() + 1.6
    while time.time() < until:
        seen.add(app.readouts().get("FRAME"))
        time.sleep(0.05)
    ev.expect(len(seen) > 1, "(it plays: the frame readout changes)", repr(sorted(x for x in seen if x)))
    midi.remove(MONITOR2)
    wait_status(app, "Device disconnected: TM Monitor 2")
    app.wait(seconds=0.2)
    after = set()
    until = time.time() + 1.6
    while time.time() < until:
        after.add(app.readouts().get("FRAME"))
        time.sleep(0.05)
    ev.expect(app.text("PlayPause") == "► Play" and len(after) == 1,
              "playback stops: the play button reads “► Play”, and the frame readout stops changing",
              "play button %r, frame readout over 1.6 s: %r" % (app.text("PlayPause"), sorted(x for x in after if x)))


@check("setup-96")
def setup_96(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR2)
    midi.remove(MONITOR2)
    wait_status(app, "Device disconnected: TM Monitor 2")
    time.sleep(1.0)
    before = len(history(app))
    midi.output(MONITOR2)
    wait_entry(app, "Output 'TM Monitor 2' selected", after=before)
    app.wait(frames=3)
    h = texts_of(history(app))
    ev.expect(ends_with(h, ["Device connected: TM Monitor 2", "Output 'TM Monitor 2' selected"]),
              "the Log's newest entries are “Device connected: TM Monitor 2” then “Output 'TM Monitor 2' selected”", repr(h[-3:]))
    t = transport_state(app)
    ev.expect(shown_value(app, "OutDevice", "Header") == MONITOR2 and t["PlayPause"]["enabled"] and t["Hold"]["enabled"],
              "Out shows “TM Monitor 2”; Play and Hold can be used",
              "Out %r, Play enabled %r, Hold enabled %r" % (shown_value(app, "OutDevice", "Header"), t["PlayPause"]["enabled"],
                                                            t["Hold"]["enabled"]))
    m = midi.mark()
    app.click(name="Hold")
    ev.expect(midi.wait_for("Note On 60 (C4) v100 ch1", m, port=MONITOR2, timeout=1.5) is not None,
              "(Hold, pressed, sends its note to TM Monitor 2)", repr(midi.texts(m, port=MONITOR2)))


@check("setup-97")
def setup_97(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR2)
    app.click(name="Hold")
    app.wait(seconds=0.3)
    midi.remove(MONITOR2)
    wait_status(app, "Device disconnected: TM Monitor 2")
    time.sleep(1.0)
    m = midi.mark()
    midi.output(MONITOR2)
    midi.wait_for("Note On 60 (C4) v100 ch1", m, port=MONITOR2, timeout=2.0)
    app.wait(seconds=0.3)
    got = midi.texts(m, port=MONITOR2)
    ev.expect("CC 12 = 64 ch1" in got and "Note On 60 (C4) v100 ch1" in got,
              "TM Monitor 2 receives CC 12 = 64 on channel 1 and Note On 60 (C4) velocity 100 on channel 1", repr(got))


@check("setup-98")
def setup_98(app, midi, ev):
    pair = Pair(midi, "Tempera")
    try:
        afresh(app, midi)
        ev.equal(shown_value(app, "OutDevice", "Header"), "Tempera", "(Out is Tempera at the first start)")
        app.stop()
        pair.remove()
        app.restart()
        start_out = shown_value(app, "OutDevice", "Header")
        ev.note("Out at the second start, without Tempera: %r; the saved Out then: %r"
                % (start_out, defaults_read("MidiOutputDevice")))
        before = len(history(app))
        pair.add()
        wait_entry(app, "Device connected: Tempera", after=before)
        app.wait(seconds=0.5)
        h = texts_of(history(app))[before:]
        ports = shown_value(app, "OutDevice", "Header"), shown_value(app, "InDevice", "Header")
        ev.expect(ports == ("Tempera", "Tempera") and "Output 'Tempera' selected" in h and "Input 'Tempera' selected" in h,
                  "Out and In show “Tempera” and the Log has “Output 'Tempera' selected” and “Input 'Tempera' selected”",
                  "Out and In show %r (Out showed %r before Tempera came back); new Log entries %r" % (ports, start_out, h))
        # a port chosen by hand is never replaced
        header_out(app, MONITOR)
        before = len(history(app))
        pair.remove()
        wait_entry(app, "Device disconnected: Tempera", after=before)
        pair.add()
        wait_entry(app, "Device connected: Tempera", after=before)
        app.wait(seconds=0.5)
        ev.equal(shown_value(app, "OutDevice", "Header"), MONITOR,
                 "after TM Monitor is chosen by hand, the Tempera going and coming back leaves Out on it")
    finally:
        pair.close()


@check("setup-99")
def setup_99(app, midi, ev):
    header_in(app, SENDER)
    midi.remove(SENDER)
    want = "Device disconnected: TM Sender"
    ev.equal(wait_status(app, want), want, "the status line reads “%s”" % want)
    ev.equal(shown_value(app, "InDevice", "Header"), SELECT, "In shows “Choose a device”")


@check("setup-100")
def setup_100(app, midi, ev):
    header_in(app, SENDER)
    midi.remove(SENDER)
    wait_status(app, "Device disconnected: TM Sender")
    time.sleep(1.0)
    before = len(history(app))
    midi.input(SENDER)
    h = wait_entry(app, "Input 'TM Sender' selected", after=before)
    app.wait(seconds=0.3)
    tempera_note(midi, 14)
    app.wait(seconds=0.6)
    ev.expect(shown_value(app, "InDevice", "Header") == SENDER and "Input 'TM Sender' selected" in h,
              "In shows “TM Sender” and the Log has “Input 'TM Sender' selected”",
              "In %r; new Log entries %r" % (shown_value(app, "InDevice", "Header"), h))
    ev.equal(colour_at(app, 2, 3), "Blue", "a Blue emitter appears at column 2, row 3")


@check("setup-101")
def setup_101(app, midi, ev):
    with_monitor2(app, midi)
    open_settings(app)
    pick(app, "ClockToMenu", MONITOR2, "PageSetup")
    shown = [shown_value(app, "ClockToMenu", "PageSetup")]
    midi.remove(MONITOR2)
    wait_status(app, "Device disconnected: TM Monitor 2")
    shown.append(shown_value(app, "ClockToMenu", "PageSetup"))
    time.sleep(1.0)
    shown.append(shown_value(app, "ClockToMenu", "PageSetup"))
    before = len(history(app))
    midi.output(MONITOR2)
    wait_entry(app, "Clock to: TM Monitor 2", after=before)
    app.wait(frames=3)
    shown.append(shown_value(app, "ClockToMenu", "PageSetup"))
    h = texts_of(history(app))
    ev.expect(ends_with(h, ["Device connected: TM Monitor 2", "Clock to: TM Monitor 2"]),
              "the Log's newest entries are “Device connected: TM Monitor 2” then “Clock to: TM Monitor 2”", repr(h[-3:]))
    ev.expect(all(s == MONITOR2 for s in shown), "Ports › Clock to shows “TM Monitor 2” throughout",
              "chosen, gone, 1 s later, back: %r" % shown)


@check("setup-102")
def setup_102(app, midi, ev):
    header_in(app, SENDER)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    pick(app, "ClockFromMenu", KEYS, "PagePlay")
    midi.clock(SENDER, 100, beats=30)
    midi.remove(KEYS)
    wait_status(app, "Device disconnected: TM Keys")
    app.wait(seconds=1.0)
    warning = app.text("ClockFromWarning") if app.exists(name="ClockFromWarning") else None
    ev.expect(shown_value(app, "ClockFromMenu", "PagePlay") == KEYS and warning == "! Not connected, so nothing comes in",
              "while it's gone Clock from still shows TM Keys, and under it “! Not connected, so nothing comes in”",
              "%r, %r" % (shown_value(app, "ClockFromMenu", "PagePlay"), warning))
    ev.equal((app.text("ClockStatus"), app.text("BpmValue")), ("Clock from: not connected", "128"),
             "In's clock isn't followed instead: the status line's left end reads “Clock from: not connected” and Tempo stays at 128")
    app.page("Compose")
    app.wait(frames=3)
    ev.equal(app.text("ClockStatus"), "Clock from: not connected", "on Compose it reads the same")
    app.page("Play")
    midi.cancel(SENDER)
    before = len(history(app))
    midi.input(KEYS)
    wait_entry(app, "Clock from: TM Keys", after=before)
    app.wait(frames=3)
    ev.expect(not app.exists(name="ClockFromWarning"), "the line under Clock from goes once TM Keys is back",
              app.text("ClockFromWarning") if app.exists(name="ClockFromWarning") else "")
    h = texts_of(history(app))
    ev.expect(ends_with(h, ["Device connected: TM Keys", "Clock from: TM Keys"]),
              "the Log's newest entries are “Device connected: TM Keys” then “Clock from: TM Keys”", repr(h[-3:]))


@check("setup-103")
def setup_103(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    pick(app, "ClockToMenu", MONITOR2, "PagePlay")
    midi.remove(MONITOR2)
    wait_status(app, "Device disconnected: TM Monitor 2")
    app.wait(seconds=0.3)
    ev.note("Clock to shows %r after TM Monitor 2 went" % shown_value(app, "ClockToMenu", "PagePlay"))
    m = midi.mark()
    app.key("space")
    app.wait(seconds=60 / 128 * 2)
    app.key("b")
    app.wait(seconds=0.3)
    n = clock_count(midi, m, MONITOR)
    ev.expect(n == 0, "TM Monitor receives no Clock messages (the clock was meant for TM Monitor 2 only)",
              "TM Monitor received %d Clock messages" % n)


@check("setup-104")
def setup_104(app, midi, ev):
    header_out(app, MONITOR)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.wait(seconds=0.3)
    midi.send(KEYS, 0x90, 64, 90)
    ev.expect(midi.wait_for("Note On 64 (E4) v90 ch1", timeout=2) is not None, "(the key sounds on TM Monitor)", repr(midi.texts()))
    m = midi.mark()
    midi.remove(KEYS)
    wait_status(app, "Device disconnected: TM Keys")
    app.wait(seconds=0.4)
    got = midi.texts(m, port=MONITOR)
    ev.expect("Note Off 64 (E4) ch1" in got, "TM Monitor receives Note Off 64 (E4) on channel 1", repr(got))


@check("setup-105")
def setup_105(app, midi, ev):
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    midi.remove(KEYS)
    wait_status(app, "Device disconnected: TM Keys")
    app.wait(frames=3)
    shown = shown_value(app, "KeysFrom", "PageSetup")
    open_menu(app, "KeysFrom", "PageSetup")
    items = [l for l, _, _ in open_items(app)]
    close_menu(app)
    ev.equal(shown, KEYS, "Ports › Keys from still shows “TM Keys”")
    ev.expect(items and items[-1] == KEYS, "its menu lists it last", repr(items))


@check("setup-106")
def setup_106(app, midi, ev):
    header_out(app, MONITOR)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    midi.remove(KEYS)
    wait_status(app, "Device disconnected: TM Keys")
    time.sleep(1.0)
    before = len(history(app))
    midi.input(KEYS)
    wait_entry(app, "Keys from: TM Keys", after=before)
    app.wait(seconds=0.3)
    h = texts_of(history(app))[before:]
    want = "Keys from: TM Keys"
    ok = "Device connected: TM Keys" in h and want in h and h.index(want) > h.index("Device connected: TM Keys")
    ev.expect(ok, "the Log has “%s” after “Device connected: TM Keys”" % want, repr(h))
    m = midi.mark()
    midi.send(KEYS, 0x90, 64, 90)
    got = midi.wait_for("Note On 64 (E4) v90 ch1", m, timeout=2)
    ev.expect(got is not None, "TM Monitor receives Note On 64 (E4) velocity 90 on channel 1", repr(midi.texts(m)))


def menus_with(app, name, copies):
    """For each (menu, where) the copy's choices hold the name: {label: bool}."""
    out = {}
    for menu, where, label in copies:
        try:
            _, choices, _ = value_anywhere(app, menu, where)
        except Exception as e:
            choices = None
        out[label] = bool(choices and name in choices)
    return out


@check("setup-107")
def setup_107(app, midi, ev):
    ev.note("Start afresh has no TM Monitor 2, so the plan's first step (remove it, start again) is where this starts")
    out_before = shown_value(app, "OutDevice", "Header")
    r = None
    midi.output(MONITOR2)
    want = "Device connected: TM Monitor 2"
    ev.equal(wait_status(app, want), want, "the status line reads “%s”" % want)
    found = menus_with(app, MONITOR2, [("OutDevice", "Header", "header's Out"), ("OutDevice", "PageSetup", "Setup › Ports › Out"),
                                      ("ClockToMenu", "PageSetup", "Setup › Ports › Clock to"),
                                      ("ClockToMenu", "PagePlay", "Play › Clock › Clock to")])
    open_menu(app, "OutDevice", "Header")
    items = [l for l, _, _ in open_items(app)]
    close_menu(app)
    found["header's Out, opened"] = MONITOR2 in items
    ev.expect(all(found.values()), "TM Monitor 2 is in the header's Out menu, Setup › Ports › Out and Clock to, and Play › "
              "Clock › Clock to", repr(found))
    ev.equal(shown_value(app, "OutDevice", "Header"), out_before, "Out still shows the port it showed before (%s)" % out_before)


@check("setup-108")
def setup_108(app, midi, ev):
    afresh(app, midi, remove=(KEYS,))
    midi.input(KEYS)
    want = "Device connected: TM Keys"
    ev.equal(wait_status(app, want), want, "the status line reads “%s”" % want)
    found = menus_with(app, KEYS, [("InDevice", "Header", "header's In"), ("InDevice", "PageSetup", "Setup › Ports › In"),
                                   ("ClockFromMenu", "PageSetup", "Setup › Ports › Clock from"),
                                   ("KeysFrom", "PageSetup", "Setup › Ports › Keys from"),
                                   ("ClockFromMenu", "PagePlay", "Play › Clock › Clock from"),
                                   ("KeysFrom", "PageRecord", "Record › Voice › Keys from")])
    ev.expect(all(found.values()), "TM Keys is in the header's In menu, Setup › Ports › In, Clock from and Keys from, Play › "
              "Clock › Clock from and Record › Voice › Keys from", repr(found))


@check("setup-109")
def setup_109(app, midi, ev):
    before = len(history(app))
    pair = Pair(midi, "TM Pair")
    try:
        wait_entry(app, "Device connected: TM Pair", after=before)
        app.wait(seconds=1.0)
        open_log(app)
        h = texts_of(history(app))[before:]
        n = h.count("Device connected: TM Pair")
        ev.expect(n == 1, "the Log has exactly one new “Device connected: TM Pair” entry", "%d (new entries %r)" % (n, h))
    finally:
        pair.close()


@check("setup-110")
def setup_110(app, midi, ev):
    want = "Device connected: TM Monitor 3"
    t0 = time.time()
    midi.output(MONITOR3)
    seen_at = None
    while time.time() - t0 < 2.0:
        if app.status() == want:
            seen_at = time.time() - t0
            break
    try:
        ev.expect(seen_at is not None and seen_at <= 0.5, "“%s” is on the status line within 0.5 seconds" % want,
                  "seen after %s" % ("%.2f s" % seen_at if seen_at is not None else "more than 2 s (status %r)" % app.status()))
    finally:
        midi.remove(MONITOR3)


# ---- ports that can't be opened ----

@check("setup-111")
def setup_111(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR)
    open_menu(app, "OutDevice", "Header")
    items = [l for l, _, _ in open_items(app)]
    ev.expect(MONITOR2 in items, "(the open list has TM Monitor 2)", repr(items))
    midi.remove(MONITOR2)
    time.sleep(0.6)
    still = [l for l, _, _ in open_items(app)]
    ev.note("the list after TM Monitor 2 went: %r" % still)
    r = click_item(app, MONITOR2, watch=["Message"], watchFrames=10)
    app.wait(frames=5)
    seen = watched(r) + [app.status()]
    fail = next((s for s in seen if s and s.startswith("Failed to open output TM Monitor 2: ")), None)
    ev.expect(fail is not None, "the status line reads “Failed to open output TM Monitor 2: …”", repr(seen))
    out = shown_value(app, "OutDevice", "Header")
    t = transport_state(app)
    ev.expect(out == SELECT and not t["PlayPause"]["enabled"] and not t["Hold"]["enabled"],
              "Out shows “Choose a device”; Play and Hold are dimmed",
              "Out %r, Play enabled %r, Hold enabled %r" % (out, t["PlayPause"]["enabled"], t["Hold"]["enabled"]))
    text, red, cls, colour = in_red(app, "Failed to open output TM Monitor 2: ")
    ev.expect(text is not None and red, "the Log has it in red", "%r, %s, %s" % (text, cls, colour))


@check("setup-112")
def setup_112(app, midi, ev):
    open_menu(app, "InDevice", "Header")
    items = [l for l, _, _ in open_items(app)]
    ev.expect(KEYS in items, "(the open list has TM Keys)", repr(items))
    midi.remove(KEYS)
    time.sleep(0.6)
    r = click_item(app, KEYS, watch=["Message"], watchFrames=10)
    app.wait(frames=5)
    seen = watched(r) + [app.status()]
    fail = next((s for s in seen if s and s.startswith("Failed to open input TM Keys: ")), None)
    ev.expect(fail is not None, "the status line reads “Failed to open input TM Keys: …”", repr(seen))
    ev.equal(shown_value(app, "InDevice", "Header"), SELECT, "In shows “Choose a device”")
    text, red, cls, colour = in_red(app, "Failed to open input TM Keys: ")
    ev.expect(text is not None and red, "the Log has it in red", "%r, %s, %s" % (text, cls, colour))
