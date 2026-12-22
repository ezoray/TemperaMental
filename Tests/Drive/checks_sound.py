"""The Sound page's checks (draft Docs/test-plan/drafts/sound.json, sections mac-sound-*): its sections, one check per
slider (the CC it sends, its value, LAST), the Damper, Unset / Unset all / Send all, and the readouts. Per frame, Arm,
Hold and files are in checks_sound_frames.py, with the helpers here.

The page's sliders are built in code (SoundParameterUIManager): each parameter is a cell named Sound<index>, its index in
SoundParameterManager.Parameters (Emitters row * 4 + colour, then the 19 effects, then 8 track volumes and 10 modulator
sizes). A cell holds a SliderInt (0–127; its knob is "unity-dragger" in "unity-drag-container") and a "sound-value" label
("-" while unset, highlighted with sound-value--this when the current frame sets it); an unset cell has sound-cell--unset.
A slider is set as a user does: the knob dragged from where it sits to the place of the value.
"""

import re
import time

from common import out_monitor, message_seen
from drive import MONITOR, SENDER, now_ns
from plan import check

# ---- the page's parameters, as the plan names them ----

COLOURS = ["Blue", "Red", "Yellow", "Green"]
ROWS = ["Volume", "Length cell", "Length note", "Density", "Shape", "Shape attack", "Pan", "Tune spread", "Octave",
        "Relative X", "Relative Y", "Spray X", "Spray Y", "Tone width", "Tone centre", "FX send"]
EFFECTS = ["Filter cutoff", "Filter resonance", "Reverb size", "Reverb colour", "Reverb mix", "Delay feedback",
           "Delay time", "Delay colour", "Delay mix", "Chorus depth", "Chorus speed", "Chorus flange", "Chorus mix",
           "Attack", "Decay", "Sustain", "Release", "Mod wheel", "Damper"]
DAMPER = 64 + EFFECTS.index("Damper")
SECTIONS = {"Emitters": "SoundEmitters", "Effects": "SoundEffects", "Tracks": "SoundTracks"}


def index_of(name):
    """A parameter's cell number from its name on the page: "Blue Volume", "Filter cutoff", "Track 3 volume",
    "Modulator 10 size"."""
    for c, colour in enumerate(COLOURS):
        if name.startswith(colour + " "):
            return ROWS.index(name[len(colour) + 1:]) * 4 + c
    if name in EFFECTS:
        return 64 + EFFECTS.index(name)
    m = re.fullmatch(r"Track (\d) volume", name)
    if m:
        return 83 + int(m.group(1)) - 1
    m = re.fullmatch(r"Modulator (\d+) size", name)
    if m:
        return 91 + int(m.group(1)) - 1
    raise KeyError(name)


def section_of(index):
    return "Emitters" if index < 64 else "Effects" if index < 83 else "Tracks"


BLUE_VOLUME, RED_VOLUME = index_of("Blue Volume"), index_of("Red Volume")
FILTER_CUTOFF, TRACK1 = index_of("Filter cutoff"), index_of("Track 1 volume")


# ---- going about the page ----

def sound_page(app):
    """Press F5."""
    app.key("f5")
    app.wait(frames=3)


def show_section(app, name):
    """Click Emitters, Effects or Tracks in the section switch."""
    app.click(text=name, within={"name": "SoundSectionSeg"})
    app.wait(frames=3)


def shown_section(app):
    for name, element in SECTIONS.items():
        if "sound-section--shown" in app.one(name=element, hidden=True)["cls"].split():
            return name
    return None


def value_text(app, index):
    """What a parameter's value reads ("-", "100", "On")."""
    return app.one(cls="sound-value", within={"name": "Sound%d" % index, "hidden": True}, hidden=True).get("text", "")


def is_highlighted(app, index):
    return "sound-value--this" in app.one(cls="sound-value", within={"name": "Sound%d" % index, "hidden": True},
                                         hidden=True)["cls"].split()


def slider_value(app, index):
    return app.one(type="SliderInt", within={"name": "Sound%d" % index, "hidden": True}, hidden=True).get("value")


def knob(app, index):
    """(the knob's rect, its track's rect) of a shown slider."""
    d = app.one(name="unity-dragger", within={"name": "Sound%d" % index})["rect"]
    c = app.one(name="unity-drag-container", within={"name": "Sound%d" % index})["rect"]
    return d, c


def knob_at_left(app, index):
    d, c = knob(app, index)
    return abs(d[0] - c[0]) < 0.5


def knob_look(app, index):
    """The knob's fill and edge colours: an unset one is hollow (no fill, a grey edge)."""
    e = app.one(name="unity-dragger", within={"name": "Sound%d" % index})
    return e["bg"], e.get("border")


def place_of(c, d, value):
    """Where the pointer goes for a value: the knob's centre over the track's left + value / 127 of its travel."""
    return c[0] + d[2] / 2 + max(0.0, min(127.0, value)) / 127.0 * (c[2] - d[2])


