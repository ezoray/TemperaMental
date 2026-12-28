"""The MIDI monitor's log file (mac-setup-monitor): midi-monitor.log in the build's data folder (under the drive build's
own home: setup_helpers.MIDI_LOG), and what it shows on the status line."""

import os
import re
import subprocess
import time

from checks_play import load_pattern
from drive import MONITOR, MONITOR2, SENDER, KEYS, now_ns
from plan import check
from setup_helpers import (with_monitor2, pick, history, texts_of, open_settings, open_log, log_shown, wait_status,
                           midi_log, lines_with, MIDI_LOG, MIDI_LOG_PREV)

AMBER = "#f2c86c"            # .log-text--warning
LINE = re.compile(r"^\s*(\d+\.\d{4})\s+(-?\d+\.\d{3})  (IN |CLK|KEY|OUT)  (.*)$")


def parsed(lines):
    """The log's message lines: [(time s, direction, text)]."""
    out = []
    for l in lines:
        m = LINE.match(l)
        if m:
            out.append((float(m.group(1)), m.group(3), m.group(4)))
    return out


def header_out(app, name=MONITOR):
    pick(app, "OutDevice", name, "Header")


def header_in(app, name=SENDER):
    pick(app, "InDevice", name, "Header")


def show(lines, n=12):
    return "\n".join(lines[-n:])


@check("setup-132")
def setup_132(app, midi, ev):
    lines = midi_log()
    ev.expect(lines and re.match(r"^TemperaMental MIDI monitor, started \d{4}-\d\d-\d\d \d\d:\d\d:\d\d$", lines[0]),
              "the first line reads “TemperaMental MIDI monitor, started <date and time>” (e.g. 2026-12-21 14:05:09)",
              repr(lines[:1]))
    ev.expect(len(lines) > 1 and lines[1] == "    time s       +ms  dir   message",
              "the second reads “    time s       +ms  dir   message”", repr(lines[1:2]))


@check("setup-133")
def setup_133(app, midi, ev):
    app.page("Compose")
    app.click_cell(1, 1)
    app.wait(seconds=0.4)
    first = midi_log()
    app.restart()
    prev = midi_log(MIDI_LOG_PREV)
    placed = lines_with(prev, "OUT", "place track 1 row 1 (cell 0)")
    ev.expect(prev[:len(first)] == first and placed,
              "it holds the first run's lines, including the drawing's “place …” line",
              "first run %d lines, prev %d; place lines %r" % (len(first), len(prev), placed))


@check("setup-134")
def setup_134(app, midi, ev):
    header_out(app)
    app.page("Compose")
    app.click_cell(2, 3)
    found = lines_with(midi_log(wait=0.4), "OUT", "ch1  CC  11 = 10", "place track 2 row 3 (cell 10)")
    ev.expect(found, "a line with “OUT”, “ch1  CC  11 = 10” and “place track 2 row 3 (cell 10)”", show(midi_log(wait=0)))


@check("setup-135")
def setup_135(app, midi, ev):
    header_out(app)
    app.page("Compose")
    app.key("3")
    found = lines_with(midi_log(wait=0.4), "OUT", "CC  10 = 2", "select Yellow")
    ev.expect(found, "a line with “OUT”, “CC  10 = 2” and “select Yellow”", show(midi_log(wait=0)))


@check("setup-136")
def setup_136(app, midi, ev):
    with_monitor2(app, midi)
    n = len(midi_log(wait=0.2))
    header_out(app, MONITOR2)
    lines = midi_log(wait=0.4)
    found = lines_with(lines[n:], "OUT", "CC  12 = 64", "clear all")
    ev.expect(found, "a line with “OUT”, “CC  12 = 64” and “clear all”", show(lines[n:]))


@check("setup-137")
def setup_137(app, midi, ev):
    header_out(app)
    app.page("Compose")
    app.click_cell(2, 3)
    app.click_cell(2, 3, button="right")
    found = lines_with(midi_log(wait=0.4), "OUT", "CC  12 = 10", "remove track 2 row 3 (cell 10)")
    ev.expect(found, "a line with “OUT”, “CC  12 = 10” and “remove track 2 row 3 (cell 10)”", show(midi_log(wait=0)))


def in_line(app, midi, data, *parts):
    header_in(app)
    app.wait(seconds=0.3)
    midi.send(SENDER, *data)
    return lines_with(midi_log(wait=0.5), "IN ", *parts), midi_log(wait=0)


