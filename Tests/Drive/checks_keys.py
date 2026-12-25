"""The keys area (Docs/test-plan/drafts/keys.json), part 1: each action's key from another page, keys that are locked,
modifiers, held keys and focus. Setup › Keys, tooltips and the file buttons are in checks_keys_list.py; keys-1 and
keys-203 are in checks_first.py. Helpers in keys_helpers.py."""

import time

from common import colour_at, emitters, out_monitor
from drive import MONITOR
from keys_helpers import (COLOURS, Seen, press, click_seen, says, says_like, quiet, not_said, wait_until, frame_readout,
                          wait_frame, record_status, new_frames, frame_bar, sender_in, overdub_running, still_recording,
                          playing_two, still_playing, draw_colour, enabled, option, page_shown, grid_colours, sequence,
                          flash_samples, start_note, one_take, history)
from plan import check


def play_text(app):
    return app.one(name="PlayPause").get("text")


def wait_playing(app, ev, what="(step) ► Play: playback runs (Pause shows)"):
    text = wait_until(app, lambda: play_text(app), "Pause")
    ev.expect(text == "Pause", what, text)


def frames_step(app, ev, want):
    """A step's own check of the Frame readout (“Frame shows …”)."""
    shown = wait_frame(app, want, timeout=1.0)
    ev.expect(shown == want, "(step) Frame shows “%s”" % want, shown)


# =====================================================================================================================
# mac-keys-actions: each action's key, from a page other than its own
# =====================================================================================================================

@check("keys-2")
def keys_2(app, midi, ev):
    out_monitor(app)
    app.click(name="New")
    frames_step(app, ev, "2 / 2")
    start_note(app, ev, "1 / 2")
    app.seg("LoopSeg", "On")
    app.click(name="PlayPause")
    wait_playing(app, ev)
    app.page("Setup")
    seen = press(app, "space", extra=["PlayPause"])
    ev.equal(play_text(app), "► Play", "playback pauses: Pause changes back to ► Play")
    a = frame_readout(app)
    app.wait(seconds=1.2)
    b = frame_readout(app)
    ev.expect(a == b, "the Frame readout stops", "%s, then %s 1.2 s later" % (a, b))
    says(ev, seen, "Paused")


@check("keys-3")
def keys_3(app, midi, ev):
    out_monitor(app)
    app.click(name="New")
    frames_step(app, ev, "2 / 2")
    start_note(app, ev, "1 / 2")
    app.seg("LoopSeg", "On")
    app.click(name="PlayPause")
    wait_playing(app, ev)
    app.page("Transform")
    seen = press(app, "b", extra=["PlayPause"])
    ev.equal(play_text(app), "► Play", "playback stops: Pause changes back to ► Play")
    says(ev, seen, "Stopped")


@check("keys-4")
def keys_4(app, midi, ev):
    press(app, "n")
    on = option(app, "LoopSeg", "On")
    ok = app.seg_value("LoopSeg") == "On" and "seg-opt--yes" in on["cls"].split() and on.get("tint", "").startswith("#f0a330")
    ev.expect(ok, "Compose › Audition › Loop shows On, lit amber",
              "lit option %r, its tint %s" % (app.seg_value("LoopSeg"), on.get("tint")))


@check("keys-5")
def keys_5(app, midi, ev):
    says(ev, press(app, "m"), "Direction: Reverse")


@check("keys-6")
def keys_6(app, midi, ev):
    press(app, "]")
    ev.equal(app.text("BpmValue"), "129", "Compose › Tempo shows 129")


@check("keys-7")
def keys_7(app, midi, ev):
    app.page("Transform")
    press(app, "[")
    ev.equal(app.text("BpmValue"), "127", "Transform › Tempo shows 127")


def loop_box(app):
    return app.one(name="LoopRange", hidden=True).get("text")


@check("keys-8")
def keys_8(app, midi, ev):
    new_frames(app, 3)
    frames_step(app, ev, "4 / 4")
    frame_bar(app, "FramePrev", 2)
    frames_step(app, ev, "2 / 4")
    app.page("Setup")
    seen = press(app, ",")
    ev.equal(loop_box(app), "Loop 2 – 4 of 4", "the box under the grid shows “Loop 2 – 4 of 4”")
    says(ev, seen, "Loop range 2 to 4")


@check("keys-9")
def keys_9(app, midi, ev):
    new_frames(app, 3)
    frames_step(app, ev, "4 / 4")
    frame_bar(app, "FramePrev")
    frames_step(app, ev, "3 / 4")
    app.page("Sound")
    seen = press(app, ".")
    ev.equal(loop_box(app), "Loop 1 – 3 of 4", "the box under the grid shows “Loop 1 – 3 of 4”")
    says(ev, seen, "Loop range 1 to 3")


@check("keys-10")
def keys_10(app, midi, ev):
    new_frames(app, 3)
    frames_step(app, ev, "4 / 4")
    frame_bar(app, "FramePrev", 2)
    app.click(name="LoopStart")
    app.wait(frames=3)
    ev.equal(loop_box(app), "Loop 2 – 4 of 4", "(step) the box shows “Loop 2 – 4 of 4”")
    app.page("Record")
    seen = press(app, "/")
    ev.equal(loop_box(app), "Loop all frames", "the box under the grid shows “Loop all frames”")
    says(ev, seen, "Loop range: all frames")


@check("keys-11")
def keys_11(app, midi, ev):
    app.page("Setup")
    says(ev, press(app, "p"), "Tap again to set the BPM")


@check("keys-12")
def keys_12(app, midi, ev):
    app.page("Sound")
    # The driver can't wait exactly half a second between two separate commands, so both presses go in one, the first
    # held long enough that the second comes about 500 ms later; the app's own record of the taps gives the gap, and the
    # hold is corrected and the taps tried again (after the app's 2 s reset) if the gap was off by more than 8 ms.
    hold, gap, seen, tries = 417, None, None, 0
    for tries in range(1, 4):
        if tries > 1:
            app.wait(seconds=2.3)
        seen = press(app, "p", "p", holdMs=hold, frames=10)
        taps = app.get("PlaybackUIManager:taps")
        gap = taps[-1] - taps[-2] if taps and len(taps) >= 2 else None
        if gap is None or 0.492 <= gap <= 0.508:
            break
        hold += int(round((0.5 - gap) * 1000))
    tapped = [t for t in seen.logged if t.startswith("Tap: ")]
    bpm = int(tapped[-1].split()[1]) if tapped else None
    ev.expect(bpm is not None and 118 <= bpm <= 122, "the message line shows “Tap: 120 BPM” (give or take 2)",
              "%r; the presses were %s ms apart (try %d)" % (seen.logged, "%.1f" % (gap * 1000) if gap else "?", tries))
    if gap:
        ev.expect(bpm == int(round(60 / gap)), "(added) the BPM is 60 over the time between the taps",
                  "%s BPM for %.1f ms" % (bpm, gap * 1000))


