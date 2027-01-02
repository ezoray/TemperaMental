"""The global area of the test plan (draft Docs/test-plan/drafts/global.json), 2026-12-21: the window, the header (tabs,
sections, Undo / Redo, In and Out), what every page shows, the status line and messages, undo and redo, tooltips.
mac-global-look is all by eye, and is left to the user.

The window is read from outside the app: System Events (by the build's own process id, never by name, so the user's own
TemperaMental is never touched) gives its frame with the title bar, its title, and resizes it as a window manager does
(Accessibility); JXA gives the screens' visible frames and the app in front. Settings the app remembers are written with
`defaults` to the drive build's own domain (com.ezoray.TemperaMental.drive) while it isn't running. "Quit (Cmd+Q)" is the
build's own TemperaMental › Quit TemperaMental menu item, which Cmd+Q stands for, clicked through System Events.
"""

import contextlib
import json
import os
import re
import subprocess
import time

from common import colour_at, emitters, out_monitor, message_seen, lit
from drive import MONITOR, MONITOR2, SENDER, KEYS, DOMAIN, DriveError
from plan import check

PAGES = ["Compose", "Play", "Transform", "Record", "Sound", "Setup"]
TITLE_BAR = 28          # points: the window's title bar on the Mac
DEFAULT = (1440, 900)   # points: the app's default window content
MINIMUM = (640, 400)
DOCK = 2                # points: the Dock resizes its icons to fit as apps come and go, the build's own included, so a
                        # moment after the app read the screen's visible frame it can be a point or so taller or shorter


# ---------------------------------------------------------------------------------------------------------------------
# the window, from outside the app

