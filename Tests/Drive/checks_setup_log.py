"""Setup › Log (mac-setup-log): what the display said, newest last; Copy all, Clear; errors and plain text.

Copy all writes the Mac's own clipboard (GUIUtility.systemCopyBuffer): the checks that press it read the clipboard through
the driver and put back the text that was on it before (only text: a picture on the clipboard would be lost)."""

import re
import subprocess
import time

from drive import MONITOR, MONITOR2, SENDER, KEYS
from plan import check
from setup_helpers import (afresh, with_monitor2, pick, open_menu, open_items, click_item, history, texts_of, log_shown,
                           open_log, open_settings, watched, tooltip, lit)

NOTHING = "Nothing yet"
SETUP_HINT = "Set these once to match your Tempera"
RED = "#ff8a7a"
CLOCK = re.compile(r"^\d\d:\d\d:\d\d$")


class Clipboard:
    """Keeps the clipboard's text while a check presses Copy all, and puts it back."""

    def __enter__(self):
        self.saved = subprocess.run(["pbpaste"], capture_output=True).stdout
        return self

    def __exit__(self, *exc):
        subprocess.run(["pbcopy"], input=self.saved)


def clipboard(app):
    return app.get("UnityEngine.GUIUtility:systemCopyBuffer")


def entries(app):
    """Setup › Log's entries as shown: [(time, text)] (it must be open), "Nothing yet" as (None, "Nothing yet")."""
    return [(t, text) for t, text, _, _ in log_shown(app)]


def press(app, name, times=1):
    for _ in range(times):
        app.click(name=name)
    app.wait(frames=2)


@check("setup-113")
def setup_113(app, midi, ev):
    app.page("Setup")
    app.seg("SetupSectionSeg", "Log")
    app.wait(frames=4)
    shown = entries(app)
    h = history(app)
    raw = app.get("LogMan:History")
    last = shown[-1] if shown else (None, None)
    ev.expect(last[1] == SETUP_HINT and last[0] and CLOCK.match(last[0]),
              "the list's last entry reads “%s”, with the time as hours:minutes:seconds" % SETUP_HINT, repr(last))
    # the time it was shown: the history's own time for it
    ev.expect(last[0] and raw and raw[-1]["Time"].endswith(last[0]), "(the time is when it was shown)",
              "shown %r, kept %r" % (last[0], raw[-1]["Time"] if raw else None))
    times = [t for t, _ in shown]
    in_order = [text for _, text in shown] == texts_of(h) and times == sorted(times)
    ev.expect(in_order, "the entries above it are older, oldest at the top", repr(shown))


@check("setup-114")
def setup_114(app, midi, ev):
    open_settings(app)
    press(app, "ChannelPlus")
    app.seg("SetupSectionSeg", "Log")
    app.wait(frames=4)
    shown = [text for _, text in entries(app)]
    ev.expect(shown[-2:] == [SETUP_HINT, "MIDI channel: 2"],
              "the Log's last entry is “MIDI channel: 2”, just after “%s”" % SETUP_HINT, repr(shown[-3:]))


@check("setup-115")
def setup_115(app, midi, ev):
    pick(app, "InDevice", SENDER, "Header")
    app.wait(seconds=0.3)
    want = "In: Tempera placed an emitter, track 2 row 3"
    t0 = time.time()
    midi.send(SENDER, 0x9F, 14, 100)
    first = fade = gone = None
    samples = []
    while time.time() - t0 < 6.5:
        e = app.one(name="Message")
        t = time.time() - t0
        text, opacity = e.get("text"), e["opacity"]
        if first is None and text == want:
            first = t
        if first is not None and fade is None and text == want and opacity < 0.99:
            fade = t
        if first is not None and gone is None and text != want:
            gone = t
            samples.append((round(t, 2), text, opacity))
            break
        if first is not None and len(samples) < 200:
            samples.append((round(t, 2), text, opacity))
    ev.expect(first is not None and first < 0.5, "the status line reads “%s”" % want,
              "first seen after %s" % (("%.2f s" % first) if first is not None else "never (last %r)" % app.status()))
    ok = fade is not None and gone is not None and 3.5 <= fade <= 4.6 and fade < gone <= 5.2
    ev.expect(ok, "for about 4 seconds, then fades",
              "fading from %s, gone at %s (then %r)" % (("%.2f s" % fade) if fade else "-", ("%.2f s" % gone) if gone else "-",
                                                        samples[-1][1] if samples else None))