@check("keys-13")
def keys_13(app, midi, ev):
    app.page("Setup")
    says(ev, press(app, "shift+p"), "Click on")


def page_key(app, ev, key, start, want):
    if start:
        app.page(start)
    press(app, key)
    lit_tabs, shown = page_shown(app)
    ev.expect(lit_tabs == [want] and shown == [want], "the %s page is shown and its tab is lit" % want,
              "tab lit %r, page shown %r" % (lit_tabs, shown))


@check("keys-14")
def keys_14(app, midi, ev):
    page_key(app, ev, "f1", "Play", "Compose")


@check("keys-15")
def keys_15(app, midi, ev):
    page_key(app, ev, "f2", None, "Play")


@check("keys-16")
def keys_16(app, midi, ev):
    page_key(app, ev, "f3", None, "Transform")


@check("keys-17")
def keys_17(app, midi, ev):
    page_key(app, ev, "f4", None, "Record")


@check("keys-18")
def keys_18(app, midi, ev):
    page_key(app, ev, "f5", None, "Sound")


@check("keys-19")
def keys_19(app, midi, ev):
    page_key(app, ev, "f6", None, "Setup")


@check("keys-20")
def keys_20(app, midi, ev):
    app.page("Sound")
    ev.equal(app.seg_value("SoundSectionSeg"), "Emitters", "(step) the section switch shows Emitters")
    press(app, "f5")
    ev.equal(app.seg_value("SoundSectionSeg"), "Effects", "the section switch shows Effects")
    ev.expect(app.exists(name="SoundEffects") and not app.exists(name="SoundEmitters"), "the Effects section is shown",
              "Effects shown %s, Emitters shown %s" % (app.exists(name="SoundEffects"), app.exists(name="SoundEmitters")))
    ev.equal(app.current_page(), "Sound", "(added) the Sound page stays shown")


@check("keys-21")
def keys_21(app, midi, ev):
    app.page("Setup")
    ev.equal(app.seg_value("SetupSectionSeg"), "Settings", "(step) the section switch shows Settings")
    press(app, "f6")
    ev.equal(app.seg_value("SetupSectionSeg"), "Keys", "the section switch shows Keys")
    ev.expect(app.exists(name="SetupKeys") and app.exists(name="PlaybackTapKeyButton"), "the key list is shown",
              "Keys section shown %s" % app.exists(name="SetupKeys"))


def draw_key(app, ev, key, page, want, first_red=False):
    if first_red:
        app.click(name="DrawRed")
        app.wait(frames=2)
    app.page(page)
    press(app, key)
    ev.equal(draw_colour(app), [want], "the %s circle above the grid is marked as the draw colour; no other circle is" % want)


@check("keys-22")
def keys_22(app, midi, ev):
    draw_key(app, ev, "1", "Play", "Blue", first_red=True)


@check("keys-23")
def keys_23(app, midi, ev):
    draw_key(app, ev, "2", "Transform", "Red")


@check("keys-24")
def keys_24(app, midi, ev):
    draw_key(app, ev, "3", "Record", "Yellow")


@check("keys-25")
def keys_25(app, midi, ev):
    draw_key(app, ev, "4", "Setup", "Green")


def frame_key(app, ev, key, page, want, start=False):
    new_frames(app, 3)
    frames_step(app, ev, "4 / 4")
    if start:
        frame_bar(app, "FrameStart")
        frames_step(app, ev, "1 / 4")
    app.page(page)
    press(app, key)
    ev.equal(frame_readout(app), want, "the Frame readout shows “%s”" % want)


@check("keys-26")
def keys_26(app, midi, ev):
    frame_key(app, ev, "z", "Play", "1 / 4")


@check("keys-27")
def keys_27(app, midi, ev):
    frame_key(app, ev, "x", "Transform", "3 / 4")


@check("keys-28")
def keys_28(app, midi, ev):
    frame_key(app, ev, "c", "Record", "2 / 4", start=True)


@check("keys-29")
def keys_29(app, midi, ev):
    frame_key(app, ev, "v", "Sound", "4 / 4", start=True)


@check("keys-30")
def keys_30(app, midi, ev):
    app.page("Setup")
    seen = press(app, "k")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    says(ev, seen, "New frame")


@check("keys-31")
def keys_31(app, midi, ev):
    app.click_cell(1, 1)
    app.page("Play")
    seen = press(app, "j")
    ev.expect(frame_readout(app) == "2 / 2" and colour_at(app, 1, 1) == "Blue",
              "the Frame readout shows “2 / 2” and the grid shows the Blue emitter at column 1, row 1",
              "%s; column 1, row 1: %s" % (frame_readout(app), colour_at(app, 1, 1)))
    says(ev, seen, "Frame duplicated")


@check("keys-32")
def keys_32(app, midi, ev):
    app.click_cell(1, 1)
    app.click_cell(2, 2)
    ev.equal(len(emitters(app)), 2, "(step) two emitters drawn")
    app.page("Transform")
    seen = press(app, "l")
    ev.expect(not emitters(app) and not grid_colours(app), "the grid is empty",
              "frame %r, grid %r" % (emitters(app), grid_colours(app)))
    says(ev, seen, "Frame cleared")


@check("keys-33")
def keys_33(app, midi, ev):
    app.click(name="New")
    frames_step(app, ev, "2 / 2")
    app.page("Record")
    seen = press(app, "backspace")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    says(ev, seen, "Frame deleted")


@check("keys-34")
def keys_34(app, midi, ev):
    app.page("Sound")
    says(ev, press(app, "cmd+c"), "Frame copied")


@check("keys-35")
def keys_35(app, midi, ev):
    app.click_cell(1, 1)
    app.click(name="Copy")
    app.click(name="New")
    app.wait(frames=3)
    ev.expect(frame_readout(app) == "2 / 2" and not emitters(app), "(step) frame 2 is empty", emitters(app))
    app.page("Play")
    seen = press(app, "cmd+v")
    ev.expect(frame_readout(app) == "2 / 2" and emitters(app) == {(1, 1): "Blue"} and colour_at(app, 1, 1) == "Blue",
              "the grid shows a Blue emitter at column 1, row 1 on frame 2",
              "%s: %r" % (frame_readout(app), emitters(app)))
    says(ev, seen, "Frame pasted")


@check("keys-36")
def keys_36(app, midi, ev):
    new_frames(app, 2)
    frames_step(app, ev, "3 / 3")
    app.page("Setup")
    seen = press(app, "cmd+backspace")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    says(ev, seen, "All frames deleted")


