#if TM_DRIVE
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using TemperaMental.Midi.IO;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.InputSystem.UI;
using UnityEngine.UIElements;

namespace TemperaMental.Testing
{
    /// <summary>
    /// Works a build as a user does, so that Claude can run the test plan's checks (Docs/test-plan). Compiled only into
    /// drive builds (the TM_DRIVE define, set by Tests/Drive/DriveBuild.cs), never into a release, and started only by
    ///
    ///   TemperaMental.app/Contents/MacOS/TemperaMental -drive /path/to/folder
    ///
    /// The client (Tests/Drive/drive.py) writes a command as JSON into folder/in/000001.json (written elsewhere and moved
    /// in, so the names sort in order); the driver answers in folder/out/000001.json, one command at a time.
    ///
    /// Input goes in as a user's does: a mouse and a keyboard of the driver's own in the Input System, made the current
    /// ones, which the app's actions (keys, the grid's drawing, undo steps) read as they read real ones. The real devices are
    /// switched off for the run, so a hand on the Mac's own mouse can't get in the way, and the app keeps working behind
    /// other windows. Pointer events are handed to UI Toolkit directly (its input from the EventSystem only arrives while
    /// the window is in front); the EventSystem's actions are kept off the driver's mouse, so a click is never handed twice,
    /// but still read the driver's keyboard (arrows, Return), as the real keyboard would reach them.
    ///
    /// What is on screen is read back from UI Toolkit (text, elided, enabled, shown, place, colours, classes); the app's state by
    /// reflection ("Type:member.member[0]"); a picture of the window; the log. The file dialogs are answered from a list the
    /// client gives (MidiFileService.StandIn), each one noted.
    ///
    /// Commands ("cmd"; an element is named by "name", "text", "textHas", "cls", "type", with "within" another such object
    /// and "index" among the matches, or a point by "x" and "y" in the panel's units; "at": [fx, fy] picks a place inside it,
    /// "dx" / "dy" offset it):
    ///   ping; tree {within?, all?}; find {element}; click {element, button?: right, count?, mods?: ["cmd"], holdFrames?,
    ///   mouseFirst?};
    ///   move {element, frames?}; press {element, button?, mods?}; release {element?, mods?, frames?};
    ///   drag {from, to, frames?, mods?, holdFrames?, button?}; scroll {element, dy}; key {keys: ["cmd+z"], holdMs?};
    ///   hold {keys: ["shift"]} / hold {keys: []} (keys kept down between commands); type {text}; uikey {text?, keys?};
    ///   wait {frames | seconds}; get {path}; members {path}; call {path, args}; callMany {path, argsList}; shot {path};
    ///   log {since?}; dialogs {answers?: [path | null], clear?}; quit.
    /// Any command can take "watch": [element names] (and "watchFrames"): the texts they showed on every frame meanwhile.
    /// </summary>
    public class TestDriver : MonoBehaviour
    {
        string inbox, outbox;
        bool busy;
        Mouse mouse;
        Keyboard keyboard;
        Vector2 lastScreen;
        readonly HashSet<Key> held = new HashSet<Key>();

        ushort pressed;
        Vector2 lastPanel;

        List<string> watchNames;
        Dictionary<string, List<string>> watched;

        readonly Queue<string> answers = new Queue<string>();
        readonly List<string> asked = new List<string>();
        readonly List<string> log = new List<string>();
        readonly object logLock = new object();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Begin()
        {
            if (Application.isEditor) return;
            string[] arguments = Environment.GetCommandLineArgs();
            int at = Array.IndexOf(arguments, "-drive");
            if (at < 0 || at + 1 >= arguments.Length) return;
            var driver = new GameObject("TestDriver").AddComponent<TestDriver>();
            DontDestroyOnLoad(driver.gameObject);
            driver.Open(Path.GetFullPath(arguments[at + 1]));
        }

        void Open(string folder)
        {
            inbox = Path.Combine(folder, "in");
            outbox = Path.Combine(folder, "out");
            Directory.CreateDirectory(inbox);
            Directory.CreateDirectory(outbox);
            Application.logMessageReceivedThreaded += Logged;
            Application.runInBackground = true;
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus;
            mouse = InputSystem.AddDevice<Mouse>("TemperaMentalDriverMouse");
            keyboard = InputSystem.AddDevice<Keyboard>("TemperaMentalDriverKeyboard");
            var disabled = new List<InputDevice>();
            foreach (InputDevice device in InputSystem.devices.ToArray())
            {
                if (device == mouse || device == keyboard) continue;
                InputSystem.DisableDevice(device);
                disabled.Add(device);
            }
            InputSystem.onDeviceChange += (device, change) =>
            {
                if (change == InputDeviceChange.Added && device != mouse && device != keyboard) InputSystem.DisableDevice(device);
            };
            // The project-wide actions and the EventSystem's UI actions: bound to the switched-off devices (and, for the
            // EventSystem, the driver's keyboard), so the driver's mouse reaches UI Toolkit only as the events sent below.
            if (InputSystem.actions != null && disabled.Count > 0) InputSystem.actions.devices = disabled.ToArray();
            foreach (InputSystemUIInputModule module in FindObjectsByType<InputSystemUIInputModule>(FindObjectsSortMode.None))
            {
                if (module.actionsAsset == null) continue;
                var devices = new List<InputDevice>(disabled) { keyboard };
                module.actionsAsset.devices = devices.ToArray();
            }
            mouse.MakeCurrent();
            keyboard.MakeCurrent();
            MidiFileService.StandIn = AnswerDialog;
            Debug.Log("Test driver: listening in " + folder);
        }

