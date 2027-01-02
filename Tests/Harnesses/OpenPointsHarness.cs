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
using TemperaMental.Input;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.IO;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Midi.Transforms;
using TemperaMental.Recording;
using TemperaMental.Settings;
using TemperaMental.Transforms;
using TemperaMental.UI.Setup;
using TemperaMental.UI.Toolkit;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// Play-mode checks for the sixteen points of behaviour settled with the user on 2026-12-23, after the test plan's
// review: Direction and Clock picked straight, slow files, Play after moving from a pause, what's locked while armed,
// takes with Undo and past the twentieth, Ctrl on a Mac key, Random dragged with Rec results, quitting while playing,
// empty frames cleared, one Stop, Undo of a load, of a deletion and of Sound values, a latched run as one step, the
// canvas with Load sends off, and a slider moved while playing. Prints PASS / FAIL. Written to compile against the code
// before too, so each check can be seen failing there: anything new is reached by reflection. A fake output device
// records what the app sends. A call holds the main thread, so Pump runs the managers' Updates meanwhile.
public static class OpenPointsHarness
{
    class CapturingDevice : IOutputDevice
    {
        public readonly ConcurrentQueue<MidiMessageData> Sent;
        public CapturingDevice(ConcurrentQueue<MidiMessageData> sent = null) { Sent = sent ?? new ConcurrentQueue<MidiMessageData>(); }
        public event EventHandler<MidiEventSentEventArgs> EventSent { add { } remove { } }
        public void PrepareForEventsSending() { }
        public void SendEvent(MidiEvent midiEvent) => Sent.Enqueue(MidiMessageData.FromEvent(midiEvent, Stopwatch.GetTimestamp()));
        public void Dispose() { }

        // without the clock's pulses
        public List<string> Drain()
        {
            var list = new List<string>();
            while (Sent.TryDequeue(out var m))
            {
                if (m.Kind == MidiMessageKind.TimingClock) continue;
                list.Add(m.Kind == MidiMessageKind.ControlChange ? $"CC{m.Data1}={m.Data2}"
                    : m.Kind == MidiMessageKind.NoteOn ? $"On{m.Data1}" : m.Kind == MidiMessageKind.NoteOff ? $"Off{m.Data1}"
                    : m.Kind == MidiMessageKind.ProgramChange ? $"Program{m.Data1}" : m.Kind.ToString());
            }
            return list;
        }
    }

    const string DeviceKey = "tm_op_dev";
    const string PrefsKey = "tm_op_prefs";
    const string MouseResult = "tm_op_mouse";

    // what the checks change through the app's own buttons, which save at once
    static readonly string[] IntPrefs = { "ClockMode", "ClockSendStartStop", "SoundLoadSends", "AppPage" };

    // each run compiles a new copy of this class, so only the queue (a system type) is kept between runs
    static CapturingDevice device;
    static CapturingDevice Device => device ?? (device = new CapturingDevice((ConcurrentQueue<MidiMessageData>)AppDomain.CurrentDomain.GetData(DeviceKey)));

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>();

    static VisualElement Root => UiRoot.Instance.Root;

    static string Check(bool pass, string what) => (pass ? "PASS " : "FAIL ") + what + "\n";

    const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public;

    static FieldInfo FindField(object target, string name)
    {
        for (Type type = target.GetType(); type != null; type = type.BaseType)
        {
            var field = type.GetField(name, Any);
            if (field != null) return field;
        }
        return null;
    }

    static object Field(object target, string name) => (FindField(target, name) ?? throw new Exception("no field " + name)).GetValue(target);

    static object Call(object target, string name, params object[] args)
    {
        for (Type type = target.GetType(); type != null; type = type.BaseType)
        {
            var method = type.GetMethods(Any).FirstOrDefault(m => m.Name == name && m.GetParameters().Length == args.Length);
            if (method != null) return method.Invoke(target, args);
        }
        throw new Exception("no method " + name);
    }

    static void Press(string name)
    {
        if (!UiRoot.Instance.Press(name)) throw new Exception("can't press " + name);
    }

    static bool IsEnabled(string name) => Root.Q(name).enabledInHierarchy;

    // the Transform switch reads Shift, Swap, Rotate, Flip, Random: not TransformType's order
    static int TypeOption(TransformType type) => Root.Q("TransformTypeSeg").Children().OfType<Button>().ToList().FindIndex(b => b.text == type.ToString());

    static void PressSeg(string name, int option)
    {
        var button = Root.Q(name)[option] as Button;
        if (button == null || !button.enabledInHierarchy) throw new Exception("can't press " + name + ":" + option);
        using (var click = NavigationSubmitEvent.GetPooled())
        {
            click.target = button;
            button.SendEvent(click);
        }
    }

    static int Lit(string seg)
    {
        VisualElement element = Root.Q(seg);
        for (int i = 0; i < element.childCount; i++) if (element[i].ClassListContains("seg-opt--on")) return i;
        return -1;
    }

    static string Text(string name) => Root.Q(name) is TextElement t ? t.text : "?";

    static string LastMessage => LogMan.History.Count > 0 ? LogMan.History[LogMan.History.Count - 1].Text : "";