@check("keys-37")
def keys_37(app, midi, ev):
    app.click(name="New")
    app.wait(frames=2)
    app.page("Play")
    seen = press(app, "cmd+z")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout shows “1 / 1”")
    says(ev, seen, "Undo: New frame")


@check("keys-38")
def keys_38(app, midi, ev):
    app.click(name="New")
    app.wait(frames=2)
    app.click(name="Undo")
    frames_step(app, ev, "1 / 1")
    app.page("Transform")
    seen = press(app, "cmd+shift+z")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    says(ev, seen, "Redo: New frame")


@check("keys-39")
def keys_39(app, midi, ev):
    app.page("Play")
    says(ev, press(app, "o"), "Erase on: click or drag to remove")


@check("keys-40")
def keys_40(app, midi, ev):
    app.click_cell(1, 1)
    app.click(name="DrawRed")
    app.click_cell(2, 1)
    app.click(name="DrawBlue")
    app.wait(frames=2)
    ev.equal(emitters(app), {(1, 1): "Blue", (2, 1): "Red"}, "(step) Blue at column 1, Red at column 2, row 1")
    app.page("Play")
    seen = press(app, "shift+l")
    ev.equal(emitters(app), {(2, 1): "Red"}, "the grid keeps only the Red emitter at column 2, row 1")
    says(ev, seen, "Blue cleared from frame 1")


@check("keys-41")
def keys_41(app, midi, ev):
    app.click(name="New")
    app.click_cell(1, 1)
    app.page("Play")
    seen = press(app, "shift+x")
    ev.expect(frame_readout(app) == "1 / 2" and emitters(app) == {(1, 1): "Blue"},
              "the Frame readout shows “1 / 2” and the grid shows the Blue emitter",
              "%s: %r" % (frame_readout(app), emitters(app)))
    says(ev, seen, "Frame moved to 1")


@check("keys-42")
def keys_42(app, midi, ev):
    app.click(name="New")
    frame_bar(app, "FrameStart")
    app.click_cell(1, 1)
    app.page("Play")
    seen = press(app, "shift+c")
    ev.expect(frame_readout(app) == "2 / 2" and emitters(app) == {(1, 1): "Blue"},
              "the Frame readout shows “2 / 2” and the grid shows the Blue emitter",
              "%s: %r" % (frame_readout(app), emitters(app)))
    says(ev, seen, "Frame moved to 2")


@check("keys-43")
def keys_43(app, midi, ev):
    sender_in(app, ev)
    press(app, "y", frames=10)
    status = wait_until(app, lambda: record_status(app), "Armed: Either")
    flashes = flash_samples(app)
    ev.expect(status == "Armed: Either" and True in flashes and False in flashes,
              "the status line shows “Armed: Either” and ● Record flashes",
              "status %r; ● Record lit red in %d of %d samples 0.1 s apart" % (status, sum(flashes), len(flashes)))


@check("keys-44")
def keys_44(app, midi, ev):
    one_take(app, ev)
    app.page("Compose")
    says(ev, press(app, "-"), "Before recording")


@check("keys-45")
def keys_45(app, midi, ev):
    take = one_take(app, ev)
    seen = click_seen(app, name="TakesEarlier")
    ev.expect("Before recording" in seen.logged, "(step) Takes › ◀: before recording is shown", seen)
    app.page("Play")
    seen = press(app, "=")
    want = "Take 1 of 1: %s" % take
    says_like(ev, seen, "Take 1 of 1: Replace, ", "the message line shows “Take 1 of 1: Replace, …” with the take's frame count")
    ev.expect(want in seen.logged, "(added) the count is the take's own (“%s”)" % want, seen)


def transform_key(app, ev, key, want, first=None):
    if first:
        app.page("Transform")
        app.seg("TransformTypeSeg", first)
        app.page("Compose")
    press(app, key)
    app.page("Transform")
    ev.equal(app.seg_value("TransformTypeSeg"), want, "Transform › Transform shows %s chosen" % want)


@check("keys-46")
def keys_46(app, midi, ev):
    transform_key(app, ev, "q", "Random")


@check("keys-47")
def keys_47(app, midi, ev):
    transform_key(app, ev, "w", "Flip")


@check("keys-48")
def keys_48(app, midi, ev):
    transform_key(app, ev, "e", "Rotate")


@check("keys-49")
def keys_49(app, midi, ev):
    transform_key(app, ev, "r", "Swap")


@check("keys-50")
def keys_50(app, midi, ev):
    transform_key(app, ev, "t", "Shift", first="Flip")


@check("keys-51")
def keys_51(app, midi, ev):
    press(app, "g")
    app.page("Transform")
    ev.equal(app.seg_value("LatchSeg"), "On", "Transform › Settings › Latch shows On")
    want = "Shift is latched: press directions to choose what repeats."
    ev.equal(app.text("TransformHint"), want, "the hint reads “%s”" % want)


@check("keys-52")
def keys_52(app, midi, ev):
    app.page("Play")
    press(app, "h")
    app.page("Transform")
    ev.equal(app.seg_value("WrapSeg"), "On", "Transform › Settings › Wrap shows On")


@check("keys-53")
def keys_53(app, midi, ev):
    app.page("Transform")
    app.seg("LatchSeg", "On")
    app.page("Compose")
    says(ev, press(app, "u"), "Transforms reset")


def shift_key(app, ev, key, to):
    app.click_cell(4, 4)
    ev.equal(emitters(app), {(4, 4): "Blue"}, "(step) a Blue emitter at column 4, row 4")
    press(app, key)
    ev.equal(emitters(app), {to: "Blue"}, "the Blue emitter moves to column %d, row %d" % to)


@check("keys-54")
def keys_54(app, midi, ev):
    shift_key(app, ev, "s", (4, 3))


@check("keys-55")
def keys_55(app, midi, ev):
    shift_key(app, ev, "d", (4, 5))


@check("keys-56")
def keys_56(app, midi, ev):
    shift_key(app, ev, "a", (3, 4))


@check("keys-57")
def keys_57(app, midi, ev):
    shift_key(app, ev, "f", (5, 4))


def dimmed_transform_colours(app):
    return [c for c in COLOURS if "emitter--dim" in app.one(name="Transform" + c, hidden=True)["cls"].split()]


def takes_part_key(app, ev, n):
    press(app, "shift+%d" % n)
    app.page("Transform")
    want = COLOURS[n - 1]
    ev.equal(dimmed_transform_colours(app), [want],
             "in Colours taking part, the %s circle is dimmed; the others aren't" % want)


@check("keys-58")
def keys_58(app, midi, ev):
    takes_part_key(app, ev, 1)


@check("keys-59")
def keys_59(app, midi, ev):
    takes_part_key(app, ev, 2)


@check("keys-60")
def keys_60(app, midi, ev):
    takes_part_key(app, ev, 3)


@check("keys-61")
def keys_61(app, midi, ev):
    takes_part_key(app, ev, 4)


