using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Text;
using System.Threading;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Midi.Transforms;
using TemperaMental.UI.Playbacks;
using TemperaMental.Utils;
using UnityEngine;
using Object = UnityEngine.Object;

// Play-mode tests for the round after the pages: undo / redo, the edit tools, mute, loop range, direction, count-in,
// Tap, the Sound parameters and what files keep. A fake output device records what the app sends.
public static class NextRoundHarness
{
    class CapturingDevice : IOutputDevice
    {
        readonly ConcurrentQueue<MidiMessageData> sent;
        public CapturingDevice(ConcurrentQueue<MidiMessageData> sent) { this.sent = sent; }
        public event EventHandler<MidiEventSentEventArgs> EventSent { add { } remove { } }
        public void PrepareForEventsSending() { }
        public void SendEvent(MidiEvent midiEvent) => sent.Enqueue(MidiMessageData.FromEvent(midiEvent, Stopwatch.GetTimestamp()));
        public void Dispose() { }
    }

    static ConcurrentQueue<MidiMessageData> Captured => (ConcurrentQueue<MidiMessageData>)AppDomain.CurrentDomain.GetData("tm_nr_cap");

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>();

    static readonly string[] Colours = { "Blue", "Red", "Yellow", "Green" };

    public static string Setup()
    {
        var captured = new ConcurrentQueue<MidiMessageData>();
        AppDomain.CurrentDomain.SetData("tm_nr_cap", captured);

        Find<MidiOutputScheduler>().SetOutputDevice(new CapturingDevice(captured));
        Find<ClockEventController>().ActionOnClockRoutingChanged(new ClockRouting(null, ClockDestination.SameAsOut, null, true));
        Find<ClockEngine>().SetClockMode(ClockMode.Internal);
        Find<MidiTempoManager>().SetBpm(600);

        Thread.Sleep(60);
        Drain();
        return "ready";
    }

    static List<string> Drain()
    {
        var list = new List<string>();
        while (Captured.TryDequeue(out var m))
            list.Add(m.Kind == MidiMessageKind.ControlChange ? $"CC{m.Data1}={m.Data2}" : m.Kind.ToString());
        return list;
    }

    static ulong[] Groups(params (int emitter, int cell)[] cells)
    {
        var g = new ulong[4];
        foreach (var (e, c) in cells) g[e] |= 1UL << c;
        return g;
    }

    static string Describe(FrameSnapshot frame)
    {
        var cells = new List<string>();
        for (int c = 0; c < 4; c++)
            for (int i = 0; i < 64; i++)
                if ((frame.StartGroups[c] & (1UL << i)) != 0) cells.Add($"{Colours[c]}@{i}");
        string events = string.Join(", ", frame.Events.Select(e => e.ToString()));
        return $"[{string.Join(" ", cells)}]" + (events.Length > 0 ? " {" + events + "}" : "");
    }

    static string Sequence()
    {
        var frames = Find<FrameManager>();
        return string.Join(" | ", frames.PublishedSequence.Select((f, i) => $"{i + 1}:{Describe(f)}")) + $"  (current {frames.GetCurrentFrameNumber()})";
    }

    // one frame per number, each with an emitter at the cell of its number, so a played frame can be told from the CCs
    static void NumberedFrames(int count)
    {
        var list = new List<Frame>();
        for (int i = 1; i <= count; i++) list.Add(new Frame(new FrameSnapshot(Groups((0, i)), FrameEvent.None)));
        Find<FrameManager>().SetFrames(list);
    }

    static string Check(bool pass, string what) => (pass ? "PASS " : "FAIL ") + what + "\n";

    // --- undo and redo ---

