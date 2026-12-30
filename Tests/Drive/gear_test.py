"""python3 gear_test.py : does the drive build leave real MIDI gear alone, as MidiPorts.cs has it? (about 10 s)
Run it after a change there or in how DeviceManager.cs lists and opens ports: nothing that the checks send may reach anyone's
gear. A second helper makes ports with a driver, as real gear's have: a Tempera and others that are there from the start, two
of them with the names of the checks' own ports, and one that's plugged in later."""

import sys

import plan
from checks_setup_devices import OUT_EMPTY, out_and_transport
from common import colour_at
from drive import MONITOR, SENDER, Midi, TemperaMental
from setup_helpers import history, pick, texts_of

failed = 0


def expect(ok, what, seen):
    global failed
    failed += not ok
    print("%s  %s%s" % ("ok  " if ok else "FAIL", what, "" if ok else "\n        seen: %s" % (seen,)), flush=True)


def listed(app):
    return app.one(name="OutDevice").get("choices"), app.one(name="InDevice").get("choices")


OUTPUTS, INPUTS = ("Tempera", "TM Gear", MONITOR), ("TM Gear In", SENDER)

with plan.exclusive(), Midi(outputs=(), inputs=()) as gear:
    for name in OUTPUTS:
        gear.output(name, gear=True)
    for name in INPUTS:
        gear.input(name, gear=True)

    with Midi() as midi, TemperaMental(out=None) as app:
        app.wait(seconds=0.5)
        there = sorted(gear.gear())
        expect(there == sorted([("dst", n) for n in OUTPUTS] + [("src", n) for n in INPUTS]), "(the Mac lists the gear's ports as gear's)", there)
        outs, ins = listed(app)
        expect(outs == ["Choose a device", MONITOR], "Out's menu has the one virtual output", outs)
        expect(ins == ["Choose a device", "None", SENDER, "TM Keys"], "In's menu has the two virtual inputs", ins)
        expect(out_and_transport(app) == OUT_EMPTY, "The Tempera isn't chosen as Out", out_and_transport(app))

        # each name is there twice, and the gear's port came first
        mark, gear_mark = midi.mark(), gear.mark()
        pick(app, "OutDevice", MONITOR, "Header")
        pick(app, "InDevice", SENDER, "Header")
        app.click_cell(1, 1)
        app.wait(seconds=0.4)
        expect(midi.texts(mark)[-2:] == ["CC 10 = 0 ch1", "CC 11 = 0 ch1"], "Out opens the virtual port of that name", midi.texts(mark))
        gear.send(SENDER, 0x9F, 14, 100)
        app.wait(seconds=0.4)
        expect(colour_at(app, 2, 3) is None, "What the gear's port of In's name sends isn't heard", colour_at(app, 2, 3))
        midi.send(SENDER, 0x9F, 14, 100)
        app.wait(seconds=0.4)
        expect(colour_at(app, 2, 3) is not None, "What the virtual one sends is", colour_at(app, 2, 3))

        before = len(history(app))
        gear.output("TM Gear 2", gear=True)
        app.wait(seconds=1.0)
        expect((listed(app)[0], texts_of(history(app))[before:]) == ([MONITOR], []), "Gear that's plugged in later isn't listed or named",
               (listed(app)[0], texts_of(history(app))[before:]))
        app.click_cell(4, 4)
        app.wait(seconds=0.4)
        got = {name: gear.texts(gear_mark, port=name, clock=True) for name in OUTPUTS + ("TM Gear 2",)}
        expect(not any(got.values()), "Nothing reached any of the gear's ports", got)

print("%d failed" % failed if failed else "the drive build leaves real gear alone")
sys.exit(1 if failed else 0)