def mute_key(app, ev, n, page):
    if page:
        app.page(page)
    says(ev, press(app, "option+%d" % n), "%s muted" % COLOURS[n - 1])


@check("keys-62")
def keys_62(app, midi, ev):
    mute_key(app, ev, 1, None)


@check("keys-63")
def keys_63(app, midi, ev):
    mute_key(app, ev, 2, "Transform")


@check("keys-64")
def keys_64(app, midi, ev):
    mute_key(app, ev, 3, "Record")


@check("keys-65")
def keys_65(app, midi, ev):
    mute_key(app, ev, 4, "Setup")


# =====================================================================================================================
# mac-keys-locked: a key does what its control does, and nothing while the control is locked
# =====================================================================================================================

@check("keys-66")
def keys_66(app, midi, ev):
    out_monitor(app)
    app.click(name="New")
    app.wait(frames=2)
    midi.remove(MONITOR)
    locked = wait_until(app, lambda: enabled(app, "PlayPause"), False, timeout=6)
    ev.note("after the port went, Out shows %r" % app.text("OutDevice"))
    seen = press(app, "space", extra=["PlayPause"])
    app.wait(seconds=0.5)
    ev.expect(not enabled(app, "PlayPause") and not enabled(app, "Stop"), "► Play and Stop are dimmed",
              "► Play enabled %s, Stop enabled %s" % (enabled(app, "PlayPause"), enabled(app, "Stop")))
    ev.expect(play_text(app) == "► Play" and "Playing" not in seen.logged, "nothing plays",
              "%r; transport %r" % (seen, play_text(app)))
    says(ev, seen, "Choose the Tempera as Out to play")


@check("keys-67")
def keys_67(app, midi, ev):
    out_monitor(app)
    new_frames(app, 3)
    frames_step(app, ev, "4 / 4")
    frame_bar(app, "FramePrev")
    frames_step(app, ev, "3 / 4")
    seen = press(app, "b")
    ev.equal(enabled(app, "Stop"), False, "Stop is dimmed")
    ev.equal(frame_readout(app), "3 / 4", "the Frame readout still shows “3 / 4”")
    quiet(ev, seen)


# why a key does nothing while its control is locked
STOP_RECORDING, STOP_PLAYBACK = "Stop recording first", "Stop playback to transform"
FOLLOWS_CLOCK = "BPM follows the clock source"


def recording(app, ev, key, loop_start=False):
    """The locked-while-recording checks' set-up, then the key; what the line showed. False if the recording didn't
    start (the check then fails on its step)."""
    if not overdub_running(app, ev, loop_start=loop_start):
        return None
    ev.note("plan correction: frame bar › Start added after New ×3 (from frame 4 of 4 with Loop on, the recording "
            "ends at its first beat)" if not loop_start else "set-up as the plan writes it (loop range 2–4 from frame 2)")
    return press(app, key, extra=["RecordStatus"])


@check("keys-68")
def keys_68(app, midi, ev):
    if recording(app, ev, "n") is None:
        return
    ev.equal(app.seg_value("LoopSeg"), "Off", "Record › Recording › Loop shows Off")


@check("keys-69")
def keys_69(app, midi, ev):
    seen = recording(app, ev, "m")
    if seen is None:
        return
    says(ev, seen, "Direction: Reverse")


def receive_key(app, ev, key):
    app.page("Play")
    app.seg("ClockModeSeg", "Receive")
    app.wait(seconds=1.5)       # “No MIDI clock” comes 0.5 s after the switch; let it pass first
    before = app.text("BpmValue")
    seen = press(app, key)
    app.wait(seconds=0.3)
    return before, seen


@check("keys-70")
def keys_70(app, midi, ev):
    before, seen = receive_key(app, ev, "]")
    ev.equal(app.text("BpmValue"), before, "Play › Tempo's value doesn't change")
    ev.expect(not enabled(app, "BpmMinus") and not enabled(app, "BpmPlus"), "− and + are dimmed",
              "− enabled %s, + enabled %s" % (enabled(app, "BpmMinus"), enabled(app, "BpmPlus")))
    says(ev, seen, FOLLOWS_CLOCK)


@check("keys-71")
def keys_71(app, midi, ev):
    before, seen = receive_key(app, ev, "[")
    ev.equal(app.text("BpmValue"), before, "Play › Tempo's value doesn't change")
    ev.expect(not enabled(app, "BpmMinus") and not enabled(app, "BpmPlus"), "− and + are dimmed",
              "− enabled %s, + enabled %s" % (enabled(app, "BpmMinus"), enabled(app, "BpmPlus")))
    says(ev, seen, FOLLOWS_CLOCK)


@check("keys-72")
def keys_72(app, midi, ev):
    before, seen = receive_key(app, ev, "p")
    ev.equal(enabled(app, "Tap"), False, "Tap is dimmed")
    says(ev, seen, FOLLOWS_CLOCK)
    ev.equal(app.text("BpmValue"), before, "the tempo doesn't change")


@check("keys-73")
def keys_73(app, midi, ev):
    seen = recording(app, ev, "shift+p")
    if seen is None:
        return
    says(ev, seen, "Click on")


@check("keys-74")
def keys_74(app, midi, ev):
    if recording(app, ev, ",") is None:
        return
    ev.equal(loop_box(app), "Loop all frames", "the box under the grid still shows “Loop all frames”")
    ev.equal(enabled(app, "LoopStart"), False, "Loop start is dimmed")


@check("keys-75")
def keys_75(app, midi, ev):
    if recording(app, ev, ".") is None:
        return
    ev.equal(loop_box(app), "Loop all frames", "the box under the grid still shows “Loop all frames”")
    ev.equal(enabled(app, "LoopEnd"), False, "Loop end is dimmed")


@check("keys-76")
def keys_76(app, midi, ev):
    if recording(app, ev, "/", loop_start=True) is None:
        return
    ev.equal(loop_box(app), "Loop 2 – 4 of 4", "the box under the grid still shows “Loop 2 – 4 of 4”")
    ev.equal(enabled(app, "AllFrames"), False, "All frames is dimmed")


@check("keys-77")
def keys_77(app, midi, ev):
    if recording(app, ev, "f3") is None:
        return
    lit_tabs, shown = page_shown(app)
    locked = {n: enabled(app, n) for n in ("TransformBlue", "DirUp", "TransformReset")}
    locked["TransformTypeSeg"] = app.one(text="Shift", within={"name": "TransformTypeSeg"})["enabled"]
    ev.expect(shown == ["Transform"] and not any(locked.values()), "the Transform page is shown, with its controls dimmed",
              "page %r; enabled: %r" % (shown, locked))
    ev.equal(record_status(app), "Rec Overdub", "the status line still shows “Rec Overdub”")


