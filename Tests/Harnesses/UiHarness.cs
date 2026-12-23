using System.Linq;
using System.Text;
using TemperaMental.Core;
using TemperaMental.Recording;
using TemperaMental.UI.Pages;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// switches pages, presses UI buttons by name (Main.uxml) and reports the shown row and page, the readouts and the
// status line
public static class UiHarness
{
    static VisualElement Root => UiRoot.Instance.Root;

    // the settings the UI buttons save, so a test can put them back
    static readonly string[] IntPrefs =
    {
        "MidiChannel", "MaxBpm", "ClockMode", "ClockSendStartStop", "TemperaControlChannel", "FollowTempera",
        "RecordSource", "RecordTrigger", "RecordMode", "RecordStartState", "RecordLength", "AppPage", "AppMode", "MainViewSurface",
        "RecordCountIn", "RecordQuantise", "MetronomeClick", "SoundLoadSends", "HoldNote", "HoldVelocity", "SoundSection",
        "SetupSection", "RecordKeepHold", "RecordTouchOnBeat", "TransformOverlap"
    };
    static readonly string[] StringPrefs = { "ClockFromDevice", "ClockToDevice", "KeysFromDevice" };

    // Compose, Play, Transform, Record, Sound or Setup, pressed on its tab
    public static string Page(string name)
    {
        if (!UiRoot.Instance.Press("Tab" + name)) return "no tab " + name;
        return "page " + name + "\n" + State();
    }

    // a button by its name in Main.uxml (e.g. ClockTo, ChannelPlus, RecordTransport), or option i of a segmented control as
    // "ClockModeSeg:2". A path (the old form) is taken by its last part.
    public static string Press(string name)
    {
        name = name.Contains("/") ? name.Substring(name.LastIndexOf('/') + 1) : name;

        if (name.Contains(":"))
        {
            string seg = name.Split(':')[0];
            int index = int.Parse(name.Split(':')[1]);
            var control = Root.Q(seg);
            if (control == null || index >= control.childCount) return "no " + name;
            if (!(control[index] is Button option) || !option.enabledInHierarchy) return "can't press " + name;
            using (var click = NavigationSubmitEvent.GetPooled())
            {
                click.target = option;
                option.SendEvent(click);
            }
            return "pressed " + name + "\n" + State();
        }

        if (!UiRoot.Instance.Press(name)) return "no (or locked) " + name;
        return "pressed " + name + "\n" + State();
    }

    // presses and releases a key (an InputSystem Key name, e.g. N or Space) through the input system, so it reaches
    // the key bindings whatever page is shown; reports the loop and playback state
    public static string Key(string name)
    {
        var keyboard = UnityEngine.InputSystem.Keyboard.current;
        if (keyboard == null) return "no keyboard";
        // "LeftShift+Digit1" holds the keys down in that order, as typed, then lets go of them all
        var keys = name.Split('+').Select(k => (UnityEngine.InputSystem.Key)System.Enum.Parse(typeof(UnityEngine.InputSystem.Key), k)).ToArray();
        for (int i = 1; i <= keys.Length; i++)
        {
            UnityEngine.InputSystem.InputSystem.QueueStateEvent(keyboard, new UnityEngine.InputSystem.LowLevel.KeyboardState(keys.Take(i).ToArray()));
            UnityEngine.InputSystem.InputSystem.Update();
        }
        UnityEngine.InputSystem.InputSystem.QueueStateEvent(keyboard, new UnityEngine.InputSystem.LowLevel.KeyboardState());
        UnityEngine.InputSystem.InputSystem.Update();

        var seq = Object.FindAnyObjectByType<TemperaMental.Midi.Playbacks.FrameSequenceManager>();
        var looped = typeof(TemperaMental.Midi.Playbacks.FrameSequenceManager)
            .GetField("isLooped", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic).GetValue(seq);
        var frames = Object.FindAnyObjectByType<TemperaMental.Frames.FrameManager>();
        var drawColour = typeof(TemperaMental.Frames.FrameManager)
            .GetField("currentEmitterId", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic).GetValue(frames);
        return $"key {name}: page {Object.FindAnyObjectByType<PageUIManager>().Page}, looped {looped}, playback {seq.State}, draw colour {drawColour}";
    }

    // places a red emitter at (2, 2) and a blue one at (0, 7), as if drawn on the grid
    public static string Draw()
    {
        var frames = Object.FindAnyObjectByType<TemperaMental.Frames.FrameManager>();
        frames.SetEmitterType(1);
        frames.AddEmitter(new Vector2Int(2, 2));
        frames.SetEmitterType(0);
        frames.AddEmitter(new Vector2Int(0, 7));
        return "drew: " + Frame() + "\ngrid: " + Grid();
    }

