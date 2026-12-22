"""Helpers for the setup area's checks (checks_setup_*.py): ports that come and go, the menus and their copies, the Log,
the MIDI log file, tooltips, quitting.

The plan's Terms: "Start afresh" starts the build with no settings and the helper's ports TM Monitor (output), TM Sender
and TM Keys (inputs); "another output" is TM Monitor 2. plan.run starts the build before a check with the first three
only, so a check that needs other ports at the start calls afresh(), which quits, changes the ports and starts afresh
again (5 s more, but a true first start with those ports)."""

import os
import subprocess
import time

from drive import Midi, WORK, DOMAIN, MONITOR, MONITOR2, SENDER, KEYS, DriveError

MIDI_LOG_DIR = os.path.join(WORK, "home", "Library", "Application Support", DOMAIN)
MIDI_LOG = os.path.join(MIDI_LOG_DIR, "midi-monitor.log")
MIDI_LOG_PREV = os.path.join(MIDI_LOG_DIR, "midi-monitor.prev.log")


# ---- starting with other ports ----

def afresh(app, midi, outputs=(), inputs=(), remove=()):
    """Start afresh again, with ports removed and added first (the helper's own: the main Midi())."""
    app.stop()
    for name in remove:
        midi.remove(name)
    for name in outputs:
        midi.output(name)
    for name in inputs:
        midi.input(name)
    app.fresh = True
    app.start()


def with_monitor2(app, midi):
    """Start afresh with TM Monitor 2 there too (the plan's "another output")."""
    afresh(app, midi, outputs=(MONITOR2,))


class Pair:
    """A port pair of one name (an input and an output, as a real device has). The helper won't make two ports of one name,
    so the output comes from a second helper of its own; close() removes both."""

    def __init__(self, midi, name):
        self.midi = midi
        self.name = name
        self.other = Midi(outputs=(), inputs=())
        # made back to back, so the app sees them as one change if it can
        self.other.output(name)
        midi.input(name)

    def remove(self):
        if self.other is not None:
            self.other.remove(self.name)
            self.midi.remove(self.name)

    def add(self):
        self.other.output(self.name)
        self.midi.input(self.name)

    def texts(self, mark=0):
        return self.other.texts(mark, port=self.name)

    def mark(self):
        return self.other.mark()

    def close(self):
        if self.other is not None:
            try:
                self.midi.remove(self.name)
            except DriveError:
                pass
            self.other.close()
            self.other = None


# ---- menus ----

def menu_index(app, menu, where):
    """Among the shown elements of that name, the index of the one whose path holds `where` (Header, PageSetup, …)."""
    found = app.find(name=menu)
    for i, e in enumerate(found):
        if where in e["path"]:
            return i, e
    raise DriveError("no shown %s in %s (shown in: %r)" % (menu, where, [e["path"] for e in found]))


def open_menu(app, menu, where):
    i, e = menu_index(app, menu, where)
    app.click(name=menu, index=i)
    app.wait(frames=3)
    return e


def open_items(app):
    """The open list's items: [(label, checked, rect)]."""
    items = app.find(cls="unity-base-dropdown__item")
    labels = app.find(cls="unity-base-dropdown__label")
    marks = app.find(cls="unity-base-dropdown__checkmark", hidden=True)
    out = []
    for item in items:
        top, bottom = item["rect"][1] - 1, item["rect"][1] + item["rect"][3]
        label = next((l.get("text") for l in labels if top <= l["rect"][1] <= bottom), None)
        mark = next((m for m in marks if top <= m["rect"][1] <= bottom), None)
        out.append((label, bool(mark and mark["shown"]), item["rect"]))
    return out


def close_menu(app):
    if app.find(cls="unity-base-dropdown__item"):
        app.key("esc")
        app.wait(frames=3)


def menu_list(app, menu, where):
    """Opens a menu, reads its list and closes it: [(label, checked)]; [] if it didn't open."""
    open_menu(app, menu, where)
    items = [(l, c) for l, c, _ in open_items(app)]
    close_menu(app)
    return items


def click_item(app, label, watch=None, watchFrames=None):
    """Clicks an item of the open list by its label."""
    for l, c, r in open_items(app):
        if l == label:
            return app.click(x=r[0] + r[2] / 2, y=r[1] + r[3] / 2, watch=watch, watchFrames=watchFrames)
    shown = [l for l, _, _ in open_items(app)]
    close_menu(app)
    raise DriveError("the open list has no %r (has %r)" % (label, shown))


