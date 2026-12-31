"""Works a TemperaMental drive build (Assets/Runtime/Scripts/Testing/TestDriver.cs, compiled in by the TM_DRIVE define)
and the MIDI helper (midi/tmmidi.c) that stands in for the Tempera and a MIDI monitor, for running the test plan's checks
(Docs/test-plan). Make both with Tests/Drive/build.sh.

    from drive import TemperaMental, Midi
    with Midi() as midi, TemperaMental(fresh=True) as app:
        app.choose("OutDevice", "TM Monitor")
        app.click(name="DrawBlue")
        app.click_cell(1, 1)
        print(midi.since(mark))

The build runs with a home folder of its own (HOME and CFFIXED_USER_HOME) and an identity of its own
(com.ezoray.TemperaMental.drive, set by build.sh), so the user's build and settings are never touched. It is opened in the
background (open -g), so it doesn't take the keyboard or come in front of the user's windows.

Every command returns the driver's "result" object and raises DriveError when the driver says it failed.
"""

import atexit
import json
import os
import queue
import shutil
import subprocess
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
BUILD = os.path.join(PROJECT, "Builds", "Drive", "TemperaMental.app")
HELPER = os.path.join(PROJECT, "Builds", "Drive", "tmmidi")
# Everything the build itself reads or writes (its home, the command folder, its log, pictures, test files it loads,
# files it saves) is kept outside ~/Documents: a newly signed app that opens anything there waits on macOS's privacy
# question ("would like to access files in your Documents folder"), which hung the first starts after each build.
WORK = os.path.expanduser("~/Library/Caches/com.ezoray.TemperaMental.drive")
DOMAIN = "com.ezoray.TemperaMental.drive"
FILES = os.path.join(PROJECT, "Tests", "Files")

# the ports the plan's terms name
MONITOR, MONITOR2, SENDER, KEYS = "TM Monitor", "TM Monitor 2", "TM Sender", "TM Keys"


class DriveError(Exception):
    pass


def now_ns():
    """The clock the helper stamps messages with (CLOCK_UPTIME_RAW)."""
    return time.clock_gettime_ns(time.CLOCK_UPTIME_RAW)


def spec(**kw):
    """An element as the driver names it: name, text, textHas, cls, type, within (another spec), index, at, dx, dy, hidden."""
    return {k: v for k, v in kw.items() if v is not None}


# ---- MIDI ----

