#!/bin/zsh
# Runs every play-mode harness, each in a fresh play mode session, and logs what each entry returns.
#   ./Tests/Harnesses/run-all.sh [log file]      (default Logs/harness-suite.log, git-ignored)
# Takes several minutes; run it in the background. Saves the settings first and restores them at the end, and stops
# play mode when done. Most entries print measurements to read, not PASS / FAIL: compare with the last good run.
# The log ends with the counts, which are printed too, after the lines behind them; the exit status is 1 if anything failed.
#   FAIL   a check that failed, or an entry that never finished or said nothing
#   !!!    an entry that didn't run or threw. A session that has MIDI ports is one too, and ends the run there: what the
#          harnesses do must never reach anyone's gear
#   ~~~    the Editor was paused, by an error of the app's or of Unity's own, and SuiteHarness resumed it
cd "$(dirname "$0")/../.."
P=--project-path=$PWD
R=./Tests/Harnesses/run.sh
LOG=${1:-$PWD/Logs/harness-suite.log}
NOTES=$(mktemp -t harness-notes)   # where SuiteHarness says that it resumed the Editor
mkdir -p "$(dirname "$LOG")"
: > $LOG

fresh() {
  notes
  local said try
  if said=$(./Tests/Harnesses/play.sh 2>&1); then
    sleep 6
    # on a busy Mac play mode can take longer than that to start
    for try in {1..5}; do
      said=$($R SuiteHarness Watch "$NOTES" 2>&1) && return
      [[ $said == *"MIDI ports"* ]] && break
      sleep 5
    done
  fi
  echo "!!! the run ended here: $said" >> $LOG
  finish
}
run() {
  notes
  echo "### $*" >> $LOG
  $R "$@" >> $LOG 2>&1 || echo "!!! run failed: $*" >> $LOG
  # only a ...Start may answer "running": an entry that asks for a result does so once it has had its time
  case "$(tail -n 2 $LOG)" in
    "### $*"$'\n'running) [[ $2 == *Start ]] || echo "FAIL never finished: $*" >> $LOG ;;
    "### $*") echo "FAIL said nothing: $*" >> $LOG ;;
  esac
}
notes() { [ -s $NOTES ] && cat $NOTES >> $LOG && : > $NOTES }
pause() { sleep "$1"; }
count() { grep -cE "$1" $LOG }
# stops play mode, puts the settings back (which needs no play mode), and ends with the counts
finish() {
  unity command editor.playmode stop $P --result-only >/dev/null 2>&1; sleep 2
  notes; rm -f $NOTES
  if grep -q '^### UiHarness Prefs$' $LOG; then
    run UiHarness RestorePrefs "$(sed -n '/^### UiHarness Prefs$/{n;p;q;}' $LOG)"
  fi
  local failed=$(count 'FAIL|^!!!')
  local counts="passed $(count '^ *PASS'), failed $failed, entries $(count '^###'), pauses $(count '^~~~')"
  grep -nE 'FAIL|^!!!|^~~~' $LOG
  echo $counts
  echo "===== done\n$counts" >> $LOG
  [ $failed -eq 0 ]; exit
}

fresh
run UiHarness Prefs

echo "===== ClockTestHarness" >> $LOG
run ClockTestHarness Setup
run ClockTestHarness ToggleLoop
run ClockTestHarness Play; pause 4; run ClockTestHarness Measure
run ClockTestHarness StopAll
run ClockTestHarness Transport
run ClockTestHarness StartOrder
run ClockTestHarness LatchShiftRight; pause 3; run ClockTestHarness Measure
run ClockTestHarness Unlatch
run ClockTestHarness ModeInternal
run ClockTestHarness Play; pause 3; run ClockTestHarness Measure
run ClockTestHarness StopAll
echo "===== JitterHarness" >> $LOG
run ClockTestHarness Setup
run ClockTestHarness Play
run JitterHarness Begin; pause 8; run JitterHarness End
run JitterHarness Run 3
run ClockTestHarness StopAll
run ClockTestHarness Cleanup

fresh
echo "===== ReceiveTestHarness" >> $LOG
run ReceiveTestHarness Setup
run ReceiveTestHarness Master "bpm:120 pulses:48"
run ReceiveTestHarness Master "start pulses:48 stop"
run ReceiveTestHarness Master "spp:16 continue pulses:30 stop"
run ReceiveTestHarness Master "bpm:100 pulses:24 play pulses:48 appstop"
run ReceiveTestHarness Master "bpm:120 start pulses:12 gap:700 pulses:24 stop"
run ReceiveTestHarness LatchShiftRight
run ReceiveTestHarness Master "pulses:96"
run ReceiveTestHarness ResetAll
run ReceiveTestHarness Status
run ReceiveTestHarness Cleanup

fresh
echo "===== TemperaTestHarness" >> $LOG
run TemperaTestHarness Setup
run TemperaTestHarness Run "follow:1 sel:0 on:0 on:63 sel:3 on:30 sel:1 on:12 off:0 state"
run TemperaTestHarness Run "follow:0 sel:2 on:5 state"
run TemperaTestHarness Run "follow:1 twolane:0 sel:1 on:1 twolane:0 state"
run TemperaTestHarness Run "ch:15 on:40 ch:16 state"
run TemperaTestHarness Run "newframe pick:2 sel:3 on:40 state"
run TemperaTestHarness Run "play"
run TemperaTestHarness Run "sel:0 on:50 state"
run TemperaTestHarness Run "stop"
run TemperaTestHarness Run "state"
run TemperaTestHarness Cleanup