def drag_slider(app, index, value, frames=20, settle=0.3):
    """Drags a shown slider's knob from where it sits to the place of a value (127: to the right end)."""
    d, c = knob(app, index)
    x0, y = d[0] + d[2] / 2, d[1] + d[3] / 2
    x1 = place_of(c, d, value)
    app.drag({"x": x0, "y": y}, {"x": x1, "y": y}, frames=frames, holdFrames=2)
    app.wait(seconds=settle)


def set_slider(app, name, value, frames=20):
    """Shows the parameter's section if it isn't, and drags its slider to the value."""
    index = index_of(name)
    if shown_section(app) != section_of(index):
        show_section(app, section_of(index))
    drag_slider(app, index, value, frames=frames)
    return index


def damper(app, option):
    """Clicks Off or On in the Damper's switch."""
    app.click(text=option, within={"name": "Sound%d" % DAMPER})
    app.wait(frames=3)


def damper_lit(app):
    """The Damper's lit option, or None."""
    for e in app.find(cls="seg-opt", within={"name": "Sound%d" % DAMPER, "hidden": True}, hidden=True):
        if "seg-opt--on" in e["cls"].split():
            return e.get("text")
    return None


def per_frame(app, option):
    """Per frame › Off / On (the page's top right)."""
    app.seg("PerFrameSeg", option)
    app.wait(frames=2)


def readout(app, label):
    return app.readouts().get(label)


def frame_shown(app):
    """(current frame, frame count) from the FRAME readout, the first on every page."""
    a, b = app.text("ReadoutValue0").split("/")
    return int(a), int(b)


def goto_frame(app, n, timeout=3.0):
    """Go to frame n with the frame bar under the grid: Start, End, or Next / Prev."""
    current, count = frame_shown(app)
    if n == current:
        return
    if n == 1:
        app.click(name="FrameStart")
    elif n == count:
        app.click(name="FrameEnd")
    else:
        for _ in range(abs(n - current)):
            app.click(name="FrameNext" if n > current else "FramePrev")
    until = time.time() + timeout
    while frame_shown(app)[0] != n and time.time() < until:
        app.wait(frames=1)
    app.wait(frames=2)


def new_frames(app, count):
    """Compose › Frames › New, count times."""
    if app.current_page() != "Compose":
        app.page("Compose")
    for _ in range(count):
        app.click(name="New")
        app.wait(frames=2)


def help_text(app):
    """The shown section's help line."""
    return app.one(name="SoundHelp").get("text", "")


def history(app):
    """Everything the message line has said (Setup › Log's list), oldest first."""
    return [e["Text"] for e in app.get("LogMan:History")]


def tooltip_after_rest(app, **element):
    """Rests the pointer on an element for a second; the tooltip shown then."""
    app.move(**element)
    app.wait(seconds=1.0)
    return [e.get("text") for e in app.find(cls="tooltip--shown")]


# ---- what arrives ----

def cc_text(cc, value, channel=1):
    return "CC %d = %d ch%d" % (cc, value, channel)


def short(texts, limit=12):
    """A list of messages for a result, cut in the middle if long."""
    if len(texts) <= limit:
        return repr(texts)
    return "%d messages: %r … %r" % (len(texts), texts[:4], texts[-4:])


def wait_quiet(midi, mark, quiet=0.3, timeout=3.0):
    """Waits until nothing has arrived for a while; the messages since mark."""
    until = time.time() + timeout
    last = -1
    still_since = time.time()
    while time.time() < until:
        n = len(midi.since(mark))
        if n != last:
            last, still_since = n, time.time()
        elif time.time() - still_since >= quiet:
            break
        time.sleep(0.02)
    return midi.texts(mark)


def expect_drag_ccs(ev, got, cc, value, channel=1):
    """CC n messages arrive on the channel, the last one CC n = value; no other CC arrives."""
    ok = bool(got) and all(re.fullmatch(r"CC %d = \d+ ch%d" % (cc, channel), t) for t in got) and \
        got[-1] == cc_text(cc, value, channel)
    ev.expect(ok, "CC %d messages arrive on channel %d, the last one CC %d = %d; no other CC arrives"
              % (cc, channel, cc, value), short(got))


# ---- Sound page: sections and layout ----