    // the managers' Updates, every 5 ms for this long (the clock runs on its own thread)
    static void Pump(double milliseconds = 0)
    {
        var timer = Stopwatch.StartNew();
        do
        {
            foreach (MonoBehaviour manager in new MonoBehaviour[]
                     {
                         Find<MidiRecorder>(), Find<FrameSequenceManager>(), Find<ClockEngine>(), Find<TransformManager>(),
                         Find<SoundParameterManager>()
                     })
                Call(manager, "Update");
            Thread.Sleep(5);
        } while (timer.Elapsed.TotalMilliseconds < milliseconds);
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

    // every frame's emitters and sound changes, as one line
    static string Sequence() => string.Join(" ", Find<FrameManager>().PublishedSequence.Select(f =>
        Describe(f.StartGroups) + string.Concat(f.Events.Where(e => e.IsControl).Select(e => $"{{CC{e.ControlNumber}={e.Value}}}"))));

    static Frame NewFrame(int cell, params FrameEvent[] events) => new Frame(new FrameSnapshot(Groups((0, cell)), events.Length > 0 ? events : FrameEvent.None));

    // Blue in cell 1 of frame 1, in cell 2 of frame 2 …
    static void SetFrames(int count) => Find<FrameManager>().SetFrames(Enumerable.Range(1, count).Select(i => NewFrame(i)).ToList());

    // as the frame slider does it
    static void GoTo(int frame)
    {
        Find<FrameEventController>().ActionOnSelectedFrameChanged(frame);
        Find<FrameSequenceEventController>().ActionOnSelectedFrameChanged(frame);
        Pump();
    }

    static int ShownFrame => Find<FrameManager>().GetCurrentFrameNumber();

    static PlaybackState State => Find<FrameSequenceManager>().State;

    static void SetBpm(int bpm) => Find<MidiTempoManager>().SetBpm(bpm);

    // whatever is playing, back at the start of it
    static void StopAll()
    {
        var sequencer = Find<FrameSequenceManager>();
        sequencer.Stop();
        sequencer.Stop();
        Pump(20);
    }

    static IList UndoSteps => (IList)Field(Find<FrameManager>(), "undoSteps");

    static string Labels() => string.Join(", ", UndoSteps.Cast<object>().Select(step => "\"" + Field(step, "Label") + "\""));

    static MidiFile MakeFile(int frames, int bpm, int canvas = -1, Vector2Int loop = default, params Vector2Int[] parameters) =>
        Find<MidiTransformService>().FromFramesToMidiFile(Enumerable.Range(1, frames).Select(i => NewFrame(40 + i)).ToList(), bpm, canvas, loop, parameters.ToList());

    static void Load(MidiFile file) => Find<MidiFileManager>().ApplyMidiFile(file, false);

    public static string Setup()
    {
        device = new CapturingDevice();
        AppDomain.CurrentDomain.SetData(DeviceKey, device.Sent);
        AppDomain.CurrentDomain.SetData(PrefsKey, IntPrefs.Select(key => PlayerPrefs.HasKey(key) ? PlayerPrefs.GetInt(key) : int.MinValue).ToArray());

        Find<MidiOutputScheduler>().SetOutputDevice(device);
        Find<ClockEventController>().ActionOnClockRoutingChanged(new ClockRouting(null, ClockDestination.SameAsOut, null, true));
        Find<ClockEngine>().SetClockMode(ClockMode.Internal);
        SetBpm(120);

        Pump(60);
        device.Drain();
        return "ready";
    }

    // --- 1: a switch goes straight to the option picked ---

    public static string Straight()
    {
        var sb = new StringBuilder();
        var sequencer = Find<FrameSequenceManager>();

        SetFrames(8);
        if (Lit("DirectionSeg") != 0) PressSeg("DirectionSeg", 0);
        GoTo(3);
        SetBpm(240);
        Press("PlayPause");
        Pump(320);
        int from = ShownFrame;
        PressSeg("DirectionSeg", 2);
        bool isReversed = (bool)Field(sequencer, "isReversed");
        Pump(500);
        sb.Append(Check(!isReversed && State == PlaybackState.Playing && ShownFrame > from,
            $"1 Ping-pong picked at frame {from} while playing forwards: travelling {(isReversed ? "back" : "forwards")}, then {State} at frame {ShownFrame}"));
        StopAll();
        PressSeg("DirectionSeg", 0);

        var settings = Find<ClockSettingsManager>();
        if (settings.ClockMode != ClockMode.Send) PressSeg("ClockModeSeg", 1);
        var raised = new List<ClockMode>();
        UnityAction<ClockMode> listener = mode => raised.Add(mode);
        var changed = (UnityEvent<ClockMode>)Field(settings, "onClockModeChanged");
        changed.AddListener(listener);
        PressSeg("ClockModeSeg", 0);
        changed.RemoveListener(listener);
        sb.Append(Check(raised.Count == 1 && raised[0] == ClockMode.Internal && PlayerPrefs.GetInt("ClockMode") == 0,
            $"1 Clock Mode from Send to Internal: went through [{string.Join(", ", raised)}]"));

        SetBpm(120);
        return sb.ToString();
    }

    // --- 2: a file slower than the app goes ---

    public static string SlowFile()
    {
        Load(MakeFile(2, 5));
        int bpm = Find<MidiTempoManager>().GetBpm();
        string said = LastMessage;
        SetBpm(120);
        return Check(bpm == 10 && said.Contains("5"), $"2 a 5 BPM file loaded: {bpm} BPM, \"{said}\"");
    }

    // --- 3: Play from a pause, on the paused frame and on another ---

    static string Transport(List<string> sent) => string.Join(" ", sent.Where(s => s == "Start" || s == "Continue" || s == "Stop"));

    public static string Resume()
    {
        var sb = new StringBuilder();
        var engine = Find<ClockEngine>();
        var sequencer = Find<FrameSequenceManager>();
        engine.SetClockMode(ClockMode.Send);
        engine.SetTransportSent(true);

        SetFrames(8);
        GoTo(2);
        Press("PlayPause");
        Pump(60);
        Press("PlayPause");
        Pump(30);
        Device.Drain();
        Press("PlayPause");
        Pump(60);
        string same = Transport(Device.Drain());
        sb.Append(Check(same == "Continue" && ShownFrame == 2, $"3 paused, then Play on the same frame: sent [{same}], playing frame {ShownFrame}"));

        Press("PlayPause");
        Pump(30);
        GoTo(6);
        Device.Drain();
        Press("PlayPause");
        Pump(60);
        string moved = Transport(Device.Drain());
        sb.Append(Check(moved == "Start" && ShownFrame == 6, $"3 paused, moved to frame 6, Play: sent [{moved}], playing frame {ShownFrame}"));

        // a new frame is shown after the paused one: that's the frame Play starts from
        Press("PlayPause");
        Pump(30);
        Press("New");
        Pump(20);
        int made = ShownFrame;
        Device.Drain();
        Press("PlayPause");
        Pump(60);
        moved = Transport(Device.Drain());
        sb.Append(Check(made == 7 && moved == "Start" && ShownFrame == 7, $"3 paused on 6, New (frame {made} shown), Play: sent [{moved}], playing frame {ShownFrame}"));

        StopAll();
        engine.SetClockMode(ClockMode.Internal);
        return sb.ToString();
    }

    // --- 4: the settings Record was armed with ---

    static readonly string[] ArmedWith = { "RecordModeSeg", "RecordTriggerSeg", "RecordStartSeg", "RecordLengthSeg" };

    public static string Locked()
    {
        var recorder = Find<MidiRecorder>();
        RecordTrigger trigger = recorder.Trigger;
        Press("TabRecord");
        recorder.SetTrigger(RecordTrigger.Touch);

        recorder.ToggleRecordTempera();
        Pump(20);
        RecordState armed = recorder.State;
        string locked = string.Join(" ", ArmedWith.Select(name => IsEnabled(name) ? "live" : "locked"));
        bool isQuantiseLive = IsEnabled("QuantiseSeg");
        recorder.ToggleRecordTempera();
        Pump(20);
        string after = string.Join(" ", ArmedWith.Select(name => IsEnabled(name) ? "live" : "locked"));

        recorder.SetTrigger(trigger);
        Press("TabCompose");
        return Check(armed == RecordState.Armed && locked == "locked locked locked locked" && isQuantiseLive && after == "live live live live",
            $"4 {armed}: Mode, Trigger, Start from, Length {locked}, Quantise {(isQuantiseLive ? "live" : "locked")}; then disarmed: {after}");
    }

    // --- 5 and 6: takes ---

    static void ClearTakes()
    {
        var takes = Find<TakeManager>();
        ((IList)Field(takes, "takes")).Clear();
        FindField(takes, "before").SetValue(takes, null);
        FindField(takes, "shown").SetValue(takes, -1);
        FindField(takes, "dropped")?.SetValue(takes, 0);
        Call(takes, "Raise");
    }

    // a take of one frame with this cell lit, as the recorder makes it
    static void MakeTake(int cell)
    {
        var takes = Find<TakeManager>();
        var frames = Find<FrameManager>();
        foreach (RecordState state in new[] { RecordState.Armed, RecordState.Recording })
        {
            frames.SetTemperaRecordState(state);
            takes.ActionOnRecordStateChanged(state);
        }
        frames.SetRecordedFrame(1, new FrameSnapshot(Groups((1, cell)), FrameEvent.None));
        frames.SetTemperaRecordState(RecordState.Idle);
        takes.ActionOnRecordStateChanged(RecordState.Idle);
        takes.ActionOnTakeFinished("Replace, 1 frame");
    }

    static string Outlined()
    {
        VisualElement row = Root.Q("TakeList").Query(className: "take--shown").First();
        return row == null ? "none" : row.Q<Label>(className: "take-text").text;
    }

    public static string TakesUndo()
    {
        var sb = new StringBuilder();
        var frames = Find<FrameManager>();
        ClearTakes();
        SetFrames(1);
        MakeTake(11);
        MakeTake(12);

        Find<TakeManager>().ShowTake(1);
        string shown = Outlined() + " " + Sequence();
        frames.Undo();
        string undone = Outlined() + " " + Sequence();
        frames.Redo();
        string redone = Outlined() + " " + Sequence();
        sb.Append(Check(shown == "Take 1 [Red@11]" && undone == "Take 2 [Red@12]" && redone == shown,
            $"5 Take 1 shown: {shown}; Undo: {undone}; Redo: {redone}"));

        // back past the takes themselves
        frames.Undo();
        frames.Undo();
        string first = Outlined() + " " + Sequence();
        frames.Undo();
        string before = Outlined() + " " + Sequence();
        sb.Append(Check(first == "Take 1 [Red@11]" && before == "Before recording [Blue@1]",
            $"5 Undo again takes back take 2: {first}; and take 1: {before}"));
        ClearTakes();
        return sb.ToString();
    }

    public static string TakesKept()
    {
        var sb = new StringBuilder();
        var takes = Find<TakeManager>();
        ClearTakes();
        SetFrames(1);
        for (int i = 1; i <= 23; i++) MakeTake(i);

        string said = LastMessage;
        var rows = Root.Q("TakeList").Query<Label>(className: "take-text").ToList().Select(l => l.text).ToList();
        string[] wanted = new[] { "Before recording" }.Concat(Enumerable.Range(4, 20).Select(n => $"Take {n}")).ToArray();
        sb.Append(Check(rows.SequenceEqual(wanted) && Outlined() == "Take 23" && said.StartsWith("Take 23"),
            $"6 after 23 takes: {rows.Count} rows, {string.Join(", ", rows.Take(3))} … {rows[rows.Count - 1]}; {Outlined()} outlined; \"{said}\""));

        takes.ShowTake(4);
        sb.Append(Check(Sequence() == "[Red@4]" && Outlined() == "Take 4", $"6 Take 4 shown: {Outlined()} {Sequence()}, \"{LastMessage}\""));
        takes.Step(-1);
        sb.Append(Check(Outlined() == "Before recording" && Sequence() == "[Blue@1]", $"6 earlier: {Outlined()} {Sequence()}"));
        takes.Step(1);
        sb.Append(Check(Outlined() == "Take 4", $"6 later: {Outlined()}"));
        ClearTakes();
        return sb.ToString();
    }

    // --- 7: a key set with the modifier the app doesn't use ---

    static void PressKeys(string keys)
    {
        var list = keys.Split('+').Select(k => (Key)Enum.Parse(typeof(Key), k)).ToArray();
        for (int i = 1; i <= list.Length; i++)
        {
            InputSystem.QueueStateEvent(Keyboard.current, new KeyboardState(list.Take(i).ToArray()));
            InputSystem.Update();
        }
        InputSystem.QueueStateEvent(Keyboard.current, new KeyboardState());
        InputSystem.Update();
    }

    public static string OtherModifier()
    {
        var sb = new StringBuilder();
        var list = Find<KeyListUIManager>();
        var keybinds = KeybindManager.Instance;
        string saved = PlayerPrefs.HasKey("KeyChords") ? PlayerPrefs.GetString("KeyChords") : null;
        object row = ((IList)Field(list, "rows")).Cast<object>().First(r => (string)Field(r, "DisplayName") == "Tap");
        InputAction tap = keybinds.Asset.FindAction("Playback/Tap");
        KeyChord old = keybinds.GetChord(tap);

        string other = ChordInteraction.IsMac ? "LeftCtrl" : "LeftMeta", primary = ChordInteraction.IsMac ? "LeftMeta" : "LeftCtrl";
        Call(list, "OnRowClicked", row);
        PressKeys(other + "+Digit9");
        Call(keybinds, "Update");
        string kept = keybinds.GetBindingDisplayString(tap), said = LastMessage;
        sb.Append(Check(kept == old.ToString() && !keybinds.IsRebinding, $"7 Tap (key {old}) set with {other}+9: its key is {kept}, \"{said}\""));

        keybinds.SetChord(tap, old);
        Call(list, "OnRowClicked", row);
        PressKeys(primary + "+Digit9");
        Call(keybinds, "Update");
        sb.Append(Check(keybinds.GetBindingDisplayString(tap).EndsWith("+9"), $"7 and with {primary}+9: {keybinds.GetBindingDisplayString(tap)}"));

        keybinds.SetChord(tap, old);
        if (saved == null) PlayerPrefs.DeleteKey("KeyChords");
        else PlayerPrefs.SetString("KeyChords", saved);
        PlayerPrefs.Save();
        return sb.ToString();
    }

    // --- 8: the Random count slider dragged with Rec results on (a simulated mouse, so DragPoll follows) ---

    static Vector2 ToScreen(Vector2 panelPoint)
    {
        IPanel panel = Root.panel;
        Vector2 origin = RuntimePanelUtils.ScreenToPanel(panel, Vector2.zero);
        Vector2 unit = RuntimePanelUtils.ScreenToPanel(panel, Vector2.one) - origin;
        return new Vector2((panelPoint.x - origin.x) / unit.x, Screen.height - (panelPoint.y - origin.y) / unit.y);
    }

    static void Pointer(Vector2 at, bool isDown) =>
        InputSystem.QueueStateEvent(Mouse.current, new MouseState { position = at, buttons = (ushort)(isDown ? 1 : 0) });

    // presses the slider at the first fraction of its length and drags it through the others
    static IEnumerator Drag(string slider, params float[] fractions)
    {
        Rect track = Root.Q(slider).Q(className: SliderInt.dragContainerUssClassName).worldBound;
        Vector2 At(float fraction) => ToScreen(new Vector2(Mathf.Lerp(track.xMin, track.xMax, fraction), track.center.y));

        Pointer(At(fractions[0]), false);
        yield return null;
        foreach (float fraction in fractions)
        {
            Pointer(At(fraction), true);
            float until = Time.time + 0.1f;
            do yield return null; while (Time.time < until);
        }
        Pointer(At(fractions[fractions.Length - 1]), false);
        yield return null;
        yield return null;
        yield return null;
    }

    public static string DragStart()
    {
        AppDomain.CurrentDomain.SetData(MouseResult, null);
        Press("TabTransform");
        UiRoot.Instance.StartCoroutine(DragChecks());
        return "running";
    }

    static IEnumerator DragChecks()
    {
        InputSettings settings = InputSystem.settings;
        var background = settings.backgroundBehavior;
        var editorInput = settings.editorInputBehaviorInPlayMode;
        settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView;
        settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus;

        var sb = new StringBuilder();
        var frames = Find<FrameManager>();
        int Count(int frame) => EmitterUtils.GetEmitterCount(frames.PublishedSequence[frame - 1].StartGroups);
        for (int i = 0; i < 5; i++) yield return null;   // the page laid out

        SetFrames(1);
        PressSeg("RecResultsSeg", 1);
        var values = new List<int>();
        var slider = Root.Q<SliderInt>("RandomCount");
        EventCallback<ChangeEvent<int>> heard = evt => values.Add(evt.newValue);
        slider.RegisterValueChangedCallback(heard);

        yield return Drag("RandomCount", 0.1f, 0.2f, 0.3f, 0.4f, 0.5f);
        int total = frames.GetFrames().Count, last = Count(total);
        sb.Append(Check(total == 2 && Count(1) == 1 && values.Count > 2 && last == values[values.Count - 1],
            $"8 Rec results on, the slider dragged through [{string.Join(" ", values)}]: {total} frames, the last with {last} emitters"));

        yield return Drag("RandomCount", 0.7f, 0.8f, 0.9f);
        int two = frames.GetFrames().Count;
        sb.Append(Check(two == 3 && Count(two) == values[values.Count - 1] && Count(2) == last, $"8 dragged again: {two} frames, {Count(two)} emitters in the last"));

        frames.Undo();
        int undone = frames.GetFrames().Count;
        sb.Append(Check(undone == 2, $"8 Undo takes the second drag back: {undone} frames"));

        PressSeg("RecResultsSeg", 0);
        yield return Drag("RandomCount", 0.1f, 0.2f, 0.3f);
        sb.Append(Check(frames.GetFrames().Count == undone, $"8 with Rec results off no frame is added: {frames.GetFrames().Count} frames"));

        slider.UnregisterValueChangedCallback(heard);
        settings.backgroundBehavior = background;
        settings.editorInputBehaviorInPlayMode = editorInput;
        Press("TabCompose");
        AppDomain.CurrentDomain.SetData(MouseResult, sb.ToString());
    }

    public static string DragPoll() => (string)AppDomain.CurrentDomain.GetData(MouseResult) ?? "running";

    // --- 9: quitting (the clock switched off, as at quit) ---

    public static string Quit()
    {
        var sb = new StringBuilder();
        var engine = Find<ClockEngine>();
        SetFrames(8);

        string Quitting(bool isPlaying, bool isTransportSent, ClockMode mode)
        {
            engine.SetClockMode(mode);
            engine.SetTransportSent(isTransportSent);
            if (isPlaying) Press("PlayPause");
            Pump(80);
            Device.Drain();
            engine.enabled = false;
            string sent = Transport(Device.Drain());
            engine.enabled = true;
            StopAll();
            return sent;
        }

        string playing = Quitting(true, true, ClockMode.Send);
        sb.Append(Check(playing == "Stop", $"9 quit while playing and sending clock: sent [{playing}]"));
        string off = Quitting(true, false, ClockMode.Send);
        sb.Append(Check(off == "", $"9 with Start/Stop off: sent [{off}]"));
        string stopped = Quitting(false, true, ClockMode.Send);
        sb.Append(Check(stopped == "", $"9 quit while stopped, so the gear has stopped already: sent [{stopped}]"));
        string alone = Quitting(true, true, ClockMode.Internal);
        sb.Append(Check(alone == "", $"9 quit while playing on the Internal clock: sent [{alone}]"));

        engine.SetTransportSent(true);
        engine.SetClockMode(ClockMode.Internal);
        return sb.ToString();
    }

    // --- 10: nothing to clear, so nothing to undo ---

    public static string Empty()
    {
        var sb = new StringBuilder();
        var frames = Find<FrameManager>();

        int StepsOf(Action edit)
        {
            UndoSteps.Clear();
            frames.MarkUndoStep();
            edit();
            return UndoSteps.Count;
        }

        frames.SetFrames(new List<Frame> { new Frame() });
        int clear = StepsOf(frames.ClearFrame);
        string clearSaid = LastMessage;
        int delete = StepsOf(frames.DeleteFrame), all = StepsOf(frames.DeleteAllFrames);
        sb.Append(Check(clear == 0 && delete == 0 && all == 0, $"10 one empty frame: Clear adds {clear} undo steps (\"{clearSaid}\"), Delete {delete}, Delete all {all} (\"{LastMessage}\")"));

        SetFrames(1);
        int drawn = StepsOf(frames.ClearFrame);
        frames.SetFrames(new List<Frame> { new Frame(new FrameSnapshot(new ulong[4], new[] { FrameEvent.NoteOn(0, 0, 60, 100) })) });
        int note = StepsOf(frames.ClearFrame);
        frames.SetFrames(new List<Frame> { new Frame(), new Frame() });
        int two = StepsOf(frames.DeleteAllFrames);
        sb.Append(Check(drawn == 1 && note == 1 && two == 1, $"10 still a step: a frame with an emitter cleared {drawn}, one with only a note {note}, two empty frames deleted {two}"));
        return sb.ToString();
    }

    // --- 11: Stop ---

    public static string StopOnce()
    {
        var sb = new StringBuilder();
        SetFrames(8);
        SetBpm(240);

        GoTo(3);
        Press("PlayPause");
        Pump(600);
        int playing = ShownFrame;
        Press("Stop");
        Pump(20);
        sb.Append(Check(playing > 3 && ShownFrame == 3 && State != PlaybackState.Playing && !IsEnabled("Stop"),
            $"11 played from 3, Stop at frame {playing}: on frame {ShownFrame}, {State}, Stop {(IsEnabled("Stop") ? "enabled" : "dimmed")}, \"{LastMessage}\""));

        GoTo(6);
        Press("PlayPause");
        Pump(1100);
        int ended = ShownFrame;
        bool isOffered = IsEnabled("Stop");
        string said = LastMessage;
        if (isOffered) Press("Stop");
        Pump(20);
        sb.Append(Check(ended == 8 && isOffered && ShownFrame == 6 && !IsEnabled("Stop"),
            $"11 played from 6 to the end (\"{said}\"): on frame {ended}, Stop {(isOffered ? "enabled" : "dimmed")}; pressed: on frame {ShownFrame}"));

        // Pause stays put, and Stop goes back from there too
        GoTo(2);
        Press("PlayPause");
        Pump(600);
        Press("PlayPause");
        Pump(20);
        int paused = ShownFrame;
        Press("Stop");
        Pump(20);
        sb.Append(Check(paused > 2 && ShownFrame == 2 && !IsEnabled("Stop"), $"11 played from 2, paused on {paused}, Stop: on frame {ShownFrame}"));

        // Direction picked on the way doesn't change where Stop goes
        PressSeg("LoopSeg", 1);
        GoTo(2);
        Press("PlayPause");
        Pump(600);
        Press("PlayPause");
        PressSeg("DirectionSeg", 1);
        PressSeg("DirectionSeg", 0);
        Press("PlayPause");
        Pump(300);
        Press("Stop");
        Pump(20);
        PressSeg("LoopSeg", 0);
        sb.Append(Check(ShownFrame == 2, $"11 played from 2, Direction changed on the way, Stop: on frame {ShownFrame}"));

        // Out unplugged: it stops where it is, as before
        GoTo(3);
        Press("PlayPause");
        Pump(600);
        playing = ShownFrame;
        Find<MidiOutputScheduler>().ClearOutputDevice();
        Pump(20);
        int stayed = ShownFrame;
        Find<MidiOutputScheduler>().SetOutputDevice(Device);
        Pump(20);
        sb.Append(Check(playing > 3 && stayed == playing && State != PlaybackState.Playing, $"11 Out gone at frame {playing}: on frame {stayed}, {State}"));
        StopAll();
        SetBpm(120);
        return sb.ToString();
    }

    // --- 12: Undo of a load, and the loop range after Undo of a deletion ---

    static int IndexOf(int cc) => SoundParameterManager.IndexOf(cc);

    static string Whole()
    {
        Vector2Int loop = Find<FrameSequenceManager>().LoopRange;
        var parameters = Find<SoundParameterManager>();
        return $"{Find<FrameManager>().GetFrames().Count} frames, {Find<MidiTempoManager>().GetBpm()} BPM, canvas {Find<CanvasManager>().Program + 1}, " +
               $"loop {loop.x}–{loop.y}, CC40 {parameters.GetValue(IndexOf(40))}, CC56 {parameters.GetValue(IndexOf(56))}";
    }

    public static string LoadUndone()
    {
        var sb = new StringBuilder();
        var frames = Find<FrameManager>();
        var sequencer = Find<FrameSequenceManager>();
        var parameters = Find<SoundParameterManager>();
        if (Lit("LoadSendsSeg") != 1) PressSeg("LoadSendsSeg", 1);

        Load(MakeFile(5, 100, 4, new Vector2Int(2, 3), new Vector2Int(40, 90)));
        Pump(40);
        string first = Whole();
        Load(MakeFile(3, 140, 6, new Vector2Int(1, 2), new Vector2Int(40, 20), new Vector2Int(56, 30)));
        Pump(40);
        string second = Whole();
        Device.Drain();

        Press("Undo");
        Pump(40);
        string undone = Whole(), said = LastMessage;
        var sent = Device.Drain();
        sb.Append(Check(undone == first, $"12 {first}; then a file loaded: {second}; Undo: {undone} (\"{said}\")"));
        sb.Append(Check(sent.Contains("Program4") && sent.Contains("CC40=90"), $"12 and the Tempera gets the canvas and values back: [{string.Join(" ", sent)}]"));

        Press("Redo");
        Pump(40);
        sb.Append(Check(Whole() == second, $"12 Redo: {Whole()}"));

        // with Load sends off they come back without being sent
        PressSeg("LoadSendsSeg", 0);
        Device.Drain();
        Press("Undo");
        Pump(40);
        sent = Device.Drain();
        sb.Append(Check(Whole() == first && !sent.Any(s => s.StartsWith("Program") || s.StartsWith("CC40") || s.StartsWith("CC56")),
            $"12 with Load sends off, Undo: {Whole()}, sent [{string.Join(" ", sent)}]"));
        PressSeg("LoadSendsSeg", 1);

        SetFrames(8);
        sequencer.SetLoopRange(5, 8);
        frames.GoToSelectedFrame(6);
        frames.MarkUndoStep();
        frames.DeleteFrame();
        Vector2Int deleted = sequencer.LoopRange;
        frames.Undo();
        Pump();
        Vector2Int back = sequencer.LoopRange;
        sb.Append(Check(deleted == new Vector2Int(5, 7) && back == new Vector2Int(5, 8), $"12 loop 5–8, frame 6 deleted: {deleted.x}–{deleted.y}; Undo: {back.x}–{back.y}"));

        // Delete all takes the range too, and Undo brings it back
        frames.MarkUndoStep();
        frames.DeleteAllFrames();
        Pump();
        Vector2Int none = sequencer.LoopRange;
        frames.Undo();
        Pump();
        back = sequencer.LoopRange;
        sb.Append(Check(none == Vector2Int.zero && back == new Vector2Int(5, 8), $"12 Delete all: loop {none.x}–{none.y}; Undo: {back.x}–{back.y}"));

        // a range set by hand since is the one that stays
        frames.GoToSelectedFrame(6);
        frames.MarkUndoStep();
        frames.DeleteFrame();
        sequencer.SetLoopRange(1, 2);
        frames.Undo();
        Pump();
        back = sequencer.LoopRange;
        sb.Append(Check(back == new Vector2Int(1, 2), $"12 a frame deleted, then the range set to 1–2, Undo: {back.x}–{back.y}"));

        sequencer.ClearLoopRange();
        parameters.UnsetAll();
        return sb.ToString();
    }

    // --- 13: Undo of Sound values ---

    static void NewGesture() => Find<FrameManager>().MarkUndoStep();

    public static string SoundUndone()
    {
        var sb = new StringBuilder();
        var frames = Find<FrameManager>();
        var parameters = Find<SoundParameterManager>();
        SetFrames(2);
        parameters.SetTarget(SoundTarget.Sequence);
        parameters.UnsetAll();
        int volume = IndexOf(40), cutoff = IndexOf(24);
        string Values() => $"{parameters.GetValue(volume)} {parameters.GetValue(cutoff)}";

        NewGesture();
        parameters.SetValue(volume, 60);
        UndoSteps.Clear();

        // one drag, then another
        NewGesture();
        foreach (int value in new[] { 70, 80, 90 }) parameters.SetValue(volume, value);
        NewGesture();
        foreach (int value in new[] { 10, 20 }) parameters.SetValue(cutoff, value);
        int steps = UndoSteps.Count;
        string labels = Labels();
        Pump(20);
        Device.Drain();
        string sequence = Sequence();
        frames.Undo();
        Pump(20);
        string once = Values();
        frames.Undo();
        Pump(20);
        string twice = Values();
        var sent = Device.Drain();
        sb.Append(Check(steps == 2 && once == "90 -1" && twice == "60 -1" && Sequence() == sequence,
            $"13 Volume dragged from 60 to 90, then Cutoff to 20: {steps} steps ({labels}); Undo: {once}; Undo: {twice}"));
        sb.Append(Check(sent.Contains("CC40=60") && !sent.Contains("CC24=0"), $"13 and the Tempera hears it: [{string.Join(" ", sent)}]"));
        frames.Redo();
        frames.Redo();
        sb.Append(Check(Values() == "90 20", $"13 Redo twice: {Values()}"));

        UndoSteps.Clear();
        NewGesture();
        parameters.UnsetAll();
        string unset = Values();
        NewGesture();
        parameters.UnsetAll();
        steps = UndoSteps.Count;
        frames.Undo();
        sb.Append(Check(unset == "-1 -1" && steps == 1 && Values() == "90 20", $"13 Unset all, twice: {unset}, {steps} step; Undo: {Values()}"));

        // a right-click acts on the press itself, so it's a step of its own before the press has been noticed too
        UndoSteps.Clear();
        NewGesture();
        parameters.SetValue(volume, 50);
        parameters.UnsetValue(volume);
        steps = UndoSteps.Count;
        unset = Values();
        frames.Undo();
        once = Values();
        frames.Undo();
        sb.Append(Check(steps == 2 && unset == "-1 20" && once == "50 20" && Values() == "90 20",
            $"13 Volume dragged to 50, then unset with a right-click: {steps} steps, {unset}; Undo: {once}; Undo: {Values()}"));

        // the same with Per frame on, for the frame's own change
        string FrameVolume()
        {
            foreach (FrameEvent frameEvent in frames.PublishedCurrentFrame.Events)
                if (frameEvent.IsControl && frameEvent.ControlNumber == 40) return frameEvent.Value.ToString();
            return "-";
        }

        UndoSteps.Clear();
        NewGesture();
        parameters.SetTarget(SoundTarget.Frame);
        parameters.SetValue(volume, 50);
        parameters.UnsetValue(volume);
        steps = UndoSteps.Count;
        unset = FrameVolume();
        frames.Undo();
        once = FrameVolume();
        frames.Undo();
        sb.Append(Check(steps == 2 && unset == "-" && once == "50" && FrameVolume() == "-",
            $"13 the same with Per frame on: {steps} steps, the frame's {unset}; Undo: {once}; Undo: {FrameVolume()}"));
        parameters.SetTarget(SoundTarget.Sequence);

        // the frames' own steps stay in step with them
        UndoSteps.Clear();
        NewGesture();
        frames.ClearFrame();
        NewGesture();
        parameters.SetValue(volume, 33);
        NewGesture();
        frames.DeleteFrame();
        frames.Undo();
        string afterDelete = $"{frames.GetFrames().Count} frames, {Values()}";
        frames.Undo();
        string afterSlider = $"{frames.GetFrames().Count} frames, {Values()} {Sequence()}";
        frames.Undo();
        sb.Append(Check(afterDelete == "2 frames, 33 20" && afterSlider == "2 frames, 90 20 [] [Blue@2]" && Sequence() == sequence && Values() == "90 20",
            $"13 Clear, slider, Delete, then Undo: {afterDelete}; {afterSlider}; {Sequence()} {Values()}"));

        parameters.UnsetAll();
        return sb.ToString();
    }

    // --- 14: a latched run ---

    public static string LatchedRun()
    {
        var sb = new StringBuilder();
        var frames = Find<FrameManager>();
        var results = Find<TransformManager>();
        SetFrames(1);
        Press("TabTransform");
        Press("TransformReset");
        PressSeg("TransformTypeSeg", TypeOption(TransformType.Shift));
        PressSeg("WrapSeg", 1);
        SetBpm(480);
        PressSeg("LatchSeg", 1);
        Press("DirRight");
        UndoSteps.Clear();
        NewGesture();

        // clicks that change nothing in the frames, as the run goes on
        void Run(int clicks)
        {
            for (int i = 0; i < clicks; i++)
            {
                Pump(140);
                NewGesture();
            }
            Pump(140);
        }

        Run(4);
        int steps = UndoSteps.Count;
        string moved = Sequence();
        sb.Append(Check(steps == 1 && moved != "[Blue@1]", $"14 Shift Right latched for five beats with four clicks elsewhere: {steps} undo steps, {moved}"));

        // an edit is a step of its own, and the run after it another
        frames.AddEmitter(new Vector2Int(0, 0));
        Run(1);
        sb.Append(Check(UndoSteps.Count == steps + 2, $"14 an emitter drawn on the way: {UndoSteps.Count - steps} more steps ({Labels()})"));

        // unlatched: the run is over, and the next one is another step
        PressSeg("LatchSeg", 0);
        Pump(20);
        int before = UndoSteps.Count;
        PressSeg("LatchSeg", 1);
        Press("DirRight");
        Run(1);
        PressSeg("LatchSeg", 0);
        Pump(20);
        sb.Append(Check(UndoSteps.Count == before + 1, $"14 latched again: {UndoSteps.Count - before} more step"));

        // the first run goes back in one
        while (UndoSteps.Count > 0) frames.Undo();
        sb.Append(Check(Sequence() == "[Blue@1]", $"14 Undo to the start: {Sequence()}"));

        // a beat between the frames coming back and the results being dropped: the next one starts from the frame that's
        // back. The clock is off meanwhile, so these are the only beats
        PressSeg("LatchSeg", 1);
        Press("DirRight");
        Find<ClockEngine>().enabled = false;
        Call(results, "ActionOnClockBeat", new ClockBeat(0, 0, 0));
        Call(results, "DropBeatResults");
        Call(results, "ActionOnClockBeat", new ClockBeat(0, 1, 0));
        Call(results, "Update");
        string after = Sequence();
        Find<ClockEngine>().enabled = true;
        sb.Append(Check(after == "[Blue@9]", $"14 a beat's result dropped, then another beat: {after}"));

        Press("TransformReset");
        SetBpm(120);
        Press("TabCompose");
        return sb.ToString();
    }

    // --- 15: the canvas with Load sends off ---

    public static string CanvasHeld()
    {
        var sb = new StringBuilder();
        if (Lit("LoadSendsSeg") != 0) PressSeg("LoadSendsSeg", 0);
        Pump(20);
        Device.Drain();
        Load(MakeFile(2, 120, 8, default, new Vector2Int(40, 77)));
        Pump(40);
        var sent = Device.Drain();
        int program = Find<CanvasManager>().Program;
        sb.Append(Check(program == 8 && !sent.Any(s => s.StartsWith("Program") || s == "CC40=77"),
            $"15 Load sends off, a file with canvas 9 loaded: canvas {program + 1} shown, sent [{string.Join(" ", sent)}]"));

        PressSeg("LoadSendsSeg", 1);
        Load(MakeFile(2, 120, 9, default, new Vector2Int(40, 78)));
        Pump(40);
        sent = Device.Drain();
        sb.Append(Check(sent.Contains("Program9") && sent.Contains("CC40=78"), $"15 Load sends on, canvas 10: sent [{string.Join(" ", sent)}]"));

        Find<CanvasManager>().StepCanvas(-1);
        Find<SoundParameterManager>().UnsetAll();
        return sb.ToString();
    }

    // --- 16: a slider moved while playing with Per frame on ---

    public static string LiveSlider()
    {
        var sb = new StringBuilder();
        var parameters = Find<SoundParameterManager>();
        parameters.SetTarget(SoundTarget.Sequence);
        parameters.UnsetAll();
        // Blue's volume: 50 from frame 1, 70 from frame 5
        Find<FrameManager>().SetFrames(Enumerable.Range(1, 8).Select(i =>
            i == 1 ? NewFrame(i, FrameEvent.Control(0, 40, 50)) : i == 5 ? NewFrame(i, FrameEvent.Control(0, 40, 70)) : NewFrame(i)).ToList());
        GoTo(1);
        parameters.SetTarget(SoundTarget.Frame);
        SetBpm(240);
        Pump(40);
        string Volume() => string.Join(" ", Device.Drain().Where(s => s.StartsWith("CC40=")).Select(s => s.Substring(5)));

        Press("PlayPause");
        Pump(300);
        Volume();
        int at = ShownFrame;
        parameters.SetValue(IndexOf(40), 99);
        Pump(40);
        string moved = Volume();
        while (ShownFrame < 4) Pump(5);
        string next = Volume();
        while (ShownFrame < 6) Pump(5);
        string own = Volume();
        sb.Append(Check(at == 2 && moved == "99" && next == "" && own == "70",
            $"16 Volume moved to 99 on frame {at}: sent [{moved}]; frames 3 and 4: [{next}]; frame 5, which sets it to 70: [{own}]"));

        // moved again and stopped: back to what the frame has
        parameters.SetValue(IndexOf(40), 98);
        Pump(40);
        Volume();
        Press("Stop");
        Pump(60);
        string stopped = Volume();
        sb.Append(Check(ShownFrame == 1 && stopped.EndsWith("50"), $"16 moved to 98, then Stop: sent [{stopped}] on frame {ShownFrame}"));

        // the sequence's own value undone meanwhile: what was moved goes with it, as when that value is set
        int cutoff = IndexOf(24);
        int Held(int cc) => ((int[])Field(parameters, "heldLiveValues"))[cc];
        parameters.SetTarget(SoundTarget.Sequence);
        NewGesture();
        parameters.SetValue(cutoff, 20);
        NewGesture();
        parameters.SetValue(cutoff, 40);
        parameters.SetTarget(SoundTarget.Frame);
        Press("PlayPause");
        Pump(100);
        parameters.SetValue(cutoff, 99);
        parameters.SetValue(IndexOf(25), 98);
        Pump(40);
        int held = Held(24);
        Device.Drain();
        Find<FrameManager>().Undo();
        Pump(40);
        string back = string.Join(" ", Device.Drain().Where(s => s.StartsWith("CC24=")));
        sb.Append(Check(held == 99 && Held(24) == -1 && Held(25) == 98 && back == "CC24=20",
            $"16 Cutoff moved to {held} while playing, then its last own change undone: sent [{back}], held {Held(24)}; Resonance still {Held(25)}"));
        Press("Stop");
        Pump(40);

        parameters.SetTarget(SoundTarget.Sequence);
        parameters.UnsetAll();
        SetBpm(120);
        return sb.ToString();
    }

    public static string Cleanup()
    {
        StopAll();
        Find<TransformEventController>().OnReset();
        Find<FrameSequenceManager>().ClearLoopRange();
        SetBpm(120);
        Find<FrameManager>().SetFrames(new List<Frame> { new Frame() });

        var saved = (int[])AppDomain.CurrentDomain.GetData(PrefsKey);
        for (int i = 0; i < IntPrefs.Length; i++)
        {
            if (saved[i] == int.MinValue) PlayerPrefs.DeleteKey(IntPrefs[i]);
            else PlayerPrefs.SetInt(IntPrefs[i], saved[i]);
        }
        PlayerPrefs.Save();

        Find<MidiOutputScheduler>().ClearOutputDevice();
        return "cleaned";
    }
}
