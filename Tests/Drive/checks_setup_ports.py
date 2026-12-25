"""Setup › Settings › Ports (mac-setup-ports): the menus In, Out, Clock from, Clock to and Keys from, their copies (header,
Play › Clock, Record › Voice) and where each port's MIDI goes."""

import time

from common import out_monitor
from drive import MONITOR, MONITOR2, SENDER, KEYS, now_ns
from plan import check
from setup_helpers import (with_monitor2, pick, open_menu, open_items, close_menu, menu_list, shown_value, value_anywhere,
                           history, texts_of, open_settings, wait_status, watched, opens, menu_index, bpm,
                           clock_count, wait_history, midi_log, lines_with)


def header_in(app, name):
    pick(app, "InDevice", name, "Header")


def header_out(app, name):
    pick(app, "OutDevice", name, "Header")


def receive_mode(app):
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")


# ---- each copy shows the choice made in another ----

@check("setup-1")
def setup_1(app, midi, ev):
    header_out(app, MONITOR)
    open_settings(app)
    ev.equal(shown_value(app, "OutDevice", "PageSetup"), MONITOR, "Setup › Settings › Ports › Out shows “TM Monitor”")


@check("setup-2")
def setup_2(app, midi, ev):
    with_monitor2(app, midi)
    open_settings(app)
    pick(app, "OutDevice", MONITOR2, "PageSetup")
    ev.equal(shown_value(app, "OutDevice", "Header"), MONITOR2, "the header's Out shows “TM Monitor 2”")


@check("setup-3")
def setup_3(app, midi, ev):
    header_in(app, SENDER)
    open_settings(app)
    ev.equal(shown_value(app, "InDevice", "PageSetup"), SENDER, "Setup › Settings › Ports › In shows “TM Sender”")


@check("setup-4")
def setup_4(app, midi, ev):
    open_settings(app)
    pick(app, "InDevice", SENDER, "PageSetup")
    ev.equal(shown_value(app, "InDevice", "Header"), SENDER, "the header's In shows “TM Sender”")


@check("setup-5")
def setup_5(app, midi, ev):
    app.page("Play")
    pick(app, "ClockToMenu", "None", "PagePlay")
    open_settings(app)
    ev.equal(shown_value(app, "ClockToMenu", "PageSetup"), "None", "Ports › Clock to shows “None”")


@check("setup-6")
def setup_6(app, midi, ev):
    with_monitor2(app, midi)
    open_settings(app)
    pick(app, "ClockToMenu", MONITOR2, "PageSetup")
    app.page("Play")
    ev.equal(shown_value(app, "ClockToMenu", "PagePlay"), MONITOR2, "Clock › Clock to shows “TM Monitor 2”")


@check("setup-7")
def setup_7(app, midi, ev):
    receive_mode(app)
    open_settings(app)
    pick(app, "ClockFromMenu", KEYS, "PageSetup")
    app.page("Play")
    ev.equal(shown_value(app, "ClockFromMenu", "PagePlay"), KEYS, "Clock › Clock from shows “TM Keys”")


@check("setup-8")
def setup_8(app, midi, ev):
    receive_mode(app)
    pick(app, "ClockFromMenu", KEYS, "PagePlay")
    open_settings(app)
    ev.equal(shown_value(app, "ClockFromMenu", "PageSetup"), KEYS, "Ports › Clock from shows “TM Keys”")


@check("setup-9")
def setup_9(app, midi, ev):
    app.page("Record")
    pick(app, "KeysFrom", KEYS, "PageRecord")
    open_settings(app)
    ev.equal(shown_value(app, "KeysFrom", "PageSetup"), KEYS, "Ports › Keys from shows “TM Keys”")


@check("setup-10")
def setup_10(app, midi, ev):
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.page("Record")
    ev.equal(shown_value(app, "KeysFrom", "PageRecord"), KEYS, "Voice › Keys from shows “TM Keys”")


# ---- what each menu offers ----

def system_ports(midi, kind):
    return [name for k, name in midi.ports() if k == kind]


