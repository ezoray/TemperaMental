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
using TemperaMental.Midi.Devices;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.IO;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Midi.Transforms;
using TemperaMental.Transforms;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// Play-mode checks for the bugs left open by the deep dive of 2026-12-13 (items 14 to 22 and the small ones): latched
// transforms with 2-Lane, Swap with two directions, the first latched step, the Transform hint, notes when Out changes
// or two players share a note, a port that fails to open, Hold's channel, the loop range when frames are deleted,
// tooltips, the dimmed lead button, Setup's Clock from, incoming MIDI and Setup › Log, Append's tempo, the draw colour
// after a reconnect, and Sound's spacing. Prints PASS / FAIL. Written to compile against the code before the fixes too,
// so each check can be seen failing there: anything new is reached by reflection. A fake output device records what
// the app sends.
public static class OpenBugsHarness
{
    class CapturingDevice : IOutputDevice
    {
        public readonly ConcurrentQueue<MidiMessageData> Sent;
        public CapturingDevice(ConcurrentQueue<MidiMessageData> sent = null) { Sent = sent ?? new ConcurrentQueue<MidiMessageData>(); }
        public event EventHandler<MidiEventSentEventArgs> EventSent { add { } remove { } }
        public void PrepareForEventsSending() { }
        public void SendEvent(MidiEvent midiEvent) => Sent.Enqueue(MidiMessageData.FromEvent(midiEvent, Stopwatch.GetTimestamp()));
        public void Dispose() { }

        public List<string> Drain()
        {
            var list = new List<string>();
            while (Sent.TryDequeue(out var m))
                list.Add(m.Kind == MidiMessageKind.ControlChange ? $"CC{m.Data1}={m.Data2}"
                    : m.Kind == MidiMessageKind.NoteOn ? $"On{m.Data1}" : m.Kind == MidiMessageKind.NoteOff ? $"Off{m.Data1}" : m.Kind.ToString());
            return list;
        }
    }

    const string DeviceKey = "tm_ob_dev";
    const string StateKey = "tm_ob_state";

    // each run compiles a new copy of this class, so only the queue (a system type) is kept between runs
    static CapturingDevice device;
    static CapturingDevice Device => device ?? (device = new CapturingDevice((ConcurrentQueue<MidiMessageData>)AppDomain.CurrentDomain.GetData(DeviceKey)));

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>();

    static VisualElement Root => UiRoot.Instance.Root;

    static string Check(bool pass, string what) => (pass ? "PASS " : "FAIL ") + what + "\n";

    const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public;

    static object Field(object target, string name)
    {
        for (Type type = target.GetType(); type != null; type = type.BaseType)
        {
            var field = type.GetField(name, Any);
            if (field != null) return field.GetValue(target);
        }
        throw new Exception("no field " + name);
    }

    static void SetField(object target, string name, object value)
    {
        for (Type type = target.GetType(); type != null; type = type.BaseType)
        {
            var field = type.GetField(name, Any);
            if (field != null) { field.SetValue(target, value); return; }
        }
        throw new Exception("no field " + name);
    }

    static object Call(object target, string name, params object[] args)
    {
        for (Type type = target.GetType(); type != null; type = type.BaseType)
        {
            var method = type.GetMethods(Any).FirstOrDefault(m => m.Name == name && m.GetParameters().Length == args.Length);
            if (method != null) return method.Invoke(target, args);
        }
        return null;
    }

    static bool HasMethod(object target, string name) => target.GetType().GetMethod(name, Any) != null;

    static void Press(string name)
    {
        if (!UiRoot.Instance.Press(name)) throw new Exception("can't press " + name);
    }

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

    static string Text(string name) => Root.Q(name) is TextElement t ? t.text : "?";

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

    static bool HasDoubles(ulong[] groups)
    {
        for (int a = 0; a < 4; a++)
            for (int b = a + 1; b < 4; b++)
                if ((groups[a] & groups[b]) != 0) return true;
        return false;
    }

    static int Index(int column, int row) => column * 8 + row;

