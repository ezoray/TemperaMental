using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Interaction;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Grid;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.IO;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Midi.Transforms;
using TemperaMental.Recording;
using TemperaMental.Settings;
using TemperaMental.Transforms;
using TemperaMental.UI.Toolkit;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// Play-mode checks for Overlap, the Transform page's switch for what becomes of an emitter that lands on another
// colour's: Delete, Under or Over. Prints PASS / FAIL. A fake output device records what the app sends.
//   Setup, Moves, Lanes, Patterns, Edits, Files, Sends, Switch, PunchIn, then RunStart and RunCheck (2 s later),
//   PlayStart and PlayCheck (2 s later), MarksStart and MarksCheck (1 s later), Cleanup
// Cells are written as a colour's initial and the Tempera's cell number (column * 8 + row from the top), so R10 is Red in
// the second column, third row. A frame is what shows, then what's covered after a slash: "B18 / R18".
public static class OverlapHarness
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

    const string Initials = "BRYG";
    const string SentKey = "tm_ov_sent", OverlapKey = "tm_ov_was", PlayedKey = "tm_ov_played", HookedKey = "tm_ov_hooked";
    const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>();
    static TransformManager Manager => Find<TransformManager>();
    static FrameManager Frames => Find<FrameManager>();
    static VisualElement Root => UiRoot.Instance.Root;
    static bool[] TwoLanes => EmitterSettingsManager.CurrentTwoLanes;

    static string Check(bool pass, string what) => (pass ? "PASS " : "FAIL ") + what + "\n";
    static string CheckSame(string got, string expected, string what) =>
        got == expected ? "PASS " + what + "\n" : $"FAIL {what}: got [{got}], expected [{expected}]\n";

    static FieldInfo FieldOf(object target, string name)
    {
        for (Type type = target.GetType(); type != null; type = type.BaseType)
        {
            var field = type.GetField(name, Any | BindingFlags.DeclaredOnly);
            if (field != null) return field;
        }
        throw new Exception("no field " + name + " on " + target.GetType());
    }
    static object Get(object target, string name) => FieldOf(target, name).GetValue(target);
    static void Set(object target, string name, object value) => FieldOf(target, name).SetValue(target, value);

    // --- frames as text ---

    static ulong[] Groups(string cells)
    {
        var groups = new ulong[4];
        foreach (string cell in cells.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries))
            groups[Initials.IndexOf(cell[0])] |= 1UL << int.Parse(cell.Substring(1));
        return groups;
    }

    static string Cells(ulong[] groups)
    {
        var list = new List<string>();
        for (int i = 0; i < 64; i++)
            for (int c = 0; c < 4; c++)
                if ((groups[c] >> i & 1) != 0) list.Add($"{Initials[c]}{i}");
        return list.Count == 0 ? "empty" : string.Join(" ", list);
    }

    static string Text(FrameSnapshot frame) => Cells(frame.StartGroups) + (frame.Covered.IsAny ? " / " + Cells(frame.Covered.Groups) : "");

    static FrameSnapshot Drawn(string cells, params FrameEvent[] events) => new FrameSnapshot(Groups(cells), events);

    static string Now => Text(Frames.GetCurrentFrameSnapshot());

    static void SetFrames(params FrameSnapshot[] frames) => Frames.SetFrames(frames.Select(f => new Frame(f)).ToList());

    static Vector2Int Position(int cell) => EmitterUtils.IndexToPosition((byte)cell);

    // --- the transforms, driven directly so no clock or page is involved ---

    static TransformBaseService Service(TransformType type) => ((List<TransformBaseService>)Get(Manager, "transformServices"))[(int)type];

    const string Arrows = "^v<>";

    // "R>" is a colour (or several) with its directions, moving together: Simple mode. "each R> B</2" gives each colour
    // its own, with the beats between its steps: Individual mode. Returns the arrows in order, for presses
    static List<(int colour, int direction)> SetUp(TransformBaseService service, string spec, bool isLatched, bool isWrapping)
    {
        bool isIndividual = spec.StartsWith("each ");
        object simple = Get(service, "simpleModeState"), each = Get(service, "individualModeState");
        Set(service, "transformMode", isIndividual ? TransformMode.Individual : TransformMode.Simple);
        Set(service, "currentModeState", isIndividual ? each : simple);
        Set(service, "isLatched", isLatched);
        Set(service, "tickCounter", 0);
        if (service is ShiftTransformService shift) shift.Wrap = isWrapping;

        var emitters = (IList)Get(each, "emitters");
        foreach (TransformEmitter emitter in emitters) { emitter.CurrentDirections = TransformDirections.None; emitter.Rate = 1; }

        var presses = new List<(int, int)>();
        foreach (string token in spec.Replace("each ", "").Split(' '))
        {
            string[] parts = token.Split('/');
            int colours = 0, directions = 0, last = 0;
            foreach (char c in parts[0])
            {
                if (Initials.IndexOf(c) >= 0) colours |= 1 << (last = Initials.IndexOf(c));
                else { directions |= 1 << Arrows.IndexOf(c); presses.Add((last, Arrows.IndexOf(c))); }
            }

            var moved = isIndividual ? (TransformEmitter)emitters[last] : (TransformEmitter)Get(simple, "emitter");
            moved.CurrentDirections = isLatched ? (TransformDirections)directions : TransformDirections.None;
            moved.Rate = parts.Length > 1 ? int.Parse(parts[1]) : 1;
            if (isIndividual) Set(each, "selectedEmitter", last);
            else Set(simple, "activeEmitters", (TransformActiveEmitters)colours);
        }
        return presses;
    }

    static FrameSnapshot pressed;

    static FrameSnapshot Beat(TransformBaseService service, FrameSnapshot frame, TransformOverlap overlap) =>
        service.TickAndCheck() ? service.TransformLatched(frame, overlap) : frame;

    static FrameSnapshot Press(TransformBaseService service, FrameSnapshot frame, int direction, TransformOverlap overlap)
    {
        pressed = null;
        service.HandleDirectionChange(frame, direction, overlap);
        return pressed ?? frame;
    }

    // runs `body` with the manager switched off (no beats from the clock, and presses don't reach the frames), then puts
    // the lanes and the transforms back as they were
    static string Directly(Action<StringBuilder> body)
    {
        var sb = new StringBuilder();
        var manager = Manager;
        var services = ((List<TransformBaseService>)Get(manager, "transformServices")).ToArray();
        var lanesWere = (bool[])TwoLanes.Clone();
        Action<FrameSnapshot> onPressed = frame => pressed = frame;

        manager.enabled = false;
        foreach (var service in services) service.OnEmittersTransformed += onPressed;
        try
        {
            for (int i = 0; i < 4; i++) TwoLanes[i] = false;
            body(sb);
        }
        finally
        {
            foreach (var service in services) service.OnEmittersTransformed -= onPressed;
            for (int i = 0; i < 4; i++) TwoLanes[i] = lanesWere[i];
            foreach (var service in services)
            {
                if ((TransformMode)Get(service, "transformMode") == TransformMode.Individual) service.ChangeTransformMode();
                service.ResetTransform();
                if (service is ShiftTransformService shift) shift.Wrap = false;
            }
            manager.enabled = true;
            manager.ResetTransforms();
        }
        return sb.ToString();
    }

    // one case, by latched beats, by presses or both: the frames after each step, separated by ";"
    static string Case(string what, TransformType type, TransformOverlap overlap, string spec, string start, string expected,
        string ways = "both", bool isWrapping = true)
    {
        string[] steps = expected.Split(';').Select(s => s.Trim()).ToArray();
        string result = "";
        foreach (bool isLatched in new[] { true, false })
        {
            if (ways == (isLatched ? "pressed" : "latched")) continue;

            TransformBaseService service = Service(type);
            var presses = SetUp(service, spec, isLatched, isWrapping);
            FrameSnapshot now = Drawn(start);
            var got = new List<string>();
            for (int i = 0; i < steps.Length; i++)
            {
                if (!isLatched) Set(Get(service, "individualModeState"), "selectedEmitter", presses[i % presses.Count].colour);
                now = isLatched ? Beat(service, now, overlap) : Press(service, now, presses[i % presses.Count].direction, overlap);
                got.Add(Text(now));
            }
            result += CheckSame(string.Join("; ", got), string.Join("; ", steps), $"{overlap}, {(isLatched ? "latched" : "pressed")}: {what}");
        }
        return result;
    }

    public static string Setup()
    {
        var sent = new ConcurrentQueue<MidiMessageData>();
        AppDomain.CurrentDomain.SetData(SentKey, sent);
        // -1 when the setting has never been saved
        AppDomain.CurrentDomain.SetData(OverlapKey, PlayerPrefs.GetInt("TransformOverlap", -1));

        Find<MidiOutputScheduler>().SetOutputDevice(new CapturingDevice(sent));
        Find<ClockEventController>().ActionOnClockRoutingChanged(new ClockRouting(null, ClockDestination.SameAsOut, null, true));
        Find<ClockEngine>().SetClockMode(ClockMode.Internal);
        Find<MidiTempoManager>().SetBpm(10);
        Find<ClockEngine>().SetBpm(10);
        Thread.Sleep(60);
        Drain();
        return "ready";
    }

    static string Drain()
    {
        var sent = (ConcurrentQueue<MidiMessageData>)AppDomain.CurrentDomain.GetData(SentKey);
        var list = new List<string>();
        while (sent.TryDequeue(out var m)) list.Add(m.Kind == MidiMessageKind.ControlChange ? $"CC{m.Data1}={m.Data2}" : m.Kind.ToString());
        return string.Join(" ", list);
    }

    // --- the rules, case by case ---

    public static string Moves() => Directly(sb =>
    {
        const TransformOverlap delete = TransformOverlap.Delete, under = TransformOverlap.Under, over = TransformOverlap.Over;

        sb.Append(Case("Red onto Blue is deleted", TransformType.Shift, delete, "R>", "R10 B18", "B18; B18"));
        sb.Append(Case("Red goes under Blue and comes out", TransformType.Shift, under, "R>", "R10 B18", "B18 / R18; B18 R26"));
        sb.Append(Case("Red goes over Blue, which shows again", TransformType.Shift, over, "R>", "R10 B18", "R18 / B18; B18 R26"));

        // three colours in one cell, each on its own way
        const string three = "each R> Yv";
        sb.Append(Case("three meet in a cell and part", TransformType.Shift, under, three, "R10 Y17 B18", "B18 / R18 Y18; B18 Y19 R26", "latched"));
        sb.Append(Case("three meet in a cell and part", TransformType.Shift, over, three, "R10 Y17 B18", "R18 / B18 Y18; B18 Y19 R26", "latched"));

        // two on the move meet: Blue, Red, Yellow, Green from front to back, whichever way round Overlap is
        foreach (TransformOverlap overlap in new[] { under, over })
        {
            sb.Append(Case("two that move meet in the middle", TransformType.Shift, overlap, "each R> B<", "R10 B26", "B18 / R18; B10 R26", "latched"));
            sb.Append(Case("neighbours trade places", TransformType.Shift, overlap, "each R> B<", "R10 B18", "B10 R18", "latched"));
            sb.Append(Case("off the edge with Wrap off, a covered one too", TransformType.Shift, overlap, "R>", "R50 R58 B58",
                overlap == under ? "B58 / R58; B58" : "R58 / B58; B58", isWrapping: false));
            sb.Append(Case("round the edge with Wrap on", TransformType.Shift, overlap, "R>", "R58 B2", overlap == under ? "B2 / R2; B2 R10" : "R2 / B2; B2 R10"));
            sb.Append(Case("different rates", TransformType.Shift, overlap, "each R> B>/2", "R10 B18",
                overlap == under ? "B18 / R18; B26 / R26; B26 R34" : "R18 / B18; R26 / B26; B26 R34", "latched"));
        }

        // the covered one moves while the one over it stays
        sb.Append(Case("the covered one moves out from behind", TransformType.Shift, over, "each R> Bv", "R10 B18", "R18 / B18; R18 B19", "pressed"));

        sb.Append(Case("flipped onto another and back", TransformType.Flip, under, "R>", "R0 B56", "B56 / R56; R0 B56"));
        sb.Append(Case("flipped both ways at once", TransformType.Flip, over, "R>v", "R0 B63", "R63 / B63; R0 B63", "latched"));
        sb.Append(Case("turned onto another and on", TransformType.Rotate, under, "R>", "R0 B56", "B56 / R56; B56 R63; R7 B56; R0 B56"));
        sb.Append(Case("turned the other way", TransformType.Rotate, over, "R<", "R0 B7", "R7 / B7; B7 R63"));

        // Swap: a covered emitter changes colour with the rest
        TransformBaseService swap = Service(TransformType.Swap);
        FrameSnapshot covered = CoveredRed();
        sb.Append(CheckSame(Text(covered), "B18 / R18", "a frame with Red under Blue to start from"));
        SetUp(swap, "BRYG>", false, true);
        FrameSnapshot swapped = Press(swap, covered, 0, under);
        sb.Append(CheckSame(Text(swapped), "G18 / R18", "Swap Up (Blue and Green): the one in front changes, the covered Red stays"));
        sb.Append(CheckSame(Text(Press(swap, covered, 1, over)), "B18 / Y18", "Swap Down (Red and Yellow): the covered one changes"));
        FrameSnapshot round = covered;
        for (int i = 0; i < 4; i++) round = Press(swap, round, 3, under);
        sb.Append(CheckSame(Text(round), "B18 / R18", "Swap Right four times comes back round"));

        // left over when Delete is chosen: the next change takes them, a step that changes nothing doesn't
        TransformBaseService shift = Service(TransformType.Shift);
        SetUp(shift, "Y>", false, true);
        sb.Append(CheckSame(Text(Press(shift, covered, 3, delete)), "B18 / R18", "Delete: a press that moves nothing leaves the covered one"));
        SetUp(shift, "B>", false, true);
        sb.Append(CheckSame(Text(Press(shift, covered, 3, delete)), "B26", "Delete: the next change deletes the covered one"));

        // Random goes by what shows
        TransformBaseService random = Service(TransformType.Random);
        SetUp(random, "BRYG>", false, true);
        Set(random, "random", new System.Random(5));
        Set(random, "targetOffset", 4);
        FrameSnapshot more = Press(random, covered, 3, under);
        sb.Append(Check(EmitterUtils.GetEmitterCount(more.StartGroups) == 5 && Cells(more.Covered.Groups) == "R18" && (more.StartGroups[0] >> 18 & 1) != 0,
            "Random adds four in empty cells and leaves the covered one: " + Text(more)));
        Set(random, "targetOffset", 5);
        sb.Append(CheckSame(Text(Press(random, more, 2, under)), "empty", "Random takes away the last emitter, and the covered one with it"));
        var slider = (RandomTransformService)random;
        FrameSnapshot full = slider.SetEmitterCount(covered, 64, under);
        sb.Append(Check(EmitterUtils.GetEmitterCount(full.StartGroups) == 64 && Cells(full.Covered.Groups) == "R18", "the Random slider at 64 fills the grid and leaves the covered one"));
        sb.Append(CheckSame(Text(slider.SetEmitterCount(covered, 0, under)), "empty", "the Random slider at 0 empties the frame"));
        sb.Append(Check(!slider.SetEmitterCount(covered, 9, delete).Covered.IsAny, "with Delete, the Random slider drops the covered one"));
        sb.Append(CheckSame(Text(slider.SetEmitterCount(covered, 1, delete)), "B18 / R18", "unless it changes nothing"));
    });

    // Red under Blue in cell 18, as Shift leaves it
    static FrameSnapshot CoveredRed()
    {
        TransformBaseService shift = Service(TransformType.Shift);
        SetUp(shift, "R>", true, true);
        return Beat(shift, Drawn("R10 B18"), TransformOverlap.Under);
    }

    // --- 2-Lane ---

    public static string Lanes() => Directly(sb =>
    {
        TwoLanes[0] = true;   // Blue's: columns 1 and 2, cells 0 to 15
        foreach (TransformOverlap overlap in new[] { TransformOverlap.Under, TransformOverlap.Over })
        {
            sb.Append(Case("Red crosses Blue's lane in Blue and comes out Red", TransformType.Shift, overlap, "R<", "R16",
                "B8 / R8; B0 / R0; R56"));
            sb.Append(Case("Red meets a Blue emitter in Blue's lane", TransformType.Shift, overlap, "R<", "R16 B8", "B8 / R8; B0 B8 / R0; B8 R56"));
            sb.Append(Case("turned into the lane and out again", TransformType.Rotate, overlap, "R<", "R56", "B0 / R0; B7 / R7; R63; R56"));
        }
        sb.Append(Case("with Delete, Red turns Blue for good, as ever", TransformType.Shift, TransformOverlap.Delete, "R<", "R16", "B8; B8", "pressed"));

        // Swap changes nothing in a lane, whatever colour the emitters there are
        TransformBaseService shift = Service(TransformType.Shift), swap = Service(TransformType.Swap);
        SetUp(shift, "R<", true, true);
        FrameSnapshot inLane = Beat(shift, Drawn("R16 Y40"), TransformOverlap.Under);
        sb.Append(CheckSame(Text(inLane), "B8 Y40 / R8", "Red in Blue's lane, Yellow outside it"));
        SetUp(swap, "BRYG>", false, true);
        FrameSnapshot swapped = Press(swap, inLane, 1, TransformOverlap.Under);
        sb.Append(CheckSame(Text(swapped), "B8 R40 / R8", "Swap Down changes Yellow outside the lane, not Red inside it"));

        // one that was there before 2-Lane was switched on is treated the same way from the next step on, moved or not
        SetUp(shift, "R>", true, true);
        sb.Append(CheckSame(Text(Beat(shift, Drawn("G3 R40"), TransformOverlap.Under)), "B3 R48 / G3", "a Green emitter left in Blue's lane shows in Blue and keeps its own colour"));

        // a lane switched off while an emitter is in it: it's still Red
        TwoLanes[0] = false;
        SetUp(shift, "R<", true, true);
        sb.Append(CheckSame(Text(Beat(shift, inLane, TransformOverlap.Under)), "R0 Y40", "with the lane switched off, its next step shows it in its own colour"));
    });

    // --- thousands of random patterns ---

    // every colour's own emitters, showing or not
    static ulong[] Own(FrameSnapshot frame)
    {
        ulong[] front = frame.Covered.GetFront(frame.StartGroups);
        return Enumerable.Range(0, 4).Select(c => front[c] | frame.Covered.Behind[c]).ToArray();
    }

    static int Bits(ulong mask) { int n = 0; for (; mask != 0; mask &= mask - 1) n++; return n; }

    static ulong[] RandomPattern(System.Random r, bool isDrawn)
    {
        var groups = new ulong[4];
        double density = new[] { 0.05, 0.15, 0.4, 0.7, 1 }[r.Next(5)];
        for (int cell = 0; cell < 64; cell++)
        {
            if (r.NextDouble() >= density) continue;
            int lane = cell / 16;
            // drawn emitters take the colour of a lane that's on
            groups[isDrawn && TwoLanes[lane] ? lane : r.Next(4)] |= 1UL << cell;
        }
        return groups;
    }

    static FrameEvent[] RandomEvents(System.Random r)
    {
        var list = new List<FrameEvent>();
        for (int i = r.Next(4) == 0 ? r.Next(1, 7) : 0; i > 0; i--)
        {
            int tick = r.Next(96);
            list.Add(r.Next(3) switch { 0 => FrameEvent.Place(tick, r.Next(4), r.Next(64)), 1 => FrameEvent.Remove(tick, r.Next(64)), _ => FrameEvent.Select(tick, r.Next(4)) });
        }
        return list.OrderBy(e => e.Tick).ToArray();
    }

    // a random spec for SetUp, with directions the transform can repeat
    static string RandomSpec(System.Random r, TransformType type, bool isIndividual, bool isMixedRates)
    {
        string Directions()
        {
            string d = r.Next(5) == 0 ? "" : r.Next(2) == 0 ? "<" : ">";
            if ((type == TransformType.Shift || type == TransformType.Flip) && (d == "" || r.Next(3) == 0)) d += r.Next(2) == 0 ? "^" : "v";
            return d == "" ? ">" : d;
        }
        string Rate() => isMixedRates ? "/" + new[] { 1, 2, 4 }[r.Next(3)] : "";

        if (!isIndividual)
        {
            int colours = r.Next(1, 16);
            return string.Concat(Initials.Where((_, i) => (colours & 1 << i) != 0)) + Directions();
        }
        var tokens = new List<string>();
        for (int c = 0; c < 4; c++) if (r.Next(3) != 0) tokens.Add(Initials[c] + Directions() + Rate());
        return "each " + (tokens.Count == 0 ? "R>" : string.Join(" ", tokens));
    }

    public static string Patterns() => Directly(sb =>
    {
        var types = new[] { TransformType.Shift, TransformType.Flip, TransformType.Rotate, TransformType.Swap };
        var wrong = new Dictionary<string, (int count, string first)>();
        void Expect(string rule, bool isTrue, Func<string> example)
        {
            if (!wrong.TryGetValue(rule, out var seen)) seen = (0, "");
            wrong[rule] = isTrue ? seen : (seen.count + 1, seen.count == 0 ? example() : seen.first);
        }

        const string first = "Under's first step from a drawn pattern shows what Delete's does, timed changes too";
        const string kept = "no emitter is lost with Wrap on, or turns into another colour";
        const string back = "every pattern comes back exactly as it was when its moves have gone round";
        const string single = "one colour shows in a cell, and only where something shows is anything covered";
        const string order = "where a mover meets one that stays, Under shows the one that stays and Over the mover";
        const string shared = "a step never changes the frame it was given";
        int firsts = 0, runs = 0, steps = 0, met = 0;

        for (int n = 0; n < 6000; n++)
        {
            var r = new System.Random(4000 + n);
            for (int i = 0; i < 4; i++) TwoLanes[i] = r.Next(4) == 0;
            TransformType type = types[r.Next(4)];
            bool isIndividual = type != TransformType.Swap && r.Next(2) == 0, isWrapping = r.Next(4) != 0;
            string spec = RandomSpec(r, type, isIndividual, false);
            var frame = new FrameSnapshot(RandomPattern(r, true), RandomEvents(r));
            TransformBaseService service = Service(type);

            SetUp(service, spec, true, isWrapping);
            FrameSnapshot deleted = Beat(service, frame, TransformOverlap.Delete);
            SetUp(service, spec, true, isWrapping);
            FrameSnapshot under = Beat(service, frame, TransformOverlap.Under);
            firsts++;
            Expect(first, Cells(deleted.StartGroups) == Cells(under.StartGroups) && FrameEvent.AreSame(deleted.Events, under.Events),
                () => $"{type} {spec} lanes {string.Concat(TwoLanes.Select(l => l ? 1 : 0))} from {Text(frame)}: Delete {Cells(deleted.StartGroups)}, Under {Cells(under.StartGroups)}");
        }

        for (int n = 0; n < 2400; n++)
        {
            var r = new System.Random(20000 + n);
            for (int i = 0; i < 4; i++) TwoLanes[i] = r.Next(4) == 0;
            TransformType type = types[r.Next(4)];
            TransformOverlap overlap = n % 2 == 0 ? TransformOverlap.Under : TransformOverlap.Over;
            bool isIndividual = type != TransformType.Swap && r.Next(2) == 0, isMixed = isIndividual && r.Next(2) == 0;
            string spec = RandomSpec(r, type, isIndividual, isMixed);
            TransformBaseService service = Service(type);
            var start = new FrameSnapshot(RandomPattern(r, true), null);
            string startText = Text(start);
            // 8 cells round, 2 flips, 4 turns; 12 takes in every cycle Swap can make
            int length = (type == TransformType.Shift ? 8 : type == TransformType.Flip ? 2 : type == TransformType.Rotate ? 4 : 12) * (isMixed ? 4 : 1);

            SetUp(service, spec, true, true);
            runs++;
            int[] counts = Own(start).Select(Bits).ToArray();
            FrameSnapshot now = start;
            string Where(int step) => $"{overlap} {type} {spec} lanes {string.Concat(TwoLanes.Select(l => l ? 1 : 0))} step {step} from {startText}: {Text(now)}";

            for (int step = 1; step <= length; step++)
            {
                FrameSnapshot before = now;
                string beforeText = Text(before);
                now = Beat(service, before, overlap);
                steps++;
                int at = step;
                Expect(shared, Text(before) == beforeText, () => Where(at));

                ulong[] own = Own(now), shown = now.StartGroups, covered = now.Covered.Groups;
                int[] have = own.Select(Bits).ToArray();
                Expect(kept, type == TransformType.Swap ? have.Sum() == counts.Sum() : have.SequenceEqual(counts), () => Where(at));

                ulong any = 0;
                bool isSingle = true;
                for (int c = 0; c < 4; c++) { isSingle &= (any & shown[c]) == 0; any |= shown[c]; }
                for (int c = 0; c < 4; c++) isSingle &= (covered[c] & ~any) == 0 && (covered[c] & shown[c]) == 0;
                Expect(single, isSingle, () => Where(at));

                if (type == TransformType.Swap) continue;

                var directions = (TransformDirections[])Get(service, "stepDirections");
                ulong stayed = 0, moved = 0;
                for (int c = 0; c < 4; c++) if (directions[c] == TransformDirections.None) stayed |= own[c]; else moved |= own[c];
                ulong[] front = now.Covered.GetFront(shown);
                ulong frontStayed = 0;
                for (int c = 0; c < 4; c++) if (directions[c] == TransformDirections.None) frontStayed |= front[c];
                ulong both = stayed & moved;
                met += Bits(both);
                // a beat on which no colour moves leaves everything where it is
                if (moved != 0) Expect(order, overlap == TransformOverlap.Under ? (both & ~frontStayed) == 0 : (both & frontStayed) == 0, () => Where(at));
            }

            int last = length;
            Expect(back, Text(now) == startText, () => Where(last));
        }

        foreach (var rule in wrong) sb.Append(Check(rule.Value.count == 0, rule.Key + (rule.Value.count == 0 ? "" : $": {rule.Value.count} times not, first {rule.Value.first}")));
        sb.AppendLine($"  {firsts} first steps; {runs} runs of {steps} steps in all, in which emitters met {met} times");
    });

    // --- editing frames that have covered emitters ---

    public static string Edits()
    {
        var sb = new StringBuilder();
        FrameSnapshot covered = null;
        Directly(_ => covered = CoveredRed());
        const string start = "B18 / R18";

        void Begin(params FrameSnapshot[] frames)
        {
            SetFrames(frames.Length == 0 ? new[] { covered } : frames);
            Frames.MarkUndoStep();
        }

        Begin();
        Frames.SetEmitterType(2);
        Frames.AddEmitter(Position(18));
        sb.Append(CheckSame(Now, "Y18", "drawing over an emitter replaces it and the one it covers"));
        Frames.Undo();
        sb.Append(CheckSame(Now, start, "Undo brings both back"));
        Frames.Redo();
        sb.Append(CheckSame(Now, "Y18", "Redo takes them away again"));

        Begin();
        Frames.RemoveEmitter(Position(18));
        sb.Append(CheckSame(Now, "empty", "erasing empties the cell"));
        Frames.Undo();
        sb.Append(CheckSame(Now, start, "Undo brings both back"));

        Begin();
        Frames.SetEmitterType(0);
        Frames.AddEmitter(Position(18));
        sb.Append(CheckSame(Now, start, "drawing the colour that's already there changes nothing"));
        Frames.AddEmitter(Position(40));
        sb.Append(CheckSame(Now, "B18 B40 / R18", "drawing in another cell leaves it covered"));

        Begin();
        Frames.SetEmitterType(1);
        Frames.ClearDrawColour();
        sb.Append(CheckSame(Now, "B18", "Clear colour takes the covered Red too"));
        Begin();
        Frames.SetEmitterType(0);
        Frames.ClearDrawColour();
        sb.Append(CheckSame(Now, "R18", "Clear colour for Blue shows the Red it covered"));
        Frames.Undo();
        sb.Append(CheckSame(Now, start, "Undo brings Blue back over it"));

        Begin();
        Frames.DuplicateFrame();
        sb.Append(CheckSame($"{Frames.PublishedSequence.Length}: {string.Join("; ", Frames.PublishedSequence.Select(Text))}", $"2: {start}; {start}", "Duplicate keeps it"));
        Frames.InsertFrame();
        sb.Append(CheckSame(Now, "empty", "a new frame has none"));
        Frames.GoToSelectedFrame(1);
        Frames.CopyFrame();
        Frames.GoToSelectedFrame(3);
        Frames.PasteOntoFrame();
        sb.Append(CheckSame(Now, start, "Copy and Paste keep it"));
        Frames.ClearFrame();
        sb.Append(CheckSame(Now, "empty", "Clear frame clears it"));
        Frames.MoveFrame(-1);
        sb.Append(CheckSame(string.Join("; ", Frames.PublishedSequence.Select(Text)), $"{start}; empty; {start}", "moving frames leaves each its own"));

        FrameSnapshot[] take = Frames.PublishedSequence;
        SetFrames(Drawn("G1"));
        Frames.RestoreTake(take, 0, "a take");
        sb.Append(CheckSame(Now, start, "a take keeps it"));

        Begin();
        Frames.AddEmitterFromTempera(Position(18), 3);
        sb.Append(CheckSame(Now, "G18", "an emitter placed on the Tempera replaces both"));
        Begin();
        Frames.RemoveEmitterFromTempera(Position(18));
        sb.Append(CheckSame(Now, "empty", "one removed on the Tempera empties the cell"));

        // through the page's own path: presses, then Rec results
        TransformManager manager = Manager;
        TransformOverlap was = manager.Overlap;
        manager.SetOverlap(TransformOverlap.Under);
        manager.SetTransformType(TransformType.Shift);
        foreach (int colour in new[] { 0, 2, 3 }) manager.SelectEmitter(colour);   // Red alone takes part
        SetFrames(Drawn("R10 B18"));
        Frames.MarkUndoStep();
        manager.HandleDirectionChange(Frames.GetCurrentFrameSnapshot(), 3);
        sb.Append(CheckSame(Now, start, "a press on the page"));
        Frames.Undo();
        sb.Append(CheckSame(Now, "R10 B18", "Undo takes the step back"));
        Frames.ToggleRecording();
        for (int i = 0; i < 2; i++) manager.HandleDirectionChange(Frames.GetCurrentFrameSnapshot(), 3);
        Frames.ToggleRecording();
        sb.Append(CheckSame(string.Join("; ", Frames.PublishedSequence.Select(Text)), $"R10 B18; {start}; B18 R26", "Rec results keeps each step's covered emitters in its frame"));
        manager.ResetTransforms();
        manager.SetOverlap(was);
        SetFrames(Drawn(""));
        return sb.ToString();
    }

    // --- files ---

    static MidiFile Reread(MidiFile file, MidiFileFormat format)
    {
        using (var stream = new MemoryStream())
        {
            file.Write(stream, format);
            using (var copy = new MemoryStream(stream.ToArray())) return MidiFile.Read(copy);
        }
    }

    static List<string> EventsOf(MidiFile file) => file.GetTimedEvents().Select(t => $"{t.Time} " + (t.Event is MarkerEvent m ? m.Text
        : t.Event is ControlChangeEvent cc ? $"CC{cc.ControlNumber}={cc.ControlValue}" : t.Event.ToString())).ToList();

    public static string Files() => FilesDirectly() + LoadAndAppend();

    // as Load and Append do once their dialog has given a file
    static string LoadAndAppend()
    {
        var sb = new StringBuilder();
        FrameSnapshot red = null;
        Directly(_ => red = CoveredRed());
        MidiFile file = Reread(Find<MidiTransformService>().FromFramesToMidiFile(new[] { new Frame(red), new Frame(Drawn("G3")) }, 10), MidiFileFormat.SingleTrack);
        var manager = Find<MidiFileManager>();
        string All() => string.Join("; ", Frames.PublishedSequence.Select(Text));

        SetFrames(Drawn("Y1"));
        manager.ApplyMidiFile(file, false);
        sb.Append(CheckSame(All(), "B18 / R18; G3", "Load keeps covered emitters"));
        manager.ApplyMidiFile(file, true);
        sb.Append(CheckSame(All(), "B18 / R18; G3; B18 / R18; G3", "Append does too"));
        SetFrames(Drawn(""));
        return sb.ToString();
    }

    static string FilesDirectly() => Directly(sb =>
    {
        var files = Find<MidiTransformService>();

        // random frames a few steps into a transform, some with timed changes and some in lanes
        var frames = new List<Frame>();
        for (int n = 0; n < 60; n++)
        {
            var r = new System.Random(600 + n);
            for (int i = 0; i < 4; i++) TwoLanes[i] = r.Next(3) == 0;
            var now = new FrameSnapshot(RandomPattern(r, true), RandomEvents(r));
            TransformBaseService shift = Service(TransformType.Shift);
            SetUp(shift, RandomSpec(r, TransformType.Shift, true, false), true, true);
            for (int i = r.Next(5); i > 0; i--) now = Beat(shift, now, n % 2 == 0 ? TransformOverlap.Under : TransformOverlap.Over);
            frames.Add(new Frame(now));
        }
        for (int i = 0; i < 4; i++) TwoLanes[i] = false;

        MidiFile saved = Reread(files.FromFramesToMidiFile(frames, 120), MidiFileFormat.SingleTrack);
        List<Frame> loaded = files.FromMidiFileToFrames(saved);
        int same = loaded.Where((f, i) => f.GetSnapshot().HasSameContent(frames[i].GetSnapshot())).Count();
        int withCovered = frames.Count(f => f.Covered.IsAny);
        sb.Append(Check(loaded.Count == frames.Count && same == frames.Count, $"saved and loaded, {same} of {frames.Count} frames are the same ({withCovered} with covered emitters)"));

        // a loaded frame goes on as the original would have
        TransformBaseService flip = Service(TransformType.Flip);
        SetUp(flip, "each R> B>", true, true);
        int agree = frames.Where((f, i) => Beat(flip, f.GetSnapshot(), TransformOverlap.Under).HasSameContent(Beat(flip, loaded[i].GetSnapshot(), TransformOverlap.Under))).Count();
        sb.Append(Check(agree == frames.Count, $"and their next step is the same too ({agree})"));

        // the marker is all that's added: what the file plays is the same
        var plain = frames.Select(f => { var g = new Frame(new FrameSnapshot(f.GetEmitterGroups(), f.GetSnapshot().Events)); return g; }).ToList();
        List<string> withMarkers = EventsOf(saved), without = EventsOf(Reread(files.FromFramesToMidiFile(plain, 120), MidiFileFormat.SingleTrack));
        int markers = withMarkers.Count(e => e.Contains(" COVERED_EMITTERS_"));
        sb.Append(Check(markers == withCovered && withMarkers.Where(e => !e.Contains(" COVERED_EMITTERS_")).SequenceEqual(without),
            $"a frame with covered emitters has one marker more ({markers}), and nothing else in the file differs"));

        FrameSnapshot red = CoveredRed();
        string marker = EventsOf(files.FromFramesToMidiFile(new[] { new Frame(red) }, 120)).FirstOrDefault(e => e.Contains("COVERED"));
        sb.Append(CheckSame(marker, "0 COVERED_EMITTERS_18BR", "Red under Blue is written front to back"));

        // markers and CCs in tracks of their own, as a DAW may save them
        List<Frame> split = files.FromMidiFileToFrames(Reread(files.FromFramesToMidiFile(new[] { new Frame(red), new Frame(Drawn("G3")), new Frame(red) }, 120), MidiFileFormat.MultiTrack));
        sb.Append(CheckSame(string.Join("; ", split.Select(f => Text(f.GetSnapshot()))), "B18 / R18; G3; B18 / R18", "read from separate tracks too"));

        // a marker that doesn't fit the frame, or isn't one
        string Load(string cells, string text)
        {
            MidiFile file = files.FromFramesToMidiFile(new[] { new Frame(Drawn(cells)) }, 120);
            TrackChunk track = file.GetTrackChunks().First();
            int at = track.Events.ToList().FindIndex(e => e is MarkerEvent m && m.Text == "END_SEQ");
            track.Events.Insert(at, new MarkerEvent("COVERED_EMITTERS_" + text));
            return Text(files.FromMidiFileToFrames(Reread(file, MidiFileFormat.SingleTrack))[0].GetSnapshot());
        }
        sb.Append(CheckSame(Load("B18 G40", "18BRY_40GB"), "B18 G40 / R18 Y18 B40", "several cells and colours"));
        sb.Append(CheckSame(Load("B18", "18GR"), "B18", "one that shows another colour than it says is left out"));
        sb.Append(CheckSame(Load("B8", "8R"), "B8 / R8", "unless the cell is in a lane of the colour that shows"));
        sb.Append(CheckSame(Load("B18 G40", "18BB_64BR_-1BR_BR_18_18BX__40GR"), "B18 G40 / R40", "nonsense is left out and the rest is read"));
        sb.Append(CheckSame(Load("B18", ""), "B18", "an empty one is nothing"));
        sb.Append(CheckSame(Load("", "18BR"), "empty", "nothing is covered in an empty cell"));
    });

    // --- what the Tempera gets ---

    public static string Sends()
    {
        var sb = new StringBuilder();
        TransformManager manager = Manager;
        TransformOverlap was = manager.Overlap;
        manager.SetTransformType(TransformType.Shift);
        foreach (int colour in new[] { 0, 2, 3 }) manager.SelectEmitter(colour);

        string Step(int direction = 3)
        {
            Thread.Sleep(40);
            Drain();
            manager.HandleDirectionChange(Frames.GetCurrentFrameSnapshot(), direction);
            Thread.Sleep(80);
            return Drain();
        }

        manager.SetOverlap(TransformOverlap.Under);
        SetFrames(Drawn("R10 B18"));
        sb.Append(CheckSame(Step(), "CC10=1 CC12=10", "Under: going behind only takes Red off the old cell"));
        sb.Append(CheckSame(Step(), "CC10=1 CC11=26", "Under: it's placed again when it comes out"));

        manager.SetOverlap(TransformOverlap.Over);
        SetFrames(Drawn("R10 B18"));
        sb.Append(CheckSame(Step(), "CC10=1 CC12=10 CC11=18", "Over: Red takes Blue's cell"));
        sb.Append(CheckSame(Step(), "CC10=0 CC11=18 CC10=1 CC11=26", "Over: Blue is placed again as Red moves on"));

        manager.ResetTransforms();
        manager.SetOverlap(was);
        SetFrames(Drawn(""));
        Thread.Sleep(60);
        Drain();
        return sb.ToString();
    }

    // --- the switch, its key, its tooltips and the hint ---

    static string TextOf(string name) => Root.Q(name) is TextElement t ? t.text : "?";

    static string Lit => string.Join("/", Root.Q("OverlapSeg").Children().Where(o => o.ClassListContains("seg-opt--on")).Select(o => ((TextElement)o).text));

    static void PressSeg(string name, int option)
    {
        var button = (Button)Root.Q(name)[option];
        using (var click = NavigationSubmitEvent.GetPooled()) { click.target = button; button.SendEvent(click); }
    }

    static void Key(params UnityEngine.InputSystem.Key[] keys)
    {
        var keyboard = UnityEngine.InputSystem.Keyboard.current;
        UnityEngine.InputSystem.InputSystem.QueueStateEvent(keyboard, new UnityEngine.InputSystem.LowLevel.KeyboardState(keys));
        UnityEngine.InputSystem.InputSystem.Update();
        UnityEngine.InputSystem.InputSystem.QueueStateEvent(keyboard, new UnityEngine.InputSystem.LowLevel.KeyboardState());
        UnityEngine.InputSystem.InputSystem.Update();
    }

    public static string Switch()
    {
        var sb = new StringBuilder();
        TransformManager manager = Manager;
        manager.SetTransformType(TransformType.Shift);
        UiRoot.Instance.Press("TabTransform");

        var options = Root.Q("OverlapSeg").Children().Select(o => ((TextElement)o).text).ToArray();
        sb.Append(CheckSame(string.Join("/", options), "Delete/Under/Over", "the switch's options"));
        for (int i = 2; i >= 0; i--)
        {
            PressSeg("OverlapSeg", i);
            sb.Append(CheckSame($"{Lit} {manager.Overlap} {PlayerPrefs.GetInt("TransformOverlap", -1)}", $"{options[i]} {options[i]} {i}", $"{options[i]} is chosen, lit and saved"));
        }
        foreach (string next in new[] { "Under", "Over", "Delete", "Under" })
        {
            Key(UnityEngine.InputSystem.Key.I);
            sb.Append(CheckSame(Lit, next, "the I key steps to " + next));
        }
        Key(UnityEngine.InputSystem.Key.LeftShift, UnityEngine.InputSystem.Key.I);
        sb.Append(CheckSame(Lit, "Under", "Shift+I does nothing"));

        UiRoot.Instance.Press("TransformReset");
        PressSeg("OverlapSeg", 2);
        UiRoot.Instance.Press("TransformReset");
        sb.Append(CheckSame($"{Lit} {manager.Overlap}", "Over Over", "Reset all leaves it alone, as it does Mode"));

        MethodInfo tip = typeof(UiRoot).GetMethod("TooltipText", Any);
        string[] tips = Root.Q("OverlapSeg").Children().Select(o => (string)tip.Invoke(UiRoot.Instance, new object[] { o })).ToArray();
        sb.Append(CheckSame(string.Join(" | ", tips), "An emitter that lands on another is deleted   ·   I | An emitter that lands on another goes under it   ·   I | "
            + "An emitter that lands on another goes over it   ·   I", "each option's tooltip says what it does, with the key"));

        // the hint
        FrameSnapshot one = null, two = null;
        Directly(_ =>
        {
            one = CoveredRed();
            TransformBaseService shift = Service(TransformType.Shift);
            SetUp(shift, "R>", true, true);
            two = Beat(shift, Drawn("R10 R11 B18 B19"), TransformOverlap.Under);
        });
        const string press = "Press a direction to Shift once. ";
        PressSeg("OverlapSeg", 1);
        SetFrames(Drawn("R10 B18"));
        sb.Append(CheckSame(TextOf("TransformHint"), press + "Latch makes it repeat at the rate while stopped.", "the hint with nothing covered"));
        SetFrames(one);
        sb.Append(CheckSame(TextOf("TransformHint"), press + "1 covered emitter shows again when the way is clear.", "the hint with one covered"));
        SetFrames(two);
        sb.Append(CheckSame(TextOf("TransformHint"), press + "2 covered emitters show again when the way is clear.", "the hint with two"));
        PressSeg("OverlapSeg", 0);
        sb.Append(CheckSame(TextOf("TransformHint"), press + "With Overlap at Delete, the next change deletes the 2 covered emitters.", "the hint with Delete chosen"));
        Frames.RemoveEmitter(Position(18));
        sb.Append(CheckSame(TextOf("TransformHint"), press + "With Overlap at Delete, the next change deletes the 1 covered emitter.", "and after one is erased"));
        Frames.RemoveEmitter(Position(19));
        sb.Append(CheckSame(TextOf("TransformHint"), press + "Latch makes it repeat at the rate while stopped.", "and after both are"));

        SetFrames(Drawn(""));
        return sb.ToString();
    }

    // --- recording into a frame that has covered emitters ---

    static void Pump(double ms)
    {
        long end = Stopwatch.GetTimestamp() + (long)(ms * Stopwatch.Frequency / 1000);
        while (Stopwatch.GetTimestamp() < end)
        {
            Thread.Sleep(5);
            foreach (object target in new object[] { Find<MidiRecorder>(), Find<FrameSequenceManager>(), Find<ClockEngine>() })
                target.GetType().GetMethod("Update", Any).Invoke(target, null);
        }
    }

    // punched in part way through frame 1's beat, which keeps what it began with; frame 2 is recorded afresh
    public static string PunchIn()
    {
        FrameSnapshot covered = null;
        Directly(_ => covered = CoveredRed());
        var sequencer = Find<FrameSequenceManager>();
        var recorder = Find<MidiRecorder>();
        recorder.SetTouchOnBeat(false);
        recorder.SetSource(RecordSource.Tempera);
        recorder.SetMode(RecordMode.Replace);
        recorder.SetTrigger(RecordTrigger.Touch);
        recorder.SetStartState(RecordStartState.Clear);
        recorder.SetLength(0);
        Find<MidiTempoManager>().SetBpm(120);
        SetFrames(covered, covered);
        Frames.GoToSelectedFrame(1);

        sequencer.TogglePlayPause(1);
        Pump(60);
        recorder.ToggleRecord();
        Pump(100);
        Find<TemperaControlDecoder>().Decode(new MidiMessageData(Stopwatch.GetTimestamp(), MidiMessageKind.NoteOn, 15, EmitterUtils.IndexToControlNote(40), 100));
        Pump(500);
        sequencer.Stop();
        sequencer.Stop();
        Pump(50);

        FrameSnapshot[] all = Frames.PublishedSequence;
        string result = CheckSame($"{Text(all[0])}, {all[0].Events.Count(e => e.Type == FrameEventType.Place)} placed", "B18 / R18, 1 placed", "punching in keeps the first frame's covered emitters")
            + Check(!all[1].Covered.IsAny && (all[1].StartGroups[0] >> 18 & 1) != 0, "the next recorded frame has only what the Tempera showed: " + Text(all[1]));
        Find<MidiTempoManager>().SetBpm(10);
        SetFrames(Drawn(""));
        return result;
    }

    // --- latched, on the running clock ---

    static void Listen()
    {
        AppDomain.CurrentDomain.SetData(PlayedKey, new List<string>());
        if (AppDomain.CurrentDomain.GetData(HookedKey) != null) return;
        AppDomain.CurrentDomain.SetData(HookedKey, true);
        void Hook(object owner, string field) => ((UnityEngine.Events.UnityEvent<FrameDetail>)Get(owner, field)).AddListener(d =>
            ((List<string>)AppDomain.CurrentDomain.GetData(PlayedKey))?.Add($"{d.FrameNumber}: {Cells(d.EmitterGroups)} / {Cells(d.Covered.Groups)}"));
        Hook(Find<FrameSequenceManager>(), "onPlaybackEmittersChanged");
        Hook(Frames, "onFrameChanged");
    }

    // what was shown since Listen, without the same frame twice running
    static List<string> Heard()
    {
        var seen = (List<string>)AppDomain.CurrentDomain.GetData(PlayedKey);
        AppDomain.CurrentDomain.SetData(PlayedKey, null);
        return seen.Where((s, i) => i == 0 || seen[i - 1] != s).ToList();
    }

    const string RunCells = "R10 R12 R40 B18 B26 B44 Y34 G20 G28", RunSpec = "each R> B</2 Gv";

    // Red right and Green down every beat, Blue left every second one, all under way at once at 300 BPM
    public static string RunStart()
    {
        TransformManager manager = Manager;
        manager.SetOverlap(TransformOverlap.Over);
        manager.SetTransformType(TransformType.Shift);
        Find<MidiTempoManager>().SetBpm(300);
        SetFrames(Drawn(RunCells));
        Thread.Sleep(60);
        Drain();
        Listen();

        // no beat comes in between these
        lock (Get(manager, "transformLock"))
        {
            manager.ChangeCurrentTransformMode();
            manager.ToggleWrapping();
            manager.ToggleLatching();
            foreach (var (colour, direction, rate) in new[] { (1, 3, 1), (0, 2, 2), (3, 1, 1) })
            {
                manager.SelectEmitter(colour);
                manager.SetTransformRate(rate);
                manager.HandleDirectionChange(Frames.GetCurrentFrameSnapshot(), direction);
            }
        }
        return "running";
    }

    public static string RunCheck()
    {
        TransformManager manager = Manager;
        manager.UnlatchTransforms();
        // this call holds Unity's loop up while beats go on: what they left for the next Update
        typeof(TransformManager).GetMethod("Update", Any).Invoke(manager, null);
        string onScreen = Now;
        var seen = Heard();
        Thread.Sleep(60);
        string sent = Drain();
        manager.ChangeCurrentTransformMode();
        manager.ToggleWrapping();
        Find<MidiTempoManager>().SetBpm(10);

        var expected = new List<string>();
        Directly(_ =>
        {
            TransformBaseService shift = Service(TransformType.Shift);
            SetUp(shift, RunSpec, true, true);
            FrameSnapshot now = Drawn(RunCells);
            while (expected.Count < seen.Count)
            {
                now = Beat(shift, now, TransformOverlap.Over);
                expected.Add($"1: {Cells(now.StartGroups)} / {Cells(now.Covered.Groups)}");
            }
        });

        // what the Tempera shows after everything sent, starting from the frame it had
        ulong[] device = Groups(RunCells);
        int selected = 0;
        foreach (string message in sent.Split(' '))
        {
            int value = int.Parse(message.Substring(5));
            if (message.StartsWith("CC10")) selected = value;
            for (int c = 0; c < 4 && !message.StartsWith("CC10"); c++) device[c] &= ~(1UL << value);
            if (message.StartsWith("CC11")) device[selected] |= 1UL << value;
        }

        string result = Check(seen.Count >= 6 && seen.SequenceEqual(expected), $"{seen.Count} latched beats on the running clock are the steps worked out one by one"
                + (seen.SequenceEqual(expected) ? "" : $": got [{string.Join("; ", seen)}], expected [{string.Join("; ", expected)}]"))
            + Check(seen.Any(s => !s.EndsWith("/ empty")), "with emitters covered on the way")
            + CheckSame(Cells(device), onScreen.Split(new[] { " / " }, StringSplitOptions.None)[0], "the Tempera ends on what the grid shows");
        SetFrames(Drawn(""));
        return result;
    }

    // --- covered emitters while playing ---

    // two frames at 120 BPM, each with Red under Blue in cell 18. In the first, Yellow comes in elsewhere at tick 24 and
    // Blue is taken off cell 18 at tick 60, while nothing happens in the second
    public static string PlayStart()
    {
        FrameSnapshot covered = null;
        Directly(_ => covered = CoveredRed());
        SetFrames(new FrameSnapshot(covered.StartGroups, new[] { FrameEvent.Place(24, 2, 40), FrameEvent.Remove(60, 18) }, covered.Covered), covered);
        Frames.GoToSelectedFrame(1);
        Find<MidiTempoManager>().SetBpm(120);

        Listen();
        Find<FrameSequenceManager>().TogglePlayPause(1);
        return "playing";
    }

    public static string PlayCheck()
    {
        // the end of playback raises the last frame again
        string result = CheckSame(string.Join("; ", Heard()), "1: B18 / R18; 1: B18 Y40 / R18; 1: Y40 / empty; 2: B18 / R18",
            "while playing, a covered emitter stays through a change elsewhere, goes when its own cell changes, and is back at the next frame");
        Find<MidiTempoManager>().SetBpm(10);
        SetFrames(Drawn(""));
        return result;
    }

    // --- the small brackets that mark covered emitters ---

    // frame 1: one, two and three covered in a cell. Frame 2: in Blue's 2-Lane lane
    public static string MarksStart()
    {
        UiRoot.Instance.Press("TabTransform");
        Directly(_ =>
        {
            TransformBaseService shift = Service(TransformType.Shift);
            SetUp(shift, "each R> Yv G^", true, true);
            // B18 has Red from the left; B34 Red and Yellow; B50 Red, Yellow from above and Green from below
            FrameSnapshot covering = Beat(shift, Drawn("R10 B18 R26 Y33 B34 R42 Y49 G51 B50"), TransformOverlap.Under);

            TwoLanes[0] = true;
            SetUp(shift, "R<", true, true);
            // Red goes under a Yellow that was there before the lane was on. Both show in Blue
            SetFrames(covering, Beat(shift, Drawn("Y10 R18"), TransformOverlap.Under));
        });
        return Now;
    }

    public static string MarksCheck()
    {
        var sb = new StringBuilder(CheckSame(Now, "B18 B34 B50 / R18 R34 Y34 R50 Y50 G50", "the frame"));
        VisualElement Cell(int cell) => Root.Q($"Cell{Position(cell).x}{Position(cell).y}");
        // from the outermost in
        List<VisualElement> Marks(int cell) => Cell(cell).Query(className: "covered-mark").ToList()
            .Where(m => m.resolvedStyle.display != DisplayStyle.None).ToList();
        string Colours(int cell) => string.Concat(Marks(cell).Select(m =>
        {
            Color c = m.resolvedStyle.unityBackgroundImageTintColor;
            char initial = c.b > 0.9f && c.r < 0.1f ? 'B' : c.r > 0.9f && c.g < 0.1f ? 'R' : c.r > 0.9f && c.g > 0.8f ? 'Y' : 'G';
            return c.a < 0.5f ? char.ToLower(initial) : initial;
        }));
        int Total() => Enumerable.Range(0, 64).Sum(i => Marks(i).Count);

        sb.Append(CheckSame($"{Colours(18)} {Colours(34)} {Colours(50)}, {Total()} in all", "R RY RYG, 6 in all",
            "small brackets for each covered emitter, in its colour, the next to show outermost"));
        sb.Append(Check(new[] { 18, 34, 50 }.All(i => Marks(i).All(m => m.worldBound == Cell(i).worldBound)), "each is as large as its cell, and draws its brackets inside"));

        Find<MidiOutputEventController>().OnClickMute(1);
        sb.Append(CheckSame($"{Colours(18)} {Colours(34)} {Colours(50)}", "r rY rYG", "a muted colour's are dimmed"));
        Find<MidiOutputEventController>().OnClickMute(1);
        sb.Append(CheckSame(Colours(50), "RYG", "and lit again when it isn't"));

        Frames.RemoveEmitter(Position(34));
        sb.Append(Check(Marks(34).Count == 0, "erasing a cell takes its small brackets"));

        Frames.GoToSelectedFrame(2);
        sb.Append(CheckSame($"{Now}: {Colours(10)}, {Total()} in all", "B10 / R10 Y10: YR, 2 in all",
            "in a 2-Lane lane the emitter in front has the outermost, though Red comes before Yellow elsewhere"));

        SetFrames(Drawn("R3"));
        sb.Append(Check(Total() == 0, "a frame with none covered has no small brackets"));
        SetFrames(Drawn(""));
        return sb + MarkSizes();
    }

    // the rule for where the small brackets go, against the cell's own sprite as the screen shows it, for every cell from
    // 30 to 420 pixels and those that rounding makes a pixel smaller or larger
    static string MarkSizes()
    {
        var picture = new Texture2D(2, 2);
        picture.LoadImage(File.ReadAllBytes("Assets/Runtime/Graphics/Sprites/Tilemaps/bg_cell.png"));
        bool IsDrawn(int x, int y, int w, int h) =>
            picture.GetPixel(Mathf.FloorToInt((x + 0.5f) * 64 / w), 63 - Mathf.FloorToInt((y + 0.5f) * 64 / h)).a > 0.5f;

        var faults = new List<string>();
        int cells = 0;
        for (int tenth = 300; tenth <= 4200; tenth++)
        {
            float size = tenth / 10f;
            foreach (int w in new[] { Mathf.FloorToInt(size), Mathf.CeilToInt(size) }.Distinct())
                foreach (int h in new[] { Mathf.FloorToInt(size), Mathf.CeilToInt(size) }.Distinct())
                    for (int count = 1; count <= CoveredBrackets.MaxCount; count++)
                    {
                        cells++;
                        // the free space inside the big brackets: across the middle of an upright, and down through the arms
                        int left = w / 2, right = w / 2, top = h / 2, bottom = h / 2, arms = w / 4;
                        while (!IsDrawn(left - 1, h / 2, w, h)) left--;
                        while (!IsDrawn(right, h / 2, w, h)) right++;
                        while (!IsDrawn(arms, top - 1, w, h)) top--;
                        while (!IsDrawn(arms, bottom, w, h)) bottom++;

                        int thickness = 0, gap = 0;
                        for (int place = 0; place < count; place++)
                        {
                            RectInt area = CoveredBrackets.GetArea(w, h, size, place, count, out int line, out int arm);
                            var gaps = new[] { area.xMin - left, area.yMin - top, right - area.xMax, bottom - area.yMax };
                            if (place == 0) { thickness = line; gap = gaps[0]; }
                            string why = gaps.Any(g => g != gap) || gap < 1 ? $"gaps of {string.Join(", ", gaps)}"
                                : line != thickness || line < 1 ? $"lines of {thickness} and {line}"
                                : arm * 2 >= area.width ? "arms that meet"
                                : area.height - 2 * line < line / 2f ? "no room between its arms" : null;
                            if (why != null) faults.Add($"{count} covered, number {place + 1}, in a cell of {w} x {h} ({size}): {why}");
                            left = area.xMin + line; top = area.yMin + line; right = area.xMax - line; bottom = area.yMax - line;
                        }
                    }
        }
        Object.DestroyImmediate(picture);
        return Check(faults.Count == 0, $"in {cells} cells of 30 to 420 pixels, one to three sets of small brackets are open, their lines as thick as each other, and the gaps even on all four sides"
            + (faults.Count > 0 ? $": {faults.Count} aren't, such as {faults[0]}" : ""));
    }

    public static string Cleanup()
    {
        int was = (int)AppDomain.CurrentDomain.GetData(OverlapKey);
        Manager.SetOverlap(was < 0 ? TemperaMental.Applications.Config.ConfigRegistry.Transform.DefaultOverlap : (TransformOverlap)was);
        if (was < 0) PlayerPrefs.DeleteKey("TransformOverlap");
        PlayerPrefs.Save();
        Manager.ResetTransforms();
        SetFrames(Drawn(""));
        return "Overlap back to " + (was < 0 ? "its default, unsaved" : ((TransformOverlap)was).ToString());
    }
}