        void OnDestroy()
        {
            Application.logMessageReceivedThreaded -= Logged;
            MidiFileService.StandIn = null;
        }

        void Logged(string message, string stack, LogType type)
        {
            lock (logLock) log.Add(type == LogType.Log ? message : type + ": " + message);
        }

        // a dialog: "open" or "save" and its title; the answer is a path, or null for Cancel
        string AnswerDialog(string kind, string title)
        {
            string answer = answers.Count > 0 ? answers.Dequeue() : null;
            asked.Add(kind + ": " + title + " -> " + (answer ?? "Cancel"));
            return answer;
        }

        void Update()
        {
            if (inbox == null) return;
            if (watchNames != null) Watch();
            if (busy) return;
            string[] waiting = Directory.GetFiles(inbox, "*.json");
            if (waiting.Length == 0) return;
            Array.Sort(waiting, StringComparer.Ordinal);
            string file = waiting[0];
            string text;
            try
            {
                text = File.ReadAllText(file);
                File.Delete(file);
            }
            catch (IOException)
            {
                return;
            }
            busy = true;
            StartCoroutine(Run(Path.GetFileName(file), text));
        }

        IEnumerator Run(string name, string text)
        {
            DriveJson result = DriveJson.NewObject();
            IEnumerator work = null;
            Exception failed = null;
            try
            {
                work = Command(DriveJson.Parse(text), result);
            }
            catch (Exception e)
            {
                failed = e;
            }
            // nested steps (yield return Frames(2)) are run here rather than by Unity, so that a failure in one is caught
            var stack = new Stack<IEnumerator>();
            if (work != null) stack.Push(work);
            while (failed == null && stack.Count > 0)
            {
                object current;
                try
                {
                    if (!stack.Peek().MoveNext())
                    {
                        stack.Pop();
                        continue;
                    }
                    current = stack.Peek().Current;
                }
                catch (Exception e)
                {
                    failed = e;
                    break;
                }
                if (current is IEnumerator inner) stack.Push(inner);
                else yield return current;
            }
            watchNames = null;
            DriveJson answer = DriveJson.NewObject();
            answer.Add("ok", DriveJson.From(failed == null));
            if (failed != null) answer.Add("error", DriveJson.From(failed.GetType().Name + ": " + failed.Message));
            answer.Add("frame", DriveJson.From((long)Time.frameCount));
            answer.Add("time", DriveJson.From(Math.Round(Time.realtimeSinceStartupAsDouble, 4)));
            answer.Add("result", result);
            string temporary = Path.Combine(outbox, name + ".tmp");
            File.WriteAllText(temporary, answer.ToJson());
            string final = Path.Combine(outbox, name);
            if (File.Exists(final)) File.Delete(final);
            File.Move(temporary, final);
            busy = false;
        }

        void Watch()
        {
            foreach (string name in watchNames)
            {
                VisualElement element = null;
                foreach (VisualElement e in Walk(Root))
                {
                    if (e.name == name && Shown(e)) { element = e; break; }
                }
                string text = element == null ? null : (TextOf(element) ?? "");
                List<string> seen = watched[name];
                if (text != null && (seen.Count == 0 || seen[seen.Count - 1] != text)) seen.Add(text);
            }
        }

        IEnumerator Command(DriveJson command, DriveJson result)
        {
            if (command["watch"] != null && command["watch"].Items.Count > 0)
            {
                watchNames = command["watch"].Items.Select(v => v.AsString()).ToList();
                watched = watchNames.ToDictionary(n => n, n => new List<string>());
                return Watching(Inner(command, result), command, result);
            }
            return Inner(command, result);
        }

        IEnumerator Watching(IEnumerator inner, DriveJson command, DriveJson result)
        {
            yield return inner;
            yield return Frames(command["watchFrames"] != null ? command["watchFrames"].AsInt() : 30);
            DriveJson all = DriveJson.NewObject();
            foreach (KeyValuePair<string, List<string>> pair in watched) all.Add(pair.Key, DriveJson.From(pair.Value));
            result.Add("watched", all);
        }

        IEnumerator Inner(DriveJson command, DriveJson result)
        {
            string cmd = Str(command, "cmd");
            switch (cmd)
            {
                case "ping": return Ping(result);
                case "tree": return Tree(command, result);
                case "find": return FindCommand(command, result);
                case "click": return Click(command, result);
                case "move": return Move(command, result);
                case "press": return Press(command, result);
                case "release": return Release(command, result);
                case "drag": return Drag(command, result);
                case "scroll": return Scroll(command, result);
                case "key": return Keys(command, result);
                case "hold": return Hold(command, result);
                case "type": return TypeText(command, result);
                case "uikey": return UiKey(command, result);
                case "wait": return Wait(command, result);
                case "get": return Get(command, result);
                case "members": return Members(command, result);
                case "call": return Call(command, result);
                case "callMany": return CallMany(command, result);
                case "shot": return Shot(command, result);
                case "log": return Log(command, result);
                case "dialogs": return Dialogs(command, result);
                case "quit": return Quit();
                default: throw new ArgumentException("no command \"" + cmd + "\"");
            }
        }

        // ---- reading the screen ----

        static UIDocument Document
        {
            get
            {
                UIDocument document = FindAnyObjectByType<UIDocument>();
                if (document == null || document.rootVisualElement == null || document.rootVisualElement.panel == null)
                    throw new InvalidOperationException("no panel yet");
                return document;
            }
        }

        static VisualElement Root => Document.rootVisualElement.panel.visualTree;