    static void SetFrames(int count, Func<int, ulong[]> groups = null)
    {
        var list = new List<Frame>();
        for (int i = 1; i <= count; i++) list.Add(new Frame(new FrameSnapshot(groups != null ? groups(i) : Groups((0, i)), FrameEvent.None)));
        Find<FrameManager>().SetFrames(list);
    }

    public static string Setup()
    {
        device = new CapturingDevice();
        AppDomain.CurrentDomain.SetData(DeviceKey, device.Sent);

        Find<MidiOutputScheduler>().SetOutputDevice(device);
        Find<ClockEventController>().ActionOnClockRoutingChanged(new ClockRouting(null, ClockDestination.SameAsOut, null, true));
        Find<ClockEngine>().SetClockMode(ClockMode.Internal);
        // slow, so no latched beat moves anything while a check runs
        Find<MidiTempoManager>().SetBpm(10);
        Find<ClockEngine>().SetBpm(10);

        Thread.Sleep(60);
        device.Drain();
        return "ready";
    }

    // --- transforms (14 to 17) ---

    static TransformManager Manager => Find<TransformManager>();

    static ulong[] RunLocked(TransformBaseService service, ulong[] groups)
    {
        lock (Field(Manager, "transformLock"))
            return (ulong[])service.DoTransform((ulong[])groups.Clone()).Clone();
    }

    static void SetIndividual(TransformBaseService service, int colour, TransformDirections directions)
    {
        var emitters = (IList)Field(Field(service, "individualModeState"), "emitters");
        emitters[colour].GetType().GetField("CurrentDirections").SetValue(emitters[colour], directions);
    }

