using System;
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
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Recording;
using TemperaMental.Settings;
using TemperaMental.Utils;
using Object = UnityEngine.Object;

// Play-mode tests for recording from the Tempera (phase 6). Notes are fed to the decoder on the main thread at set
// times while the recorder's and sequencer's Update are pumped every few ms (Unity's own loop is held by the call).
// A fake output device records what's sent; external clock is simulated by a background thread. No CoreMIDI ports.
public static class RecordTestHarness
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

    static readonly string[] Colours = { "Blue", "Red", "Yellow", "Green" };

    static ConcurrentQueue<MidiMessageData> Captured => (ConcurrentQueue<MidiMessageData>)AppDomain.CurrentDomain.GetData("tm_rec_cap");

    static double Ms(long t) => t * 1000.0 / Stopwatch.Frequency;

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>();

    static StringBuilder report;
    static long origin;

    public static string Setup()
    {
        var captured = new ConcurrentQueue<MidiMessageData>();
        AppDomain.CurrentDomain.SetData("tm_rec_cap", captured);

        Find<MidiOutputScheduler>().SetOutputDevice(new CapturingDevice(captured));
        Find<ClockEventController>().ActionOnClockRoutingChanged(new ClockRouting(null, ClockDestination.SameAsOut, null, true));
        Find<MidiTempoManager>().SetBpm(120);
        Find<ClockEngine>().SetClockMode(ClockMode.Internal);

        var recorder = Find<MidiRecorder>();

        Thread.Sleep(60);
        Drain();
        return "ready, record state " + recorder.State;
    }

    static void Mark(string text)
    {
        report?.AppendLine($"  {Ms(Stopwatch.GetTimestamp() - origin),8:F1} ms  {text}");
    }

    static void Drain() { while (Captured.TryDequeue(out _)) { } }

    // --- driving ---

    static readonly MethodInfo recorderUpdate = typeof(MidiRecorder).GetMethod("Update", BindingFlags.Instance | BindingFlags.NonPublic);
    static readonly MethodInfo sequencerUpdate = typeof(FrameSequenceManager).GetMethod("Update", BindingFlags.Instance | BindingFlags.NonPublic);
    static readonly MethodInfo clockUpdate = typeof(ClockEngine).GetMethod("Update", BindingFlags.Instance | BindingFlags.NonPublic);

    static readonly MethodInfo keysUpdate = typeof(KeysThruManager).GetMethod("Update", BindingFlags.Instance | BindingFlags.NonPublic);

    static void PumpOnce()
    {
        keysUpdate.Invoke(Find<KeysThruManager>(), null);
        recorderUpdate.Invoke(Find<MidiRecorder>(), null);
        sequencerUpdate.Invoke(Find<FrameSequenceManager>(), null);
        clockUpdate.Invoke(Find<ClockEngine>(), null);
    }

    // waits until this many ms after the scenario began, pumping Update every 5 ms
    static void At(double ms)
    {
        while (Ms(Stopwatch.GetTimestamp() - origin) < ms)
        {
            Thread.Sleep(5);
            PumpOnce();
        }
    }

    static void Note(bool isOn, int note)
    {
        var decoder = Find<TemperaControlDecoder>();
        decoder.Decode(new MidiMessageData(Stopwatch.GetTimestamp(), isOn ? MidiMessageKind.NoteOn : MidiMessageKind.NoteOff, 15, note, isOn ? 100 : 0));
    }

    static void Select(int colour) { Mark("Tempera select " + Colours[colour]); Note(true, 96 + colour); }

    // a note played on the Tempera's Overlay Keyboard (channel 1-16, not the Control channel 16)
    static void Played(bool isOn, int channel, int note, int velocity = 100)
    {
        Mark($"Tempera note {(isOn ? "on" : "off")} ch{channel} {FrameEvent.NoteName(note)}");
        var decoder = Find<TemperaControlDecoder>();
        decoder.Decode(new MidiMessageData(Stopwatch.GetTimestamp(), isOn ? MidiMessageKind.NoteOn : MidiMessageKind.NoteOff,
            (byte)(channel - 1), note, isOn ? velocity : 0));
    }
    static void Place(int cell) { Mark("Tempera place @" + cell); Note(true, EmitterUtils.IndexToControlNote(cell)); }
    static void Remove(int cell) { Mark("Tempera remove @" + cell); Note(false, EmitterUtils.IndexToControlNote(cell)); }

    static ulong[] Groups(params (int emitter, int cell)[] cells)
    {
        var g = new ulong[4];
        foreach (var (e, c) in cells) g[e] |= 1UL << c;
        return g;
    }

    static string Describe(ulong[] groups)
    {
        var cells = new List<string>();
        for (int c = 0; c < 4; c++)
            for (int i = 0; i < 64; i++)
                if ((groups[c] & (1UL << i)) != 0) cells.Add($"{Colours[c]}@{i}");
        return "[" + string.Join(" ", cells) + "]";
    }

    static string Describe(FrameSnapshot s) => Describe(s.StartGroups) + " {" + string.Join(", ", s.Events.Select(e => e.ToString())) + "}";

    static void SetFrames(params FrameSnapshot[] content)
    {
        Find<FrameManager>().SetFrames(content.Select(c => new Frame(c)).ToList());
    }

    // Touch starts At the press unless a scenario asks for On the beat (the app's default), so the older scenarios'
    // ticks stay where the touch was
    static void Begin(string title, RecordMode mode, RecordTrigger trigger, RecordStartState start, int length, bool isOnBeat = false)
    {
        var recorder = Find<MidiRecorder>();
        recorder.SetTouchOnBeat(isOnBeat);
        recorder.SetKeepHold(true);
        recorder.SetSource(RecordSource.Tempera);
        recorder.SetMode(mode);
        recorder.SetTrigger(trigger);
        recorder.SetStartState(start);
        recorder.SetLength(length);

        stateListener = s => Mark("record state " + s);
        StateEvent.AddListener(stateListener);

        report = new StringBuilder();
        report.AppendLine($"== {title} ({mode}, {trigger}, start {start}, length {(length == 0 ? "off" : length.ToString())}{(isOnBeat ? ", on the beat" : "")})");

        for (int i = 0; i < 10; i++) { Thread.Sleep(5); PumpOnce(); }
        Drain();
        origin = Stopwatch.GetTimestamp();
    }

    // each call compiles a new copy of this class, so the state listener is added per scenario
    static UnityEngine.Events.UnityAction<RecordState> stateListener;

    static UnityEngine.Events.UnityEvent<RecordState> StateEvent =>
        (UnityEngine.Events.UnityEvent<RecordState>)typeof(MidiRecorder).GetField("onRecordStateChanged", BindingFlags.Instance | BindingFlags.NonPublic).GetValue(Find<MidiRecorder>());

    static void PressRecord() { Mark("press Record"); Find<MidiRecorder>().ToggleRecord(); }

    static string Finish()
    {
        var frames = Find<FrameManager>().GetFrames();
        var sequencer = Find<FrameSequenceManager>();

        report.AppendLine("  sent:");
        long last = 0;
        var line = new List<string>();
        long lineStart = 0;
        while (Captured.TryDequeue(out var m))
        {
            if (m.Kind == MidiMessageKind.TimingClock) continue;
            string label = m.Kind == MidiMessageKind.ControlChange ? $"CC{m.Data1}={m.Data2}"
                : m.Kind == MidiMessageKind.NoteOn ? $"NoteOn ch{m.Channel + 1} {FrameEvent.NoteName(m.Data1)}"
                : m.Kind == MidiMessageKind.NoteOff ? $"NoteOff ch{m.Channel + 1} {FrameEvent.NoteName(m.Data1)}"
                : m.Kind.ToString();
            if (line.Count > 0 && Ms(m.Timestamp - last) > 2)
            {
                report.AppendLine($"    {Ms(lineStart - origin),8:F1} ms  {string.Join(" ", line)}");
                line.Clear();
            }
            if (line.Count == 0) lineStart = m.Timestamp;
            line.Add(label);
            last = m.Timestamp;
        }
        if (line.Count > 0) report.AppendLine($"    {Ms(lineStart - origin),8:F1} ms  {string.Join(" ", line)}");

        report.AppendLine($"  frames ({frames.Count}), current {Find<FrameManager>().GetCurrentFrameNumber()}, sequencer {sequencer.State}, recorder {Find<MidiRecorder>().State}:");
        for (int i = 0; i < frames.Count; i++) report.AppendLine($"    {i + 1}: {Describe(frames[i].GetSnapshot())}");

        StateEvent.RemoveListener(stateListener);

        string result = report.ToString();
        report = null;
        return result;
    }

    static void StopAll()
    {
        var sequencer = Find<FrameSequenceManager>();
        sequencer.Stop();
        sequencer.Stop();
        for (int i = 0; i < 10; i++) { Thread.Sleep(5); PumpOnce(); }
    }

    // --- scenarios ---

    // Replace from stopped, started by a touch: the Tempera is cleared when armed, frame 1 starts at the touch,
    // frames past the end are added, nothing is sent while recording, Record stops it
    public static string ReplaceTouch()
    {
        SetFrames(new FrameSnapshot(Groups((1, 18)), null), new FrameSnapshot(Groups((0, 3)), null));
        Begin("replace by touch", RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0);

        PressRecord();
        At(100); Select(3);                 // a colour select doesn't trigger
        At(150); Place(10);                 // trigger: frame 1, tick 0
        At(450); Place(20);                 // frame 1, tick ~57
        At(800); Remove(10);                // frame 2, tick ~38
        At(820); Place(20);                 // a repeat: not recorded
        At(1300); Select(1);
        At(1310); Place(33);                // frame 3 (added), tick ~44
        At(1500); PressRecord();            // stop recording; playback carries on
        At(1600);
        string result = Finish();
        StopAll();
        return result;
    }

    // Replace started by Play with a length of 2: the current frame is sent when armed, recording ends after two
    // frames and playback carries on normally from frame 3
    public static string ReplaceStartLength()
    {
        SetFrames(new FrameSnapshot(Groups((1, 18)), null), new FrameSnapshot(Groups((0, 3)), null), new FrameSnapshot(Groups((2, 40)), null));
        Begin("replace by Play, length 2", RecordMode.Replace, RecordTrigger.Start, RecordStartState.Send, 2);

        PressRecord();
        At(100); Place(10);                 // armed for Start only: not a trigger, but part of the starting state
        At(200); Mark("press Play"); Find<FrameSequenceManager>().TogglePlayPause(Find<FrameManager>().GetCurrentFrameNumber());
        At(450); Place(11);                 // frame 1, tick ~48
        At(800); Remove(18);                // frame 2, tick ~19
        At(1300); Place(12);                // after the length: not recorded, playback has moved on to frame 3
        At(1900);
        string result = Finish();
        StopAll();
        return result;
    }

    // Overdub on a loop, started straight away: frames play as usual, touches are added to the playing frame, an echo
    // of what the app sent isn't recorded
    public static string OverdubNow()
    {
        var sequencer = Find<FrameSequenceManager>();
        SetFrames(new FrameSnapshot(Groups((1, 18)), new[] { FrameEvent.Place(48, 2, 40) }), new FrameSnapshot(Groups((0, 3)), null));
        if (!IsLooped()) sequencer.ToggleLooping();
        Begin("overdub now, looping", RecordMode.Overdub, RecordTrigger.Now, RecordStartState.Clear, 0);

        PressRecord();                      // starts playback from frame 1 at once
        At(130); Select(1); Place(5);       // frame 1, tick ~24: Red@5
        At(270); Select(2); Place(40);      // tick ~51: frame 1 placed Yellow@40 at tick 48, so this echo isn't recorded
        At(300); Select(1); Place(18);      // tick ~57: Red@18 is frame 1's start: also an echo
        At(640); Remove(3);                 // frame 2, tick ~27: removes its start emitter
        At(1130); Place(6);                 // frame 1 again (loop), tick ~24
        At(1400); PressRecord();
        At(1500);
        string result = Finish();
        StopAll();
        if (IsLooped()) sequencer.ToggleLooping();
        return result;
    }

    // punch in while playing: the frame keeps what came before the touch, the rest is recorded and nothing more is sent;
    // pausing ends it
    public static string PunchIn()
    {
        var sequencer = Find<FrameSequenceManager>();
        SetFrames(
            new FrameSnapshot(Groups((1, 18)), null),
            new FrameSnapshot(Groups((0, 3)), new[] { FrameEvent.Place(10, 2, 41), FrameEvent.Place(80, 2, 42) }),
            new FrameSnapshot(Groups((3, 60)), null));
        Begin("punch in while playing", RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0);

        Mark("press Play"); sequencer.TogglePlayPause(1);
        At(600); PressRecord();             // armed while playing
        At(750); Place(7);                  // frame 2, tick ~48: punch in
        At(1100); Place(8);                 // frame 3, tick ~19
        At(1300); Mark("press Play (pause)"); sequencer.TogglePlayPause(1);
        At(1400);
        string result = Finish();
        StopAll();
        return result;
    }

    // following external clock: armed for Start, the source's MIDI Start begins the recording on its first pulse.
    // "touch": armed for a touch, with the clock running and nothing playing, the recording starts on the pulse
    // nearest the touch
    public static string Receive(string kind)
    {
        var engine = Find<ClockEngine>();
        SetFrames(new FrameSnapshot(Groups(), null));
        engine.SetClockMode(ClockMode.Receive);
        Begin("following clock, " + kind, RecordMode.Replace, kind == "touch" ? RecordTrigger.Touch : RecordTrigger.Start, RecordStartState.Clear, 0);

        long pulseTicks = (long)(Stopwatch.Frequency * (500.0 / 24) / 1000);
        long firstPulseAfterStart = 0;
        int startPulse = 30;
        var master = new Thread(() =>
        {
            long next = origin + pulseTicks;
            for (int i = 0; i < 100; i++)
            {
                if (kind == "start" && i == startPulse)
                    engine.ReceiveExternal(new MidiMessageData(Stopwatch.GetTimestamp(), MidiMessageKind.Start));
                while (Stopwatch.GetTimestamp() < next) Thread.SpinWait(10);
                long now = Stopwatch.GetTimestamp();
                if (i == startPulse) firstPulseAfterStart = now;
                engine.ReceiveExternal(new MidiMessageData(now, MidiMessageKind.TimingClock));
                next += pulseTicks;
            }
        }) { Priority = ThreadPriority.Highest };
        master.Start();

        PressRecord();
        if (kind == "start")
        {
            At(700); Place(10);             // ~50 ms after the first pulse after Start (pulse 30 at 645.8 ms): tick ~9
            At(1400); Place(11);            // frame 2, tick ~73
        }
        else
        {
            At(700); Place(10);             // pulse 33 is at 708.3 ms, pulse 32 at 687.5: nearest is 33 (8 ms away)
            At(1300); Place(11);            // 591.7 ms after pulse 33: frame 2, tick ~17
        }
        At(1700); PressRecord();
        master.Join();
        At(2200);

        if (kind == "start") report.AppendLine($"  first pulse after Start at {Ms(firstPulseAfterStart - origin):F1} ms");
        string result = Finish();
        StopAll();
        engine.SetClockMode(ClockMode.Internal);
        return result;
    }

    // notes: a note played while armed is the touch (since the voice round), and a note held from before arming
    // starts with it; notes played are recorded at their ticks; notes still held when Record stops are ended there
    public static string Notes()
    {
        SetFrames(new FrameSnapshot(Groups(), null));
        Played(true, 1, 60);                    // held before arming
        Begin("notes, replace by touch", RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0);

        PressRecord();
        At(100); Played(true, 1, 64, 90);       // the touch: frame 1 tick 0
        At(150); Place(10);                     // frame 1, tick ~10
        At(400); Played(false, 1, 64);          // frame 1, tick ~48
        At(700); Played(true, 2, 67, 80);       // frame 2, tick ~10
        At(1100); PressRecord();                // C4 and G4 still held: ended at ~tick 86 of frame 2
        At(1250);
        string result = Finish();
        StopAll();
        Played(false, 1, 60);
        Played(false, 2, 67);
        return result;
    }

    // overdub on a loop: notes are added to the frame playing, and a note held from before starts at the trigger
    public static string OverdubNotes()
    {
        var sequencer = Find<FrameSequenceManager>();
        SetFrames(new FrameSnapshot(Groups((1, 18)), null), new FrameSnapshot(Groups((0, 3)), null));
        if (!IsLooped()) sequencer.ToggleLooping();
        Played(true, 1, 48);                    // held before arming (C3)
        Begin("overdub notes, now, looping", RecordMode.Overdub, RecordTrigger.Now, RecordStartState.Clear, 0);

        PressRecord();
        At(200); Played(true, 1, 69);           // frame 1, tick ~38
        At(600); Played(false, 1, 69);          // frame 2, tick ~19
        At(800); Played(false, 1, 48);          // frame 2, tick ~57
        At(1300); PressRecord();
        At(1400);
        string result = Finish();
        StopAll();
        if (IsLooped()) sequencer.ToggleLooping();
        return result;
    }

    // --- the voice round: On the beat, Hold kept in a take, notes as touches, Keys from ---

    // the clock's next beat after now (Internal mode runs its beats while stopped)
    static long NextBeat()
    {
        Find<ClockEngine>().TryGetBeatTimes(Stopwatch.GetTimestamp(), out _, out long after);
        return after;
    }

    static long Ticks(double ms) => (long)(ms * Stopwatch.Frequency / 1000);

    // the recording's start against the beat it was meant for
    static void MarkStart(long beat)
    {
        var started = Find<FrameSequenceManager>().RecordingSession;
        Mark(started == null ? "no recording started" : $"recording starts {Ms(started.StartTimestamp - beat):F1} ms from the beat, frame {started.StartFrame} tick {started.StartTick}");
    }

    // Touch starts On the beat: a touch 100 ms after a beat starts the take on that beat (the place lands at tick 0
    // of frame 1, the next place ~19 ticks into frame 2); a touch 350 ms after one waits for the next beat, and the
    // touch and what followed it go at its tick 0
    public static string TouchOnBeat()
    {
        SetFrames(new FrameSnapshot(Groups(), null));
        Begin("touch, on the beat (before)", RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0, true);
        PressRecord();
        long beat = NextBeat();
        origin = beat;
        At(100); Place(10);
        At(105); MarkStart(beat);
        At(600); Place(20);                     // frame 2, tick ~19
        At(700); PressRecord();
        At(750);
        string first = Finish();
        StopAll();

        SetFrames(new FrameSnapshot(Groups(), null));
        Begin("touch, on the beat (after)", RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0, true);
        PressRecord();
        beat = NextBeat();
        origin = beat;
        At(350); Place(10);
        At(360); Mark("record state " + Find<MidiRecorder>().State + " (waiting for the beat)");
        At(400); Place(11);                     // before the beat: also tick 0
        At(520); MarkStart(beat + Ticks(500));
        At(800); Place(20);                     // frame 1, tick ~58
        At(900); PressRecord();
        At(950);
        string second = Finish();
        StopAll();

        Find<MidiRecorder>().SetTouchOnBeat(false);
        return first + second;
    }

    // Hold with Keep in take: its note is in the take from the start, and ends with it; turning Hold off while
    // recording ends it there. With Keep in take off, Hold's note isn't recorded (it still sounds)
    public static string HoldInTake()
    {
        var hold = Find<HoldNoteManager>();
        SetFrames(new FrameSnapshot(Groups(), null));
        hold.SetHold(true);
        Begin("Hold kept in the take", RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0);
        PressRecord();
        At(100); Place(10);                     // trigger: C4 held from tick 0
        At(400); Mark("Hold off"); hold.SetHold(false);   // frame 1, tick ~58
        At(600); Mark("Hold on"); hold.SetHold(true);     // frame 2, tick ~19
        At(800); PressRecord();                 // ended at ~tick 67 of frame 2
        At(850);
        string kept = Finish();
        StopAll();

        SetFrames(new FrameSnapshot(Groups(), null));
        Begin("Hold not kept", RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0);
        Find<MidiRecorder>().SetKeepHold(false);
        PressRecord();
        At(100); Place(10);
        At(300); PressRecord();
        At(350);
        string notKept = Finish();
        StopAll();

        hold.SetHold(false);
        Find<MidiRecorder>().SetKeepHold(true);
        return kept + notKept;
    }

    // a played note counts as a touch: from Keys from (sent on to the Tempera on the MIDI channel, and recorded) or
    // from the Overlay Keyboard; turning Hold on while armed doesn't start anything
    public static string NoteTouch()
    {
        var keys = Find<KeysThruManager>();
        var hold = Find<HoldNoteManager>();
        int channel = Find<MidiOutputScheduler>().MidiChannel + 1;

        SetFrames(new FrameSnapshot(Groups(), null));
        Begin($"Keys from note as the touch (MIDI channel {channel})", RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0);
        PressRecord();
        At(100); Mark("Hold on"); hold.SetHold(true);
        At(150); Mark("record state " + Find<MidiRecorder>().State + " (Hold doesn't touch)");
        At(200); Mark("Keys from note on E4"); keys.Play(true, 64, 90, Stopwatch.GetTimestamp());
        At(250); Mark("record state " + Find<MidiRecorder>().State);
        At(300); Place(10);                     // frame 1, tick ~19
        At(450); Mark("Keys from note off E4"); keys.Play(false, 64, 0, Stopwatch.GetTimestamp());
        At(500); Mark("Keys from note on E4 twice"); keys.Play(true, 64, 90, Stopwatch.GetTimestamp()); keys.Play(true, 64, 90, Stopwatch.GetTimestamp());
        At(700); PressRecord();
        At(750);
        Mark("Keys from held: " + string.Join(" ", keys.HeldNotes.Select(n => FrameEvent.NoteName(n))));
        keys.Play(false, 64, 0, Stopwatch.GetTimestamp());
        hold.SetHold(false);
        At(800);
        Mark("Keys from held after its Note Off: " + string.Join(" ", keys.HeldNotes.Select(n => FrameEvent.NoteName(n))));
        string fromKeys = Finish();
        StopAll();

        SetFrames(new FrameSnapshot(Groups(), null));
        Begin("Overlay Keyboard note as the touch", RecordMode.Replace, RecordTrigger.Either, RecordStartState.Clear, 0);
        PressRecord();
        At(100); Played(true, 1, 72);
        At(150); Mark("record state " + Find<MidiRecorder>().State);
        At(300); Played(false, 1, 72);
        At(400); PressRecord();
        At(450);
        string fromOverlay = Finish();
        StopAll();
        return fromKeys + fromOverlay;
    }

    // --- PASS / FAIL checks: recording from pause, starting on the beat, disarming, and undo ---

    static string Check(bool pass, string what) => (pass ? "PASS " : "FAIL ") + what + "\n";

    // pumps Update for this long
    static void Wait(double ms)
    {
        long until = Stopwatch.GetTimestamp() + Ticks(ms);
        while (Stopwatch.GetTimestamp() < until)
        {
            Thread.Sleep(5);
            PumpOnce();
        }
    }

    // frame n has one Blue emitter, at cell n
    static void SetNumberedFrames(int count) =>
        SetFrames(Enumerable.Range(1, count).Select(i => new FrameSnapshot(Groups((0, i)), null)).ToArray());

    static void SetRecorder(RecordMode mode, RecordTrigger trigger, RecordStartState start, int length, bool isOnBeat)
    {
        var recorder = Find<MidiRecorder>();
        recorder.SetTouchOnBeat(isOnBeat);
        recorder.SetSource(RecordSource.Tempera);
        recorder.SetMode(mode);
        recorder.SetTrigger(trigger);
        recorder.SetStartState(start);
        recorder.SetLength(length);
        recorder.SetQuantise(0);
    }

    static string TransportSent()
    {
        var sent = new List<string>();
        while (Captured.TryDequeue(out var m))
            if (m.Kind == MidiMessageKind.Start || m.Kind == MidiMessageKind.Continue || m.Kind == MidiMessageKind.Stop) sent.Add(m.Kind.ToString());
        return sent.Count == 0 ? "nothing" : string.Join(" ", sent);
    }

    // plays from frame 1 and pauses on frame 2
    static void PauseOnFrame2()
    {
        var sequencer = Find<FrameSequenceManager>();
        SetNumberedFrames(4);
        sequencer.TogglePlayPause(1);
        Wait(650);
        sequencer.TogglePlayPause(1);
        Wait(60);
        Drain();
    }

    static void PressPlay() => Find<FrameSequenceManager>().TogglePlayPause(Find<FrameManager>().GetCurrentFrameNumber());

    // a recording armed while playback is paused starts from the frame it's paused on when Play is pressed, as it does
    // from stopped, with the count-in when there is one; with nothing armed Play carries on as before
    public static string Paused()
    {
        var sb = new StringBuilder();
        var recorder = Find<MidiRecorder>();
        var sequencer = Find<FrameSequenceManager>();
        var frames = Find<FrameManager>();
        Find<ClockEngine>().SetClockMode(ClockMode.Send);
        Wait(50);

        // the recording that should now be running began on frame 2 and takes what's played into it
        string CheckTake(string what, string transport)
        {
            Wait(30);
            var session = sequencer.RecordingSession;
            bool isRunning = recorder.State == RecordState.Recording && session != null && !session.IsEnded;
            string text = Check(isRunning && session.StartFrame == 2 && session.StartTick == 0 && !session.IsPunchIn,
                $"{what}: recorder {recorder.State}, sequencer {sequencer.State}" + (isRunning ? $", from frame {session.StartFrame} tick {session.StartTick}" : ""));
            string sent = TransportSent();
            text += Check(sent == transport, $"  clock messages: {sent}");
            Wait(170);
            Place(40);
            Wait(30);
            if (recorder.State != RecordState.Idle) recorder.ToggleRecord();
            Wait(30);
            string second = Describe(frames.GetFrameSnapshot(2));
            text += Check(second.Contains("@40"), "  what's played goes into frame 2: " + second);
            text += Check(Describe(frames.GetFrameSnapshot(1)) == "[Blue@1] {}", "  frame 1 is untouched: " + Describe(frames.GetFrameSnapshot(1)));
            StopAll();
            Wait(30);
            return text;
        }

        foreach (RecordTrigger trigger in new[] { RecordTrigger.Start, RecordTrigger.Either })
        {
            PauseOnFrame2();
            SetRecorder(RecordMode.Replace, trigger, RecordStartState.Clear, 0, true);
            recorder.ToggleRecord();
            Wait(50);
            PressPlay();
            sb.Append(CheckTake($"armed for {trigger} while paused, then Play", "Start"));
        }

        // paused, armed, with a count-in of two beats
        PauseOnFrame2();
        SetRecorder(RecordMode.Replace, RecordTrigger.Start, RecordStartState.Clear, 0, true);
        recorder.SetCountIn(2);
        recorder.ToggleRecord();
        Wait(50);
        PressPlay();
        Wait(200);
        sb.Append(Check(sequencer.IsCountingIn && recorder.State == RecordState.Armed, $"with a count-in, Play counts in first: counting {sequencer.IsCountingIn}, recorder {recorder.State}"));
        Wait(830);
        sb.Append(CheckTake("  and then records", "Start"));

        // Now with a count-in: Record alone counts in and records
        PauseOnFrame2();
        SetRecorder(RecordMode.Replace, RecordTrigger.Now, RecordStartState.Clear, 0, true);
        recorder.ToggleRecord();
        Wait(200);
        sb.Append(Check(sequencer.IsCountingIn && recorder.State == RecordState.Armed, $"Now with a count-in while paused counts in: counting {sequencer.IsCountingIn}, recorder {recorder.State}"));
        Wait(830);
        sb.Append(CheckTake("  and then records", "Start"));

        // pausing during the count-in leaves it armed: Play counts in again
        SetNumberedFrames(4);
        frames.GoToSelectedFrame(2);
        recorder.ToggleRecord();
        Wait(300);
        PressPlay();
        Wait(50);
        bool isPausedArmed = sequencer.State == PlaybackState.Paused && recorder.State == RecordState.Armed;
        Drain();
        PressPlay();
        Wait(200);
        sb.Append(Check(isPausedArmed && sequencer.IsCountingIn, $"paused during the count-in (still armed {isPausedArmed}), Play counts in again: counting {sequencer.IsCountingIn}"));
        Wait(830);
        sb.Append(CheckTake("  and then records", "Start"));
        recorder.SetCountIn(0);

        // Now without a count-in starts at once
        PauseOnFrame2();
        SetRecorder(RecordMode.Replace, RecordTrigger.Now, RecordStartState.Clear, 0, true);
        recorder.ToggleRecord();
        sb.Append(CheckTake("Now while paused", "Start"));

        // nothing armed: Play carries on from where it paused, and gear following is told to continue
        PauseOnFrame2();
        PressPlay();
        Wait(100);
        string resumed = TransportSent();
        sb.Append(Check(sequencer.State == PlaybackState.Playing && resumed == "Continue" && sequencer.PlayFrame == 2 && recorder.State == RecordState.Idle,
            $"nothing armed: Play resumes on frame {sequencer.PlayFrame}, sending {resumed}, recorder {recorder.State}"));
        StopAll();

        Find<ClockEngine>().SetClockMode(ClockMode.Internal);
        Wait(50);
        Drain();
        return sb.ToString();
    }

    // a touch that punches in On the beat starts exactly on it, at any tempo, so a take isn't a beat short or written
    // from the frame before
    public static string PunchInOnBeat()
    {
        var sb = new StringBuilder();
        var engine = Find<ClockEngine>();
        var tempo = Find<MidiTempoManager>();
        var sequencer = Find<FrameSequenceManager>();
        var recorder = Find<MidiRecorder>();
        var frames = Find<FrameManager>();

        // the clock's own beat times, read back as ticks: each is on its beat, and two timestamp units before isn't
        foreach (int bpm in new[] { 60, 90, 100, 120, 127, 128, 133, 140, 174, 200, 999 })
        {
            tempo.SetBpm(bpm);
            engine.SetBpm(bpm);
            Wait(40);
            long beatLength = (long)(Stopwatch.Frequency * 60.0 / bpm), now = Stopwatch.GetTimestamp();
            int wrong = 0, early = 0;
            for (int i = 0; i < 64; i++)
            {
                engine.TryGetBeatTimes(now + i * beatLength, out long before, out _);
                engine.TryGetTickAt(before, out _, out long tick);
                if (tick % 96 != 0) wrong++;
                engine.TryGetTickAt(before - 2, out _, out tick);
                if ((tick % 96 + 96) % 96 != 95) early++;
            }
            sb.Append(Check(wrong == 0 && early == 0, $"{bpm} BPM: of 64 beats, {wrong} read as the tick before, {early} read as reached too soon"));
        }

        // takes two beats long, punched in by a touch after a beat and by one before it (which waits for the beat)
        foreach (int bpm in new[] { 90, 120, 133, 140, 174 })
        {
            foreach (bool isAfter in new[] { true, false })
            {
                tempo.SetBpm(bpm);
                engine.SetBpm(bpm);
                SetNumberedFrames(8);
                SetRecorder(RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 2, true);
                Wait(40);
                sequencer.TogglePlayPause(1);
                Wait(60);
                recorder.ToggleRecord();

                // the beats of this playback: frame 3 plays on beat 2
                engine.TryGetBeatTimes(Stopwatch.GetTimestamp(), out long first, out _);
                long beatTwo = first + (long)(Stopwatch.Frequency * 120.0 / bpm);
                Wait(Ms(beatTwo - Stopwatch.GetTimestamp()) + (isAfter ? 60 : -60));
                Place(40);
                Wait(60000.0 / bpm * 3);

                var session = sequencer.RecordingSession;
                string changed = string.Join(" ", Enumerable.Range(1, frames.GetFrames().Count).Where(n => Describe(frames.GetFrameSnapshot(n)) != $"[Blue@{n}] {{}}"));
                long beats = session.IsEnded ? session.EndTick / 96 - session.StartBeat : -1;
                sb.Append(Check(session.StartBeat == 2 && session.StartTick == 0 && session.StartFrame == 3 && beats == 2 && changed == "3 4",
                    $"{bpm} BPM, touch {(isAfter ? "after" : "before")} beat 2 (frame 3), length 2: starts at beat {session.StartBeat} tick {session.StartTick}, " +
                    $"frame {session.StartFrame}, lasts {beats} beats, frames written: {changed}"));
                StopAll();
                if (recorder.State != RecordState.Idle) recorder.ToggleRecord();
            }
        }

        // Record pressed (Trigger Now) at the very moment a beat falls, before or after the clock thread has played it
        tempo.SetBpm(200);
        engine.SetBpm(200);
        SetNumberedFrames(40);
        SetRecorder(RecordMode.Overdub, RecordTrigger.Now, RecordStartState.Clear, 0, true);
        Wait(40);
        sequencer.TogglePlayPause(1);
        Wait(60);
        int right = 0, total = 24;
        var misses = new List<string>();
        for (int i = 0; i < total; i++)
        {
            engine.TryGetBeatTimes(Stopwatch.GetTimestamp(), out _, out long next);
            Wait(Ms(next - Stopwatch.GetTimestamp()) - 12);
            while (Stopwatch.GetTimestamp() < next) { }
            recorder.ToggleRecord();
            Wait(20);
            var session = sequencer.RecordingSession;
            bool isRunning = recorder.State == RecordState.Recording && !session.IsEnded;
            if (isRunning && session.StartFrame == session.StartBeat + 1 && session.StartTick == 0) right++;
            else misses.Add(isRunning ? $"beat {session.StartBeat} tick {session.StartTick} as frame {session.StartFrame}" : "recorder " + recorder.State);
            recorder.ToggleRecord();
            Wait(20);
        }
        sb.Append(Check(right == total, $"started at the moment of a beat: {right} of {total} on the frame that beat plays" + (misses.Count > 0 ? "; " + string.Join(", ", misses.Take(4)) : "")));
        StopAll();
        tempo.SetBpm(120);
        engine.SetBpm(120);
        Wait(40);
        Drain();
        return sb.ToString();
    }

    static string OnDevice() => Describe(Find<MidiOutputScheduler>().GetDeviceGroups());

    // disarming puts back what arming took off the Tempera
    public static string Disarm()
    {
        var sb = new StringBuilder();
        var recorder = Find<MidiRecorder>();
        var sequencer = Find<FrameSequenceManager>();

        void Show()
        {
            StopAll();
            SetFrames(new FrameSnapshot(Groups((1, 18), (0, 3)), null), new FrameSnapshot(Groups((2, 40)), null));
            Wait(60);
            Drain();
        }
        const string frameOne = "[Blue@3 Red@18]";

        foreach (RecordStartState start in new[] { RecordStartState.Clear, RecordStartState.Send })
        {
            Show();
            SetRecorder(RecordMode.Replace, RecordTrigger.Start, start, 0, true);
            recorder.ToggleRecord();
            Wait(40);
            string armed = OnDevice();
            recorder.ToggleRecord();
            Wait(40);
            sb.Append(Check(armed == (start == RecordStartState.Clear ? "[]" : frameOne) && OnDevice() == frameOne && recorder.State == RecordState.Idle,
                $"Start from {start}: the Tempera shows {armed} armed, {OnDevice()} disarmed"));

            // with something played on it meanwhile
            Show();
            recorder.ToggleRecord();
            Wait(20);
            Select(3); Place(50);
            Wait(40);
            armed = OnDevice();
            recorder.ToggleRecord();
            Wait(40);
            sb.Append(Check(armed.Contains("Green@50") && OnDevice() == frameOne, $"  with a placement on it meanwhile: {armed} armed, {OnDevice()} disarmed"));
        }

        // Keep sends nothing when armed, so there's nothing to put back
        Show();
        SetRecorder(RecordMode.Replace, RecordTrigger.Start, RecordStartState.Keep, 0, true);
        recorder.ToggleRecord();
        Wait(20);
        Select(3); Place(50);
        Wait(40);
        Drain();
        recorder.ToggleRecord();
        Wait(40);
        sb.Append(Check(OnDevice() == "[Blue@3 Red@18 Green@50]" && Captured.IsEmpty, $"Start from Keep: {OnDevice()} disarmed, {Captured.Count} messages sent"));

        // Overdub doesn't change what's shown when armed
        Show();
        SetRecorder(RecordMode.Overdub, RecordTrigger.Start, RecordStartState.Clear, 0, true);
        recorder.ToggleRecord();
        Wait(40);
        string overdub = OnDevice();
        recorder.ToggleRecord();
        Wait(40);
        sb.Append(Check(overdub == frameOne && OnDevice() == frameOne && Captured.IsEmpty, $"Overdub: {overdub} armed, {OnDevice()} disarmed, {Captured.Count} messages sent"));

        // Rec results (the other kind of recording) disarms too
        Show();
        SetRecorder(RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0, true);
        recorder.ToggleRecord();
        Wait(40);
        recorder.SetSource(RecordSource.Transforms);
        Wait(40);
        sb.Append(Check(OnDevice() == frameOne && recorder.State == RecordState.Idle, $"Rec results pressed while armed: {OnDevice()}, recorder {recorder.State}"));
        recorder.SetSource(RecordSource.Tempera);

        // playing by then: playback decides what's shown
        Show();
        recorder.ToggleRecord();
        Wait(40);
        sequencer.TogglePlayPause(1);
        Wait(600);
        Drain();
        recorder.ToggleRecord();
        Wait(40);
        sb.Append(Check(OnDevice() == "[Yellow@40]" && Captured.IsEmpty, $"disarmed while playing frame {sequencer.PlayFrame}: {OnDevice()}, {Captured.Count} messages sent"));
        StopAll();
        Wait(40);
        Drain();
        return sb.ToString();
    }

    // Record pressed again during the count-in, and Stop pressed between a touch and the beat it waits for, call the
    // recording off: nothing starts by itself afterwards
    public static string CallOff()
    {
        var sb = new StringBuilder();
        var recorder = Find<MidiRecorder>();
        var sequencer = Find<FrameSequenceManager>();
        var engine = Find<ClockEngine>();
        var frames = Find<FrameManager>();

        foreach (RecordTrigger trigger in new[] { RecordTrigger.Start, RecordTrigger.Now })
        {
            SetNumberedFrames(3);
            frames.GoToSelectedFrame(2);
            SetRecorder(RecordMode.Replace, trigger, RecordStartState.Clear, 0, true);
            recorder.SetCountIn(4);
            recorder.ToggleRecord();
            if (trigger == RecordTrigger.Start) PressPlay();
            Wait(700);
            bool wasCounting = sequencer.IsCountingIn;
            recorder.ToggleRecord();
            Wait(1800);
            sb.Append(Check(wasCounting && sequencer.State != PlaybackState.Playing && !sequencer.IsCountingIn && recorder.State == RecordState.Idle && OnDevice() == "[Blue@2]",
                $"{trigger} with a count-in, Record pressed during it ({wasCounting}): then sequencer {sequencer.State}, recorder {recorder.State}, the Tempera shows {OnDevice()}"));
            recorder.SetCountIn(0);
            StopAll();
        }

        // a touch 300 ms into a 500 ms beat waits for the next one; Stop, or a pause, 50 ms later
        foreach (bool isPause in new[] { false, true })
        {
            SetNumberedFrames(4);
            SetRecorder(RecordMode.Overdub, RecordTrigger.Touch, RecordStartState.Clear, 0, true);
            sequencer.TogglePlayPause(1);
            Wait(60);
            recorder.ToggleRecord();
            engine.TryGetBeatTimes(Stopwatch.GetTimestamp(), out long first, out _);
            Wait(Ms(first - Stopwatch.GetTimestamp()) + 800);
            Place(40);
            Wait(50);
            if (isPause) PressPlay(); else sequencer.Stop();
            Wait(700);
            PlaybackState state = sequencer.State;
            sb.Append(Check(state == (isPause ? PlaybackState.Paused : PlaybackState.Reset) && recorder.State == RecordState.Armed,
                $"{(isPause ? "paused" : "stopped")} while a touch waits for its beat: sequencer {state}, recorder {recorder.State}"));

            // still armed: the next touch starts it
            Place(41);
            Wait(700);
            sb.Append(Check(sequencer.State == PlaybackState.Playing && recorder.State == RecordState.Recording, $"  the next touch starts it: sequencer {sequencer.State}, recorder {recorder.State}"));
            StopAll();
            if (recorder.State != RecordState.Idle) recorder.ToggleRecord();
        }

        Wait(40);
        Drain();
        return sb.ToString();
    }

    // a take starts from what the Tempera shows, also when the frame was changed after arming
    public static string ArmedChange()
    {
        var sb = new StringBuilder();
        var recorder = Find<MidiRecorder>();
        var sequencer = Find<FrameSequenceManager>();
        var frames = Find<FrameManager>();

        void Show()
        {
            StopAll();
            if (recorder.State != RecordState.Idle) recorder.ToggleRecord();
            SetFrames(new FrameSnapshot(Groups((1, 18), (0, 3)), null), new FrameSnapshot(Groups((2, 40), (2, 41)), null), new FrameSnapshot(Groups((3, 9)), null));
            Wait(60);
        }

        // starts the take on frame 2 and compares its first frame with what the Tempera showed
        void CheckStart(RecordStartState start, string what)
        {
            Wait(80);
            string shown = OnDevice();
            PressPlay();
            Wait(80);
            string recorded = Describe(frames.GetFrameSnapshot(2).StartGroups);
            string expected = start == RecordStartState.Clear ? "[]" : start == RecordStartState.Send ? Describe(Groups((2, 40), (2, 41))) : shown;
            sb.Append(Check(recorder.State == RecordState.Recording && recorded == shown && shown == expected, $"Start from {start}, {what}: the Tempera shows {shown}, the take starts from {recorded}"));
            recorder.ToggleRecord();
            Wait(20);
        }

        foreach (RecordStartState start in new[] { RecordStartState.Clear, RecordStartState.Send, RecordStartState.Keep })
        {
            Show();
            SetRecorder(RecordMode.Replace, RecordTrigger.Start, start, 0, true);
            recorder.ToggleRecord();
            Wait(40);
            frames.GoToSelectedFrame(2);
            CheckStart(start, "frame 2 picked after arming");
        }

        // armed for a touch, the frames played through meanwhile and stopped
        foreach (RecordStartState start in new[] { RecordStartState.Clear, RecordStartState.Send })
        {
            Show();
            frames.GoToSelectedFrame(2);
            SetRecorder(RecordMode.Replace, RecordTrigger.Touch, start, 0, true);
            recorder.ToggleRecord();
            Wait(40);
            PressPlay();
            Wait(200);
            sequencer.Stop();
            Wait(40);
            sequencer.Stop();
            Wait(80);
            string shown = OnDevice();
            Place(60);
            Wait(700);
            string recorded = Describe(frames.GetFrameSnapshot(2).StartGroups);
            sb.Append(Check(recorder.State == RecordState.Recording && recorded == shown && shown == (start == RecordStartState.Clear ? "[]" : Describe(Groups((2, 40), (2, 41)))),
                $"Start from {start}, played and stopped after arming: the Tempera shows {shown}, the take starts from {recorded}"));
            recorder.ToggleRecord();
            Wait(20);
        }

        // armed while playing: a placement on a cell that was lit when Record was pressed, but isn't any more, is a touch
        StopAll();
        if (recorder.State != RecordState.Idle) recorder.ToggleRecord();
        SetNumberedFrames(8);
        SetRecorder(RecordMode.Overdub, RecordTrigger.Touch, RecordStartState.Clear, 0, false);
        Wait(40);
        sequencer.TogglePlayPause(1);
        Wait(100);
        recorder.ToggleRecord();
        Wait(1100);
        Select(0); Place(1);
        Wait(30);
        sb.Append(Check(recorder.State == RecordState.Recording, $"armed on frame 1 (Blue@1), Blue@1 placed on frame {sequencer.PlayFrame}: recorder {recorder.State}"));
        if (recorder.State != RecordState.Idle) recorder.ToggleRecord();
        Wait(20);

        // something drawn in the app after arming
        Show();
        SetRecorder(RecordMode.Replace, RecordTrigger.Start, RecordStartState.Keep, 0, true);
        recorder.ToggleRecord();
        Wait(40);
        frames.GoToSelectedFrame(2);
        Wait(40);
        frames.SetEmitterType(1);
        frames.AddEmitter(EmitterUtils.IndexToPosition(50));
        CheckStart(RecordStartState.Keep, "frame 2 picked and Red drawn after arming");

        StopAll();
        Wait(40);
        Drain();
        return sb.ToString();
    }

    // following clock: pulses at 120 BPM on their own thread, with messages sent just before some of them
    static Thread StartMaster(long first, int pulses, Dictionary<int, MidiMessageData> before)
    {
        var engine = Find<ClockEngine>();
        var master = new Thread(() =>
        {
            for (int i = 0; i < pulses; i++)
            {
                if (before.TryGetValue(i, out MidiMessageData message)) engine.ReceiveExternal(message);
                long at = first + (long)(Stopwatch.Frequency * (0.5 / 24) * i);
                while (Stopwatch.GetTimestamp() < at) Thread.SpinWait(10);
                engine.ReceiveExternal(new MidiMessageData(Stopwatch.GetTimestamp(), MidiMessageKind.TimingClock));
            }
        }) { Priority = ThreadPriority.Highest };
        master.Start();
        return master;
    }

    static MidiMessageData Transport(MidiMessageKind kind, int data = 0) => new MidiMessageData(Stopwatch.GetTimestamp(), kind, 0, data);

    // armed while following another device's clock, when it starts part way through its song, carries on after a pause,
    // or when Play is pressed in the app and a touch comes before the source's next beat
    public static string ReceiveArmed()
    {
        var sb = new StringBuilder();
        var recorder = Find<MidiRecorder>();
        var sequencer = Find<FrameSequenceManager>();
        var engine = Find<ClockEngine>();
        var frames = Find<FrameManager>();
        engine.SetClockMode(ClockMode.Receive);

        string Session()
        {
            var session = sequencer.RecordingSession;
            return session == null || session.IsEnded ? "no recording" : $"recording from beat {session.StartBeat} tick {session.StartTick}, frame {session.StartFrame}";
        }

        // started at bar 2 of its song: Song Position 16 sixteenths (beat 4, so frame 5), then Continue
        SetNumberedFrames(8);
        SetRecorder(RecordMode.Replace, RecordTrigger.Start, RecordStartState.Clear, 0, true);
        recorder.ToggleRecord();
        Wait(40);
        var master = StartMaster(Stopwatch.GetTimestamp() + Ticks(20), 72, new Dictionary<int, MidiMessageData>
        {
            { 12, Transport(MidiMessageKind.SongPosition, 16) }, { 14, Transport(MidiMessageKind.Continue) }
        });
        Wait(560);                          // frame 5 plays from 312 to 812 ms
        string started = Session();
        Place(40);
        Wait(30);
        sb.Append(Check(recorder.State == RecordState.Recording && started == "recording from beat 0 tick 0, frame 5" && Describe(frames.GetFrameSnapshot(5)).Contains("@40"),
            $"armed for Start, the source starts at bar 2: sequencer {sequencer.State} on frame {sequencer.PlayFrame}, recorder {recorder.State}, {started}; frame 5 {Describe(frames.GetFrameSnapshot(5))}"));
        master.Join();
        StopAll();
        if (recorder.State != RecordState.Idle) recorder.ToggleRecord();
        Wait(600);

        // playing with the source, which pauses and carries on
        SetNumberedFrames(8);
        master = StartMaster(Stopwatch.GetTimestamp() + Ticks(20), 120, new Dictionary<int, MidiMessageData>
        {
            { 2, Transport(MidiMessageKind.Start) }, { 60, Transport(MidiMessageKind.Stop) }, { 80, Transport(MidiMessageKind.Continue) }
        });
        Wait(1400);
        string paused = sequencer.State + " on frame " + sequencer.PlayFrame;
        recorder.ToggleRecord();
        Wait(500);
        sb.Append(Check(recorder.State == RecordState.Recording, $"armed for Start while the source has paused ({paused}), it carries on: sequencer {sequencer.State} on frame {sequencer.PlayFrame}, recorder {recorder.State}, {Session()}"));
        master.Join();
        StopAll();
        if (recorder.State != RecordState.Idle) recorder.ToggleRecord();
        Wait(600);

        // Play in the app waits for the source's next beat; a touch meanwhile
        SetNumberedFrames(8);
        SetRecorder(RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0, true);
        master = StartMaster(Stopwatch.GetTimestamp() + Ticks(20), 260, new Dictionary<int, MidiMessageData> { { 2, Transport(MidiMessageKind.Start) } });
        Wait(1850);                         // three beats played, on frame 4: beat 3 began at 1561 ms
        sequencer.Stop(); sequencer.Stop();
        Wait(60);
        frames.GoToSelectedFrame(2);
        recorder.ToggleRecord();
        Wait(250);                          // 2160 ms: beat 4 began at 2061, beat 5 begins at 2561
        PressPlay();
        Wait(40);
        Place(40);
        Wait(60);
        sb.Append(Check(Session() == "recording from beat 0 tick 0, frame 2", $"Play waiting for the source's beat, then a touch: {Session()}, sequencer {sequencer.State}"));
        recorder.ToggleRecord();
        Wait(20);
        master.Join();
        StopAll();

        engine.SetClockMode(ClockMode.Internal);
        Wait(50);
        Drain();
        return sb.ToString();
    }

    // --- while a take runs, the grid shows what the Tempera shows ---

    // what the Tempera shows: what the app has sent it, and what's been played on it
    static readonly ulong[] tempera = new ulong[4];
    static int temperaColour;

    static void SetTempera(int colour, int cell)
    {
        for (int i = 0; i < 4; i++) tempera[i] &= ~(1UL << cell);
        if (colour >= 0) tempera[colour] |= 1UL << cell;
    }

    static void FollowTempera()
    {
        while (Captured.TryDequeue(out var m))
        {
            if (m.Kind != MidiMessageKind.ControlChange) continue;

            if (m.Data1 == 10) temperaColour = m.Data2;
            else if (m.Data1 == 11) SetTempera(temperaColour, m.Data2);
            else if (m.Data1 == 12 && m.Data2 < 64) SetTempera(-1, m.Data2);
            else if (m.Data1 == 12) Array.Clear(tempera, 0, 4);
        }
    }

    // places Blue by hand on the Tempera
    static void Touch(int cell)
    {
        FollowTempera();
        SetTempera(0, cell);
        Note(true, EmitterUtils.IndexToControlNote(cell));
    }

    static ulong[] OnGrid()
    {
        var colours = (int[])typeof(TemperaMental.Grid.GridManager).GetField("cellColours", BindingFlags.Instance | BindingFlags.NonPublic)
            .GetValue(Find<TemperaMental.Grid.GridManager>());
        var groups = new ulong[4];
        for (int i = 0; i < 64; i++) if (colours[i] >= 0) groups[colours[i]] |= 1UL << i;
        return groups;
    }

    // the grid and the Tempera both show these emitters and no others
    static string Shown(string when, params (int, int)[] cells)
    {
        FollowTempera();
        string wanted = Describe(Groups(cells)), grid = Describe(OnGrid()), device = Describe(tempera);
        return Check(grid == wanted && device == wanted, $"{when}: {wanted}" + (grid == wanted ? "" : $", but the grid shows {grid}") + (device == wanted ? "" : $", but the Tempera shows {device}"));
    }

    static void WaitUntil(long time)
    {
        while (Stopwatch.GetTimestamp() < time)
        {
            Thread.Sleep(5);
            PumpOnce();
        }
    }

    // frames 1 to 6, each with an emitter of its own, (colour, cell): Red@18, Yellow@40, Green@50, Red@60, Yellow@2, Green@4
    static readonly (int, int)[] own = { (1, 18), (2, 40), (3, 50), (1, 60), (2, 2), (3, 4) };

    // records with frame 1 showing; eventTick gives frame 2 an event of its own, Yellow@41
    static void ArmTake(RecordMode mode, RecordTrigger trigger, bool isOnBeat, int eventTick = -1, bool isPressed = true)
    {
        SetFrames(own.Select((o, i) => new FrameSnapshot(Groups(o), i == 1 && eventTick >= 0 ? new[] { FrameEvent.Place(eventTick, 2, 41) } : null)).ToArray());
        SetRecorder(mode, trigger, RecordStartState.Clear, 0, isOnBeat);
        Wait(60);
        if (isPressed) Find<MidiRecorder>().ToggleRecord();
        if (trigger != RecordTrigger.Now) Wait(60);
    }

    static void EndTake()
    {
        if (Find<MidiRecorder>().State != RecordState.Idle) Find<MidiRecorder>().ToggleRecord();
        Wait(20);
        StopAll();
    }

    // whatever redraws the frame during a take (a beat, a note written into it, the frame's own events) leaves what's been
    // played on the Tempera on the grid, and the app leaves a touch on the Tempera for the beat it's recorded in
    public static string GridWhileRecording()
    {
        var sb = new StringBuilder();
        var recorder = Find<MidiRecorder>();
        var sequencer = Find<FrameSequenceManager>();
        var frames = Find<FrameManager>();

        recorder.SetCountIn(0);
        Array.Clear(tempera, 0, 4);
        Drain();
        Find<MidiOutputScheduler>().EnqueueClearAll();
        Note(true, 96);

        foreach (RecordMode mode in new[] { RecordMode.Replace, RecordMode.Overdub })
        {
            bool isReplace = mode == RecordMode.Replace;

            // what shows in frame n (1-based) with these touches: Overdub plays the frame's own emitter too
            (int, int)[] With(int n, params int[] touched) =>
                touched.Select(c => (0, c)).Concat(isReplace ? new (int, int)[0] : new[] { own[n - 1] }).ToArray();

            // the touch begins the take where it's pressed
            ArmTake(mode, RecordTrigger.Touch, false);
            Touch(10);
            Wait(40);
            sb.Append(Shown($"{mode}, begun by a touch, 40 ms after it", With(1, 10)));
            Wait(350);
            sb.Append(Shown("  at the end of its beat", With(1, 10)));
            Wait(200);
            sb.Append(Shown("  in the next beat", isReplace ? With(2, 10) : With(2)));
            string first = Describe(frames.GetFrameSnapshot(1));
            sb.Append(Check(first.Contains("Blue@10"), "  recorded in frame 1: " + first));
            EndTake();
            sb.Append(Shown("  stopped: frame 1 as it starts", isReplace ? new (int, int)[0] : new[] { own[0] }));

            // the touch waits for the next beat
            ArmTake(mode, RecordTrigger.Touch, true);
            long beat = NextBeat();
            WaitUntil(beat + Ticks(350));
            Touch(10);
            WaitUntil(beat + Ticks(560));
            sb.Append(Shown($"{mode}, begun on the beat after the touch, 60 ms into it", With(1, 10)));
            WaitUntil(beat + Ticks(900));
            sb.Append(Shown("  at the end of that beat", With(1, 10)));
            EndTake();

            // a touch 2 ms after a beat of a take that's running, before the app has drawn that beat's frame
            ArmTake(mode, RecordTrigger.Now, false);
            Wait(200);
            beat = NextBeat();
            WaitUntil(beat - Ticks(10));
            while (Stopwatch.GetTimestamp() < beat + Ticks(2)) Thread.SpinWait(10);
            Touch(11);
            PumpOnce();
            sb.Append(Shown($"{mode}, touched 2 ms after a beat, at once", With(2, 11)));
            WaitUntil(beat + Ticks(400));
            sb.Append(Shown("  at the end of that beat", With(2, 11)));

            // a note played after a touch, and let go
            beat += Ticks(500);
            WaitUntil(beat + Ticks(100));
            Touch(12);
            WaitUntil(beat + Ticks(200));
            Played(true, 1, 60);
            Wait(40);
            sb.Append(Shown($"{mode}, a note played after a touch", isReplace ? With(3, 11, 12) : With(3, 12)));
            Played(false, 1, 60);
            Wait(40);
            sb.Append(Shown("  and let go", isReplace ? With(3, 11, 12) : With(3, 12)));
            EndTake();

            // Quantise moves a touch to the next beat: it's on the grid at once, and stays on the Tempera over that beat
            ArmTake(mode, RecordTrigger.Now, false);
            recorder.SetQuantise(48);
            Wait(200);
            beat = NextBeat();
            WaitUntil(beat + Ticks(430));
            Touch(13);
            PumpOnce();
            sb.Append(Shown($"{mode}, a touch that Quantise moves to the next beat, at once", With(2, 13)));
            WaitUntil(beat + Ticks(560));
            sb.Append(Shown("  60 ms into that beat", With(3, 13)));
            WaitUntil(beat + Ticks(900));
            sb.Append(Shown("  at its end", With(3, 13)));
            string third = Describe(frames.GetFrameSnapshot(3));
            sb.Append(Check(isReplace ? third.Contains("Blue@13") : third == "[Green@50] {" + FrameEvent.Place(0, 0, 13) + "}", "  recorded in frame 3: " + third));
            WaitUntil(beat + Ticks(1060));
            sb.Append(Shown("  in the beat after it", isReplace ? With(4, 13) : With(4)));
            EndTake();

            // another frame chosen while a touch waits for the beat Quantise moves it to: the take ends, and that frame plays
            // as it is
            ArmTake(mode, RecordTrigger.Now, false);
            recorder.SetQuantise(48);
            Wait(200);
            beat = NextBeat();
            WaitUntil(beat + Ticks(430));
            Touch(13);
            PumpOnce();
            sequencer.SeekToFrame(4);
            Wait(60);
            sb.Append(Shown($"{mode}, another frame chosen while a touch waits for its beat", own[3]));
            sb.Append(Check(recorder.State == RecordState.Idle, "  which ends the take: " + recorder.State));
            EndTake();

            // stopped by Record with a note held: what's played shows until the next frame plays
            ArmTake(mode, RecordTrigger.Now, false, isReplace ? -1 : 72);
            Wait(200);
            beat = NextBeat();
            WaitUntil(beat + Ticks(100));
            Touch(14);
            Played(true, 1, 62);
            WaitUntil(beat + Ticks(250));
            recorder.ToggleRecord();
            Wait(40);
            sb.Append(Shown($"{mode}, Record pressed with a note held", With(2, 14)));
            WaitUntil(beat + Ticks(440));
            sb.Append(Shown("  at the end of that beat" + (isReplace ? "" : ", its own event played"), isReplace ? With(2, 14) : With(2, 14).Append((2, 41)).ToArray()));
            WaitUntil(beat + Ticks(560));
            sb.Append(Shown("  in the next beat, which plays as usual", own[2]));
            Played(false, 1, 62);
            EndTake();

            // punched in on the beat after the touch, while playing
            ArmTake(mode, RecordTrigger.Touch, true, -1, false);
            sequencer.TogglePlayPause(1);
            Wait(100);
            recorder.ToggleRecord();
            beat = NextBeat();
            WaitUntil(beat + Ticks(350));
            Touch(15);
            WaitUntil(beat + Ticks(560));
            sb.Append(Shown($"{mode}, punched in on the beat after the touch, 60 ms into it", (0, 15), own[2]));
            WaitUntil(beat + Ticks(900));
            sb.Append(Shown("  at the end of that beat", (0, 15), own[2]));
            EndTake();
        }

        // Overdub: a frame's own event after a touch
        ArmTake(RecordMode.Overdub, RecordTrigger.Now, false, 48);
        Wait(200);
        long second = NextBeat();
        WaitUntil(second + Ticks(100));
        Touch(16);
        WaitUntil(second + Ticks(200));
        sb.Append(Shown("Overdub, a touch before the frame's own event", (0, 16), own[1]));
        WaitUntil(second + Ticks(320));
        sb.Append(Shown("  and once that has played", (0, 16), own[1], (2, 41)));
        EndTake();

        // and in its own event's cell: Quantise records the touch after that event, which so isn't played over it, half way
        // through the beat or as it begins
        foreach (int tick in new[] { 48, 0 })
        {
            ArmTake(RecordMode.Overdub, RecordTrigger.Now, false, tick);
            recorder.SetQuantise(48);
            Wait(200);
            second = NextBeat();
            WaitUntil(second + Ticks(tick * 500 / 96 - 50));
            Touch(41);
            WaitUntil(second + Ticks(tick * 500 / 96 + 60));
            sb.Append(Shown($"Overdub, a touch that Quantise moves onto the frame's own event at tick {tick} in that cell, 60 ms after it", (0, 41), own[1]));
            WaitUntil(second + Ticks(450));
            sb.Append(Shown("  at the end of that beat", (0, 41), own[1]));
            string recorded = Describe(frames.GetFrameSnapshot(2));
            sb.Append(Check(recorded.EndsWith("{" + FrameEvent.Place(tick, 2, 41) + ", " + FrameEvent.Place(tick, 0, 41) + "}"), "  recorded after it: " + recorded));
            EndTake();
        }

        SetRecorder(RecordMode.Replace, RecordTrigger.Touch, RecordStartState.Clear, 0, false);
        SetFrames(new FrameSnapshot(Groups(), null));
        Wait(50);
        Drain();
        return sb.ToString();
    }

    const string UndoResult = "tm_rec_undo";

    // a take is one undo step, whatever is pressed while it runs (keys, the mouse, Record to stop it). Runs over a few
    // seconds of Unity frames with a simulated keyboard and mouse; TakeUndoPoll reports when it's done. Leave the real
    // ones alone meanwhile
    public static string TakeUndoStart()
    {
        AppDomain.CurrentDomain.SetData(UndoResult, null);
        TemperaMental.UI.Toolkit.UiRoot.Instance.StartCoroutine(TakeUndoChecks());
        return "running";
    }

    public static string TakeUndoPoll() => (string)AppDomain.CurrentDomain.GetData(UndoResult) ?? "running";

    static System.Collections.IList UndoList() => (System.Collections.IList)typeof(FrameManager).GetField("undoSteps", BindingFlags.Instance | BindingFlags.NonPublic).GetValue(Find<FrameManager>());

    static int UndoSteps() => UndoList().Count;

    static string Sequence() => string.Join(" | ", Find<FrameManager>().GetFrames().Select(f => Describe(f.GetSnapshot())));

    static UnityEngine.Vector2 OnScreen(string name)
    {
        var root = TemperaMental.UI.Toolkit.UiRoot.Instance.Root;
        var panel = root.panel;
        UnityEngine.Vector2 zero = UnityEngine.UIElements.RuntimePanelUtils.ScreenToPanel(panel, UnityEngine.Vector2.zero);
        UnityEngine.Vector2 unit = UnityEngine.UIElements.RuntimePanelUtils.ScreenToPanel(panel, UnityEngine.Vector2.one) - zero;
        UnityEngine.Vector2 at = UnityEngine.UIElements.UQueryExtensions.Q(root, name).worldBound.center;
        return new UnityEngine.Vector2((at.x - zero.x) / unit.x, UnityEngine.Screen.height - (at.y - zero.y) / unit.y);
    }

    static System.Collections.IEnumerator PressKey(UnityEngine.InputSystem.Key key)
    {
        UnityEngine.InputSystem.InputSystem.QueueStateEvent(UnityEngine.InputSystem.Keyboard.current, new UnityEngine.InputSystem.LowLevel.KeyboardState(key));
        for (int i = 0; i < 3; i++) yield return null;
        UnityEngine.InputSystem.InputSystem.QueueStateEvent(UnityEngine.InputSystem.Keyboard.current, new UnityEngine.InputSystem.LowLevel.KeyboardState());
        for (int i = 0; i < 3; i++) yield return null;
    }

    static System.Collections.IEnumerator ClickOn(string name)
    {
        var at = OnScreen(name);
        foreach (ushort buttons in new ushort[] { 0, 1, 0 })
        {
            UnityEngine.InputSystem.InputSystem.QueueStateEvent(UnityEngine.InputSystem.Mouse.current,
                new UnityEngine.InputSystem.LowLevel.MouseState { position = at, buttons = buttons });
            for (int i = 0; i < 3; i++) yield return null;
        }
    }

    static System.Collections.IEnumerator TakeUndoChecks()
    {
        var settings = UnityEngine.InputSystem.InputSystem.settings;
        var background = settings.backgroundBehavior;
        var editorInput = settings.editorInputBehaviorInPlayMode;
        settings.editorInputBehaviorInPlayMode = UnityEngine.InputSystem.InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView;
        settings.backgroundBehavior = UnityEngine.InputSystem.InputSettings.BackgroundBehavior.IgnoreFocus;

        var sb = new StringBuilder();
        var frames = Find<FrameManager>();
        var recorder = Find<MidiRecorder>();
        var sequencer = Find<FrameSequenceManager>();
        TemperaMental.UI.Toolkit.UiRoot.Instance.Press("TabRecord");
        yield return null;

        foreach (RecordMode mode in new[] { RecordMode.Replace, RecordMode.Overdub })
        {
            SetNumberedFrames(3);
            if (IsLooped() != (mode == RecordMode.Overdub)) sequencer.ToggleLooping();
            SetRecorder(mode, RecordTrigger.Now, RecordStartState.Clear, 0, true);
            yield return null;
            string before = Sequence();
            UndoList().Clear();                 // it stops growing at 100 steps, and earlier scenarios may have filled it
            int steps = UndoSteps();

            // each colour select, placement, key and click comes in its own Unity frames, over about four beats
            recorder.ToggleRecordTempera();
            for (int i = 0; i < 4; i++)
            {
                yield return new UnityEngine.WaitForSecondsRealtime(0.2f);
                Place(40 + i);
                yield return new UnityEngine.WaitForSecondsRealtime(0.1f);
                if (i == 0) yield return PressKey(UnityEngine.InputSystem.Key.Semicolon);
                if (i == 1) yield return ClickOn("GridPanel");
                if (i == 2) yield return PressKey(UnityEngine.InputSystem.Key.Quote);
            }
            Played(true, 1, 60);                // still held at the end, so stopping writes its Note Off
            yield return new UnityEngine.WaitForSecondsRealtime(0.1f);
            yield return ClickOn("RecordTransport");
            yield return new UnityEngine.WaitForSecondsRealtime(0.1f);
            Played(false, 1, 60);

            RecordState stopped = recorder.State;
            sequencer.Stop();
            sequencer.Stop();
            yield return new UnityEngine.WaitForSecondsRealtime(0.1f);

            string after = Sequence();
            int made = UndoSteps() - steps;
            sb.Append(Check(stopped == RecordState.Idle && after != before && made == 1,
                $"{mode} with keys and clicks during it, stopped by clicking Record (recorder {stopped}): {made} undo step{(made == 1 ? "" : "s")}"));
            frames.Undo();
            sb.Append(Check(Sequence() == before, "  one Undo takes it back" + (Sequence() == before ? "" : ": " + Sequence())));
            frames.Redo();
            sb.Append(Check(Sequence() == after, "  and Redo brings it back"));

            // the next change is a step of its own, without a press between
            int redone = UndoSteps();
            frames.SetRecordedFrame(1, new FrameSnapshot(Groups((3, 60)), null));
            frames.Undo();
            sb.Append(Check(Sequence() == after && UndoSteps() == redone, "  a change straight after the take is a step of its own"));
        }

        if (IsLooped()) sequencer.ToggleLooping();
        settings.backgroundBehavior = background;
        settings.editorInputBehaviorInPlayMode = editorInput;
        AppDomain.CurrentDomain.SetData(UndoResult, sb.ToString());
    }

    // the Transform page's Rec results records transform results (the old Record button's job)
    public static string Transforms()
    {
        var recorder = Find<MidiRecorder>();
        var frames = Find<FrameManager>();

        var isRecordingField = typeof(FrameManager).GetField("isRecording", BindingFlags.Instance | BindingFlags.NonPublic);
        recorder.ToggleRecordTransforms();
        bool on = (bool)isRecordingField.GetValue(frames);
        recorder.ToggleRecordTransforms();
        bool off = (bool)isRecordingField.GetValue(frames);

        recorder.SetSource(RecordSource.Tempera);
        return $"transform recording toggled on={on}, then off={!off}; recorder state {recorder.State}";
    }

    // panels while recording, and the texts on the Record page's row
    public static string UiStates()
    {
        var sb = new StringBuilder();
        var ui = Find<TemperaMental.UI.State.UIStateManager>();
        // each state's controls carry its gate class (Main.uxml); + when they're enabled
        var root = TemperaMental.UI.Toolkit.UiRoot.Instance.Root;
        string[] names = { "Device", "File", "Frame", "Transform", "Direction", "Record", "Playback", "Create", "Select", "Clock" };
        string[] gates = { "gate-device", "gate-file", "gate-frame", "gate-transform", "gate-direction", "gate-record", "gate-playback", "gate-create", "gate-select", "gate-clock" };
        string Panels() => string.Join(" ", names.Select((n, i) => n + (UnityEngine.UIElements.UQueryExtensions.Query(root, null, gates[i]).ToList().All(e => e.enabledSelf) ? "+" : "-")));

        ui.ActionOnPlaybackStateChanged(PlaybackState.Playing);
        sb.AppendLine("playing:            " + Panels());
        ui.ActionOnTemperaRecordStateChanged(RecordState.Recording);
        sb.AppendLine("recording:          " + Panels());
        ui.ActionOnTemperaRecordStateChanged(RecordState.Idle);
        ui.ActionOnPlaybackStateChanged(PlaybackState.Reset);
        sb.AppendLine("stopped:            " + Panels());

        var settings = Find<RecordSettingsManager>();
        // the Record page's Recording switches (the chosen option of each)
        string Texts() => string.Join(" | ", new[] { "Mode", "Length", "Trigger", "Start" }.Select(n =>
            n + " " + (UnityEngine.UIElements.UQueryExtensions.Q(root, "Record" + n + "Seg").Children()
                .FirstOrDefault(o => o.ClassListContains("seg-opt--on")) is UnityEngine.UIElements.TextElement t ? t.text : "none")));
        sb.AppendLine("buttons: " + Texts());
        settings.StepTrigger(); settings.StepMode(); settings.StepStartState(); settings.StepLength(); settings.StepLength();
        sb.AppendLine("stepped: " + Texts());
        // back to the defaults (not saved)
        settings.StepTrigger(); settings.StepTrigger(); settings.StepTrigger(); settings.StepMode(); settings.StepStartState(); settings.StepStartState();
        for (int i = 0; i < 6; i++) settings.StepLength();
        sb.AppendLine("restored: " + Texts());
        return sb.ToString();
    }

    static bool IsLooped() => (bool)typeof(FrameSequenceManager).GetField("isLooped", BindingFlags.Instance | BindingFlags.NonPublic).GetValue(Find<FrameSequenceManager>());

    public static string Cleanup()
    {
        Find<ClockEngine>().SetClockMode(ClockMode.Internal);
        Find<MidiOutputScheduler>().ClearOutputDevice();
        AppDomain.CurrentDomain.SetData("tm_rec_cap", null);
        return "cleaned";
    }
}