def ports_listed(items, others=("Choose a device", "Connect a device", "None")):
    return [l for l, _ in items if l not in others]


@check("setup-11")
def setup_11(app, midi, ev):
    open_settings(app)
    items = menu_list(app, "InDevice", "PageSetup")
    listed = ports_listed(items)
    inputs = system_ports(midi, "src")
    ev.expect(sorted(listed) == sorted(set(inputs)) and len(listed) == len(set(listed)) and SENDER in listed and KEYS in listed
              and [l for l, _ in items].count("None") == 1,
              "the list holds “None”, TM Sender, TM Keys and every other MIDI input on the Mac, each once",
              "list %r; the Mac's inputs %r" % ([l for l, _ in items], inputs))


@check("setup-12")
def setup_12(app, midi, ev):
    with_monitor2(app, midi)
    open_settings(app)
    items = menu_list(app, "OutDevice", "PageSetup")
    listed = ports_listed(items)
    outputs = system_ports(midi, "dst")
    ev.expect(sorted(listed) == sorted(set(outputs)) and len(listed) == len(set(listed)) and MONITOR in listed and MONITOR2 in listed,
              "the list holds TM Monitor, TM Monitor 2 and every other MIDI output on the Mac, each once",
              "list %r; the Mac's outputs %r" % ([l for l, _ in items], outputs))


@check("setup-13")
def setup_13(app, midi, ev):
    receive_mode(app)
    open_settings(app)
    items = [l for l, _ in menu_list(app, "ClockFromMenu", "PageSetup")]
    inputs = system_ports(midi, "src")
    ev.expect(items[:1] == ["Same as In"] and sorted(items[1:]) == sorted(inputs),
              "the first choice is “Same as In”, then each input port (TM Sender, TM Keys, …)", repr(items))


@check("setup-14")
def setup_14(app, midi, ev):
    with_monitor2(app, midi)
    open_settings(app)
    items = [l for l, _ in menu_list(app, "ClockToMenu", "PageSetup")]
    outputs = system_ports(midi, "dst")
    ev.expect(items[:2] == ["Same as Out", "None"] and sorted(items[2:]) == sorted(outputs),
              "the choices are “Same as Out”, “None”, then each output port (TM Monitor, TM Monitor 2, …)", repr(items))


@check("setup-15")
def setup_15(app, midi, ev):
    header_in(app, SENDER)
    open_settings(app)
    items = [l for l, _ in menu_list(app, "KeysFrom", "PageSetup")]
    others = [n for n in system_ports(midi, "src") if n != SENDER]
    ev.expect(items[:1] == ["None"] and SENDER not in items and KEYS in items and sorted(items[1:]) == sorted(others),
              "the first choice is “None”, then every input port except TM Sender (TM Keys is there)", repr(items))


@check("setup-16")
def setup_16(app, midi, ev):
    header_in(app, SENDER)
    open_menu(app, "InDevice", "Header")
    items = [(l, c) for l, c, _ in open_items(app)]
    close_menu(app)
    labels = [l for l, _ in items]
    chosen = [l for l, c in items if c]
    ev.expect("Choose a device" not in labels and labels[:1] == ["None"] and chosen == [SENDER],
              "“Choose a device” is no longer in the list, which starts with “None”; TM Sender is shown as chosen",
              "list %r, ticked %r" % (labels, chosen))


