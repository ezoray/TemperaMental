"""The checks for the messages, hints and tooltips reworded on 2026-12-25 (draft Docs/test-plan/drafts/messages.json):
settings said once and only when they change, file problems in plain words, incoming MIDI in words, hints that follow what
they're about. Messages that belong to one control are in its area's checks. The helpers are the areas' own.
"""

import os
import subprocess

from common import colour_at, out_monitor, test_frames
from drive import KEYS, MONITOR, SENDER
from plan import check
from checks_compose import history, load, new_messages, tooltip
from checks_record_takes import message_after
from checks_setup_log import Clipboard, entries
from checks_sound import BLUE_VOLUME, drag_slider, readout, sound_page, value_text
from checks_transform import draw, kind, press, setting
from checks_transform_more import hint_is
from keys_helpers import open_keys, rebind
from setup_helpers import afresh, lines_with, midi_log, open_log, open_settings, pick, shown_value, watched
import record_helpers as rec

AMBER = "#f0a330ff"    # Studio.uss --on
SEP = "   ·   "


def in_sender(app):
    if app.text("InDevice") != SENDER:
        app.choose("InDevice", SENDER)
    app.wait(seconds=0.3)


def no_outputs(app, midi, ev):
    """Start afresh with no MIDI output: the helper's own is removed. Another app's on this Mac would still be there, so say
    so."""
    afresh(app, midi, remove=(MONITOR,))
    left = [name for kind, name in midi.ports() if kind == "dst"]
    ev.expect(not left, "(no MIDI output is there)", "still there: %r" % left)


def came(app, midi, *messages, seconds=1.0):
    """Sends messages from a port, then every text the message line shows for a while: [port, status, data …]."""
    before = app.status()
    for port, status, *data in messages:
        midi.send(port, status, *data)
    shown = app.send("wait", seconds=seconds, watch=["Message"], watchFrames=1, _timeout=seconds + 30)["watched"]["Message"]
    return [t for t in shown if t != before]


# ======================================================================================================================
# mac-messages-line: settings, files and incoming MIDI
# ======================================================================================================================

@check("messages-1")
def messages_1(app, midi, ev):
    rec.record_page(app)
    line, before = app.status(), history(app)
    r = app.click(text="Either", within={"name": "RecordTriggerSeg"}, watch=["Message"], watchFrames=30)
    ev.expect(app.seg_value("RecordTriggerSeg") == "Either" and set(watched(r)) <= {line} and app.status() == line,
              "Either stays lit and the message line doesn't change", "%r lit; the line showed %r, was %r"
              % (app.seg_value("RecordTriggerSeg"), watched(r), line))
    ev.equal(new_messages(app, before), [], "Setup › Log has no “Trigger: Either”")


@check("messages-2")
def messages_2(app, midi, ev):
    app.click_cell(1, 1)
    said = load(app, "Damaged.mid")
    want = "Couldn't load that file: it's damaged"
    ev.equal((said, app.status()), ([want], want), "The message line says “%s”" % want)
    ev.equal((app.readouts()["FRAME"], colour_at(app, 1, 1)), ("1 / 1", "Blue"),
             "FRAME still shows “1 / 1”, and Blue is still at column 1, row 1")


@check("messages-3")
def messages_3(app, midi, ev):
    app.click_cell(1, 1)
    path = app.save_path("Locked.mid")
    with open(path, "wb") as f:
        f.write(b"locked")
    subprocess.run(["chflags", "uchg", path], check=True)
    try:
        said = load(app, button="Save", path=path)
        line = app.status()
        ev.expect(len(said) == 1 and line == said[0] and line.startswith("Couldn't save the file: ") and "Locked.mid" in line
                  and "/" not in line,
                  "The message line starts with “Couldn't save the file: ”, then the reason with the file's name, "
                  "not its whole path", "said %r, the line %r" % (said, line))
        with open(path, "rb") as f:
            ev.equal(f.read(), b"locked", "The locked file is as it was")
    finally:
        subprocess.run(["chflags", "nouchg", path])
        os.remove(path)


