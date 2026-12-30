#!/bin/zsh
# Starts play mode for the harnesses, afresh: the app has no MIDI ports (MidiPorts), so nothing it does before a harness's
# Setup, or after its Cleanup, reaches MIDI gear that's connected. Started with the Editor's own Play button, it has them all.
#   ./Tests/Harnesses/play.sh
project="$(cd "$(dirname "$0")/../.." && pwd)"
editor() { unity command "$@" --project-path="$project" --result-only 2>&1 }
editor editor.playmode stop >/dev/null; sleep 2
said=$(editor eval 'TemperaMental.Midi.Devices.MidiPorts.ExpectHarnessRun(); return "expected";')
[[ $said == *'"expected"'* ]] || { echo "Play mode wasn't started: the Editor couldn't be told to leave the MIDI ports out: $said" >&2; exit 1 }
editor editor.playmode start >/dev/null