    public static string Undo()
    {
        var frames = Find<FrameManager>();
        var sb = new StringBuilder();

        frames.MarkUndoStep();
        frames.SetFrames(new List<Frame> { new Frame(new FrameSnapshot(Groups((1, 18)), FrameEvent.None)) });
        string loaded = Sequence();

        // two separate strokes, then a clear
        frames.MarkUndoStep();
        frames.SetEmitterType(0);
        frames.AddEmitter(new Vector2Int(0, 7));
        frames.AddEmitter(new Vector2Int(1, 7));
        string strokeOne = Sequence();

        frames.MarkUndoStep();
        frames.AddEmitter(new Vector2Int(2, 7));
        string strokeTwo = Sequence();

        frames.MarkUndoStep();
        frames.ClearFrame();

        frames.Undo();
        sb.Append(Check(Sequence() == strokeTwo, "undo clear: " + Sequence()));
        frames.Undo();
        sb.Append(Check(Sequence() == strokeOne, "undo second stroke (one step for its one cell)"));
        frames.Undo();
        sb.Append(Check(Sequence() == loaded, "undo first stroke (one step for both cells): " + Sequence()));
        frames.Redo();
        sb.Append(Check(Sequence() == strokeOne, "redo first stroke"));

        // a new edit drops what could be redone
        frames.MarkUndoStep();
        frames.InsertFrame();
        frames.Redo();
        sb.Append(Check(frames.PublishedSequence.Length == 2, "redo after a new edit does nothing: " + frames.PublishedSequence.Length + " frames"));

        frames.MarkUndoStep();
        frames.DeleteAllFrames();
        frames.Undo();
        sb.Append(Check(frames.PublishedSequence.Length == 2, "undo delete all brings both frames back"));

        // transform results between two presses are one step
        frames.MarkUndoStep();
        string beforeRun = Sequence();
        frames.ReceiveTransformResult(new FrameSnapshot(Groups((2, 5)), FrameEvent.None));
        frames.ReceiveTransformResult(new FrameSnapshot(Groups((2, 6)), FrameEvent.None));
        frames.ReceiveTransformResult(new FrameSnapshot(Groups((2, 7)), FrameEvent.None));
        frames.Undo();
        sb.Append(Check(Sequence() == beforeRun, "a run of transform results is one step"));

        sb.Append($"can undo {frames.CanUndo}, can redo {frames.CanRedo}");
        return sb.ToString();
    }

    // --- edit tools ---

    public static string EditTools()
    {
        var frames = Find<FrameManager>();
        var sb = new StringBuilder();

        frames.MarkUndoStep();
        var content = new FrameSnapshot(Groups((0, 1), (1, 2), (1, 3)), new[] { FrameEvent.Place(10, 1, 9), FrameEvent.Place(20, 0, 8), FrameEvent.Remove(30, 2) });
        frames.SetFrames(new List<Frame> { new Frame(content), new Frame(new FrameSnapshot(Groups((3, 4)), FrameEvent.None)) });

        frames.SetEmitterType(1);
        frames.MarkUndoStep();
        frames.ClearDrawColour();
        string cleared = Describe(frames.PublishedSequence[0]);
        sb.Append(Check(cleared == "[Blue@1] {t20 place Blue@8, t30 remove @2}", "clear Red: " + cleared));

        frames.Undo();
        sb.Append(Check(Describe(frames.PublishedSequence[0]) == Describe(content), "undo clear Red"));

        frames.MarkUndoStep();
        frames.MoveFrame(1);
        sb.Append(Check(frames.GetCurrentFrameNumber() == 2 && Describe(frames.PublishedSequence[1]) == Describe(content),
            "move frame later: " + Sequence()));
        frames.MarkUndoStep();
        frames.MoveFrame(1);
        sb.Append(Check(frames.GetCurrentFrameNumber() == 2, "can't move the last frame later"));
        frames.MarkUndoStep();
        frames.MoveFrame(-1);
        sb.Append(Check(frames.GetCurrentFrameNumber() == 1 && Describe(frames.PublishedSequence[0]) == Describe(content), "move it back"));

        bool before = frames.IsErasing;
        frames.ToggleEraseTool();
        bool on = frames.IsErasing;
        frames.ToggleEraseTool();
        sb.Append(Check(!before && on && !frames.IsErasing, "erase tool toggles"));

        return sb.ToString();
    }

    // --- mute ---

