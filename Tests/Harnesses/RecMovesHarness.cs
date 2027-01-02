using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Midi.Transforms;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// Play-mode checks for Rec moves (2027-01-02): a Sound slider's move recorded into the frames as they play. What the hand
// does is given to SoundParameterManager as the slider does it: Press, SetValue, Release. Prints PASS / FAIL. A fake output
// device records what the app sends. A call holds the main thread, so Pump runs the managers' Updates meanwhile.
public static class RecMovesHarness
{
    class CapturingDevice : IOutputDevice
    {
        public readonly ConcurrentQueue<MidiMessageData> Sent;
        public CapturingDevice(ConcurrentQueue<MidiMessageData> sent = null) { Sent = sent ?? new ConcurrentQueue<MidiMessageData>(); }
        public event EventHandler<MidiEventSentEventArgs> EventSent { add { } remove { } }
        public void PrepareForEventsSending() { }
        public void SendEvent(MidiEvent midiEvent) => Sent.Enqueue(MidiMessageData.FromEvent(midiEvent, Stopwatch.GetTimestamp()));
        public void Dispose() { }
    }

    const string DeviceKey = "tm_rm_dev";
    const int Density = 43, Volume = 40;    // Blue's

    static CapturingDevice device;
    static CapturingDevice Device => device ?? (device = new CapturingDevice((ConcurrentQueue<MidiMessageData>)AppDomain.CurrentDomain.GetData(DeviceKey)));

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>();
    static SoundParameterManager Sound => Find<SoundParameterManager>();
    static FrameManager Frames => Find<FrameManager>();
    static FrameSequenceManager Sequencer => Find<FrameSequenceManager>();
    static VisualElement Root => UiRoot.Instance.Root;

    const BindingFlags Any = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;

    static string Check(bool pass, string what) => (pass ? "PASS " : "FAIL ") + what + "\n";

    static int Index(int cc) => SoundParameterManager.IndexOf(cc);

    static void Pump(double milliseconds = 0, Action each = null)
    {
        var managers = new MonoBehaviour[] { Sequencer, Find<ClockEngine>(), Sound };
        var timer = Stopwatch.StartNew();
        do
        {
            foreach (MonoBehaviour manager in managers) manager.GetType().GetMethod("Update", Any).Invoke(manager, null);
            each?.Invoke();
            Thread.Sleep(5);
        } while (timer.Elapsed.TotalMilliseconds < milliseconds);
    }

    // until the sequencer plays this frame, and this far into it
    static bool PumpTo(int frame, double milliseconds = 0, Action each = null)
    {
        var timer = Stopwatch.StartNew();
        while (Sequencer.PlayFrame != frame && timer.Elapsed.TotalSeconds < 6) Pump(0, each);
        bool isThere = Sequencer.PlayFrame == frame;
        if (milliseconds > 0) Pump(milliseconds, each);
        return isThere;
    }

    static List<FrameEvent> Changes(int frame, int cc) =>
        Frames.PublishedSequence[frame - 1].Events.Where(e => e.IsControl && e.ControlNumber == cc).ToList();

    // "1: 0=30 | 2: 0=55 48=60"
    static string Lane(int cc) => string.Join(" | ", Enumerable.Range(1, Frames.PublishedSequence.Length).Select(f =>
        $"{f}:" + string.Concat(Changes(f, cc).Select(e => $" {e.Tick}={e.Value}"))));

    static List<int> Sent(int cc)
    {
        var list = new List<int>();
        while (Device.Sent.TryDequeue(out var m)) if (m.Kind == MidiMessageKind.ControlChange && m.Data1 == cc) list.Add(m.Data2);
        return list;
    }

    static (int value, SoundParameterManager.ValueKind kind) Shown(int cc)
    {
        T Get<T>(string name) => (T)typeof(SoundParameterManager).GetField(name, Any).GetValue(Sound);
        return (Get<int[]>("shownValues")[Index(cc)], (SoundParameterManager.ValueKind)Get<int[]>("shownKinds")[Index(cc)]);
    }

    static int UndoCount => ((IList)typeof(FrameManager).GetField("undoSteps", Any).GetValue(Frames)).Count;

    static string LastMessage => LogMan.History.Count > 0 ? LogMan.History[LogMan.History.Count - 1].Text : "";