@check("sound-1")
def sound_1(app, midi, ev):
    sound_page(app)
    ev.equal(app.current_page(), "Sound", "(F5 opens the Sound page)")
    ev.equal(shown_section(app), "Emitters", "The Sound page shows the Emitters section")
    heads = sorted((e["rect"][0], e["name"]) for e in app.find(cls="emitter", within={"name": "SoundEmitters"}))
    rows = [e for e in app.find(cls="sound-name", within={"name": "SoundEmitters"}) if e.get("text")]
    names = [e.get("text") for e in rows]
    sliders = app.find(type="SliderInt", within={"name": "SoundEmitters"})
    top_of_rows = min(e["rect"][1] for e in rows)
    ev.expect(len(heads) == 4 and len(names) == 16 and len(sliders) == 64 and
              all(e["rect"][1] < top_of_rows for e in app.find(cls="emitter", within={"name": "SoundEmitters"})),
              "the four colour circles over 16 rows of sliders",
              "%d circles (%s), %d rows, %d sliders" % (len(heads), ", ".join(n for _, n in heads), len(names), len(sliders)))
    seg = app.one(name="SoundSectionSeg")
    page = app.one(name="PageSound")
    ev.equal(app.seg_value("SoundSectionSeg"), "Emitters", "The section switch has Emitters lit")
    ev.expect(abs(seg["rect"][0] - page["rect"][0]) < 1 and abs(seg["rect"][1] - page["rect"][1]) < 1,
              "the section switch is at the top left (of the page)", "switch at %r, page at %r" % (seg["rect"][:2], page["rect"][:2]))
    ev.equal(message_seen(app, "Values are sent as you move them"), "Values are sent as you move them",
             "The message line says “Values are sent as you move them”")


def sound_name_columns(app, section):
    """The parameter names of a section, by column (left to right), each top to bottom."""
    names = [e for e in app.find(cls="sound-name", within={"name": SECTIONS[section]}) if e.get("text")]
    xs = sorted(set(round(e["rect"][0]) for e in names))
    return [[e.get("text") for e in sorted((e for e in names if round(e["rect"][0]) == x), key=lambda e: e["rect"][1])]
            for x in xs]


@check("sound-2")
def sound_2(app, midi, ev):
    sound_page(app)
    show_section(app, "Effects")
    ev.equal(shown_section(app), "Effects", "The Effects section shows")
    columns = sound_name_columns(app, "Effects")
    sliders = app.find(type="SliderInt", within={"name": "SoundEffects"})
    flat = [n for col in columns for n in col]
    ev.expect(len(columns) == 2 and flat[:1] == ["Filter cutoff"] and flat[-1:] == ["Damper"] and len(sliders) == 18,
              "two columns of sliders, Filter cutoff first, Damper last",
              "%d columns: %r; %d sliders" % (len(columns), columns, len(sliders)))
    ev.equal(app.seg_value("SoundSectionSeg"), "Effects", "Effects is lit in the switch")


@check("sound-3")
def sound_3(app, midi, ev):
    sound_page(app)
    show_section(app, "Tracks")
    ev.equal(shown_section(app), "Tracks", "The Tracks section shows")
    caps = [e.get("text") for e in app.find(cls="cap", within={"name": "SoundTracks"})]
    columns = sound_name_columns(app, "Tracks")
    arms = [e.get("text") for e in app.find(cls="arm", within={"name": "SoundTracks"})]
    want_tracks = ["Track %d volume" % n for n in range(1, 9)]
    want_mods = ["Modulator %d size" % n for n in range(1, 11)]
    ev.expect(caps[:2] == ["TRACKS", "MODULATORS"] and columns == [want_tracks, want_mods] and arms == ["Arm"] * 8,
              "TRACKS (Track 1 volume to Track 8 volume, each with Arm) and MODULATORS (Modulator 1 size to Modulator 10 size)",
              "captions %r; columns %r; %d Arm buttons" % (caps, columns, len(arms)))
    hold_cap = app.one(text="HOLD", within={"name": "SoundTracks"})
    lowest = max(e["rect"][1] for e in app.find(cls="sound-name", within={"name": "SoundTracks"}))
    ev.expect(hold_cap["rect"][1] > lowest and app.exists(name="HoldNoteValue", within={"name": "SoundTracks"})
              and app.exists(name="VelocityValue", within={"name": "SoundTracks"}),
              "HOLD under them", "HOLD at y %.0f, the last row at y %.0f" % (hold_cap["rect"][1], lowest))
    ev.equal(app.seg_value("SoundSectionSeg"), "Tracks", "Tracks is lit in the switch")


@check("sound-4")
def sound_4(app, midi, ev):
    sound_page(app)
    ev.equal(shown_section(app), "Emitters", "(step 2: Emitters shows)")
    sound_page(app)
    ev.equal(shown_section(app), "Effects", "The Effects section shows")
    ev.equal(app.seg_value("SoundSectionSeg"), "Effects", "Effects is lit in the switch")


@check("sound-5")
def sound_5(app, midi, ev):
    sound_page(app)
    show_section(app, "Tracks")
    sound_page(app)
    ev.equal(shown_section(app), "Emitters", "The Emitters section shows")
    ev.equal(app.seg_value("SoundSectionSeg"), "Emitters", "Emitters is lit in the switch")