    public static string Transforms()
    {
        var sb = new StringBuilder();
        bool[] lanes = TemperaMental.Settings.EmitterSettingsManager.CurrentTwoLanes;
        bool[] savedLanes = (bool[])lanes.Clone();

        // 14: Blue's lane (columns 0–1) on, with a Yellow emitter left in it; Red moves left into that cell, and the
        // lane takes it for Blue
        var shift = Find<ShiftTransformService>();
        lock (Field(Manager, "transformLock"))
        {
            for (int c = 0; c < 4; c++) lanes[c] = c == 0;
            if (shift.TransformMode != TransformMode.Individual) shift.ChangeTransformMode();
            SetIndividual(shift, 1, TransformDirections.Left);
        }
        int inLane = Index(1, 3), red = Index(2, 3);
        ulong[] start = Groups((2, inLane), (1, red), (3, Index(6, 6)));
        ulong[] result = RunLocked(shift, start);
        sb.Append(Check(!HasDoubles(result) && result[0] == 1UL << inLane,
            $"14 Individual Shift, Red left into Blue's 2-Lane where Yellow sits: {Describe(start)} becomes {Describe(result)}"));

        // and a random sweep: never two colours in a cell
        var random = new System.Random(3);
        int doubled = 0;
        string example = "";
        for (int n = 0; n < 500; n++)
        {
            var groups = new ulong[4];
            for (int cell = 0; cell < 64; cell++)
                if (random.Next(3) == 0) groups[random.Next(4)] |= 1UL << cell;
            lock (Field(Manager, "transformLock"))
            {
                for (int c = 0; c < 4; c++)
                {
                    lanes[c] = random.Next(2) == 0;
                    SetIndividual(shift, c, random.Next(3) == 0 ? TransformDirections.None : (TransformDirections)(1 << random.Next(4)));
                }
            }
            ulong[] r = RunLocked(shift, groups);
            if (!HasDoubles(r)) continue;
            doubled++;
            if (example == "") example = $" (e.g. {Describe(groups)} gave {Describe(r)})";
        }
        sb.Append(Check(doubled == 0, $"14 500 random patterns, Individual Shift with 2-Lane on for some colours: {doubled} with a cell of two colours{example}"));
        lock (Field(Manager, "transformLock"))
        {
            for (int c = 0; c < 4; c++) SetIndividual(shift, c, TransformDirections.None);
            if (shift.TransformMode != TransformMode.Simple) shift.ChangeTransformMode();
            for (int c = 0; c < 4; c++) lanes[c] = false;
        }

        // 15: Swap with Left and Up latched, through the buttons
        Press("TabTransform");
        Press("TransformReset");
        PressSeg("TransformTypeSeg", TypeOption(TransformType.Swap));
        PressSeg("LatchSeg", 1);
        Press("DirLeft");
        Press("DirUp");
        var swap = Find<SwapTransformService>();
        TransformDirections latched = swap.GetTransformDetail().CurrentDirections;
        start = Groups((0, 1), (1, 2), (2, 3), (3, 4));
        result = RunLocked(swap, start);
        // Left: each colour takes the one before's (Blue gets Green's); then Up trades Blue and Green
        string wanted = Describe(Groups((0, 3), (1, 1), (2, 2), (3, 4)));
        sb.Append(Check(Describe(result) == wanted, $"15 Swap with {latched} latched: {Describe(start)} becomes {Describe(result)}, wanted {wanted}"));
        Press("TransformReset");

        // 16: Shift at a rate of 4; latched, three beats pass with nothing to repeat, then Right
        PressSeg("TransformTypeSeg", TypeOption(TransformType.Shift));
        PressSeg("RateSeg", 3);
        PressSeg("LatchSeg", 1);
        lock (Field(Manager, "transformLock"))
            for (int i = 0; i < 3; i++) shift.TickAndCheck();
        Press("DirRight");
        int next = shift.BeatsToNextFire;
        sb.Append(Check(next == 4, $"16 Rate 4, three beats latched with no direction, then Right: next step in {next} beats"));
        Press("TransformReset");

        // 17: the hint with Rate Off, and when another colour is picked in Individual mode
        PressSeg("LatchSeg", 1);
        Press("DirRight");
        PressSeg("RateSeg", 0);
        string hint = Text("TransformHint");
        sb.Append(Check(hint.Contains("Off"), $"17 Right latched, Rate Off: \"{hint}\""));
        Press("TransformReset");

        PressSeg("TransformModeSeg", (int)TransformMode.Individual);
        PressSeg("LatchSeg", 1);
        Press("TransformBlue");
        Press("DirRight");
        string blueHint = Text("TransformHint");
        Press("TransformRed");
        string redHint = Text("TransformHint");
        sb.Append(Check(redHint != blueHint && !redHint.Contains("right"),
            $"17 Individual, Blue's Right latched, then Red picked: \"{blueHint}\" then \"{redHint}\""));
        Press("TransformReset");
        PressSeg("TransformModeSeg", (int)TransformMode.Simple);

        for (int c = 0; c < 4; c++) lanes[c] = savedLanes[c];
        return sb.ToString();
    }

    // --- notes (18, 20, 22) and the draw colour after a reconnect ---

