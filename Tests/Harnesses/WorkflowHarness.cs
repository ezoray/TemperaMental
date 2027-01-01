using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Text;
using System.Threading;
using Melanchall.DryWetMidi.Common;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Interaction;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.IO;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Midi.Transforms;
using TemperaMental.Transforms;
using TemperaMental.UI.Toolkit;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// Play-mode checks for places where one part of the app acts on another: the frame slider when the sequence gets
// shorter, which mouse presses draw on the grid, loading a file that holds no frames, files from 1.x, and what Reset
// all and Latch off leave behind. Buttons are pressed by name and the mouse is simulated through the input system, so
// these take the same path a user's click does. Prints PASS / FAIL. A fake output device records what the app sends.
public static class WorkflowHarness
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

    static ConcurrentQueue<MidiMessageData> Captured => (ConcurrentQueue<MidiMessageData>)AppDomain.CurrentDomain.GetData("tm_wf_cap");

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>();

    static VisualElement Root => UiRoot.Instance.Root;

    static string Check(bool pass, string what) => (pass ? "PASS " : "FAIL ") + what + "\n";

    public static string Setup()
    {
        var captured = new ConcurrentQueue<MidiMessageData>();
        AppDomain.CurrentDomain.SetData("tm_wf_cap", captured);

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

    static string Describe(ulong[] groups)
    {
        string[] colours = { "Blue", "Red", "Yellow", "Green" };
        var cells = new List<string>();
        for (int c = 0; c < 4; c++)
            for (int i = 0; i < 64; i++)
                if ((groups[c] & (1UL << i)) != 0) cells.Add($"{colours[c]}@{i}");
        return "[" + string.Join(" ", cells) + "]";
    }

    // frame n has one Blue emitter, at cell n, so what the grid and the Tempera show says which frame it is
    static void SetNumberedFrames(int count)
    {
        var list = new List<Frame>();
        for (int i = 1; i <= count; i++) list.Add(new Frame(new FrameSnapshot(Groups((0, i)), FrameEvent.None)));
        Find<FrameManager>().SetFrames(list);
    }

    static void SetFrame(params (int emitter, int cell)[] cells) =>
        Find<FrameManager>().SetFrames(new List<Frame> { new Frame(new FrameSnapshot(Groups(cells), FrameEvent.None)) });

    // a button by name as its key presses it, or as a click does (inside the UI's own event handling)
    static void Press(string name, bool isClick = false)
    {
        if (!isClick)
        {
            if (!UiRoot.Instance.Press(name)) throw new Exception("can't press " + name);
            return;
        }
        Submit(Root.Q<Button>(name), name);
    }

    // the Transform switch reads Shift, Swap, Rotate, Flip, Random: not TransformType's order
    static int TypeOption(TransformType type) => Root.Q("TransformTypeSeg").Children().OfType<Button>().ToList().FindIndex(b => b.text == type.ToString());

    static void PressSeg(string name, int option) => Submit(Root.Q(name)[option] as Button, name + ":" + option);

    static void Submit(Button button, string name)
    {
        if (button == null || !button.enabledInHierarchy) throw new Exception("can't press " + name);
        using (var click = NavigationSubmitEvent.GetPooled())
        {
            click.target = button;
            button.SendEvent(click);
        }
    }

    static string Text(string name) => Root.Q(name) is TextElement t ? t.text : "?";

    // --- the frame slider when the sequence gets shorter ---

    // the frame whose emitter the grid draws (0 for none, -1 for more than one)
    static int FrameOnGrid()
    {
        int found = 0;
        for (int i = 0; i < 64; i++)
        {
            Vector2Int p = EmitterUtils.IndexToPosition((byte)i);
            Color c = Root.Q($"Cell{p.x}{p.y}").resolvedStyle.unityBackgroundImageTintColor;
            if (!(c.b > 0.9f && c.r < 0.1f)) continue;
            if (found != 0) return -1;
            found = i;
        }
        return found;
    }

    static int FrameOnDevice()
    {
        Thread.Sleep(60);
        ulong blue = Find<MidiOutputScheduler>().GetDeviceGroups()[0];
        for (int i = 0; i < 64; i++) if (blue == 1UL << i) return i;
        return blue == 0 ? 0 : -1;
    }

    static string CheckFrame(int number, int total, string what)
    {
        var frames = Find<FrameManager>();
        var slider = Root.Q<SliderInt>("FrameSlider");
        int current = frames.GetCurrentFrameNumber(), count = frames.PublishedSequence.Length;
        int grid = FrameOnGrid(), device = FrameOnDevice();
        bool pass = current == number && count == total && grid == number && device == number &&
                    slider.value == number && slider.highValue == total;
        return Check(pass, $"{what}: frame {current} of {count}, slider {slider.value} of {slider.highValue}, " +
                           $"readout {Text("ReadoutValue0")}, grid shows frame {grid}, Tempera shows frame {device}");
    }

    public static string Slider()
    {
        var sb = new StringBuilder();
        Press("TabCompose");

        foreach (bool isClick in new[] { false, true })
        {
            string how = isClick ? "clicked" : "by key";
            SetNumberedFrames(5);
            Press("New", isClick);
            Press("FrameEnd", isClick);
            Press("Undo", isClick);
            sb.Append(CheckFrame(1, 5, $"New on frame 1 of 5, End, Undo ({how})"));
        }

        var frames = Find<FrameEventController>();
        SetNumberedFrames(60);
        frames.ActionOnSelectedFrameChanged(50);
        sb.Append(CheckFrame(50, 60, "frame 50 of 60"));
        SetNumberedFrames(8);
        sb.Append(CheckFrame(1, 8, "then a file of 8 frames loaded"));

        frames.ActionOnSelectedFrameChanged(8);
        Press("Delete", true);
        sb.Append(CheckFrame(7, 7, "the last frame deleted"));
        Press("Undo", true);
        sb.Append(CheckFrame(8, 8, "and undone"));

        // the slider itself still goes to the frame it's dragged to
        Root.Q<SliderInt>("FrameSlider").value = 3;
        sb.Append(CheckFrame(3, 8, "the slider moved to 3"));
        return sb.ToString();
    }

    // --- the mouse: which presses draw ---

    const string MouseResult = "tm_wf_mouse";

    // a point in the document to a screen position as the input system gives it (origin bottom left)
    static Vector2 ToScreen(Vector2 panelPoint)
    {
        IPanel panel = Root.panel;
        Vector2 origin = RuntimePanelUtils.ScreenToPanel(panel, Vector2.zero);
        Vector2 unit = RuntimePanelUtils.ScreenToPanel(panel, Vector2.one) - origin;
        return new Vector2((panelPoint.x - origin.x) / unit.x, Screen.height - (panelPoint.y - origin.y) / unit.y);
    }

    static Vector2 Centre(string name) => ToScreen(Root.Q(name).worldBound.center);

    static Vector2 Cell(int x, int y) => Centre($"Cell{x}{y}");

    static void Pointer(Vector2 at, bool left = false, bool right = false, Key held = Key.None)
    {
        InputSystem.QueueStateEvent(Keyboard.current, held == Key.None ? new KeyboardState() : new KeyboardState(held));
        InputSystem.QueueStateEvent(Mouse.current, new MouseState { position = at, buttons = (ushort)((left ? 1 : 0) | (right ? 2 : 0)) });
    }

    const float Hold = 0.25f;   // longer than it takes the app to call a press a drag (DragDelay, 0.15 s)

    // presses at the first point, moves through the others and lets go at the last, staying a while at each. "quick"
    // lets go in the frame after the press, before the app takes it for a drag
    static IEnumerator Gesture(Vector2[] points, bool right = false, Key held = Key.None, bool quick = false)
    {
        Pointer(points[0], held: held);
        yield return null;
        foreach (Vector2 point in points)
        {
            Pointer(point, !right, right, held);
            float until = Time.time + (quick ? 0f : Hold);
            do yield return null; while (Time.time < until);
        }
        Pointer(points[points.Length - 1], held: held);
        yield return null;
        yield return null;
        Pointer(points[points.Length - 1]);
        yield return null;
        yield return null;
    }

    // every emitter in every frame, as one line
    static string Drawn() => string.Join(" ", Find<FrameManager>().PublishedSequence.Select(f => Describe(f.StartGroups)));

    static int Emitters() => Find<FrameManager>().PublishedSequence.Sum(f => EmitterUtils.GetEmitterCount(f.StartGroups));

    static int Index(int x, int y) => EmitterUtils.PositionToIndex(new Vector2Int(x, y));

    // runs on its own over a few seconds of Unity frames; MousePoll reports when it's done. Input reaches the app
    // although the Game view isn't focused only while this runs (the input settings are put back at the end)
    public static string MouseStart()
    {
        AppDomain.CurrentDomain.SetData(MouseResult, null);
        Press("TabCompose");
        UiRoot.Instance.StartCoroutine(MouseChecks());
        return "running";
    }

    static IEnumerator MouseChecks()
    {
        InputSettings settings = InputSystem.settings;
        var background = settings.backgroundBehavior;
        var editorInput = settings.editorInputBehaviorInPlayMode;
        settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView;
        settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus;

        var sb = new StringBuilder();
        var frames = Find<FrameManager>();
        var slider = Root.Q<SliderInt>("FrameSlider");
        frames.SetEmitterType(0);
        yield return null;

        // presses on the grid
        SetFrame();
        yield return Gesture(new[] { Cell(5, 5) }, quick: true);
        sb.Append(Check(Drawn() == $"[Blue@{Index(5, 5)}]", "a click draws: " + Drawn()));

        SetFrame();
        yield return Gesture(new[] { Cell(1, 1), Cell(2, 1), Cell(3, 1) });
        sb.Append(Check(Drawn() == $"[Blue@{Index(1, 1)} Blue@{Index(2, 1)} Blue@{Index(3, 1)}]", "a drag draws along it: " + Drawn()));

        SetFrame();
        Rect panel = Root.Q("GridPanel").worldBound, firstCell = Root.Q("Cell03").worldBound;
        Vector2 margin = ToScreen(new Vector2((panel.xMin + firstCell.xMin) / 2f, firstCell.center.y));
        yield return Gesture(new[] { margin, Cell(0, 3), Cell(1, 3) });
        sb.Append(Check(Drawn() == $"[Blue@{Index(0, 3)} Blue@{Index(1, 3)}]", "a drag from the grid's margin draws as it goes in: " + Drawn()));

        SetFrame();
        yield return Gesture(new[] { Cell(6, 2), Centre("PagePanel"), Cell(6, 4) });
        sb.Append(Check(Drawn().Contains($"Blue@{Index(6, 2)}") && Drawn().Contains($"Blue@{Index(6, 4)}"), "a drag off the grid and back goes on drawing: " + Drawn()));

        // erasing
        foreach (Key key in new[] { Key.LeftMeta, Key.LeftCtrl })
        {
            string name = key == Key.LeftMeta ? "Cmd" : "Ctrl";
            SetFrame((1, Index(5, 5)), (1, Index(2, 2)));
            yield return Gesture(new[] { Cell(5, 5) }, held: key, quick: true);
            sb.Append(Check(Drawn() == $"[Red@{Index(2, 2)}]", $"{name}-click erases: " + Drawn()));

            SetFrame((1, Index(1, 6)), (1, Index(2, 6)), (1, Index(3, 6)), (1, Index(7, 7)));
            yield return Gesture(new[] { Cell(1, 6), Cell(2, 6), Cell(3, 6) }, held: key);
            sb.Append(Check(Drawn() == $"[Red@{Index(7, 7)}]", $"{name}-drag erases along it: " + Drawn()));
        }

        SetFrame((1, Index(5, 5)), (1, Index(2, 2)));
        yield return Gesture(new[] { Cell(5, 5) }, right: true, quick: true);
        sb.Append(Check(Drawn() == $"[Red@{Index(2, 2)}]", "a right-click erases: " + Drawn()));

        // a press held still exactly where the last drag ended (here after that cell was right-clicked away) draws
        SetFrame();
        yield return Gesture(new[] { Cell(1, 4), Cell(2, 4) });
        yield return Gesture(new[] { Cell(2, 4) }, right: true, quick: true);
        string erased = Drawn();
        yield return Gesture(new[] { Cell(2, 4) });
        sb.Append(Check(erased == $"[Blue@{Index(1, 4)}]" && Drawn() == $"[Blue@{Index(1, 4)} Blue@{Index(2, 4)}]",
            $"a drag, a right-click at its end ({erased}), then a press held still there draws: " + Drawn()));

        // presses that start on something else: the pointer passing over the grid afterwards draws nothing
        SetEmptyFrames(5);
        yield return Gesture(new[] { Centre("FrameSlider"), Cell(2, 0), Cell(3, 1), Cell(4, 2) });
        sb.Append(Check(Emitters() == 0 && slider.value != 1, $"a drag of the frame slider that strays over the grid draws nothing, and moves the slider (now {slider.value}): " + Drawn()));

        SetFrame();
        yield return Gesture(new[] { Centre("DrawRed"), Cell(2, 7), Cell(2, 5) });
        sb.Append(Check(Emitters() == 0, "a drag from a colour circle draws nothing: " + Drawn()));

        SetFrame();
        yield return Gesture(new[] { Centre("BpmSlider"), Cell(7, 4), Cell(6, 4) });
        sb.Append(Check(Emitters() == 0, "a drag from the BPM slider draws nothing: " + Drawn()));

        SetFrame((1, Index(2, 0)), (1, Index(3, 1)));
        yield return Gesture(new[] { Centre("FrameSlider"), Cell(2, 0), Cell(3, 1) }, right: true);
        sb.Append(Check(Emitters() == 2, "a right-drag from the frame slider erases nothing: " + Drawn()));

        // a menu opened on the Play page, then closed by a click on the grid
        Press("TabPlay");
        SetFrame();
        for (int i = 0; i < 4; i++) yield return null;
        yield return Gesture(new[] { Centre("ClockToMenu") }, quick: true);
        for (int i = 0; i < 4; i++) yield return null;
        bool isOpen = IsMenuOpen();
        yield return Gesture(new[] { Cell(2, 2) }, quick: true);
        for (int i = 0; i < 4; i++) yield return null;
        sb.Append(Check(isOpen && !IsMenuOpen() && Emitters() == 0, $"a click on the grid that closes a menu (open {isOpen}, then {IsMenuOpen()}) draws nothing: " + Drawn()));

        yield return Gesture(new[] { Cell(2, 2) }, quick: true);
        sb.Append(Check(Emitters() == 1, "the next click draws: " + Drawn()));

        settings.backgroundBehavior = background;
        settings.editorInputBehaviorInPlayMode = editorInput;
        Find<MidiTempoManager>().SetBpm(600);
        AppDomain.CurrentDomain.SetData(MouseResult, sb.ToString());
    }

    static void SetEmptyFrames(int count) => Find<FrameManager>().SetFrames(Enumerable.Range(0, count).Select(_ => new Frame()).ToList());

    static bool IsMenuOpen()
    {
        VisualElement top = Root;
        while (top.hierarchy.parent != null) top = top.hierarchy.parent;
        return top.Q(className: "unity-base-dropdown") != null;
    }

    public static string MousePoll() => (string)AppDomain.CurrentDomain.GetData(MouseResult) ?? "running";

    // --- files ---

    static void Add(TimedObjectsManager<TimedEvent> events, long time, int cc, int value, int channel = 0) =>
        events.Objects.Add(new TimedEvent(new ControlChangeEvent((SevenBitNumber)cc, (SevenBitNumber)value) { Channel = (FourBitNumber)channel }, time));

    static MidiFile Build(int ticksPerBeat, int bpm, Action<TimedObjectsManager<TimedEvent>> write)
    {
        var file = new MidiFile { TimeDivision = new TicksPerQuarterNoteTimeDivision((short)ticksPerBeat) };
        var chunk = new TrackChunk();
        chunk.Events.Add(new SetTempoEvent(60_000_000 / bpm));
        using (var events = chunk.ManageTimedEvents()) write(events);
        file.Chunks.Add(chunk);
        return file;
    }

    // an ordinary song: notes, a program, and the usual mixer CCs. CC 10 is pan and CC 11 expression there, and 24 and
    // 64 are numbers the Sound page uses
    static MidiFile Song() => Build(480, 90, events =>
    {
        events.Objects.Add(new TimedEvent(new ProgramChangeEvent((SevenBitNumber)40), 0));
        Add(events, 0, 7, 100);
        Add(events, 0, 10, 64);
        Add(events, 0, 10, 0, channel: 1);     // a part panned hard left
        Add(events, 0, 11, 127);
        Add(events, 0, 24, 10);
        Add(events, 0, 64, 127);
        for (int beat = 0; beat < 16; beat++)
        {
            events.Objects.Add(new TimedEvent(new NoteOnEvent((SevenBitNumber)(60 + beat), (SevenBitNumber)100), beat * 480));
            events.Objects.Add(new TimedEvent(new NoteOffEvent((SevenBitNumber)(60 + beat), (SevenBitNumber)0), beat * 480 + 400));
            for (int step = 0; step < 8; step++) Add(events, beat * 480 + step * 60, 11, (beat * 8 + step) % 128);   // a swell
        }
    });

    // everything a load can change
    static string State()
    {
        var frames = Find<FrameManager>();
        return $"{Drawn()} on frame {frames.GetCurrentFrameNumber()}, {Find<MidiTempoManager>().GetBpm()} BPM, loop {Find<FrameSequenceManager>().LoopRange}, " +
               $"canvas {Find<CanvasManager>().Program}, sound {string.Join(" ", Find<SoundParameterManager>().GetSetParameters())}, " +
               $"latched {Find<ShiftTransformService>().IsLatched}";
    }

    public static string LoadNothing()
    {
        var sb = new StringBuilder();
        var files = Find<MidiFileManager>();
        var transforms = Find<TransformEventController>();

        SetNumberedFrames(3);
        Find<FrameEventController>().ActionOnSelectedFrameChanged(2);
        Find<MidiTempoManager>().SetBpm(123);
        Find<FrameSequenceManager>().SetLoopRange(2, 3);
        Find<CanvasManager>().SetCanvasFromFile(4);
        Find<SoundParameterManager>().SetFromFile(new List<Vector2Int> { new Vector2Int(24, 90) });
        RunSoundUpdate();
        transforms.OnReset();
        transforms.OnClickToggleLatching();
        Thread.Sleep(60);
        Drain();

        var song = Song();
        sb.Append(Check(Find<MidiTransformService>().FromMidiFileToFrames(song).Count == 0, "an ordinary song has no frames"));

        string before = State();
        foreach (bool isAppend in new[] { false, true })
        {
            files.ApplyMidiFile(song, isAppend);
            RunSoundUpdate();
            Thread.Sleep(60);
            var sent = Drain();
            string after = State();
            string said = LogMan.History.Count > 0 ? LogMan.History[LogMan.History.Count - 1].Text : "";
            sb.Append(Check(after == before, $"{(isAppend ? "appending" : "loading")} it changes nothing: {after}" + (after == before ? "" : $"\n     was {before}")));
            sb.Append(Check(sent.Count == 0, $"  sends nothing: {string.Join(" ", sent.Take(12))}"));
            sb.Append(Check(said.StartsWith("No frames"), $"  says so: {said.Split('\n')[0]}"));
        }

        // an empty file too
        files.ApplyMidiFile(Build(96, 100, _ => { }), false);
        sb.Append(Check(State() == before, "loading an empty file changes nothing"));

        // and a real one still loads, with everything it holds
        var pattern = Find<MidiTransformService>().FromFramesToMidiFile(
            new List<Frame> { new Frame(new FrameSnapshot(Groups((2, 9)), FrameEvent.None)), new Frame() }, 140, 7, new Vector2Int(1, 2),
            new List<Vector2Int> { new Vector2Int(40, 100) });
        files.ApplyMidiFile(pattern, false);
        sb.Append(Check(State() == "[Yellow@9] [] on frame 1, 140 BPM, loop (1, 2), canvas 7, sound (40, 100), latched False", "a pattern file loads: " + State()));

        Find<FrameSequenceManager>().ClearLoopRange();
        Find<CanvasManager>().SetCanvasFromFile(-1);
        Find<SoundParameterManager>().UnsetAll();
        Find<MidiTempoManager>().SetBpm(600);
        Thread.Sleep(60);
        Drain();
        return sb.ToString();
    }

    static void RunSoundUpdate() => typeof(SoundParameterManager)
        .GetMethod("Update", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic).Invoke(Find<SoundParameterManager>(), null);

    // a frame as 1.0 and 1.1 wrote it: a marker, a clear for each colour, then each colour's cells, a tick apart
    static void WriteOldFrame(TimedObjectsManager<TimedEvent> events, int number, ulong[] groups, Action<long> extra = null)
    {
        long t = (number - 1) * 120;
        events.Objects.Add(new TimedEvent(new MarkerEvent("START_FRAME_NO_" + number), t++));
        for (int c = 0; c < 4; c++) { Add(events, t++, 10, c); Add(events, t++, 12, 64); }
        extra?.Invoke(t);
        for (int c = 0; c < 4; c++)
        {
            if (groups[c] == 0) continue;
            Add(events, t++, 10, c);
            for (int i = 0; i < 64; i++) if ((groups[c] & (1UL << i)) != 0) Add(events, t++, 11, i);
        }
    }

    public static string OldFiles()
    {
        var sb = new StringBuilder();
        var service = Find<MidiTransformService>();
        ulong[][] content = { Groups((1, 18), (0, 3)), Groups(), Groups((3, 63), (2, 0)) };
        string expected = string.Join(" ", content.Select(Describe));

        string Read(MidiFile file)
        {
            try { return string.Join(" ", service.FromMidiFileToFrames(file).Select(f => Describe(f.GetSnapshot().StartGroups))); }
            catch (Exception ex) { return "threw " + ex.GetType().Name; }
        }

        string read = Read(Build(120, 128, events => { for (int f = 0; f < 3; f++) WriteOldFrame(events, f + 1, content[f]); }));
        sb.Append(Check(read == expected, "a file from 1.1, with an empty frame: " + read));

        // the same with values no version wrote, as another program might add them
        read = Read(Build(120, 128, events =>
        {
            for (int f = 0; f < 3; f++)
                WriteOldFrame(events, f + 1, content[f], t => { Add(events, t, 7, 90); Add(events, t, 10, 64); Add(events, t, 11, 127); Add(events, t, 11, 64); Add(events, t, 12, 90); });
        }));
        sb.Append(Check(read == expected, "with colours past 3 and cells past 63 among them: " + read));

        read = Read(Build(120, 128, events =>
        {
            for (int f = 0; f < 3; f++) WriteOldFrame(events, f + 1, content[f]);
            Add(events, 5 * 120, 7, 90);
            Add(events, 6 * 120, 10, 90);
        }));
        sb.Append(Check(read == expected, "other CCs after the end add no frames: " + read));

        // before 1.0: no markers, every colour cleared once at the start, then cells removed one by one
        read = Read(Build(480, 128, events =>
        {
            long t = 0;
            for (int c = 0; c < 4; c++) { Add(events, t++, 10, c); Add(events, t++, 12, 64); }
            Add(events, t++, 10, 1); Add(events, t++, 11, 18);
            Add(events, 480, 12, 18); Add(events, 481, 10, 2); Add(events, 482, 11, 7);
            Add(events, 960, 12, 7);
        }));
        sb.Append(Check(read == "[Red@18] [Yellow@7] []", "a file from before 1.0: " + read));
        return sb.ToString();
    }

    // --- Reset all and Latch ---

    static bool IsLit(string name) => Root.Q(name).ClassListContains("btn--on");

    static int Shown(string seg)
    {
        int i = 0;
        foreach (VisualElement option in Root.Q(seg).Children()) { if (option.ClassListContains("seg-opt--on")) return i; i++; }
        return -1;
    }

    static string Lit() => string.Join(" ", new[] { "DirUp", "DirDown", "DirLeft", "DirRight" }.Where(IsLit).DefaultIfEmpty("none"));

    static string LatchState() => $"Latch shows {(Shown("LatchSeg") == 1 ? "On" : "Off")}, Shift is {(Find<ShiftTransformService>().IsLatched ? "latched" : "not latched")}, directions lit: {Lit()}";

    static void StartShift(TransformMode mode)
    {
        Press("TabTransform");
        PressSeg("TransformTypeSeg", TypeOption(TransformType.Shift));
        Press("TransformReset");
        if (Find<ShiftTransformService>().IsLatched) throw new Exception("still latched after Reset");
        PressSeg("LatchSeg", 0);
        if (Find<ShiftTransformService>().IsLatched) Find<TransformEventController>().OnClickToggleLatching();
        PressSeg("TransformModeSeg", (int)mode);
        SetFrame((0, Index(1, 4)), (1, Index(1, 2)));
        Thread.Sleep(120);
        Drain();
    }

    public static string ResetLatch()
    {
        var sb = new StringBuilder();
        StartShift(TransformMode.Simple);

        PressSeg("LatchSeg", 1);
        Press("DirRight");
        sb.Append(Check(Shown("LatchSeg") == 1 && IsLit("DirRight"), "Right latched: " + LatchState()));

        Press("TransformReset");
        var shift = Find<ShiftTransformService>();
        sb.Append(Check(Shown("LatchSeg") == 0 && !shift.IsLatched && Lit() == "none", "Reset all: " + LatchState()));
        sb.Append(Check(Text("TransformHint").StartsWith("Press a direction"), "  hint: " + Text("TransformHint")));

        PressSeg("LatchSeg", 1);
        sb.Append(Check(Shown("LatchSeg") == 1 && shift.IsLatched, "Latch pressed On: " + LatchState()));
        PressSeg("LatchSeg", 0);
        sb.Append(Check(Shown("LatchSeg") == 0 && !shift.IsLatched, "Latch pressed Off: " + LatchState()));
        return sb.ToString();
    }

    // after Latch is turned on again nothing may move until a direction is pressed: four beats at 600 BPM
    static string CheckIdle(string what)
    {
        Drain();
        int beats = Find<TransformManager>().BeatsToNextTransform();
        Thread.Sleep(420);
        var sent = Drain();
        bool pass = beats < 0 && sent.Count == 0 && Lit() == "none" && Text("TransformHint").Contains("press directions");
        return Check(pass, $"{what}: next in {beats} beats, sent in four beats: {(sent.Count == 0 ? "nothing" : string.Join(" ", sent.Take(8)))}, {LatchState()}\n     hint: {Text("TransformHint")}");
    }

    public static string Unlatch()
    {
        var sb = new StringBuilder();

        StartShift(TransformMode.Simple);
        PressSeg("LatchSeg", 1);
        Press("DirRight");
        PressSeg("LatchSeg", 0);
        PressSeg("LatchSeg", 1);
        sb.Append(CheckIdle("Simple, Right latched, Latch off and on"));

        // each colour keeps directions of its own in Individual mode
        StartShift(TransformMode.Individual);
        PressSeg("LatchSeg", 1);
        Press("TransformBlue");
        Press("DirRight");
        Press("TransformRed");
        PressSeg("LatchSeg", 0);
        PressSeg("LatchSeg", 1);
        sb.Append(CheckIdle("Individual, Blue's Right latched, Red picked, Latch off and on"));
        Press("TransformBlue");
        sb.Append(Check(Lit() == "none", "  Blue picked again: " + LatchState()));

        // and each mode its own
        StartShift(TransformMode.Simple);
        PressSeg("LatchSeg", 1);
        Press("DirRight");
        PressSeg("TransformModeSeg", (int)TransformMode.Individual);
        PressSeg("LatchSeg", 0);
        PressSeg("TransformModeSeg", (int)TransformMode.Simple);
        PressSeg("LatchSeg", 1);
        sb.Append(CheckIdle("Simple's Right latched, Latch off in Individual, on again in Simple"));

        StartShift(TransformMode.Individual);
        PressSeg("LatchSeg", 1);
        Press("TransformRed");
        Press("DirDown");
        PressSeg("TransformModeSeg", (int)TransformMode.Simple);
        PressSeg("LatchSeg", 0);
        PressSeg("TransformModeSeg", (int)TransformMode.Individual);
        PressSeg("LatchSeg", 1);
        sb.Append(CheckIdle("Individual's Red Down latched, Latch off in Simple, on again in Individual"));

        // Play and Load unlatch everything
        StartShift(TransformMode.Individual);
        PressSeg("LatchSeg", 1);
        Press("TransformBlue");
        Press("DirRight");
        Press("TransformRed");
        Find<TransformManager>().UnlatchTransforms();
        PressSeg("LatchSeg", 1);
        sb.Append(CheckIdle("Individual, Blue's Right latched, unlatched as Play and Load do, Latch on"));

        // a direction pressed after that repeats as it should
        Press("DirRight");
        int beats = Find<TransformManager>().BeatsToNextTransform();
        Thread.Sleep(250);
        var sent = Drain();
        sb.Append(Check(beats == 1 && sent.Any(m => m.StartsWith("CC11")) && IsLit("DirRight"), $"Right pressed: next in {beats}, sent {string.Join(" ", sent.Take(8))}"));

        StartShift(TransformMode.Simple);
        return sb.ToString();
    }

    // --- Flip and Rotate in Individual mode ---

    // where a transform takes a cell (cell = column * 8 + row from the top)
    static int MovedTo(TransformType type, TransformDirections direction, int cell)
    {
        int x = cell / 8, y = cell % 8;
        if (type == TransformType.Rotate)
            return (direction & TransformDirections.Right) != 0 ? (7 - y) * 8 + x : y * 8 + 7 - x;

        if ((direction & (TransformDirections.Left | TransformDirections.Right)) != 0) x = 7 - x;
        if ((direction & (TransformDirections.Up | TransformDirections.Down)) != 0) y = 7 - y;
        return x * 8 + y;
    }

    static object Field(object target, string name)
    {
        for (Type type = target.GetType(); type != null; type = type.BaseType)
        {
            var field = type.GetField(name, System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Public);
            if (field != null) return field.GetValue(target);
        }
        throw new Exception("no field " + name);
    }

    // latches one direction for each colour given, in Individual mode, as the user does; the clock is slowed so no beat
    // moves anything meanwhile. Then lets two beats pass and returns what the Tempera shows after each
    static (string first, string second) RunLatched(TransformType type, (int colour, string button)[] directions, params (int, int)[] cells)
    {
        string[] circles = { "TransformBlue", "TransformRed", "TransformYellow", "TransformGreen" };
        Find<MidiTempoManager>().SetBpm(10);
        Find<ClockEngine>().SetBpm(10);
        Thread.Sleep(30);

        Press("TabTransform");
        Press("TransformReset");
        PressSeg("TransformTypeSeg", TypeOption(type));
        if (Shown("TransformModeSeg") != (int)TransformMode.Individual) PressSeg("TransformModeSeg", (int)TransformMode.Individual);
        PressSeg("LatchSeg", 1);
        foreach (var (colour, button) in directions) { Press(circles[colour]); Press(button); }
        SetFrame(cells);
        Thread.Sleep(60);

        var scheduler = Find<MidiOutputScheduler>();
        string shown = Describe(scheduler.GetDeviceGroups());

        string NextChange()
        {
            var timer = Stopwatch.StartNew();
            while (timer.ElapsedMilliseconds < 1500 && Describe(scheduler.GetDeviceGroups()) == shown) Thread.Sleep(1);
            Thread.Sleep(30);
            return shown = Describe(scheduler.GetDeviceGroups());
        }

        Find<ClockEngine>().SetBpm(120);
        string first = NextChange(), second = NextChange();
        Press("TransformReset");
        return (first, second);
    }

    static string Pattern(params (int, int)[] cells) => Describe(Groups(cells));

    public static string TradePlaces()
    {
        var sb = new StringBuilder();
        int a = Index(1, 4), b = Index(6, 4);

        // Blue and Red opposite each other, both flipping: they trade places, and the next beat trades them back
        var run = RunLatched(TransformType.Flip, new[] { (0, "DirRight"), (1, "DirRight") }, (0, a), (1, b));
        sb.Append(Check(run.first == Pattern((0, b), (1, a)), $"Flip, Blue and Red latched, {Pattern((0, a), (1, b))} becomes {run.first}"));
        sb.Append(Check(run.second == Pattern((0, a), (1, b)), "  and back: " + run.second));

        // one colour in each corner, all turning: each takes the next corner
        int tl = Index(0, 7), tr = Index(7, 7), br = Index(7, 0), bl = Index(0, 0);
        run = RunLatched(TransformType.Rotate, new[] { (0, "DirRight"), (1, "DirRight"), (2, "DirRight"), (3, "DirRight") }, (0, tl), (1, tr), (2, br), (3, bl));
        sb.Append(Check(run.first == Pattern((0, tr), (1, br), (2, bl), (3, tl)), $"Rotate, a colour in each corner, {Pattern((0, tl), (1, tr), (2, br), (3, bl))} becomes {run.first}"));
        sb.Append(Check(run.second == Pattern((0, br), (1, bl), (2, tl), (3, tr)), "  and again: " + run.second));

        // a colour that moves onto one that stays: with Overlap on Over the one that moves shows, otherwise the one that stays
        bool isOver = Find<TransformManager>().Overlap == TransformOverlap.Over;
        run = RunLatched(TransformType.Flip, new[] { (0, "DirRight") }, (0, a), (0, Index(2, 2)), (1, b));
        sb.Append(Check(run.first == Pattern((0, Index(5, 2)), (isOver ? 0 : 1, b)), $"Flip, Blue latched and Red not, {Pattern((0, a), (0, Index(2, 2)), (1, b))} becomes {run.first}"));

        // random patterns and directions: every cell an emitter is taken to is filled afterwards, by a colour that was
        // taken there (or its lane's, with 2-Lane on) or that stayed there, and no cell holds two colours
        var manager = Find<TransformManager>();
        var random = new System.Random(7);
        bool[] lanes = TemperaMental.Settings.EmitterSettingsManager.CurrentTwoLanes;
        bool[] savedLanes = (bool[])lanes.Clone();

        foreach (TransformType type in new[] { TransformType.Flip, TransformType.Rotate })
        {
            TransformBaseService service = type == TransformType.Flip ? Find<FlipTransformService>() : (TransformBaseService)Find<RotateTransformService>();
            var emitters = (IList)Field(Field(service, "individualModeState"), "emitters");
            var setDirections = emitters[0].GetType().GetField("CurrentDirections");

            foreach (bool isLaned in new[] { false, true })
            {
                int wrong = 0, emptied = 0;
                string example = "";
                const int runs = 400;

                for (int n = 0; n < runs; n++)
                {
                    var groups = new ulong[4];
                    for (int cell = 0; cell < 64; cell++)
                        if (random.Next(3) == 0) groups[random.Next(4)] |= 1UL << cell;

                    var directions = new TransformDirections[4];
                    for (int c = 0; c < 4; c++)
                        directions[c] = random.Next(4) == 0 ? TransformDirections.None
                            : type == TransformType.Rotate ? (random.Next(2) == 0 ? TransformDirections.Left : TransformDirections.Right)
                            : (TransformDirections)(random.Next(3) switch { 0 => 1 << random.Next(4), 1 => 1 | 8, _ => 2 | 4 });

                    ulong[] result;
                    lock (Field(manager, "transformLock"))
                    {
                        for (int c = 0; c < 4; c++)
                        {
                            lanes[c] = isLaned && random.Next(2) == 0;
                            setDirections.SetValue(emitters[c], directions[c]);
                        }
                        if (service.TransformMode != TransformMode.Individual) service.ChangeTransformMode();
                        result = (ulong[])service.DoTransform((ulong[])groups.Clone()).Clone();
                        for (int c = 0; c < 4; c++) setDirections.SetValue(emitters[c], TransformDirections.None);
                    }

                    var allowed = new int[64];      // the colours that may be at each cell afterwards, as bits
                    for (int c = 0; c < 4; c++)
                        for (int cell = 0; cell < 64; cell++)
                        {
                            if ((groups[c] & (1UL << cell)) == 0) continue;
                            bool isMoving = directions[c] != TransformDirections.None;
                            int to = isMoving ? MovedTo(type, directions[c], cell) : cell;
                            int owner = isMoving && lanes[to / 16] ? to / 16 : c;
                            allowed[to] |= 1 << owner;
                        }

                    bool isRight = true;
                    for (int cell = 0; cell < 64; cell++)
                    {
                        int found = 0;
                        for (int c = 0; c < 4; c++) if ((result[c] & (1UL << cell)) != 0) found |= 1 << c;
                        if (allowed[cell] == 0 ? found != 0 : found == 0 || (found & ~allowed[cell]) != 0 || (found & (found - 1)) != 0) isRight = false;
                        if (allowed[cell] != 0 && found == 0) emptied++;
                    }
                    if (isRight) continue;
                    wrong++;
                    if (example == "") example = $"\n     e.g. directions {string.Join(", ", directions)}";
                }

                sb.Append(Check(wrong == 0, $"{type}, {runs} random patterns{(isLaned ? " with 2-Lane on for some colours" : "")}: {wrong} wrong, {emptied} cells left empty that should be filled{example}"));
            }
        }

        for (int c = 0; c < 4; c++) lanes[c] = savedLanes[c];
        Press("TransformReset");
        Find<MidiTempoManager>().SetBpm(600);
        Find<ClockEngine>().SetBpm(600);
        return sb.ToString();
    }

    public static string Cleanup()
    {
        InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.ResetAndDisableNonBackgroundDevices;
        InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.PointersAndKeyboardsRespectGameViewFocus;
        Find<TransformEventController>().OnReset();
        Find<FrameSequenceManager>().ClearLoopRange();
        Find<SoundParameterManager>().UnsetAll();
        Find<MidiOutputScheduler>().ClearOutputDevice();
        return "cleaned";
    }
}