        IEnumerator Ping(DriveJson result)
        {
            VisualElement top = Root;
            result.Add("screen", Size(Screen.width, Screen.height));
            result.Add("panel", Size(top.layout.width, top.layout.height));
            result.Add("version", DriveJson.From(Application.version));
            result.Add("identifier", DriveJson.From(Application.identifier));
            yield break;
        }

        IEnumerator Tree(DriveJson command, DriveJson result)
        {
            VisualElement within = command["within"] != null ? FindOne(command["within"]) : Root;
            bool all = command["all"] != null && command["all"].AsBool();
            DriveJson list = DriveJson.NewArray();
            foreach (VisualElement element in Walk(within))
            {
                if (!all && !Shown(element)) continue;
                if (!all && string.IsNullOrEmpty(element.name) && TextOf(element) == null && !(element is Button)) continue;
                list.Add(Describe(element));
            }
            result.Add("elements", list);
            yield break;
        }

        IEnumerator FindCommand(DriveJson command, DriveJson result)
        {
            DriveJson list = DriveJson.NewArray();
            foreach (VisualElement element in Matches(command)) list.Add(Describe(element));
            result.Add("elements", list);
            yield break;
        }

        static IEnumerable<VisualElement> Walk(VisualElement from)
        {
            var stack = new Stack<VisualElement>();
            stack.Push(from);
            while (stack.Count > 0)
            {
                VisualElement element = stack.Pop();
                yield return element;
                for (int i = element.hierarchy.childCount - 1; i >= 0; i--) stack.Push(element.hierarchy[i]);
            }
        }

        static bool Shown(VisualElement element)
        {
            for (VisualElement at = element; at != null; at = at.hierarchy.parent)
            {
                IResolvedStyle style = at.resolvedStyle;
                if (style.display == DisplayStyle.None || style.visibility == Visibility.Hidden) return false;
            }
            return true;
        }

        static float Opacity(VisualElement element)
        {
            float opacity = 1;
            for (VisualElement at = element; at != null; at = at.hierarchy.parent) opacity *= at.resolvedStyle.opacity;
            return opacity;
        }

        static string TextOf(VisualElement element)
        {
            if (element is TextField field) return field.value;
            if (element is DropdownField dropdown) return dropdown.value;
            if (element is TextElement text) return string.IsNullOrEmpty(text.text) ? null : text.text;
            return null;
        }

        static bool Matches(VisualElement element, DriveJson spec)
        {
            string name = Str(spec, "name"), text = Str(spec, "text"), has = Str(spec, "textHas"), cls = Str(spec, "cls"),
                type = Str(spec, "type");
            if (name == null && text == null && has == null && cls == null && type == null) return false;
            if (name != null && element.name != name) return false;
            if (type != null && element.GetType().Name != type) return false;
            if (cls != null && !element.ClassListContains(cls)) return false;
            string own = TextOf(element);
            if (text != null && (own == null || own.Trim() != text)) return false;
            if (has != null && (own == null || own.IndexOf(has, StringComparison.OrdinalIgnoreCase) < 0)) return false;
            return true;
        }

        static List<VisualElement> Matches(DriveJson spec)
        {
            VisualElement within = spec["within"] != null ? FindOne(spec["within"]) : Root;
            bool hidden = spec["hidden"] != null && spec["hidden"].AsBool();
            var found = new List<VisualElement>();
            foreach (VisualElement element in Walk(within))
            {
                if ((hidden || Shown(element)) && Matches(element, spec)) found.Add(element);
            }
            return found;
        }

        static VisualElement FindOne(DriveJson spec)
        {
            List<VisualElement> found = Matches(spec);
            int index = spec["index"] != null ? spec["index"].AsInt() : 0;
            if (index < 0) index += found.Count;
            if (index < 0 || index >= found.Count) throw new ArgumentException("no element " + spec.ToJson() + " (" + found.Count + " match)");
            return found[index];
        }

        static DriveJson Describe(VisualElement element)
        {
            DriveJson d = DriveJson.NewObject();
            d.Add("name", DriveJson.From(element.name ?? ""));
            d.Add("type", DriveJson.From(element.GetType().Name));
            d.Add("cls", DriveJson.From(string.Join(" ", element.GetClasses())));
            string text = TextOf(element);
            if (text != null) d.Add("text", DriveJson.From(text));
            if (element is TextElement { isElided: true }) d.Add("elided", DriveJson.From(true));   // ends in "…" on screen
            if (element is DropdownField dropdown) d.Add("choices", DriveJson.From(dropdown.choices ?? new List<string>()));
            if (element is Slider slider)
            {
                d.Add("value", DriveJson.From(slider.value));
                d.Add("range", DriveJson.From(new double[] { slider.lowValue, slider.highValue }));
            }
            if (element is SliderInt sliderInt)
            {
                d.Add("value", DriveJson.From((long)sliderInt.value));
                d.Add("range", DriveJson.From(new double[] { sliderInt.lowValue, sliderInt.highValue }));
            }
            if (element is Focusable focusable && element.focusController != null)
                d.Add("focused", DriveJson.From(element.focusController.focusedElement == focusable));
            if (!string.IsNullOrEmpty(element.tooltip)) d.Add("tooltip", DriveJson.From(element.tooltip));
            d.Add("shown", DriveJson.From(Shown(element)));
            d.Add("enabled", DriveJson.From(element.enabledInHierarchy));
            d.Add("opacity", DriveJson.From(Math.Round(Opacity(element), 3)));
            Rect r = element.worldBound;
            d.Add("rect", DriveJson.From(new double[] { Math.Round(r.x, 2), Math.Round(r.y, 2), Math.Round(r.width, 2), Math.Round(r.height, 2) }));
            IResolvedStyle s = element.resolvedStyle;
            d.Add("color", DriveJson.From(Hex(s.color)));
            d.Add("bg", DriveJson.From(Hex(s.backgroundColor)));
            d.Add("tint", DriveJson.From(Hex(s.unityBackgroundImageTintColor)));
            if (s.borderTopWidth > 0 || s.borderLeftWidth > 0) d.Add("border", DriveJson.From(Hex(s.borderTopColor)));
            if (element is ScrollView scroll)
                d.Add("scroll", DriveJson.From(new double[] { Math.Round(scroll.scrollOffset.x, 2), Math.Round(scroll.scrollOffset.y, 2) }));
            d.Add("path", DriveJson.From(PathOf(element)));
            return d;
        }