def split_messages(data):
    """The bytes of one packet as separate MIDI messages."""
    out, i = [], 0
    while i < len(data):
        s = data[i]
        if s >= 0xF8:
            out.append([s]); i += 1; continue
        if s == 0xF0:
            j = data.index(0xF7, i) + 1 if 0xF7 in data[i:] else len(data)
            out.append(data[i:j]); i = j; continue
        n = {0x80: 3, 0x90: 3, 0xA0: 3, 0xB0: 3, 0xC0: 2, 0xD0: 2, 0xE0: 3}.get(s & 0xF0)
        if n is None:
            n = {0xF1: 2, 0xF2: 3, 0xF3: 2}.get(s, 1)
        out.append(data[i:i + n]); i += n
    return out


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(n):
    return "%s%d" % (NOTE_NAMES[n % 12], n // 12 - 1)


def describe(m):
    """One message as the plan writes it: "CC 11 = 8 ch1", "Note On 64 (E4) v90 ch1", "Clock", …"""
    s = m[0]
    if s < 0xF0:
        kind, ch = s & 0xF0, (s & 0x0F) + 1
        if kind == 0xB0:
            return "CC %d = %d ch%d" % (m[1], m[2], ch)
        if kind == 0x90 and m[2] > 0:
            return "Note On %d (%s) v%d ch%d" % (m[1], note_name(m[1]), m[2], ch)
        if kind in (0x80, 0x90):
            return "Note Off %d (%s) ch%d" % (m[1], note_name(m[1]), ch)
        if kind == 0xC0:
            return "Program %d ch%d" % (m[1], ch)
        return "%02X %s" % (s, " ".join("%d" % b for b in m[1:]))
    return {0xF8: "Clock", 0xFA: "Start", 0xFB: "Continue", 0xFC: "Stop", 0xFE: "Active Sensing", 0xFF: "Reset"}.get(
        s, "SPP %d" % (m[1] | m[2] << 7) if s == 0xF2 else " ".join("%02X" % b for b in m))


class Message:
    __slots__ = ("port", "t", "bytes")

    def __init__(self, port, t, data):
        self.port, self.t, self.bytes = port, t, data

    @property
    def text(self):
        return describe(self.bytes)

    def __repr__(self):
        return "%s @%d: %s" % (self.port, self.t, self.text)


class Midi:
    """The helper: virtual ports the app sees, what the app sends to them, and messages sent to the app."""

    def __init__(self, outputs=(MONITOR,), inputs=(SENDER, KEYS)):
        self.proc = subprocess.Popen([HELPER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.replies = queue.Queue()
        self.received = []
        self.lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()
        if not self._reply().startswith("ok"):
            raise DriveError("the MIDI helper didn't start")
        for name in outputs:
            self.output(name)
        for name in inputs:
            self.input(name)
        atexit.register(self.close)

    def _read(self):
        for line in self.proc.stdout:
            line = line.rstrip("\n")
            if line.startswith("R "):
                _, rest = line.split(" ", 1)
                # the port's name may hold spaces: the time is the first all-digit word after it
                words = rest.split(" ")
                k = next(i for i in range(1, len(words)) if words[i].isdigit() and len(words[i]) > 6)
                port, t = " ".join(words[:k]), int(words[k])
                data = [int(b, 16) for b in words[k + 1:]]
                with self.lock:
                    for m in split_messages(data):
                        self.received.append(Message(port, t, m))
            else:
                self.replies.put(line)

    def _reply(self, timeout=5):
        lines = []
        while True:
            line = self.replies.get(timeout=timeout)
            if line.startswith("ok") or line.startswith("err"):
                if line.startswith("err"):
                    raise DriveError("MIDI helper: " + line)
                return line if not lines else (line, lines)
            lines.append(line)

    def cmd(self, text):
        self.proc.stdin.write(text + "\n")
        self.proc.stdin.flush()
        return self._reply()

    def close(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.cmd("quit")
                self.proc.wait(2)
            except Exception:
                self.proc.kill()
        self.proc = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ports
    def output(self, name, gear=False):
        """A port the app sees as an output: everything sent to it is kept (since, messages). gear: one that looks like real
        gear's, which the drive build is to leave alone."""
        return self.cmd(("gear " if gear else "") + "dst " + name)

    def input(self, name, gear=False):
        """A port the app sees as an input, which the tests send from."""
        return self.cmd(("gear " if gear else "") + "src " + name)

    def remove(self, name):
        return self.cmd("del " + name)

    def _listed(self, mark):
        line = self.cmd("ports")
        lines = line[1] if isinstance(line, tuple) else []
        return [tuple(l.split(" ", 2)[1:]) for l in lines if l.startswith(mark + " ")]

    def ports(self):
        """The virtual ports on this Mac, which are all that the drive build sees: [("src" or "dst", name)]."""
        return self._listed("P")

    def gear(self):
        """The ports of real gear, which it doesn't."""
        return self._listed("G")

    # sending to the app
    def send(self, port, *data):
        """Bytes sent now, e.g. send(SENDER, 0x9F, 14, 100): Note On 14 on channel 16."""
        return self.cmd("send %s|%s" % (port, " ".join("%02X" % b for b in data)))

    def send_at(self, port, t, *data):
        return self.cmd("at %s|%d %s" % (port, t, " ".join("%02X" % b for b in data)))

    def every(self, port, start, step, count, *data):
        return self.cmd("every %s|%d %d %d %s" % (port, start, step, count, " ".join("%02X" % b for b in data)))

    def clock(self, port=SENDER, bpm=120.0, beats=8, start=None, transport_start=False):
        """MIDI clock (24 a beat) for a number of beats, from start (ns) or 20 ms from now; Start first if asked."""
        t0 = start or now_ns() + 20_000_000
        if transport_start:
            self.send_at(port, t0 - 1_000_000, 0xFA)
        step = int(round(60e9 / bpm / 24))
        self.every(port, t0, step, int(beats * 24), 0xF8)
        return t0

    def cancel(self, port=None):
        return self.cmd("cancel" + (" " + port if port else ""))

    def note_on(self, port, note, velocity=100, channel=16):
        return self.send(port, 0x90 | (channel - 1), note, velocity)

    def note_off(self, port, note, channel=16):
        return self.send(port, 0x80 | (channel - 1), note, 0)

    # what the app sent
    def mark(self):
        """A place in what's been received, for since()."""
        with self.lock:
            return len(self.received)

    def since(self, mark=0, port=MONITOR, clock=False):
        """Messages received at a port since a mark; clock pulses and Active Sensing left out unless clock=True."""
        with self.lock:
            got = list(self.received[mark:])
        return [m for m in got if m.port == port and (clock or m.bytes[0] not in (0xF8, 0xFE))]

    def texts(self, mark=0, port=MONITOR, clock=False):
        return [m.text for m in self.since(mark, port, clock)]

    def wait_for(self, text, mark=0, port=MONITOR, timeout=3.0):
        """The first message described as text after a mark, waiting up to timeout; None if it doesn't come."""
        until = time.time() + timeout
        while True:
            for m in self.since(mark, port, clock=True):
                if m.text == text:
                    return m
            if time.time() > until:
                return None
            time.sleep(0.01)


# ---- the app ----

class TemperaMental:
    def __init__(self, build=BUILD, work=WORK, fresh=True, args=(), timeout=60, background=True, out=MONITOR):
        self.build = build
        self.work = work
        self.fresh = fresh
        # the port a fresh start has as Out, saved as if it had been chosen before (the plan's "Start afresh"). None
        # leaves that out, as on a true first start, where Out stays empty unless there's a Tempera
        self.out = out
        self.args = list(args)
        self.timeout = timeout
        self.background = background
        self.home = os.path.join(work, "home")
        self.channel = os.path.join(work, "channel")
        self.logfile = os.path.join(work, "Player.log")
        self.binary = os.path.join(build, "Contents", "MacOS", "TemperaMental")
        self.seq = 0
        self.pid = None
        self.log_next = 0

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()

    def _alive(self):
        if self.pid is None:
            return False
        try:
            os.kill(self.pid, 0)
            return True
        except OSError:
            return False

    def _kill_left_over(self):
        subprocess.run(["pkill", "-f", self.binary], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            if subprocess.run(["pgrep", "-f", self.binary], stdout=subprocess.DEVNULL).returncode != 0:
                return
            time.sleep(0.1)

    def start(self):
        if not os.path.exists(self.binary):
            raise DriveError("no drive build: run Tests/Drive/build.sh")
        self._kill_left_over()
        if self.fresh:
            if os.path.isdir(self.home):
                try:
                    shutil.rmtree(self.home)
                except PermissionError:
                    # macOS protects a folder named for the app under Application Support (app data protection):
                    # it can't be deleted, but the home holding it can be moved aside
                    trash = os.path.join(os.path.dirname(self.home), "trash")
                    os.makedirs(trash, exist_ok=True)
                    os.rename(self.home, os.path.join(trash, "home-%d" % time.time_ns()))
            # its settings, kept by macOS under the drive build's own identity (never the user's com.ezoray.TemperaMental)
            subprocess.run(["defaults", "delete", DOMAIN], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if self.out:
                subprocess.run(["defaults", "write", DOMAIN, "MidiOutputDevice", "-string", self.out], check=True)
        os.makedirs(os.path.join(self.home, "Library", "Preferences"), exist_ok=True)
        if os.path.isdir(self.channel):
            shutil.rmtree(self.channel)
        os.makedirs(os.path.join(self.channel, "in"))
        os.makedirs(os.path.join(self.channel, "out"))
        if os.path.exists(self.logfile):
            os.remove(self.logfile)
        launch = ["open", "-n"] + (["-g"] if self.background else []) + \
                 ["--env", "HOME=" + self.home, "--env", "CFFIXED_USER_HOME=" + self.home, self.build,
                  "--args", "-drive", self.channel, "-logFile", self.logfile] + self.args
        subprocess.run(launch, check=True)
        until = time.time() + self.timeout
        while self.pid is None and time.time() < until:
            r = subprocess.run(["pgrep", "-f", self.binary], capture_output=True, text=True)
            if r.stdout.strip():
                self.pid = int(r.stdout.split()[0])
            else:
                time.sleep(0.1)
        atexit.register(self.stop)
        while True:
            try:
                pong = self.send("ping", _timeout=3)
                self.wait(frames=5)
                return pong
            except (DriveError, TimeoutError):
                if self.pid is not None and not self._alive():
                    raise DriveError("the build quit while starting; see " + self.logfile)
                if time.time() > until:
                    # what its main thread was doing, for a start that hangs (seen twice on 2026-12-21, just after a build)
                    if self.pid is not None:
                        kept = os.path.join(self.work, "hang-%s.txt" % time.strftime("%Y%m%d-%H%M%S"))
                        with open(kept, "w") as f:
                            subprocess.run(["sample", str(self.pid), "2"], stdout=f, stderr=subprocess.DEVNULL)
                        raise DriveError("the build didn't answer; its sample is in " + kept)
                    raise
                time.sleep(0.3)

    def stop(self):
        if self.pid is None:
            return
        if self._alive():
            try:
                self.send("quit", _timeout=5)
            except Exception:
                pass
            for _ in range(50):
                if not self._alive():
                    break
                time.sleep(0.1)
            if self._alive():
                os.kill(self.pid, 9)
        self.pid = None

    def restart(self):
        """Quit and start again with the settings it saved (as Start the app)."""
        self.stop()
        fresh, self.fresh = self.fresh, False
        try:
            return self.start()
        finally:
            self.fresh = fresh

    # ---- the channel ----

    def send(self, cmd, _timeout=None, **args):
        self.seq += 1
        name = "%06d.json" % self.seq
        command = {k: v for k, v in args.items() if v is not None}
        command["cmd"] = cmd
        temporary = os.path.join(self.channel, name + ".tmp")
        with open(temporary, "w") as f:
            json.dump(command, f)
        os.rename(temporary, os.path.join(self.channel, "in", name))
        answer_path = os.path.join(self.channel, "out", name)
        until = time.time() + (_timeout or self.timeout)
        while not os.path.exists(answer_path):
            if self.pid is not None and not self._alive():
                raise DriveError("the build has quit; see " + self.logfile)
            if time.time() > until:
                try:
                    os.remove(os.path.join(self.channel, "in", name))
                except OSError:
                    pass
                raise TimeoutError(cmd + " had no answer")
            time.sleep(0.01)
        with open(answer_path) as f:
            answer = json.load(f)
        os.remove(answer_path)
        if not answer.get("ok"):
            raise DriveError(cmd + ": " + answer.get("error", "?"))
        return answer.get("result", {})

    # ---- commands ----

    def tree(self, within=None, all=False):
        return self.send("tree", within=within, all=all)["elements"]

    def find(self, **kw):
        return self.send("find", **spec(**kw))["elements"]

    def one(self, **kw):
        found = self.find(**kw)
        if not found:
            raise DriveError("nothing matches %r" % kw)
        return found[0]

    def exists(self, **kw):
        return len(self.find(**kw)) > 0

    def text(self, name, **kw):
        """The text of the first shown element with that name ("" if it has none)."""
        return self.one(name=name, **kw).get("text", "")

    def texts(self, within=None):
        return [e["text"] for e in self.tree(within=within) if "text" in e]

    def click(self, mods=None, button=None, count=None, holdFrames=None, watch=None, watchFrames=None, mouseFirst=None, **kw):
        """mouseFirst: the app's own actions hear of the press before UI Toolkit does, as with a real mouse. Otherwise it's
        the other way round, which matters only where both act on one press (a click that closes a menu over the grid)."""
        return self.send("click", mods=mods, button=button, count=count, holdFrames=holdFrames, watch=watch,
                         watchFrames=watchFrames, mouseFirst=mouseFirst, **spec(**kw))

    def move(self, frames=None, **kw):
        return self.send("move", frames=frames, **spec(**kw))

    def press(self, mods=None, button=None, holdFrames=None, **kw):
        return self.send("press", mods=mods, button=button, holdFrames=holdFrames, **spec(**kw))

    def release(self, mods=None, button=None, frames=None, **kw):
        return self.send("release", mods=mods, button=button, frames=frames, **spec(**kw))

    def drag(self, frm, to, frames=None, mods=None, holdFrames=None, button=None):
        return self.send("drag", **{"from": frm, "to": to, "frames": frames, "mods": mods, "holdFrames": holdFrames,
                                    "button": button})

    def scroll(self, dy=3, mods=None, **kw):
        """A turn of the wheel over an element or a point: 3 goes down about 54 px, -3 up. Much more than that at once does
        nothing."""
        return self.send("scroll", dy=dy, mods=mods, **spec(**kw))

    def key(self, *keys, holdMs=None, watch=None, watchFrames=None):
        """Keys as the plan writes them: key("space"), key("cmd+z"), key("shift+1"); holdMs keeps each down that long;
        watch=["Message"] also returns, under "watched", every text those elements showed meanwhile."""
        return self.send("key", keys=list(keys), holdMs=holdMs, watch=watch, watchFrames=watchFrames,
                         _timeout=(holdMs or 0) / 1000 * len(keys) + 30)

    def hold(self, *keys):
        """Keys kept down between commands; hold() lets them all go."""
        return self.send("hold", keys=list(keys))

    def type(self, text):
        return self.send("type", text=text)

    def uikey(self, text=None, keys=None):
        return self.send("uikey", text=text, keys=keys)

    def wait(self, frames=None, seconds=None):
        return self.send("wait", frames=frames, seconds=seconds, _timeout=(seconds or 0) + 30)

    def get(self, path):
        return self.send("get", path=path).get("value")

    def members(self, path):
        return self.send("members", path=path)["members"]

    def call(self, path, *args):
        return self.send("call", path=path, args=list(args)).get("value")

    def shot(self, path):
        """A picture of the window, written by the build outside ~/Documents and moved to path."""
        os.makedirs(os.path.join(self.work, "shots"), exist_ok=True)
        temporary = os.path.join(self.work, "shots", "%06d.png" % (self.seq + 1))
        r = self.send("shot", path=temporary)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        shutil.move(temporary, os.path.abspath(path))
        r["path"] = os.path.abspath(path)
        return r

    def stage(self, name):
        """A test file (Tests/Files/<name>) copied where the build may open it; the path to give dialogs()."""
        folder = os.path.join(self.work, "files")
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, os.path.basename(name))
        shutil.copyfile(os.path.join(FILES, name), target)
        return target

    def save_path(self, name):
        """Where a file saved through a dialog goes (outside ~/Documents); give it to dialogs()."""
        folder = os.path.join(self.work, "saved")
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, name)

    def log(self):
        """The log lines since the last call."""
        r = self.send("log", since=self.log_next)
        self.log_next = r["next"]
        return r["lines"]

    def dialogs(self, answers=None, clear=False):
        """Queues answers for the next file dialogs (a path, or None for Cancel); returns the dialogs asked since."""
        return self.send("dialogs", answers=answers, clear=clear)["asked"]

    # ---- the app's own words for things ----

    PAGES = ["Compose", "Play", "Transform", "Record", "Sound", "Setup"]

    def page(self, name):
        """Opens a page by its tab."""
        self.click(name="Tab" + name)
        self.wait(frames=3)

    def current_page(self):
        for name in self.PAGES:
            if "seg-opt--on" in self.one(name="Tab" + name)["cls"].split():
                return name
        return None

    def choose(self, menu, item, index=0):
        """Picks an item from a menu (a DropdownField by name, e.g. "OutDevice"), as a user does: open it, click the item."""
        self.click(name=menu, index=index)
        self.wait(frames=3)
        items = [e for e in self.find(cls="unity-base-dropdown__item") if True]
        for e in items:
            labels = [l for l in self.find(cls="unity-base-dropdown__label") if l["rect"][1] >= e["rect"][1] - 1
                      and l["rect"][1] <= e["rect"][1] + e["rect"][3]]
            if any(l.get("text") == item for l in labels):
                r = e["rect"]
                self.click(x=r[0] + r[2] / 2, y=r[1] + r[3] / 2)
                self.wait(frames=3)
                return
        self.key("esc")
        raise DriveError("menu %s has no %r (has %r)" % (menu, item, [l.get("text") for l in self.find(cls="unity-base-dropdown__label")]))

    def seg(self, name, option, index=0):
        """Clicks an option of a switch (Off / On, Mode …) by its text."""
        self.click(text=option, within={"name": name, "index": index})
        self.wait(frames=2)

    def seg_value(self, name, index=0):
        """The lit option of a switch (its text), or None when none is lit."""
        for e in self.find(cls="seg-opt", within={"name": name, "index": index}):
            if "seg-opt--on" in e["cls"].split():
                return e.get("text")
        return None

    def cell_point(self, column, row):
        """A cell's centre in the panel (column and row 1–8 from the top left, as the plan names them). The grid's cells
        are named Cell<x><y> with y counted from the bottom, as the tilemaps had them."""
        r = self.one(name="Cell%d%d" % (column - 1, 8 - row))["rect"]
        return r[0] + r[2] / 2, r[1] + r[3] / 2

    def click_cell(self, column, row, button=None, mods=None, mouseFirst=None):
        x, y = self.cell_point(column, row)
        r = self.click(x=x, y=y, button=button, mods=mods, holdFrames=3, mouseFirst=mouseFirst)
        self.wait(frames=3)
        return r

    def status(self):
        """The message line's text."""
        return self.text("Message")

    def readouts(self):
        """The display's four readouts, label to value: {"FRAME": "1 / 1", "EMITTERS": "0", …}."""
        # in one command: one each took 350 ms in all, and the four could be from different moments
        shown = {e["name"]: e.get("text") for e in self.tree(within={"name": "Readouts"}, all=True)}
        return {shown.get("ReadoutLabel%d" % i): shown.get("ReadoutValue%d" % i) for i in range(4)}

    def last(self):
        """Sound's LAST: the name beside its label and what's under it, ("Filter cutoff", "64"); ("", "-") with none to show."""
        shown = {e["name"]: e.get("text") or "" for e in self.tree(within={"name": "Readouts"}, all=True)}
        return shown.get("ReadoutName2", ""), shown.get("ReadoutValue2", "")