@check("setup-17")
def setup_17(app, midi, ev):
    open_settings(app)
    within = {"name": "SetupSettings"}
    caps = [e.get("text") for e in app.find(cls="cap", within=within)]
    ev.expect("PORTS" in caps, "the group is headed “PORTS”", repr(caps))
    notes = {
        "In": "The Tempera, so the app can follow and record it. Also at the top right.",
        "Out": "Where frames, sounds and notes go. Also at the top right.",
        "Clock from": "Receive follows this clock. Also on Play.",
        "Clock to": "Send drives this device. None sends no clock. Also on Play.",
        "Keys from": "A keyboard played through the app to the Tempera. Also on Record.",
    }
    labels = app.find(cls="field-label", within=within)
    shown_notes = app.find(cls="setting-note", within=within)
    for label, note in notes.items():
        l = next((e for e in labels if e.get("text") == label), None)
        n = next((e for e in shown_notes if e.get("text") == note), None)
        # under its control: the note starts below the control's label, before the next control, in the same column
        under = l is not None and n is not None and 0 < n["rect"][1] - l["rect"][1] < 60 and abs(n["rect"][0] - l["rect"][0]) < 200
        nearest = None
        if l is not None:
            below = [e for e in shown_notes if e["rect"][1] > l["rect"][1] and abs(e["rect"][0] - l["rect"][0]) < 200]
            nearest = min(below, key=lambda e: e["rect"][1]).get("text") if below else None
        ev.expect(under and nearest == note, "under %s: “%s”" % (label, note), "the note under %s reads %r" % (label, nearest))


# ---- when Clock from and Clock to can be used ----

def dimmed_and_closed(app, menu):
    e = menu_index(app, menu, "PageSetup")[1]
    return (not e["enabled"]) and not opens(app, menu, "PageSetup"), e["enabled"]


@check("setup-18")
def setup_18(app, midi, ev):
    open_settings(app)
    closed, enabled = dimmed_and_closed(app, "ClockFromMenu")
    ev.expect(closed, "Ports › Clock from is dimmed and its menu doesn't open when clicked", "enabled %r" % enabled)
    to = menu_index(app, "ClockToMenu", "PageSetup")[1]
    ev.expect(to["enabled"] and opens(app, "ClockToMenu", "PageSetup"), "Clock to is usable", "enabled %r" % to["enabled"])


@check("setup-19")
def setup_19(app, midi, ev):
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    open_settings(app)
    closed, enabled = dimmed_and_closed(app, "ClockFromMenu")
    ev.expect(closed, "Ports › Clock from is dimmed and its menu doesn't open when clicked", "enabled %r" % enabled)


@check("setup-20")
def setup_20(app, midi, ev):
    receive_mode(app)
    open_settings(app)
    open_menu(app, "ClockFromMenu", "PageSetup")
    items = [l for l, _, _ in open_items(app)]
    close_menu(app)
    ev.expect(len(items) > 0 and items[0] == "Same as In", "the Clock from menu opens with its choices", repr(items))


def record_now(app):
    app.page("Record")
    app.seg("RecordTriggerSeg", "Now")
    app.click(name="RecordTransport")
    app.wait(frames=5)


@check("setup-21")
def setup_21(app, midi, ev):
    header_in(app, SENDER)
    header_out(app, MONITOR)
    receive_mode(app)
    record_now(app)
    state = app.get("MidiRecorder:State")
    open_settings(app)
    ev.note("recorder state while checking: %s" % state)
    f, fe = dimmed_and_closed(app, "ClockFromMenu")
    t, te = dimmed_and_closed(app, "ClockToMenu")
    ev.expect(state == "Recording", "(the recording runs)", repr(state))
    ev.expect(f and t, "Ports › Clock from and Ports › Clock to are dimmed and don't open",
              "Clock from enabled %r, Clock to enabled %r" % (fe, te))


@check("setup-22")
def setup_22(app, midi, ev):
    header_in(app, SENDER)
    header_out(app, MONITOR)
    record_now(app)
    state = app.get("MidiRecorder:State")
    open_settings(app)
    ev.expect(state == "Recording", "(the recording runs)", repr(state))
    ev.expect(opens(app, "KeysFrom", "PageSetup"), "the Keys from menu opens", "clicked Keys from")
    i = menu_index(app, "InDevice", "PageSetup")[1]
    o = menu_index(app, "OutDevice", "PageSetup")[1]
    ev.expect(i["enabled"] and o["enabled"], "In and Out are not dimmed", "In enabled %r, Out enabled %r" % (i["enabled"], o["enabled"]))