        static string PathOf(VisualElement element)
        {
            var parts = new List<string>();
            for (VisualElement at = element.hierarchy.parent; at != null; at = at.hierarchy.parent)
            {
                if (!string.IsNullOrEmpty(at.name)) parts.Add(at.name);
            }
            parts.Reverse();
            return string.Join("/", parts);
        }

        static string Hex(Color c) => "#" + ColorUtility.ToHtmlStringRGBA(c).ToLowerInvariant();

        static DriveJson Size(double width, double height) =>
            DriveJson.From(new double[] { Math.Round(width, 2), Math.Round(height, 2) });

        // ---- the pointer ----

        Vector2 PanelPoint(DriveJson spec, DriveJson result, string label)
        {
            Vector2 point;
            bool named = Str(spec, "name") != null || Str(spec, "text") != null || Str(spec, "textHas") != null ||
                         Str(spec, "cls") != null || Str(spec, "type") != null;
            if (!named && spec["x"] != null && spec["y"] != null)
            {
                point = new Vector2((float)spec["x"].AsDouble(), (float)spec["y"].AsDouble());
            }
            else
            {
                VisualElement element = FindOne(spec);
                Rect r = element.worldBound;
                float fx = 0.5f, fy = 0.5f;
                if (spec["at"] != null && spec["at"].Items.Count == 2)
                {
                    fx = (float)spec["at"].Items[0].AsDouble();
                    fy = (float)spec["at"].Items[1].AsDouble();
                }
                point = new Vector2(r.x + fx * r.width, r.y + fy * r.height);
                result?.Add(label, Describe(element));
            }
            if (spec["dx"] != null) point.x += (float)spec["dx"].AsDouble();
            if (spec["dy"] != null) point.y += (float)spec["dy"].AsDouble();
            return point;
        }

        // screen pixels (from the bottom, as the Input System has them) for a point of the panel
        static Vector2 ToScreen(Vector2 panel)
        {
            // ScreenToPanel is linear (scale and offset) and takes y from the top: inverted from two points
            IPanel p = Document.rootVisualElement.panel;
            Vector2 a = RuntimePanelUtils.ScreenToPanel(p, Vector2.zero);
            Vector2 b = RuntimePanelUtils.ScreenToPanel(p, new Vector2(Screen.width, Screen.height));
            float x = (panel.x - a.x) / Mathf.Max(0.0001f, b.x - a.x) * Screen.width;
            float yFromTop = (panel.y - a.y) / Mathf.Max(0.0001f, b.y - a.y) * Screen.height;
            return new Vector2(x, Screen.height - yFromTop);
        }

        // One step of the pointer at a point of the panel: the driver's mouse is moved there (for the grid's drawing and the
        // undo steps, which read the mouse), and UI Toolkit is handed the pointer event itself.
        // UI Toolkit has it at once and the mouse only as the next frame begins; a real press comes the other way round, which
        // matters where both act on one press (PointerMouseFirst).
        void Pointer(EventType type, Vector2 panel, int button, int clicks, Vector2 scroll = default)
        {
            MoveMouse(type, panel, button, clicks, scroll);
            HandToPanel(type, panel, button, clicks, scroll);
        }

        // the same in a real press's order: the app's own actions hear of it first, then UI Toolkit in the same frame
        IEnumerator PointerMouseFirst(EventType type, Vector2 panel, int button, int clicks)
        {
            MoveMouse(type, panel, button, clicks, default);
            yield return null;
            HandToPanel(type, panel, button, clicks, default);
        }

        void MoveMouse(EventType type, Vector2 panel, int button, int clicks, Vector2 scroll)
        {
            ushort buttons = pressed;
            if (type == EventType.MouseDown) buttons |= (ushort)(1 << button);
            else if (type == EventType.MouseUp) buttons &= (ushort)~(1 << button);
            pressed = buttons;
            Vector2 screen = ToScreen(panel);
            InputSystem.QueueStateEvent(mouse, new MouseState
            {
                position = screen,
                delta = screen - lastScreen,
                buttons = buttons,
                scroll = new Vector2(scroll.x, -scroll.y),
                clickCount = (ushort)clicks
            });
            lastScreen = screen;
        }

        void HandToPanel(EventType type, Vector2 panel, int button, int clicks, Vector2 scroll)
        {
            var e = new Event
            {
                type = type,
                mousePosition = panel,
                delta = type == EventType.ScrollWheel ? scroll : panel - lastPanel,
                button = button,
                clickCount = clicks,
                modifiers = ModifiersHeld(),
                pointerType = UnityEngine.PointerType.Mouse
            };
            lastPanel = panel;
            EventBase evt;
            switch (type)
            {
                case EventType.MouseDown: evt = PointerDownEvent.GetPooled(e); break;
                case EventType.MouseUp: evt = PointerUpEvent.GetPooled(e); break;
                case EventType.ScrollWheel: evt = WheelEvent.GetPooled(e); break;
                default: evt = PointerMoveEvent.GetPooled(e); break;
            }
            using (evt)
            {
                if (type == EventType.ScrollWheel)
                {
                    VisualElement under = Root.panel.Pick(panel);
                    if (under != null)
                    {
                        evt.target = under;
                        under.SendEvent(evt);
                    }
                }
                else
                {
                    Root.SendEvent(evt);
                }
            }
        }