@check("sound-6")
def sound_6(app, midi, ev):
    app.click(name="TabSound")
    app.wait(frames=3)
    ev.equal(shown_section(app), "Emitters", "(step 2: Emitters shows)")
    app.click(name="TabSound")
    app.wait(frames=3)
    ev.equal(shown_section(app), "Effects", "The Effects section shows")


@check("sound-7")
def sound_7(app, midi, ev):
    sound_page(app)
    show_section(app, "Tracks")
    app.restart()
    ev.equal(app.current_page(), "Sound", "The app opens on the Sound page")
    ev.equal(shown_section(app), "Tracks", "with the Tracks section shown")
    ev.equal(app.seg_value("SoundSectionSeg"), "Tracks", "and Tracks lit")


def hue(hex_colour):
    """A colour's name, roughly, from #rrggbbaa."""
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    if r > 200 and g > 200 and b < 80:
        return "Yellow"
    if r > 200 and g < 80 and b < 80:
        return "Red"
    if g > 200 and r < 80 and b < 80:
        return "Green"
    if b > 200 and r < 80:
        return "Blue"
    return hex_colour


@check("sound-8")
def sound_8(app, midi, ev):
    sound_page(app)
    names = [e.get("text") for e in sorted(app.find(cls="sound-name", within={"name": "SoundEmitters"}),
                                            key=lambda e: e["rect"][1]) if e.get("text")]
    ev.equal(names, ROWS, "The rows read, top to bottom: " + ", ".join(ROWS))
    circles = sorted(app.find(cls="emitter", within={"name": "SoundEmitters"}), key=lambda e: e["rect"][0])
    ev.equal([hue(e["bg"]) for e in circles], COLOURS,
             "The columns are headed by circles in Blue, Red, Yellow, Green, left to right")
    # each circle over its column: the circle's centre within the column's sliders
    row = [app.one(name="Sound%d" % c) for c in range(4)]
    centred = [abs((e["rect"][0] + e["rect"][2] / 2) - (s["rect"][0] + s["rect"][2] / 2)) < s["rect"][2] / 2
               for e, s in zip(circles, row)]
    ev.expect(all(centred), "(each circle heads its column)", repr([round(e["rect"][0]) for e in circles]))


def unset_state(app, section):
    """For a shown section: the parameters not reading "-", and those whose knob isn't at the left end."""
    tree = app.tree(within={"name": SECTIONS[section]})
    containers, draggers, values = {}, {}, {}
    for e in tree:
        m = re.search(r"/Sound(\d+)(/|$)", e["path"] + "/")
        if not m:
            continue
        i = int(m.group(1))
        if e["name"] == "unity-drag-container":
            containers[i] = e["rect"]
        elif e["name"] == "unity-dragger":
            draggers[i] = e["rect"]
        elif "sound-value" in e["cls"].split():
            values[i] = e.get("text")
    not_dash = {i: v for i, v in values.items() if v != "-"}
    off_left = [i for i in draggers if abs(draggers[i][0] - containers[i][0]) >= 0.5]
    return len(values), not_dash, off_left


@check("sound-9")
def sound_9(app, midi, ev):
    sound_page(app)
    seen = {}
    for section in ("Emitters", "Effects", "Tracks"):
        if section != "Emitters":
            show_section(app, section)
        seen[section] = unset_state(app, section)
        if section == "Effects":
            damper_option = damper_lit(app)
    counted = sum(n for n, _, _ in seen.values())
    ev.expect(counted == 101 and all(not d and not o for _, d, o in seen.values()),
              "Every slider's value reads “-” and its knob sits at the left end",
              "; ".join("%s: %d values, not “-”: %r, knob not at the left: %r" % (s, n, d, o) for s, (n, d, o) in seen.items()))
    ev.equal(damper_option, None, "Neither Off nor On is lit for the Damper")


@check("sound-14")
def sound_14(app, midi, ev):
    sound_page(app)
    want = ("Values are sent as you move them and saved with the sequence. - means not set: the Tempera can't report "
            "its own. Right-click a slider to unset it.")
    shown = [e for e in app.find(name="SoundHelp", within={"name": "SoundEmitters"})]
    ev.equal(shown[0].get("text") if shown else None, want, "The foot of the Emitters section says “%s”" % want)
    # at the foot: below every row of the section
    if shown:
        lowest = max(e["rect"][1] + e["rect"][3] for e in app.find(cls="sound-name", within={"name": "SoundEmitters"})
                     if e.get("text"))
        ev.expect(shown[0]["rect"][1] >= lowest, "(the help is at the section's foot)",
                  "help at y %.0f, the last row ends at y %.0f" % (shown[0]["rect"][1], lowest))


@check("sound-15")
def sound_15(app, midi, ev):
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    ev.equal(value_text(app, BLUE_VOLUME), "100", "(step 2: Blue's Volume reads 100)")
    app.restart()
    if app.current_page() != "Sound":
        sound_page(app)
    show_section(app, "Emitters")
    ev.equal(value_text(app, BLUE_VOLUME), "-", "Blue's Volume reads “-” (unset)")
    ev.equal(readout(app, "SET"), "0 / 101", "The SET readout shows “0 / 101”")