    public static string Notes()
    {
        var sb = new StringBuilder();
        var scheduler = Find<MidiOutputScheduler>();
        var hold = Find<HoldNoteManager>();
        int note = hold.Note;

        // 18: Hold on, then Out changes. What the device manager does before it closes the old device (the fix
        // releases its notes there); then the new device is chosen
        var a = new CapturingDevice();
        scheduler.SetOutputDevice(a);
        Thread.Sleep(30);
        hold.SetHold(true);
        Thread.Sleep(30);
        a.Drain();
        if (HasMethod(scheduler, "ReleaseNotes")) Call(scheduler, "ReleaseNotes", a);
        var b = new CapturingDevice();
        scheduler.SetOutputDevice(b);
        Thread.Sleep(50);
        var toA = a.Drain();
        var toB = b.Drain();
        sb.Append(Check(toA.Contains("Off" + note) && toB.Contains("On" + note),
            $"18 Hold on, Out changed: the old device got [{string.Join(" ", toA)}], the new one [{string.Join(" ", toB.Take(6))}]"));
        hold.SetHold(false);
        Thread.Sleep(30);
        var off = b.Drain();
        sb.Append(Check(off.Contains("Off" + note), $"   Hold off: the new device got [{string.Join(" ", off)}]"));

        // 20: Hold on, and Keys from plays the same note and lets it go: Hold's note keeps sounding until Hold ends it
        Device.Drain();
        scheduler.SetOutputDevice(Device);
        Thread.Sleep(30);
        Device.Drain();
        var keys = Find<KeysThruManager>();
        hold.SetHold(true);
        Thread.Sleep(20);
        keys.Play(true, note, 90, Stopwatch.GetTimestamp());
        Thread.Sleep(20);
        keys.Play(false, note, 0, Stopwatch.GetTimestamp());
        Thread.Sleep(30);
        var keysSent = Device.Drain();
        sb.Append(Check(!keysSent.Contains("Off" + note) && hold.IsHolding,
            $"20 Hold on, Keys from plays {note} and lets go: sent [{string.Join(" ", keysSent)}], Hold shows {(hold.IsHolding ? "On" : "Off")}"));
        hold.SetHold(false);
        Thread.Sleep(30);
        var holdOff = Device.Drain();
        sb.Append(Check(holdOff.Contains("Off" + note), $"   then Hold off: sent [{string.Join(" ", holdOff)}]"));

        // and the other way round: Keys holds it, Hold goes on and off; the key's note sounds until it's let go
        keys.Play(true, note, 90, Stopwatch.GetTimestamp());
        Thread.Sleep(20);
        hold.SetHold(true);
        Thread.Sleep(20);
        hold.SetHold(false);
        Thread.Sleep(30);
        var holdCut = Device.Drain();
        keys.Play(false, note, 0, Stopwatch.GetTimestamp());
        Thread.Sleep(30);
        var keyOff = Device.Drain();
        sb.Append(Check(!holdCut.Contains("Off" + note) && keyOff.Contains("Off" + note),
            $"20 Keys from holds {note}, Hold on and off: sent [{string.Join(" ", holdCut)}], then the key let go: [{string.Join(" ", keyOff)}]"));

        // 22: a channel set before Hold's Awake runs (as MidiSettingsManager's Awake can) is kept
        var holder = new GameObject("TM test Hold");
        holder.SetActive(false);
        var fresh = holder.AddComponent<HoldNoteManager>();
        fresh.SetMidiChannel(5);
        holder.SetActive(true);
        int channel = (int)Field(fresh, "channel");
        Object.DestroyImmediate(holder);
        sb.Append(Check(channel == 4, $"22 channel 5 set before Hold's Awake: Hold's channel is {channel + 1}"));

        // the draw colour after the Tempera is chosen again (unplugged and back): the next select is sent
        scheduler.EnqueueSelectEmitter(2);
        Thread.Sleep(30);
        Device.Drain();
        var again = new CapturingDevice();
        scheduler.SetOutputDevice(again);
        Thread.Sleep(30);
        again.Drain();
        scheduler.EnqueueSelectEmitter(2);
        Thread.Sleep(30);
        var selects = again.Drain();
        sb.Append(Check(selects.Contains("CC10=2"), $"Yellow selected, the device chosen again, Yellow selected: sent [{string.Join(" ", selects)}]"));

        scheduler.SetOutputDevice(Device);
        Thread.Sleep(30);
        Device.Drain();
        return sb.ToString();
    }

    // --- 19: a port that fails to open ---

