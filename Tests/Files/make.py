"""Makes the test plan's files (Docs/test-plan, "Test files") in this folder:

    python3 Tests/Files/make.py

Pattern.mid and TransformEvents.mid are written in the app's format 2 exactly as MidiTransformService writes it (one track,
96 ticks a beat, the format marker, then the canvas, loop range and Sound values at time 0, then each frame: its marker,
a clear-all per colour, its start emitters, and FRAME_EVENTS with its events). The others are variations of Pattern.mid
and files the app must refuse. showreel.mid and pacman.mid are copied from the 1.x demos.
"""

import os
import shutil
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
DEMOS = os.path.expanduser("~/Documents/Tempera/NewDemos")

BLUE, RED, YELLOW, GREEN = range(4)


def cell(column, row):
    """Column and row 1–8 from the top left, as the plan names cells."""
    return (column - 1) * 8 + (row - 1)


# ---- the two files' contents, as frames ----

class Frame:
    def __init__(self, start, events=()):
        self.start = start            # [(colour, cell)]
        self.events = list(events)    # (tick, kind, ...): place colour cell / remove cell / on note vel / off note / cc n v


PATTERN = dict(bpm=90, canvas=4, loop=(2, 4), sound=[(40, 100), (24, 80), (30, 90)], frames=[
    Frame([(BLUE, cell(1, 1)), (RED, cell(2, 1))]),
    Frame([(BLUE, cell(1, 1))], [(0, "on", 60, 100), (24, "place", YELLOW, cell(4, 4)), (48, "off", 60),
                                 (72, "remove", cell(4, 4))]),
    Frame([(BLUE, cell(1, 1))], [(0, "cc", 40, 40), (48, "place", RED, cell(2, 3)), (72, "remove", cell(1, 1))]),
    Frame([(GREEN, cell(8, 8))]),
    Frame([(BLUE, cell(5, 1))], [(0, "on", 64, 90), (48, "off", 64)]),
    Frame([(YELLOW, cell(6, 1))], [(0, "on", 67, 80)]),
    Frame([(RED, cell(7, 1))], [(0, "cc", 24, 100)]),
    Frame([(BLUE, cell(8, 1))], [(0, "off", 67)]),
])

TRANSFORM_EVENTS = dict(bpm=30, canvas=-1, loop=None, sound=[], frames=[
    Frame([(BLUE, cell(1, 1)), (RED, cell(7, 8))],
          [(0, "on", 60, 100), (0, "cc", 24, 100), (24, "place", YELLOW, cell(2, 3)), (48, "remove", cell(1, 1)),
           (72, "place", GREEN, cell(8, 1)), (90, "off", 60)]),
])


# ---- MIDI writing ----

