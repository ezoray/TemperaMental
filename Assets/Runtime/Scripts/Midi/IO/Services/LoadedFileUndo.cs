using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Midi.Core;
using TemperaMental.Settings;
using UnityEngine;

namespace TemperaMental.Midi.IO
{
    // What a loaded file replaces besides the frames: the tempo, the canvas and the Sound page's values, which go back
    // with them on Undo and Redo (the sequencer sees to the loop range). They're sent to the Tempera as a loaded file's
    // are, so not at all with Load sends off.
    public sealed class LoadedFileUndo : IUndoCompanion
    {
        readonly MidiTempoManager tempoManager;
        readonly MidiSettingsManager settingsManager;
        readonly CanvasManager canvasManager;
        readonly SoundParameterManager parameterManager;

        sealed class State
        {
            public int Bpm;
            public int Canvas;
            public int[] SoundByControl;
        }

        public LoadedFileUndo(MidiTempoManager tempoManager, MidiSettingsManager settingsManager, CanvasManager canvasManager,
            SoundParameterManager parameterManager)
        {
            this.tempoManager = tempoManager;
            this.settingsManager = settingsManager;
            this.canvasManager = canvasManager;
            this.parameterManager = parameterManager;
        }

        public object CaptureForUndo(UndoKind kind) => kind != UndoKind.Load ? null : new State
        {
            Bpm = tempoManager.GetBpm(),
            Canvas = canvasManager.Program,
            SoundByControl = parameterManager.PublishedBaseByControl
        };

        public void RestoreFromUndo(object state, UndoKind kind)
        {
            var kept = (State)state;
            bool isSent = parameterManager.IsLoadSending;

            // a canvas comes with its own sounds, so every value that's set follows it, not just those that differ
            bool isCanvasSent = canvasManager.RestoreCanvas(kept.Canvas, isSent);
            parameterManager.RestoreValues(kept.SoundByControl, isSent, isAll: isCanvasSent);

            // Max BPM may have been lowered since
            tempoManager.SetBpm(Mathf.Min(kept.Bpm, settingsManager.MaxBpm));
        }
    }
}