    // the current frame's emitters, one 64-bit mask per colour (Blue, Red, Yellow, Green)
    public static string Frame()
    {
        var frame = Object.FindAnyObjectByType<TemperaMental.Frames.FrameManager>().PublishedCurrentFrame;
        return string.Join(" ", frame.StartGroups.Select(g => g.ToString("X16")));
    }

    // the grid as drawn, top row first: . for an empty cell, B R Y G for a colour (lower case when muted)
    public static string Grid()
    {
        var grid = Root.Q("Grid");
        var sb = new StringBuilder();
        int i = 0;
        foreach (var cell in grid.Children())
        {
            Color c = cell.resolvedStyle.unityBackgroundImageTintColor;
            char ch = c.b > 0.9f && c.r < 0.1f ? 'B' : c.r > 0.9f && c.g < 0.1f ? 'R' : c.r > 0.9f && c.g > 0.8f ? 'Y' : c.g > 0.9f && c.r < 0.1f ? 'G' : '.';
            if (ch != '.' && c.a < 0.5f) ch = char.ToLower(ch);
            sb.Append(ch);
            if (++i % 8 == 0) sb.Append(' ');
        }
        return sb.ToString().Trim();
    }

    // clicks a grid cell through the same path a mouse click takes (screen position → cell → frame)
    public static string ClickCell(string xy)
    {
        int x = int.Parse(xy.Split(',')[0]), y = int.Parse(xy.Split(',')[1]);
        var cell = Root.Q($"Cell{x}{y}");
        if (cell == null) return "no cell";
        Rect bounds = cell.worldBound;
        Vector2 panelCentre = bounds.center;
        // panel → screen: the inverse of RuntimePanelUtils.ScreenToPanel, found by probing the scale
        Vector2 origin = RuntimePanelUtils.ScreenToPanel(cell.panel, Vector2.zero);
        Vector2 unit = RuntimePanelUtils.ScreenToPanel(cell.panel, Vector2.one) - origin;
        Vector2 screenTopDown = new Vector2((panelCentre.x - origin.x) / unit.x, (panelCentre.y - origin.y) / unit.y);
        Vector2 screen = new Vector2(screenTopDown.x, Screen.height - screenTopDown.y);

        var frames = Object.FindAnyObjectByType<TemperaMental.Frames.FrameEventController>();
        frames.OnMouseLeftClick(screen);
        return $"clicked cell {x},{y} at screen {screen}: " + Frame() + "\ngrid: " + Grid();
    }

    public static string Record()
    {
        Object.FindAnyObjectByType<MidiRecorder>().ToggleRecordTempera();
        return "record pressed\n" + State();
    }

    // a simulated clock source for a few seconds, on its own thread (ends by itself)
    public static string Pulses(string seconds)
    {
        var engine = Object.FindAnyObjectByType<TemperaMental.Midi.Clock.ClockEngine>();
        int count = (int)(double.Parse(seconds) * 48);
        long pulse = (long)(System.Diagnostics.Stopwatch.Frequency * (500.0 / 24) / 1000);
        new System.Threading.Thread(() =>
        {
            long next = System.Diagnostics.Stopwatch.GetTimestamp() + pulse;
            for (int i = 0; i < count; i++)
            {
                while (System.Diagnostics.Stopwatch.GetTimestamp() < next) System.Threading.Thread.Sleep(1);
                engine.ReceiveExternal(new TemperaMental.Midi.Core.MidiMessageData(System.Diagnostics.Stopwatch.GetTimestamp(), TemperaMental.Midi.Core.MidiMessageKind.TimingClock));
                next += pulse;
            }
        }) { IsBackground = true }.Start();
        return "sending " + count + " pulses";
    }

    public static string Play()
    {
        var seq = Object.FindAnyObjectByType<TemperaMental.Midi.Playbacks.FrameSequenceManager>();
        seq.TogglePlayPause(Object.FindAnyObjectByType<TemperaMental.Frames.FrameManager>().GetCurrentFrameNumber());
        return "play pressed, " + seq.State;
    }

    public static string StopPlayback()
    {
        var seq = Object.FindAnyObjectByType<TemperaMental.Midi.Playbacks.FrameSequenceManager>();
        seq.Stop(); seq.Stop();
        return "stopped, " + seq.State;
    }

    // what Record (the transport's), the Record page's Status and Rec results show
    public static string RecordColour()
    {
        string Classes(string n) => string.Join(" ", Root.Query(n).ToList().SelectMany(e => e.GetClasses()).Where(c => c.Contains("--")).Distinct());
        string Chosen(string n) => Root.Q(n)?.Children().FirstOrDefault(o => o.ClassListContains("seg-opt--on")) is TextElement t ? t.text : "none";
        return $"transport [{Classes("RecordTransport")}] status {Text("RecordStatusTitle")}, rec results {Chosen("RecResultsSeg")}";
    }