def var_len(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.insert(0, (n & 0x7F) | 0x80)
        n >>= 7
    return bytes(out)


def meta(kind, data):
    return bytes([0xFF, kind]) + var_len(len(data)) + data


def marker(text):
    return meta(0x06, text.encode("ascii"))


def tempo(bpm):
    return meta(0x51, (60_000_000 // bpm).to_bytes(3, "big"))


def cc(n, v, ch=0):
    return bytes([0xB0 | ch, n, v])


def track(events):
    """events: [(time, bytes)] in order; written with delta times (the order on one tick is kept)."""
    body, previous = b"", 0
    for t, data in events:
        body += var_len(t - previous) + data
        previous = t
    body += var_len(0) + b"\xFF\x2F\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + body


def midi_file(tracks, tpqn, fmt=None):
    fmt = (0 if len(tracks) == 1 else 1) if fmt is None else fmt
    return b"MThd" + struct.pack(">IHHH", 6, fmt, len(tracks), tpqn) + b"".join(tracks)


def format2(spec, tpqn=96, bpm=None):
    """The file's events as (time, bytes, is_marker), in the order the app writes them; tempo first."""
    k = tpqn // 96
    out = [(0, tempo(bpm or spec["bpm"]), True), (0, marker("TEMPERAMENTAL_FORMAT_2"), True)]
    if spec["canvas"] >= 0:
        out.append((0, bytes([0xC0, spec["canvas"]]), False))
    if spec["loop"]:
        out.append((0, marker("LOOP_RANGE_%d_%d" % spec["loop"]), True))
    for n, v in spec["sound"]:
        out.append((0, cc(n, v), False))
    frames = spec["frames"]
    for i, f in enumerate(frames):
        t = i * tpqn
        out.append((t, marker("START_FRAME_NO_%d" % (i + 1)), True))
        for colour in range(4):
            out += [(t, cc(10, colour), False), (t, cc(12, 64), False)]
        for colour in range(4):
            cells = sorted(c for col, c in f.start if col == colour)
            if cells:
                out.append((t, cc(10, colour), False))
                out += [(t, cc(11, c), False) for c in cells]
        if not f.events:
            continue
        out.append((t, marker("FRAME_EVENTS"), True))
        for e in sorted(f.events, key=lambda e: e[0]):
            et = t + e[0] * k
            if e[1] == "place":
                out += [(et, cc(10, e[2]), False), (et, cc(11, e[3]), False)]
            elif e[1] == "remove":
                out.append((et, cc(12, e[2]), False))
            elif e[1] == "on":
                out.append((et, bytes([0x90, e[2], e[3]]), False))
            elif e[1] == "off":
                out.append((et, bytes([0x80, e[2], 0]), False))
            elif e[1] == "cc":
                out.append((et, cc(e[2], e[3]), False))
    out.append((len(frames) * tpqn, marker("END_SEQ"), True))
    return out


def write(name, data):
    with open(os.path.join(HERE, name), "wb") as f:
        f.write(data)
    print("%-20s %6d bytes" % (name, len(data)))


def main():
    pattern = format2(PATTERN)
    pattern_file = midi_file([track([(t, d) for t, d, _ in pattern])], 96)
    write("Pattern.mid", pattern_file)
    # the same file cut short, as a download or a full disk leaves one
    write("Damaged.mid", pattern_file[:400])
    write("TransformEvents.mid", midi_file([track([(t, d) for t, d, _ in format2(TRANSFORM_EVENTS)])], 96))
    # as a DAW would save it again: 480 ticks a beat, same order
    write("Resaved480.mid", midi_file([track([(t, d) for t, d, _ in format2(PATTERN, tpqn=480)])], 480))
    # markers (and the tempo) in one track, the controls, program and notes in another
    write("SplitTracks.mid", midi_file([track([(t, d) for t, d, m in pattern if m]),
                                        track([(t, d) for t, d, m in pattern if not m])], 96))
    write("Fast.mid", midi_file([track([(t, d) for t, d, _ in format2(PATTERN, bpm=1200)])], 96))
    write("Slow.mid", midi_file([track([(t, d) for t, d, _ in format2(PATTERN, bpm=5)])], 96))
    # a 2.0 file with a tempo and no frames
    write("NoFrames.mid", midi_file([track([(0, tempo(120)), (0, marker("TEMPERAMENTAL_FORMAT_2")),
                                            (0, marker("END_SEQ"))])], 96))
    # an ordinary song: no marker and no clear-all, but CC 10 (pan) and CC 11 (expression), as songs have, then notes
    song = [(0, tempo(120)), (0, meta(0x03, b"Song")), (0, bytes([0xC0, 0])), (0, cc(7, 100)), (0, cc(10, 3)),
            (0, cc(11, 40))]
    t = 0
    for i, note in enumerate([60, 62, 64, 65, 67, 69, 71, 72] * 2):
        song += [(t, bytes([0x90, note, 90])), (t + 90, bytes([0x80, note, 0]))]
        if i % 4 == 0:
            song.append((t + 90, cc(11, 20 + i)))
        t += 96
    write("Song.mid", midi_file([track([(0, tempo(120))]), track(sorted(song[1:], key=lambda e: e[0]))], 96))
    with open(os.path.join(HERE, "NotMidi.mid"), "w") as f:
        f.write("This is a text file with a .mid name, not a MIDI file.\n")
    print("NotMidi.mid")
    for name in ("showreel.mid", "pacman.mid"):
        shutil.copyfile(os.path.join(DEMOS, name), os.path.join(HERE, name))
        print("%-20s copied from %s" % (name, DEMOS))


if __name__ == "__main__":
    main()
