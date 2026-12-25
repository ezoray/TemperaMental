using System.Collections.Generic;
using System;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Interaction;
using TemperaMental.Applications.Config;
using TemperaMental.Logs;

namespace TemperaMental.Utils
{
    public static class MidiUtils
    {
        public static int GetBpmFromMidiFile(MidiFile midiFile)
        {
            try
            {
                var tempoMap = midiFile.GetTempoMap();
                var tempo = tempoMap.GetTempoAtTime(new MidiTimeSpan(0));
                int bpm = (int)Math.Round(tempo.BeatsPerMinute);
                return bpm;
            }
            catch (Exception ex)
            {
                int bpm = ConfigRegistry.Midi.DefaultBpm;
                LogMan.LogError($"Couldn't read that file's tempo, so it's set to {bpm}: {ex.Message}");
                UnityEngine.Debug.Log(ex);
                return bpm;
            }
        }

        // the Program Change at the start of the file (the Tempera canvas), or -1
        public static int GetProgramFromMidiFile(MidiFile midiFile)
        {
            foreach (TimedEvent timedEvent in midiFile.GetTimedEvents())
            {
                if (timedEvent.Time > 0) break;

                if (timedEvent.Event is ProgramChangeEvent programChange) return programChange.ProgramNumber;
            }

            return -1;
        }

        // the loop range from a LOOP_RANGE_<start>_<end> marker at the start of the file, or (0, 0)
        public static UnityEngine.Vector2Int GetLoopRangeFromMidiFile(MidiFile midiFile, string markerPrefix)
        {
            foreach (TimedEvent timedEvent in midiFile.GetTimedEvents())
            {
                if (timedEvent.Time > 0) break;

                if (timedEvent.Event is not MarkerEvent marker || !marker.Text.StartsWith(markerPrefix, System.StringComparison.Ordinal))
                    continue;

                string[] parts = marker.Text.Substring(markerPrefix.Length).Split('_');

                if (parts.Length == 2 && int.TryParse(parts[0], out int start) && int.TryParse(parts[1], out int end) &&
                    start > 0 && end >= start)
                    return new UnityEngine.Vector2Int(start, end);
            }

            return UnityEngine.Vector2Int.zero;
        }

        // CCs at the very start, before the first frame's marker, that aren't the emitter CCs: the Tempera's parameters,
        // as (CC, value). Those after it are the first frame's own sound changes
        public static List<UnityEngine.Vector2Int> GetParametersFromMidiFile(MidiFile midiFile, int activateCC, int placeCC, int removeCC,
            string frameStartPrefix = null)
        {
            var parameters = new List<UnityEngine.Vector2Int>();

            foreach (TimedEvent timedEvent in midiFile.GetTimedEvents())
            {
                if (timedEvent.Time > 0) break;

                if (frameStartPrefix != null && timedEvent.Event is MarkerEvent marker &&
                    marker.Text.StartsWith(frameStartPrefix, System.StringComparison.Ordinal)) break;

                if (timedEvent.Event is not ControlChangeEvent cc) continue;

                int number = cc.ControlNumber;
                if (number == activateCC || number == placeCC || number == removeCC) continue;

                parameters.Add(new UnityEngine.Vector2Int(number, cc.ControlValue));
            }

            return parameters;
        }

        public static int GetTotalFrames(MidiFile midiFile)
        {
            short ticksPerQuarterNote = ((TicksPerQuarterNoteTimeDivision)midiFile.TimeDivision).TicksPerQuarterNote;

            MidiTimeSpan duration = midiFile.GetDuration<MidiTimeSpan>();
            long lastTick = (long)duration;

            return (int)(lastTick / ticksPerQuarterNote);
        }
    }
}