@check("keys-78")
def keys_78(app, midi, ev):
    if recording(app, ev, "2") is None:
        return
    ev.equal(draw_colour(app), ["Red"], "the Red circle above the grid is marked as the draw colour")


@check("keys-79")
def keys_79(app, midi, ev):
    seen = recording(app, ev, "option+1")
    if seen is None:
        return
    says(ev, seen, "Blue muted")


def frame_bar_locked(app, ev, key, name, label):
    if recording(app, ev, key) is None:
        return
    still_recording(ev, app)
    ev.equal(enabled(app, name), False, "%s under the grid is dimmed" % label)


@check("keys-80")
def keys_80(app, midi, ev):
    frame_bar_locked(app, ev, "z", "FrameStart", "Start")


@check("keys-81")
def keys_81(app, midi, ev):
    frame_bar_locked(app, ev, "x", "FramePrev", "Prev")


@check("keys-82")
def keys_82(app, midi, ev):
    frame_bar_locked(app, ev, "c", "FrameNext", "Next")


@check("keys-83")
def keys_83(app, midi, ev):
    frame_bar_locked(app, ev, "v", "FrameEnd", "End")


def frames_kept(app, ev, key, message):
    seen = recording(app, ev, key)
    if seen is None:
        return
    shown = frame_readout(app)
    ev.expect(shown.endswith("/ 4"), "the Frame readout still ends “/ 4”", shown)
    not_said(ev, seen, message, "no “%s” message appears" % message)
    return seen


@check("keys-84")
def keys_84(app, midi, ev):
    seen = frames_kept(app, ev, "k", "New frame")
    if seen is not None:
        says(ev, seen, STOP_RECORDING)


@check("keys-85")
def keys_85(app, midi, ev):
    frames_kept(app, ev, "j", "Frame duplicated")


@check("keys-86")
def keys_86(app, midi, ev):
    frames_kept(app, ev, "backspace", "Frame deleted")


@check("keys-87")
def keys_87(app, midi, ev):
    frames_kept(app, ev, "cmd+backspace", "All frames deleted")


@check("keys-88")
def keys_88(app, midi, ev):
    seen = recording(app, ev, "l")
    if seen is None:
        return
    not_said(ev, seen, "Frame cleared", "no “Frame cleared” message appears")
    ev.equal(enabled(app, "ClearFrame", hidden=True), False, "Compose › Frames › Clear is dimmed")


@check("keys-89")
def keys_89(app, midi, ev):
    seen = recording(app, ev, "cmd+c")
    if seen is None:
        return
    not_said(ev, seen, "Frame copied", "no “Frame copied” message appears")


@check("keys-90")
def keys_90(app, midi, ev):
    app.click(name="Copy")
    app.wait(frames=2)
    seen = recording(app, ev, "cmd+v")
    if seen is None:
        return
    not_said(ev, seen, "Frame pasted", "no “Frame pasted” message appears")
    ev.equal(enabled(app, "Paste", hidden=True), False, "Compose › Frames › Paste is dimmed")


@check("keys-91")
def keys_91(app, midi, ev):
    seen = recording(app, ev, "cmd+z")
    if seen is None:
        return
    shown = frame_readout(app)
    ev.expect(not enabled(app, "Undo") and shown.endswith("/ 4"),
              "↩ is dimmed and nothing is undone (the Frame readout still ends “/ 4”)",
              "↩ enabled %s; Frame %s" % (enabled(app, "Undo"), shown))
    says(ev, seen, "Stop recording to undo")


@check("keys-92")
def keys_92(app, midi, ev):
    app.click(name="New")
    frames_step(app, ev, "2 / 2")
    seen = press(app, "cmd+shift+z")
    ev.equal(enabled(app, "Redo"), False, "↪ is dimmed")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout still shows “2 / 2”")
    says(ev, seen, "Nothing to redo")


@check("keys-93")
def keys_93(app, midi, ev):
    seen = recording(app, ev, "o")
    if seen is None:
        return
    app.page("Compose")
    draw = option(app, "ToolSeg", "Draw")
    ev.expect(app.seg_value("ToolSeg") == "Draw" and not draw["enabled"], "Compose › Drawing › Tool still shows Draw, dimmed",
              "lit %r, enabled %s" % (app.seg_value("ToolSeg"), draw["enabled"]))
    not_said(ev, seen, "Erase on", "no “Erase on” message appeared")


@check("keys-94")
def keys_94(app, midi, ev):
    seen = recording(app, ev, "shift+l")
    if seen is None:
        return
    ev.expect(not [t for t in seen.logged + seen.new if t.startswith("Blue cleared from frame") or t == "No Blue in this frame"],
              "no “Blue cleared from frame …” or “No Blue in this frame” message appears", seen)


@check("keys-95")
def keys_95(app, midi, ev):
    seen = recording(app, ev, "shift+x")
    if seen is None:
        return
    not_said(ev, seen, "Frame moved to", "no “Frame moved to …” message appears")
    ev.equal(enabled(app, "MoveEarlier", hidden=True), False, "Move earlier in the Sequence strip is dimmed")


@check("keys-96")
def keys_96(app, midi, ev):
    seen = recording(app, ev, "shift+c")
    if seen is None:
        return
    not_said(ev, seen, "Frame moved to", "no “Frame moved to …” message appears")
    ev.equal(enabled(app, "MoveLater", hidden=True), False, "Move later in the Sequence strip is dimmed")


@check("keys-97")
def keys_97(app, midi, ev):
    seen = press(app, "y")
    says(ev, seen, "Choose the Tempera as In (top right) to record")
    flashes = flash_samples(app, count=8)
    ev.expect(record_status(app) == "" and not any(flashes), "the status line stays empty and ● Record doesn't flash",
              "status %r; lit red in %d of %d samples" % (record_status(app), sum(flashes), len(flashes)))


@check("keys-98")
def keys_98(app, midi, ev):
    one_take(app, ev)
    app.click(name="RecordTransport")
    status = wait_until(app, lambda: record_status(app), "Rec Replace")
    ev.equal(status, "Rec Replace", "(step) ● Record again: the status line shows “Rec Replace”")
    says(ev, press(app, "-"), "Stop recording to change takes")


@check("keys-99")
def keys_99(app, midi, ev):
    says(ev, press(app, "="), "No takes yet: record one first")


def transform_locked(app, ev, key, want="Shift", before_play=None):
    playing_two(app, ev, before_play=before_play)
    start_shown = frame_readout(app)
    press(app, key)
    opt = app.one(text=want, within={"name": "TransformTypeSeg"})
    ev.expect(not opt["enabled"] and app.seg_value("TransformTypeSeg") == want,
              "Transform › Transform is dimmed and still shows %s chosen" % want,
              "enabled %s, lit %r" % (opt["enabled"], app.seg_value("TransformTypeSeg")))
    still_playing(ev, app)