    public static string FailedPort()
    {
        var sb = new StringBuilder();
        var devices = Find<DeviceManager>();
        var outputs = (List<string>)Field(devices, "connectedOutputs");
        string before = (string)Field(devices, "currentOutputName");
        const string missing = "TM test port that won't open";
        outputs.Add(missing);

        devices.SetOutputDevice(missing);
        UnityEditor.EditorApplication.isPaused = false;   // the error it logs pauses the Editor

        bool isListed = ((List<string>)Field(devices, "connectedOutputs")).Contains(missing);
        bool isListedInMenu = Root.Q<DropdownField>("OutDevice")?.choices.Contains(missing) ?? false;
        bool isPlayEnabled = Root.Q("PlayPause").enabledSelf;
        sb.Append(Check(isListed && isListedInMenu && isPlayEnabled && !Root.Q("Hold").enabledSelf,
            $"19 Out set to a port that fails to open: still listed {isListed}, in the Out menu {isListedInMenu}, Play enabled {isPlayEnabled}, Hold not"));

        ((List<string>)Field(devices, "connectedOutputs")).Remove(missing);
        if (before != null) devices.SetOutputDevice(before);
        Find<MidiOutputScheduler>().SetOutputDevice(Device);
        return sb.ToString();
    }

    // --- frames: the loop range, deleting the only frame, Append's tempo ---

    public static string Frames()
    {
        var sb = new StringBuilder();
        var frames = Find<FrameManager>();
        var sequence = Find<FrameSequenceManager>();

        SetFrames(8);
        sequence.SetLoopRange(5, 8);
        frames.GoToSelectedFrame(2);
        frames.DeleteFrame();
        Vector2Int range = sequence.LoopRange;
        sb.Append(Check(range == new Vector2Int(4, 7), $"Loop 5–8 of 8, frame 2 deleted: loop {range.x}–{range.y} of {frames.GetFrames().Count}"));

        frames.GoToSelectedFrame(7);
        frames.DeleteFrame();
        range = sequence.LoopRange;
        sb.Append(Check(range == new Vector2Int(4, 6), $"   its last frame (7) deleted: loop {range.x}–{range.y} of {frames.GetFrames().Count}"));

        frames.GoToSelectedFrame(2);
        frames.InsertFrame();
        range = sequence.LoopRange;
        sb.Append(Check(range == new Vector2Int(5, 7), $"   a new frame after frame 2: loop {range.x}–{range.y} of {frames.GetFrames().Count}"));

        frames.GoToSelectedFrame(5);
        frames.DuplicateFrame();
        range = sequence.LoopRange;
        sb.Append(Check(range == new Vector2Int(5, 8), $"   frame 5 duplicated: loop {range.x}–{range.y} of {frames.GetFrames().Count}"));

        // Delete all: the range is fitted once Update has seen the new count (LoopFitCheck)
        frames.DeleteAllFrames();

        // deleting the only frame is one undo step
        SetFrames(1);
        var steps = (IList)Field(frames, "undoSteps");
        steps.Clear();
        frames.MarkUndoStep();
        frames.DeleteFrame();
        sb.Append(Check(steps.Count == 1, $"the only frame deleted: {steps.Count} undo step(s)"));

        // Append keeps the sequence's tempo
        var tempo = Find<MidiTempoManager>();
        tempo.SetBpm(120);
        var file = Find<MidiTransformService>().FromFramesToMidiFile(new List<Frame> { new Frame(new FrameSnapshot(Groups((1, 9)), FrameEvent.None)) }, 90);
        SetFrames(2);
        Find<MidiFileManager>().ApplyMidiFile(file, true);
        int bpm = (int)Math.Round(Convert.ToDouble(Field(tempo, "bpm")));
        sb.Append(Check(bpm == 120 && frames.GetFrames().Count == 3, $"a 90 BPM file appended at 120 BPM: {bpm} BPM, {frames.GetFrames().Count} frames"));
        tempo.SetBpm(10);
        Find<ClockEngine>().SetBpm(10);
        return sb.ToString();
    }

    public static string LoopFitCheck()
    {
        Vector2Int range = Find<FrameSequenceManager>().LoopRange;
        int count = Find<FrameManager>().GetFrames().Count;
        return Check(range == Vector2Int.zero || range.y <= count, $"after Delete all (loop 5–8 before): loop {range.x}–{range.y} of {count}, the box says \"{Text("LoopRange")}\"");
    }

    // --- the UI: tooltips, the lead button, Clock from, the log, Sound's spacing ---