@check("setup-23")
def setup_23(app, midi, ev):
    header_out(app, MONITOR)
    app.key("k")
    # The plan's steps leave frame 2 of 2 current, and Play from the last frame with Loop on loops over that one frame,
    # which stops playback by design: back to frame 1 first (as for M183), so it plays.
    ev.note("plan step added: the frame bar's Start after K, so playback doesn't stop at once")
    app.click(name="FrameStart")
    app.page("Play")
    app.seg("LoopSeg", "On")
    app.key("space")
    app.wait(seconds=0.6)
    open_settings(app)
    playing = app.text("PlayPause")
    open_menu(app, "ClockToMenu", "PageSetup")
    items = [l for l, _, _ in open_items(app)]
    close_menu(app)
    ev.expect(playing == "Pause", "(it plays)", "the play button reads %r" % playing)
    ev.expect(items[:2] == ["Same as Out", "None"], "the Clock to menu opens with its choices", repr(items))


# ---- what choosing a separate clock port says, and where clock goes ----

def said_once(app, ev, r, want, start):
    """The status line shows want, and the Log's one entry starting with start is it."""
    app.wait(frames=3)
    entries = [t for t in texts_of(history(app)) if t.startswith(start)]
    ev.expect(want in watched(r) and app.status() == want, "the status line reads “%s”" % want,
              "shown %r, now %r" % (watched(r), app.status()))
    ev.equal(entries, [want], "the Log has it once")


@check("setup-24")
def setup_24(app, midi, ev):
    with_monitor2(app, midi)
    open_settings(app)
    r = pick(app, "ClockToMenu", MONITOR2, "PageSetup", watch=["Message"])
    said_once(app, ev, r, "Clock to: TM Monitor 2", "Clock to")


@check("setup-25")
def setup_25(app, midi, ev):
    header_in(app, SENDER)
    # Clock from can only be picked in Receive (it's dimmed in Internal and Send): the plan's corrected steps
    receive_mode(app)
    open_settings(app)
    r = pick(app, "ClockFromMenu", KEYS, "PageSetup", watch=["Message"])
    said_once(app, ev, r, "Clock from: TM Keys", "Clock from")


@check("setup-26")
def setup_26(app, midi, ev):
    header_in(app, SENDER)
    receive_mode(app)
    open_settings(app)
    before = len(history(app))
    pick(app, "ClockFromMenu", SENDER, "PageSetup")
    app.wait(seconds=0.3)
    new = texts_of(history(app))[before:]
    ev.equal(new, ["Clock from: TM Sender"], "the Log's only new entry is “Clock from: TM Sender”")
    n = len(midi_log(wait=0.2))
    midi.send(SENDER, 0x90, 60, 100)
    lines = midi_log(wait=0.5)[n:]
    came, twice = lines_with(lines, "  IN ", "Note On   60 v100"), lines_with(lines, "  CLK", "Note On   60 v100")
    ev.expect(len(came) == 1 and not twice, "the MIDI log has the note once, on an “IN ” line, with no “CLK” line for it",
              repr(lines))


@check("setup-27")
def setup_27(app, midi, ev):
    with_monitor2(app, midi)
    header_out(app, MONITOR)
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    pick(app, "ClockToMenu", MONITOR2, "PagePlay")
    app.wait(seconds=0.3)
    m = midi.mark()
    app.key("space")
    app.wait(seconds=60 / 128 * 2)
    app.key("b")
    app.wait(seconds=0.3)
    pulses2 = [x for x in midi.since(m, port=MONITOR2, clock=True) if x.bytes[0] == 0xF8]
    rate = None
    if len(pulses2) > 2:
        beats = (pulses2[-1].t - pulses2[0].t) / (60e9 / 128)
        rate = (len(pulses2) - 1) / beats if beats > 0 else None
    ev.expect(rate is not None and abs(rate - 24) < 1, "TM Monitor 2 receives Clock messages (24 a beat) while playing",
              "%d Clocks, %s a beat" % (len(pulses2), "%.2f" % rate if rate else "-"))
    ev.equal(clock_count(midi, m, MONITOR), 0, "TM Monitor receives no Clock messages")