def correction_two(ev):
    ev.note("plan correction: frame bar › Start added after New (Frame shows “1 / 2”): played from frame 2 of 2 with "
            "Loop on, playback stops at its first beat and everything unlocks")


@check("keys-100")
def keys_100(app, midi, ev):
    correction_two(ev)
    transform_locked(app, ev, "q")


@check("keys-101")
def keys_101(app, midi, ev):
    correction_two(ev)
    transform_locked(app, ev, "w")


@check("keys-102")
def keys_102(app, midi, ev):
    correction_two(ev)
    transform_locked(app, ev, "e")


@check("keys-103")
def keys_103(app, midi, ev):
    correction_two(ev)
    transform_locked(app, ev, "r")


@check("keys-104")
def keys_104(app, midi, ev):
    correction_two(ev)
    transform_locked(app, ev, "t", want="Flip", before_play=lambda: app.seg("TransformTypeSeg", "Flip"))


@check("keys-105")
def keys_105(app, midi, ev):
    correction_two(ev)
    playing_two(app, ev)
    press(app, "g")
    off = option(app, "LatchSeg", "Off")
    ev.expect(not off["enabled"] and app.seg_value("LatchSeg") == "Off", "Transform › Settings › Latch is dimmed and still shows Off",
              "enabled %s, lit %r" % (off["enabled"], app.seg_value("LatchSeg")))
    still_playing(ev, app)


@check("keys-106")
def keys_106(app, midi, ev):
    correction_two(ev)
    playing_two(app, ev)
    press(app, "h")
    off = option(app, "WrapSeg", "Off")
    ev.expect(not off["enabled"] and app.seg_value("WrapSeg") == "Off", "Transform › Settings › Wrap is dimmed and still shows Off",
              "enabled %s, lit %r" % (off["enabled"], app.seg_value("WrapSeg")))
    still_playing(ev, app)


@check("keys-107")
def keys_107(app, midi, ev):
    correction_two(ev)
    playing_two(app, ev, before_play=lambda: app.seg("WrapSeg", "On"))
    seen = press(app, "u")
    ev.equal(app.seg_value("WrapSeg"), "On", "Wrap still shows On")
    says(ev, seen, STOP_PLAYBACK)
    not_said(ev, seen, "Transforms reset", "(and not “Transforms reset”)")
    ev.equal(enabled(app, "TransformReset"), False, "Reset all is dimmed")
    still_playing(ev, app)


def rotate_locked(app, ev, key, name, label):
    app.click_cell(4, 4)
    app.page("Transform")
    app.seg("TransformTypeSeg", "Rotate")
    seen = press(app, key)
    says(ev, seen, "Rotate has only Left and Right")
    ev.equal(enabled(app, name), False, "%s is dimmed" % label)
    ev.equal(emitters(app), {(4, 4): "Blue"}, "the Blue emitter stays at column 4, row 4")


@check("keys-108")
def keys_108(app, midi, ev):
    rotate_locked(app, ev, "s", "DirUp", "▲ Up")


@check("keys-109")
def keys_109(app, midi, ev):
    rotate_locked(app, ev, "d", "DirDown", "▼ Down")


def direction_while_playing(app, ev, key):
    correction_two(ev)
    playing_two(app, ev, cell=(4, 4))
    seen = press(app, key)
    pad = {n: enabled(app, n) for n in ("DirUp", "DirDown", "DirLeft", "DirRight")}
    ev.expect(not any(pad.values()), "the direction pad is dimmed", pad)
    seen_frames, grids = set(), []
    for _ in range(6):
        grids.append(grid_colours(app))
        seen_frames.add(frame_readout(app))
        app.wait(seconds=0.2)
    ok = all(g == {(4, 4): "Blue"} for g in grids) and all(f == {(4, 4): "Blue"} for f in sequence(app))
    ev.expect(ok, "the Blue emitter stays at column 4, row 4 on both frames as they play",
              "grid while playing %r over frames %r; frames %r" % (grids, sorted(seen_frames), sequence(app)))
    still_playing(ev, app)
    return seen


@check("keys-110")
def keys_110(app, midi, ev):
    says(ev, direction_while_playing(app, ev, "a"), STOP_PLAYBACK)


@check("keys-111")
def keys_111(app, midi, ev):
    direction_while_playing(app, ev, "f")


def takes_part_locked(app, ev, n):
    correction_two(ev)
    playing_two(app, ev)
    press(app, "shift+%d" % n)
    colour = COLOURS[n - 1]
    ev.expect(dimmed_transform_colours(app) == [] and not enabled(app, "Transform" + colour),
              "the %s circle in Colours taking part looks like the other three (it wasn't taken out); the row is locked" % colour,
              "dimmed %r; %s enabled %s" % (dimmed_transform_colours(app), colour, enabled(app, "Transform" + colour)))
    still_playing(ev, app)


@check("keys-112")
def keys_112(app, midi, ev):
    takes_part_locked(app, ev, 1)


@check("keys-113")
def keys_113(app, midi, ev):
    takes_part_locked(app, ev, 2)


@check("keys-114")
def keys_114(app, midi, ev):
    takes_part_locked(app, ev, 3)


@check("keys-115")
def keys_115(app, midi, ev):
    takes_part_locked(app, ev, 4)


# =====================================================================================================================
# mac-keys-modifiers: a key needs exactly its modifiers
# =====================================================================================================================

@check("keys-116")
def keys_116(app, midi, ev):
    app.click(name="New")
    frame_bar(app, "FrameStart")
    frames_step(app, ev, "1 / 2")
    seen = press(app, "cmd+c")
    says(ev, seen, "Frame copied")
    ev.equal(frame_readout(app), "1 / 2", "the Frame readout still shows “1 / 2”")


@check("keys-117")
def keys_117(app, midi, ev):
    app.click(name="New")
    frame_bar(app, "FrameStart")
    seen = press(app, "c")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")
    not_said(ev, seen, "Frame copied", "no “Frame copied” message appears")


@check("keys-118")
def keys_118(app, midi, ev):
    new_frames(app, 2)
    frames_step(app, ev, "3 / 3")
    seen = press(app, "cmd+shift+z")
    ev.equal(frame_readout(app), "3 / 3", "the Frame readout still shows “3 / 3”")
    says(ev, seen, "Nothing to redo")


@check("keys-119")
def keys_119(app, midi, ev):
    app.click(name="New")
    app.wait(frames=2)
    seen = press(app, "ctrl+z")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout still shows “2 / 2”")
    quiet(ev, seen)


@check("keys-120")
def keys_120(app, midi, ev):
    app.click(name="New")
    frame_bar(app, "FrameStart")
    seen = press(app, "ctrl+c")
    ev.equal(frame_readout(app), "1 / 2", "the Frame readout still shows “1 / 2”")
    not_said(ev, seen, "Frame copied", "no “Frame copied” message appears")