    static string Tip(VisualElement element) => element == null ? "(missing)" : (string)Call(UiRoot.Instance, "TooltipText", element) ?? "(none)";

    // sets things up for UiCheck, which runs after Unity has drawn a frame or two (styles and the status line)
    public static string UiStart()
    {
        // Play with no Out: disabled
        Find<MidiOutputScheduler>().ClearOutputDevice();
        // incoming MIDI shown on the status line
        Call(Find<MidiMonitor>(), "OnMessageReceived", MidiMessageData.FromEvent(new NoteOnEvent((Melanchall.DryWetMidi.Common.SevenBitNumber)64, (Melanchall.DryWetMidi.Common.SevenBitNumber)100), Stopwatch.GetTimestamp()));
        // Sound › Tracks shown (the section shown before is put back by UiCheck: it's saved)
        AppDomain.CurrentDomain.SetData(StateKey, PlayerPrefs.GetInt("SoundSection", 0));
        Press("TabSound");
        PressSeg("SoundSectionSeg", 2);
        return "started";
    }

    public static string UiCheck()
    {
        var sb = new StringBuilder();

        sb.Append(Check(!Tip(Root.Q("Undo")).Contains("↩") && !Tip(Root.Q("Redo")).Contains("↪"),
            $"tooltips: Undo \"{Tip(Root.Q("Undo"))}\", Redo \"{Tip(Root.Q("Redo"))}\""));
        string latch = Tip(Root.Q("LatchSeg")), loop = Tip(Root.Q("LoopSeg")), random = Tip(Root.Q("TransformTypeSeg")[TypeOption(TransformType.Random)]);
        sb.Append(Check(latch.Contains("Latch") && loop.Contains("Loop") && random.Contains("Random"),
            $"   switches: Latch \"{latch}\", Loop \"{loop}\", the Random option \"{random}\""));

        var play = Root.Q("PlayPause");
        var hold = Root.Q("Hold");
        sb.Append(Check(play.enabledSelf && !hold.enabledSelf, $"with no Out: Play enabled {play.enabledSelf}, Hold enabled {hold.enabledSelf}"));

        var fields = Root.Query("ClockFromField").ToList();
        bool isReceive = Find<ClockEngine>().Mode == ClockMode.Receive;
        sb.Append(Check(fields.Count == 2 && fields.All(f => f.enabledSelf == isReceive),
            $"Clock from (Play and Setup) outside Receive: {fields.Count} found, enabled [{string.Join(" ", fields.Select(f => f.enabledSelf))}]"));

        // other lines are logged meanwhile (the page's hint, Out cleared), so look for the message itself
        int kept = LogMan.History.Count(e => e.Text.Contains("Note On E4"));
        sb.Append(Check(Text("Message") == "In: Note On E4, velocity 100, channel 1" && kept == 0,
            $"incoming MIDI on the status line (\"{Text("Message")}\"): {kept} copies in Setup › Log"));

        VisualElement tracksPage = Root.Q("SoundTracks");
        var sections = tracksPage.Children().Where(c => c.ClassListContains("section")).ToList();
        if (sections.Count >= 2)
        {
            float gap = sections[1].worldBound.yMin - sections[0].worldBound.yMax;
            sb.Append(Check(Mathf.Abs(gap - 12f) < 0.5f, $"Sound › Tracks: Tracks and Hold {gap} px apart"));
        }
        else sb.Append(Check(false, $"Sound › Tracks: {sections.Count} sections"));

        Find<MidiOutputScheduler>().SetOutputDevice(Device);
        PressSeg("SoundSectionSeg", (int)AppDomain.CurrentDomain.GetData(StateKey));
        Press("TabCompose");
        return sb.ToString();
    }

    public static string Cleanup()
    {
        Find<TransformEventController>().OnReset();
        Find<FrameSequenceManager>().ClearLoopRange();
        Find<HoldNoteManager>().SetHold(false);
        Find<MidiTempoManager>().SetBpm(120);
        Find<MidiOutputScheduler>().ClearOutputDevice();
        return "cleaned";
    }
}