@check("sound-16")
def sound_16(app, midi, ev):
    out_monitor(app)
    app.page("Setup")
    app.click(name="ChannelPlus")
    app.wait(frames=3)
    ev.equal(app.text("ChannelValue"), "2", "(step 2: MIDI channel shows 2)")
    sound_page(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    drag_slider(app, BLUE_VOLUME, 100)
    got = wait_quiet(midi, m)
    ev.expect(cc_text(40, 100, 2) in got, "CC 40 = 100 arrives on channel 2", short(got))


@check("sound-17")
def sound_17(app, midi, ev):
    sound_page(app)
    ev.equal(tooltip_after_rest(app, name="SendAll"), ["Send every set value to the Tempera"],
             "A tooltip says “Send every set value to the Tempera”, with no key")


# ---- one check per slider: the CC it sends, what it reads, LAST ----

# (draft id, the parameter, the CC the plan says, the value dragged to, LAST)
SLIDERS = [
    ("sound-18", "Blue Volume", 40, 100, "Blue vol 100"),
    ("sound-19", "Blue Length cell", 41, 127, "Blue len cell 127"),
    ("sound-20", "Blue Length note", 42, 90, "Blue len note 90"),
    ("sound-21", "Blue Density", 43, 100, "Blue dens 100"),
    ("sound-22", "Blue Shape", 44, 100, "Blue shape 100"),
    ("sound-23", "Blue Shape attack", 45, 127, "Blue attack 127"),
    ("sound-24", "Blue Pan", 46, 100, "Blue pan 100"),
    ("sound-25", "Blue Tune spread", 47, 64, "Blue spread 64"),
    ("sound-26", "Blue Octave", 48, 100, "Blue oct 100"),
    ("sound-27", "Blue Relative X", 49, 100, "Blue rel X 100"),
    ("sound-28", "Blue Relative Y", 50, 90, "Blue rel Y 90"),
    ("sound-29", "Blue Spray X", 51, 64, "Blue spray X 64"),
    ("sound-30", "Blue Spray Y", 52, 100, "Blue spray Y 100"),
    ("sound-31", "Blue Tone width", 53, 127, "Blue tone W 127"),
    ("sound-32", "Blue Tone centre", 54, 90, "Blue tone C 90"),
    ("sound-33", "Blue FX send", 55, 100, "Blue send 100"),
    ("sound-34", "Red Volume", 56, 100, "Red vol 100"),
    ("sound-35", "Red Length cell", 57, 90, "Red len cell 90"),
    ("sound-36", "Red Length note", 58, 64, "Red len note 64"),
    ("sound-37", "Red Density", 59, 100, "Red dens 100"),
    ("sound-38", "Red Shape", 60, 127, "Red shape 127"),
    ("sound-39", "Red Shape attack", 61, 90, "Red attack 90"),
    ("sound-40", "Red Pan", 62, 100, "Red pan 100"),
    ("sound-41", "Red Tune spread", 63, 100, "Red spread 100"),
    ("sound-42", "Red Octave", 65, 127, "Red oct 127"),
    ("sound-43", "Red Relative X", 67, 100, "Red rel X 100"),
    ("sound-44", "Red Relative Y", 68, 64, "Red rel Y 64"),
    ("sound-45", "Red Spray X", 69, 100, "Red spray X 100"),
    ("sound-46", "Red Spray Y", 70, 100, "Red spray Y 100"),
    ("sound-47", "Red Tone width", 72, 90, "Red tone W 90"),
    ("sound-48", "Red Tone centre", 73, 64, "Red tone C 64"),
    ("sound-49", "Red FX send", 75, 100, "Red send 100"),
    ("sound-50", "Yellow Volume", 76, 100, "Yellow vol 100"),
    ("sound-51", "Yellow Length cell", 77, 64, "Yellow len cell 64"),
    ("sound-52", "Yellow Length note", 78, 100, "Yellow len note 100"),
    ("sound-53", "Yellow Density", 79, 100, "Yellow dens 100"),
    ("sound-54", "Yellow Shape", 80, 90, "Yellow shape 90"),
    ("sound-55", "Yellow Shape attack", 81, 64, "Yellow attack 64"),
    ("sound-56", "Yellow Pan", 82, 100, "Yellow pan 100"),
    ("sound-57", "Yellow Tune spread", 83, 127, "Yellow spread 127"),
    ("sound-58", "Yellow Octave", 84, 90, "Yellow oct 90"),
    ("sound-59", "Yellow Relative X", 85, 100, "Yellow rel X 100"),
    ("sound-60", "Yellow Relative Y", 86, 100, "Yellow rel Y 100"),
    ("sound-61", "Yellow Spray X", 87, 127, "Yellow spray X 127"),
    ("sound-62", "Yellow Spray Y", 88, 100, "Yellow spray Y 100"),
    ("sound-63", "Yellow Tone width", 89, 64, "Yellow tone W 64"),
    ("sound-64", "Yellow Tone centre", 90, 100, "Yellow tone C 100"),
    ("sound-65", "Yellow FX send", 91, 100, "Yellow send 100"),
    ("sound-66", "Green Volume", 92, 100, "Green vol 100"),
    ("sound-67", "Green Length cell", 93, 100, "Green len cell 100"),
    ("sound-68", "Green Length note", 94, 127, "Green len note 127"),
    ("sound-69", "Green Density", 95, 100, "Green dens 100"),
    ("sound-70", "Green Shape", 96, 64, "Green shape 64"),
    ("sound-71", "Green Shape attack", 97, 100, "Green attack 100"),
    ("sound-72", "Green Pan", 98, 100, "Green pan 100"),
    ("sound-73", "Green Tune spread", 99, 90, "Green spread 90"),
    ("sound-74", "Green Octave", 102, 64, "Green oct 64"),
    ("sound-75", "Green Relative X", 103, 100, "Green rel X 100"),
    ("sound-76", "Green Relative Y", 104, 127, "Green rel Y 127"),
    ("sound-77", "Green Spray X", 105, 90, "Green spray X 90"),
    ("sound-78", "Green Spray Y", 106, 100, "Green spray Y 100"),
    ("sound-79", "Green Tone width", 107, 100, "Green tone W 100"),
    ("sound-80", "Green Tone centre", 108, 127, "Green tone C 127"),
    ("sound-81", "Green FX send", 109, 100, "Green send 100"),
    ("sound-82", "Filter cutoff", 24, 100, "Cutoff 100"),
    ("sound-83", "Filter resonance", 25, 127, "Res 127"),
    ("sound-84", "Reverb size", 17, 90, "Rev size 90"),
    ("sound-85", "Reverb colour", 18, 64, "Rev col 64"),
    ("sound-86", "Reverb mix", 19, 100, "Rev mix 100"),
    ("sound-87", "Delay feedback", 20, 127, "Dly fb 127"),
    ("sound-88", "Delay time", 21, 90, "Dly time 90"),
    ("sound-89", "Delay colour", 22, 64, "Dly col 64"),
    ("sound-90", "Delay mix", 23, 100, "Dly mix 100"),
    ("sound-91", "Chorus depth", 26, 127, "Cho depth 127"),
    ("sound-92", "Chorus speed", 27, 90, "Cho speed 90"),
    ("sound-93", "Chorus flange", 28, 64, "Flange 64"),
    ("sound-94", "Chorus mix", 29, 100, "Cho mix 100"),
    ("sound-95", "Attack", 13, 127, "Attack 127"),
    ("sound-96", "Decay", 14, 90, "Decay 90"),
    ("sound-97", "Sustain", 15, 64, "Sustain 64"),
    ("sound-98", "Release", 16, 100, "Release 100"),
    ("sound-99", "Mod wheel", 1, 127, "Mod wheel 127"),
] + [("sound-%d" % (100 + t), "Track %d volume" % t, cc, v, "Trk %d vol %d" % (t, v))
     for t, cc, v in [(1, 30, 100), (2, 31, 127), (3, 33, 90), (4, 34, 64), (5, 35, 100), (6, 36, 127), (7, 37, 90),
                      (8, 39, 64)]] \
  + [("sound-%d" % (108 + m), "Modulator %d size" % m, 109 + m, v, "Mod %d %d" % (m, v))
     for m, v in [(1, 100), (2, 127), (3, 90), (4, 64), (5, 100), (6, 127), (7, 90), (8, 64), (9, 100), (10, 127)]]


def label_of(name):
    """How the plan names a slider: "Blue's Volume", "Filter cutoff"."""
    for colour in COLOURS:
        if name.startswith(colour + " "):
            return "%s's %s" % (colour, name[len(colour) + 1:])
    return name


def slider_check(app, midi, ev, name, cc, value, last):
    out_monitor(app)
    sound_page(app)
    index = index_of(name)
    if section_of(index) != "Emitters":
        show_section(app, section_of(index))
    app.wait(seconds=0.3)
    m = midi.mark()
    drag_slider(app, index, value)
    got = wait_quiet(midi, m)
    expect_drag_ccs(ev, got, cc, value)
    ev.equal(value_text(app, index), str(value), "%s reads %d" % (label_of(name), value))
    ev.equal(readout(app, "LAST"), last, "LAST shows “%s”" % last)


def _slider(name, cc, value, last):
    return lambda app, midi, ev: slider_check(app, midi, ev, name, cc, value, last)


for _draft, _name, _cc, _value, _last in SLIDERS:
    check(_draft)(_slider(_name, _cc, _value, _last))


# ---- Damper ----

@check("sound-100")
def sound_100(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    show_section(app, "Effects")
    app.wait(seconds=0.3)
    m = midi.mark()
    damper(app, "On")
    got = wait_quiet(midi, m)
    ev.equal(got, [cc_text(64, 127)], "CC 64 = 127 arrives on channel 1, and no other CC")
    on = app.one(text="On", within={"name": "Sound%d" % DAMPER})
    ev.expect(damper_lit(app) == "On" and on["tint"] == "#f0a330ff", "On is lit (amber)",
              "lit: %r, its tint %s" % (damper_lit(app), on["tint"]))
    ev.equal(value_text(app, DAMPER), "On", "the Damper's value reads “On”")
    ev.equal(readout(app, "LAST"), "Damper on", "LAST shows “Damper on”")


@check("sound-119")
def sound_119(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    show_section(app, "Effects")
    app.wait(seconds=0.3)
    m = midi.mark()
    damper(app, "Off")
    got = wait_quiet(midi, m)
    ev.expect(cc_text(64, 0) in got, "CC 64 = 0 arrives on channel 1", short(got))
    ev.equal(damper_lit(app), "Off", "Off is lit")
    ev.equal(value_text(app, DAMPER), "Off", "the Damper's value reads “Off”")
    ev.equal(readout(app, "LAST"), "Damper off", "LAST shows “Damper off”")


@check("sound-120")
def sound_120(app, midi, ev):
    sound_page(app)
    show_section(app, "Effects")
    ev.equal(damper_lit(app), None, "Neither Off nor On is lit in the Damper's switch")
    ev.equal(value_text(app, DAMPER), "-", "its value reads “-”")


@check("sound-121")
def sound_121(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    show_section(app, "Effects")
    damper(app, "On")
    wait_quiet(midi, 0)
    m = midi.mark()
    damper(app, "On")
    app.wait(seconds=1.0)
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")
    ev.equal(damper_lit(app), "On", "On stays lit")


@check("sound-122")
def sound_122(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    show_section(app, "Effects")
    damper(app, "On")
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="Sound%d" % DAMPER, button="right", watch=["Message"], watchFrames=20)
    app.wait(seconds=0.7)
    ev.expect(damper_lit(app) is None and value_text(app, DAMPER) == "-", "Neither option is lit and the value reads “-”",
              "lit: %r, value %r" % (damper_lit(app), value_text(app, DAMPER)))
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")
    ev.expect("Damper unset" in r["watched"]["Message"], "The message line says “Damper unset”", r["watched"]["Message"])


# ---- Unset, Unset all and Send all ----

@check("sound-123")
def sound_123(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="Sound%d" % BLUE_VOLUME, button="right", watch=["Message"], watchFrames=20)
    app.wait(seconds=0.7)
    fill, edge = knob_look(app, BLUE_VOLUME)
    ev.equal(value_text(app, BLUE_VOLUME), "-", "Blue's Volume reads “-”")
    ev.expect(knob_at_left(app, BLUE_VOLUME) and fill.endswith("00") and edge is not None,
              "its knob is hollow at the left end",
              "at the left: %r; fill %s, edge %s; cell classes %s" % (knob_at_left(app, BLUE_VOLUME), fill, edge,
                                                                    app.one(name="Sound%d" % BLUE_VOLUME)["cls"]))
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")
    ev.expect("Blue volume unset" in r["watched"]["Message"], "The message line says “Blue volume unset”",
              r["watched"]["Message"])


@check("sound-124")
def sound_124(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    show_section(app, "Effects")
    drag_slider(app, FILTER_CUTOFF, 80)
    ev.equal(value_text(app, FILTER_CUTOFF), "80", "(step 2: Filter cutoff reads 80)")
    r = app.click(name="Sound%d" % FILTER_CUTOFF, button="right", watch=["Message"], watchFrames=20)
    ev.equal(value_text(app, FILTER_CUTOFF), "-", "Filter cutoff reads “-”")
    ev.expect("Filter cutoff unset" in r["watched"]["Message"], "The message line says “Filter cutoff unset”",
              r["watched"]["Message"])


@check("sound-125")
def sound_125(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    app.wait(seconds=0.3)
    before, line = history(app), app.status()
    m = midi.mark()
    r = app.click(name="Sound%d" % BLUE_VOLUME, button="right", watch=["Message"], watchFrames=30)
    app.wait(seconds=0.7)
    after = history(app)
    ev.expect(value_text(app, BLUE_VOLUME) == "-" and midi.texts(m) == [] and after == before and
              r["watched"]["Message"] == [line],
              "It still reads “-”, nothing arrives at the monitor and no message appears",
              "reads %r; monitor %r; message line %r; new log entries %r" % (
                  value_text(app, BLUE_VOLUME), midi.texts(m), r["watched"]["Message"], after[len(before):]))


@check("sound-126")
def sound_126(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    ev.expect(value_text(app, BLUE_VOLUME) == "-" and knob_at_left(app, BLUE_VOLUME),
              "(step 2: Blue's Volume reads “-”, knob at the left end)", value_text(app, BLUE_VOLUME))
    app.wait(seconds=0.3)
    m = midi.mark()
    # press on the knob and let go without moving
    d, c = knob(app, BLUE_VOLUME)
    app.click(x=d[0] + d[2] / 2, y=d[1] + d[3] / 2, holdFrames=6)
    app.wait(seconds=0.5)
    first = (value_text(app, BLUE_VOLUME), midi.texts(m))
    # and the other way the step names: drag it further left
    app.drag({"x": d[0] + d[2] / 2, "y": d[1] + d[3] / 2}, {"x": d[0] - 30, "y": d[1] + d[3] / 2}, frames=10, holdFrames=2)
    app.wait(seconds=0.5)
    got = midi.texts(m)
    ev.expect(value_text(app, BLUE_VOLUME) == "0" and cc_text(40, 0) in got,
              "Blue's Volume reads 0 and CC 40 = 0 arrives on channel 1",
              "after a press on the knob: reads %r, monitor %r; after a drag further left: reads %r, monitor %r"
              % (first[0], first[1], value_text(app, BLUE_VOLUME), got))


@check("sound-127")
def sound_127(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    show_section(app, "Effects")
    drag_slider(app, FILTER_CUTOFF, 80)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="UnsetAll", watch=["Message"], watchFrames=20)
    app.wait(seconds=0.7)
    effects = unset_state(app, "Effects")
    show_section(app, "Emitters")
    emitters = unset_state(app, "Emitters")
    ev.expect(not effects[1] and not emitters[1], "Every value reads “-”, on Emitters and Effects",
              "not “-” on Emitters: %r, on Effects: %r" % (emitters[1], effects[1]))
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")
    ev.expect("Sound settings unset" in r["watched"]["Message"], "The message line says “Sound settings unset”",
              r["watched"]["Message"])
    ev.equal((readout(app, "SET"), readout(app, "LAST")), ("0 / 101", "-"), "SET shows “0 / 101” and LAST “-”")


@check("sound-128")
def sound_128(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    show_section(app, "Effects")
    drag_slider(app, FILTER_CUTOFF, 80)
    wait_quiet(midi, 0)
    m = midi.mark()
    r = app.click(name="SendAll", watch=["Message"], watchFrames=20)
    got = wait_quiet(midi, m)
    ev.equal(got, [cc_text(40, 100), cc_text(24, 80)], "CC 40 = 100 then CC 24 = 80 arrive on channel 1, and no other CC")
    ev.expect("Sent 2 sound settings" in r["watched"]["Message"], "The message line says “Sent 2 sound settings”",
              r["watched"]["Message"])


@check("sound-129")
def sound_129(app, midi, ev):
    out_monitor(app)
    sound_page(app)
    app.wait(seconds=0.3)
    m = midi.mark()
    r = app.click(name="SendAll", watch=["Message"], watchFrames=20)
    app.wait(seconds=1.0)
    ev.equal(midi.texts(m), [], "Nothing arrives at the monitor")
    ev.expect("Nothing set to send" in r["watched"]["Message"], "The message line says “Nothing set to send”",
              r["watched"]["Message"])


# ---- readouts ----

@check("sound-199")
def sound_199(app, midi, ev):
    sound_page(app)
    r = app.readouts()
    ev.equal(list(r), ["FRAME", "SET", "LAST", "CANVAS"], "The labels read FRAME, SET, LAST, CANVAS")
    ev.equal(list(r.values()), ["1 / 1", "0 / 101", "-", "-"], "Their values read “1 / 1”, “0 / 101”, “-”, “-”")


@check("sound-200")
def sound_200(app, midi, ev):
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    drag_slider(app, RED_VOLUME, 90)
    ev.equal(readout(app, "SET"), "2 / 101", "SET shows “2 / 101”")


@check("sound-201")
def sound_201(app, midi, ev):
    sound_page(app)
    drag_slider(app, BLUE_VOLUME, 100)
    drag_slider(app, RED_VOLUME, 90)
    app.click(name="Sound%d" % RED_VOLUME, button="right")
    app.wait(frames=3)
    ev.equal(readout(app, "SET"), "1 / 101", "SET shows “1 / 101”")


@check("sound-203")
def sound_203(app, midi, ev):
    new_frames(app, 2)
    sound_page(app)
    goto_frame(app, 2)
    ev.equal(readout(app, "FRAME"), "2 / 3", "FRAME shows “2 / 3”")


@check("sound-204")
def sound_204(app, midi, ev):
    app.click(name="CanvasUp")
    app.click(name="CanvasUp")
    app.wait(frames=3)
    sound_page(app)
    ev.equal(readout(app, "CANVAS"), "2", "CANVAS shows 2")