    public static string Mute()
    {
        var frames = Find<FrameManager>();
        var mute = Find<MuteManager>();
        var scheduler = Find<MidiOutputScheduler>();
        var sb = new StringBuilder();

        frames.SetFrames(new List<Frame> { new Frame(new FrameSnapshot(Groups((0, 1), (1, 2), (1, 3)), FrameEvent.None)) });
        Thread.Sleep(80);
        Drain();

        mute.ToggleMute(1);
        Thread.Sleep(60);
        var sent = Drain();
        sb.Append(Check(string.Join(" ", sent) == "CC10=1 CC12=2 CC12=3", "mute Red takes its emitters off: " + string.Join(" ", sent)));

        // a placement of a muted colour isn't sent
        scheduler.EnqueueAddEmitter(1, 20);
        Thread.Sleep(40);
        sent = Drain();
        sb.Append(Check(sent.Count == 0, "a Red placement while muted sends nothing: " + string.Join(" ", sent)));

        // ... but it still takes the cell from what the device showed
        scheduler.EnqueueAddEmitter(1, 1);
        Thread.Sleep(40);
        sent = Drain();
        sb.Append(Check(string.Join(" ", sent) == "CC12=1", "a Red placement over Blue removes the Blue: " + string.Join(" ", sent)));

        mute.ToggleMute(1);
        Thread.Sleep(60);
        sent = Drain();
        sb.Append(Check(string.Join(" ", sent) == "CC10=1 CC11=1 CC11=2 CC11=3 CC11=20", "unmute sends Red back: " + string.Join(" ", sent)));

        sb.Append(Check(!mute.IsMuted(1) && !scheduler.IsMuted(1), "unmuted"));
        return sb.ToString();
    }

    // --- loop range and direction ---

    // plays and returns the frame numbers played, in order, read from the sequencer as they change
    static List<int> PlayAndWatch(int initialFrame, int milliseconds)
    {
        var sequencer = Find<FrameSequenceManager>();
        var played = new List<int>();
        int last = -1;
        var timer = Stopwatch.StartNew();

        sequencer.TogglePlayPause(initialFrame);

        while (timer.ElapsedMilliseconds < milliseconds)
        {
            int frame = sequencer.PlayFrame;
            bool isPlaying = sequencer.State == PlaybackState.Playing;
            if (frame != last && isPlaying) { played.Add(frame); last = frame; }
            if (!isPlaying && played.Count > 0) break;
            Thread.Sleep(2);
        }

        sequencer.Stop();
        sequencer.Stop();
        return played;
    }

