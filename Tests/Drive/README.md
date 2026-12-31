# The test driver

Runs the checks of the test plan (`Docs/test-plan`) in a real Mac build of the app, worked by its own mouse and keyboard,
with virtual MIDI ports in place of the Tempera and a monitor.

## Pieces

- **`Assets/Runtime/Scripts/Testing/`**: `TestDriver` and `DriveJson`, compiled only with the define `TM_DRIVE`, which
  `DriveBuild.cs` gives the drive build alone. A release build has none of it. Started by `-drive <folder>`, it reads
  commands as JSON files from `<folder>/in` and writes answers to `<folder>/out`. It adds a virtual mouse and keyboard to
  the Input System and turns the real ones off, so the user's own mouse and keys can't disturb a run. It also answers the
  file dialogs (`MidiFileService.StandIn`) with paths it was given.
- **`Assets/Runtime/Scripts/Midi/Devices/Services/MidiPorts.cs`**: with `TM_DRIVE` the app has only virtual MIDI ports.
  Real gear can stay connected: the build doesn't list it, open it or send to it. `python3 gear_test.py` checks that (10 s).
- **`midi/tmmidi.c`**: a CoreMIDI helper (`midi/make.sh` builds `Builds/Drive/tmmidi`). It makes the ports "TM Monitor"
  (the app's Out), "TM Sender" (the app's In: the Tempera's notes, clock) and "TM Keys" (Keys from). It reports what
  arrives with times, and sends at set moments (clock pulses with a spin for the last 1.5 ms).
- **`drive.py`**: `TemperaMental` (start / stop the build, click, drag, keys, read elements, menus, switches, pages,
  cells, readouts and Sound's `last()`, pictures, dialogs) and `Midi` (ports, sending, what arrived, `wait_for`).
- **`plan.py`, `run.py`, `common.py`, `*_helpers.py`, `checks_*.py`**: the checks as scripts, each marked with the plan
  draft's id (`@check("compose-12")`, which `Docs/test-plan/sources.json` maps to its number, M408).
- **`Tests/Files/`**: the files the checks load, made by `make.py` there. It copies two demos from the author's folder, of
  which `pacman.mid` isn't in the repo.
- **`publish.py`**: gathers the results into one file for the plan's page.

## Use

```
zsh Tests/Drive/build.sh                 # the drive build and the helper (about 25 s; play mode must be off)
cd Tests/Drive
python3 run.py --list                    # which sections have scripts
python3 run.py M397 compose-12 play-8    # checks by number or draft id
python3 run.py mac-compose-drawing       # a section's scripted checks
```

Each check starts the build afresh, with no settings but TM Monitor as Out (about 5 s, playing ones about 9 s). Results go to
`Builds/Drive/results/<number>.json`, with any pictures beside them. The verdicts are pass, fail, partial (a part left to
a person, named), manual and error (the script couldn't finish).

## Things to know

- There's one build and one set of ports, so runs take turns through a lock. Anything else that uses `drive.py` takes it
  too: `with plan.exclusive(), Midi() as midi, TemperaMental() as app:`.
- The build runs as `com.ezoray.TemperaMental.drive`, with its own home in
  `~/Library/Caches/com.ezoray.TemperaMental.drive` (prefs, log, command folder). So it never touches the user's own
  build's settings. **Keep everything it opens outside `~/Documents`**: a newly signed app that opens a file there
  waits on macOS's privacy question, which hung the first start after every build. Give it test files with
  `app.stage("name.mid")` and save paths with `app.save_path("name.mid")`; `app.shot(path)` moves the picture for you.
- It opens in the background (`open -g`) and never takes the keyboard from the user, but for two checks: M17 and M18 put it in
  full screen, which takes the screen and the keyboard for about 10 and 5 seconds.
- The window itself (its size, its red and green buttons, the menu bar's Quit) is worked from outside, by System Events:
  `checks_global.py`'s `_se`, `resize`, `full_screen` and `quit_from_menu`.
- A click reaches UI Toolkit a frame before the app's own mouse actions; a real one does the reverse. It matters only where both
  act on one press, such as a click over the grid that closes a menu: `app.click(…, mouseFirst=True)` has the real order.
- A start that doesn't answer in 20 s saves `sample` output beside the work folder (`hang-<time>.txt`).
- A port name holds spaces, so the helper's send commands end it with `|` (`send TM Sender|90 3C 64`).
- Grid cells are `Cell<x><y>` with y from the bottom: the plan's column c, row r is `Cell{c-1}{8-r}`
  (`app.click_cell(c, r)`).