    static Frame NewFrame(int cell, params FrameEvent[] events)
    {
        var groups = new ulong[4];
        groups[0] = 1UL << cell;
        return new Frame(new FrameSnapshot(groups, events.Length > 0 ? events : FrameEvent.None));
    }

    static void GoTo(int frame)
    {
        Find<FrameEventController>().ActionOnSelectedFrameChanged(frame);
        Find<FrameSequenceEventController>().ActionOnSelectedFrameChanged(frame);
        Pump();
    }

    static void StopAll()
    {
        Sound.Release();
        Sequencer.Stop();
        Sequencer.Stop();
        Pump(30);
    }

    // stopped at frame 1, each frame setting Blue density to its own value (-1 for none), Rec moves chosen, 120 BPM
    static void Begin(params int[] own)
    {
        StopAll();
        Sound.SetTarget(SoundTarget.Sequence);
        Sound.UnsetAll();
        Sequencer.ClearLoopRange();
        Sequencer.SetDirection(PlaybackDirection.Forward);
        SetLoop(false);
        Find<MidiTempoManager>().SetBpm(120);
        Frames.SetFrames(own.Select((v, i) => v < 0 ? NewFrame(i) : NewFrame(i, FrameEvent.Control(0, Density, v))).ToList());
        GoTo(1);
        Sound.SetTarget(SoundTarget.Moves);
        Pump(20);
        Sent(0);
    }

    static void SetLoop(bool isOn)
    {
        FieldInfo looped = typeof(FrameSequenceManager).GetField("isLooped", Any);
        if ((bool)looped.GetValue(Sequencer) != isOn) Sequencer.ToggleLooping();
    }

    static void Play() => Sequencer.TogglePlayPause(Frames.GetCurrentFrameNumber());

    public static string Setup()
    {
        var sent = new ConcurrentQueue<MidiMessageData>();
        AppDomain.CurrentDomain.SetData(DeviceKey, sent);
        device = new CapturingDevice(sent);
        Find<MidiOutputScheduler>().SetOutputDevice(device);
        Pump(50);
        return "ready";
    }

    // taken half way through frame 1, turned up, held still through frame 2, let go in frame 3; frame 4 is left alone
    public static string Move()
    {
        var sb = new StringBuilder();
        Begin(30, 55, 95, 70, 20);
        string before = Lane(Density);
        int steps = UndoCount;

        Play();
        PumpTo(1, 250);
        Sent(0);
        Sound.Press(Index(Density));
        int value = 30;
        Pump(150, () => { if (value < 110) Sound.SetValue(Index(Density), value += 4); });
        var moving = Shown(Density);
        int top = value;
        PumpTo(3, 120);
        var held = Sent(Density);
        Sound.Release();
        PumpTo(5, 100);
        var after = Sent(Density);
        StopAll();

        var first = Changes(1, Density);
        sb.Append(Check(first.Count > 4 && first[0].Tick == 0 && first[0].Value == 30 && first[1].Tick >= 44 && first[1].Tick <= 60 &&
                        first.Skip(1).All(e => e.Tick % 4 == 0) && first.Last().Value <= top,
            "the move starts where it was taken, one value a clock step, and what was before stays: " + Lane(Density)));
        sb.Append(Check(first.Skip(2).Zip(first.Skip(1), (b, a) => b.Tick > a.Tick && b.Value > a.Value).All(x => x), "its values rise in order"));
        sb.Append(Check(Changes(2, Density).Count == 1 && Changes(2, Density)[0].Equals(FrameEvent.Control(0, Density, top)) &&
                        Changes(3, Density).Count == 1 && Changes(3, Density)[0].Equals(FrameEvent.Control(0, Density, top)),
            $"held still, it replaces frame 2's 55 and frame 3's 95 with {top}"));
        sb.Append(Check(Changes(4, Density).Single().Value == 70 && Changes(5, Density).Single().Value == 20, "frames 4 and 5 keep theirs"));
        sb.Append(Check(!held.Contains(55) && !held.Contains(95) && held.LastOrDefault() == top, "while held, only the hand is sent: " + string.Join(" ", held)));
        sb.Append(Check(after.SequenceEqual(new[] { 70, 20 }), "let go, the later changes are sent: " + string.Join(" ", after)));
        sb.Append(Check(moving.kind == SoundParameterManager.ValueKind.Moving && moving.value == top, "the value shows as being moved: " + moving));
        sb.Append(Check(UndoCount == steps + 1, $"one undo step: {UndoCount - steps}"));

        // played again, it sends what was heard
        GoTo(1);
        Sent(0);
        Play();
        PumpTo(5, 100);
        var again = Sent(Density);
        StopAll();
        var expected = Enumerable.Range(1, 5).SelectMany(f => Changes(f, Density)).Select(e => e.Value).ToList();
        for (int i = expected.Count - 1; i > 0; i--) if (expected[i] == expected[i - 1]) expected.RemoveAt(i);
        // the value at frame 1 may be on the device already
        sb.Append(Check(again.SequenceEqual(expected) || again.SequenceEqual(expected.Skip(1)), $"played again: [{string.Join(" ", again)}] for [{string.Join(" ", expected)}]"));

        Frames.Undo();
        sb.Append(Check(Lane(Density) == before, "Undo puts all of it back: " + Lane(Density)));
        Frames.Redo();
        sb.Append(Check(Changes(2, Density).Single().Value == top, "Redo brings it again"));
        return sb.ToString();
    }