@check("setup-138")
def setup_138(app, midi, ev):
    found, lines = in_line(app, midi, (0x9F, 14, 100), "ch16 Note On   14 v100", "Tempera: place track 2 row 3 (cell 10)")
    ev.expect(found, "a line with “IN ”, “ch16 Note On   14 v100” and “Tempera: place track 2 row 3 (cell 10)”", show(lines))


@check("setup-139")
def setup_139(app, midi, ev):
    found, lines = in_line(app, midi, (0x8F, 14, 0), "ch16 Note Off  14", "Tempera: remove track 2 row 3 (cell 10)")
    ev.expect(found, "a line with “IN ”, “ch16 Note Off  14” and “Tempera: remove track 2 row 3 (cell 10)”", show(lines))


@check("setup-140")
def setup_140(app, midi, ev):
    found, lines = in_line(app, midi, (0x9F, 99, 100), "Tempera: select Green")
    ev.expect(found, "a line with “IN ” and “Tempera: select Green”", show(lines))


@check("setup-141")
def setup_141(app, midi, ev):
    found, lines = in_line(app, midi, (0x9F, 100, 100), "Tempera: arm track 1")
    ev.expect(found, "a line with “IN ” and “Tempera: arm track 1”", show(lines))


@check("setup-142")
def setup_142(app, midi, ev):
    header_out(app)
    app.page("Compose")
    for _ in range(4):
        app.click(name="CanvasUp")
    app.wait(seconds=1.0)
    found = lines_with(midi_log(wait=0.5), "OUT", "ch1", "Program change 3")
    ev.expect(found, "a line with “OUT”, “ch1” and “Program change 3”", show(midi_log(wait=0)))


# a pulse is 19.53125 ms, and the average is of when they were sent, so its last digit can be one or two out
SUMMARY_OUT = re.compile(r"^Clock 1(?:28\.0[01]|27\.99) BPM, pulse 19\.53[0-3] ms ±\d+\.\d{3} \(min \d+\.\d{3}, max \d+\.\d{3}\) over 96 pulses; "
                         r"clock thread \d+ of \d+ steps over 1 ms late \(worst \d+\.\d\d ms\)$")


def play_send(app, seconds, start_stop=None):
    """Plan correction: in Send the app sends Clock from the moment Send is chosen, stopped too (the clock thread steps
    every pulse; Space restarts it, B doesn't stop it), so the log's OUT “Clock started” comes when Send is chosen and
    no “Clock stopped” follows B. The log is therefore read from before Send is chosen."""
    app.page("Play")
    n = len(midi_log(wait=0.2))
    app.seg("ClockModeSeg", "Send")
    if start_stop:
        app.seg("StartStopSeg", start_stop)
    app.wait(seconds=0.3)
    app.key("space")
    app.wait(seconds=seconds)
    app.key("b")
    return n


@check("setup-143")
def setup_143(app, midi, ev):
    header_out(app)
    n = play_send(app, 10)
    lines = parsed(midi_log(wait=1.0)[n:])
    out = [(t, text) for t, d, text in lines if d == "OUT"]
    started = [t for t, text in out if text == "Clock started"]
    summaries = [(t, text) for t, text in out if text.startswith("Clock ") and "BPM" in text]
    full = [(t, text) for t, text in summaries if " over 96 pulses" in text]
    gaps = [round(b[0] - a[0], 3) for a, b in zip(full, full[1:])]
    beat = 60 / 128
    # Space restarts the clock, which gives one shortened pulse (by design), so the window around the press reads off
    # 128.00: the windows after it are judged
    steady = full[2:]
    ok = started and full and started[0] < full[0][0] and steady and all(SUMMARY_OUT.match(text) for _, text in steady) \
        and len(full) >= 4 and all(abs(g - 4 * beat) < 0.05 for g in gaps)
    ev.expect(ok, "an OUT “Clock started” line, then about every 4 beats an OUT line “Clock 128.00 BPM, pulse 19.531 ms ±… "
              "(min …, max …) over 96 pulses; clock thread … of … steps over 1 ms late (worst … ms)”",
              "started at %r; %d summaries of 96 pulses, %s s apart: %r" % (started, len(full), gaps, [t for _, t in full]))
    single = [text for _, _, text in lines if text in ("TimingClock", "Clock")]
    ev.expect(not single and len(lines) < 30, "no line for each single Clock message",
              "%d lines after Play; %d single Clock lines" % (len(lines), len(single)))


