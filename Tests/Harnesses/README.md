# Play-mode test harnesses

C# harnesses that test the app inside the open Unity Editor, in play mode, through the Unity CLI's `script run`.
They were used to test the MIDI clock, input and recording redesign (see `Docs/MidiClockRedesign.md`). They sit outside
`Assets/`, so Unity never compiles them into the app; `script run` compiles each one in memory when it's called, with
no domain reload.

Each harness swaps the MIDI output for a fake device that records everything the app sends, with timestamps from the
clock thread. External clock and Tempera notes are simulated. No MIDI ports are opened: `play.sh` starts play mode with none
in the app (`Assets/Runtime/Scripts/Midi/Devices/Services/MidiPorts.cs`), so gear that's connected gets nothing.

## Running

Needs the Unity CLI (`unity`), the project open in the Editor with the `com.unity.pipeline` package, and play mode.

```bash
./Tests/Harnesses/play.sh
./Tests/Harnesses/run.sh EventsTestHarness Setup
./Tests/Harnesses/run.sh EventsTestHarness Play internal
./Tests/Harnesses/run.sh EventsTestHarness Cleanup
unity command editor.playmode stop --project-path="$PWD"
```

`run.sh <Harness> <Entry> [argument]` prints what the entry returns (the argument is one word: `run.sh EventsTestHarness Play internal`). `run-all.sh [log]` runs every harness, each in a fresh play mode, into `Logs/harness-suite.log`; it saves and restores the settings and stops play mode at the end. Run a harness's `Setup` first (it installs the
fake output) and `Cleanup` at the end. `screenshot.sh <out.png>` saves the Game view, UI included, without importing it into
`Assets/` (play mode only; since 2.0 it uses `ScreenCapture`, as `game_view` captures leave out UI Toolkit). Set the
Game view's size first with `UnityEditor.PlayModeWindow.SetCustomRenderingResolution(1440, 900, "TM")`.

`run-all.sh`'s log ends with the counts (passed, failed, entries, pauses), which it prints too, after the lines behind
them; its exit status is 1 if anything failed. An entry that didn't run, threw, said nothing, or still answered `running`
once it had had its time counts as failed. A pause (`~~~`) doesn't: it says that an error paused the Editor and that
`SuiteHarness` resumed it, so look there first if something near it failed.

## Rules

- **Never create a DryWetMIDI `VirtualDevice` or open MIDI inputs from harness code.** A virtual device can outlive a
  domain reload and crash the Editor from the MIDI thread.
- **Start play mode with `play.sh`**, not with the Editor's Play button, which gives the app every MIDI port: it then opens
  the last-used ones, or a Tempera's, and sends to them until a harness's `Setup` has put the fake output in place, and after
  its `Cleanup`. `run-all.sh` stops if a session has ports.
- **Don't refresh assets in play mode with script changes pending.** `AssetDatabase.Refresh`/`DeleteAsset`, or a
  `game_view --save_path` screenshot, makes Unity recompile mid-play, which the app doesn't survive. Leave play mode
  first.
- **Take screenshots in play mode only** (`ScreenCapture` writes nothing in edit mode).
- **Don't edit the scene file on disk while the Editor has it open.** The Editor then shows "The open scene(s) have
  been modified externally" (Ignore / Reload), and every command waits behind the dialog until someone answers it.
- Settings buttons save as soon as they're pressed, and so do page tabs (`AppPage`). Run `UiHarness Prefs` first and
  hand its output to `UiHarness RestorePrefs` afterwards; also delete device names a session saved
  (`MidiOutputDevice`, `MidiInputDevice`).
- Don't press Load, Append or Save: the native file dialog blocks the Editor until a person closes it.

## How they work

- **Each call compiles a fresh copy of the class**, so static fields don't survive between calls. State shared between
  calls lives in `AppDomain.CurrentDomain` data (e.g. the captured messages queue).
- **A call holds Unity's main thread**, so `Update` doesn't run while it waits. Results that need Unity frames
  come in pairs (`PauseStart` then `PauseCheck`). `RecordTestHarness` instead calls the recorder's, sequencer's and
  clock's `Update` itself every 5 ms.
- Compiling a call causes garbage collections, which pause the clock thread briefly. Don't read pulse jitter around a
  call as the app's own; measure with `JitterHarness Begin`/`End` while Unity runs freely.

## Harnesses

