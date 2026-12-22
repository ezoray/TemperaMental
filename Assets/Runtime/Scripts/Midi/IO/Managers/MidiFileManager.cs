using TemperaMental.Applications.Config;
using System;
using System.Collections.Generic;
using Melanchall.DryWetMidi.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Transforms;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.IO
{
    public class MidiFileManager : MonoBehaviour
    {
        [SerializeField] MidiFileService fileService;
        [SerializeField] MidiTransformService transformService;

        const string appendLog = "appended";
        const string loadLog = "loaded";

        [SerializeField] UnityEvent<int> onBpmLoaded;
        [SerializeField] UnityEvent<List<Frame>, bool> onFramesLoaded;

        // a loaded file's canvas (Program Change), or -1; not raised when appending
        [SerializeField] UnityEvent<int> onCanvasLoaded = new UnityEvent<int>();

        // a loaded file's loop range ((0, 0) for none) and Tempera parameters as (CC, value); not raised when appending
        [SerializeField] UnityEvent<Vector2Int> onLoopRangeLoaded = new UnityEvent<Vector2Int>();
        [SerializeField] UnityEvent<List<Vector2Int>> onParametersLoaded = new UnityEvent<List<Vector2Int>>();
        [SerializeField] UnityEvent onFramesSaved;

        // canvas: Program Change 0–127 saved with the frames, or -1 for none
        public void SaveAsMidiFile(IReadOnlyList<Frame> frames, int bpm, int canvas, Vector2Int loopRange = default,
            IReadOnlyList<Vector2Int> parameters = null)
        {
            try
            {
                MidiFile midiFile = transformService.FromFramesToMidiFile(frames, bpm, canvas, loopRange, parameters);

                if (fileService.TrySaveMidiFile(midiFile))
                {
                    LogMan.Log("File saved");

                    onFramesSaved?.Invoke();
                }
            }
            catch (Exception ex)
            {
                LogMan.LogError($"Error saving file: {ex}");
            }
        }

        public void LoadMidiFile(bool isAppend)
        {
            try
            {
                if (fileService.TryOpenMidiFile(out MidiFile midiFile, isAppend))
                    ApplyMidiFile(midiFile, isAppend);
            }
            catch (Exception ex)
            {
                LogMan.LogError($"Error loading file: {ex}");
            }
        }

        // a file without frames (a song from another program) changes nothing: its tempo, Program Change and CCs aren't
        // meant for the Tempera, and the Sound values they'd replace can't be brought back with Undo
        public void ApplyMidiFile(MidiFile midiFile, bool isAppend)
        {
            List<Frame> frames = transformService.FromMidiFileToFrames(midiFile);

            if (frames.Count == 0)
            {
                LogMan.LogWarning("No frames in that file, so nothing changed");
                return;
            }

            int bpm = MidiUtils.GetBpmFromMidiFile(midiFile);

            LogMan.Log($"File " + (isAppend ? appendLog : loadLog));

            onFramesLoaded?.Invoke(frames, isAppend);

            if (!isAppend)
            {
                onCanvasLoaded?.Invoke(MidiUtils.GetProgramFromMidiFile(midiFile));
                onLoopRangeLoaded?.Invoke(MidiUtils.GetLoopRangeFromMidiFile(midiFile, ConfigRegistry.Midi.LoopRangeMarkerPrefix));
                onParametersLoaded?.Invoke(MidiUtils.GetParametersFromMidiFile(midiFile, ConfigRegistry.Midi.ActivateCC,
                    ConfigRegistry.Midi.PlaceCC, ConfigRegistry.Midi.RemoveCC, ConfigRegistry.Midi.FrameStartPrefix));

                // last, so that a tempo over Max BPM is what the message line ends on. Appended frames join the sequence at
                // its own tempo
                onBpmLoaded?.Invoke(bpm);
            }
        }
    }
}