@check("messages-4")
def messages_4(app, midi, ev):
    no_outputs(app, midi, ev)
    said = load(app, "Pattern.mid")
    want = "Loaded 8 frames; canvas 5 and 3 Sound values not sent"
    ev.equal((said, app.status()), ([want], want), "The message line says “%s”" % want)


@check("messages-5")
def messages_5(app, midi, ev):
    open_log(app)
    app.click(name="ClearLog")
    app.key("k")
    app.wait(frames=4)
    ev.equal([text for _, text in entries(app)], ["New frame"], "(the Log's only entry is “New frame”)")
    with Clipboard():
        r = app.click(name="CopyAll", watch=["Message"], watchFrames=10)
        app.wait(frames=3)
    ev.expect("Copied 1 message" in watched(r) and app.status() == "Copied 1 message", "The message line says “Copied 1 message”",
              "shown %r, now %r" % (watched(r), app.status()))


@check("messages-6")
def messages_6(app, midi, ev):
    rec.record_page(app)
    app.choose("KeysFrom", KEYS)
    app.wait(seconds=0.5)
    before = history(app)
    shown = came(app, midi, (KEYS, 0x90, 64, 90))
    want = "Keys from: Note On E4, velocity 90, channel 1"
    ev.equal(shown, [want], "The message line shows “%s”" % want)
    ev.equal(new_messages(app, before), [], "Setup › Log doesn't keep it")


@check("messages-7")
def messages_7(app, midi, ev):
    in_sender(app)
    shown = came(app, midi, (SENDER, 0x9F, 98, 100), (SENDER, 0x8F, 98, 0))
    ev.equal(shown, ["In: Tempera selected Yellow"],
             "The message line shows “In: Tempera selected Yellow”, and nothing for the Note Off")


@check("messages-8")
def messages_8(app, midi, ev):
    in_sender(app)
    shown = came(app, midi, (SENDER, 0x9F, 14, 100)) + came(app, midi, (SENDER, 0x8F, 14, 0))
    ev.equal(shown, ["In: Tempera placed an emitter, track 2 row 3", "In: Tempera removed an emitter, track 2 row 3"],
             "The message line shows “In: Tempera placed an emitter, track 2 row 3”, then “In: Tempera removed an emitter, "
             "track 2 row 3”")


@check("messages-9")
def messages_9(app, midi, ev):
    in_sender(app)
    n = len(midi_log(wait=0.2))
    shown = came(app, midi, (SENDER, 0x90, 14, 100))
    want = "In: Note On D0, velocity 100, channel 1"
    ev.equal(shown, [want], "The message line shows “%s”" % want)
    lines = midi_log(wait=0.5)[n:]
    found = lines_with(lines, "  IN ", "ch1  Note On   14 v100")
    ev.expect(len(found) == 1 and "Tempera" not in found[0],
              "The MIDI log has the note on an “IN ” line, “ch1  Note On   14 v100”, with nothing about the Tempera", repr(lines))


# ======================================================================================================================
# mac-messages-hints: hints, tooltips and warnings
# ======================================================================================================================

@check("messages-10")
def messages_10(app, midi, ev):
    in_sender(app)
    rec.record_page(app)
    for option, want in (("Start", "Press Record, then Play"), ("Touch", "Press Record, then touch the Tempera"),
                         ("Now", "Press Record to start recording")):
        r = app.click(text=option, within={"name": "RecordTriggerSeg"}, watch=["Message"], watchFrames=10)
        app.wait(seconds=5)
        ev.expect("Trigger: " + option in watched(r) and app.status() == want,
                  "“Trigger: %s” shows, then the line rests on “%s”" % (option, want),
                  "shown %r, 5 s later %r" % (watched(r), app.status()))