    // with Loop on: one slider on the first pass, another on the second, and the first one again
    public static string Loop()
    {
        var sb = new StringBuilder();
        Begin(-1, -1);
        int steps = UndoCount;
        SetLoop(true);
        Play();
        PumpTo(1, 200);
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 60);
        Pump(50);
        Sound.Release();
        string density = Lane(Density);
        PumpTo(2);
        PumpTo(1, 300);
        Sound.Press(Index(Volume));
        Sound.SetValue(Index(Volume), 90);
        Pump(50);
        Sound.Release();
        sb.Append(Check(Lane(Density) == density && Changes(1, Density).Count == 1 && Changes(1, Volume).Count == 1,
            $"the second pass adds to the first: density {Lane(Density)}, volume {Lane(Volume)}"));
        sb.Append(Check(UndoCount == steps + 2, "two undo steps"));

        // held for more than a whole pass: each frame is left with the one value
        Sound.Press(Index(Density));
        Pump(50);
        Sound.SetValue(Index(Density), 77);
        PumpTo(2);
        PumpTo(1);
        PumpTo(2, 300);
        Sound.Release();
        StopAll();
        sb.Append(Check(Changes(1, Density).Count == 1 && Changes(2, Density).All(e => e.Value == 77) && Changes(1, Density)[0].Value == 77,
            "held all the way round: " + Lane(Density)));
        sb.Append(Check(Changes(1, Volume).Count == 1, "the other slider's move is still there"));
        SetLoop(false);
        return sb.ToString();
    }

    // playback ended, or another frame gone to, under the hand
    public static string Stops()
    {
        var sb = new StringBuilder();
        Begin(30, 55);
        Play();
        PumpTo(2, 100);
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 80);
        Pump(700);
        string lane = Lane(Density);
        sb.Append(Check(Sequencer.State != PlaybackState.Playing && Frames.PublishedSequence.Length == 2, "playback has ended by itself: " + Sequencer.State));
        Sound.SetValue(Index(Density), 99);
        Pump(40);
        sb.Append(Check(Lane(Density) == lane, $"still held after the end, the slider changes nothing more: {lane} then {Lane(Density)}"));
        Sound.Release();
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 44);
        Sound.Release();
        sb.Append(Check(Changes(2, Density).Count == 1 && Changes(2, Density)[0].Equals(FrameEvent.Control(0, Density, 44)),
            "taken again while stopped, it sets the frame shown: " + Lane(Density)));

        Begin(-1, -1, -1, -1);
        Play();
        PumpTo(1, 150);
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 80);
        GoTo(3);
        Pump(100);
        Sound.Release();
        StopAll();
        sb.Append(Check(Changes(1, Density).Count == 1 && Changes(2, Density).Count == 0 && Changes(3, Density).FirstOrDefault().Value == 80 && Changes(4, Density).Count == 0,
            "another frame gone to while held: the move goes on there: " + Lane(Density)));

        // pressed before Play
        Begin(30, 55, 95);
        Sound.Press(Index(Density));
        Play();
        PumpTo(2, 100);
        Sound.Release();
        StopAll();
        sb.Append(Check(Changes(2, Density).Single().Value == 30 && Changes(3, Density).Single().Value == 95, "held from before Play: " + Lane(Density)));
        return sb.ToString();
    }

    // not kept during a recording from the Tempera, nor with Frame or Sequence chosen
    public static string NotKept()
    {
        var sb = new StringBuilder();
        Begin(30, 55, 95);
        string lane = Lane(Density);
        Play();
        Pump(100);
        Frames.SetTemperaRecordState(RecordState.Recording);
        Sent(0);
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 80);
        Pump(40);
        string said = LastMessage;
        sb.Append(Check(Sent(Density).Contains(80) && Lane(Density) == lane && said == "Sound moves aren't kept while recording from the Tempera",
            $"during a take a move is heard and not kept: “{said}”"));
        Sound.Release();
        Frames.SetTemperaRecordState(RecordState.Idle);
        StopAll();

        Begin(30, 55, 95);
        Sound.SetTarget(SoundTarget.Frame);
        Play();
        Pump(100);
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 80);
        Pump(40);
        Sound.Release();
        sb.Append(Check(Lane(Density) == lane, "nor with Frame chosen: " + Lane(Density)));
        StopAll();
        Sound.SetTarget(SoundTarget.Sequence);
        Play();
        Pump(100);
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 81);
        Pump(40);
        Sound.Release();
        sb.Append(Check(Lane(Density) == lane && Sound.GetValue(Index(Density)) == 81, "with Sequence it's the sequence's own"));
        StopAll();
        return sb.ToString();
    }

    public static string Everywhere()
    {
        var sb = new StringBuilder();
        Begin(30, 55, 95);
        Sound.SetTarget(SoundTarget.Sequence);
        Sound.SetValue(Index(Density), 64);
        Sound.SetTarget(SoundTarget.Moves);
        string lane = Lane(Density);
        int steps = UndoCount;
        Sound.UnsetInEveryFrame(Index(Density));
        Pump(40);
        string said = LastMessage;
        sb.Append(Check(Enumerable.Range(1, 3).All(f => Changes(f, Density).Count == 0) && UndoCount == steps + 1 && said == "Blue density unset in every frame",
            $"taken out of every frame in one step: “{said}”"));
        sb.Append(Check(Sent(Density).LastOrDefault() == 64, "the sequence's own value is sent again"));
        Sound.UnsetInEveryFrame(Index(Density));
        sb.Append(Check(LastMessage == "No frame changes Blue density" && UndoCount == steps + 1, $"with none left: “{LastMessage}”"));
        Frames.Undo();
        sb.Append(Check(Lane(Density) == lane, "Undo puts them back: " + Lane(Density)));

        // while playing, both that and the undo of a move send the sequence's own value
        SetLoop(true);
        Play();
        PumpTo(2, 50);
        Sent(0);
        Sound.UnsetInEveryFrame(Index(Density));
        Pump(40);
        var sent = Sent(Density);
        sb.Append(Check(sent.SequenceEqual(new[] { 64 }), "while playing it's sent at once: " + string.Join(" ", sent)));
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 12);
        Pump(40);
        Sound.Release();
        Pump(20);
        Sent(0);
        Frames.Undo();
        Pump(40);
        sent = Sent(Density);
        sb.Append(Check(sent.SequenceEqual(new[] { 64 }) && Lane(Density) == "1: | 2: | 3:",
            $"a move undone while playing: sent {string.Join(" ", sent)}, left {Lane(Density)}"));
        StopAll();
        SetLoop(false);
        return sb.ToString();
    }

    // the sliders follow the frames' moves as they play; reverse; the grid keeps what the frame's events have placed
    public static string Follow()
    {
        var sb = new StringBuilder();
        Begin(-1, -1, -1);
        Frames.SetFrames(new List<Frame>
        {
            NewFrame(0, FrameEvent.Control(0, Density, 20), FrameEvent.Control(48, Density, 90)),
            NewFrame(1, FrameEvent.Place(10, 1, 30)), NewFrame(2)
        });
        GoTo(1);
        sb.Append(Check(Shown(Density) == (90, SoundParameterManager.ValueKind.ThisFrame), "stopped, a frame shows where its moves end: " + Shown(Density)));
        Play();
        Pump(120);
        var early = Shown(Density);
        Pump(250);
        var late = Shown(Density);
        sb.Append(Check(early == (20, SoundParameterManager.ValueKind.ThisFrame) && late == (90, SoundParameterManager.ValueKind.ThisFrame),
            $"playing, its slider follows: {early} then {late}"));
        PumpTo(2, 150);
        sb.Append(Check(Shown(Density) == (90, SoundParameterManager.ValueKind.EarlierFrame), "and stays there in the next: " + Shown(Density)));

        int drawn = 0;
        Action count = () => drawn++;
        Frames.FrameDrawn += count;
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 50);
        Pump(60);
        Sound.Release();
        Frames.FrameDrawn -= count;
        sb.Append(Check(drawn == 0 && Changes(2, Density).Count > 0, "a move doesn't draw the frame again over its events"));
        StopAll();

        Begin(10, 20, 30, 40);
        GoTo(4);
        Sequencer.SetDirection(PlaybackDirection.Reverse);
        Play();
        PumpTo(3, 100);
        Sound.Press(Index(Density));
        Sound.SetValue(Index(Density), 99);
        PumpTo(2, 100);
        Sound.Release();
        StopAll();
        Sequencer.SetDirection(PlaybackDirection.Forward);
        sb.Append(Check(Changes(3, Density).Last().Value == 99 && Changes(2, Density).Single().Value == 99 && Changes(1, Density).Single().Value == 10 &&
                        Changes(4, Density).Single().Value == 40, "in reverse: " + Lane(Density)));
        return sb.ToString();
    }

    // saved and read again, and what the switch, the colours and the status line show
    public static string FileAndPage()
    {
        var sb = new StringBuilder();
        Begin(30, 55);
        Play();
        PumpTo(1, 150);
        Sound.Press(Index(Density));
        int value = 30;
        Pump(200, () => Sound.SetValue(Index(Density), ++value));
        Label shown = Root.Q("Sound" + Index(Density)).Q<Label>(className: "sound-value");
        string status = Root.Q<Label>("RecordStatus").text;
        bool isRed = shown.ClassListContains("sound-value--rec");
        Sound.Release();
        bool isRedAfter = shown.ClassListContains("sound-value--rec");
        StopAll();
        sb.Append(Check(isRed && !isRedAfter && status == "Rec moves" && Root.Q<Label>("RecordStatus").text == "",
            $"the value is red while it's held, and the status line says “{status}” while playing"));

        string lane = Lane(Density);
        var service = Find<MidiTransformService>();
        var file = service.FromFramesToMidiFile(Frames.GetFrames().ToList(), 120, -1, default, new List<Vector2Int>());
        Frames.SetFrames(service.FromMidiFileToFrames(file));
        sb.Append(Check(Lane(Density) == lane, "saved and read again, the same: " + lane));

        var seg = Root.Q("SoundTargetSeg");
        string Lit() => string.Join(",", seg.Children().Cast<Button>().Where(b => b.ClassListContains("seg-opt--on")).Select(b => b.text));
        var said = new List<string>();
        foreach (SoundTarget target in new[] { SoundTarget.Sequence, SoundTarget.Frame, SoundTarget.Moves })
        {
            Sound.SetTarget(target);
            said.Add($"{Lit()} / {Root.Q<Button>("UnsetAll").text} / {LastMessage}");
        }
        sb.Append(Check(said.SequenceEqual(new[]
        {
            "Sequence / Unset all / Sequence: changes are for the whole sequence", "Frame / Unset frame / Frame: changes go into frame 1",
            "Rec moves / Unset frame / Rec moves: play, then move a slider"
        }), "the switch: " + string.Join("; ", said)));
        return sb.ToString();
    }

    public static string Cleanup()
    {
        Begin(-1);
        Sound.SetTarget(SoundTarget.Sequence);
        Frames.SetFrames(new List<Frame> { new Frame() });
        Find<MidiOutputScheduler>().ClearOutputDevice();
        return "cleaned";
    }
}
