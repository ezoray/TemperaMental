using System.Linq;
using System.Reflection;
using System.Text;
using TemperaMental.Core;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Recording;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// The Record page's voice round (2026-12-03): the Voice section (Hold, Note, Keep in take, Keys from), the voice
// check in Status, Touch starts and Count-in dimming with the trigger, and Click ticking while armed. Run
// RecordTestHarness Setup first (a fake output, so the transport and Hold are ready), UiHarness Prefs before and
// RestorePrefs after: the switches save at once. Entries that need Unity frames in between are split (Arm, then
// Beats twice a second or so apart).
public static class VoiceHarness
{
    static VisualElement Root => UiRoot.Instance.Root;

    static T Find<T>() where T : Object => Object.FindAnyObjectByType<T>();

    static string Chosen(string seg) =>
        Root.Q(seg)?.Children().FirstOrDefault(o => o.ClassListContains("seg-opt--on")) is TextElement t ? t.text : "none";

    static string Enabled(string name) => Root.Q(name) is VisualElement e ? (e.enabledInHierarchy ? "+" : "-") : "?";

    static string Text(string name) => Root.Q(name) is TextElement t ? t.text : "?";

    static object Field(object owner, string name) =>
        owner.GetType().GetField(name, BindingFlags.Instance | BindingFlags.NonPublic).GetValue(owner);

    static bool Press(string seg, int index)
    {
        var control = Root.Q(seg);
        if (control == null || index >= control.childCount || !(control[index] is Button option) || !option.enabledInHierarchy) return false;
        using (var click = NavigationSubmitEvent.GetPooled())
        {
            click.target = option;
            option.SendEvent(click);
        }
        return true;
    }

    // the switches: what each trigger enables, Hold, Keep in take and Touch starts (pressed, saved, passed on)
    public static string Switches()
    {
        UiRoot.Instance.Press("TabRecord");
        var sb = new StringBuilder();
        var recorder = Find<MidiRecorder>();
        string[] triggers = { "Start", "Touch", "Either", "Now" };

        int was = PlayerPrefs.GetInt("RecordTrigger", 2);
        for (int i = 0; i < 4; i++)
        {
            Press("RecordTriggerSeg", i);
            sb.AppendLine($"trigger {triggers[i]}: Count-in {Enabled("CountInField")} Touch starts {Enabled("TouchStartField")}");
        }
        Press("RecordTriggerSeg", was);

        sb.AppendLine($"Hold: switch {Chosen("HoldSeg")} ({Enabled("HoldSeg")})");
        Press("HoldSeg", 1);
        sb.AppendLine($"Hold pressed On: switch {Chosen("HoldSeg")}, transport [{string.Join(" ", Root.Q("Hold").GetClasses().Where(c => c.Contains("--")))}], holding {Field(Find<HoldNoteManager>(), "isHolding")}");
        UiRoot.Instance.Press("HoldNoteUp");
        sb.AppendLine($"Note +: {Text("HoldNoteValue")}");
        UiRoot.Instance.Press("HoldNoteDown");
        sb.AppendLine($"Note -: {Text("HoldNoteValue")}");

        Press("KeepHoldSeg", 0);
        sb.AppendLine($"Keep in take Off: switch {Chosen("KeepHoldSeg")}, pref {PlayerPrefs.GetInt("RecordKeepHold", -1)}, recorder {Field(recorder, "isKeepHold")}");
        Press("KeepHoldSeg", 1);
        sb.AppendLine($"Keep in take On: switch {Chosen("KeepHoldSeg")}, pref {PlayerPrefs.GetInt("RecordKeepHold", -1)}, recorder {Field(recorder, "isKeepHold")}");

        Press("RecordTriggerSeg", 1);
        Press("TouchStartSeg", 1);
        sb.AppendLine($"At the press: switch {Chosen("TouchStartSeg")}, pref {PlayerPrefs.GetInt("RecordTouchOnBeat", -1)}, recorder {Field(recorder, "isTouchOnBeat")}");
        Press("TouchStartSeg", 0);
        sb.AppendLine($"On the beat: switch {Chosen("TouchStartSeg")}, pref {PlayerPrefs.GetInt("RecordTouchOnBeat", -1)}, recorder {Field(recorder, "isTouchOnBeat")}");

        var keysFrom = Root.Q<DropdownField>("KeysFrom");
        sb.AppendLine($"Keys from: {keysFrom.value} of [{string.Join(", ", keysFrom.choices)}]");
        return sb.ToString();
    }

    // Status's voice check (it's refreshed from Update, so read it in a later run than the change)
    public static string Check() => $"{Text("CheckVoiceMark")} {Text("CheckVoiceText")}";

    // a key from Keys from held (as if played), for Check
    public static string KeyOn() { Find<KeysThruManager>().Play(true, 64, 90, System.Diagnostics.Stopwatch.GetTimestamp()); return "E4 on"; }

    public static string KeyOff() { Find<KeysThruManager>().Play(false, 64, 0, System.Diagnostics.Stopwatch.GetTimestamp()); return "E4 off"; }

    public static string HoldOff() { Press("HoldSeg", 0); return "Hold " + Chosen("HoldSeg"); }

    // Click on and armed for a touch, stopped: the metronome should tick on the clock's beats
    public static string Arm()
    {
        Press("ClickSeg", 1);
        Press("RecordTriggerSeg", 1);
        var recorder = Find<MidiRecorder>();
        if (recorder.State == RecordState.Idle) recorder.ToggleRecordTempera();
        return $"click {Chosen("ClickSeg")}, recorder {recorder.State}, title {Text("RecordStatusTitle")}";
    }

    public static string Beats()
    {
        var metronome = Find<MetronomeManager>();
        string dots = string.Concat(Enumerable.Range(0, 4).Select(i => Root.Q("BeatDot" + i).ClassListContains("beat-dot--lit") ? "o" : "."));
        return $"last beat {metronome.LastBeat} at {metronome.LastBeatTime:F2} (now {Time.unscaledTime:F2}), dots {dots}";
    }

    public static string Disarm()
    {
        var recorder = Find<MidiRecorder>();
        if (recorder.State != RecordState.Idle) recorder.ToggleRecordTempera();
        Press("ClickSeg", 0);
        return $"recorder {recorder.State}, click {Chosen("ClickSeg")}";
    }
}