@check("messages-11")
def messages_11(app, midi, ev):
    out_monitor(app)
    open_keys(app)
    rebind(app, "PlaybackPlayPause", "9")
    want = "9 plays from the current frame"
    ev.equal(message_after(app, lambda: app.page("Play"), want), want, "The message line says “%s”" % want)


@check("messages-12")
def messages_12(app, midi, ev):
    no_outputs(app, midi, ev)
    want = "Space plays on the grid only until you choose an Out"
    ev.equal(message_after(app, lambda: app.page("Play"), want), want, "The message line says “%s”" % want)


@check("messages-13")
def messages_13(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    rest = " Up and Down change how many. Latch makes it repeat at the rate while stopped."
    hint_is(ev, app, "Right adds 1 emitter at random, Left removes 1." + rest)
    press(app, "Up")
    hint_is(ev, app, "Right adds 2 emitters at random, Left removes 2." + rest)


@check("messages-14")
def messages_14(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    press(app, "Up")
    setting(app, "Latch", "On")
    press(app, "Right")
    hint_is(ev, app, "Random is latched: adds 2 every beat while stopped. Rec results adds each result as a new frame.")


@check("messages-15")
def messages_15(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    setting(app, "Rec results", "On")
    setting(app, "Latch", "On")
    press(app, "Right")
    hint_is(ev, app, "Shift is latched: right every beat while stopped. Each result becomes a new frame.")


@check("messages-16")
def messages_16(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    ev.equal(app.text("TransformColoursCaption"), "COLOUR TO SET", "The caption over the circles reads “COLOUR TO SET”")
    want = "Set Blue's directions and rate" + SEP + "Shift+1"
    ev.equal(tooltip(app, name="TransformBlue"), [want], "A tooltip reads “%s”" % want)


@check("messages-17")
def messages_17(app, midi, ev):
    out_monitor(app)
    test_frames(app, 4)
    app.seg("LoopSeg", "On")
    ev.equal(tooltip(app, name="PlayPause"), ["Play" + SEP + "Space"], "The tooltip opens on “Play   ·   Space”")
    app.key("space")
    app.wait(frames=3)
    shown = [e.get("text") for e in app.find(cls="tooltip--shown")]
    ev.equal((app.text("PlayPause"), shown), ("Pause", ["Pause" + SEP + "Space"]),
             "Still open, it changes to “Pause   ·   Space” as the button does")


@check("messages-18")
def messages_18(app, midi, ev):
    rec.ports(app)
    rec.record_page(app)
    rec.set_tempo(app, 60)
    rec.trigger(app, "Start")
    rec.count_in(app, "1 bar")
    app.click(name="RecordTransport")
    ev.equal(rec.wait_title(app, "Armed: waiting for Play", 1.0), "Armed: waiting for Play", "(armed)")
    r = app.send("click", name="PlayPause", watch=["RecordStatusTitle"], watchFrames=2)
    seen = r["watched"]["RecordStatusTitle"]
    more = app.send("wait", seconds=4.6, watch=["RecordStatusTitle"], watchFrames=1, _timeout=40)["watched"]["RecordStatusTitle"]
    titles = [t for i, t in enumerate(seen + more) if i == 0 or t != (seen + more)[i - 1]]
    counted = [t for t in titles if t not in ("Armed: waiting for Play", "Recording")]
    ev.equal(counted[:5], ["Counting in: 4", "Counting in: 3", "Counting in: 2", "Counting in: 1", "Recording beat 1"],
             "Status's title counts “Counting in: 4” to “Counting in: 1”, then “Recording beat 1”")


@check("messages-19")
def messages_19(app, midi, ev):
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    ev.equal(app.last(), ("Blue volume", "100"), "(LAST shows “Blue volume” and, under it, “100”)")
    app.click(name="Sound%d" % BLUE_VOLUME, button="right")
    app.wait(frames=4)
    ev.equal((value_text(app, BLUE_VOLUME), app.last()), ("-", ("", "-")),
             "Blue's Volume reads “-” and LAST shows “-” with no name beside it")


def warned_in_place(app, ev, menu, note, want):
    """On Setup, a menu's amber warning in its note's place: the same left edge, under the menu, the note hidden."""
    within = {"name": "SetupSettings"}
    before = next((e for e in app.find(cls="setting-note", within=within) if (e.get("text") or "").startswith(note)), None)
    ev.expect(before is not None, "(the note “%s” shows first)" % note, repr(before))
    yield
    app.wait(frames=4)
    shown = app.find(name=menu + "Warning", within=within)
    notes = [e.get("text") for e in app.find(cls="setting-note", within=within)]
    ev.expect(len(shown) == 1 and shown[0].get("text") == want and shown[0].get("color") == AMBER,
              "Under the menu, in amber: “%s”" % want, repr([(e.get("text"), e.get("color")) for e in shown]))
    ev.expect(shown and before and abs(shown[0]["rect"][0] - before["rect"][0]) < 1
              and abs(shown[0]["rect"][1] - before["rect"][1]) < 1 and not any((n or "").startswith(note) for n in notes),
              "… where the note “%s” was, which is gone" % note,
              "warning at %r, note was at %r; notes now %r" % (shown and shown[0]["rect"], before and before["rect"], notes))


@check("messages-20")
def messages_20(app, midi, ev):
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    open_settings(app)
    steps = warned_in_place(app, ev, "ClockTo", "Send drives this device.", "! Nothing goes out until you choose where")
    next(steps)
    pick(app, "ClockToMenu", "None", "PageSetup")
    next(steps, None)


@check("messages-21")
def messages_21(app, midi, ev):
    in_sender(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.choose("ClockFromMenu", KEYS)
    open_settings(app)
    steps = warned_in_place(app, ev, "ClockFrom", "Receive follows this clock.", "! Not connected, so nothing comes in")
    next(steps)
    midi.remove(KEYS)
    app.wait(seconds=1.0)
    next(steps, None)
    ev.equal(shown_value(app, "ClockFromMenu", "PageSetup"), KEYS, "(the menu still names it)")


@check("messages-22")
def messages_22(app, midi, ev):
    in_sender(app)
    app.page("Play")
    edge = app.one(name="Message")["rect"]
    app.seg("ClockModeSeg", "Receive")
    app.choose("ClockFromMenu", KEYS)
    midi.remove(KEYS)
    app.click(name="Hold")
    app.page("Transform")
    setting(app, "Rec results", "On")
    open_settings(app)
    app.seg("LoadSendsSeg", "Off")
    app.page("Compose")
    load(app, "Pattern.mid")
    app.wait(frames=4)
    want = "Loaded 8 frames; canvas 5 and 3 Sound values not sent"
    light, message = app.one(name="BeatLight")["rect"], app.one(name="Message")
    parts = [app.one(name=n) for n in ("ClockStatus", "SoundStatus", "RecordStatus")]
    ev.shot("full")
    ev.expect([p.get("text") for p in parts] == ["Clock from: not connected", "Canvas 5 · Hold", "Rec transforms"]
              and round(light[2]) == 8 and all(a["rect"][0] + a["rect"][2] < b["rect"][0] for a, b in zip(parts, parts[1:] + [message])),
              "The status line shows the beat light, “Clock from: not connected”, “Canvas 5 · Hold” and “Rec transforms”, each in full",
              "light %r, %r, message at %r" % (light, [(p.get("text"), p["rect"]) for p in parts], message["rect"]))
    ev.expect(message.get("text") == want and message.get("elided")
              and abs(message["rect"][0] + message["rect"][2] - edge[0] - edge[2]) < 1,
              "The message is shortened with “…”, its end in line with the end of any other message",
              "%r, shortened: %s, from %.1f to %.1f; another ended at %.1f" % (message.get("text"), bool(message.get("elided")),
              message["rect"][0], message["rect"][0] + message["rect"][2], edge[0] + edge[2]))
    open_log(app)
    ev.expect(any(want in t for t in entries(app)), "Setup › Log has the message in full", entries(app)[-3:])
