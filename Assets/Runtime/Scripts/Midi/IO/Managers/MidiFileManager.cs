using TemperaMental.Applications.Config;
using System;
using System.Collections.Generic;
using Melanchall.DryWetMidi.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Output;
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

        // what a load did, for its message
        CanvasManager canvasManager;
        SoundParameterManager parameterManager;
        MidiOutputScheduler outputScheduler;

        [SerializeField] UnityEvent<int> onBpmLoaded;
        [SerializeField] UnityEvent<List<Frame>, bool> onFramesLoaded;

        // a loaded file's canvas (Program Change), or -1; not raised when appending
        [SerializeField] UnityEvent<int> onCanvasLoaded = new UnityEvent<int>();

        // a loaded file's loop range ((0, 0) for none) and Tempera parameters as (CC, value); not raised when appending
        [SerializeField] UnityEvent<Vector2Int> onLoopRangeLoaded = new UnityEvent<Vector2Int>();
        [SerializeField] UnityEvent<List<Vector2Int>> onParametersLoaded = new UnityEvent<List<Vector2Int>>();
        [SerializeField] UnityEvent onFramesSaved;

        private void Awake()
        {
            canvasManager = FindAnyObjectByType<CanvasManager>();
            parameterManager = FindAnyObjectByType<SoundParameterManager>();
            outputScheduler = FindAnyObjectByType<MidiOutputScheduler>();
        }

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
                MidiFileService.ReportFailure("Couldn't save the file", ex.Message, ex);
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
                MidiFileService.ReportFailure("Couldn't load that file", ex.Message, ex);
            }
        }

        // a file without frames (a song from another program) changes nothing: its tempo, Program Change and CCs aren't
        // meant for the Tempera
        public void ApplyMidiFile(MidiFile midiFile, bool isAppend)
        {
            List<Frame> frames = transformService.FromMidiFileToFrames(midiFile);

            if (frames.Count == 0)
            {
                LogMan.LogWarning("No frames in that file, so nothing changed");
                return;
            }

            onFramesLoaded?.Invoke(frames, isAppend);

            // appended frames join the sequence at its own tempo, with its own canvas and Sound values
            if (isAppend)
            {
                LogMan.Log($"Appended {Counted(frames.Count, "frame")}");
                return;
            }

            onCanvasLoaded?.Invoke(MidiUtils.GetProgramFromMidiFile(midiFile));
            onLoopRangeLoaded?.Invoke(MidiUtils.GetLoopRangeFromMidiFile(midiFile, ConfigRegistry.Midi.LoopRangeMarkerPrefix));
            onParametersLoaded?.Invoke(MidiUtils.GetParametersFromMidiFile(midiFile, ConfigRegistry.Midi.ActivateCC,
                ConfigRegistry.Midi.PlaceCC, ConfigRegistry.Midi.RemoveCC, ConfigRegistry.Midi.FrameStartPrefix));

            LogMan.Log($"Loaded {Counted(frames.Count, "frame")}{DescribeSound()}");

            // last, so that a tempo outside the limits is what the message line ends on
            onBpmLoaded?.Invoke(MidiUtils.GetBpmFromMidiFile(midiFile));
        }

        // "; sent canvas 5 and 12 Sound values", or that they weren't: with Load sends off, or with no Out to send them to
        private string DescribeSound()
        {
            int canvas = canvasManager.Program;
            int valueCount = parameterManager.GetSetParameters().Count;

            var parts = new List<string>();
            if (canvas != CanvasManager.None) parts.Add($"canvas {canvas + 1}");
            if (valueCount > 0) parts.Add(Counted(valueCount, "Sound value"));
            if (parts.Count == 0) return "";

            string sound = string.Join(" and ", parts);
            return parameterManager.IsLoadSending && outputScheduler.HasOutput ? $"; sent {sound}" : $"; {sound} not sent";
        }

        private static string Counted(int count, string name) => $"{count} {name}{(count == 1 ? "" : "s")}";
    }
}