def pick(app, menu, item, where="Header", watch=None, watchFrames=None):
    """Chooses an item of one copy of a menu, as a user does: opens it, clicks the item. Returns the click's answer
    (with "watched" if asked)."""
    open_menu(app, menu, where)
    r = click_item(app, item, watch=watch, watchFrames=watchFrames)
    app.wait(frames=3)
    return r


def shown_value(app, menu, where):
    return menu_index(app, menu, where)[1].get("text")


def value_anywhere(app, menu, where):
    """A menu's value even where it's hidden (another page's copy)."""
    for e in app.find(name=menu, hidden=True):
        if where in e["path"]:
            return e.get("text"), e.get("choices"), e["enabled"]
    raise DriveError("no %s in %s" % (menu, where))


# ---- the Log and the status line ----

def history(app):
    """The Log's entries (what Setup › Log lists), oldest first: [(level, text)]."""
    return [(e["Level"], e["Text"]) for e in app.get("LogMan:History")]


def texts_of(entries):
    return [t for _, t in entries]


def log_shown(app):
    """What Setup › Log shows (it must be open): [(time, text, classes, colour)]."""
    labels = [e for e in app.tree(within={"name": "LogList"}) if e["type"] == "Label"]
    out, time_text = [], None
    for e in labels:
        cls = e["cls"].split()
        if "log-time" in cls:
            time_text = e.get("text")
        elif "log-text" in cls:
            out.append((time_text, e.get("text"), cls, e["color"]))
            time_text = None
    if time_text is not None:
        out.append((None, time_text, [], None))   # "Nothing yet" is a log-time label alone
    return out


def open_log(app):
    if app.current_page() != "Setup":
        app.page("Setup")
    app.seg("SetupSectionSeg", "Log")
    app.wait(frames=4)


def open_settings(app):
    if app.current_page() != "Setup":
        app.page("Setup")
    app.seg("SetupSectionSeg", "Settings")
    app.wait(frames=2)


def wait_status(app, text, timeout=2.0):
    until = time.time() + timeout
    seen = None
    while time.time() < until:
        seen = app.status()
        if seen == text:
            return seen
        app.wait(frames=1)
    return seen


def watched(r, name="Message"):
    return (r or {}).get("watched", {}).get(name, [])


def ends_with(entries, wanted):
    return list(entries[-len(wanted):]) == list(wanted)


def wait_history(app, text, timeout=3.0):
    """Waits for an entry in the Log; returns the history then."""
    until = time.time() + timeout
    while True:
        h = texts_of(history(app))
        if text in h or time.time() > until:
            return h
        app.wait(frames=2)


# ---- what arrives ----

def wait_text(midi, text, mark, port=MONITOR, timeout=3.0):
    return midi.wait_for(text, mark, port=port, timeout=timeout)


def clock_count(midi, mark, port):
    return sum(1 for m in midi.since(mark, port=port, clock=True) if m.bytes[0] == 0xF8)


# ---- tooltips ----

def tooltip(app, **spec):
    app.move(**spec)
    app.wait(seconds=1.0)
    return [e.get("text") for e in app.find(cls="tooltip--shown")]


# ---- the MIDI log file ----

def midi_log(path=MIDI_LOG, wait=0.3):
    time.sleep(wait)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def lines_with(lines, *parts):
    return [l for l in lines if all(p in l for p in parts)]


# ---- elements ----

def lit(e):
    cls = e["cls"].split()
    return "btn--on" in cls or "seg-opt--on" in cls


def opens(app, menu, where):
    """Whether clicking a menu opens its list (closes it again)."""
    try:
        i, _ = menu_index(app, menu, where)
    except DriveError:
        return False
    app.click(name=menu, index=i)
    app.wait(frames=3)
    opened = bool(app.find(cls="unity-base-dropdown__item"))
    close_menu(app)
    return opened


def bpm(app):
    """Tempo's BPM (every copy shows the same; Setup has none shown, so a hidden one is read there)."""
    shown = app.find(name="BpmValue")
    return (shown or app.find(name="BpmValue", hidden=True))[0].get("text")


def defaults_read(key):
    r = subprocess.run(["defaults", "read", DOMAIN, key], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None
