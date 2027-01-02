using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using Melanchall.DryWetMidi.Common;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Input;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Midi.Transforms;
using TemperaMental.Recording;
using TemperaMental.Transforms;
using TemperaMental.UI.Pages;
using TemperaMental.UI.Recording;
using TemperaMental.UI.Setup;
using TemperaMental.UI.Sound;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// Play-mode tests for the third round: sound changes per frame (editing, what's sent while stopped and playing,
// files), more Sound parameters, Hold note and velocity, Arm, takes, the Setup page's Log and Keys, and the sheet
// sections. A fake output device records what the app sends. Run Setup first and Cleanup last.
public static class ThirdRoundHarness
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

    const BindingFlags Any = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

    static ConcurrentQueue<MidiMessageData> Captured => (ConcurrentQueue<MidiMessageData>)AppDomain.CurrentDomain.GetData("tm_tr_cap");

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>(FindObjectsInactive.Include);

    static VisualElement UiRootElement => TemperaMental.UI.Toolkit.UiRoot.Instance.Root;

    static string UiText(string name) => UiRootElement.Q(name) is TextElement t ? t.text : "?";

    static object Get(object target, string field) => target.GetType().GetField(field, Any).GetValue(target);

    static void Call(object target, string method) => target.GetType().GetMethod(method, Any).Invoke(target, null);

    static string Check(bool pass, string what) => (pass ? "PASS " : "FAIL ") + what + "\n";

    public static string Setup()
    {
        var captured = new ConcurrentQueue<MidiMessageData>();
        AppDomain.CurrentDomain.SetData("tm_tr_cap", captured);

        // what the harness changes and Cleanup puts back
        AppDomain.CurrentDomain.SetData("tm_tr_prefs", new[]
        {
            PlayerPrefs.GetInt("HoldNote", -1), PlayerPrefs.GetInt("HoldVelocity", -1),
            PlayerPrefs.GetInt("SoundSection", -1), PlayerPrefs.GetInt("SetupSection", -1), PlayerPrefs.GetInt("AppPage", -1)
        });
        AppDomain.CurrentDomain.SetData("tm_tr_keys", PlayerPrefs.HasKey("KeyChords") ? PlayerPrefs.GetString("KeyChords") : null);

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
        {
            list.Add(m.Kind switch
            {
                MidiMessageKind.ControlChange => $"CC{m.Data1}={m.Data2}",
                MidiMessageKind.NoteOn => $"On ch{m.Channel + 1} {m.Data1} v{m.Data2}",
                MidiMessageKind.NoteOff => $"Off ch{m.Channel + 1} {m.Data1}",
                _ => m.Kind.ToString()
            });
        }
        return list;
    }

    // only the CCs of one parameter
    static string Sent(int controlNumber) => string.Join(" ", Drain().Where(s => s.StartsWith($"CC{controlNumber}=")).Select(s => s.Substring(s.IndexOf('=') + 1)));

    static ulong[] Groups(params (int emitter, int cell)[] cells)
    {
        var g = new ulong[4];
        foreach (var (e, c) in cells) g[e] |= 1UL << c;
        return g;
    }

    static void NumberedFrames(int count)
    {
        var list = new List<Frame>();
        for (int i = 1; i <= count; i++) list.Add(new Frame(new FrameSnapshot(Groups((0, i)), FrameEvent.None)));
        Find<FrameManager>().SetFrames(list);
    }

    static string Controls(FrameSnapshot frame) => string.Join(" ", frame.Events.Where(e => e.IsControl).Select(e => $"cc{e.ControlNumber}={e.Value}"));

    static string Sequence()
    {
        var frames = Find<FrameManager>();
        return string.Join(" | ", frames.PublishedSequence.Select((f, i) =>
        {
            var cells = new List<string>();
            for (int c = 0; c < 4; c++)
                for (int n = 0; n < 64; n++)
                    if ((f.StartGroups[c] & (1UL << n)) != 0) cells.Add($"{c}@{n}");
            return $"{i + 1}:[{string.Join(" ", cells)}]{{{string.Join(", ", f.Events.Select(e => e.ToString()))}}}";
        }));
    }

    // what the sheet shows for a parameter: (value, kind)
    static (int value, SoundParameterManager.ValueKind kind) Shown(int index)
    {
        var parameters = Find<SoundParameterManager>();
        return (((int[])Get(parameters, "shownValues"))[index], (SoundParameterManager.ValueKind)((int[])Get(parameters, "shownKinds"))[index]);
    }

    // a harness call holds the main thread, so Update has to be called for sends that wait for it
    static void SoundUpdate()
    {
        Call(Find<SoundParameterManager>(), "Update");
        Thread.Sleep(40);
    }

    static void GoTo(int frame)
    {
        Find<FrameManager>().GoToSelectedFrame(frame);
        SoundUpdate();
    }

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
        Thread.Sleep(30);
        return played;
    }

    static void SetLoop(bool on)
    {
        var sequencer = Find<FrameSequenceManager>();
        if ((bool)Get(sequencer, "isLooped") != on) sequencer.ToggleLooping();
    }

    // --- the parameter list ---

    public static string Parameters()
    {
        var sb = new StringBuilder();
        var all = SoundParameterManager.Parameters;

        sb.Append(Check(all.Length == 101, "101 parameters: " + all.Length));
        var numbers = all.Select(p => p.ControlNumber).ToList();
        sb.Append(Check(numbers.Distinct().Count() == numbers.Count, "every CC once"));
        sb.Append(Check(!numbers.Any(n => n == 10 || n == 11 || n == 12 || n > 119), "none of the emitter CCs 10-12, none past 119"));
        sb.Append(Check(all[0].Name == "Blue volume" && all[0].ControlNumber == 40 && all[63].Name == "Green FX send" && all[63].ControlNumber == 109,
            "emitters row by row: " + all[0].Name + " " + all[63].Name));
        sb.Append(Check(all[SoundParameterManager.IndexOf(65)].Name == "Red octave" && all[SoundParameterManager.IndexOf(102)].Name == "Green octave",
            "Red and Green skip CCs as the manual does"));
        sb.Append(Check(all[SoundParameterManager.TrackVolumeIndex(7)].ControlNumber == 39 && all[SoundParameterManager.ModulatorIndex(9)].ControlNumber == 119,
            "track 8 volume CC 39, modulator 10 CC 119"));
        sb.Append(Check(all.Count(p => p.IsSwitch) == 1 && all[SoundParameterManager.IndexOf(64)].IsSwitch, "the damper is the one switch"));

        // the sheet has a control for each
        var ui = Find<SoundParameterUIManager>();
        var sliders = (SliderInt[])Get(ui, "sliders");
        var switches = (UnityEngine.UIElements.VisualElement[])Get(ui, "switches");  // the Damper is an Off / On switch
        var values = (Label[])Get(ui, "values");
        int missing = Enumerable.Range(0, all.Length).Count(i => (sliders.Length <= i || sliders[i] == null) && (switches.Length <= i || switches[i] == null));
        sb.Append(Check(sliders.Length == 101 && values.Length == 101 && missing == 0, $"sheet: {sliders.Length} sliders, {values.Length} values, {missing} missing"));

        // the damper switches 0 / 127
        var parameters = Find<SoundParameterManager>();
        parameters.UnsetAll();
        parameters.SetTarget(SoundTarget.Sequence);
        Drain();
        int damper = SoundParameterManager.IndexOf(64);
        parameters.ToggleSwitch(damper);
        SoundUpdate();
        string first = Sent(64);
        parameters.ToggleSwitch(damper);
        SoundUpdate();
        string second = Sent(64);
        string lit = string.Join("/", switches[damper].Children().Where(o => o.ClassListContains("seg-opt--on")).Select(o => ((UnityEngine.UIElements.TextElement)o).text));
        sb.Append(Check(first == "127" && second == "0" && values[damper].text == "Off" && lit == "Off", $"damper on then off: {first}, {second}, shows {values[damper].text}, switch {lit}"));

        // right-click unsets one
        parameters.UnsetValue(damper);
        bool isNoneLit = !switches[damper].Children().Any(o => o.ClassListContains("seg-opt--on"));
        sb.Append(Check(parameters.GetValue(damper) == SoundParameterManager.Unset && values[damper].text == "-" && isNoneLit, "unset by right-click: " + values[damper].text + (isNoneLit ? ", neither option lit" : ", an option still lit")));
        return sb.ToString();
    }

    // --- sound changes per frame ---

    public static string PerFrame()
    {
        var frames = Find<FrameManager>();
        var parameters = Find<SoundParameterManager>();
        var ui = Find<SoundParameterUIManager>();
        var values = (Label[])Get(ui, "values");
        var sb = new StringBuilder();
        int cutoff = SoundParameterManager.IndexOf(24);

        NumberedFrames(4);
        GoTo(1);
        parameters.UnsetAll();
        parameters.SetTarget(SoundTarget.Sequence);
        Drain();

        // the sequence's own value
        parameters.SetValue(cutoff, 50);
        SoundUpdate();
        sb.Append(Check(Sent(24) == "50", "sequence value sent"));

        // Per frame: frame 2 opens it
        parameters.SetTarget(SoundTarget.Frame);
        GoTo(2);
        frames.MarkUndoStep();
        parameters.SetValue(cutoff, 90);
        SoundUpdate();
        sb.Append(Check(Controls(frames.PublishedSequence[1]) == "cc24=90", "frame 2 keeps it: " + Controls(frames.PublishedSequence[1])));
        sb.Append(Check(Sent(24) == "90", "and it's heard"));
        sb.Append(Check(Shown(cutoff) == (90, SoundParameterManager.ValueKind.ThisFrame) && values[cutoff].ClassListContains("sound-value--this"),
            "shown as this frame's, highlighted: " + Shown(cutoff) + " " + values[cutoff].text));
        sb.Append(Check(parameters.GetValue(cutoff) == 50, "the sequence's own value is untouched"));

        GoTo(3);
        sb.Append(Check(Shown(cutoff) == (90, SoundParameterManager.ValueKind.EarlierFrame) && Sent(24) == "", "frame 3: from frame 2, nothing to send: " + Shown(cutoff)));
        GoTo(1);
        sb.Append(Check(Shown(cutoff) == (50, SoundParameterManager.ValueKind.Sequence) && Sent(24) == "50", "frame 1: back to the sequence's 50: " + Shown(cutoff)));
        GoTo(2);
        sb.Append(Check(Sent(24) == "90", "frame 2 again: 90"));

        // Per frame off shows the sequence's values
        parameters.SetTarget(SoundTarget.Sequence);
        sb.Append(Check(Shown(cutoff) == (50, SoundParameterManager.ValueKind.Sequence), "Per frame off shows the sequence's own: " + Shown(cutoff)));
        parameters.SetTarget(SoundTarget.Frame);

        // undo takes the change out, and the sequence's value comes back
        frames.Undo();
        SoundUpdate();
        sb.Append(Check(Controls(frames.PublishedSequence[1]) == "" && Sent(24) == "50", "undo: frame 2 has none, 50 sent back"));
        frames.Redo();
        SoundUpdate();
        sb.Append(Check(Controls(frames.PublishedSequence[1]) == "cc24=90" && Sent(24) == "90", "redo: back"));

        // right-click and Unset frame
        parameters.UnsetValue(cutoff);
        SoundUpdate();
        sb.Append(Check(Controls(frames.PublishedSequence[1]) == "" && Sent(24) == "50", "right-click with Per frame on unsets this frame's"));
        parameters.SetValue(cutoff, 90);
        parameters.SetValue(SoundParameterManager.IndexOf(25), 10);
        parameters.UnsetAllOrFrame();
        SoundUpdate();
        sb.Append(Check(Controls(frames.PublishedSequence[1]) == "", "Unset frame takes them all out"));
        parameters.SetValue(cutoff, 90);
        SoundUpdate();
        Drain();

        // Send all sends what's in effect here
        parameters.SendAll();
        Thread.Sleep(40);
        sb.Append(Check(Sent(24) == "90", "Send all at frame 2 sends frame 2's value"));

        // playback: frames 1-4 looping at 600 BPM; 50 on frame 1, 90 from frame 2
        SetLoop(true);
        GoTo(1);
        Drain();
        var played = PlayAndWatch(1, 850);
        string sent = Sent(24);
        // frame 1 already has 50, so the first sent is frame 2's 90
        sb.Append(Check(string.Join(" ", played).StartsWith("1 2 3 4 1 2 3 4") && sent.StartsWith("90 50 90"),
            "played " + string.Join(" ", played) + ", cutoff sent " + sent));

        // starting on the frame that changes it: no jump to the old value first
        GoTo(2);
        Drain();
        played = PlayAndWatch(2, 250);
        sent = Sent(24);
        sb.Append(Check(!sent.StartsWith("50"), "play from frame 2: no 50 before its 90: '" + sent + "'"));
        SetLoop(false);

        // while playing, a slider move is live only (Per frame or not), and changes no frame
        parameters.ActionOnPlaybackStateChanged(PlaybackState.Playing);
        parameters.SetValue(cutoff, 120);
        SoundUpdate();
        sb.Append(Check(Sent(24) == "120" && Controls(frames.PublishedSequence[1]) == "cc24=90", "while playing: sent live, frame 2 unchanged"));
        parameters.ActionOnPlaybackStateChanged(PlaybackState.Stopped);
        SoundUpdate();
        sb.Append(Check(Sent(24) == "90", "stopping puts frame 2's value back"));

        // what keeps them: Random, recordings, copies
        var events = new[] { FrameEvent.Place(0, 0, 3), FrameEvent.Control(0, 24, 90), FrameEvent.NoteOn(10, 0, 60, 100) };
        var kept = RandomTransformService.KeepNotes(events);
        sb.Append(Check(kept.Length == 2 && kept.Any(e => e.IsControl), "Random keeps sound changes and notes: " + string.Join(", ", kept)));

        frames.SetRecordedFrame(2, new FrameSnapshot(Groups((1, 9)), new[] { FrameEvent.Place(5, 2, 10) }));
        sb.Append(Check(Controls(frames.PublishedSequence[1]) == "cc24=90", "a recording over frame 2 keeps its sound change: " + Sequence()));
        frames.Undo();

        return sb.ToString();
    }

    public static string Files()
    {
        var frames = Find<FrameManager>();
        var parameters = Find<SoundParameterManager>();
        var service = Find<MidiTransformService>();
        var sb = new StringBuilder();

        // frame 1 changes resonance on its first tick, frame 2 cutoff (from PerFrame), sequence cutoff 50
        GoTo(1);
        parameters.SetTarget(SoundTarget.Frame);
        parameters.SetValue(SoundParameterManager.IndexOf(25), 10);

        MidiFile file = service.FromFramesToMidiFile(frames.GetFrames(), 120, -1, default, parameters.GetSetParameters());
        var own = MidiUtils.GetParametersFromMidiFile(file, 10, 11, 12, ConfigRegistry.Midi.FrameStartPrefix);
        var back = service.FromMidiFileToFrames(file);

        sb.Append(Check(own.Count == 1 && own[0] == new Vector2Int(24, 50), "the file's own values: only the sequence's cutoff 50: " + string.Join(" ", own)));
        sb.Append(Check(back.Count == frames.GetFrames().Count, "frames: " + back.Count));
        sb.Append(Check(Controls(back[0].GetSnapshot()) == "cc25=10" && Controls(back[1].GetSnapshot()) == "cc24=90",
            "each frame's change comes back: " + Controls(back[0].GetSnapshot()) + " / " + Controls(back[1].GetSnapshot())));

        parameters.SetTarget(SoundTarget.Sequence);
        return sb.ToString();
    }

    // --- Hold note and velocity ---

    public static string Hold()
    {
        var hold = Find<HoldNoteManager>();
        var ui = Find<SoundUIManager>();
        var sb = new StringBuilder();
        int channel = PlayerPrefs.GetInt("MidiChannel", 1);

        hold.SetNote(60);
        hold.SetVelocity(100);
        hold.SetHold(true);
        Thread.Sleep(30);
        Drain();

        hold.StepNote(1);
        Thread.Sleep(30);
        string sent = string.Join(", ", Drain());
        sb.Append(Check(sent == $"Off ch{channel} 60, On ch{channel} 61 v100", "note up while holding moves the note: " + sent));
        sb.Append(Check(PlayerPrefs.GetInt("HoldNote") == 61 && UiText("HoldNoteValue") == "C#4",
            "remembered, shown as C#4: " + UiText("HoldNoteValue")));

        hold.StepVelocity(-1);
        Thread.Sleep(30);
        sent = string.Join(", ", Drain());
        sb.Append(Check(sent == $"Off ch{channel} 61, On ch{channel} 61 v99", "velocity down plays it again at 99: " + sent));

        hold.SetHold(false);
        Thread.Sleep(30);
        sent = string.Join(", ", Drain());
        sb.Append(Check(sent == $"Off ch{channel} 61", "Hold off releases it: " + sent));

        hold.SetNote(127);
        hold.StepNote(1);
        hold.SetVelocity(1);
        hold.StepVelocity(-1);
        Thread.Sleep(30);
        sb.Append(Check(hold.Note == 127 && hold.Velocity == 1 && Drain().Count == 0, "limits 127 and 1, nothing sent while not holding"));

        hold.SetNote(60);
        hold.SetVelocity(100);
        return sb.ToString();
    }

    // --- Arm ---

    public static string Arm()
    {
        var arm = Find<TrackArmManager>();
        var decoder = Find<TemperaControlDecoder>();
        var ui = Find<SoundUIManager>();
        var sb = new StringBuilder();
        int control = PlayerPrefs.GetInt("TemperaControlChannel", 16);

        Drain();
        arm.ToggleArm(2);
        Thread.Sleep(30);
        string sent = string.Join(", ", Drain());
        sb.Append(Check(sent == $"On ch{control} 102 v127, Off ch{control} 102", "Arm track 3 sends note 102 on the Control channel: " + sent));
        sb.Append(Check(arm.IsArmed(2) && UiRootElement.Q("Arm3").ClassListContains("arm--on"), "lit"));

        // the Tempera's echo straight after is ignored
        decoder.Decode(MidiMessageData.FromEvent(new NoteOnEvent((SevenBitNumber)102, (SevenBitNumber)127) { Channel = (FourBitNumber)(control - 1) }, Stopwatch.GetTimestamp()));
        sb.Append(Check(arm.IsArmed(2), "its echo is ignored"));

        // later, the Tempera disarms it
        Thread.Sleep(350);
        decoder.Decode(MidiMessageData.FromEvent(new NoteOnEvent((SevenBitNumber)102, (SevenBitNumber)127) { Channel = (FourBitNumber)(control - 1) }, Stopwatch.GetTimestamp()));
        sb.Append(Check(!arm.IsArmed(2) && !UiRootElement.Q("Arm3").ClassListContains("arm--on"), "an arm note from the Tempera switches it"));

        // arming track 8 on the Tempera lights it here
        decoder.Decode(MidiMessageData.FromEvent(new NoteOnEvent((SevenBitNumber)107, (SevenBitNumber)127) { Channel = (FourBitNumber)(control - 1) }, Stopwatch.GetTimestamp()));
        sb.Append(Check(arm.IsArmed(7), "track 8 armed on the Tempera"));
        decoder.Decode(MidiMessageData.FromEvent(new NoteOnEvent((SevenBitNumber)107, (SevenBitNumber)127) { Channel = (FourBitNumber)(control - 1) }, Stopwatch.GetTimestamp()));
        sb.Append(Check(!arm.IsArmed(7), "and disarmed"));
        Drain();
        return sb.ToString();
    }

    // --- takes ---

    public static string Takes()
    {
        var frames = Find<FrameManager>();
        var takes = Find<TakeManager>();
        var takeUi = Find<TakeUIManager>();
        var sb = new StringBuilder();

        // start from no takes
        ((System.Collections.IList)Get(takes, "takes")).Clear();
        takes.GetType().GetField("before", Any).SetValue(takes, null);
        takes.GetType().GetField("dropped", Any).SetValue(takes, 0);
        takes.GetType().GetField("shown", Any).SetValue(takes, -1);

        NumberedFrames(2);
        string before = Sequence();

        // take 1 replaces frame 1
        takes.ActionOnRecordStateChanged(RecordState.Armed);
        takes.ActionOnRecordStateChanged(RecordState.Recording);
        frames.SetRecordedFrame(1, new FrameSnapshot(Groups((1, 20)), FrameEvent.None));
        takes.ActionOnRecordStateChanged(RecordState.Idle);
        takes.ActionOnTakeFinished("Replace, 1 frame, 1 event");
        string first = Sequence();

        // take 2 changes frame 2
        frames.MarkUndoStep();
        takes.ActionOnRecordStateChanged(RecordState.Recording);
        frames.SetRecordedFrame(2, new FrameSnapshot(Groups((2, 30)), FrameEvent.None));
        takes.ActionOnRecordStateChanged(RecordState.Idle);
        takes.ActionOnTakeFinished("Replace, 1 frame, 1 event");
        string second = Sequence();

        // the lit row of the Record page's take list, as "shown/count description"
        string Shown()
        {
            var row = UiRootElement.Q("TakeList").Query(className: "take--shown").First();
            if (row == null) return "none";
            string number = row.Q<Label>(className: "take-number").text;
            return number + "/" + takes.Count + " " + row.Q<Label>(className: "take-detail").text;
        }

        sb.Append(Check(takes.Count == 2 && Shown() == "2/2 Replace, 1 frame, 1 event", "two takes, showing the second: " + Shown()));

        frames.GoToSelectedFrame(2);
        takes.Step(-1);
        sb.Append(Check(Sequence() == first && Shown() == "1/2 Replace, 1 frame, 1 event" && frames.GetCurrentFrameNumber() == 2,
            "earlier: take 1, still on frame 2: " + Shown()));
        takes.Step(-1);
        sb.Append(Check(Sequence() == before && Shown().StartsWith("0/2 Before"), "earlier again: before the first take: " + Shown()));
        takes.Step(-1);
        sb.Append(Check(Sequence() == before, "and no further"));
        takes.Step(1);
        takes.Step(1);
        sb.Append(Check(Sequence() == second, "later twice: take 2"));

        frames.Undo();
        sb.Append(Check(Sequence() == first, "a step is one undo step: undo goes back to take 1"));
        frames.Redo();

        // not while recording
        frames.SetTemperaRecordState(RecordState.Recording);
        takes.ActionOnRecordStateChanged(RecordState.Recording);
        takes.Step(-1);
        sb.Append(Check(Sequence() == second, "refused while recording"));
        frames.SetTemperaRecordState(RecordState.Idle);
        takes.ActionOnRecordStateChanged(RecordState.Idle);

        // a third take starts from what's showing (take 1) and goes on the end
        takes.ShowTake(1);
        takes.ActionOnRecordStateChanged(RecordState.Recording);
        frames.SetRecordedFrame(1, new FrameSnapshot(Groups((3, 40)), FrameEvent.None));
        takes.ActionOnRecordStateChanged(RecordState.Idle);
        takes.ActionOnTakeFinished("Overdub, 4 events");
        sb.Append(Check(takes.Count == 3 && Shown() == "3/3 Overdub, 4 events" && Sequence().Contains("3@40"), "a new take goes on the end: " + Shown()));
        return sb.ToString();
    }

    // --- the Setup page ---

    public static string Log()
    {
        var logUi = Find<LogListUIManager>();
        // the Log section's rows, each "time text" (the text's class says warning or error)
        string LogText() => string.Join("\n", UiRootElement.Q("LogList").Query(className: "log-entry").ToList()
            .Select(r => r.Q<Label>(className: "log-text")).Select(t => (t.ClassListContains("log-text--warning") ? "[warning] " : "") + t.text))
            + string.Join("", UiRootElement.Q("LogList").Query<Label>(className: "log-time").ToList().Where(l => l.text == "Nothing yet").Select(l => l.text));
        var sb = new StringBuilder();

        LogMan.ClearHistory();
        LogMan.Log("alpha <none>");
        LogMan.LogWarning("beta");
        LogMan.LogError("gamma");
        // an error pauses the Editor when the Console's Error Pause is on, which would stop Update (and keys)
        UnityEditor.EditorApplication.isPaused = false;
        LogMan.LogTemp("delta");
        var history = LogMan.History;
        sb.Append(Check(history.Count == 4 && history[1].Level == LogMan.Level.Warning && history[2].Level == LogMan.Level.Error && history[3].Text == "delta",
            "info, warning, error and temporary messages kept in order"));

        for (int i = 0; i < 120; i++) LogMan.Log("line " + i);
        sb.Append(Check(LogMan.History.Count == 100 && LogMan.History[99].Text == "line 119", "the last 100: " + LogMan.History.Count));

        // shown on the Setup page's Log section
        Find<PageUIManager>().OnClickPage((int)AppPage.Setup);
        var sections = SetupSections();
        sections.OnClickSection(2);
        Call(logUi, "LateUpdate");
        sb.Append(Check(LogText().Contains("line 119") && LogText().Split('\n').Length == 100, "drawn, 100 lines"));

        LogMan.ClearHistory();
        LogMan.Log("alpha <none>");
        LogMan.LogWarning("beta");
        Call(logUi, "LateUpdate");
        sb.Append(Check(LogText().Contains("alpha <none>") && LogText().Contains("[warning] beta"),
            "text kept as it is, warnings amber"));

        // Copy all, keeping whatever was on the clipboard
        string clipboard = GUIUtility.systemCopyBuffer;
        logUi.OnClickCopyAll();
        string copied = GUIUtility.systemCopyBuffer;
        GUIUtility.systemCopyBuffer = clipboard;
        sb.Append(Check(copied.Contains("alpha <none>") && copied.Contains("beta") && !copied.Contains("<color"), "copied as plain text"));

        logUi.OnClickClear();
        Call(logUi, "LateUpdate");
        sb.Append(Check(LogMan.History.Count == 0 && LogText().Contains("Nothing yet"), "cleared"));
        return sb.ToString();
    }

    static SheetSectionsUIManager SoundSections() => Object.FindObjectsByType<SheetSectionsUIManager>(FindObjectsInactive.Include).First(s => s.name.StartsWith("Sound"));

    static SheetSectionsUIManager SetupSections() => Object.FindObjectsByType<SheetSectionsUIManager>(FindObjectsInactive.Include).First(s => s.name.StartsWith("Setup"));

    // presses keys through the input system, holding each down in order then letting go of them all
    static void PressKeys(string keys)
    {
        var keyboard = UnityEngine.InputSystem.Keyboard.current;
        var list = keys.Split('+').Select(k => (UnityEngine.InputSystem.Key)Enum.Parse(typeof(UnityEngine.InputSystem.Key), k)).ToArray();
        for (int i = 1; i <= list.Length; i++)
        {
            UnityEngine.InputSystem.InputSystem.QueueStateEvent(keyboard, new UnityEngine.InputSystem.LowLevel.KeyboardState(list.Take(i).ToArray()));
            UnityEngine.InputSystem.InputSystem.Update();
        }
        UnityEngine.InputSystem.InputSystem.QueueStateEvent(keyboard, new UnityEngine.InputSystem.LowLevel.KeyboardState());
        UnityEngine.InputSystem.InputSystem.Update();
    }

    public static string Keys()
    {
        var list = Find<KeyListUIManager>();
        var keybinds = KeybindManager.Instance;
        var sb = new StringBuilder();
        bool isMac = ChordInteraction.IsMac;
        string primaryKey = isMac ? "LeftMeta" : "LeftCtrl";
        string primary = isMac ? "Cmd" : "Ctrl";

        var rows = ((System.Collections.IList)Get(list, "rows")).Cast<object>().ToList();
        sb.Append(Check(rows.Count == 62, "62 keys listed: " + rows.Count));

        object RowOf(string name) => rows.First(r => (string)Get(r, "DisplayName") == name);
        Button KeyButton(string name) => (Button)Get(RowOf(name), "Key");
        string KeyOf(string name) => KeyButton(name).text;
        bool IsAmber(string name) => KeyButton(name).ClassListContains("key--changed");
        bool HasReset(string name) => ((Button)Get(RowOf(name), "Reset")).resolvedStyle.visibility == Visibility.Visible;
        bool IsClashShown(string name) => ((VisualElement)Get(RowOf(name), "Clash")).ClassListContains("key-clash--shown");
        void Click(string name) => list.GetType().GetMethod("OnRowClicked", Any).Invoke(list, new[] { RowOf(name) });
        // a key while waiting: heard on the input update, handled on the manager's next Update
        void Type(string keys)
        {
            PressKeys(keys);
            Call(keybinds, "Update");
        }

        keybinds.ResetAllToDefaults();
        sb.Append(Check(KeyOf("Play / pause") == "Space" && KeyOf("Undo") == primary + "+Z" && KeyOf("Redo") == primary + "+Shift+Z" &&
                        KeyOf("Delete") == "Backspace" && KeyOf("Earlier take") == "-" && KeyOf("Blue") == "1",
            $"keys shown: {KeyOf("Play / pause")}, {KeyOf("Undo")}, {KeyOf("Redo")}, {KeyOf("Delete")}, {KeyOf("Earlier take")}, {KeyOf("Later take")}"));

        // click a key: it waits, and nothing else fires
        Click("Tap");
        sb.Append(Check(KeyOf("Tap") == "Press a key…" && KeyButton("Tap").ClassListContains("key--waiting") && keybinds.IsRebinding,
            "waiting: " + KeyOf("Tap")));
        // a digit past the colours' is no key's default
        Type("Digit9");
        var tap = keybinds.Asset.FindAction("Playback/Tap");
        sb.Append(Check(KeyOf("Tap") == "9" && IsAmber("Tap") && HasReset("Tap") && KeybindManager.IsChanged(tap) && !keybinds.IsRebinding,
            "changed: " + KeyOf("Tap") + (HasReset("Tap") ? ", with ↺" : "")));
        sb.Append(Check(PlayerPrefs.GetString("KeyChords").Contains("Playback/Tap"), "saved: " + PlayerPrefs.GetString("KeyChords")));

        // Escape cancels
        Click("Tap");
        Type("Escape");
        sb.Append(Check(KeyOf("Tap") == "9" && !keybinds.IsRebinding, "Escape cancels: " + KeyOf("Tap")));

        // a key another action has: the clash line, then Swap
        Click("Tap");
        Type("N");
        var clashText = (Label)Get(RowOf("Tap"), "ClashText");
        sb.Append(Check(IsClashShown("Tap") && KeyOf("Tap") == "N" && KeyButton("Tap").ClassListContains("key--clash") && clashText.text == "N is Loop's key",
            "clash: " + clashText.text));
        list.GetType().GetMethod("OnSwapClicked", Any).Invoke(list, new[] { RowOf("Tap") });
        sb.Append(Check(!IsClashShown("Tap") && KeyOf("Tap") == "N" && KeyOf("Loop") == "9" && IsAmber("Loop"), $"swapped: Tap {KeyOf("Tap")}, Loop {KeyOf("Loop")}"));

        // ↺ puts one back (swapping back if another has its key now)
        list.GetType().GetMethod("OnResetClicked", Any).Invoke(list, new[] { RowOf("Loop") });
        sb.Append(Check(KeyOf("Loop") == "N" && KeyOf("Tap") == "9" && !IsAmber("Loop"), $"↺ Loop: Loop {KeyOf("Loop")}, Tap {KeyOf("Tap")}"));
        list.GetType().GetMethod("OnResetClicked", Any).Invoke(list, new[] { RowOf("Tap") });
        sb.Append(Check(KeyOf("Tap") == "P" && !IsAmber("Tap") && !HasReset("Tap"), "↺ Tap: " + KeyOf("Tap")));

        // a key with modifiers, and a name shared by several rows
        Click("Tap");
        Type("LeftShift+" + (isMac ? "LeftAlt" : "LeftAlt") + "+K");
        string option = isMac ? "Option" : "Alt";
        sb.Append(Check(KeyOf("Tap") == "Shift+" + option + "+K", "with modifiers: " + KeyOf("Tap")));
        Click("Tap");
        Type("LeftShift+Digit1");
        sb.Append(Check(clashText.text == "Shift+1 is Transform Blue's key", "a shared name: " + clashText.text));
        list.GetType().GetMethod("ClearClash", Any).Invoke(list, null);

        // reserved keys are refused
        Click("Tap");
        Type(isMac ? "LeftMeta+Q" : "LeftAlt+F4");
        sb.Append(Check(KeyOf("Tap") == "Shift+" + option + "+K" && !IsClashShown("Tap"), "reserved refused: " + KeyOf("Tap")));

        // keys need exactly their modifiers: Undo not inside Redo, Next (C) not inside Copy
        keybinds.ResetAllToDefaults();
        var counts = new Dictionary<string, int>();
        var watched = new[] { "Edit/Undo", "Edit/Redo", "Select/Next", "Create/Copy" };
        var handlers = new List<(UnityEngine.InputSystem.InputAction, Action<UnityEngine.InputSystem.InputAction.CallbackContext>)>();
        foreach (string path in watched)
        {
            counts[path] = 0;
            var action = keybinds.Asset.FindAction(path);
            Action<UnityEngine.InputSystem.InputAction.CallbackContext> handler = _ => counts[path]++;
            action.performed += handler;
            handlers.Add((action, handler));
        }
        PressKeys(primaryKey + "+Z");
        PressKeys(primaryKey + "+LeftShift+Z");
        PressKeys(primaryKey + "+C");
        PressKeys("C");
        foreach (var (action, handler) in handlers) action.performed -= handler;
        sb.Append(Check(counts["Edit/Undo"] == 1 && counts["Edit/Redo"] == 1 && counts["Create/Copy"] == 1 && counts["Select/Next"] == 1,
            $"exact modifiers: undo {counts["Edit/Undo"]}, redo {counts["Edit/Redo"]}, copy {counts["Create/Copy"]}, next {counts["Select/Next"]}"));

        // put the saved keys back as they were
        string saved = (string)AppDomain.CurrentDomain.GetData("tm_tr_keys");
        if (saved == null) PlayerPrefs.DeleteKey("KeyChords");
        else PlayerPrefs.SetString("KeyChords", saved);
        PlayerPrefs.Save();
        return sb.ToString();
    }

    public static string Sections()
    {
        var pages = Find<PageUIManager>();
        var sound = SoundSections();
        var setup = SetupSections();
        var sb = new StringBuilder();

        pages.OnClickPage((int)AppPage.Sound);
        sound.OnClickSection(0);
        pages.OnClickPage((int)AppPage.Sound);
        sb.Append(Check(sound.Section == 1, "Sound tab again: Effects"));
        pages.OnClickPage((int)AppPage.Sound);
        pages.OnClickPage((int)AppPage.Sound);
        sb.Append(Check(sound.Section == 0, "and round to Emitters"));
        sb.Append(Check(setup.Section == SetupSections().Section, "the Setup sections don't move with Sound's"));

        var shown = ((string[])Get(sound, "sectionNames")).Select(n => UiRootElement.Q(n).ClassListContains("sound-section--shown") ? "on" : "off");
        sb.Append(Check(string.Join(" ", shown) == "on off off", "only Emitters shown: " + string.Join(" ", shown)));

        pages.OnClickPage((int)AppPage.Setup);
        setup.OnClickSection(0);
        pages.OnClickPage((int)AppPage.Setup);
        sb.Append(Check(setup.Section == 1, "Setup tab again: Keys"));
        setup.OnClickSection(0);
        return sb.ToString();
    }

    // a state worth a screenshot: sound changes in frame 3 (Per frame on, Emitters), track 3 armed, two takes, a log
    public static string Demo()
    {
        var frames = Find<FrameManager>();
        var parameters = Find<SoundParameterManager>();
        var takes = Find<TakeManager>();

        NumberedFrames(8);
        GoTo(1);
        parameters.SetTarget(SoundTarget.Sequence);
        parameters.UnsetAll();
        parameters.SetValue(SoundParameterManager.IndexOf(40), 110);
        parameters.SetValue(SoundParameterManager.IndexOf(56), 96);
        parameters.SetValue(SoundParameterManager.IndexOf(76), 100);
        parameters.SetValue(SoundParameterManager.IndexOf(51), 30);
        parameters.SetValue(SoundParameterManager.IndexOf(55), 40);
        parameters.SetValue(SoundParameterManager.IndexOf(59), 70);
        parameters.SetValue(SoundParameterManager.IndexOf(24), 88);
        parameters.SetValue(SoundParameterManager.IndexOf(19), 40);
        parameters.SetValue(SoundParameterManager.IndexOf(26), 30);
        parameters.SetValue(SoundParameterManager.IndexOf(27), 20);
        parameters.SetValue(SoundParameterManager.IndexOf(29), 25);
        parameters.SetValue(SoundParameterManager.TrackVolumeIndex(0), 100);
        parameters.SetValue(SoundParameterManager.TrackVolumeIndex(1), 100);
        parameters.SetValue(SoundParameterManager.TrackVolumeIndex(2), 90);
        parameters.SetValue(SoundParameterManager.ModulatorIndex(0), 64);
        parameters.SetValue(SoundParameterManager.ModulatorIndex(1), 30);

        parameters.SetTarget(SoundTarget.Frame);
        GoTo(2);
        parameters.SetValue(SoundParameterManager.IndexOf(60), 40);
        GoTo(3);
        parameters.SetValue(SoundParameterManager.IndexOf(40), 90);
        parameters.SetValue(SoundParameterManager.IndexOf(84), 76);

        var arm = Find<TrackArmManager>();
        if (!arm.IsArmed(2)) arm.ToggleArm(2);

        ((System.Collections.IList)Get(takes, "takes")).Clear();
        takes.GetType().GetField("before", Any).SetValue(takes, null);
        takes.GetType().GetField("dropped", Any).SetValue(takes, 0);
        takes.ActionOnRecordStateChanged(RecordState.Recording);
        takes.ActionOnRecordStateChanged(RecordState.Idle);
        takes.ActionOnTakeFinished("Replace, 8 frames, 14 events");
        takes.ActionOnRecordStateChanged(RecordState.Recording);
        takes.ActionOnRecordStateChanged(RecordState.Idle);
        takes.ActionOnTakeFinished("Overdub, 12 events");
        takes.ActionOnRecordStateChanged(RecordState.Recording);
        takes.ActionOnRecordStateChanged(RecordState.Idle);
        takes.ActionOnTakeFinished("Replace, 8 frames, 14 events");
        takes.Step(-1);
        frames.GoToSelectedFrame(3);

        LogMan.ClearHistory();
        LogMan.Log("Out: Tempera");
        LogMan.Log("In: Tempera");
        LogMan.LogTemp("Hold: On (C4)");
        LogMan.LogWarning("No MIDI clock");
        LogMan.Log("Recording armed (Touch, Replace)");
        LogMan.Log("Recording");
        LogMan.Log("Take 1: Replace, 8 frames, 14 events");
        LogMan.Log("Device disconnected: Tempera");
        LogMan.LogError("Failed to open output Tempera: the port is in use by another application");
        UnityEditor.EditorApplication.isPaused = false;
        LogMan.Log("Device connected: Tempera");
        LogMan.Log("Track 3 armed on the Tempera");
        LogMan.LogTemp("Take 2 of 3: Overdub, 12 events");
        return "demo ready";
    }

    public static string Cleanup()
    {
        var sequencer = Find<FrameSequenceManager>();
        sequencer.Stop();
        sequencer.Stop();
        SetLoop(false);

        var parameters = Find<SoundParameterManager>();
        parameters.SetTarget(SoundTarget.Sequence);
        parameters.UnsetAll();
        Find<FrameManager>().SetFrames(new List<Frame> { new Frame() });

        var arm = Find<TrackArmManager>();
        for (int i = 0; i < 8; i++) if (arm.IsArmed(i)) arm.ToggleArm(i);

        var saved = (int[])AppDomain.CurrentDomain.GetData("tm_tr_prefs");
        string[] keys = { "HoldNote", "HoldVelocity", "SoundSection", "SetupSection", "AppPage" };
        for (int i = 0; i < keys.Length; i++)
        {
            if (saved[i] < 0) PlayerPrefs.DeleteKey(keys[i]);
            else PlayerPrefs.SetInt(keys[i], saved[i]);
        }
        PlayerPrefs.Save();

        Find<MidiOutputScheduler>().ClearOutputDevice();
        return "cleaned";
    }
}
