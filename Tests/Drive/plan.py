"""The test plan's checks as scripts: each starts the drive build afresh with the MIDI helper's ports, does the check's
steps and judges what it was to see.

A check is a function marked @check("compose-12"), with the id of the plan's draft (Docs/test-plan/drafts), which stays
put when the plan is renumbered; Docs/test-plan/sources.json gives its number in the plan (M123). It works the app
(drive.TemperaMental) and the ports (drive.Midi), and records what it expected and saw with ev.expect(...). A part the
driver can't judge (a look, a sound, the system's own dialog) it names with ev.person(...), which makes the verdict
"partial": that part is still the user's.

Verdicts: pass (every expectation met), fail (one or more not met), partial (all met that the driver reaches, the rest
named), manual (nothing the driver can judge), error (the script couldn't finish: a fault of the driver or the script,
not a finding about the app). Results go to Builds/Drive/results/<plan id>.json, pictures beside them.
"""

import contextlib
import fcntl
import json
import os
import subprocess
import sys
import time
import traceback

from drive import TemperaMental, Midi, PROJECT, WORK, DriveError

RESULTS = os.path.join(PROJECT, "Builds", "Drive", "results")
PLAN_DIR = os.path.join(PROJECT, "Docs", "test-plan")
CHECKS = {}   # draft id -> function


def check(draft_id):
    def mark(fn):
        CHECKS[draft_id] = fn
        return fn
    return mark


def plan_ids():
    """Draft id -> plan id (compose-12 -> M412), and the plan's checks by plan id."""
    sources = json.load(open(os.path.join(PLAN_DIR, "sources.json")))
    by_draft = {v["draft"].split(":", 1)[1]: k for k, v in sources.items()}
    checks = {c["id"]: c for c in json.load(open(os.path.join(PLAN_DIR, "checks.json")))["checks"]}
    return by_draft, checks


class Ev:
    """What a check expected and what it saw."""

    def __init__(self, pid, app):
        self.pid = pid
        self.app = app
        self.items, self.people, self.notes, self.pictures = [], [], [], []

    def expect(self, ok, what, seen):
        self.items.append({"ok": bool(ok), "expected": what, "seen": seen if isinstance(seen, str) else repr(seen)})
        return bool(ok)

    def equal(self, seen, wanted, what=None):
        return self.expect(seen == wanted, what or repr(wanted), seen)

    def person(self, what):
        self.people.append(what)

    def note(self, text):
        self.notes.append(text)

    def shot(self, label):
        path = os.path.join(RESULTS, "%s-%s.png" % (self.pid, label))
        self.app.shot(path)
        self.pictures.append(path)
        return path

    def verdict(self):
        if any(not i["ok"] for i in self.items):
            return "fail"
        if not self.items:
            return "manual" if self.people else "error"
        return "partial" if self.people else "pass"


def commit():
    r = subprocess.run(["git", "-C", PROJECT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    dirty = subprocess.run(["git", "-C", PROJECT, "status", "--porcelain", "Assets"], capture_output=True, text=True).stdout.strip()
    return r.stdout.strip() + (" + uncommitted" if dirty else "")


@contextlib.contextmanager
def exclusive():
    """The build and the helper's ports to yourself: only one build and one set of ports can be up at a time, so several
    runners (say, one per area) take turns. Wrap any use of TemperaMental / Midi outside run() in it, and keep it short.

        with plan.exclusive(), Midi() as midi, TemperaMental(fresh=True) as app:
            ...
    """
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, "run.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def run(draft_id, pid):
    """One check, alone (see exclusive)."""
    with exclusive():
        return run_alone(draft_id, pid)


def leave_gear_alone(app, midi):
    """Ends the run if the build has a port of real gear: what the checks send must never reach anyone's gear."""
    gear = {name for _, name in midi.gear()} - {name for _, name in midi.ports()}
    if not gear:
        return
    had = gear & {name for menu in ("OutDevice", "InDevice") for name in app.one(name=menu).get("choices") or []}
    if had:
        sys.exit("The drive build has the ports of real gear (%s), which it's to leave alone (MidiPorts.cs)" % ", ".join(sorted(had)))


def run_alone(draft_id, pid):
    fn = CHECKS[draft_id]
    os.makedirs(RESULTS, exist_ok=True)
    started = time.time()
    error = None
    midi = Midi()
    app = TemperaMental(fresh=True)
    ev = Ev(pid, app)
    try:
        app.start()
        leave_gear_alone(app, midi)
        fn(app, midi, ev)
    except Exception as e:
        error = "%s: %s" % (type(e).__name__, e)
        ev.note(traceback.format_exc(limit=4))
        try:
            ev.shot("error")
        except Exception:
            pass
    finally:
        app.stop()
        midi.close()
    result = {
        "id": pid,
        "draft": draft_id,
        "verdict": "error" if error else ev.verdict(),
        "expectations": ev.items,
        "forPerson": ev.people,
        "notes": ev.notes,
        "pictures": [os.path.relpath(p, PROJECT) for p in ev.pictures],
        "error": error,
        "build": commit(),
        "when": time.strftime("%Y-%m-%d %H:%M"),
        "seconds": round(time.time() - started, 1),
    }
    with open(os.path.join(RESULTS, pid + ".json"), "w") as f:
        json.dump(result, f, indent=1)
    return result
