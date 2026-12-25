"""The Transform page's checks, part 2: Individual mode, Latch and Rate, and the page's settings (Reset all, locking).
Helpers are in checks_transform.py."""

import time

from checks_transform import (COLOURS, DIRS, evidence, shown, fmt, grid_is, count_is, at, draw, press, kind, circle,
                              lit_circles, lit_dirs, setting, setting_value, amber, random_count, set_tempo, receive,
                              sender_in, clock_until, clocks, changed_from, watch, after_beat, steady_steps, blue_column, load,
                              said, random_box)
from common import emitters, wait_readout, message_seen
from drive import SENDER
from plan import check


def next_in(app):
    return app.readouts().get("NEXT IN")


# ---- mac-transform-individual ----

@check("transform-73")
@evidence
def transform_73(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    ev.equal(lit_circles(app), ["Blue"], "only the Blue circle in Colours taking part is lit; the other three are dimmed")


@check("transform-74")
@evidence
def transform_74(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    circle(app, "Red")
    ev.equal(lit_circles(app), ["Red"], "only the Red circle is lit")


@check("transform-75")
@evidence
def transform_75(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (1, 3))
    setting(app, "Mode", "Individual")
    circle(app, "Red")
    press(app, "Right")
    grid_is(ev, app, {(2, 3): "Red", (1, 1): "Blue"}, "Red is at column 2, row 3; Blue is still at column 1, row 1")


@check("transform-76")
@evidence
def transform_76(app, midi, ev):
    app.page("Transform")
    setting(app, "Overlap", "Delete")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 1))
    setting(app, "Mode", "Individual")
    press(app, "Right")
    grid_is(ev, app, {(2, 1): "Red"}, "Red is still at column 2, row 1; Blue is gone")
    count_is(ev, app, 1)


@check("transform-77")
@evidence
def transform_77(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (1, 3))
    kind(app, "Flip")
    setting(app, "Mode", "Individual")
    press(app, "Left")
    grid_is(ev, app, {(8, 1): "Blue", (1, 3): "Red"}, "Blue is at column 8, row 1; Red is still at column 1, row 3")


@check("transform-78")
@evidence
def transform_78(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 3))
    kind(app, "Rotate")
    setting(app, "Mode", "Individual")
    circle(app, "Red")
    press(app, "Right")
    grid_is(ev, app, {(6, 2): "Red", (1, 1): "Blue"}, "Red is at column 6, row 2; Blue is still at column 1, row 1")