        EventModifiers ModifiersHeld()
        {
            EventModifiers m = EventModifiers.None;
            if (held.Contains(Key.LeftCommand)) m |= EventModifiers.Command;
            if (held.Contains(Key.LeftShift)) m |= EventModifiers.Shift;
            if (held.Contains(Key.LeftAlt)) m |= EventModifiers.Alt;
            if (held.Contains(Key.LeftCtrl)) m |= EventModifiers.Control;
            return m;
        }

        static int ButtonOf(DriveJson command)
        {
            string button = Str(command, "button");
            return button == "right" ? 1 : button == "middle" ? 2 : 0;
        }

        static IEnumerator Frames(int count)
        {
            for (int i = 0; i < count; i++) yield return null;
        }

        // the pointer from where it is to a point, over a few frames, so that what it passes sees it
        IEnumerator Glide(Vector2 to, int frames, bool dragging)
        {
            Vector2 from = lastPanel;
            for (int i = 1; i <= frames; i++)
            {
                Pointer(dragging || pressed != 0 ? EventType.MouseDrag : EventType.MouseMove, Vector2.Lerp(from, to, i / (float)frames), 0, 0);
                yield return null;
            }
        }

        IEnumerator Click(DriveJson command, DriveJson result)
        {
            Vector2 panel = PanelPoint(command, result, "target");
            result.Add("point", DriveJson.From(new double[] { panel.x, panel.y }));
            int button = ButtonOf(command);
            int count = command["count"] != null ? command["count"].AsInt() : 1;
            int hold = command["holdFrames"] != null ? command["holdFrames"].AsInt() : 2;
            bool mouseFirst = command["mouseFirst"] != null && command["mouseFirst"].AsBool();
            yield return Modifiers(command, true);
            yield return Glide(panel, 3, false);
            for (int i = 1; i <= count; i++)
            {
                if (mouseFirst) yield return PointerMouseFirst(EventType.MouseDown, panel, button, i);
                else Pointer(EventType.MouseDown, panel, button, i);
                yield return Frames(hold);
                if (mouseFirst) yield return PointerMouseFirst(EventType.MouseUp, panel, button, i);
                else Pointer(EventType.MouseUp, panel, button, i);
                yield return Frames(2);
            }
            yield return Modifiers(command, false);
        }

        IEnumerator Press(DriveJson command, DriveJson result)
        {
            Vector2 panel = PanelPoint(command, result, "target");
            yield return Modifiers(command, true);
            yield return Glide(panel, 3, false);
            Pointer(EventType.MouseDown, panel, ButtonOf(command), 1);
            yield return Frames(command["holdFrames"] != null ? command["holdFrames"].AsInt() : 3);
        }

        IEnumerator Release(DriveJson command, DriveJson result)
        {
            Vector2 panel = lastPanel;
            if (Str(command, "name") != null || Str(command, "text") != null || Str(command, "textHas") != null ||
                Str(command, "cls") != null || command["x"] != null)
            {
                panel = PanelPoint(command, result, "target");
                yield return Glide(panel, command["frames"] != null ? command["frames"].AsInt() : 10, true);
            }
            Pointer(EventType.MouseUp, panel, ButtonOf(command), 1);
            yield return Frames(2);
            yield return Modifiers(command, false);
        }

        IEnumerator Move(DriveJson command, DriveJson result)
        {
            Vector2 panel = PanelPoint(command, result, "target");
            yield return Modifiers(command, true);
            yield return Glide(panel, command["frames"] != null ? command["frames"].AsInt() : 6, false);
            yield return Frames(2);
            yield return Modifiers(command, false);
        }

        IEnumerator Drag(DriveJson command, DriveJson result)
        {
            Vector2 from = PanelPoint(command["from"], result, "from");
            Vector2 to = PanelPoint(command["to"], result, "to");
            int frames = command["frames"] != null ? command["frames"].AsInt() : 20;
            int hold = command["holdFrames"] != null ? command["holdFrames"].AsInt() : 3;
            int button = ButtonOf(command);
            yield return Modifiers(command, true);
            yield return Glide(from, 3, false);
            Pointer(EventType.MouseDown, from, button, 1);
            yield return Frames(hold);
            yield return Glide(to, frames, true);
            yield return Frames(hold);
            Pointer(EventType.MouseUp, to, button, 1);
            yield return Frames(2);
            yield return Modifiers(command, false);
        }

        IEnumerator Scroll(DriveJson command, DriveJson result)
        {
            Vector2 panel = PanelPoint(command, result, "target");
            float dy = command["dy"] != null ? (float)command["dy"].AsDouble() : 3;
            yield return Modifiers(command, true);
            yield return Glide(panel, 3, false);
            Pointer(EventType.ScrollWheel, panel, 0, 0, new Vector2(0, dy));
            yield return Frames(3);
            yield return Modifiers(command, false);
        }