@check("keys-121")
def keys_121(app, midi, ev):
    press(app, "ctrl+2")
    ev.equal(draw_colour(app), ["Blue"], "the Blue circle is still marked as the draw colour")


@check("keys-122")
def keys_122(app, midi, ev):
    app.click_cell(1, 1)
    seen = press(app, "cmd+l")
    ev.equal(emitters(app), {(1, 1): "Blue"}, "the Blue emitter stays")
    quiet(ev, seen)


@check("keys-123")
def keys_123(app, midi, ev):
    press(app, "cmd+k")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout still shows “1 / 1”")


@check("keys-124")
def keys_124(app, midi, ev):
    press(app, "option+k")
    ev.equal(frame_readout(app), "1 / 1", "the Frame readout still shows “1 / 1”")


@check("keys-125")
def keys_125(app, midi, ev):
    app.click(name="DrawRed")
    app.wait(frames=2)
    seen = press(app, "option+1")
    says(ev, seen, "Blue muted")
    ev.equal(draw_colour(app), ["Red"], "the Red circle is still marked as the draw colour")


@check("keys-126")
def keys_126(app, midi, ev):
    app.click(name="DrawRed")
    app.wait(frames=2)
    press(app, "shift+1")
    ev.equal(draw_colour(app), ["Red"], "the Red circle is still marked as the draw colour")


@check("keys-127")
def keys_127(app, midi, ev):
    seen = press(app, "shift+option+1")
    not_said(ev, seen, "Blue muted", "no “Blue muted” message appears")
    ev.equal(draw_colour(app), ["Blue"], "the Blue circle is still the draw colour")


@check("keys-128")
def keys_128(app, midi, ev):
    seen = press(app, "shift+p")
    says(ev, seen, "Click on")
    not_said(ev, seen, "Tap again to set the BPM", "not “Tap again to set the BPM”")


@check("keys-129")
def keys_129(app, midi, ev):
    new_frames(app, 2)
    press(app, "cmd+shift+backspace")
    ev.equal(frame_readout(app), "3 / 3", "the Frame readout still shows “3 / 3”")


@check("keys-130")
def keys_130(app, midi, ev):
    out_monitor(app)
    seen = press(app, "shift+space", extra=["PlayPause"])
    ev.expect(seen.watched.get("PlayPause") == ["► Play"] and play_text(app) == "► Play", "► Play stays as it is",
              seen.watched.get("PlayPause"))
    not_said(ev, seen, "Playing", "no “Playing” message appears")


@check("keys-131")
def keys_131(app, midi, ev):
    ev.note("Caps Lock on is simulated by holding the Caps Lock key on the driver's keyboard: macOS reports the key as "
            "down for as long as the lock is on")
    app.hold("capsLock")
    try:
        press(app, "k")
    finally:
        app.hold()
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")


# =====================================================================================================================
# mac-keys-repeat: held keys
# =====================================================================================================================

def now(app):
    return app.get("UnityEngine.Time:unscaledTime")


@check("keys-132")
def keys_132(app, midi, ev):
    app.key("]", holdMs=100)
    first = app.text("BpmValue")
    app.wait(seconds=1)
    ev.expect(first == "129" and app.text("BpmValue") == "129", "Compose › Tempo shows 129 and stays there",
              "%s, then %s a second later" % (first, app.text("BpmValue")))


@check("keys-133")
def keys_133(app, midi, ev):
    t0 = now(app)
    app.hold("]")
    readings = []
    while True:
        t, v = now(app), app.text("BpmValue")
        readings.append((round(t - t0, 3), int(v)))
        if t - t0 >= 2.0:
            break
    app.hold()
    released = now(app) - t0
    app.wait(frames=3)
    at_release = int(app.text("BpmValue"))
    app.wait(seconds=1)
    final = int(app.text("BpmValue"))
    first_change = next((t for t, v in readings if v >= 129), None)
    second = next((t for t, v in readings if v >= 130), None)
    late = [(t, v) for t, v in readings if 0.6 <= t <= 1.9]
    rate = (late[-1][1] - late[0][1]) / (late[-1][0] - late[0][0]) if len(late) > 1 and late[-1][0] > late[0][0] else None
    ev.expect(first_change is not None and first_change <= 0.1, "129 shows at once", "129 at %s s" % first_change)
    ev.expect(second is not None and 0.25 <= second <= 0.45, "after about 0.3 s it rises", "130 at %s s" % second)
    ev.expect(rate is not None and 8.5 <= rate <= 11.5, "it rises by about 10 a second", "%.1f a second" % (rate or 0))
    ev.expect(144 <= at_release <= 150 and final == at_release,
              "it stops at about 147 when the key is let go and stays there",
              "%d when let go after %.2f s, %d a second later" % (at_release, released, final))
    ev.note("readings (s, BPM): %r" % readings[::4])


@check("keys-134")
def keys_134(app, midi, ev):
    slider = app.one(name="BpmSlider")["rect"]
    knob = app.one(name="unity-dragger", within={"name": "BpmSlider"})["rect"]
    y = knob[1] + knob[3] / 2
    app.drag({"x": knob[0] + knob[2] / 2, "y": y}, {"x": slider[0] - 30, "y": y}, frames=12)
    app.wait(frames=3)
    ev.equal(app.text("BpmValue"), "10", "(step) Compose › Tempo's slider at its left end shows 10")
    app.key("[", holdMs=1000)
    app.wait(frames=3)
    ev.equal(app.text("BpmValue"), "10", "Compose › Tempo stays at 10")


def held_frames(app, ev, key, hold, wants):
    app.key(key, holdMs=hold)
    first = frame_readout(app)
    app.wait(seconds=1)
    later = frame_readout(app)
    ev.expect(first in wants and later == first, "the Frame readout reaches %s and stays there" % " or ".join("“%s”" % w for w in wants),
              "%s when let go, %s a second later" % (first, later))


@check("keys-135")
def keys_135(app, midi, ev):
    new_frames(app, 9)
    frame_bar(app, "FrameStart")
    frames_step(app, ev, "1 / 10")
    held_frames(app, ev, "c", 600, ["5 / 10", "6 / 10"])


@check("keys-136")
def keys_136(app, midi, ev):
    new_frames(app, 9)
    frames_step(app, ev, "10 / 10")
    held_frames(app, ev, "x", 600, ["6 / 10", "5 / 10"])


@check("keys-137")
def keys_137(app, midi, ev):
    new_frames(app, 9)
    frame_bar(app, "FrameStart")
    app.key("c", holdMs=2000)
    ev.equal(frame_readout(app), "10 / 10", "the Frame readout stops at “10 / 10”")