@check("setup-144")
def setup_144(app, midi, ev):
    header_out(app)
    m = midi.mark()
    n = play_send(app, 3)
    app.wait(seconds=1.0)
    stop_lines = lambda: [text for _, d, text in parsed(midi_log(wait=0.3)[n:]) if d == "OUT" and text.startswith("Clock stopped")]
    ev.equal(stop_lines(), [], "(no “Clock stopped” line after B: Send's Clock runs while stopped)")
    app.seg("ClockModeSeg", "Internal")
    app.wait(seconds=1.0)
    lines = stop_lines()
    arrived = sum(1 for e in midi.since(m, MONITOR, clock=True) if e.bytes[0] == 0xF8)
    got = re.match(r"^Clock stopped after (\d+) pulses \((\d+\.\d) beats\)$", lines[0]) if len(lines) == 1 else None
    ev.expect(got and int(got.group(1)) == arrived and abs(float(got.group(2)) - arrived / 24) <= 0.051,
              "one OUT line “Clock stopped after N pulses (B beats)”, N the Clocks that arrived and B = N / 24",
              "%r; %d Clocks arrived, %.2f beats" % (lines, arrived, arrived / 24))


@check("setup-145")
def setup_145(app, midi, ev):
    header_out(app)
    n = play_send(app, 2, start_stop="On")
    lines = parsed(midi_log(wait=1.0)[n:])
    out = [text for _, d, text in lines if d == "OUT"]
    # plan correction (see play_send): “Clock started” comes when Send is chosen, so Start comes after it, at Space
    i = out.index("Clock started") if "Clock started" in out else -1
    j = out.index("Start") if "Start" in out else -1
    ev.expect(i >= 0 and j > i, "an OUT “Start” line just before the OUT “Clock started” line (corrected: “Clock "
              "started” when Send is chosen, then “Start” at Space)", repr(out[:4]))
    ev.expect(j >= 0 and "Stop" in out[j + 1:], "an OUT “Stop” line from when B was pressed", repr(out[:6]))


@check("setup-146")
def setup_146(app, midi, ev):
    header_in(app)
    app.wait(seconds=0.3)
    midi.clock(port=SENDER, bpm=120, beats=4)
    want = "In: MIDI clock started"
    ev.equal(wait_status(app, want, timeout=1.5), want, "the status line reads “%s”" % want)


@check("setup-147")
def setup_147(app, midi, ev):
    header_in(app)
    app.wait(seconds=0.3)
    midi.clock(port=SENDER, bpm=120, beats=4)
    app.wait(seconds=2.0 + 1.0)
    want = "In: MIDI clock stopped"
    ev.equal(wait_status(app, want, timeout=0.5), want, "the status line reads “%s”" % want)


@check("setup-148")
def setup_148(app, midi, ev):
    header_in(app)
    ev.note("plan step added: Play › Clock › Mode › Receive first (Clock from is dimmed in Internal and Send)")
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    open_settings(app)
    pick(app, "ClockFromMenu", KEYS, "PageSetup")
    app.wait(seconds=0.3)
    n = len(midi_log(wait=0.1))
    midi.clock(port=KEYS, bpm=120, beats=6)
    app.wait(seconds=3.0 + 0.8)
    lines = parsed(midi_log(wait=0.2)[n:])
    clk = [text for _, d, text in lines if d == "CLK"]
    # the helper's first pulses are a little uneven (min 15.7 ms seen), so the BPM is judged to ±0.5
    summary = [t for t in clk if (lambda m: m and abs(float(m.group(1)) - 120) <= 0.5)(
        re.match(r"^Clock (\d+\.\d\d) BPM, pulse \d+\.\d{3} ms ±\d+\.\d{3} .*over 96 pulses$", t))]
    ev.expect("Clock started" in clk and summary,
              "a “CLK” line “Clock started” and a “CLK” line “Clock 120.00 BPM, pulse 20.833 ms ±… over 96 pulses”", repr(clk))


@check("setup-149")
def setup_149(app, midi, ev):
    found, lines = in_line(app, midi, (0xF2, 8, 0), "Song position 8 (beat 2.00)")
    ev.expect(found, "a line with “IN ” and “Song position 8 (beat 2.00)”", show(lines))