@check("setup-116")
def setup_116(app, midi, ev):
    pick(app, "InDevice", SENDER, "Header")
    open_log(app)
    before = entries(app)
    midi.send(SENDER, 0x9F, 14, 100)
    app.wait(seconds=0.4)
    midi.send(SENDER, 0x8F, 14, 0)
    app.wait(seconds=0.6)
    after = entries(app)
    ev.expect(len(after) == len(before) and not any((text or "").startswith("In: Tempera") for _, text in after),
              "the Log has no new entry: nothing starting “In: Tempera” is in the list",
              "%d entries before, %d after; new %r" % (len(before), len(after), after[len(before):]))


@check("setup-117")
def setup_117(app, midi, ev):
    open_log(app)
    for page in ("Compose", "Transform", "Setup"):
        app.page(page)
    app.wait(frames=4)
    shown = [text for _, text in entries(app)]
    want = ["Draw, then New or Duplicate for the next frame", "Draw some emitters first, then transform them", SETUP_HINT]
    ev.expect(app.seg_value("SetupSectionSeg") == "Log" and shown[-3:] == want,
              "the Log's last three entries are “%s”, “%s” and “%s”" % tuple(want), repr(shown[-4:]))


@check("setup-118")
def setup_118(app, midi, ev):
    open_log(app)
    noted = entries(app)
    with Clipboard():
        app.click(name="CopyAll")
        app.wait(frames=3)
        copied = clipboard(app)
    want = "".join("%s  %s\n" % (t, text) for t, text in noted)
    lines = (copied or "").split("\n")
    ev.expect(copied == want, "the clipboard holds one line per entry, oldest first, each the time, two spaces, then the message",
              "copied %r; the list held %r" % (copied, noted))
    ev.expect(any(l.endswith("  " + SETUP_HINT) and CLOCK.match(l[:8]) for l in lines),
              "(e.g. “14:05:09  %s”)" % SETUP_HINT, repr(lines[-2:]))


@check("setup-119")
def setup_119(app, midi, ev):
    open_log(app)
    n = len(entries(app))
    with Clipboard():
        r = app.click(name="CopyAll", watch=["Message"])
        app.wait(frames=4)
    want = "Copied %d messages" % n
    ev.expect(want in watched(r) and app.status() == want, "the status line reads “%s”" % want,
              "shown %r, now %r" % (watched(r), app.status()))
    shown = [text for _, text in entries(app)]
    ev.expect(shown and shown[-1] == want, "that message is now the Log's last entry", repr(shown[-2:]))


@check("setup-120")
def setup_120(app, midi, ev):
    open_log(app)
    before = app.status()
    r = app.click(name="ClearLog", watch=["Message"])
    app.wait(frames=4)
    ev.equal(entries(app), [(None, NOTHING)], "the list holds only “Nothing yet”")
    ev.expect(watched(r) in ([before], []) and app.status() == before, "no message appears on the status line",
              "the status line showed %r (before %r)" % (watched(r), before))


@check("setup-121")
def setup_121(app, midi, ev):
    open_log(app)
    app.click(name="ClearLog")
    app.wait(frames=3)
    with Clipboard():
        app.click(name="CopyAll")
        app.wait(frames=4)
        copied = clipboard(app)
    ev.equal(copied, "", "the clipboard is empty")
    ev.equal([text for _, text in entries(app)], ["Copied 0 messages"], "the Log's only entry is “Copied 0 messages”")


def control_back_and_forth(app, times):
    """Settings › Tempera › Control channel − then +, over and over: two messages a time, 15 then 16."""
    for _ in range(times):
        press(app, "ControlMinus")
        press(app, "ControlPlus")


@check("setup-122")
def setup_122(app, midi, ev):
    open_log(app)
    app.click(name="ClearLog")
    app.wait(frames=3)
    app.seg("SetupSectionSeg", "Settings")
    control_back_and_forth(app, 60)
    app.seg("SetupSectionSeg", "Log")
    app.wait(frames=4)
    listed = [text for _, text in entries(app)]
    turns = ["Control channel: 15", "Control channel: 16"] * 50
    ev.expect(listed == turns, "the list has 100 entries, “Control channel: 15” and “Control channel: 16” in turn "
              "(the oldest 20 are gone)", "%d entries; first %r, last %r; others: %r"
              % (len(listed), listed[:2], listed[-2:], [t for t in listed if t not in turns][:3]))
    with Clipboard():
        r = app.click(name="CopyAll", watch=["Message"])
        app.wait(frames=3)
        copied = clipboard(app) or ""
    ev.expect("Copied 100 messages" in watched(r) and app.status() == "Copied 100 messages",
              "the status line reads “Copied 100 messages”", "shown %r, now %r" % (watched(r), app.status()))
    lines = [l for l in copied.split("\n") if l]
    ev.expect([l[10:] for l in lines] == turns, "(the clipboard has those 100)", "%d lines" % len(lines))


def view_rect(app):
    return app.one(name="unity-content-viewport", within={"name": "LogList"})["rect"]