@check("keys-138")
def keys_138(app, midi, ev):
    app.page("Transform")
    app.seg("WrapSeg", "On")
    app.click_cell(1, 1)
    app.key("f", holdMs=600)
    first = emitters(app)
    app.wait(seconds=1)
    later = emitters(app)
    ok = first in ({(5, 1): "Blue"}, {(6, 1): "Blue"}) and later == first
    ev.expect(ok, "the Blue emitter ends four or five columns to the right (column 5 or 6, row 1) and stays there",
              "%r when let go, %r a second later" % (first, later))


@check("keys-139")
def keys_139(app, midi, ev):
    app.page("Transform")
    app.seg("LatchSeg", "On")
    app.key("f", holdMs=2000)
    app.wait(frames=3)
    ev.expect("btn--on" in app.one(name="DirRight")["cls"].split(), "Right ► stays lit", app.one(name="DirRight")["cls"])
    want = "Shift is latched: right every beat while stopped. Rec results adds each result as a new frame."
    ev.equal(app.text("TransformHint"), want, "the hint reads “%s”" % want)


@check("keys-140")
def keys_140(app, midi, ev):
    app.key("k", holdMs=2000)
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout shows “2 / 2”")


@check("keys-141")
def keys_141(app, midi, ev):
    out_monitor(app)
    app.click(name="New")
    start_note(app, ev, "1 / 2")
    app.seg("LoopSeg", "On")
    app.key("space", holdMs=2000)
    app.wait(frames=10)
    ev.equal(play_text(app), "Pause", "playback is running (Pause shows) after the key is let go")


# =====================================================================================================================
# mac-keys-focus: a clicked control keeps focus; keys meant for the app mustn't also work it
# =====================================================================================================================

def focused(app):
    return [e["name"] or e.get("text") for e in app.tree(all=True) if e.get("focused")]


@check("keys-142")
def keys_142(app, midi, ev):
    out_monitor(app)
    app.click(name="New")
    start_note(app, ev, "1 / 2")
    app.seg("LoopSeg", "On")
    app.click(name="PlayPause")
    wait_playing(app, ev)
    ev.note("focus after the click: %r" % focused(app))
    seen = press(app, "space", extra=["PlayPause"])
    app.wait(seconds=1)
    ev.expect(play_text(app) == "► Play" and seen.watched.get("PlayPause", [])[-1:] == ["► Play"],
              "playback pauses (► Play shows) and stays paused",
              "transport showed %r, %r a second later" % (seen.watched.get("PlayPause"), play_text(app)))
    says(ev, seen, "Paused")


@check("keys-143")
def keys_143(app, midi, ev):
    out_monitor(app)
    app.seg("LoopSeg", "On")
    app.click(name="New")
    frames_step(app, ev, "2 / 2")
    ev.note("focus after the click: %r" % focused(app))
    seen = press(app, "space", extra=["PlayPause"])
    ev.expect("Playing" in seen.logged and "Pause" in seen.watched.get("PlayPause", []), "playback starts",
              "%r; transport showed %r" % (seen, seen.watched.get("PlayPause")))
    shown = frame_readout(app)
    ev.expect(shown.endswith("/ 2") and "New frame" not in seen.logged, "the Frame readout still ends “/ 2”", shown)
    ev.note("played from frame 2 of 2 with Loop on, playback stops at its first beat (by design); the check only needs "
            "it to start")


@check("keys-144")
def keys_144(app, midi, ev):
    app.click(name="New")
    frames_step(app, ev, "2 / 2")
    ev.note("focus after the click: %r" % focused(app))
    seen = press(app, "enter")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout still shows “2 / 2”")
    quiet(ev, seen, "no new message appears")


@check("keys-145")
def keys_145(app, midi, ev):
    app.click(name="New")
    frames_step(app, ev, "2 / 2")
    switches = {s: app.seg_value(s) for s in ("ToolSeg", "FollowSeg", "LoopSeg", "ClickSeg")}
    ev.note("focus after the click: %r" % focused(app))
    app.key("tab")
    ev.note("focus after Tab: %r (the driver's Tab reaches the Input System; UI Toolkit's own Tab handling needs the "
            "window in front)" % focused(app))
    seen = press(app, "enter")
    ev.equal(frame_readout(app), "2 / 2", "the Frame readout still shows “2 / 2”")
    after = {s: app.seg_value(s) for s in switches}
    ev.expect(app.current_page() == "Compose" and after == switches, "the page and its switches are as they were",
              "page %s; switches %r (before %r); %r" % (app.current_page(), after, switches, seen))


@check("keys-146")
def keys_146(app, midi, ev):
    seen = click_seen(app, name="Tap")
    ev.expect("Tap again to set the BPM" in seen.logged, "(step) the message line shows “Tap again to set the BPM”", seen)
    ev.note("focus after the click: %r" % focused(app))
    app.wait(seconds=0.5)
    seen = press(app, "enter", extra=["BpmValue"])
    ev.equal(app.text("BpmValue"), "128", "Compose › Tempo still shows 128")
    not_said(ev, seen, "Tap: ", "no “Tap: … BPM” message appears")


def slider_focus(app, ev):
    new_frames(app, 3)
    frames_step(app, ev, "4 / 4")
    frame_bar(app, "FramePrev", 2)
    frames_step(app, ev, "2 / 4")
    app.click(name="unity-dragger", within={"name": "FrameSlider"})
    app.wait(frames=3)
    ev.equal(frame_readout(app), "2 / 4", "(step) clicking the handle without moving it leaves “2 / 4”")
    ev.note("focus after the click: %r" % focused(app))


@check("keys-147")
def keys_147(app, midi, ev):
    slider_focus(app, ev)
    readings = []
    for k in ("right", "left", "right"):
        press(app, k, frames=5)
        readings.append(frame_readout(app))
    ev.expect(readings[-1] == "2 / 4" and set(readings) == {"2 / 4"}, "the Frame readout still shows “2 / 4”",
              "after Right, Left, Right: %r" % readings)


@check("keys-148")
def keys_148(app, midi, ev):
    slider_focus(app, ev)
    press(app, "d", frames=5)
    ev.equal(frame_readout(app), "2 / 4", "the Frame readout still shows “2 / 4”")


@check("keys-149")
def keys_149(app, midi, ev):
    app.click(name="BpmPlus")
    app.wait(frames=3)
    ev.equal(app.text("BpmValue"), "129", "(step) Compose › Tempo › + shows 129")
    ev.note("focus after the click: %r" % focused(app))
    readings = []
    for k in ("up", "down"):
        press(app, k, frames=5)
        readings.append(app.text("BpmValue"))
        ev.note("focus after %s: %r" % (k, focused(app)))
    ev.expect(readings == ["129", "129"], "Compose › Tempo still shows 129", "after Up, Down: %r" % readings)