@check("setup-150")
def setup_150(app, midi, ev):
    header_in(app)
    app.wait(seconds=0.3)
    midi.every(SENDER, now_ns() + 20_000_000, 300_000_000, 10, 0xFE)
    app.wait(seconds=3.3)
    found = lines_with(midi_log(wait=0.3), "Active sensing")
    ev.expect(len(found) == 1 and found[0].endswith("Active sensing (further ones not logged)"),
              "exactly one line “Active sensing (further ones not logged)”", repr(found))


@check("setup-151")
def setup_151(app, midi, ev):
    header_out(app)
    open_settings(app)
    pick(app, "KeysFrom", KEYS, "PageSetup")
    app.wait(seconds=0.3)
    n = len(midi_log(wait=0.1))
    midi.send(KEYS, 0x90, 64, 90)
    midi.wait_for("Note On 64 (E4) v90 ch1", timeout=2)
    lines = midi_log(wait=0.5)[n:]
    ev.expect(lines_with(lines, "OUT", "ch1  Note On   64 v90"), "an OUT line “ch1  Note On   64 v90”", show(lines))
    ev.expect(lines_with(lines, "  KEY  ", "Note On   64 v90"),
              "a KEY line for the keyboard's own Note On 64 (the guide: the log has every message in and out)", show(lines))


@check("setup-152")
def setup_152(app, midi, ev):
    app.stop()
    try:
        subprocess.run(["chflags", "uchg", MIDI_LOG], check=True)
        app.restart()
        open_log(app)
        shown = log_shown(app)
        entry = next(((text, cls, colour) for _, text, cls, colour in shown
                      if (text or "").startswith("MIDI monitor can't write its log file: ")), None)
        ev.expect(entry is not None and "log-text--warning" in entry[1] and (entry[2] or "").lower().startswith(AMBER),
                  "Setup › Log has “MIDI monitor can't write its log file: …” in amber", repr(entry or [s[1] for s in shown]))
        # the app otherwise works: drawing goes out
        pick(app, "OutDevice", MONITOR, "Header")
        app.page("Compose")
        m = midi.mark()
        app.click_cell(1, 1)
        got = midi.wait_for("CC 11 = 0 ch1", m, timeout=2)
        ev.expect(got is not None and app.exists(name="PlayPause"), "the app otherwise works (drawing goes out)",
                  repr(midi.texts(m)))
    finally:
        subprocess.run(["chflags", "nouchg", MIDI_LOG])


@check("setup-153")
def setup_153(app, midi, ev):
    header_out(app)
    load_pattern(app)
    app.page("Play")
    app.seg("LoopSeg", "On")        # a fresh start's one frame would end after a beat, and the rest be timed stopped
    ev.note("load averages before: %.1f %.1f %.1f" % os.getloadavg())
    n = play_send(app, 70)
    lines = parsed(midi_log(wait=1.0)[n:])
    summaries = [text for _, d, text in lines if d == "OUT" and text.startswith("Clock ") and " over " in text]
    after = summaries[1:]
    # not every one: on 2026-12-26 about 1 in 20 was uneven, with a pulse up to 8 ms late, some at a garbage collection and some
    # for no known reason; 3 of 57 in a build of 2026-12-19 too, but none of 74 on 2026-12-21 and 22. A clock without its
    # precise timing (PlatformTimingActivity) had 8 pulses in 418 over 1 ms off, which shows in most summaries
    bad, worst = [], 0.0
    for s in after:
        m = re.search(r"±(\d+\.\d{3}) .*clock thread (\d+) of (\d+) steps over 1 ms late \(worst (\d+\.\d+) ms\)", s)
        worst = max(worst, float(m.group(4)) if m else float("inf"))
        if not m or int(m.group(2)) != 0 or float(m.group(1)) >= 0.1:
            bad.append(s)
    ev.expect(len(after) >= 20 and len(bad) <= len(after) // 5,
              "at least 8 in 10 of the clock summaries after the first read “clock thread 0 of … steps over 1 ms late” and a "
              "pulse spread (±) under 0.1 ms", "%d summaries after the first, %d not so: %r" % (len(after), len(bad), bad[:4]))
    ev.expect(worst < 10, "no step is over 10 ms late", "worst %.2f ms" % worst)
    ev.note("first summary: %r" % (summaries[:1],))