@check("setup-28")
def setup_28(app, midi, ev):
    header_in(app, SENDER)
    header_out(app, MONITOR)
    receive_mode(app)
    pick(app, "ClockFromMenu", KEYS, "PagePlay")
    app.wait(seconds=0.3)
    start = now_ns() + 30_000_000
    midi.clock(port=KEYS, bpm=90, beats=4, start=start)
    midi.clock(port=SENDER, bpm=150, beats=4, start=start + 1_000_000)
    app.wait(seconds=60 / 90 * 4 + 0.6)
    ev.equal(bpm(app), "90", "Tempo's BPM shows 90")


# ---- Keys from ----

@check("setup-29")
def setup_29(app, midi, ev):
    open_settings(app)
    r = pick(app, "KeysFrom", KEYS, "PageSetup", watch=["Message"])
    said_once(app, ev, r, "Keys from: TM Keys", "Keys from")


@check("setup-30")
def setup_30(app, midi, ev):
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    r = pick(app, "KeysFrom", "None", "PageSetup", watch=["Message"])
    seen = watched(r)
    ev.expect("Keys from: None" in seen and app.status() == "Keys from: None", "the status line reads “Keys from: None”",
              "shown %r, now %r" % (seen, app.status()))


@check("setup-31")
def setup_31(app, midi, ev):
    header_out(app, MONITOR)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.wait(seconds=0.3)
    m = midi.mark()
    midi.send(KEYS, 0x94, 64, 90)
    midi.wait_for("Note On 64 (E4) v90 ch1", m, timeout=2)
    app.wait(seconds=0.3)
    got = midi.texts(m)
    ev.expect("Note On 64 (E4) v90 ch1" in got and not any("ch5" in t for t in got),
              "the monitor receives Note On 64 (E4) velocity 90 on channel 1, and nothing on channel 5", repr(got))


@check("setup-32")
def setup_32(app, midi, ev):
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    pick(app, "InDevice", KEYS, "PageSetup")
    app.wait(frames=3)
    h = texts_of(history(app))
    ev.expect("Keys from: None, as TM Keys is In" in h[-4:], "the Log's newest entries include “Keys from: None, as TM Keys is In”",
              repr(h[-4:]))
    ev.equal(shown_value(app, "KeysFrom", "PageSetup"), "None", "Ports › Keys from shows “None”")


@check("setup-33")
def setup_33(app, midi, ev):
    open_settings(app)
    pick(app, "InDevice", KEYS, "PageSetup")
    items = [l for l, _ in menu_list(app, "KeysFrom", "PageSetup")]
    ev.expect(KEYS not in items and SENDER in items, "TM Keys isn't in the Keys from list; TM Sender is", repr(items))


@check("setup-34")
def setup_34(app, midi, ev):
    header_in(app, SENDER)
    header_out(app, MONITOR)
    # Clock from can only be picked in Receive (plan corrected)
    receive_mode(app)
    open_settings(app)
    pick(app, "ClockFromMenu", KEYS, "PageSetup")
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.wait(seconds=0.3)
    m = midi.mark()
    midi.send(KEYS, 0x90, 62, 100)
    got = midi.wait_for("Note On 62 (D4) v100 ch1", m, timeout=2)
    ev.expect(got is not None, "the monitor receives Note On 62 (D4) velocity 100 on channel 1", repr(midi.texts(m)))
    h = texts_of(history(app))
    ev.expect(not any(t.startswith("Failed to open") for t in h), "no “Failed to open …” entry is in the Log",
              repr([t for t in h if "ailed" in t]))


@check("setup-35")
def setup_35(app, midi, ev):
    header_in(app, SENDER)
    header_out(app, MONITOR)
    receive_mode(app)
    open_settings(app)
    pick(app, "ClockFromMenu", KEYS, "PageSetup")
    pick(app, "KeysFrom", KEYS, "PageSetup")
    pick(app, "KeysFrom", "None", "PageSetup")
    app.wait(seconds=0.3)
    midi.clock(port=KEYS, bpm=100, beats=4)
    app.wait(seconds=60 / 100 * 4 + 0.6)
    ev.equal(bpm(app), "100", "Tempo's BPM shows 100")