@check("transform-79")
@evidence
def transform_79(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    setting(app, "Mode", "Individual")
    circle(app, "Yellow")
    press(app, "Up", times=2)
    press(app, "Right")
    count_is(ev, app, 3)
    ev.equal(sorted(set(shown(app).values())), ["Yellow"], "all three are Yellow")


@check("transform-80")
@evidence
def transform_80(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    kind(app, "Random")
    setting(app, "Mode", "Individual")
    circle(app, "Green")
    random_count(app, 6)
    count_is(ev, app, 6)
    cells = shown(app)
    greens = [c for c, colour in cells.items() if colour == "Green"]
    ev.expect(cells.get((1, 1)) == "Blue" and len(greens) == 5 and len(cells) == 6,
              "Blue at column 1, row 1 and five Green", fmt(cells))


def individual_latched(app, midi, ev, draws, steps, want, what, kind_name=None, until=None, extra=None):
    """Receive with no clock; draw; (type); Individual; Latch On; per colour its directions (and rate); then Clock until
    the grid first changes (or until(), if given)."""
    app.page("Transform")
    receive(app)
    for colour, cells in draws:
        draw(app, colour, *cells)
    if kind_name:
        kind(app, kind_name)
    setting(app, "Mode", "Individual")
    setting(app, "Latch", "On")
    for colour, rate, directions in steps:
        if colour != "Blue" or lit_circles(app) != ["Blue"]:
            circle(app, colour)
        if rate:
            setting(app, "Rate", rate)
        for d in directions:
            press(app, d)
    before = emitters(app)
    done = until or changed_from(app, before)
    came = clock_until(midi, done)
    app.wait(frames=3)
    ev.expect(came, "(the grid changed once Clock arrived)", fmt(shown(app)))
    grid_is(ev, app, want, what)
    if extra:
        extra()


@check("transform-81")
@evidence
def transform_81(app, midi, ev):
    individual_latched(app, midi, ev, [("Blue", [(1, 1)]), ("Red", [(1, 3)])],
                       [("Blue", None, ["Right"]), ("Red", None, ["Down"])],
                       {(2, 1): "Blue", (1, 4): "Red"}, "Blue is at column 2, row 1; Red is at column 1, row 4")


@check("transform-82")
@evidence
def transform_82(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    setting(app, "Latch", "On")
    press(app, "Right")
    circle(app, "Red")
    press(app, "Down")
    circle(app, "Blue")
    ev.equal(lit_dirs(app), ["Right"], "Right ► is lit and ▼ Down isn't")


@check("transform-83")
@evidence
def transform_83(app, midi, ev):
    app.page("Transform")
    individual_latched(app, midi, ev, [("Blue", [(1, 1)]), ("Red", [(1, 3)])],
                       [("Blue", "2", ["Right"]), ("Red", None, ["Right"])],
                       {(3, 3): "Red", (2, 1): "Blue"},
                       "Red is at column 3, row 3; Blue is at column 2, row 1 (one step to Red's two)",
                       until=lambda: emitters(app).get((3, 3)) == "Red")


@check("transform-84")
@evidence
def transform_84(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    setting(app, "Rate", "4")
    circle(app, "Red")
    ev.equal(setting_value(app, "Rate"), "Beat", "Rate shows Beat (Red's own rate)")


@check("transform-85")
@evidence
def transform_85(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    setting(app, "Rate", "4")
    circle(app, "Red", "Blue")
    ev.equal(setting_value(app, "Rate"), "4", "Rate shows 4")


@check("transform-86")
@evidence
def transform_86(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    set_tempo(app, 30)
    setting(app, "Mode", "Individual")
    setting(app, "Latch", "On")
    setting(app, "Rate", "Off")
    press(app, "Right")
    app.wait(seconds=5)
    grid_is(ev, app, {(1, 1): "Blue"}, "Blue is still at column 1, row 1")


@check("transform-87")
@evidence
def transform_87(app, midi, ev):
    individual_latched(app, midi, ev, [("Blue", [(1, 1)]), ("Red", [(2, 1)])],
                       [("Blue", None, ["Right"]), ("Red", None, ["Left"])],
                       {(2, 1): "Blue", (1, 1): "Red"}, "Blue is at column 2, row 1 and Red at column 1, row 1",
                       extra=lambda: count_is(ev, app, 2))


@check("transform-88")
@evidence
def transform_88(app, midi, ev):
    individual_latched(app, midi, ev, [("Blue", [(1, 1)]), ("Red", [(8, 1)])],
                       [("Blue", None, ["Left"]), ("Red", None, ["Left"])],
                       {(8, 1): "Blue", (1, 1): "Red"}, "Blue is at column 8, row 1 and Red at column 1, row 1",
                       kind_name="Flip", extra=lambda: count_is(ev, app, 2))


@check("transform-89")
@evidence
def transform_89(app, midi, ev):
    individual_latched(app, midi, ev, [("Blue", [(1, 1)]), ("Red", [(8, 1)])],
                       [("Blue", None, ["Right"]), ("Red", None, ["Left"])],
                       {(8, 1): "Blue", (1, 1): "Red"}, "Blue is at column 8, row 1 and Red at column 1, row 1",
                       kind_name="Rotate", extra=lambda: count_is(ev, app, 2))


@check("transform-90")
@evidence
def transform_90(app, midi, ev):
    app.page("Transform")
    setting(app, "Overlap", "Delete")
    receive(app)
    draw(app, "Blue", (1, 1))
    draw(app, "Red", (2, 1))
    setting(app, "Mode", "Individual")
    setting(app, "Latch", "On")
    press(app, "Right")
    clocks(midi, 48)
    app.wait(frames=3)
    grid_is(ev, app, {(2, 1): "Red"}, "Red is still at column 2, row 1; Blue is gone")
    count_is(ev, app, 1)


@check("transform-91")
@evidence
def transform_91(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    kind(app, "Flip")
    ev.equal(setting_value(app, "Mode"), "Simple", "Mode shows Simple")
    ev.equal(lit_circles(app), COLOURS, "all four circles are lit")


@check("transform-92")
@evidence
def transform_92(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    kind(app, "Flip")
    kind(app, "Shift")
    ev.equal(setting_value(app, "Mode"), "Individual", "Mode shows Individual")
    ev.equal(lit_circles(app), ["Blue"], "only the Blue circle is lit")


@check("transform-93")
@evidence
def transform_93(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    kind(app, "Swap")
    ev.equal(setting_value(app, "Mode"), "Simple", "Mode shows Simple")
    seg = app.one(name="TransformModeSeg")
    label = app.one(text="Mode", within={"name": "TransformModeField"})
    ev.equal((seg["enabled"], label["enabled"]), (False, False), "Mode is dimmed with its label")
    app.click(text="Individual", within={"name": "TransformModeSeg"})
    app.wait(frames=3)
    ev.equal(setting_value(app, "Mode"), "Simple", "neither option can be pressed (Individual clicked: Mode still Simple)")
    ev.equal(lit_circles(app), COLOURS, "all four circles are lit")


@check("transform-94")
@evidence
def transform_94(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 1))
    draw(app, "Green", (4, 1))
    setting(app, "Mode", "Individual")
    kind(app, "Swap")
    press(app, "Up")
    grid_is(ev, app, {(1, 1): "Green", (4, 1): "Blue"}, "column 1, row 1 is Green and column 4, row 1 Blue")


@check("transform-95")
@evidence
def transform_95(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    setting(app, "Mode", "Individual")
    ev.equal(lit_dirs(app), [], "no direction is lit (Blue has none of its own in Individual mode)")


@check("transform-96")
@evidence
def transform_96(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    setting(app, "Mode", "Individual")
    setting(app, "Mode", "Simple")
    ev.equal(lit_dirs(app), ["Right"], "Right ► is lit")


# ---- mac-transform-latch ----

@check("transform-97")
@evidence
def transform_97(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    ev.equal(setting_value(app, "Latch"), "On", "Latch shows On")
    is_amber, bg = amber(app, "LatchSeg", "On")
    ev.expect(is_amber, "… lit amber", "On's background %s" % bg)


@check("transform-98")
@evidence
def transform_98(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    after_beat(app)
    press(app, "Right")
    ev.equal(lit_dirs(app), ["Right"], "Right ► is lit")
    grid_is(ev, app, {(4, 4): "Blue"}, "Blue is still at column 4, row 4 straight after the press")


def latched_run(app, bpm, rate, seconds, start=(1, 4)):
    """Draw Blue, set the Tempo (and Rate), Latch On, Right ►; then Blue's column at each change while watching."""
    app.page("Transform")
    draw(app, "Blue", start)
    set_tempo(app, bpm)
    if rate:
        setting(app, "Rate", rate)
    setting(app, "Latch", "On")
    press(app, "Right")
    return watch(app, seconds, lambda: blue_column(app, start[1]))


def moves(changes):
    return ", ".join("column %s at %.1f s" % (v, t) for t, v in changes)


def one_column_steps(changes):
    values = [v for _, v in changes]
    return all(isinstance(a, int) and isinstance(b, int) and b - a == 1 for a, b in zip(values, values[1:]))


@check("transform-99")
@evidence
def transform_99(app, midi, ev):
    changes = latched_run(app, 30, None, 7)
    regular, gaps = steady_steps(changes, 2.0)
    ev.expect(len(changes) >= 4 and one_column_steps(changes) and regular,
              "Blue moves one column right every 2 s (every beat)", "%s; gaps %s" % (moves(changes), gaps))


@check("transform-100")
@evidence
def transform_100(app, midi, ev):
    changes = latched_run(app, 30, "2", 10)
    regular, gaps = steady_steps(changes, 4.0)
    first = changes[1][0] if len(changes) > 1 else None
    ev.expect(first is not None and 2.0 - 0.3 <= first <= 4.0 + 0.3,
              "Blue first moves on the second beat after the press (2 to 4 s after it)",
              "first move %s s after the press" % first)
    ev.expect(len(changes) >= 3 and one_column_steps(changes) and regular, "then one column every 4 s",
              "%s; gaps %s" % (moves(changes), gaps))


@check("transform-101")
@evidence
def transform_101(app, midi, ev):
    changes = latched_run(app, 120, "4", 5)
    regular, gaps = steady_steps(changes, 2.0)
    ev.expect(len(changes) >= 3 and one_column_steps(changes) and regular,
              "Blue moves one column every 2 s (every fourth beat at 120 BPM)", "%s; gaps %s" % (moves(changes), gaps))


@check("transform-102")
@evidence
def transform_102(app, midi, ev):
    changes = latched_run(app, 240, "8", 5)
    regular, gaps = steady_steps(changes, 2.0)
    ev.expect(len(changes) >= 3 and one_column_steps(changes) and regular,
              "Blue moves one column every 2 s (every eighth beat at 240 BPM)", "%s; gaps %s" % (moves(changes), gaps))


@check("transform-103")
@evidence
def transform_103(app, midi, ev):
    changes = latched_run(app, 480, "16", 5)
    regular, gaps = steady_steps(changes, 2.0)
    ev.expect(len(changes) >= 3 and one_column_steps(changes) and regular,
              "Blue moves one column every 2 s (every sixteenth beat at 480 BPM)", "%s; gaps %s" % (moves(changes), gaps))


@check("transform-104")
@evidence
def transform_104(app, midi, ev):
    changes = latched_run(app, 30, "Off", 5)
    ev.expect(len(changes) == 1 and changes[0][1] == 1, "Blue is still at column 1, row 4", moves(changes))
    ev.equal(lit_dirs(app), ["Right"], "Right ► is lit")
    ev.equal(next_in(app), "-", "Next in shows “-”")


def rate4_pressed(app):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Rate", "4")
    setting(app, "Latch", "On")
    after_beat(app)
    press(app, "Right")


@check("transform-105")
@evidence
def transform_105(app, midi, ev):
    rate4_pressed(app)
    ev.equal(next_in(app), "4 beats", "Next in shows “4 beats”")


@check("transform-106")
@evidence
def transform_106(app, midi, ev):
    rate4_pressed(app)
    seen = watch(app, 9, lambda: (next_in(app), blue_column(app, 4)))
    shown_values = [(t, v[0]) for t, v in seen]
    ins = [v for _, v in shown_values]
    moved = [t for (t, v), (_, w) in zip(seen[1:], seen) if v[1] != w[1]]
    one = [t for t, v in shown_values if v == "1 beat"]
    times = {}
    for t, v in shown_values:    # the first time each shows (a dict comprehension kept the last, from the next cycle)
        if v in ("3 beats", "2 beats", "1 beat"):
            times.setdefault(v, t)
    # "4 beats" shows from the press to the first beat, which can come at once
    order_ok = [v for v in ins if v != "4 beats"][:3] == ["3 beats", "2 beats", "1 beat"]
    gaps = [round(times[b] - times[a], 2) for a, b in (("3 beats", "2 beats"), ("2 beats", "1 beat")) if a in times and b in times]
    ev.expect(order_ok and len(gaps) == 2 and all(abs(g - 2.0) <= 0.25 for g in gaps),
              "Next in shows “3 beats”, “2 beats” and “1 beat” in turn, 2 s apart",
              "; ".join("%s at %.1f s" % (v, t) for t, v in shown_values) + "; gaps %s" % gaps)
    ev.expect(moved and one and abs(moved[0] - one[0] - 2.0) <= 0.25,
              "Blue moves on the beat after “1 beat”",
              "“1 beat” at %s s, Blue moved at %s s" % (one[0] if one else None, moved[0] if moved else None))


@check("transform-107")
@evidence
def transform_107(app, midi, ev):
    rate4_pressed(app)
    until = time.time() + 10
    while blue_column(app, 4) != 2 and time.time() < until:
        time.sleep(0.02)
    app.wait(frames=3)
    ev.equal(blue_column(app, 4), 2, "(Blue moved to column 2, row 4)")
    ev.equal(next_in(app), "4 beats", "Next in shows “4 beats”")


@check("transform-108")
@evidence
def transform_108(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    ev.equal(next_in(app), "-", "Next in shows “-”")


@check("transform-109")
@evidence
def transform_109(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    ev.equal(next_in(app), "-", "Next in shows “-”")


@check("transform-110")
@evidence
def transform_110(app, midi, ev):
    app.page("Transform")
    set_tempo(app, 30)
    setting(app, "Rate", "4")
    setting(app, "Latch", "On")
    app.wait(seconds=4.2)
    press(app, "Right")
    ev.equal(next_in(app), "4 beats", "Next in shows “4 beats” (not “2 beats”)")


@check("transform-111")
@evidence
def transform_111(app, midi, ev):
    app.page("Transform")
    set_tempo(app, 30)
    setting(app, "Rate", "4")
    setting(app, "Latch", "On")
    press(app, "Right")
    app.wait(seconds=4.2)
    before = next_in(app)
    setting(app, "Latch", "Off")
    setting(app, "Latch", "On")
    after_beat(app)
    press(app, "Right")
    ev.equal(next_in(app), "4 beats", "Next in shows “4 beats”")
    ev.note("Next in before Latch › Off: %s" % before)


@check("transform-112")
@evidence
def transform_112(app, midi, ev):
    app.page("Transform")
    set_tempo(app, 30)
    setting(app, "Rate", "16")
    setting(app, "Latch", "On")
    press(app, "Right")
    got = wait_readout(app, "NEXT IN", "11 beats", timeout=14)
    ev.equal(got, "11 beats", "(Next in came to “11 beats”)")
    setting(app, "Rate", "4")
    ev.equal(next_in(app), "3 beats", "Next in shows “3 beats”")


@check("transform-113")
@evidence
def transform_113(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    press(app, "Left")
    ev.equal(lit_dirs(app), ["Left"], "◀ Left is lit and Right ► isn't")


@check("transform-114")
@evidence
def transform_114(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Up")
    press(app, "Down")
    ev.equal(lit_dirs(app), ["Down"], "▼ Down is lit and ▲ Up isn't")


@check("transform-115")
@evidence
def transform_115(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    press(app, "Right", times=2)
    ev.equal(lit_dirs(app), [], "Right ► isn't lit")
    changes = watch(app, 5, lambda: blue_column(app, 4))
    ev.expect(len(changes) == 1, "Blue doesn't move after the second press", moves(changes))


@check("transform-116")
@evidence
def transform_116(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    app.press(name="DirRight")
    app.wait(seconds=1.0)
    app.release(name="DirRight")
    app.wait(frames=3)
    ev.equal(lit_dirs(app), ["Right"], "Right ► is lit (pressed once, not toggled on and off)")


def latch_then(app, after):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    press(app, "Right")
    after()
    return watch(app, 5, lambda: blue_column(app, 4))


@check("transform-117")
@evidence
def transform_117(app, midi, ev):
    changes = latch_then(app, lambda: setting(app, "Latch", "Off"))
    ev.equal(lit_dirs(app), [], "no direction is lit")
    ev.expect(len(changes) == 1, "Blue doesn't move after Latch › Off", moves(changes))


@check("transform-118")
@evidence
def transform_118(app, midi, ev):
    def off_on():
        setting(app, "Latch", "Off")
        setting(app, "Latch", "On")
    changes = latch_then(app, off_on)
    ev.equal(lit_dirs(app), [], "no direction is lit")
    ev.expect(len(changes) == 1, "Blue doesn't move after Latch › Off", moves(changes))


@check("transform-119")
@evidence
def transform_119(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    setting(app, "Mode", "Individual")
    press(app, "Left")
    setting(app, "Latch", "Off")
    setting(app, "Latch", "On")
    setting(app, "Mode", "Simple")
    ev.equal(lit_dirs(app), [], "no direction is lit")


@check("transform-120")
@evidence
def transform_120(app, midi, ev):
    app.page("Transform")
    receive(app)
    draw(app, "Red", (1, 4))
    setting(app, "Mode", "Individual")
    setting(app, "Latch", "On")
    circle(app, "Red")
    press(app, "Right")
    circle(app, "Blue")
    setting(app, "Latch", "Off")
    setting(app, "Latch", "On")
    clocks(midi, 50)
    app.wait(frames=3)
    grid_is(ev, app, {(1, 4): "Red"}, "Red is still at column 1, row 4")


@check("transform-121")
@evidence
def transform_121(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    setting(app, "Latch", "On")
    circle(app, "Red")
    press(app, "Right")
    circle(app, "Blue")
    setting(app, "Latch", "Off")
    setting(app, "Latch", "On")
    circle(app, "Red")
    ev.equal(lit_dirs(app), [], "no direction is lit")


@check("transform-122")
@evidence
def transform_122(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    kind(app, "Flip")
    ev.equal(setting_value(app, "Latch"), "Off", "Latch shows Off (Flip's own)")


@check("transform-123")
@evidence
def transform_123(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    kind(app, "Flip")
    kind(app, "Shift")
    ev.equal(setting_value(app, "Latch"), "On", "Latch shows On")
    ev.equal(lit_dirs(app), ["Right"], "Right ► is lit")


@check("transform-124")
@evidence
def transform_124(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    press(app, "Right")
    kind(app, "Flip")
    seen = watch(app, 5, lambda: (blue_column(app, 4), next_in(app)))
    columns = [(t, v[0]) for t, v in seen]
    columns = [x for i, x in enumerate(columns) if i == 0 or x[1] != columns[i - 1][1]]
    regular, gaps = steady_steps(columns, 2.0)
    ev.expect(len(columns) >= 3 and one_column_steps(columns) and regular,
              "Blue keeps moving one column right every 2 s", "%s; gaps %s" % (moves(columns), gaps))
    ins = sorted(set(v[1] for _, v in seen))
    ev.equal(ins, ["1 beat"], "Next in keeps counting the beats to Shift's next step (at Rate Beat: “1 beat”)")


@check("transform-125")
@evidence
def transform_125(app, midi, ev):
    app.page("Transform")
    receive(app)
    draw(app, "Blue", (1, 1))
    setting(app, "Latch", "On")
    press(app, "Right")
    kind(app, "Flip")
    setting(app, "Latch", "On")
    press(app, "Up")
    before = emitters(app)
    came = clock_until(midi, changed_from(app, before))
    app.wait(frames=3)
    ev.expect(came, "(the grid changed once Clock arrived)", fmt(shown(app)))
    grid_is(ev, app, {(2, 8): "Blue"}, "Blue is at column 2, row 8 (shifted right, then flipped top to bottom)")


@check("transform-126")
@evidence
def transform_126(app, midi, ev):
    app.page("Transform")
    set_tempo(app, 30)
    setting(app, "Rate", "16")
    setting(app, "Latch", "On")
    press(app, "Right")
    kind(app, "Flip")
    setting(app, "Rate", "2")
    setting(app, "Latch", "On")
    press(app, "Up")
    ev.equal(next_in(app), "2 beats", "Next in shows “2 beats”")


@check("transform-127")
@evidence
def transform_127(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    press(app, "Right")
    app.page("Compose")
    changes = watch(app, 5, lambda: blue_column(app, 4))
    regular, gaps = steady_steps(changes, 2.0)
    ev.expect(len(changes) >= 3 and one_column_steps(changes) and regular,
              "Blue keeps moving one column right every 2 s", "%s; gaps %s" % (moves(changes), gaps))
    ev.note("read from the frame (common.emitters); the grid shows the same on Compose")


@check("transform-128")
@evidence
def transform_128(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    setting(app, "Latch", "On")
    press(app, "Right")
    app.key("space")
    app.wait(frames=4)
    ev.equal(setting_value(app, "Latch"), "Off", "Latch shows Off")
    ev.equal(lit_dirs(app), [], "no direction is lit")


@check("transform-129")
@evidence
def transform_129(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    setting(app, "Latch", "On")
    press(app, "Right")
    kind(app, "Flip")
    app.key("space")
    app.wait(frames=3)
    app.key("b")
    app.wait(frames=4)
    kind(app, "Shift")
    ev.equal(setting_value(app, "Latch"), "Off", "Latch shows Off")
    ev.equal(lit_dirs(app), [], "no direction is lit")


@check("transform-130")
@evidence
def transform_130(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    press(app, "Right")
    app.key("space")
    app.wait(frames=3)
    app.key("b")
    app.wait(frames=4)
    changes = watch(app, 5, lambda: blue_column(app, 4))
    ev.expect(len(changes) == 1, "Blue doesn't move after Stop", moves(changes))


@check("transform-131")
@evidence
def transform_131(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    load(app, "Pattern.mid", settle=lambda: app.readouts().get("FRAME", "").endswith("/ 8"))
    app.page("Transform")
    ev.equal(setting_value(app, "Latch"), "Off", "Latch shows Off")
    ev.equal(lit_dirs(app), [], "no direction is lit")
    ev.note("after Load: Frame %s" % app.readouts().get("FRAME"))


@check("transform-132")
@evidence
def transform_132(app, midi, ev):
    app.page("Transform")
    receive(app)
    draw(app, "Blue", (1, 4))
    setting(app, "Latch", "On")
    press(app, "Right")
    app.wait(seconds=3)
    grid_is(ev, app, {(1, 4): "Blue"}, "Blue is still at column 1, row 4")


@check("transform-133")
@evidence
def transform_133(app, midi, ev):
    app.page("Transform")
    receive(app)
    draw(app, "Blue", (1, 4))
    setting(app, "Latch", "On")
    press(app, "Right")
    t0 = midi.clock(SENDER, bpm=120, beats=4)   # 96 Clocks, 20.8 ms apart
    pulse = 60.0 / 120 / 24
    start = time.time()
    seen = watch(app, 96 * pulse + 0.6, lambda: blue_column(app, 4))
    app.wait(frames=3)
    # pulse k (from 1) goes about (k - 1) pulses after the first: steps on pulses 1, 25, 49 and 73
    steps = [t for t, _ in seen[1:]]
    gaps = [round(b - a, 2) for a, b in zip(steps, steps[1:])]
    ev.expect(one_column_steps(seen) and len(steps) == 4 and all(abs(g - 24 * pulse) <= 0.1 for g in gaps),
              "Blue moves one column right every 24 Clocks", "%s; gaps %s s (24 Clocks = 0.5 s)" % (moves(seen), gaps))
    grid_is(ev, app, {(5, 4): "Blue"}, "four steps in all, to column 5, row 4")


# ---- mac-transform-settings ----

def settings_now(app):
    return {name: setting_value(app, name) for name in ("Mode", "Rate", "Latch", "Wrap", "Overlap", "Rec results")}


@check("transform-134")
@evidence
def transform_134(app, midi, ev):
    app.page("Transform")
    ev.equal(setting_value(app, "Transform"), "Shift", "Transform shows Shift")
    ev.equal(settings_now(app), {"Mode": "Simple", "Rate": "Beat", "Latch": "Off", "Wrap": "Off", "Overlap": "Under",
                                 "Rec results": "Off"},
             "Settings shows Mode Simple, Rate Beat, Latch Off, Wrap Off, Overlap Under, Rec results Off")
    ev.equal(lit_dirs(app), [], "no direction is lit")
    ev.equal(random_box(app), (0, "0"), "Random count shows 0 (slider, value box)")


@check("transform-135")
@evidence
def transform_135(app, midi, ev):
    app.page("Transform")
    setting(app, "Wrap", "On")    # with Shift: the other types dim it
    kind(app, "Flip")
    setting(app, "Mode", "Individual")
    setting(app, "Rate", "4")
    app.restart()
    app.page("Transform")
    ev.equal(setting_value(app, "Transform"), "Shift", "Transform shows Shift")
    now = settings_now(app)
    now.pop("Overlap")   # that one is remembered (overlap-38)
    now.pop("Rec results")
    ev.equal(now, {"Mode": "Simple", "Rate": "Beat", "Latch": "Off", "Wrap": "Off"},
             "Settings shows Mode Simple, Rate Beat, Latch Off, Wrap Off")


@check("transform-136")
@evidence
def transform_136(app, midi, ev):
    app.page("Transform")
    kind(app, "Rotate")
    lit_types = [e.get("text") for e in app.find(cls="seg-opt", within={"name": "TransformTypeSeg"})
                 if "seg-opt--on" in e["cls"].split()]
    ev.equal(lit_types, ["Rotate"], "Rotate is lit in Transform and Shift isn't")


@check("transform-137")
@evidence
def transform_137(app, midi, ev):
    app.page("Transform")
    setting(app, "Wrap", "On")
    ev.equal(setting_value(app, "Wrap"), "On", "Wrap shows On")
    is_amber, bg = amber(app, "WrapSeg", "On")
    ev.expect(is_amber, "… lit amber", "On's background %s" % bg)


@check("transform-138")
@evidence
def transform_138(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (8, 4))
    setting(app, "Wrap", "On")
    setting(app, "Wrap", "Off")
    press(app, "Right")
    grid_is(ev, app, {}, "the grid is empty")


@check("transform-139")
@evidence
def transform_139(app, midi, ev):
    app.page("Transform")
    setting(app, "Wrap", "On")
    kind(app, "Flip")
    ev.equal((setting_value(app, "Wrap"), app.one(name="WrapSeg")["enabled"]), ("On", False),
             "Wrap still shows On, and it's dimmed: only Shift wraps")


def reset_all(app, watch_message=False):
    r = app.click(name="TransformReset", watch=["Message"] if watch_message else None,
                  watchFrames=8 if watch_message else None)
    app.wait(frames=3)
    return (r.get("watched") or {}).get("Message", [])


@check("transform-140")
@evidence
def transform_140(app, midi, ev):
    app.page("Transform")
    setting(app, "Latch", "On")
    press(app, "Right")
    reset_all(app)
    ev.equal(setting_value(app, "Latch"), "Off", "Latch shows Off")
    ev.equal(lit_dirs(app), [], "no direction is lit")
    ev.equal(next_in(app), "-", "Next in shows “-”")


@check("transform-141")
@evidence
def transform_141(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (1, 4))
    set_tempo(app, 30)
    setting(app, "Latch", "On")
    press(app, "Right")
    kind(app, "Flip")
    reset_all(app)
    changes = watch(app, 5, lambda: blue_column(app, 4))
    ev.expect(len(changes) == 1, "Blue doesn't move after Reset all", moves(changes))


@check("transform-142")
@evidence
def transform_142(app, midi, ev):
    app.page("Transform")
    setting(app, "Rate", "16")
    reset_all(app)
    ev.equal(setting_value(app, "Rate"), "Beat", "Rate shows Beat")


@check("transform-143")
@evidence
def transform_143(app, midi, ev):
    app.page("Transform")
    setting(app, "Rate", "4")
    kind(app, "Flip")
    reset_all(app)
    kind(app, "Shift")
    ev.equal(setting_value(app, "Rate"), "Beat", "Rate shows Beat")


@check("transform-144")
@evidence
def transform_144(app, midi, ev):
    app.page("Transform")
    setting(app, "Wrap", "On")
    reset_all(app)
    ev.equal(setting_value(app, "Wrap"), "Off", "Wrap shows Off")


@check("transform-145")
@evidence
def transform_145(app, midi, ev):
    app.page("Transform")
    kind(app, "Random")
    press(app, "Up", times=3)
    reset_all(app)
    seen = press(app, "Up", watch=True)
    ev.expect(said(seen, "Random: 2 at a time"), "the message line shows “Random: 2 at a time”", seen)


@check("transform-146")
@evidence
def transform_146(app, midi, ev):
    app.page("Transform")
    circle(app, "Red", "Green")
    reset_all(app)
    ev.equal(lit_circles(app), COLOURS, "all four circles are lit")


@check("transform-147")
@evidence
def transform_147(app, midi, ev):
    app.page("Transform")
    setting(app, "Mode", "Individual")
    reset_all(app)
    ev.equal(setting_value(app, "Mode"), "Individual", "Mode still shows Individual")


@check("transform-149")
@evidence
def transform_149(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    kind(app, "Rotate")
    reset_all(app)
    ev.equal(setting_value(app, "Transform"), "Rotate", "Transform shows Rotate")
    grid_is(ev, app, {(4, 4): "Blue"}, "Blue is still at column 4, row 4")


@check("transform-150")
@evidence
def transform_150(app, midi, ev):
    app.page("Transform")
    seen = reset_all(app, watch_message=True)
    ev.expect(said(seen, "Transforms reset") or app.status() == "Transforms reset",
              "the message line shows “Transforms reset”", seen or app.status())


LOCKED = ["TransformTypeSeg", "TransformBlue", "TransformRed", "TransformYellow", "TransformGreen", "TransformModeSeg",
          "RateSeg", "LatchSeg", "WrapSeg", "OverlapSeg", "RecResultsSeg", "DirUp", "DirDown", "DirLeft", "DirRight", "RandomCount",
          "TransformReset"]
TEMPO = ["BpmMinus", "BpmPlus", "BpmSlider", "Tap", "ClickSeg"]


def page_enabled(app):
    """Each Transform control's enabled state, read at once (one tree of the page)."""
    found = {}
    for e in app.tree(within={"name": "PageTransform"}):
        if e.get("name") in LOCKED + TEMPO and e["name"] not in found:
            found[e["name"]] = e["enabled"]
    return found


def locked(found):
    return [n for n in LOCKED if found.get(n) is not False]


@check("transform-151")
@evidence
def transform_151(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    app.key("space")
    app.wait(frames=2)
    found = page_enabled(app)
    state = app.get("FrameSequenceManager:State")
    ev.expect(not locked(found), "Transform, Colours taking part, Settings (Mode, Rate, Latch, Wrap, Overlap, Rec results), "
              "Direction, Random count and Reset all are dimmed and can't be pressed",
              "still enabled: %r (sequencer %s)" % (locked(found), state))
    ev.expect(all(found.get(n) for n in TEMPO), "Tempo can still be used",
              {n: found.get(n) for n in TEMPO})


@check("transform-152")
@evidence
def transform_152(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    app.key("space")
    app.key("space")
    app.wait(frames=4)
    found = page_enabled(app)
    state = app.get("FrameSequenceManager:State")
    ev.expect(not locked(found), "Transform, Colours taking part, Settings, Direction, Random count and Reset all are dimmed",
              "still enabled: %r (sequencer %s)" % (locked(found), state))


@check("transform-153")
@evidence
def transform_153(app, midi, ev):
    app.page("Transform")
    draw(app, "Blue", (4, 4))
    app.key("space")
    app.wait(frames=2)
    app.key("b")
    app.wait(frames=4)
    found = page_enabled(app)
    off = [n for n in LOCKED if not found.get(n)]
    ev.expect(not off, "Transform, Colours taking part, Settings, Direction, Random count and Reset all can be pressed again",
              "still dimmed: %r" % off)


@check("transform-154")
@evidence
def transform_154(app, midi, ev):
    sender_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Now")
    app.click(name="RecordTransport")
    app.wait(frames=6)
    status = app.text("RecordStatusTitle")
    app.page("Transform")
    found = page_enabled(app)
    ev.note("Record › Status before opening Transform: %s" % status)
    ev.expect(not locked(found), "Transform, Colours taking part, Settings, Direction, Random count and Reset all are dimmed",
              "still enabled: %r" % locked(found))


@check("transform-155")
@evidence
def transform_155(app, midi, ev):
    sender_in(app)
    app.page("Record")
    app.seg("RecordTriggerSeg", "Start")
    app.click(name="RecordTransport")
    app.wait(frames=6)
    status = app.text("RecordStatusTitle")
    app.page("Transform")
    found = page_enabled(app)
    off = [n for n in LOCKED if not found.get(n)]
    ev.expect(not off, "Transform, Colours taking part, Settings, Direction, Random count and Reset all can be pressed",
              "dimmed: %r" % off)
    ev.note("Record › Status: %s" % status)