| Harness | Tests | Entry points |
|---|---|---|
| `ClockTestHarness` | Internal and Send clock: pulse spacing, frames on the beat, transport, latched transforms, high BPM | `Setup` (Send mode, clock to the fake Out whatever Clock To is saved as, 8 frames, 120 BPM), `Bpm <n>` (the clock's tempo, past Max BPM), `DenseFrames` (every cell filled, a new colour each frame: the heaviest send), `ToggleLoop`, `Play`, `Measure` (also lists long pulse gaps and when they fell), `StopAll`, `Transport`, `StartOrder`, `LatchShiftRight`, `Unlatch`, `ModeInternal`, `Drain`, `Cleanup` |
| `JitterHarness` | Pulse spacing (after `ClockTestHarness Setup`) | `Begin`, `End` (main thread free between), `Run <seconds>` (main thread held), `SequencerTicks 0/1` |
| `ReceiveTestHarness` | Following external clock (Receive mode) | `Setup`, `Master "<script>"` with tokens `bpm:N pulses:N start stop continue spp:N gap:MS play appstop`, `LatchShiftRight`, `ResetAll`, `Status`, `Cleanup` |
| `TemperaTestHarness` | Tempera Control-channel input, Follow Tempera, loop protection | `Setup`, `Run "<script>"` with tokens `sel:N on:NOTE off:NOTE ch:N follow:0/1 pick:N newframe twolane:N play stop loop goto:N state`, `Cleanup` |
| `EventsTestHarness` | Frame events: timing inside the beat, transforms, edits, file format 2, device reset | `Setup`, `Reset` (one clear-all), `Play internal\|send`, `Reverse`, `Receive warm\|cold`, `Transforms`, `Edits`, `Files`, `PauseStart`/`PauseCheck`, `DisplayStart`/`DisplayCheck`, `LatchStart`/`LatchCheck`, `Cleanup` |
| `RecordTestHarness` | Recording from the Tempera: triggers, Replace, Overdub, punch-in, following clock. The entries from `Paused` on print PASS / FAIL: recording from a pause, starting exactly on the beat at any tempo, disarming, calling a recording off, what changes while armed, following a source that starts part way, the grid showing what the Tempera shows all through a take, and one undo step a take | `Setup`, `ReplaceTouch`, `ReplaceStartLength`, `OverdubNow`, `PunchIn`, `Receive start\|touch`, `Notes`, `OverdubNotes`, `TouchOnBeat`, `HoldInTake`, `NoteTouch`, `Transforms`, `UiStates`, `Paused`, `PunchInOnBeat` (about 35 s), `Disarm`, `CallOff`, `ArmedChange`, `ReceiveArmed`, `GridWhileRecording` (about 30 s), `TakeUndoStart` then `TakeUndoPoll` (a simulated keyboard and mouse, about 9 s; leave the real ones alone meanwhile), `Cleanup` |
| `VoiceTestHarness` | Notes, canvas recall and Hold | `Setup`, `PlayNotes`, `StartInside`, `PauseResume`, `Loop`, `CanvasStep` then `CanvasCheck` (Unity must run between them), `CanvasFile`, `Hold`, `QuitRelease`, `Transforms`, `Cleanup` |
| `NextRoundHarness` | Undo / redo, the edit tools, mute, loop range and direction, count-in, Tap, Sound parameters, what files keep (prints PASS / FAIL) | `Setup`, `Undo`, `EditTools`, `Mute`, `Loop`, `CountIn`, `Tap`, `Sound`, `Files`, `Cleanup` |
| `ThirdRoundHarness` | Sound changes per frame (editing, what's sent stopped and playing, files), the 101 Sound parameters, Hold note and velocity, Arm, takes, the Setup page's Log and Keys, the sheet sections (prints PASS / FAIL) | `Setup`, `Parameters`, `PerFrame`, `Files`, `Hold`, `Arm`, `Takes`, `Log`, `Keys`, `Sections`, `Demo` (a state to take screenshots of), `Cleanup` |
| `UiHarness` | Pages, their buttons, status line, state locking, shortcuts, the grid | `State` (the shown page: buttons, which are on or locked, switches, menus, readouts, transport, status line), `Page <Compose\|Play\|Transform\|Record\|Sound\|Setup>`, `Press <element name in Main.uxml>` (e.g. `ClockTo`, `ChannelPlus`, `RecordBig`; `ClockModeSeg:2` presses option 2 of a switch), `Key <InputSystem key, e.g. Y, or keys held in order, e.g. LeftShift+Digit1>` (reports the draw colour), `Draw` / `Frame` / `Grid` (place emitters, read the frame, read the grid as drawn), `ClickCell x,y` (a click through the screen-to-cell path), `Record`, `Play`, `StopPlayback`, `Pulses <seconds>`, `RecordColour`, `Prefs` / `RestorePrefs <Prefs output>` (buttons save settings) |
| `WorkflowHarness` | One part of the app acting on another: the frame slider when the sequence gets shorter, which mouse presses draw or erase on the grid (a press where a drag ended too), loading a file without frames, files from 1.x, what Reset all and Latch off leave behind, colours trading places under Flip and Rotate (prints PASS / FAIL) | `Setup`, `Slider`, `MouseStart` then `MousePoll` (a simulated mouse, about 10 s; prints `running` until it's done; leave the real mouse alone meanwhile), `LoadNothing`, `OldFiles`, `ResetLatch`, `Unlatch`, `TradePlaces`, `Cleanup` |
| `OpenBugsHarness` | The bugs left open by the deep dive of 2026-12-13: Individual Shift into an active 2-Lane, Swap with two directions, the first latched step at a rate above 1, the Transform hint, notes when Out changes and when Hold and Keys from share a note, a port that fails to open, Hold's channel, the loop range when frames are deleted or inserted, deleting the only frame, Append's tempo, the draw colour after a reconnect, tooltips, the dimmed Play, Setup's Clock from, incoming MIDI and Setup › Log, Sound's spacing. Written to compile against the code before the fixes too (prints PASS / FAIL) | `Setup`, `Transforms`, `Notes`, `FailedPort`, `Frames`, then `LoopFitCheck` a frame later, `UiStart` then `UiCheck` a second or two later, `Cleanup` |
| `OverlapHarness` | Overlap, the Transform page's switch for an emitter that lands on another colour's (Delete, Under, Over): the rules case by case, by latched beats and by presses; 2-Lane; thousands of random patterns (nothing is lost with Wrap on, every pattern comes back when its moves have gone round, Under's first step shows what Delete's does); editing, undo, takes and Rec results with covered emitters; saving and loading them; what the Tempera gets; the switch, its key, tooltips and the hint; punching in; a latched run on the clock; the small brackets that mark covered emitters: their colours and order, and that they fit and are even in cells of every size; covered emitters while playing (prints PASS / FAIL) | `Setup`, `Moves`, `Lanes`, `Patterns`, `Edits`, `Files`, `Sends`, `Switch`, `PunchIn`, `RunStart` then `RunCheck` and `PlayStart` then `PlayCheck` two seconds later, `MarksStart` then `MarksCheck` a second later, `Cleanup` |
| `OpenPointsHarness` | What was settled after the test plan's review (2026-12-23): Direction and Clock › Mode go straight to the option picked, a file slower than 10 BPM, Play after moving from a pause, what's locked while armed, takes with Undo and past the twentieth, a key set with Ctrl on the Mac, the Random count slider with Rec results on, quitting while playing, clearing what's empty, one Stop, Undo of a load, of a deletion's loop range and of Sound values, a latched run as one undo step, a file's canvas with Load sends off, a slider moved while playing. Written to compile against the code before too (prints PASS / FAIL) | `Setup`, `Straight`, `SlowFile`, `Resume`, `Locked`, `TakesUndo`, `TakesKept`, `OtherModifier`, `DragStart` then `DragPoll` (a simulated mouse, a few seconds; leave the real one alone meanwhile), `Quit`, `Empty`, `StopOnce`, `LoadUndone`, `SoundUndone`, `LatchedRun`, `CanvasHeld`, `LiveSlider`, `Cleanup` |
| `RecMovesHarness` | Rec moves, the Sound page's switch that records a slider's move into the frames as they play: its timing and values, what it replaces and what it leaves, one undo step a move, passes with Loop on, playback ending, seeking or starting under the hand, not during a recording from the Tempera, a parameter taken out of every frame, the sliders following the frames, reverse, files, the switch and its words (prints PASS / FAIL) | `Setup`, `Move`, `Loop`, `Stops`, `NotKept`, `Everywhere`, `Follow`, `FileAndPage`, `Cleanup` |
| `VoiceHarness` | Record › Voice: its switches, the Status voice check, Keys from notes passed on, Hold kept in the take, the click while armed (after `RecordTestHarness Setup`) | `Switches`, `KeyOn`, `KeyOff`, `HoldOff`, `Check` (Unity must run before it), `Arm`, `Beats`, `Disarm` |
| `CaptureHarness` | Not a test: stages the app for pictures (README, mock-up boards, before / after sheets) | `Stage <file.mid>` (loads a file as Load does, without the dialog; a silent output readies the transport; In / Out labelled "Tempera"), `Goto <n>` (frame n) |
| `SuiteHarness` | Not a test: keeps the Editor running for `run-all.sh`, which calls it at the start of each play session | `Watch <file>` (throws if the app has MIDI ports; until play mode ends, resumes the Editor whenever it's paused, and adds a line to the file saying why) |

In `TemperaTestHarness`, `play` reaches the frame manager through `Update`, so put `play` and the next step in
separate runs.

An error logged in play mode (`LogMan.LogError`, `Debug.LogError`) pauses the Editor when the Console's Error Pause is
on, and a paused Editor runs no Update, so keys (`UiHarness Key`) stop doing anything. A harness that logs an error on
purpose sets `EditorApplication.isPaused = false` straight after. Unity logs errors of its own too, such as its licence
messages. `run-all.sh` has the Editor resumed after any of them; with `run.sh` alone, look at `isPaused` when nothing moves.