@check("setup-123")
def setup_123(app, midi, ev):
    open_settings(app)
    control_back_and_forth(app, 30)
    app.seg("SetupSectionSeg", "Log")
    app.wait(frames=6)
    labels = [e for e in app.tree(within={"name": "LogList"}) if e["type"] == "Label" and "log-text" in e["cls"].split()]
    last = labels[-1] if labels else None
    vx, vy, vw, vh = view_rect(app)
    inside = last is not None and last["rect"][1] >= vy - 0.5 and last["rect"][1] + last["rect"][3] <= vy + vh + 0.5
    ev.expect(last is not None and last.get("text") == "Control channel: 16" and inside,
              "the list is scrolled to the bottom: “Control channel: 16” is the last line and fully in view",
              "last %r at %r; the list's view %r" % (last.get("text") if last else None, last["rect"] if last else None,
                                                    [vx, vy, vw, vh]))


def button_rects(app):
    return {n: app.one(name=n)["rect"] for n in ("CopyAll", "ShowMidiLog", "ClearLog")}


@check("setup-124")
def setup_124(app, midi, ev):
    open_log(app)
    before = button_rects(app)
    app.seg("SetupSectionSeg", "Settings")
    control_back_and_forth(app, 60)
    app.seg("SetupSectionSeg", "Log")
    app.wait(frames=6)
    after = button_rects(app)
    cap = app.one(text="What the display said, newest last.")
    same = all(all(abs(a - b) < 0.5 for a, b in zip(before[n], after[n])) for n in before)
    middles = [r[1] + r[3] / 2 for r in after.values()] + [cap["rect"][1] + cap["rect"][3] / 2]
    one_line = max(middles) - min(middles) < 2
    ev.expect(same and one_line, "Copy all, Show MIDI log file and Clear are where they were, the same size, on one line "
              "beside the caption “What the display said, newest last.”",
              "before %r; after %r; caption %r" % (before, after, cap["rect"]))


@check("setup-125")
def setup_125(app, midi, ev):
    with_monitor2(app, midi)
    open_menu(app, "OutDevice", "Header")
    midi.remove(MONITOR2)
    time.sleep(0.6)
    click_item(app, MONITOR2)
    app.wait(frames=5)
    open_log(app)
    shown = log_shown(app)
    i = next((k for k, (_, text, _, _) in enumerate(shown) if (text or "").startswith("Failed to open output TM Monitor 2: ")), None)
    ev.expect(i is not None, "(the entry “Failed to open output TM Monitor 2: …” is in the Log)", repr([s[1] for s in shown]))
    if i is None:
        return
    _, text, cls, colour = shown[i]
    red = "log-text--error" in cls and (colour or "").lower().startswith(RED)
    around = [shown[k] for k in (i - 1, i + 1) if 0 <= k < len(shown) and shown[k][1]]
    usual = all("log-text--error" not in c and "log-text--warning" not in c and not (col or "").lower().startswith(RED)
                for _, _, c, col in around)
    ev.expect(red, "the entry “Failed to open output TM Monitor 2: …” is red", "%r: %s %s" % (text, " ".join(cls), colour))
    ev.expect(around and usual, "the entries around it are in the usual colour",
              "; ".join("%r %s" % (t, col) for _, t, _, col in around))


@check("setup-127")
def setup_127(app, midi, ev):
    name = "<b>TM</b>"
    try:
        afresh(app, midi, inputs=(name,))
        open_log(app)
        shown = [text for _, text, _, _ in log_shown(app)]
        line = next((t for t in shown if (t or "").startswith("MIDI ports: ")), "")
        ev.expect(name in line[len("MIDI ports: "):].split(", "),
                  "the Log's “MIDI ports: …” entry has “%s” with the angle brackets shown" % name, repr(shown))
        ev.shot("log")
        ev.person("In the picture: the entry shows “<b>TM</b>” as typed, nothing in bold (the label is told not to read "
                  "rich text; the driver reads the text, not how it's drawn)")
    finally:
        try:
            midi.remove(name)
        except Exception:
            pass


@check("setup-129")
def setup_129(app, midi, ev):
    open_log(app)
    ev.equal(tooltip(app, name="CopyAll"), ["Copy the log as text"], "a tooltip reads “Copy the log as text”")


@check("setup-130")
def setup_130(app, midi, ev):
    app.page("Setup")
    app.seg("SetupSectionSeg", "Keys")
    app.key("f6")
    app.wait(frames=5)
    log = app.find(name="SetupLog")
    ev.expect(app.seg_value("SetupSectionSeg") == "Log" and log and log[0]["shown"],
              "Log is chosen in the section switch and the Log is shown",
              "chosen %r, the Log shown %r" % (app.seg_value("SetupSectionSeg"), bool(log and log[0]["shown"])))