    static void SetLoop(bool on)
    {
        var sequencer = Find<FrameSequenceManager>();
        var looped = typeof(FrameSequenceManager).GetField("isLooped", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
        if ((bool)looped.GetValue(sequencer) != on) sequencer.ToggleLooping();
    }

    public static string Loop()
    {
        var sequencer = Find<FrameSequenceManager>();
        var sb = new StringBuilder();
        NumberedFrames(6);

        // 600 BPM: 100 ms a frame
        SetLoop(true);
        sequencer.SetDirection(PlaybackDirection.Forward);
        sequencer.SetLoopRange(2, 4);
        var played = PlayAndWatch(1, 950);
        sb.Append(Check(string.Join(" ", played).StartsWith("1 2 3 4 2 3 4 2"), "forward, range 2-4, from 1: " + string.Join(" ", played)));

        played = PlayAndWatch(5, 950);
        sb.Append(Check(string.Join(" ", played).StartsWith("5 6 2 3 4 2"), "forward, range 2-4, from 5 (after it): " + string.Join(" ", played)));

        sequencer.SetDirection(PlaybackDirection.Reverse);
        played = PlayAndWatch(4, 750);
        sb.Append(Check(string.Join(" ", played).StartsWith("4 3 2 4 3 2"), "reverse, range 2-4: " + string.Join(" ", played)));

        sequencer.SetDirection(PlaybackDirection.PingPong);
        played = PlayAndWatch(2, 1050);
        sb.Append(Check(string.Join(" ", played).StartsWith("2 3 4 3 2 3 4 3"), "ping-pong, range 2-4: " + string.Join(" ", played)));

        sequencer.ClearLoopRange();
        played = PlayAndWatch(1, 1250);
        sb.Append(Check(string.Join(" ", played).StartsWith("1 2 3 4 5 6 5 4 3 2 1 2"), "ping-pong, all frames: " + string.Join(" ", played)));

        SetLoop(false);
        played = PlayAndWatch(1, 1500);
        sb.Append(Check(string.Join(" ", played) == "1 2 3 4 5 6 5 4 3 2 1", "ping-pong, Loop off, there and back once: " + string.Join(" ", played)));

        sequencer.SetDirection(PlaybackDirection.Forward);
        sequencer.SetLoopRange(2, 4);
        played = PlayAndWatch(1, 900);
        sb.Append(Check(string.Join(" ", played) == "1 2 3 4 5 6", "Loop off ignores the range: " + string.Join(" ", played)));

        sequencer.SetLoopStart(3);
        sb.Append(Check(sequencer.LoopRange == new Vector2Int(3, 4), "loop start 3 keeps end 4: " + sequencer.LoopRange));
        sequencer.SetLoopEnd(2);
        sb.Append(Check(sequencer.LoopRange == new Vector2Int(1, 2), "loop end before the start starts it at 1: " + sequencer.LoopRange));
        sequencer.ClearLoopRange();
        sb.Append(Check(sequencer.LoopRange == Vector2Int.zero, "cleared"));

        return sb.ToString();
    }

    // --- count-in ---

    public static string CountIn()
    {
        var sequencer = Find<FrameSequenceManager>();
        var engine = Find<ClockEngine>();
        var sb = new StringBuilder();
        NumberedFrames(4);
        SetLoop(false);
        sequencer.SetDirection(PlaybackDirection.Forward);

        // Send with Start/Stop so the Start can be timed; 600 BPM is 100 ms a beat
        engine.SetClockMode(ClockMode.Send);
        engine.SetTransportSent(true);
        Thread.Sleep(50);
        Drain();

        sequencer.SetCountInBeats(4);
        sequencer.ArmRecording(RecordMode.Overdub, 0);
        long pressed = Stopwatch.GetTimestamp();
        sequencer.TogglePlayPause(1);

        bool sawCountIn = false;
        var timer = Stopwatch.StartNew();
        while (timer.ElapsedMilliseconds < 700)
        {
            if (sequencer.IsCountingIn) { sawCountIn = true; }
            Thread.Sleep(2);
        }

        var session = sequencer.RecordingSession;
        var startMessages = new List<double>();
        var firstFrameCc = -1.0;
        while (Captured.TryDequeue(out var m))
        {
            double ms = (m.Timestamp - pressed) * 1000.0 / Stopwatch.Frequency;
            if (m.Kind == MidiMessageKind.Start) startMessages.Add(ms);
            // frame 1 is already on the device, so frame 2 (one beat into the recording) is the first placement sent
            if (m.Kind == MidiMessageKind.ControlChange && m.Data1 == 11 && m.Data2 == 2 && firstFrameCc < 0) firstFrameCc = ms;
        }

        sequencer.Stop();
        sequencer.Stop();
        sequencer.SetCountInBeats(0);
        engine.SetClockMode(ClockMode.Internal);

        double sessionStart = session != null ? (session.StartTimestamp - pressed) * 1000.0 / Stopwatch.Frequency : -1;
        sb.Append(Check(sawCountIn, "counted in"));
        sb.Append(Check(session != null && sessionStart > 380 && sessionStart < 420, $"recording starts 4 beats after Play: {sessionStart:F1} ms"));
        sb.Append(Check(startMessages.Count == 1 && startMessages[0] > 380 && startMessages[0] < 420,
            "one Start, with the recording: " + string.Join(", ", startMessages.Select(t => t.ToString("F1")))));
        sb.Append(Check(firstFrameCc > 480 && firstFrameCc < 520, $"frame 2 sent a beat into the recording: {firstFrameCc:F1} ms"));
        return sb.ToString();
    }

    // --- Tap ---

    public static string Tap()
    {
        var ui = Find<PlaybackUIManager>();
        var tempo = Find<MidiTempoManager>();
        var before = tempo.GetBpm();

        // four taps half a second apart: 120 BPM. The slider passes it on in its own event, so Unity needn't run
        for (int i = 0; i < 4; i++)
        {
            ui.OnClickTap();
            if (i < 3) Thread.Sleep(500);
        }

        int after = tempo.GetBpm();
        string result = Check(Math.Abs(after - 120) <= 1, $"four taps 500 ms apart: {before} -> {after} BPM");
        tempo.SetBpm(600);
        return result;
    }

    // --- Sound parameters ---

    public static string Sound()
    {
        var parameters = Find<SoundParameterManager>();
        var sb = new StringBuilder();
        Drain();

        parameters.UnsetAll();
        parameters.SetValue(0, 100);   // Blue volume, CC 40
        int cutoff = SoundParameterManager.IndexOf(24);
        parameters.SetTarget(SoundTarget.Sequence);
        parameters.SetValue(cutoff, 88);   // Filter cutoff, CC 24
        parameters.SetValue(cutoff, 90);
        sb.Append(Check(parameters.GetSetParameters().Count == 2, "two set"));

        // sent from Update: let a few frames run first (this harness call holds the main thread, so call it)
        var update = typeof(SoundParameterManager).GetMethod("Update", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
        update.Invoke(parameters, null);
        Thread.Sleep(40);
        var sent = Drain();
        sb.Append(Check(string.Join(" ", sent) == "CC40=100 CC24=90", "sent once each, latest value: " + string.Join(" ", sent)));

        parameters.SendAll();
        Thread.Sleep(40);
        sent = Drain();
        sb.Append(Check(string.Join(" ", sent) == "CC40=100 CC24=90", "send all: " + string.Join(" ", sent)));

        parameters.SetFromFile(new List<Vector2Int> { new Vector2Int(17, 30), new Vector2Int(2, 64), new Vector2Int(109, 5) });
        update.Invoke(parameters, null);
        Thread.Sleep(40);
        sent = Drain();
        var set = parameters.GetSetParameters();
        sb.Append(Check(set.Count == 2 && set.Contains(new Vector2Int(17, 30)) && set.Contains(new Vector2Int(109, 5)),
            "a file's set replaces them, unknown CCs ignored: " + string.Join(" ", set)));
        sb.Append(Check(sent.Count == 2, "and they're sent on load: " + string.Join(" ", sent)));

        parameters.UnsetAll();
        Thread.Sleep(40);
        sent = Drain();
        sb.Append(Check(parameters.GetSetParameters().Count == 0 && sent.Count == 0, "unset all sends nothing"));
        return sb.ToString();
    }

    // --- files keep the loop range and the parameters ---

    public static string Files()
    {
        var transform = Find<MidiTransformService>();
        var frames = new List<Frame> { new Frame(new FrameSnapshot(Groups((0, 1)), FrameEvent.None)), new Frame(), new Frame() };
        var parameters = new List<Vector2Int> { new Vector2Int(40, 100), new Vector2Int(24, 90) };

        MidiFile file = transform.FromFramesToMidiFile(frames, 120, 3, new Vector2Int(2, 3), parameters);

        var range = MidiUtils.GetLoopRangeFromMidiFile(file, "LOOP_RANGE_");
        var read = MidiUtils.GetParametersFromMidiFile(file, 10, 11, 12, "START_FRAME_NO_");
        var back = transform.FromMidiFileToFrames(file);

        var sb = new StringBuilder();
        sb.Append(Check(range == new Vector2Int(2, 3), "loop range kept: " + range));
        sb.Append(Check(read.Count == 2 && read[0] == parameters[0] && read[1] == parameters[1], "parameters kept: " + string.Join(" ", read)));
        sb.Append(Check(back.Count == 3 && back[0].GetSnapshot().StartGroups[0] == (1UL << 1), "frames unchanged: " + back.Count));
        sb.Append(Check(MidiUtils.GetProgramFromMidiFile(file) == 3, "canvas kept"));
        return sb.ToString();
    }

    public static string Cleanup()
    {
        var sequencer = Find<FrameSequenceManager>();
        sequencer.Stop();
        sequencer.Stop();
        sequencer.ClearLoopRange();
        sequencer.SetDirection(PlaybackDirection.Forward);
        sequencer.SetCountInBeats(0);
        sequencer.DisarmRecording();
        SetLoop(false);
        Find<SoundParameterManager>().UnsetAll();
        Find<MidiOutputScheduler>().ClearOutputDevice();
        Find<ClockEngine>().SetClockMode(ClockMode.Internal);
        return "cleaned";
    }
}
