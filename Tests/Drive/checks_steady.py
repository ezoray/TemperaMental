"""What should hold still: the grid's place as the window is resized, and the BPM shown while another device's clock is
followed (draft Docs/test-plan/drafts/steady.json). Window helpers in checks_global.py, clock helpers in checks_play_clock.py.
"""

import time

from checks_global import content, move, resize, screens
from checks_play import bpm, watched
from checks_play_clock import out_monitor, receive
from drive import SENDER, now_ns
from plan import check

S = 1_000_000_000


# ---- the grid ----

EIGHT_BY_FIVE = ((1360, 850), (1352, 845), (1344, 840), (1312, 820), (1280, 800), (1200, 750), (1040, 650), (680, 425))
SIXTEEN_BY_NINE = ((1456, 819), (1440, 810), (1360, 765), (1280, 720), (1168, 657), (1040, 585), (880, 495), (720, 405))


def grid_holds_still(app, ev, sizes):
    """Resizes the window through sizes of one shape: the grid, and the column beside it, keep their share of the width."""
    vx, vy, _, _ = screens()["screens"][0]["visibleTL"]
    move(app, vx, vy)
    seen = []
    for size in sizes:
        resize(app, *size)
        if content(app) != size:
            ev.note("%d × %d doesn't fit this screen (the content came out at %d × %d), so it was left out" % (size + content(app)))
            continue
        across = app.send("ping")["panel"][0]
        seen.append((size, app.one(name="Grid")["rect"][2] / across * 1440, app.one(name="Right")["rect"][0] / across * 1440))
    grids, columns = [s[1] for s in seen], [s[2] for s in seen]
    text = ", ".join("%d × %d: grid %.1f, column at %.1f" % (s[0] + s[1:]) for s in seen) + " (of 1440 across)"
    # an edge sits on a whole pixel, which is up to 1.1 units here. The next size of grid would be 8 units more or less
    ev.expect(len(seen) >= 5 and max(grids) - min(grids) < 3,
              "At every size the grid takes the same share of the window's width", text)
    ev.expect(len(seen) >= 5 and max(columns) - min(columns) < 3,
              "The column beside it starts at the same share of the width", text)


@check("steady-1")
def steady_1(app, midi, ev):
    grid_holds_still(app, ev, EIGHT_BY_FIVE)


@check("steady-4")
def steady_4(app, midi, ev):
    grid_holds_still(app, ev, SIXTEEN_BY_NINE)


# ---- the BPM of the clock followed ----

def follow(app):
    out_monitor(app)
    receive(app)


def clock_run(midi, tempos, seconds):
    """Clock at one tempo after another, without a gap; the moment each of them ends (ns)."""
    t, ends = now_ns() + 50_000_000, []
    for tempo in tempos:
        step = int(round(60e9 / tempo / 24))
        count = int(seconds * S / step)
        midi.every(SENDER, t, step, count, 0xF8)
        t += step * count
        ends.append(t)
    return ends


def until(t):
    time.sleep(max(0.0, (t - now_ns()) / S))


@check("steady-2")
def steady_2(app, midi, ev):
    follow(app)
    tempos = (112, 72, 75, 47, 77, 80, 87, 117, 118.7)
    seen = []
    for tempo, end in zip(tempos, clock_run(midi, tempos, 3)):
        until(end - 200_000_000)
        seen.append(bpm(app))
    ev.equal(seen, [112, 72, 75, 47, 77, 80, 87, 117, 119],
             "At the end of each the BPM is the whole number nearest to the source's: 112, 72, 75, 47, 77, 80, 87, 117 and 119")


@check("steady-3")
def steady_3(app, midi, ev):
    follow(app)
    for tempo, end in zip((92.5, 120.5), clock_run(midi, (92.5, 120.5), 12)):
        until(end - 9 * S)
        shown = watched(app, 8, "BpmValue")["BpmValue"]
        ev.expect(len(shown) <= 2 and all(abs(int(s) - tempo) == 0.5 for s in shown),
                  "At %s BPM the number is one of the two beside it, and changes once at most" % tempo,
                  "shown over 8 seconds: %s" % ", ".join(shown))