        // keys handed to UI Toolkit itself, for the element in focus (its own keyboard input arrives only with the
        // window in front); the app's keys are read from the keyboard ("key")
        IEnumerator UiKey(DriveJson command, DriveJson result)
        {
            Focusable focused = Root.panel.focusController.focusedElement;
            VisualElement target = focused as VisualElement ?? Root;
            result.Add("focused", Describe(target));
            string text = Str(command, "text");
            var presses = new List<Event>();
            if (text != null)
            {
                foreach (char c in text) presses.Add(new Event { type = EventType.KeyDown, character = c, keyCode = KeyCode.None });
            }
            DriveJson keys = command["keys"];
            if (keys != null)
            {
                foreach (DriveJson k in keys.Items)
                {
                    KeyCode code = (KeyCode)Enum.Parse(typeof(KeyCode), k.AsString(), true);
                    presses.Add(new Event { type = EventType.KeyDown, keyCode = code });
                }
            }
            foreach (Event press in presses)
            {
                press.modifiers = ModifiersHeld();
                using (KeyDownEvent down = KeyDownEvent.GetPooled(press)) target.SendEvent(down);
                if (press.keyCode != KeyCode.None)
                {
                    var up = new Event { type = EventType.KeyUp, keyCode = press.keyCode, modifiers = press.modifiers };
                    using (KeyUpEvent upEvent = KeyUpEvent.GetPooled(up)) target.SendEvent(upEvent);
                }
                yield return null;
            }
            yield return Frames(2);
        }

        // ---- the keyboard ----

        IEnumerator Modifiers(DriveJson command, bool down)
        {
            DriveJson mods = command["mods"];
            if (mods == null || mods.Items.Count == 0) yield break;
            foreach (DriveJson mod in mods.Items)
            {
                Key key = KeyOf(mod.AsString());
                if (down) held.Add(key);
                else held.Remove(key);
            }
            InputSystem.QueueStateEvent(keyboard, new KeyboardState(held.ToArray()));
            yield return Frames(2);
        }

        // keys kept down until the next hold: {"keys": ["shift"]}, then {"keys": []} to let go
        IEnumerator Hold(DriveJson command, DriveJson result)
        {
            held.Clear();
            foreach (DriveJson k in command["keys"].Items) held.Add(KeyOf(k.AsString()));
            InputSystem.QueueStateEvent(keyboard, new KeyboardState(held.ToArray()));
            yield return Frames(2);
        }

        IEnumerator Keys(DriveJson command, DriveJson result)
        {
            DriveJson keys = command["keys"];
            int holdFrames = 2;
            float holdSeconds = command["holdMs"] != null ? (float)command["holdMs"].AsDouble() / 1000f : 0f;
            foreach (DriveJson combo in keys.Items)
            {
                string[] parts = combo.AsString().Split('+');
                var mods = new List<Key>();
                for (int i = 0; i < parts.Length - 1; i++) mods.Add(KeyOf(parts[i]));
                Key main = KeyOf(parts[parts.Length - 1]);
                var down = new List<Key>(held);
                down.AddRange(mods);
                if (mods.Count > 0)
                {
                    InputSystem.QueueStateEvent(keyboard, new KeyboardState(down.ToArray()));
                    yield return Frames(2);
                }
                var all = new List<Key>(down) { main };
                InputSystem.QueueStateEvent(keyboard, new KeyboardState(all.ToArray()));
                if (holdSeconds > 0f) yield return new WaitForSecondsRealtime(holdSeconds);
                else yield return Frames(holdFrames);
                InputSystem.QueueStateEvent(keyboard, new KeyboardState(down.ToArray()));
                yield return Frames(2);
                InputSystem.QueueStateEvent(keyboard, new KeyboardState(held.ToArray()));
                yield return Frames(2);
            }
        }

        IEnumerator TypeText(DriveJson command, DriveJson result)
        {
            foreach (char c in Str(command, "text") ?? "")
            {
                InputSystem.QueueTextEvent(keyboard, c);
                yield return null;
            }
            yield return Frames(2);
        }

        static readonly Dictionary<string, Key> KeyNames = new Dictionary<string, Key>(StringComparer.OrdinalIgnoreCase)
        {
            { "cmd", Key.LeftCommand }, { "command", Key.LeftCommand }, { "rcmd", Key.RightCommand }, { "shift", Key.LeftShift },
            { "rshift", Key.RightShift }, { "alt", Key.LeftAlt }, { "option", Key.LeftAlt }, { "ctrl", Key.LeftCtrl },
            { "control", Key.LeftCtrl }, { "esc", Key.Escape }, { "escape", Key.Escape }, { "return", Key.Enter },
            { "enter", Key.Enter }, { "left", Key.LeftArrow }, { "right", Key.RightArrow }, { "up", Key.UpArrow },
            { "down", Key.DownArrow }, { "[", Key.LeftBracket }, { "]", Key.RightBracket }, { "/", Key.Slash }, { "=", Key.Equals },
            { "-", Key.Minus }, { ",", Key.Comma }, { ".", Key.Period }, { ";", Key.Semicolon }, { "'", Key.Quote },
            { "`", Key.Backquote }, { "\\", Key.Backslash }, { "del", Key.Delete }, { "forwarddelete", Key.Delete },
            { "space", Key.Space }, { "tab", Key.Tab }, { "backspace", Key.Backspace }, { "delete", Key.Backspace }
        };

        static Key KeyOf(string name)
        {
            if (KeyNames.TryGetValue(name, out Key key)) return key;
            if (name.Length == 1 && char.IsDigit(name[0])) return name[0] == '0' ? Key.Digit0 : Key.Digit1 + (name[0] - '1');
            if (Enum.TryParse(name, true, out key)) return key;
            throw new ArgumentException("no key \"" + name + "\"");
        }

        // ---- waiting ----

        static IEnumerator Wait(DriveJson command, DriveJson result)
        {
            if (command["frames"] != null) yield return Frames(command["frames"].AsInt());
            else if (command["seconds"] != null) yield return new WaitForSecondsRealtime((float)command["seconds"].AsDouble());
        }