fresh
echo "===== EventsTestHarness" >> $LOG
run EventsTestHarness Setup
run EventsTestHarness Reset
run EventsTestHarness Play internal
run EventsTestHarness Play send
run EventsTestHarness Reverse
run EventsTestHarness Receive warm
run EventsTestHarness Receive cold
run EventsTestHarness Transforms
run EventsTestHarness Edits
run EventsTestHarness Files
run EventsTestHarness PauseStart; pause 1; run EventsTestHarness PauseCheck
run EventsTestHarness DisplayStart; pause 1; run EventsTestHarness DisplayCheck
run EventsTestHarness LatchStart; pause 2; run EventsTestHarness LatchCheck
run EventsTestHarness Cleanup

fresh
echo "===== RecordTestHarness" >> $LOG
run RecordTestHarness Setup
for e in ReplaceTouch ReplaceStartLength OverdubNow PunchIn; do run RecordTestHarness $e; done
run RecordTestHarness Receive start
run RecordTestHarness Receive touch
for e in Notes OverdubNotes TouchOnBeat HoldInTake NoteTouch Transforms UiStates; do run RecordTestHarness $e; done
for e in Paused PunchInOnBeat Disarm CallOff ArmedChange ReceiveArmed GridWhileRecording; do run RecordTestHarness $e; done
run RecordTestHarness TakeUndoStart; pause 10; run RecordTestHarness TakeUndoPoll
run RecordTestHarness Cleanup

fresh
echo "===== VoiceTestHarness" >> $LOG
run VoiceTestHarness Setup
for e in PlayNotes StartInside PauseResume Loop; do run VoiceTestHarness $e; done
run VoiceTestHarness CanvasStep; pause 2; run VoiceTestHarness CanvasCheck
for e in CanvasFile Hold Transforms QuitRelease; do run VoiceTestHarness $e; done
run VoiceTestHarness Cleanup

fresh
echo "===== NextRoundHarness" >> $LOG
for e in Setup Undo EditTools Mute Loop CountIn Tap Sound Files Cleanup; do run NextRoundHarness $e; done

fresh
echo "===== ThirdRoundHarness" >> $LOG
for e in Setup Parameters PerFrame Files Hold Arm Takes Log Keys Sections Cleanup; do run ThirdRoundHarness $e; done

fresh
echo "===== VoiceHarness" >> $LOG
run RecordTestHarness Setup
run VoiceHarness Switches
run VoiceHarness KeyOn; pause 1; run VoiceHarness Check
run VoiceHarness HoldOff; pause 1; run VoiceHarness Check
run VoiceHarness KeyOff; pause 1; run VoiceHarness Check
run VoiceHarness Arm; pause 2; run VoiceHarness Beats; pause 1.3; run VoiceHarness Beats
run VoiceHarness Disarm
run RecordTestHarness Cleanup

fresh
echo "===== WorkflowHarness" >> $LOG
run WorkflowHarness Setup
run WorkflowHarness Slider
run WorkflowHarness MouseStart; pause 18; run WorkflowHarness MousePoll
for e in LoadNothing OldFiles ResetLatch Unlatch TradePlaces Cleanup; do run WorkflowHarness $e; done

fresh
echo "===== OpenBugsHarness" >> $LOG
for e in Setup Transforms Notes FailedPort Frames; do run OpenBugsHarness $e; done
pause 1; run OpenBugsHarness LoopFitCheck
run OpenBugsHarness UiStart; pause 2; run OpenBugsHarness UiCheck
run OpenBugsHarness Cleanup

fresh
echo "===== OverlapHarness" >> $LOG
for e in Setup Moves Lanes Patterns Edits Files Sends Switch PunchIn; do run OverlapHarness $e; done
run OverlapHarness RunStart; pause 2; run OverlapHarness RunCheck
run OverlapHarness PlayStart; pause 2; run OverlapHarness PlayCheck
run OverlapHarness MarksStart; pause 1; run OverlapHarness MarksCheck
run OverlapHarness Cleanup

fresh
echo "===== OpenPointsHarness" >> $LOG
for e in Setup Straight SlowFile Resume Locked TakesUndo TakesKept OtherModifier; do run OpenPointsHarness $e; done
run OpenPointsHarness DragStart; pause 4; run OpenPointsHarness DragPoll
for e in Quit Empty StopOnce LoadUndone SoundUndone LatchedRun CanvasHeld LiveSlider Cleanup; do run OpenPointsHarness $e; done

fresh
echo "===== RecMovesHarness" >> $LOG
for e in Setup Move Loop Stops NotKept Everywhere Follow FileAndPage Cleanup; do run RecMovesHarness $e; done

fresh
echo "===== UiHarness" >> $LOG
for p in Compose Play Transform Record Sound Setup; do run UiHarness Page $p; run UiHarness State; done
run UiHarness Press ClockTo
run UiHarness Press ClockTo
run UiHarness Press ChannelPlus
run UiHarness Press ChannelMinus
run UiHarness Press ClockModeSeg:1
run UiHarness Press ClockModeSeg:0
for s in RecordLengthSeg:3 RecordLengthSeg:6 FollowSeg:0 FollowSeg:1 LatchSeg:1 LatchSeg:0 SoundTargetSeg:1 SoundTargetSeg:2 SoundTargetSeg:0 LoadSendsSeg:0 LoadSendsSeg:1 SoundSectionSeg:1 SetupSectionSeg:0; do run UiHarness Press $s; done
for k in F1 F2 F3 F4 F5 F6 Digit2 LeftShift+Digit1 LeftMeta+Z Y; do run UiHarness Key $k; done
run UiHarness Draw
run UiHarness ClickCell 3,4
run UiHarness Frame
run UiHarness Record
run UiHarness Record
run UiHarness RecordColour
run UiHarness Play
run UiHarness Pulses 2
run UiHarness StopPlayback
run UiHarness State

finish