def _osa(*lines, js=False, args=()):
    command = ["osascript"] + (["-l", "JavaScript"] if js else [])
    for line in lines:
        command += ["-e", line]
    r = subprocess.run(command + list(args), capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise DriveError("osascript: " + r.stderr.strip())
    return r.stdout.strip()


def _se(app, what):
    """A System Events command for the drive build's own process (by its id: the user's own app is never named)."""
    return _osa('tell application "System Events" to tell (first process whose unix id is %d) to %s' % (app.pid, what))


SCREENS_JS = r"""
ObjC.import('AppKit');
function run(argv) {
  const all = $.NSScreen.screens, out = [];
  for (let i = 0; i < all.count; i++) {
    const s = all.objectAtIndex(i), f = s.frame, v = s.visibleFrame;
    out.push({name: ObjC.unwrap(s.localizedName), scale: s.backingScaleFactor,
      notch: s.safeAreaInsets.top, frame: [f.origin.x, f.origin.y, f.size.width, f.size.height],
      visible: [v.origin.x, v.origin.y, v.size.width, v.size.height]});
  }
  const front = $.NSWorkspace.sharedWorkspace.frontmostApplication;
  return JSON.stringify({screens: out, front: front.processIdentifier, frontName: ObjC.unwrap(front.localizedName)});
}
"""


def screens():
    """The screens, with their frames and visible frames turned into System Events' coordinates (points from the top left
    of the main screen, y down), and the app in front: {"screens": [...], "front": pid, "frontName": name}."""
    info = json.loads(_osa(SCREENS_JS, js=True))
    main_height = info["screens"][0]["frame"][3]
    for s in info["screens"]:
        for key in ("frame", "visible"):
            x, y, w, h = s[key]
            s[key + "TL"] = (x, main_height - (y + h), w, h)
    return info


def window_frame(app):
    """The window's frame, title bar included: (x, y, width, height) in points from the main screen's top left."""
    x, y, w, h = [float(v) for v in _se(app, "get {position, size} of window 1").split(",")]
    return x, y, w, h


def content(app):
    """The window's content in points (the frame less its 28-point title bar)."""
    x, y, w, h = window_frame(app)
    return round(w), round(h - TITLE_BAR)


def pixels(app):
    return app.get("UnityEngine.Screen:width"), app.get("UnityEngine.Screen:height")


def screen_of(info, frame):
    """The screen the window's centre is on (its dict), or the main screen."""
    cx, cy = frame[0] + frame[2] / 2, frame[1] + frame[3] / 2
    for s in info["screens"]:
        x, y, w, h = s["frameTL"]
        if x <= cx < x + w and y <= cy < y + h:
            return s
    return info["screens"][0]


def inside(frame, area, slack=0.5, foot=None):
    """`foot`: the slack at the bottom edge, where it's another (a window's, over the Dock)."""
    x, y, w, h = frame
    ax, ay, aw, ah = area
    return x >= ax - slack and y >= ay - slack and x + w <= ax + aw + slack and \
        y + h <= ay + ah + (slack if foot is None else foot)


def work_area(app, screen):
    """The screen's visible frame, (width, height) in whole points, as the app read it when it started (its log's “Work
    area” line), so that its window is held against what it had to fit; a reading more than the Dock's own changes away
    from the frame as it is now is wrong, and then it's the frame as it is now."""
    vx, vy, vw, vh = screen["visibleTL"]
    found = next((m for m in (re.match(r"Work area (\d+) × (\d+) points$", l) for l in player_log(app)) if m), None)
    if found:
        w, h = int(found.group(1)), int(found.group(2))
        if abs(w - vw) <= DOCK and abs(h - vh) <= DOCK:
            return w, h
    return int(vw), int(vh)


def fitted_default(app, info):
    """What a first start should give on the main screen: 1440 × 900 points, or less to fit its visible frame (the
    content as tall as the visible frame less the title bar, as wide as it at most)."""
    w, h = work_area(app, info["screens"][0])
    return min(DEFAULT[0], w), min(DEFAULT[1], h - TITLE_BAR)


def resize(app, width, height, settle=1.0):
    """Resizes the window's content to width × height points, as dragging its edge does (through Accessibility: the
    window server may keep it inside the screen), and waits `settle` seconds, as the plan's "wait a second"."""
    before = pixels(app)
    _se(app, "set size of window 1 to {%d, %d}" % (width, height + TITLE_BAR))
    until = time.time() + 2
    while pixels(app) == before and time.time() < until:
        app.wait(frames=2)
    if settle:
        app.wait(seconds=settle)


def move(app, x, y):
    _se(app, "set position of window 1 to {%d, %d}" % (x, y))
    app.wait(frames=5)


FULL_SCREEN = 'first window whose value of attribute "AXFullScreen" is true'


def is_full_screen(app):
    """Whether the app and macOS both have it in full screen (its window 1 is then macOS's own strip along the top)."""
    return app.get("UnityEngine.Screen:fullScreen") and _se(app, "exists (%s)" % FULL_SCREEN) == "true"


@contextlib.contextmanager
def full_screen(app):
    """The app in full screen, by its green button, and out of it again at the end. It takes the user's screen meanwhile
    (and the keyboard, to no effect), so keep what's inside short; macOS goes back to the app before when this one quits."""
    _se(app, 'click (first button of window 1 whose subrole is "AXFullScreenButton")')
    try:
        if not wait_until(app, lambda: is_full_screen(app), timeout=8, frames=5):
            raise DriveError("the green button didn't put the window in full screen")
        app.wait(seconds=1.0)   # macOS's slide to the new desktop
        yield
    finally:
        # the green button is hidden there until the pointer is at the top of the screen: this is what it sets
        with contextlib.suppress(DriveError):   # it never got there: the error above is the one to report
            _se(app, 'set value of attribute "AXFullScreen" of (%s) to false' % FULL_SCREEN)
        wait_until(app, lambda: not app.get("UnityEngine.Screen:fullScreen"), timeout=8, frames=5)
        app.wait(seconds=1.5)   # the slide back, and AspectCorrectionService's wait for a size to settle


def quit_from_menu(app):
    """Quit (Cmd+Q): the build's own TemperaMental › Quit TemperaMental menu item, which the key stands for."""
    pid = app.pid
    try:
        _se(app, 'click menu item "Quit TemperaMental" of menu 1 of menu bar item "TemperaMental" of menu bar 1')
    except DriveError:
        pass
    for _ in range(100):
        if subprocess.run(["kill", "-0", str(pid)], capture_output=True).returncode != 0:
            break
        time.sleep(0.1)
    app.stop()   # a no-op if it has quit; otherwise the driver's quit


def write_prefs(prefs):
    for key, value in prefs:
        kind = "-float" if isinstance(value, float) else "-int" if isinstance(value, int) else "-string"
        subprocess.run(["defaults", "write", DOMAIN, key, kind, str(value)], check=True)


def start_again(app, prefs=()):
    """Start the app (with the settings it saved), after writing any prefs given; it has quit already."""
    app.stop()
    write_prefs(prefs)
    app.fresh = False
    try:
        app.start()
    finally:
        app.fresh = True
    app.log_next = 0
    app.wait(seconds=0.6)   # the window's size is fitted at start and moved after 10 frames


def relaunch(app, prefs=()):
    """Quit (Cmd+Q), set prefs, Start the app."""
    quit_from_menu(app)
    start_again(app, prefs)


def player_log(app):
    try:
        with open(app.logfile, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return []


# ---------------------------------------------------------------------------------------------------------------------
# the screen inside the app

def wait_until(app, fn, timeout=3.0, frames=1):
    """Polls fn() (each poll a frame or more apart) until it's truthy or the time is up; returns its last value."""
    until = time.time() + timeout
    while True:
        value = fn()
        if value or time.time() > until:
            return value
        app.wait(frames=frames)


def tabs_lit(app):
    return [p for p in PAGES if "seg-opt--on" in app.one(name="Tab" + p)["cls"].split()]


def pages_shown(app):
    return [e["name"][4:] for e in app.find(cls="page--shown")]


def caps(app, page):
    """The captions shown on a page, in order (SEQUENCE's caption also counts the frames: only its first word)."""
    out = []
    for e in app.tree(within={"name": "Page" + page}):
        if "cap" in e["cls"].split() and e.get("text"):
            out.append(e["text"].split("  ")[0])
    return out


def seg_options(app, name):
    return [(e.get("text"), "seg-opt--on" in e["cls"].split()) for e in app.find(cls="seg-opt", within={"name": name})]


def section_shown(app, name):
    found = app.find(name=name)
    return bool(found) and "sound-section--shown" in found[0]["cls"].split()


def readout_list(app):
    return [(app.text("ReadoutLabel%d" % i), app.text("ReadoutValue%d" % i)) for i in range(4)]


def readout(app, label):
    return app.readouts().get(label)


def enabled(app, name):
    return app.one(name=name)["enabled"]


def status(app, part):
    """One part of the status line: ClockStatus, SoundStatus, RecordStatus (or Message, the message line)."""
    return app.one(name=part).get("text", "")


def status_line(app):
    return " | ".join(status(app, p) for p in ("ClockStatus", "SoundStatus", "RecordStatus"))


def log_texts(app):
    """Setup › Log's entries (its texts), oldest first; the Log section must be shown."""
    return [e.get("text", "") for e in app.find(cls="log-text")]


def open_log(app):
    app.page("Setup")
    app.seg("SetupSectionSeg", "Log")
    app.wait(frames=3)


def choose_in(app, port=SENDER):
    app.choose("InDevice", port)
    app.wait(frames=3)


def frames_to_play(app, ev=None, n=8):
    """Plan correction: from a fresh start there is one frame, and with Loop off playback plays it for one beat and
    finishes, so checks that watch several beats of playing first make n frames (New) and go back to frame 1."""
    for _ in range(n - 1):
        app.click(name="New")
        app.wait(frames=2)
    app.click(name="FrameStart")
    app.wait(frames=3)
    if ev is not None:
        ev.note("(added) %d frames made first: one frame plays one beat and finishes" % n)


def tooltip(app):
    shown = app.find(cls="tooltip--shown")
    return shown[0] if shown else None


def rest_on(app, seconds=1.0, **element):
    """The pointer moved onto an element and rested there; returns the tooltip shown then (or None)."""
    app.move(**element)
    app.wait(seconds=seconds)
    return tooltip(app)


def watch(app, names, seconds):
    """Every text the named elements showed, frame by frame, over some seconds."""
    return app.send("wait", seconds=seconds, watch=list(names), watchFrames=1, _timeout=seconds + 30)["watched"]


def section_rect(app, page, caption):
    """The rect of the section (a .section) on a page that holds the caption."""
    elements = app.tree(within={"name": "Page" + page}, all=True)
    label = next(e for e in elements if "cap" in e["cls"].split() and (e.get("text") or "").startswith(caption)
                 and e["shown"])
    lx, ly = label["rect"][0] + 1, label["rect"][1] + 1
    holders = [e for e in elements if "section" in e["cls"].split() and e["shown"]
               and e["rect"][0] <= lx <= e["rect"][0] + e["rect"][2] and e["rect"][1] <= ly <= e["rect"][1] + e["rect"][3]]
    return min(holders, key=lambda e: e["rect"][2] * e["rect"][3])["rect"]


def place(app, *cells):
    for c, r in cells:
        app.click_cell(c, r)


def blue_column(app, row=1):
    """The column (1–8) of the Blue emitter in a row, or None."""
    for (c, r), colour in emitters(app).items():
        if r == row and colour == "Blue":
            return c
    return None


def tempera_note(midi, note, on=True):
    """A Control-channel note (channel 16) from the sender, as the Tempera sends it."""
    if on:
        midi.note_on(SENDER, note, 100, channel=16)
    else:
        midi.note_off(SENDER, note, channel=16)


def frames_for_play(app, count=2, loop=True):
    """A sequence that keeps playing: `count` frames (New), back to frame 1, Loop on (Compose › Playback)."""
    for _ in range(count - 1):
        app.click(name="New")
        app.wait(frames=2)
    app.click(name="FrameStart")
    app.wait(frames=2)
    if loop:
        app.seg("LoopSeg", "On")


def state(app):
    return app.get("FrameSequenceManager:State")


# ---------------------------------------------------------------------------------------------------------------------
# what lies where: for the checks that nothing is cut off and that the layout scales

CONTROL_TYPES = {"Button", "DropdownField", "SliderInt", "Slider", "Toggle", "TextField", "ScrollView"}
CONTROL_CLASSES = {"seg", "valbox", "readout-value", "readout-label", "cell", "emitter", "sound-value", "key"}
PANELS = ("Header", "GridPanel", "FrameBar", "Readouts", "PagePanel", "Transport")


def _scrolled(e):
    return "unity-content-container" in e["path"].split("/")


def controls(app):
    """The shown controls (buttons, switches, menus, sliders, value boxes, readouts, grid cells), not counting what
    scrolls inside a list (the list itself counts), each with the panel it belongs to."""
    out = []
    for e in app.tree(all=True):
        if not e["shown"] or _scrolled(e) or e["name"].startswith("unity-"):
            continue
        classes = set(e["cls"].split())
        if e["type"] in CONTROL_TYPES or classes & CONTROL_CLASSES:
            if e["rect"][2] <= 0 or e["rect"][3] <= 0:
                continue
            parts = e["path"].split("/")
            e["panel"] = next((p for p in reversed(parts) if p in PANELS), None)
            out.append(e)
    return out


def describe(e):
    what = e.get("text") or e["name"] or e["type"]
    return "%s (%s) at %s" % (what, e.get("panel") or "-", [round(v) for v in e["rect"]])


def cut_off(app):
    """Controls not wholly inside the window, and (apart) controls that run past their own panel (inside the window
    still, but over its edge: panels don't clip, so they hang over the next panel)."""
    width, height = app.send("ping")["panel"]
    panels = {}
    for name in PANELS:
        found = app.find(name=name)
        if found:
            panels[name] = found[0]["rect"]
    outside, past = [], []
    for e in controls(app):
        x, y, w, h = e["rect"]
        if x < -0.5 or y < -0.5 or x + w > width + 0.5 or y + h > height + 0.5:
            outside.append(describe(e))
        elif e.get("panel") in panels and not inside(e["rect"], panels[e["panel"]], slack=0.5):
            past.append("%s past %s %s" % (describe(e), e["panel"], [round(v) for v in panels[e["panel"]]]))
    return outside, past, (width, height)


def views(app, sections=False):
    """Every page in turn (and with sections, each section of Sound and Setup): yields the view's name."""
    for page in PAGES:
        app.page(page)
        app.wait(frames=3)
        if sections and page in ("Sound", "Setup"):
            seg = "SoundSectionSeg" if page == "Sound" else "SetupSectionSeg"
            for option, _ in seg_options(app, seg):
                app.seg(seg, option)
                app.wait(frames=3)
                yield "%s › %s" % (page, option)
        else:
            yield page


def check_nothing_cut_off(app, ev, sections, what):
    """Cut off: a control past the window's edge, or past its own panel (panels don't clip, and the next panel, drawn
    over it, hides what hangs out: Record's Timing under the transport, say)."""
    found = []
    size = None
    for view in views(app, sections):
        outside, past, size = cut_off(app)
        if outside or past:
            found.append("%s: %s%s" % (view,
                                       ("%d outside the window, e.g. %s" % (len(outside), "; ".join(outside[:3]))) if outside else "",
                                       ("%s%d past their own panel (under the next), e.g. %s" % ("; " if outside else "", len(past), "; ".join(past[:3]))) if past else ""))
            ev.shot(re.sub(r"[^A-Za-z]+", "-", view).strip("-").lower())
    ev.note("the window is %g × %g in the panel's units" % size)
    ev.expect(not found, what, " | ".join(found) or "every control inside the window and inside its own panel")


def layout(app):
    """Every shown element with a name or text on the page: (key, rect in the panel's units)."""
    out, seen = [], {}
    for e in app.tree():
        key = (e["name"], e.get("text"), e["path"])
        seen[key] = seen.get(key, 0) + 1
        out.append(((key, seen[key]), e["rect"]))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# mac-global-window

@check("global-1")
def global_1(app, midi, ev):
    app.wait(seconds=0.6)
    info = screens()
    main = info["screens"][0]
    vx, vy, vw, vh = main["visibleTL"]
    got = content(app)
    height = work_area(app, main)[1]
    ev.note("screen %s: %g pixels a point, visible frame %d × %d points, %d tall when the app read it" % (
        main["name"], main["scale"], vw, vh, height))
    ev.expect(got != (720, 450), "not 720 × 450", "%d × %d points" % got)
    ev.equal(got[0], 1440, "the content is 1440 points wide")
    ev.equal(pixels(app), (got[0] * 2, got[1] * 2), "its pixels are twice its points (2 pixels a point)")
    if vh >= 928:
        ev.equal(got, (1440, 900), "The content is 1440 × 900 points")
        ev.equal(pixels(app), (2880, 1800), "(2880 × 1800 pixels)")
    else:
        ev.equal(got[1], height - TITLE_BAR, "(this screen: as tall as the visible frame less 28 points)")
        ev.person("on a screen with at least 928 points clear of the menu bar and the Dock, that a first start's content "
                  "is 1440 × 900 points (2880 × 1800 pixels): this Mac's visible frame is %d points tall, under the "
                  "check's 928, so its first step can't be met here" % vh)


@check("global-2")
def global_2(app, midi, ev):
    app.wait(seconds=0.6)
    info = screens()
    frame = window_frame(app)
    s = screen_of(info, frame)
    ev.expect(inside(frame, s["visibleTL"], foot=DOCK),
              "The whole window, title bar included, lies inside the visible frame",
              "window %s, visible frame %s (points from the top left)" % (list(frame), list(s["visibleTL"])))


@check("global-3")
def global_3(app, midi, ev):
    ev.equal(tabs_lit(app), ["Compose"], "The Compose tab is lit")
    ev.equal(pages_shown(app), ["Compose"], "the Compose page is shown")
    ev.equal([e.get("text") for e in file_buttons(app)], ["Load…", "Append…", "Save…"],
             "Load…, Append… and Save… show in Compose › Frames")


@check("global-5")
def global_5(app, midi, ev):
    info = screens()   # at once: which app was in front while it started
    ev.expect(info["front"] != app.pid, "(started in the background, another app in front)",
              "in front: %s (pid %d); the build: pid %d" % (info["frontName"], info["front"], app.pid))
    app.wait(seconds=0.6)
    info = screens()
    frame = window_frame(app)
    s = screen_of(info, frame)
    got = content(app)
    ev.note("visible frame %d × %d points" % tuple(s["visibleTL"][2:]))
    ev.equal(got, fitted_default(app, info), "The content is 1440 × 900 points (on a screen with less than 928 points "
                                             "clear: 1440 wide and as tall as the visible frame less 28)")
    ev.expect(inside(frame, s["visibleTL"], foot=DOCK), "inside the visible frame of the screen it opened on",
              "window %s, visible frame %s" % (list(frame), list(s["visibleTL"])))


@check("global-6")
def global_6(app, midi, ev):
    resize(app, 1200, 750)
    ev.note("before quitting: %d × %d points" % content(app))
    relaunch(app)
    ev.equal(content(app), (1200, 750), "The content is 1200 × 750 points")


@check("global-7")
def global_7(app, midi, ev):
    quit_from_menu(app)
    start_again(app, [("Screenmanager Resolution Width", 1100), ("Screenmanager Resolution Height", 700)])
    opened = next((l for l in player_log(app) if l.startswith("Window ") and "a point" in l), "")
    ev.expect(opened.startswith("Window 1100 × 700 pixels"), "(it started from the remembered 1100 × 700 pixels)", opened)
    ev.equal(content(app), fitted_default(app, screens()),
             "The content is 1440 × 900 points (on a screen with less than 928 points clear: 1440 wide and as tall as "
             "the visible frame less 28)")


@check("global-8")
def global_8(app, midi, ev):
    resize(app, 720, 450)
    ev.note("before quitting: %d × %d points" % content(app))
    relaunch(app)
    ev.equal(content(app), fitted_default(app, screens()),
             "The content is 1440 × 900 points (on a screen with less than 928 points clear: 1440 wide and as tall as "
             "the visible frame less 28)")


def shrink_and_wait(app, ev, size):
    x0 = window_frame(app)[0]
    resize(app, *size, settle=0)
    ev.note("just after the resize: %d × %d points" % content(app))
    app.wait(seconds=1.0)
    x1 = window_frame(app)[0]
    if abs(x1 - x0) > 1:
        ev.note("the window's left edge moved from x %g to x %g points (it grew about its centre)" % (x0, x1))
    return content(app)


@check("global-9")
def global_9(app, midi, ev):
    ev.equal(shrink_and_wait(app, ev, (500, 300)), (640, 400), "The content grows back to 640 × 400 points")


@check("global-10")
def global_10(app, midi, ev):
    ev.equal(shrink_and_wait(app, ev, (1000, 300)), (1000, 400), "The content becomes 1000 × 400 points")


@check("global-11")
def global_11(app, midi, ev):
    ev.equal(shrink_and_wait(app, ev, (640, 400)), (640, 400), "The content stays 640 × 400 points")


@check("global-12")
def global_12(app, midi, ev):
    info = screens()
    vx, vy, vw, vh = info["screens"][0]["visibleTL"]
    if vh - TITLE_BAR >= 900 and vw >= 1440:
        start = (1440, 900)
    else:
        n = int(min((vh - TITLE_BAR) / 5, vw / 8))
        start = (8 * n, 5 * n)
        ev.note("1440 × 900 points doesn't fit this screen (visible frame %d × %d): started at %d × %d, the same shape"
                % (vw, vh, start[0], start[1]))
    move(app, vx, vy)
    resize(app, *start)
    first = content(app)
    a, pa = layout(app), app.send("ping")["panel"]
    resize(app, 1280, 800)
    second = content(app)
    b, pb = layout(app), app.send("ping")["panel"]
    ev.equal(second, (1280, 800), "(the content is 1280 × 800 points)")
    ratio = second[0] / first[0]
    # in window points: a rect in the panel's units × (the window's points / the panel's units)
    sa, sb = first[0] / pa[0], second[0] / pb[0]
    keys_b = dict(b)
    deviations = []
    gone = []
    for key, rect in a:
        other = keys_b.get(key)
        if other is None:
            gone.append(key[0][0] or key[0][1])
            continue
        want = [v * sa * ratio for v in rect]
        got = [v * sb for v in other]
        deviations.append((max(abs(p - q) for p, q in zip(want, got)), key[0][0] or key[0][1], got, want))
    deviations.sort(key=lambda d: -d[0])
    worst = deviations[0][0] if deviations else 0
    # every edge sits on a whole pixel and text is measured in whole pixels, so at another scale a label is up to half a
    # point taller or shorter, and that adds up down a column (measured: 3 points at the foot of Compose's side column).
    # Within 4 points of its place, a third of the gap between sections, counts as the same place
    moved = [d for d in deviations if d[0] > 4.0]
    ev.note("largest difference from the scaled place: %.2f points; the five largest: %s" % (worst, [
        "%s %.2f" % (d[1], d[0]) for d in deviations[:5]]))
    what = ("Every control keeps its place relative to the window, at %d/%d of its size: the layout is the same, only "
            "smaller" % (second[0], first[0])) if start != (1440, 900) else \
        "Every control keeps its place relative to the window, at 8/9 of its size: the layout is the same, only smaller"
    ev.expect(len(a) == len(b) and not gone and not moved, what,
              "%d elements, then %d; %d more than 4 points from their scaled place%s%s" % (
                  len(a), len(b), len(moved),
                  (": " + "; ".join("%s at %s, not %s" % (d[1], [round(v, 1) for v in d[2]], [round(v, 1) for v in d[3]])
                                    for d in moved[:5])) if moved else "",
                  ("; gone: %s" % gone[:5]) if gone else ""))


@check("global-13")
def global_13(app, midi, ev):
    resize(app, 640, 400)
    ev.equal(content(app), (640, 400), "(the content is 640 × 400 points)")
    check_nothing_cut_off(app, ev, True, "On every page and section, every control lies wholly inside the window")


@check("global-14")
def global_14(app, midi, ev):
    resize(app, 1024, 768)
    ev.equal(content(app), (1024, 768), "(the content is 1024 × 768 points)")
    check_nothing_cut_off(app, ev, False,
                          "On every page, every control lies wholly inside the window, the right-hand column included")


@check("global-15")
def global_15(app, midi, ev):
    info = screens()
    vx, vy, vw, vh = info["screens"][0]["visibleTL"]
    if vw >= 1600:
        move(app, vx, vy)
        resize(app, 1600, 400)
    else:
        # the window server keeps a dragged window inside the screen, so on a screen under 1600 points wide the window is
        # given that size the way the app sizes it itself (Screen.SetResolution); it then runs past the screen's edge
        app.call("UnityEngine.Screen:SetResolution", 3200, 800, False)
        app.wait(seconds=1.0)
        ev.note("this screen is %d points wide: the window was set to 1600 × 400 points by Unity's Screen.SetResolution "
                "(as AspectCorrectionService resizes it), not by dragging, and runs past the screen's edge" % vw)
    ev.equal(content(app), (1600, 400), "(the content is 1600 × 400 points)")
    check_nothing_cut_off(app, ev, False, "On every page, every control lies wholly inside the window")


@check("global-16")
def global_16(app, midi, ev):
    info = screens()
    vx, vy, vw, vh = info["screens"][0]["visibleTL"]
    width = int(min(1700, vw, (vh - TITLE_BAR) * 1700 / 950))
    size = (width, int(round(width * 950 / 1700)))
    move(app, vx, vy)
    resize(app, *size)
    if size != (1700, 950):
        ev.note("1700 × 950 points doesn't fit this screen (visible frame %d × %d): %d × %d, the same shape, as the "
                "step allows" % (vw, vh, size[0], size[1]))
    ev.equal(content(app), size, "(the content is %d × %d points)" % size)
    check_nothing_cut_off(app, ev, False, "On every page, every control lies wholly inside the window")


@check("global-17")
def global_17(app, midi, ev):
    info = screens()
    s = screen_of(info, window_frame(app))
    _, top, w, h = s["frameTL"]
    strip = s["visibleTL"][1] - top if s["notch"] else 0   # beside a camera notch, the menu bar's strip stays clear
    want = (round(w * s["scale"]), round((h - strip) * s["scale"]))
    with full_screen(app):
        got = pixels(app)
        # to 2 points: the strip as the screens tell it, and as macOS leaves it, can differ by its line
        ev.expect(got[0] == want[0] and abs(got[1] - want[1]) <= 2 * s["scale"],
                  "The app fills the screen (%d × %d pixels, all that macOS gives an app in full screen here)" % want,
                  "%d × %d pixels" % got)
        panel = app.send("ping")["panel"]
        ev.expect(panel[0] >= 1439.5 and panel[1] >= 853.5 and (panel[0] < 1440.5 or panel[1] < 854.5),
                  "the layout scales to fit (1440 × 854 of its units, with more one way only)", "%g × %g" % tuple(panel))
        ev.shot("full-screen")
        check_nothing_cut_off(app, ev, False, "with every control wholly on screen, on every page")


@check("global-18")
def global_18(app, midi, ev):
    resize(app, 1200, 750)
    before = window_frame(app)
    ev.equal(content(app), (1200, 750), "(the content is 1200 × 750 points)")
    with full_screen(app):
        ev.expect(pixels(app)[0] > 2400, "(the app is in full screen)", "%d × %d pixels" % pixels(app))
    ev.equal(content(app), (1200, 750), "The window's content is 1200 × 750 points again")
    ev.note("the window's frame before %s, after %s; left by what the green button sets, as the button is hidden in full "
            "screen until the pointer is at the top" % (before, window_frame(app)))


@check("global-19")
def global_19(app, midi, ev):
    quit_from_menu(app)
    start_again(app, [("Screenmanager Resolution Width", 1600), ("Screenmanager Resolution Height", 1000),
                      ("WindowPixelsPerPoint", 1.0)])
    info = screens()
    frame = window_frame(app)
    s = screen_of(info, frame)
    vx, vy, vw, vh = s["visibleTL"]
    aw, ah = work_area(app, s)
    want = (min(1600, aw), min(1000, ah - TITLE_BAR))
    ev.note("visible frame %d × %d points, %d × %d when the app read it; %s" % (
        vw, vh, aw, ah, "; ".join(l for l in player_log(app) if l.startswith("Window"))))
    ev.equal(content(app), want, "The content is 1600 points wide and 1000 points tall, or less to fit: no wider than "
                                 "the screen's visible frame and no taller than it less 28 points")
    sx, sy, sw, sh = s["frameTL"]
    ev.expect(frame[0] >= sx - 0.5 and frame[0] + frame[2] <= sx + sw + 0.5,
              "The whole window is on the screen: nothing past its left or right edge",
              "window x %g to %g, screen x %g to %g" % (frame[0], frame[0] + frame[2], sx, sx + sw))


@check("global-21")
def global_21(app, midi, ev):
    title, version = app.one(name="AppTitle"), app.one(name="Version")
    ev.equal((title.get("text"), version.get("text")), ("TemperaMental", "v2.0"), "The header reads “TemperaMental” then “v2.0”")
    ev.expect(title["rect"][0] < version["rect"][0], "(“v2.0” after the title)", "%s, %s" % (title["rect"], version["rect"]))


@check("global-22")
def global_22(app, midi, ev):
    ev.equal(_se(app, "get name of window 1"), "TemperaMental", "The title bar reads “TemperaMental”")


@check("global-23")
def global_23(app, midi, ev):
    app.wait(seconds=0.6)
    lines = player_log(app)
    info = screens()
    vh = info["screens"][0]["visibleTL"][3]
    w, h = fitted_default(app, info)
    opened = [l for l in lines if l.startswith("Window ") and "a point" in l]
    work = [l for l in lines if l.startswith("Work area ")]
    resized = [l for l in lines if l.startswith("Window resized to ")]
    ev.expect(any(l.startswith("Window 1440 × 900 pixels, 2 a point, ") for l in opened),
              "It has “Window 1440 × 900 pixels, 2 a point, …”", "; ".join(opened) or "no such line")
    ev.expect(any(re.match(r"Work area \d+ × \d+ points$", l) for l in work), "“Work area … points”",
              "; ".join(work) or "no such line")
    want = "Window resized to %d × %d pixels" % (w * 2, h * 2)
    ev.expect(want in resized, "“Window resized to 2880 × 1800 pixels” (on a screen with less than 928 points clear: "
                               "2880 × twice the visible frame's height less 28)", "; ".join(resized) or "no such line")
    if vh < 928:
        ev.note("visible frame %d points tall, so the expected line is “%s”" % (vh, want))


# ---------------------------------------------------------------------------------------------------------------------
# mac-global-header

PAGE_CAPS = {
    "Compose": ["FRAMES", "DRAWING", "TEMPO", "PLAYBACK", "CANVAS", "SEQUENCE"],
    "Play": ["MUTE", "CLOCK", "TEMPO", "PLAYBACK", "CANVAS", "SEQUENCE"],
    "Transform": ["TRANSFORM", "ACTIVE EMITTERS", "SETTINGS", "TEMPO", "DIRECTION", "RANDOM COUNT"],
    "Record": ["STATUS", "RECORDING", "TIMING", "TEMPO", "VOICE", "TAKES"],
}


def tab_lit_alone(app, ev, page):
    lit_tabs = tabs_lit(app)
    tab = app.one(name="Tab" + page)
    ev.expect(lit_tabs == [page] and tab["color"].lower() == "#ffffffff",
              "The %s tab is lit (white, bold) and no other tab is" % page,
              "lit: %s; its text colour %s (bold comes with the same lit rule, .tab.seg-opt--on)" % (lit_tabs, tab["color"]))


def page_shown(app, ev, page, what=None):
    ev.equal(pages_shown(app), [page], what or "the %s page is shown" % page)


def page_caps(app, ev, page):
    ev.equal(caps(app, page), PAGE_CAPS[page], "The page shows " + ", ".join(PAGE_CAPS[page][:-1]) + " and " + PAGE_CAPS[page][-1])


def by_tab(page):
    def fn(app, midi, ev):
        if page == "Compose":
            app.page("Play")
        app.page(page)
        tab_lit_alone(app, ev, page)
        page_shown(app, ev, page)
        page_caps(app, ev, page)
    return fn


for _n, _p in ((24, "Compose"), (25, "Play"), (26, "Transform"), (27, "Record")):
    check("global-%d" % _n)(by_tab(_p))


@check("global-28")
def global_28(app, midi, ev):
    app.page("Sound")
    tab_lit_alone(app, ev, "Sound")
    page_shown(app, ev, "Sound")
    ev.equal(seg_options(app, "SoundSectionSeg"), [("Emitters", True), ("Effects", False), ("Tracks", False)],
             "The page shows the switch Emitters / Effects / Tracks with Emitters lit")
    ev.expect(section_shown(app, "SoundEmitters") and not section_shown(app, "SoundEffects")
              and not section_shown(app, "SoundTracks"), "and the Emitters table",
              "Emitters %s, Effects %s, Tracks %s" % tuple(section_shown(app, n) for n in ("SoundEmitters", "SoundEffects", "SoundTracks")))


@check("global-29")
def global_29(app, midi, ev):
    app.page("Setup")
    tab_lit_alone(app, ev, "Setup")
    page_shown(app, ev, "Setup")
    ev.equal(seg_options(app, "SetupSectionSeg"), [("Settings", True), ("Keys", False), ("Log", False)],
             "The page shows the switch Settings / Keys / Log with Settings lit")
    ev.equal(caps(app, "Setup"), ["PORTS", "TEMPERA", "APP"], "and PORTS, TEMPERA and APP")


def by_key(page, key, first=None):
    def fn(app, midi, ev):
        if first:
            app.page(first)
        app.key(key)
        app.wait(frames=3)
        ev.equal(tabs_lit(app), [page], "The %s tab is lit" % page)
        page_shown(app, ev, page, "and the %s page is shown" % page)
    return fn


check("global-30")(by_key("Compose", "f1", first="Play"))
for _n, _p, _k in ((31, "Play", "f2"), (32, "Transform", "f3"), (33, "Record", "f4"), (34, "Sound", "f5"), (35, "Setup", "f6")):
    check("global-%d" % _n)(by_key(_p, _k))

SECTIONS = {"Sound": ("SoundSectionSeg", {"Emitters": "SoundEmitters", "Effects": "SoundEffects", "Tracks": "SoundTracks"}),
            "Setup": ("SetupSectionSeg", {"Settings": "SetupSettings", "Keys": "SetupKeys", "Log": "SetupLog"})}


def section_is(app, ev, page, option, what):
    seg, names = SECTIONS[page]
    lit_options = [o for o, on in seg_options(app, seg) if on]
    shown = [o for o, n in names.items() if section_shown(app, n)]
    ev.expect(lit_options == [option] and shown == [option], what, "lit: %s; shown: %s" % (lit_options, shown))


def reselect(page, before, after, what, key=None):
    def fn(app, midi, ev):
        if key:
            app.key(key)
        else:
            app.page(page)
        app.wait(frames=3)
        seg, _ = SECTIONS[page]
        if before != list(SECTIONS[page][1])[0]:
            app.seg(seg, before)
        section_is(app, ev, page, before, "(%s shows)" % before)
        if key:
            app.key(key)
        else:
            app.page(page)
        app.wait(frames=3)
        section_is(app, ev, page, after, what)
    return fn


check("global-36")(reselect("Sound", "Emitters", "Effects", "Effects is lit in the section switch and the Effects section is shown"))
check("global-37")(reselect("Sound", "Effects", "Tracks", "Tracks is lit and the Tracks section is shown"))
check("global-38")(reselect("Sound", "Tracks", "Emitters", "Emitters is lit and the Emitters section is shown"))
check("global-39")(reselect("Sound", "Emitters", "Effects", "Effects is lit and the Effects section is shown", key="f5"))
check("global-40")(reselect("Setup", "Settings", "Keys", "Keys is lit in the section switch and the Keys list is shown"))
check("global-41")(reselect("Setup", "Log", "Settings", "Settings is lit and the Settings section is shown"))
check("global-42")(reselect("Setup", "Settings", "Keys", "Keys is lit and the Keys list is shown", key="f6"))

COMPOSE_HINT = "Draw, then New or Duplicate for the next frame"


@check("global-43")
def global_43(app, midi, ev):
    app.page("Play")
    app.page("Compose")
    app.wait(frames=5)
    app.log_next = 0
    before_lines = app.log()
    before_page = pages_shown(app), tabs_lit(app)
    app.page("Compose")
    app.wait(seconds=0.5)
    after_lines = app.log()
    ev.equal((pages_shown(app), tabs_lit(app)), before_page, "Compose stays shown, as it was")
    open_log(app)
    entries = log_texts(app)
    last_play = max(i for i, t in enumerate(entries) if t == "Space plays from the current frame")
    visit = entries[last_play + 1:]
    ev.equal(visit.count(COMPOSE_HINT), 1,
             "No new message: Setup › Log has the Compose hint once for this visit, not twice")
    ev.note("Log after the Play hint: %s; Unity log lines after the second click: %s"
            % (visit, [l for l in after_lines if l.strip()]))


def remembered(steps, check_after):
    def fn(app, midi, ev):
        steps(app)
        relaunch(app)
        check_after(app, ev)
    return fn


@check("global-44")
def global_44(app, midi, ev):
    app.page("Record")
    relaunch(app)
    ev.equal(tabs_lit(app), ["Record"], "The Record tab is lit")
    page_shown(app, ev, "Record", "and the Record page is shown")


@check("global-45")
def global_45(app, midi, ev):
    app.page("Sound")
    app.seg("SoundSectionSeg", "Tracks")
    relaunch(app)
    # Plan correction: the app reopens on Sound (the page is remembered too), and clicking the tab of the page
    # already shown steps to the next section by design (PageUIManager.onPageReselected), so look before clicking.
    if app.current_page() != "Sound":
        app.page("Sound")
    else:
        ev.note("(plan correction) the app reopened on Sound, so the tab was not clicked: a click there steps to the next section")
    section_is(app, ev, "Sound", "Tracks", "Tracks is lit and the Tracks section is shown")


@check("global-46")
def global_46(app, midi, ev):
    app.page("Setup")
    app.seg("SetupSectionSeg", "Log")
    relaunch(app)
    # Plan correction: the app reopens on Setup (the page is remembered too), and clicking the tab of the page
    # already shown steps to the next section by design (PageUIManager.onPageReselected), so look before clicking.
    if app.current_page() != "Setup":
        app.page("Setup")
    else:
        ev.note("(plan correction) the app reopened on Setup, so the tab was not clicked: a click there steps to the next section")
    section_is(app, ev, "Setup", "Log", "Log is lit and the Log section is shown")


@check("global-47")
def global_47(app, midi, ev):
    out_monitor(app)
    choose_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Now")
    app.click(name="RecordTransport")
    app.wait(frames=5)
    ev.equal(status(app, "RecordStatus"), "Rec Replace", "(the status line says “Rec Replace”)")
    app.page("Setup")
    app.wait(frames=5)
    page_shown(app, ev, "Setup", "The Setup page is shown")
    ev.equal(status(app, "RecordStatus"), "Rec Replace", "The status line still says “Rec Replace”: recording carries on")
    ev.note("recorder state: %s" % app.get("MidiRecorder:State"))


def undo_redo(app):
    return enabled(app, "Undo"), enabled(app, "Redo")


@check("global-48")
def global_48(app, midi, ev):
    undo, redo = app.one(name="Undo"), app.one(name="Redo")
    before = (emitters(app), app.readouts(), app.status())
    app.click(name="Undo")
    app.click(name="Redo")
    app.wait(frames=3)
    after = (emitters(app), app.readouts(), app.status())
    ev.expect(not undo["enabled"] and not redo["enabled"] and before == after,
              "↩ and ↪ in the header are both locked (dimmed, and clicking them does nothing)",
              "↩ enabled %s, ↪ enabled %s; text colours %s, %s; after clicking both: %s"
              % (undo["enabled"], redo["enabled"], undo["color"], redo["color"], "nothing changed" if before == after else after))


@check("global-49")
def global_49(app, midi, ev):
    app.click_cell(1, 1)
    u, r = undo_redo(app)
    ev.equal(u, True, "↩ is unlocked")
    ev.equal(r, False, "↪ stays locked")


@check("global-50")
def global_50(app, midi, ev):
    app.click_cell(1, 1)
    app.click(name="Undo")
    app.wait(frames=3)
    u, r = undo_redo(app)
    ev.equal(r, True, "↪ is unlocked")
    ev.equal(u, False, "↩ is locked")


def system_ports(midi):
    """The Mac's MIDI ports: {"sources": inputs, "destinations": outputs}, without those of real gear, which the drive
    build leaves alone."""
    ports = midi.ports()
    return {"sources": [name for kind, name in ports if kind == "src"],
            "destinations": [name for kind, name in ports if kind == "dst"]}


def open_menu(app, name, index=0):
    """Opens a menu; returns its items as (text, ticked)."""
    app.click(name=name, index=index)
    app.wait(frames=3)
    return menu_items(app)


def menu_items(app):
    items = app.find(cls="unity-base-dropdown__item")
    labels = app.find(cls="unity-base-dropdown__label")
    ticks = app.tree(within={"cls": "unity-base-dropdown__container-inner"}, all=True)
    out = []
    for e in items:
        y0, y1 = e["rect"][1] - 1, e["rect"][1] + e["rect"][3]
        text = next((l.get("text") for l in labels if y0 <= l["rect"][1] <= y1), None)
        tick = next((t["shown"] for t in ticks if "unity-base-dropdown__checkmark" in t["cls"].split()
                     and y0 <= t["rect"][1] <= y1), False)
        out.append((text, tick))
    return out


@check("global-51")
def global_51(app, midi, ev):
    items = open_menu(app, "InDevice")
    texts = [t for t, _ in items]
    inputs = system_ports(midi)["sources"]
    app.key("esc")
    ev.expect(texts[:2] == ["Choose a device", "None"] and sorted(texts[2:]) == sorted(inputs) and SENDER in texts and KEYS in texts,
              "The list starts with “Choose a device” and “None”, then every connected input port, the sender (TM Sender) and "
              "the keyboard (TM Keys) among them", "list %s; the Mac's inputs %s" % (texts, inputs))


@check("global-52")
def global_52(app, midi, ev):
    in_use = app.text("OutDevice")
    items = open_menu(app, "OutDevice")
    outputs = system_ports(midi)["destinations"]
    app.key("esc")
    texts = [t for t, _ in items]
    ticked = [t for t, on in items if on]
    ev.expect(sorted(texts) == sorted(outputs) and MONITOR in texts and ticked == [in_use],
              "The list holds every connected output port, the monitor among them, with the one in use ticked",
              "list %s, ticked %s; in use %r; the Mac's outputs %s" % (texts, ticked, in_use, outputs))


@check("global-53")
def global_53(app, midi, ev):
    app.choose("InDevice", SENDER)
    seen = message_seen(app, "In: TM Sender", timeout=1.0)
    ev.equal(app.text("InDevice"), SENDER, "The header's IN shows “TM Sender”")
    ev.equal(seen, "In: TM Sender", "The message line says “In: TM Sender”")


@check("global-54")
def global_54(app, midi, ev):
    choose_in(app)
    texts = [t for t, _ in open_menu(app, "InDevice")]
    app.key("esc")
    ev.expect("Choose a device" not in texts and texts[:1] == ["None"],
              "“Choose a device” is no longer in the list: it starts with “None”", texts)


@check("global-55")
def global_55(app, midi, ev):
    choose_in(app)
    app.page("Setup")
    setup_in = app.find(name="InDevice", within={"name": "PageSetup"})
    ev.equal(setup_in[0].get("text") if setup_in else None, SENDER, "Setup › Settings › Ports › In shows “TM Sender”")


@check("global-56")
def global_56(app, midi, ev):
    # Plan correction: a fresh start already has the monitor as Out, so choosing it again changes nothing and says
    # nothing. The check chooses another port, TM Monitor 2.
    from checks_play_loop import add_monitor2
    add_monitor2(app, midi)
    app.page("Setup")
    before = app.text("OutDevice")
    ev.note("Out before: %r; (plan correction) chose %s, a port other than the one already chosen" % (before, MONITOR2))
    app.choose("OutDevice", MONITOR2, index=1)    # the second OutDevice: Setup › Settings › Ports › Out
    seen = message_seen(app, "Out: %s" % MONITOR2, timeout=1.0)
    header = app.find(name="OutDevice", within={"name": "Header"})
    ev.equal(header[0].get("text") if header else None, MONITOR2, "The header's OUT shows the monitor")
    ev.equal(seen, "Out: %s" % MONITOR2,
             "The message line says “Out: <the monitor>”, with the monitor's port name")


@check("global-57")
def global_57(app, midi, ev):
    out_monitor(app)
    frames_to_play(app, ev)
    app.key("space")
    app.wait(frames=2)
    playing_before = state(app)
    items = open_menu(app, "OutDevice")
    playing_open = state(app)
    texts = [t for t, _ in items]
    ok = MONITOR in texts
    if ok:
        app.key("esc")
        app.choose("OutDevice", MONITOR)
    ev.note("playback state: %s after Space, %s with the menu open" % (playing_before, playing_open))
    ev.expect(ok and app.text("OutDevice") == MONITOR, "The list opens and a port can be chosen",
              "list %s; Out now %r" % (texts, app.text("OutDevice")))
    ev.expect(playing_open == "Playing", "(while playing)", "playback state with the menu open: %s" % playing_open)


# ---------------------------------------------------------------------------------------------------------------------
# mac-global-pages

def file_buttons(app):
    """Load…, Append… and Save… as they lie in Compose › Frames, left to right."""
    x, y, w, h = section_rect(app, "Compose", "FRAMES")
    return sorted((e for n in ("Load", "Append", "Save") for e in app.find(name=n, within={"name": "PageCompose"})
                   if x <= e["rect"][0] and e["rect"][0] + e["rect"][2] <= x + w and y <= e["rect"][1] and e["rect"][1] + e["rect"][3] <= y + h),
                  key=lambda e: e["rect"][0])


@check("global-59")
def global_59(app, midi, ev):
    files = file_buttons(app)
    ev.equal([e.get("text") for e in files], ["Load…", "Append…", "Save…"], "Load…, Append… and Save… are in Compose › Frames")
    x, y, w, h = section_rect(app, "Compose", "FRAMES")
    buttons = [e for e in app.tree(within={"name": "PageCompose"}) if e["type"] == "Button"
               and x <= e["rect"][0] <= x + w and y <= e["rect"][1] <= y + h]
    line = {round(e["rect"][1], 1) for e in files}
    ev.expect(len(line) == 1 and max(round(e["rect"][1], 1) for e in buttons) == max(line), "… they are its last line",
              "tops %s; the section's buttons: %s" % (sorted(line), sorted((round(e["rect"][1], 1), e.get("text")) for e in buttons)))
    widths = [round(e["rect"][2], 1) for e in files]
    left, right = files[0]["rect"][0] - x, x + w - (files[-1]["rect"][0] + files[-1]["rect"][2])
    ev.expect(max(widths) - min(widths) <= 1 and abs(left - right) <= 2.5, "… sharing its width equally",
              "widths %s; %.1f from the section's left edge, %.1f from its right" % (widths, left, right))
    display, page = app.one(name="Readouts")["rect"], app.one(name="PagePanel")["rect"]
    between = [e.get("text") for e in app.tree(all=True) if e["type"] == "Button" and e["shown"] and e["rect"][0] >= page[0]
               and display[1] + display[3] <= e["rect"][1] < page[1]]
    ev.expect(not between and page[1] - display[1] - display[3] <= 8.5, "no row of buttons lies between the display and the page",
              "between them: %s; %.1f apart" % (between, page[1] - display[1] - display[3]))


@check("global-60")
def global_60(app, midi, ev):
    app.page("Sound")
    names = ["SoundSectionSeg", "SendAll", "UnsetAll", "SoundTargetSeg"]
    rects = [app.one(name=n)["rect"] for n in names]
    middles = [round(r[1] + r[3] / 2, 1) for r in rects]
    first = min(e["rect"][1] for e in app.tree(within={"name": "PageSound"}) if e["type"] == "Button" or "seg" in e["cls"].split())
    ev.expect([r[0] for r in rects] == sorted(r[0] for r in rects) and first >= min(r[1] for r in rects) - 0.5,
              "One line at the top of the page holds the section switch, Send all, Unset all, then Sequence / Frame / Rec moves",
              "left edges %s; the page's first control at %.1f" % (dict(zip(names, (round(r[0], 1) for r in rects))), first))
    ev.expect(max(middles) - min(middles) <= 0.6, "… their middles in line", dict(zip(names, middles)))
    ev.equal([app.text("SendAll"), app.text("UnsetAll")], ["Send all", "Unset all"], "(their names)")


@check("global-61")
def global_61(app, midi, ev):
    tops, gaps = {}, {}
    for page in PAGES:
        app.page(page)
        if page in ("Sound", "Setup"):
            tops[page] = round(app.one(name=page + "SectionSeg")["rect"][1], 1)
        else:
            tops[page] = round(min(e["rect"][1] for e in app.find(cls="section", within={"name": "Page" + page})), 1)
        display, panel = app.one(name="Readouts")["rect"], app.one(name="PagePanel")["rect"]
        gaps[page] = round(panel[1] - display[1] - display[3], 1)
    ev.expect(max(tops.values()) - min(tops.values()) <= 0.6, "On all six pages it starts at the same height", tops)
    ev.expect(len(set(gaps.values())) == 1 and max(gaps.values()) <= 8.5, "… straight under the display",
              "from the display to the page's panel: %s" % gaps)


TRANSPORT = ["PlayPause", "Stop", "RecordTransport", "Hold"]


def places(app, names):
    return {n: tuple(round(v, 1) for v in app.one(name=n)["rect"]) for n in names}


@check("global-62")
def global_62(app, midi, ev):
    names = ["GridPanel", "FrameBar", "Readouts"] + TRANSPORT
    first = places(app, names)
    differ = []
    for page in PAGES[1:]:
        app.page(page)
        now = places(app, names)
        differ += ["%s on %s: %s, not %s" % (n, page, now[n], first[n]) for n in names if now[n] != first[n]]
    ev.expect(not differ, "On all six pages each is in the same place at the same size",
              "; ".join(differ) or "the grid %s, frame bar %s, display %s, transport %s" %
              (first["GridPanel"], first["FrameBar"], first["Readouts"], [first[n] for n in TRANSPORT]))


@check("global-63")
def global_63(app, midi, ev):
    rects = {}
    for page in ("Compose", "Play", "Transform", "Record"):
        app.page(page)
        rects[page] = tuple(round(v, 1) for v in section_rect(app, page, "TEMPO"))
    ev.expect(len(set(rects.values())) == 1, "The four are identical: same top-left corner, width and height", rects)


@check("global-64")
def global_64(app, midi, ev):
    names = ("TEMPO", "PLAYBACK", "CANVAS")
    rects, feet = {}, {}
    for page, beside in (("Compose", "DRAWING"), ("Play", "CLOCK")):
        app.page(page)
        rects[page] = {n: [round(v, 1) for v in section_rect(app, page, n)] for n in names}
        b = section_rect(app, page, beside)
        feet[page] = (round(rects[page]["CANVAS"][1] + rects[page]["CANVAS"][3], 1), round(b[1] + b[3], 1))
    compose, play = rects["Compose"], rects["Play"]
    ev.expect(all(abs(compose[n][i] - play[n][i]) <= 0.6 for n in names for i in range(3)),
              "Each has the same left edge, width and top on both pages", rects)
    ev.expect(all(abs(compose[n][3] - play[n][3]) <= 0.6 for n in names[:2]), "… and TEMPO and PLAYBACK the same height",
              {n: (compose[n][3], play[n][3]) for n in names[:2]})
    ev.expect(all(r["TEMPO"][1] < r["PLAYBACK"][1] < r["CANVAS"][1] for r in rects.values())
              and all(abs(a - b) <= 0.6 for a, b in feet.values()),
              "CANVAS is the last of the three and ends in line with the column beside it",
              "the feet of CANVAS and of the section beside it: %s" % feet)


@check("global-65")
def global_65(app, midi, ev):
    app.page("Sound")
    sound = app.one(name="SoundSectionSeg")["rect"]
    app.page("Setup")
    setup = app.one(name="SetupSectionSeg")["rect"]
    ev.expect(all(abs(a - b) < 0.5 for a, b in zip(sound, setup)), "Both have the same left edge, top, width and height",
              "Sound %s, Setup %s" % (sound, setup))


LEAD_TINT = "#7c9bc6ff"


def lead_look(e):
    return "btn--lead" in e["cls"].split() and (e.get("tint") or "").lower() == LEAD_TINT and e["color"].lower() == "#ffffffff"


@check("global-66")
def global_66(app, midi, ev):
    wrong = []
    seen = {}
    for page in PAGES:
        app.page(page)
        play, record = app.one(name="PlayPause"), app.one(name="RecordTransport")
        seen[page] = (lead_look(play), lead_look(record), play.get("tint"), record.get("tint"))
        want = (page != "Record", page == "Record")
        if (seen[page][0], seen[page][1]) != want:
            wrong.append(page)
    others = [p for p in PAGES if p != "Record"]
    ev.expect(not [p for p in wrong if p != "Record"],
              "► Play has the lead look (blue face, larger bold white text) on Compose, Play, Transform, Sound and Setup; "
              "● Record is a plain button there", {p: seen[p] for p in others})
    ev.expect("Record" not in wrong, "On Record, ● Record has the lead look and ► Play is plain", seen["Record"])


READOUTS = {
    "Compose": [("FRAME", "1 / 1"), ("EMITTERS", "0"), ("EVENTS", "0"), ("NOTES", "0")],
    "Play": [("FRAME", "1 / 1"), ("BEAT", "-"), ("EMITTERS", "0"), ("NOTES", "0")],
    "Transform": [("FRAME", "1 / 1"), ("EMITTERS", "0"), ("NEXT IN", "-"), ("EVENTS", "0")],
    "Record": [("FRAME", "1 / 1"), ("BEAT", "-"), ("EVENTS", "0"), ("NOTES", "0")],
    "Sound": [("FRAME", "1 / 1"), ("SET", "0 / 101"), ("LAST", "-"), ("CANVAS", "-")],
    "Setup": [("FRAME", "1 / 1"), ("EMITTERS", "0"), ("EVENTS", "0"), ("NOTES", "0")],
}


def readouts_of(page):
    def fn(app, midi, ev):
        if page != "Compose":
            app.page(page)
        got = readout_list(app)
        want = READOUTS[page]
        ev.equal([l for l, _ in got], [l for l, _ in want],
                 "The four readouts are, left to right, " + ", ".join(l for l, _ in want))
        ev.equal([v for _, v in got], [v for _, v in want], "Their values are " + ", ".join("“%s”" % v for _, v in want))
    return fn


for _n, _p in ((67, "Compose"), (68, "Play"), (69, "Transform"), (70, "Record"), (71, "Sound"), (72, "Setup")):
    check("global-%d" % _n)(readouts_of(_p))


@check("global-73")
def global_73(app, midi, ev):
    app.click(name="New")
    app.wait(frames=2)
    app.click(name="New")
    app.wait(frames=2)
    app.click(name="FramePrev")
    app.wait(frames=3)
    ev.equal(readout(app, "FRAME"), "2 / 3", "FRAME shows “2 / 3”")


@check("global-74")
def global_74(app, midi, ev):
    place(app, (1, 1), (2, 1), (3, 1))
    app.click_cell(2, 1, button="right")
    ev.equal(readout(app, "EMITTERS"), "2", "EMITTERS shows “2”")


def load_file(app, name, frames=None):
    """Compose › Load…, the dialog answered with Tests/Files/<name> (copied outside ~/Documents)."""
    if app.current_page() != "Compose":
        app.page("Compose")
    app.dialogs([app.stage(name)])
    app.click(name="Load")
    until = time.time() + 5
    while time.time() < until:
        if frames is None or (readout(app, "FRAME") or "").endswith("/ %d" % frames):
            break
        app.wait(frames=3)
    app.wait(seconds=0.3)


@check("global-75")
def global_75(app, midi, ev):
    load_file(app, "Pattern.mid", frames=8)
    app.click(name="FrameNext")
    app.wait(frames=3)
    ev.note("FRAME %s" % readout(app, "FRAME"))
    ev.equal(readout(app, "EVENTS"), "2", "EVENTS shows “2”")
    ev.equal(readout(app, "NOTES"), "1", "NOTES shows “1”")


def poll(app, name, seconds, until=None):
    """The texts an element showed over some seconds, each with when it first showed (seconds from the start)."""
    start = time.time()
    out = []
    while time.time() - start < seconds:
        text = app.text(name)
        if not out or out[-1][1] != text:
            out.append((round(time.time() - start, 3), text))
            if until and until(text):
                break
        app.wait(frames=1)
    return out


def spacing(changes, first=0):
    """The seconds between successive changes, from index first."""
    return [round(b[0] - a[0], 3) for a, b in zip(changes[first:], changes[first + 1:])]


def beat_seconds(app):
    return 60.0 / float(app.get("MidiTempoManager:bpm") or 128)


@check("global-76")
def global_76(app, midi, ev):
    out_monitor(app)
    frames_to_play(app, ev)
    app.page("Play")
    app.key("space")
    changes = poll(app, "ReadoutValue1", 5 * beat_seconds(app) + 0.4)
    texts = [t for _, t in changes]
    ev.note("BEAT: %s; playback now %s" % (changes, state(app)))
    want = ["1.1", "1.2", "1.3", "1.4", "2.1"]
    shown = [t for t in texts if t != "-"][:5]
    ev.equal(shown, want, "BEAT shows “1.1”, “1.2”, “1.3”, “1.4”, then “2.1”")
    beats = [c for c in changes if c[1] in want]
    gaps = spacing(beats)
    b = beat_seconds(app)
    ev.expect(len(gaps) == 4 and all(abs(g - b) < 0.12 for g in gaps), "one a beat", "%s s apart (a beat is %.3f s)" % (gaps, b))


@check("global-77")
def global_77(app, midi, ev):
    out_monitor(app)
    frames_to_play(app, ev)
    app.page("Play")
    app.key("space")
    app.wait(seconds=2 * beat_seconds(app))
    before = state(app), readout(app, "BEAT")
    app.key("space")
    app.wait(frames=5)
    ev.note("before the second Space: %s, BEAT %s; after: %s" % (before[0], before[1], state(app)))
    ev.equal(readout(app, "BEAT"), "-", "BEAT shows “-”")


def record_now(app):
    """Out the monitor, In the sender, Record › Recording › Trigger › Now."""
    out_monitor(app)
    choose_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Now")


@check("global-78")
def global_78(app, midi, ev):
    record_now(app)
    app.click(name="RecordTransport")
    changes = poll(app, "ReadoutValue1", 4 * beat_seconds(app) + 0.3)
    ev.note("BEAT: %s" % changes)
    shown = [t for _, t in changes if t != "-"]
    ev.expect(shown[:4] == ["1", "2", "3", "4"], "BEAT shows “1”, then “2”, “3”, …", [t for _, t in changes])
    beats = [c for c in changes if c[1] in ("1", "2", "3", "4")]
    gaps = spacing(beats)
    ev.expect(gaps and all(abs(g - beat_seconds(app)) < 0.12 for g in gaps), "one a beat",
              "%s s apart (a beat is %.3f s)" % (gaps, beat_seconds(app)))


@check("global-79")
def global_79(app, midi, ev):
    out_monitor(app)
    choose_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Start")
    app.seg("CountInSeg", "1 bar")
    app.click(name="RecordTransport")
    app.wait(frames=3)
    app.click(name="PlayPause")
    changes = poll(app, "ReadoutValue1", 6 * beat_seconds(app) + 0.3)
    ev.note("BEAT: %s" % changes)
    texts = [t for _, t in changes if t != "-"]
    ev.expect(texts[:5] == ["In 4", "In 3", "In 2", "In 1", "1"],
              "BEAT shows “In 4”, “In 3”, “In 2”, “In 1”, one a beat, then “1” as recording starts", [t for _, t in changes])
    steps = [c for c in changes if c[1] in ("In 4", "In 3", "In 2", "In 1", "1")]
    gaps = spacing(steps)
    ev.expect(len(gaps) == 4 and all(abs(g - beat_seconds(app)) < 0.12 for g in gaps), "(one a beat)",
              "%s s apart (a beat is %.3f s)" % (gaps, beat_seconds(app)))


@check("global-80")
def global_80(app, midi, ev):
    record_now(app)
    app.click(name="RecordTransport")
    app.wait(seconds=3 * beat_seconds(app))
    ev.note("BEAT before the second click: %s" % readout(app, "BEAT"))
    app.click(name="RecordTransport")
    app.wait(frames=5)
    ev.equal(readout(app, "BEAT"), "-", "BEAT shows “-”")


def latched_shift(app, direction=True):
    """Column 1, row 1; Transform; Shift; Rate 4; Latch On; (Right ►)."""
    app.click_cell(1, 1)
    app.page("Transform")
    app.seg("TransformTypeSeg", "Shift")
    app.seg("RateSeg", "4")
    app.seg("LatchSeg", "On")
    if direction:
        app.click(name="DirRight")


@check("global-81")
def global_81(app, midi, ev):
    latched_shift(app)
    first = app.text("ReadoutValue2")
    ev.equal((app.text("ReadoutLabel2"), first), ("NEXT IN", "4 beats"), "NEXT IN shows “4 beats” at once")


@check("global-82")
def global_82(app, midi, ev):
    latched_shift(app)
    changes = poll(app, "ReadoutValue2", 5 * beat_seconds(app) + 0.3)
    ev.note("NEXT IN: %s; Blue at column %s" % (changes, blue_column(app)))
    texts = [t for _, t in changes]
    if texts[:1] == ["4 beats"]:
        texts = texts[1:]
    ev.expect(texts[:4] == ["3 beats", "2 beats", "1 beat", "4 beats"],
              "It shows “3 beats”, “2 beats”, “1 beat”, then “4 beats” again", [t for _, t in changes])
    ev.equal(blue_column(app), 2, "as the emitter moves to column 2")


@check("global-83")
def global_83(app, midi, ev):
    app.page("Transform")
    app.seg("LatchSeg", "On")
    app.wait(seconds=1.0)
    ev.equal(readout(app, "NEXT IN"), "-", "NEXT IN shows “-”")


@check("global-84")
def global_84(app, midi, ev):
    out_monitor(app)
    latched_shift(app)
    ev.note("NEXT IN before Space: %s" % readout(app, "NEXT IN"))
    r = app.key("space", watch=["ReadoutValue2"], watchFrames=10)
    playing = state(app)
    shown = readout(app, "NEXT IN")
    ev.note("NEXT IN while the key went down and 10 frames after: %s; playback %s" % (r["watched"]["ReadoutValue2"], playing))
    ev.expect(shown == "-" and r["watched"]["ReadoutValue2"][-1:] == ["-"], "NEXT IN shows “-”",
              "%s (playback %s)" % (shown, playing))


def drag_sound_slider(app, index, value, frames=20):
    """Drags a shown Sound slider's knob to the place of a value."""
    d = app.one(name="unity-dragger", within={"name": "Sound%d" % index})["rect"]
    c = app.one(name="unity-drag-container", within={"name": "Sound%d" % index})["rect"]
    x0, y = d[0] + d[2] / 2, d[1] + d[3] / 2
    x1 = c[0] + d[2] / 2 + value / 127.0 * (c[2] - d[2])
    app.drag({"x": x0, "y": y}, {"x": x1, "y": y}, frames=frames, holdFrames=2)
    app.wait(seconds=0.3)


FILTER_CUTOFF, DAMPER = 64, 82


@check("global-85")
def global_85(app, midi, ev):
    app.page("Sound")
    app.seg("SoundSectionSeg", "Effects")
    drag_sound_slider(app, FILTER_CUTOFF, 64)
    value = app.one(type="SliderInt", within={"name": "Sound%d" % FILTER_CUTOFF}).get("value")
    ev.note("the slider's value: %s" % value)
    ev.equal(readout(app, "SET"), "1 / 101", "SET shows “1 / 101”")
    ev.equal(app.last(), ("Filter cutoff", "64"), "LAST shows “Filter cutoff” and, under it, “64”")


@check("global-86")
def global_86(app, midi, ev):
    app.page("Sound")
    app.seg("SoundSectionSeg", "Effects")
    app.click(text="On", within={"name": "Sound%d" % DAMPER})
    app.wait(frames=3)
    ev.equal(app.last(), ("Damper", "On"), "LAST shows “Damper” and, under it, “On”")


@check("global-87")
def global_87(app, midi, ev):
    app.click(name="CanvasUp")
    app.wait(frames=3)
    app.page("Sound")
    ev.equal(readout(app, "CANVAS"), "1", "CANVAS shows “1”")


# ---------------------------------------------------------------------------------------------------------------------
# mac-global-status

def clock_status_check(steps, want, what, page_after=None):
    def fn(app, midi, ev):
        steps(app, midi)
        if page_after:
            app.page(page_after)
        app.wait(frames=3)
        ev.equal(status(app, "ClockStatus"), want, what)
        ev.note("status line: %s" % status_line(app))
    return fn


check("global-88")(clock_status_check(lambda app, midi: None, "Internal clock", "The status line says “Internal clock”"))


def send_mode(app, midi, to=None):
    app.page("Play")
    app.seg("ClockModeSeg", "Send")
    if to:
        app.choose("ClockToMenu", to)


check("global-89")(clock_status_check(lambda app, midi: send_mode(app, midi), "Sending clock",
                                      "The status line says “Sending clock”", page_after="Compose"))
check("global-90")(clock_status_check(lambda app, midi: send_mode(app, midi, "None"), "Clock to: none",
                                      "The status line says “Clock to: none”", page_after="Compose"))


@check("global-91")
def global_91(app, midi, ev):
    send_mode(app, midi, "None")
    app.wait(frames=3)
    ev.equal(status(app, "ClockStatus"), "Clock to: none", "The status line says “Clock to: none”, as on the other pages")
    warning = app.find(name="ClockToWarning")
    ev.expect(bool(warning) and warning[0].get("text"), "(the Clock section says it goes nowhere)",
              warning[0].get("text") if warning else "no warning shown")


def receive_mode(app):
    choose_in(app)
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.wait(frames=3)


@check("global-92")
def global_92(app, midi, ev):
    receive_mode(app)
    app.wait(seconds=0.8)
    ev.equal(status(app, "ClockStatus"), "No clock", "The status line says “No clock”")


def wait_status(app, part, want, timeout):
    start = time.time()
    seen = []
    while time.time() - start < timeout:
        text = status(app, part)
        if not seen or seen[-1][1] != text:
            seen.append((round(time.time() - start, 2), text))
        if text == want:
            return True, seen
        app.wait(frames=1)
    return False, seen


@check("global-93")
def global_93(app, midi, ev):
    receive_mode(app)
    midi.clock(SENDER, bpm=120, beats=4)
    ok, seen = wait_status(app, "ClockStatus", "External clock", 1.0)
    midi.cancel()
    ev.expect(ok, "Within a second the status line says “External clock”", seen)


@check("global-94")
def global_94(app, midi, ev):
    receive_mode(app)
    midi.clock(SENDER, bpm=120, beats=4)
    ok, seen = wait_status(app, "ClockStatus", "External clock", 1.5)
    ev.note("while the clock ran: %s" % seen)
    time.sleep(max(0.0, 2.05 - 1.5 if not ok else 2.05 - seen[-1][0]))
    app.wait(seconds=0.2)   # the clock's two seconds are over
    ok, seen = wait_status(app, "ClockStatus", "No clock", 1.0)
    ev.expect(ok, "Within a second the status line says “No clock”", seen)


def sound_status_check(steps, want, what, absent=False):
    def fn(app, midi, ev):
        out_monitor(app)
        steps(app)
        app.wait(frames=3)
        shown = status(app, "SoundStatus")
        if absent:
            line = status_line(app)
            ev.expect("Canvas" not in line and "Hold" not in line, what, "status line: %r" % line)
        else:
            ev.equal(shown, want, what)
    return fn


def canvas_up(app):
    app.click(name="CanvasUp")
    app.wait(frames=3)


def hold(app):
    app.click(name="Hold")
    app.wait(frames=3)


check("global-95")(sound_status_check(canvas_up, "Canvas 1", "The status line says “Canvas 1”"))
check("global-96")(sound_status_check(hold, "Hold", "The status line says “Hold”"))
check("global-97")(sound_status_check(lambda app: (canvas_up(app), hold(app)), "Canvas 1 · Hold",
                                      "The status line says “Canvas 1 · Hold”"))
check("global-98")(sound_status_check(lambda app: (canvas_up(app), app.click(name="CanvasDown"), app.wait(frames=3),
                                                   hold(app), hold(app)), None,
                                      "Neither “Canvas” nor “Hold” is on the status line", absent=True))


def armed_with(trigger, want, what, mode=None, out=False):
    def fn(app, midi, ev):
        if out:
            out_monitor(app)
        choose_in(app)
        app.page("Record")
        if mode:
            app.seg("RecordModeSeg", mode)
        if trigger:
            app.seg("RecordTriggerSeg", trigger)
        else:
            ev.note("Trigger: %s" % app.seg_value("RecordTriggerSeg"))
        app.click(name="RecordTransport")
        app.wait(frames=5)
        ev.equal(status(app, "RecordStatus"), want, what)
    return fn


check("global-99")(armed_with(None, "Armed: Either", "The status line says “Armed: Either”"))
check("global-100")(armed_with("Start", "Armed: Start", "The status line says “Armed: Start”"))
check("global-101")(armed_with("Touch", "Armed: Touch", "The status line says “Armed: Touch”"))
check("global-102")(armed_with("Now", "Rec Replace", "The status line says “Rec Replace”", out=True))
check("global-103")(armed_with("Now", "Rec Overdub", "The status line says “Rec Overdub”", mode="Overdub", out=True))


@check("global-104")
def global_104(app, midi, ev):
    out_monitor(app)
    choose_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Start")
    app.seg("CountInSeg", "1 bar")
    app.click(name="RecordTransport")
    app.wait(frames=3)
    app.click(name="PlayPause")
    beat = beat_seconds(app)
    start = time.time()
    seen = []
    while time.time() - start < 5 * beat + 0.3:
        record, beat_text = status(app, "RecordStatus"), app.text("ReadoutValue1")
        if not seen or seen[-1][1:] != (record, beat_text):
            seen.append((round(time.time() - start, 2), record, beat_text))
        app.wait(frames=1)
    during = [r for t, r, b in seen if b.startswith("In ")]
    ev.note("record status / BEAT: %s" % seen)
    count_in = [t for t, r, b in seen if b.startswith("In ")]
    ev.expect(during and all(r == "Count-in" for r in during) and (count_in[-1] - count_in[0]) > 2.5 * beat,
              "During the four count-in beats the status line says “Count-in”",
              "status while BEAT showed In 4 … In 1: %s" % sorted(set(during)))


@check("global-105")
def global_105(app, midi, ev):
    app.page("Transform")
    app.seg("RecResultsSeg", "On")
    app.wait(frames=3)
    ev.equal(status(app, "RecordStatus"), "Rec transforms", "The status line says “Rec transforms”")


@check("global-106")
def global_106(app, midi, ev):
    choose_in(app)
    app.page("Record")
    app.click(name="RecordTransport")
    app.wait(frames=3)
    ev.equal(status(app, "RecordStatus"), "Armed: Either", "(“Armed: Either”)")
    app.click(name="RecordTransport")
    app.wait(frames=3)
    line = status_line(app)
    ev.expect(not any(w in line for w in ("Armed", "Rec ", "Count-in")) and status(app, "RecordStatus") == "",
              "Nothing about recording is left on the status line", "status line: %r" % line)


HINTS = {
    "Compose": "Draw, then New or Duplicate for the next frame",
    "Play": "Space plays from the current frame",
    "Transform empty": "Draw some emitters first, then transform them",
    "Transform": "Pick a transform, then press a direction",
    "Record no In": "Choose the Tempera as In to record",
    "Record": "Press Record, then Play or touch the Tempera",
    "Sound": "Changed values sent in real time",
    "Setup": "Set these once to match your Tempera",
}


def hint_check(steps, hint):
    def fn(app, midi, ev):
        steps(app)
        app.wait(frames=3)
        ev.equal(app.status(), HINTS[hint], "The message line (right of the status line) says “%s”" % HINTS[hint])
        m, c = app.one(name="Message")["rect"], app.one(name="ClockStatus")["rect"]
        ev.expect(m[0] > c[0], "(right of the status line)", "message at x %.1f, status line at x %.1f" % (m[0], c[0]))
    return fn


check("global-107")(hint_check(lambda app: (app.page("Play"), app.page("Compose")), "Compose"))
check("global-108")(hint_check(lambda app: app.page("Play"), "Play"))
check("global-109")(hint_check(lambda app: app.page("Transform"), "Transform empty"))
check("global-110")(hint_check(lambda app: (app.click_cell(1, 1), app.page("Transform")), "Transform"))
check("global-111")(hint_check(lambda app: app.page("Record"), "Record no In"))
check("global-112")(hint_check(lambda app: (choose_in(app), app.page("Record")), "Record"))
check("global-113")(hint_check(lambda app: app.page("Sound"), "Sound"))
check("global-114")(hint_check(lambda app: app.page("Setup"), "Setup"))


@check("global-115")
def global_115(app, midi, ev):
    app.page("Play")
    open_log(app)
    rows = app.find(cls="log-entry")
    entries = []
    for r in rows[-2:]:
        parts = app.find(type="Label", within={"cls": "log-entry", "index": rows.index(r)})
        entries.append(tuple(p.get("text") for p in parts))
    texts = [e[-1] for e in entries]
    times = [e[0] for e in entries]
    ev.equal(texts, [HINTS["Play"], HINTS["Setup"]],
             "The log's last two entries are “Space plays from the current frame” and “Set these once to match your Tempera”")
    ev.expect(all(re.match(r"^\d\d:\d\d:\d\d$", t or "") for t in times), "with their times", entries)


def beat_light(app, seconds):
    """The beat light's flashes over some seconds: [(when, "accent" | "beat")], from its classes, polled each frame."""
    start = time.time()
    flashes, last = [], None
    while time.time() - start < seconds:
        cls = app.one(name="BeatLight")["cls"].split()
        now = "accent" if "beat-light--accent" in cls else "beat" if "beat-light--beat" in cls else None
        if now and now != last:
            flashes.append((round(time.time() - start, 3), now))
        last = now
        app.wait(frames=1)
    return flashes


@check("global-116")
def global_116(app, midi, ev):
    out_monitor(app)
    frames_to_play(app, ev)
    app.key("space")
    beat = beat_seconds(app)
    # The flash lasts 0.12 s and the first comes at the press, before polling can start, so each beat is told by the
    # metronome's LastBeat / LastBeatTime (what raises the flash), and the light's classes are sampled alongside.
    start, beats, classes, last = time.time(), [], set(), None
    while time.time() - start < 8 * beat + 0.2:
        n, at, n2 = (app.get("MetronomeManager:LastBeat"), app.get("MetronomeManager:LastBeatTime"),
                     app.get("MetronomeManager:LastBeat"))    # a pair read across a beat is read again
        if n == n2 and n is not None and int(n) >= 0 and at != last:
            beats.append((float(at), int(n)))
            last = at
        classes.update(c for c in app.one(name="BeatLight")["cls"].split() if c.startswith("beat-light--"))
        app.wait(frames=1)
    ev.note("beats (time, number): %s; light classes seen %s; playback now %s" % (beats, sorted(classes), state(app)))
    gaps = [round(b[0] - a[0], 3) for a, b in zip(beats, beats[1:])]
    ev.expect(len(beats) >= 8 and [n for _, n in beats[:8]] == list(range(8)) and all(abs(g - beat) < 0.1 for g in gaps[:7])
              and "beat-light--beat" in classes,
              "It flashes briefly on every beat", "%d flashes, %s s apart (a beat is %.3f s)" % (len(beats), gaps, beat))
    kinds = ["accent" if n % 4 == 0 else "beat" for _, n in beats[:8]]
    ev.expect(kinds == ["accent", "beat", "beat", "beat", "accent", "beat", "beat", "beat"],
              "white on beats 1 and 5, light blue on the others", "%s; classes seen %s" % (kinds, sorted(classes)))


@check("global-117")
def global_117(app, midi, ev):
    flashes = beat_light(app, 3.0)
    ev.expect(not flashes and app.one(name="BeatLight")["bg"].lower() == "#1e2a30ff", "It stays dark",
              "flashes %s; colour %s" % (flashes, app.one(name="BeatLight")["bg"]))


@check("global-118")
def global_118(app, midi, ev):
    choose_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Start")
    app.click(name="RecordTransport")
    app.wait(frames=3)
    beat = beat_seconds(app)
    flashes = beat_light(app, 4 * beat + 0.2)
    ev.note("flashes: %s; playback %s; record status %r" % (flashes, state(app), status(app, "RecordStatus")))
    gaps = spacing(flashes)
    ev.expect(len(flashes) >= 4 and all(abs(g - beat) < 0.1 for g in gaps[:3]) and state(app) != "Playing",
              "It flashes on each beat, though nothing plays", "%d flashes, %s s apart (a beat is %.3f s)" % (len(flashes), gaps, beat))


def message_over(app, seconds):
    """The message line's text and opacity over some seconds: [(when, text, opacity)] at each change."""
    start = time.time()
    out = []
    while time.time() - start < seconds:
        e = app.one(name="Message")
        now = (e.get("text", ""), round(e["opacity"], 2))
        if not out or out[-1][1:] != now:
            out.append((round(time.time() - start, 2),) + now)
        app.wait(frames=1)
    return out


ERASE_ON, ERASE_OFF = "Tool: Erase", "Tool: Draw"


@check("global-119")
def global_119(app, midi, ev):
    app.page("Play")
    app.page("Compose")
    app.seg("ToolSeg", "Erase")
    seen = message_over(app, 5.0)
    shown = [s for s in seen if s[1] == ERASE_ON]
    full = [s for s in shown if s[2] == 1.0]
    fading = [s for s in shown if s[2] < 1.0]
    after = [s for s in seen if s[1] == HINTS["Compose"]]
    ev.note("message line (seconds, text, opacity), first 6 and last 3: %s … %s" % (seen[:6], seen[-3:]))
    ev.expect(full and fading and 3.8 <= fading[0][0] <= 4.3, "It says “Tool: Erase” for four seconds",
              "full strength from %s s, fading from %s s" % (full[0][0] if full else None, fading[0][0] if fading else None))
    ev.expect(fading and after and 0.35 <= after[0][0] - fading[0][0] <= 0.7, "fades out over half a second",
              "fading from %s s, the hint back at %s s" % (fading[0][0] if fading else None, after[0][0] if after else None))
    ev.expect(after and after[-1][2] == 1.0 and seen[-1][1] == HINTS["Compose"],
              "then says “Draw, then New or Duplicate for the next frame” again at full strength", seen[-1])


@check("global-120")
def global_120(app, midi, ev):
    app.seg("ToolSeg", "Erase")
    app.wait(seconds=3.0)
    app.seg("ToolSeg", "Draw")
    app.wait(seconds=3.0)
    e = app.one(name="Message")
    ev.expect(e.get("text") == ERASE_OFF and e["opacity"] == 1.0, "It still says “Tool: Draw”, at full strength",
              (e.get("text"), e["opacity"]))


@check("global-121")
def global_121(app, midi, ev):
    app.seg("ToolSeg", "Erase")
    app.wait(seconds=1.0)
    app.click(name="TabPlay")
    seen = message_over(app, 6.0)
    ev.note("message line from the click: %s" % seen)
    ev.expect(all(s[1] == HINTS["Play"] and s[2] == 1.0 for s in seen),
              "The message line says “Space plays from the current frame”, at full strength, from the click on and after "
              "the six seconds", seen)


@check("global-122")
def global_122(app, midi, ev):
    app.seg("ToolSeg", "Erase")
    open_log(app)
    entries = log_texts(app)
    ev.expect(ERASE_ON in entries, "The log has “Tool: Erase”", entries)


@check("global-123")
def global_123(app, midi, ev):
    choose_in(app)
    app.wait(seconds=0.3)
    midi.note_on(SENDER, 60, 100, channel=1)
    seen = message_over(app, 5.0)
    want = "In: Note On C4, velocity 100, channel 1"
    # not every “In: …” is incoming MIDI: “In: TM Sender” says what was chosen, rests on the line and is in the log
    line = next((s for s in seen if s[1].startswith("In: Note")), None)
    ev.note("message line: %s" % seen)
    gone = next((s for s in seen if line and s[0] > line[0] and not s[1].startswith("In: Note")), None)
    ev.expect(line and line[1] == want, "The message line shows “%s”" % want, line)
    ev.expect(line and gone and 3.5 <= gone[0] - line[0] <= 5.0, "for about four seconds",
              "shown at %s s, gone at %s s" % (line[0] if line else None, gone[0] if gone else None))
    midi.note_off(SENDER, 60, channel=1)
    open_log(app)
    entries = log_texts(app)
    ev.expect(not any("Note O" in t for t in entries), "Setup › Log has no entry for it", entries)


# ---------------------------------------------------------------------------------------------------------------------
# mac-global-undo

def undo(app, times=1):
    for _ in range(times):
        app.click(name="Undo")
        app.wait(frames=3)


def redo(app, times=1):
    for _ in range(times):
        app.click(name="Redo")
        app.wait(frames=3)


def undo_message(app, want, timeout=1.0):
    return message_seen(app, want, timeout=timeout)


@check("global-124")
def global_124(app, midi, ev):
    app.click_cell(1, 1)
    undo(app)
    ev.equal(emitters(app), {}, "The emitter is gone")
    ev.equal(undo_message(app, "Undo: Drawing"), "Undo: Drawing", "The message line says “Undo: Drawing”")


@check("global-125")
def global_125(app, midi, ev):
    app.click_cell(1, 1)
    undo(app)
    redo(app)
    ev.equal(emitters(app), {(1, 1): "Blue"}, "The emitter is back")
    ev.equal(undo_message(app, "Redo: Drawing"), "Redo: Drawing", "The message line says “Redo: Drawing”")


@check("global-126")
def global_126(app, midi, ev):
    a, b = app.cell_point(1, 1), app.cell_point(5, 1)
    app.drag({"x": a[0], "y": a[1]}, {"x": b[0], "y": b[1]}, frames=30, holdFrames=3)
    app.wait(frames=5)
    drawn = emitters(app)
    ev.note("after the drag: %s" % sorted(drawn))
    undo(app)
    ev.expect(len(drawn) == 5 and emitters(app) == {}, "All five emitters are gone", "drawn %d, after ↩: %s" % (len(drawn), emitters(app)))
    ev.equal(enabled(app, "Undo"), False, "↩ is locked")


@check("global-127")
def global_127(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(2, 1)
    undo(app)
    ev.equal(emitters(app), {(1, 1): "Blue"}, "Only the emitter at column 2 is gone; column 1's stays")
    ev.equal(enabled(app, "Undo"), True, "↩ is still unlocked")


def send_notes(midi, notes, gap):
    for i, n in enumerate(notes):
        if i:
            time.sleep(gap)
        tempera_note(midi, n)


@check("global-128")
def global_128(app, midi, ev):
    choose_in(app)
    ev.note("Follow Tempera: %s" % app.seg_value("FollowSeg"))
    send_notes(midi, [96, 0, 1, 2], 0.5)
    app.wait(seconds=0.3)
    drawn = emitters(app)
    undo(app)
    ev.expect(drawn == {(1, 1): "Blue", (1, 2): "Blue", (1, 3): "Blue"} and emitters(app) == {},
              "All three Blue emitters (column 1, rows 1 to 3) are gone", "before ↩ %s, after %s" % (drawn, emitters(app)))
    ev.equal(undo_message(app, "Undo: Tempera edit"), "Undo: Tempera edit", "The message line says “Undo: Tempera edit”")


@check("global-129")
def global_129(app, midi, ev):
    choose_in(app)
    send_notes(midi, [96, 0], 0.05)
    time.sleep(3.0)
    tempera_note(midi, 1)
    app.wait(seconds=0.3)
    drawn = emitters(app)
    undo(app)
    ev.expect(drawn == {(1, 1): "Blue", (1, 2): "Blue"} and emitters(app) == {(1, 1): "Blue"},
              "Only the emitter at column 1, row 2 is gone; row 1's stays", "before ↩ %s, after %s" % (drawn, emitters(app)))


@check("global-130")
def global_130(app, midi, ev):
    choose_in(app)
    send_notes(midi, [96, 0], 0.05)
    time.sleep(0.5)
    app.key("shift")
    time.sleep(0.5)
    tempera_note(midi, 1)
    app.wait(seconds=0.3)
    drawn = emitters(app)
    undo(app)
    ev.expect(drawn == {(1, 1): "Blue", (1, 2): "Blue"} and emitters(app) == {(1, 1): "Blue"},
              "Only the emitter at column 1, row 2 is gone; row 1's stays", "before ↩ %s, after %s" % (drawn, emitters(app)))


def wait_column(app, column, timeout):
    until = time.time() + timeout
    while time.time() < until:
        if blue_column(app) == column:
            return True
        app.wait(frames=1)
    return False


@check("global-131")
def global_131(app, midi, ev):
    app.click_cell(1, 1)
    app.page("Transform")
    app.seg("TransformTypeSeg", "Shift")
    app.seg("RateSeg", "Beat")
    app.seg("LatchSeg", "On")
    app.click(name="DirRight")
    reached = wait_column(app, 5, 8 * beat_seconds(app))
    app.seg("LatchSeg", "Off")
    app.wait(frames=3)
    ev.note("reached column 5: %s; stopped at column %s" % (reached, blue_column(app)))
    undo(app)
    ev.equal(emitters(app), {(1, 1): "Blue"}, "The emitter is back at column 1, row 1")
    ev.equal(undo_message(app, "Undo: Transform"), "Undo: Transform", "The message line says “Undo: Transform”")


@check("global-132")
def global_132(app, midi, ev):
    choose_in(app)
    app.click_cell(1, 1)
    app.page("Transform")
    app.seg("TransformTypeSeg", "Shift")
    app.click(name="TransformGreen")
    app.wait(frames=2)
    app.seg("RateSeg", "Beat")
    app.seg("LatchSeg", "On")
    app.click(name="DirRight")
    wait_column(app, 3, 6 * beat_seconds(app))
    tempera_note(midi, 99)
    tempera_note(midi, 91)
    app.wait(frames=2)
    at_green = blue_column(app)
    reached = wait_column(app, 6, 8 * beat_seconds(app))
    app.seg("LatchSeg", "Off")
    app.wait(frames=3)
    before = emitters(app)
    undo(app)
    after = emitters(app)
    ev.note("Blue at column %s when Green came; reached 6: %s; before ↩ %s" % (at_green, reached, sorted(before.items())))
    blue = [k for k, v in after.items() if v == "Blue"]
    ev.expect(after.get((8, 8)) == "Green" and len(blue) == 1 and blue[0][0] in (3, 4) and blue[0][0] == at_green,
              "Blue is back in the column it was in when Green appeared (column 3 or 4), and Green is still at column 8, row 8",
              "after ↩: %s" % sorted(after.items()))
    ev.equal(undo_message(app, "Undo: Transform"), "Undo: Transform", "The message line says “Undo: Transform”")


@check("global-133")
def global_133(app, midi, ev):
    app.click_cell(1, 1)
    load_file(app, "Pattern.mid", frames=8)
    undo(app)
    ev.expect(readout(app, "FRAME") == "1 / 1" and emitters(app) == {(1, 1): "Blue"},
              "FRAME shows “1 / 1” and only the Blue emitter at column 1, row 1 is on the grid",
              "FRAME %s, %s" % (readout(app, "FRAME"), emitters(app)))
    ev.equal(undo_message(app, "Undo: Load"), "Undo: Load", "The message line says “Undo: Load”")


def touch_take(app, midi, extra=None):
    """In the sender, Out the monitor; Record › Trigger Touch, Length 4; ● Record; Note On 96, 0 on channel 16; waits for
    the take to end. extra(app, midi) runs while it records."""
    out_monitor(app)
    choose_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Touch")
    app.seg("RecordLengthSeg", "4")
    app.click(name="RecordTransport")
    app.wait(frames=3)
    send_notes(midi, [96, 0], 0.05)
    ok, seen = wait_status(app, "RecordStatus", "Rec Replace", 2.0)
    if extra:
        extra(app, midi)
    until = time.time() + 6 * beat_seconds(app) + 2
    while time.time() < until and status(app, "RecordStatus") == "Rec Replace":
        app.wait(frames=2)
    app.wait(frames=5)
    return ok, seen


@check("global-134")
def global_134(app, midi, ev):
    def during(app, midi):
        app.key("f2")
        app.key("f4")
        tempera_note(midi, 1)
    ok, seen = touch_take(app, midi, during)
    ev.note("record status: %s; after the take: FRAME %s, record status %r" % (seen, readout(app, "FRAME"), status(app, "RecordStatus")))
    undo(app)
    ev.expect(readout(app, "FRAME") == "1 / 1" and emitters(app) == {},
              "FRAME shows “1 / 1” and the grid is empty, as before the take", "FRAME %s, %s" % (readout(app, "FRAME"), emitters(app)))
    ev.equal(undo_message(app, "Undo: Recording"), "Undo: Recording", "The message line says “Undo: Recording”")


@check("global-135")
def global_135(app, midi, ev):
    touch_take(app, midi)
    frames_before = readout(app, "FRAME")
    shown_before = emitters(app)
    sequence_before = app.get("FrameManager:PublishedSequence")
    app.click_cell(8, 8)
    undo(app)
    ev.note("FRAME after the take %s; frame shown %s" % (frames_before, sorted(shown_before.items())))
    ev.expect(emitters(app) == shown_before and readout(app, "FRAME") == frames_before
              and app.get("FrameManager:PublishedSequence") == sequence_before,
              "Only the emitter at column 8, row 8 is gone: the take's frames are unchanged and FRAME still counts them",
              "FRAME %s, frame shown %s" % (readout(app, "FRAME"), sorted(emitters(app).items())))


@check("global-136")
def global_136(app, midi, ev):
    out_monitor(app)
    choose_in(app)
    app.click_cell(1, 1)
    ev.equal(enabled(app, "Undo"), True, "(↩ unlocks)")
    app.page("Record")
    app.seg("RecordTriggerSeg", "Now")
    app.click(name="RecordTransport")
    app.wait(frames=5)
    samples = []
    for _ in range(5):
        samples.append((status(app, "RecordStatus"),) + undo_redo(app))
        app.wait(seconds=0.2)
    ev.expect(all(s == ("Rec Replace", False, False) for s in samples),
              "↩ and ↪ are both locked while the status line says “Rec Replace”", samples)


@check("global-137")
def global_137(app, midi, ev):
    out_monitor(app)
    choose_in(app)
    app.click_cell(1, 1)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Now")
    app.click(name="RecordTransport")
    app.wait(frames=5)
    beat_before = readout(app, "BEAT")
    app.key("cmd+z")
    app.wait(seconds=0.6)
    line = app.status()
    ev.expect(status(app, "RecordStatus") == "Rec Replace" and app.get("MidiRecorder:State") == "Recording"
              and not (line or "").startswith("Undo"),
              "Nothing changes: the recording goes on …",
              "record status %r, recorder %s, BEAT %s → %s, message line %r"
              % (status(app, "RecordStatus"), app.get("MidiRecorder:State"), beat_before, readout(app, "BEAT"), line))
    # With Start from Clear the grid shows the take (empty) while it runs, so whether the emitter was taken back is
    # judged after it: ● Record ends the take, and one undo (the take's step) must bring back the frame with Blue on it.
    app.click(name="RecordTransport")
    app.wait(frames=10)
    undo(app)
    ev.expect(emitters(app).get((1, 1)) == "Blue", "… and the emitter isn't taken back (after the take, undoing the "
              "take brings back the frame with Blue at column 1, row 1)", "emitters %s" % emitters(app))


@check("global-138")
def global_138(app, midi, ev):
    app.click(name="New")
    app.wait(frames=2)
    app.click_cell(1, 1)
    app.click(name="FrameStart")
    app.wait(frames=3)
    undo(app)
    ev.expect(readout(app, "FRAME") == "2 / 2" and emitters(app) == {}, "FRAME shows “2 / 2”, and frame 2 is empty",
              "FRAME %s, %s" % (readout(app, "FRAME"), emitters(app)))


@check("global-139")
def global_139(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(2, 1)
    undo(app)
    app.click_cell(3, 1)
    ev.equal(enabled(app, "Redo"), False, "↪ is locked")


@check("global-140")
def global_140(app, midi, ev):
    for i in range(101):
        app.click_cell(1, 1, button="right" if i % 2 else None)
    ev.note("after 101 presses: %s" % emitters(app))
    count = 0
    while enabled(app, "Undo") and count < 120:
        undo(app)
        count += 1
    ev.equal(count, 100, "↩ locks after 100 clicks")
    ev.equal(emitters(app), {(1, 1): "Blue"}, "Column 1, row 1 holds the Blue emitter: the first press can no longer be undone")


@check("global-141")
def global_141(app, midi, ev):
    place(app, (1, 1), (2, 1), (3, 1), (4, 1), (5, 1))
    undo(app, 5)
    count = 0
    while enabled(app, "Redo") and count < 20:
        redo(app)
        count += 1
    ev.expect(count == 5 and len(emitters(app)) == 5, "↪ locks after 5 clicks, with all five emitters back",
              "%d clicks; %s" % (count, sorted(emitters(app))))


@check("global-142")
def global_142(app, midi, ev):
    before = (emitters(app), app.readouts(), status_line(app))
    app.key("cmd+z")
    ev.equal(undo_message(app, "Nothing to undo"), "Nothing to undo", "The message line says “Nothing to undo”")
    after = (emitters(app), app.readouts(), status_line(app))
    ev.expect(before == after and not enabled(app, "Undo"), "Nothing changes and ↩ stays locked",
              "before %s; after %s; ↩ enabled %s" % (before, after, enabled(app, "Undo")))


@check("global-143")
def global_143(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(1, 1)
    undo(app)
    ev.expect(emitters(app) == {} and not enabled(app, "Undo"),
              "The emitter is gone and ↩ is locked: the second click made no step",
              "%s; ↩ enabled %s" % (emitters(app), enabled(app, "Undo")))


# ---------------------------------------------------------------------------------------------------------------------
# mac-global-tooltips

SEP = "   ·   "


def tip_text(t):
    if not t:
        return None
    return t.get("text") or ""


@check("global-144")
def global_144(app, midi, ev):
    tap = app.one(name="Tap")["rect"]
    t = rest_on(app, 1.0, name="Tap")
    ev.equal(tip_text(t), "Tap the tempo" + SEP + "P", "A tooltip “Tap the tempo   ·   P” shows")
    if t:
        r = t["rect"]
        ev.expect(0 <= r[1] - (tap[1] + tap[3]) <= 10 and abs(r[0] - tap[0]) < 0.5,
                  "just under Tap, its left edge lined up with the button's",
                  "Tap %s, tooltip %s" % ([round(v, 1) for v in tap], [round(v, 1) for v in r]))


@check("global-145")
def global_145(app, midi, ev):
    t = rest_on(app, 0.3, name="Tap")
    ev.expect(t is None, "No tooltip shows yet", tip_text(t))


@check("global-146")
def global_146(app, midi, ev):
    t = rest_on(app, 1.0, name="Tap")
    ev.equal(tip_text(t), "Tap the tempo" + SEP + "P", "(its tooltip shows)")
    panel = app.one(name="PagePanel")["rect"]
    app.move(x=panel[0] + 5, y=panel[1] + 5)
    app.wait(frames=2)
    ev.expect(tooltip(app) is None, "The tooltip goes at once", tip_text(tooltip(app)))


def tip_of(prepare, element, want, what=None, extra=None):
    def fn(app, midi, ev):
        if prepare:
            prepare(app)
        t = rest_on(app, 1.0, **element)
        ev.equal(tip_text(t), want, what or "The tooltip says “%s”" % want)
        if extra:
            extra(app, ev, t)
    return fn


check("global-147")(tip_of(None, {"name": "TabPlay"}, "Play page" + SEP + "F2"))
check("global-148")(tip_of(lambda app: app.click_cell(1, 1), {"name": "Undo"}, "Undo" + SEP + "Cmd+Z"))
check("global-149")(tip_of(lambda app: (app.click_cell(1, 1), undo(app)), {"name": "Redo"}, "Redo" + SEP + "Cmd+Shift+Z"))
check("global-150")(tip_of(out_monitor, {"name": "PlayPause"}, "Play" + SEP + "Space"))
check("global-151")(tip_of(out_monitor, {"name": "Hold"}, "Hold a note on, to hear the Tempera",
                           "The tooltip says “Hold a note on, to hear the Tempera”, with no key"))


@check("global-152")
def global_152(app, midi, ev):
    app.page("Play")
    off = rest_on(app, 1.0, text="Off", within={"name": "LoopSeg"})
    app.move(x=5, y=5)
    app.wait(frames=3)
    on = rest_on(app, 1.0, text="On", within={"name": "LoopSeg"})
    ev.equal(tip_text(off), "Loop" + SEP + "N", "The tooltip says “Loop   ·   N”")
    ev.equal(tip_text(on), "Loop" + SEP + "N", "(the same on its On option)")


check("global-153")(tip_of(lambda app: app.page("Transform"), {"text": "Rotate", "within": {"name": "TransformTypeSeg"}},
                           "Rotate" + SEP + "E"))
check("global-154")(tip_of(None, {"text": "Off", "within": {"name": "ClickSeg"}}, "Click on each beat" + SEP + "Shift+P"))


@check("global-155")
def global_155(app, midi, ev):
    app.page("Setup")
    app.seg("SetupSectionSeg", "Keys")
    app.click(name="PlaybackTapKeyButton")
    app.wait(frames=3)
    app.key("9")
    app.wait(frames=5)
    ev.note("Tap's key now %r" % app.text("PlaybackTapKeyButton"))
    app.page("Compose")
    t = rest_on(app, 1.0, name="Tap")
    ev.equal(tip_text(t), "Tap the tempo" + SEP + "9", "The tooltip says “Tap the tempo   ·   9”")


def whole_inside(app, ev, t, what, right_clear=False):
    width, height = app.send("ping")["panel"]
    if not t:
        ev.expect(False, what, "no tooltip")
        return
    x, y, w, h = t["rect"]
    ok = x >= 0 and y >= 0 and x + w <= width and y + h <= height
    if right_clear:
        ok = ok and x + w < width
    ev.expect(ok, what, "tooltip %s in a window of %g × %g" % ([round(v, 1) for v in t["rect"]], width, height))


@check("global-156")
def global_156(app, midi, ev):
    out_monitor(app)
    t = rest_on(app, 1.0, name="PlayPause")
    ev.note("tooltip: %r" % tip_text(t))
    whole_inside(app, ev, t, "The whole tooltip “Play   ·   Space” shows inside the window")
    ev.shot("tooltip")


@check("global-157")
def global_157(app, midi, ev):
    t = rest_on(app, 1.0, name="FrameEnd")
    ev.note("tooltip: %r" % tip_text(t))
    whole_inside(app, ev, t, "The whole tooltip “Last frame   ·   V” shows inside the window")
    ev.shot("tooltip")


@check("global-158")
def global_158(app, midi, ev):
    out_monitor(app)
    t = rest_on(app, 1.0, name="Hold")
    ev.note("tooltip: %r" % tip_text(t))
    whole_inside(app, ev, t, "The whole tooltip shows inside the window, its right end clear of the window's edge", right_clear=True)
    ev.shot("tooltip")