        // ---- the app's own state, by reflection ----

        const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
        static readonly Dictionary<string, Type> Types = new Dictionary<string, Type>();

        static Type TypeNamed(string name)
        {
            if (Types.TryGetValue(name, out Type type)) return type;
            foreach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies())
            {
                type = assembly.GetType(name);
                if (type != null) break;
            }
            if (type == null)
            {
                // a short name of the app's own: FrameManager for TemperaMental.Frames.FrameManager
                foreach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies())
                {
                    Type[] all;
                    try { all = assembly.GetTypes(); }
                    catch (ReflectionTypeLoadException e) { all = e.Types.Where(t => t != null).ToArray(); }
                    type = all.FirstOrDefault(t => t.Name == name && t.Namespace != null && t.Namespace.StartsWith("TemperaMental", StringComparison.Ordinal));
                    if (type != null) break;
                }
            }
            if (type == null) throw new ArgumentException("no type " + name);
            Types[name] = type;
            return type;
        }

        // "Type:a.b[2].c" to the object at the end: Type is found as a behaviour in the scene, or its statics
        static object Resolve(string path, out Type type, int dropLast = 0)
        {
            int colon = path.IndexOf(':');
            type = TypeNamed(colon < 0 ? path : path.Substring(0, colon));
            object at = null;
            if (typeof(UnityEngine.Object).IsAssignableFrom(type)) at = FindAnyObjectByType(type, FindObjectsInactive.Include);
            string rest = colon < 0 ? "" : path.Substring(colon + 1);
            List<string> steps = rest.Length == 0 ? new List<string>() : rest.Split('.').ToList();
            for (int i = 0; i < steps.Count - dropLast; i++)
            {
                string step = steps[i];
                int index = -1;
                int bracket = step.IndexOf('[');
                if (bracket >= 0)
                {
                    index = int.Parse(step.Substring(bracket + 1, step.IndexOf(']') - bracket - 1), CultureInfo.InvariantCulture);
                    step = step.Substring(0, bracket);
                }
                if (step.Length > 0) at = MemberValue(at, at != null ? at.GetType() : type, step);
                if (index >= 0) at = ((IList)at)[index];
                type = at != null ? at.GetType() : typeof(object);
            }
            return at;
        }

        static object MemberValue(object target, Type type, string name)
        {
            for (Type t = type; t != null; t = t.BaseType)
            {
                FieldInfo field = t.GetField(name, Any | BindingFlags.DeclaredOnly);
                if (field != null) return field.GetValue(field.IsStatic ? null : target);
                PropertyInfo property = t.GetProperty(name, Any | BindingFlags.DeclaredOnly);
                if (property != null && property.GetIndexParameters().Length == 0)
                    return property.GetValue(property.GetGetMethod(true).IsStatic ? null : target);
            }
            throw new ArgumentException("no member " + name + " on " + type.Name);
        }

        static DriveJson ToJson(object value, int depth = 0)
        {
            if (value == null) return DriveJson.Null;
            if (value is string s) return DriveJson.From(s);
            if (value is bool b) return DriveJson.From(b);
            if (value is Enum) return DriveJson.From(value.ToString());
            if (value is int || value is long || value is short || value is byte || value is sbyte || value is uint || value is ushort)
                return DriveJson.From(Convert.ToInt64(value, CultureInfo.InvariantCulture));
            if (value is ulong u) return DriveJson.From(u.ToString(CultureInfo.InvariantCulture));
            if (value is float || value is double || value is decimal)
                return DriveJson.From(Convert.ToDouble(value, CultureInfo.InvariantCulture));
            if (value is Vector2 v2) return DriveJson.From(new double[] { v2.x, v2.y });
            if (value is Color color) return DriveJson.From(Hex(color));
            if (value is IList list && depth < 4)
            {
                DriveJson array = DriveJson.NewArray();
                for (int i = 0; i < list.Count && i < 1024; i++) array.Add(ToJson(list[i], depth + 1));
                return array;
            }
            // a struct or small object of the app's own: its public fields and simple properties
            Type type = value.GetType();
            if (depth < 3 && type.Namespace != null && type.Namespace.StartsWith("TemperaMental", StringComparison.Ordinal) &&
                !(value is UnityEngine.Object))
            {
                DriveJson obj = DriveJson.NewObject();
                foreach (FieldInfo f in type.GetFields(BindingFlags.Instance | BindingFlags.Public))
                    obj.Add(f.Name, ToJson(f.GetValue(value), depth + 1));
                foreach (PropertyInfo p in type.GetProperties(BindingFlags.Instance | BindingFlags.Public))
                {
                    if (p.GetIndexParameters().Length > 0) continue;
                    Type pt = p.PropertyType;
                    if (!(pt.IsPrimitive || pt.IsEnum || pt == typeof(string) || pt.IsArray)) continue;
                    try { obj.Add(p.Name, ToJson(p.GetValue(value), depth + 1)); }
                    catch (Exception) { }
                }
                return obj;
            }
            return DriveJson.From(value.ToString());
        }

        static IEnumerator Get(DriveJson command, DriveJson result)
        {
            object value = Resolve(Str(command, "path"), out Type _);
            result.Add("value", ToJson(value));
            if (value is ICollection collection) result.Add("count", DriveJson.From((long)collection.Count));
            yield break;
        }

        static IEnumerator Members(DriveJson command, DriveJson result)
        {
            object value = Resolve(Str(command, "path"), out Type type);
            Type of = value != null ? value.GetType() : type;
            DriveJson list = DriveJson.NewArray();
            for (Type t = of; t != null && t != typeof(MonoBehaviour) && t != typeof(object); t = t.BaseType)
            {
                foreach (FieldInfo f in t.GetFields(Any | BindingFlags.DeclaredOnly))
                {
                    if (!f.Name.Contains("<")) list.Add(DriveJson.From(f.FieldType.Name + " " + f.Name));
                }
                foreach (PropertyInfo p in t.GetProperties(Any | BindingFlags.DeclaredOnly))
                    list.Add(DriveJson.From(p.PropertyType.Name + " " + p.Name + " { }"));
                foreach (MethodInfo m in t.GetMethods(Any | BindingFlags.DeclaredOnly))
                {
                    if (!m.IsSpecialName)
                        list.Add(DriveJson.From(m.ReturnType.Name + " " + m.Name + "(" +
                                                string.Join(", ", m.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)) + ")"));
                }
            }
            result.Add("members", list);
            yield break;
        }

        static IEnumerator Call(DriveJson command, DriveJson result)
        {
            result.Add("value", ToJson(Invoke(Str(command, "path"), command["args"] != null ? command["args"].Items : Array.Empty<DriveJson>())));
            yield break;
        }

        static object Invoke(string path, IList<DriveJson> args)
        {
            int dot = path.LastIndexOf('.');
            int colon = path.IndexOf(':');
            string method = path.Substring(Math.Max(dot, colon) + 1);
            object target = Resolve(path, out Type type, 1);
            Type of = target != null ? target.GetType() : type;
            Exception last = null;
            for (Type t = of; t != null; t = t.BaseType)
            {
                foreach (MethodInfo m in t.GetMethods(Any | BindingFlags.DeclaredOnly))
                {
                    if (m.Name != method || m.GetParameters().Length != args.Count) continue;
                    object[] values;
                    try
                    {
                        values = m.GetParameters().Select((p, i) => ArgumentOf(args[i], p.ParameterType)).ToArray();
                    }
                    catch (Exception e)
                    {
                        last = e;
                        continue;
                    }
                    try
                    {
                        return m.Invoke(m.IsStatic ? null : target, values);
                    }
                    catch (TargetInvocationException e)
                    {
                        throw e.InnerException ?? e;
                    }
                }
            }
            throw new ArgumentException("no method " + method + " with " + args.Count + " arguments on " + of.Name +
                                        (last != null ? " (" + last.Message + ")" : ""));
        }

        static IEnumerator CallMany(DriveJson command, DriveJson result)
        {
            DriveJson values = DriveJson.NewArray();
            foreach (DriveJson args in command["argsList"].Items) values.Add(ToJson(Invoke(Str(command, "path"), args.Items)));
            result.Add("values", values);
            yield break;
        }

        static object ArgumentOf(DriveJson value, Type type)
        {
            if (value == null || value.IsNull) return null;
            // an object of the app's own, named by a path as "get" takes it: {"path": "Type:a.b"}
            if (value.Kind == DriveJsonKind.Object && value["path"] != null)
            {
                object found = Resolve(value["path"].AsString(), out Type _);
                if (found != null && !type.IsInstanceOfType(found)) throw new ArgumentException("not a " + type.Name);
                return found;
            }
            if (type == typeof(string)) return value.AsString();
            if (type == typeof(int)) return value.AsInt();
            if (type == typeof(long)) return value.AsLong();
            if (type == typeof(double)) return value.AsDouble();
            if (type == typeof(float)) return (float)value.AsDouble();
            if (type == typeof(bool)) return value.AsBool();
            if (type == typeof(byte)) return (byte)value.AsInt();
            if (type.IsEnum) return value.Kind == DriveJsonKind.Number ? Enum.ToObject(type, value.AsInt()) : Enum.Parse(type, value.AsString(), true);
            if (type == typeof(string[])) return value.Items.Select(v => v.AsString()).ToArray();
            if (type == typeof(int[])) return value.Items.Select(v => v.AsInt()).ToArray();
            throw new ArgumentException("cannot pass " + type.Name);
        }

        // ---- pictures, log, dialogs ----

        static IEnumerator Shot(DriveJson command, DriveJson result)
        {
            string path = Str(command, "path");
            yield return new WaitForEndOfFrame();
            Texture2D shot = ScreenCapture.CaptureScreenshotAsTexture();
            File.WriteAllBytes(path, shot.EncodeToPNG());
            result.Add("size", Size(shot.width, shot.height));
            Destroy(shot);
            result.Add("path", DriveJson.From(path));
        }

        IEnumerator Log(DriveJson command, DriveJson result)
        {
            int since = command["since"] != null ? command["since"].AsInt() : 0;
            DriveJson lines = DriveJson.NewArray();
            lock (logLock)
            {
                for (int i = Math.Max(0, since); i < log.Count; i++) lines.Add(DriveJson.From(log[i]));
                result.Add("next", DriveJson.From((long)log.Count));
            }
            result.Add("lines", lines);
            yield break;
        }

        IEnumerator Dialogs(DriveJson command, DriveJson result)
        {
            if (command["clear"] != null && command["clear"].AsBool()) answers.Clear();
            if (command["answers"] != null)
            {
                foreach (DriveJson answer in command["answers"].Items) answers.Enqueue(answer.IsNull ? null : answer.AsString());
            }
            result.Add("asked", DriveJson.From(asked));
            result.Add("waiting", DriveJson.From((long)answers.Count));
            asked.Clear();
            yield break;
        }

        static IEnumerator Quit()
        {
            yield return null;
            Application.Quit();
        }

        static string Str(DriveJson value, string name)
        {
            DriveJson member = value?[name];
            return member == null || member.IsNull ? null : member.AsString();
        }
    }
}
#endif