    // the saved settings, as "Key=value;..." to hand back to RestorePrefs, or "none"
    public static string Prefs()
    {
        var parts = IntPrefs.Where(PlayerPrefs.HasKey).Select(k => k + "=" + PlayerPrefs.GetInt(k))
            .Concat(StringPrefs.Where(PlayerPrefs.HasKey).Select(k => k + "=s:" + PlayerPrefs.GetString(k)));
        return string.Join(";", parts.DefaultIfEmpty("none"));
    }

    // puts back the settings from Prefs; keys missing from it are deleted
    public static string RestorePrefs(string saved)
    {
        var values = saved.Split(';').Where(p => p.Contains("=")).ToDictionary(p => p.Split('=')[0], p => p.Substring(p.IndexOf('=') + 1));
        var keys = IntPrefs.Concat(StringPrefs).ToList();
        // a text that isn't from Prefs (an error, say) has none of the keys, and would cost all the settings
        if (saved != "none" && !keys.Any(values.ContainsKey)) throw new System.ArgumentException("Not what Prefs returned: " + saved);
        foreach (var key in keys)
        {
            if (!values.TryGetValue(key, out var value)) PlayerPrefs.DeleteKey(key);
            else if (value.StartsWith("s:")) PlayerPrefs.SetString(key, value.Substring(2));
            else PlayerPrefs.SetInt(key, int.Parse(value));
        }
        PlayerPrefs.Save();
        return "restored: " + Prefs();
    }

    public static string Text(string name) => Root.Q(name) is TextElement t ? t.text : "?";

    // one element as "Name:text [on] (locked)"
    static string Describe(VisualElement e)
    {
        string text = e is TextElement t && !string.IsNullOrEmpty(t.text) ? t.text
            : string.Join(" ", e.Query<Label>().ToList().Select(l => l.text));
        bool isOn = e.GetClasses().Any(c => c.EndsWith("--on") || c.EndsWith("--rec") || c.EndsWith("--selected"));
        return $"{e.name}:{text.Trim()}{(isOn ? " [on]" : "")}{(e.enabledInHierarchy ? "" : " (locked)")}";
    }

    public static string State()
    {
        var sb = new StringBuilder();
        var pages = Object.FindAnyObjectByType<PageUIManager>();
        string page = pages.Page.ToString();
        sb.AppendLine("page " + page);

        // Play, Transform and Record have no row: their settings are switches in their sections
        var row = Root.Q("Row" + page);
        sb.AppendLine("row: " + (row == null ? "none" : string.Join(" | ", row.Query<Button>().ToList().Where(b => !string.IsNullOrEmpty(b.name)).Select(Describe))));

        var body = Root.Q("Page" + page);
        var buttons = body.Query<Button>().ToList().Where(b => !string.IsNullOrEmpty(b.name) && b.resolvedStyle.display != DisplayStyle.None && b.layout.width > 0);
        sb.AppendLine("page: " + string.Join(" | ", buttons.Take(40).Select(Describe)));

        var segs = body.Query(className: "seg").ToList().Where(s => !string.IsNullOrEmpty(s.name) && s.layout.width > 0);
        sb.AppendLine("switches: " + string.Join(" | ", segs.Select(s =>
            s.name + "=" + string.Join("/", s.Children().Where(o => o.ClassListContains("seg-opt--on")).Select(o => ((TextElement)o).text))
            + (s.enabledInHierarchy ? "" : " (locked)"))));

        // menus: Clock to / from, Keys from, Setup › Ports' In and Out
        var menus = body.Query<DropdownField>().ToList().Where(m => !string.IsNullOrEmpty(m.name) && m.layout.width > 0);
        sb.AppendLine("menus: " + string.Join(" | ", menus.Select(m => m.name + "=" + m.value + (m.enabledInHierarchy ? "" : " (locked)"))));

        sb.AppendLine("readouts: " + string.Join(" | ", Enumerable.Range(0, 4).Select(i => Text("ReadoutLabel" + i) + " " + Text("ReadoutValue" + i))));
        sb.AppendLine("transport: " + string.Join(" | ", new[] { "PlayPause", "Stop", "RecordTransport", "Hold" }.Select(n => Describe(Root.Q(n)))));
        sb.AppendLine("status: [" + Text("ClockStatus") + "] [" + Text("SoundStatus") + "] [" + Text("RecordStatus") + "]  message: " + Text("Message"));
        return sb.ToString();
    }
}
