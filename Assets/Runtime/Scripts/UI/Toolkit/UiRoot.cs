using System;
using System.Collections.Generic;
using System.Linq;
using TemperaMental.Applications.Config;
using TemperaMental.Input;
using TemperaMental.Logs;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Toolkit
{
    // The one UI Toolkit document (Assets/Runtime/UI/Main.uxml) and the plumbing every UI manager shares:
    // - Do(): runs now if the document is built, otherwise once it is (managers raise events from their Awake, before
    //   the document exists),
    // - Bind(): a click handler for every element with that name (pages repeat some controls, e.g. BPM), its key from
    //   the input actions (works on every page, as long as one of those elements is enabled; otherwise it says why
    //   not), hold-to-repeat and a tooltip naming the key (keys are changed on the Setup page's Keys list),
    // - small setters for text, classes and segmented controls, applied to every element with the name.
    [DefaultExecutionOrder(-1000)]
    public class UiRoot : MonoBehaviour
    {
        public static UiRoot Instance { get; private set; }

        [SerializeField] UIDocument document;

        const float TooltipDelay = 0.6f;
        const float TooltipGap = 6f;      // between a control and its tooltip
        const float TooltipMargin = 4f;   // kept clear at the window's edges, as round the panels

        VisualElement root;
        readonly List<Action<VisualElement>> pending = new List<Action<VisualElement>>();

        sealed class Binding
        {
            public string Name;
            public Action OnClick;
            public InputAction Action;
            public bool CanRepeat;
            public bool IsRepeatSuppressed;
            public string Tip;
            public Action WhenLocked;
            public readonly List<VisualElement> Elements = new List<VisualElement>();
            public float NextRepeat = -1f;
        }

        readonly Dictionary<string, Binding> bindings = new Dictionary<string, Binding>();
        readonly List<Binding> keyBindings = new List<Binding>();

        float initialDelay = 0.6f;
        float repeatRate = 0.1f;

        Label tooltip;
        VisualElement tooltipTarget;
        float tooltipAt = -1f;
        // what the open tooltip was made from, or null while none is open
        string tooltipSource;

        // why the controls with a gate class are locked, for a key of one of them (UIStateManager sets it), or null
        public static string GateReason { get; set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            Instance = null;
            GateReason = null;
        }

        private void Awake()
        {
            Instance = this;
            if (document == null) document = GetComponent<UIDocument>();
        }

        private void Start()
        {
            // ConfigRegistry wakes after this (-100), so its values are read here
            initialDelay = ConfigRegistry.App.InitialDelay;
            repeatRate = ConfigRegistry.App.RepeatRate;

            root = document.rootVisualElement;
            tooltip = root.Q<Label>("Tooltip");
            // its size is known once its text has been laid out
            tooltip?.RegisterCallback<GeometryChangedEvent>(_ => PlaceTooltip());
            AddPanelLayers();

            // The keys are the app's own (Setup › Keys), so no control keeps the keyboard after a click: UI Toolkit would
            // have Enter press it again, and the arrows and WASD move its slider or pick another control. An open menu's
            // list isn't in the document, so it still takes the arrows, Enter and Escape
            root.RegisterCallback<FocusEvent>(evt => (evt.target as VisualElement)?.Blur(), TrickleDown.TrickleDown);

            var queued = pending.ToArray();
            pending.Clear();
            foreach (var action in queued) Run(action);
            MarkEnds(root);
        }

        private void OnDestroy()
        {
            foreach (Binding binding in keyBindings)
            {
                binding.Action.performed -= OnKeyPerformed;
                binding.Action.started -= OnKeyStarted;
                binding.Action.canceled -= OnKeyCanceled;
            }
            keyBindings.Clear();
            if (Instance == this) Instance = null;
        }

        // behind every panel's content (a panel draws its own background first, so these are children under the
        // content): the faint block texture and the raised edge. The grid and the readout screen are sunk instead,
        // so they get the inner shadow in place of the texture, and the grid has no edge but the grain under its
        // shadow, as every section has. Each colour circle has its spray of grains under it
        private void AddPanelLayers()
        {
            root.Q("App").Insert(0, Layer("panel-texture"));

            foreach (VisualElement panel in root.Query(className: "panel").ToList().Concat(root.Query(className: "header").ToList()))
            {
                bool isGrid = panel.ClassListContains("grid-panel");
                bool isSunk = isGrid || panel.ClassListContains("readouts");
                panel.Insert(0, isSunk ? Shadow() : Layer("panel-texture"));
                if (!isGrid) panel.Insert(1, Layer("panel-bevel"));
                if (isGrid) panel.Insert(0, Grain(panel));
            }

            root.Query(className: "section").ForEach(AddSectionLayer);

            foreach (VisualElement slot in root.Query(className: "draw-slot").ToList())
            {
                // DrawBlue → grain-spray--blue
                string colour = slot.Q(className: "emitter")?.name?.Replace("Draw", "").ToLowerInvariant();
                if (string.IsNullOrEmpty(colour)) continue;
                VisualElement spray = Layer("grain-spray");
                spray.AddToClassList("grain-spray--" + colour);
                slot.Insert(0, spray);
            }
        }

        private static VisualElement Layer(string className)
        {
            var layer = new VisualElement { pickingMode = PickingMode.Ignore };
            layer.AddToClassList(className);
            return layer;
        }

        // a sunk area's shadow: strips along its top and left (the theme gives it a light lip along the other two)
        private static VisualElement Shadow()
        {
            VisualElement shadow = Layer("panel-shadow");
            shadow.Add(Layer("shadow-top"));
            shadow.Add(Layer("shadow-left"));
            return shadow;
        }

        // UI Toolkit has no :first-child / :last-child, so the theme uses these classes instead: each element's first
        // and last child (leaving out the drawn layers) gets is-first / is-last. Call it again after building content
        public static void MarkEnds(VisualElement element)
        {
            VisualElement first = null, last = null;
            foreach (VisualElement child in element.Children())
            {
                child.RemoveFromClassList("is-first");
                child.RemoveFromClassList("is-last");
                if (IsLayer(child)) continue;
                first ??= child;
                last = child;
            }
            first?.AddToClassList("is-first");
            last?.AddToClassList("is-last");
            foreach (VisualElement child in element.Children()) MarkEnds(child);
        }

        private static bool IsLayer(VisualElement element) =>
            element.ClassListContains("panel-texture") || element.ClassListContains("panel-shadow") ||
            element.ClassListContains("panel-bevel") || element.ClassListContains("grain-layer") ||
            element.ClassListContains("grain-spray");

        // an inner section (a recess in a panel), for sections built in code too: sunk like the grid, but shallower,
        // with the grid's grain under its shadow
        public static void AddSectionLayer(VisualElement section)
        {
            section.AddToClassList("section");
            foreach (VisualElement child in section.Children())
                if (child.ClassListContains("panel-shadow")) return;
            section.Insert(0, Shadow());
            section.Insert(0, Grain(section));
        }

        const float GrainTile = 384f;   // Textures/grain.png, drawn at its size (the theme's .grain-layer)

        // the grain tile is lined up with the window's origin rather than each area's own, so the pattern runs on from
        // one section to the next and no two sections start on the same grains. Lined up again whenever the layer or
        // its area is laid out (first shown, resized, moved within its column)
        private static VisualElement Grain(VisualElement area)
        {
            VisualElement grain = Layer("grain-layer");
            grain.RegisterCallback<GeometryChangedEvent>(_ => AlignGrain(grain));
            area.RegisterCallback<GeometryChangedEvent>(_ => AlignGrain(grain));
            return grain;
        }

        private static void AlignGrain(VisualElement grain)
        {
            Rect bounds = grain.worldBound;
            if (float.IsNaN(bounds.x) || float.IsNaN(bounds.y) || bounds.width <= 0) return;
            float x = -(bounds.x - GrainTile * Mathf.Floor(bounds.x / GrainTile));
            float y = -(bounds.y - GrainTile * Mathf.Floor(bounds.y / GrainTile));
            grain.style.backgroundPositionX = new BackgroundPosition(BackgroundPositionKeyword.Left, x);
            grain.style.backgroundPositionY = new BackgroundPosition(BackgroundPositionKeyword.Top, y);
        }

        public bool IsReady => root != null;

        public VisualElement Root => root;

        // runs once the document exists
        public static void Do(Action<VisualElement> action)
        {
            if (Instance == null) return;
            if (Instance.root == null) Instance.pending.Add(action);
            else Instance.Run(action);
        }

        private void Run(Action<VisualElement> action)
        {
            try { action(root); }
            catch (Exception ex) { Debug.LogException(ex); }
        }

        public static void ForEach(string name, Action<VisualElement> action) =>
            Do(r => r.Query(name).ForEach(action));

        public static void SetText(string name, string text) => ForEach(name, element =>
        {
            if (element is TextElement textElement) textElement.text = text;
        });

        public static void SetClass(string name, string className, bool isOn) =>
            ForEach(name, element => element.EnableInClassList(className, isOn));

        public static void SetEnabled(string name, bool isEnabled) => ForEach(name, element => element.SetEnabled(isEnabled));

        // lights option `index` of every segmented control with this name (-1 lights none)
        public static void SetSeg(string name, int index) => ForEach(name, seg =>
        {
            int i = 0;
            foreach (VisualElement option in seg.Children())
            {
                option.EnableInClassList("seg-opt--on", i == index);
                i++;
            }
        });

        // a click on option i of a segmented control calls onPick(i)
        public static void BindSeg(string name, Action<int> onPick) => ForEach(name, seg =>
        {
            int i = 0;
            foreach (VisualElement option in seg.Children())
            {
                int index = i++;
                if (option is Button button) button.clicked += () => onPick(index);
            }
        });

        // a click handler for every element named `name`, plus its key ("Map/Action") if given. `whenLocked` says why when
        // the key is pressed while the control is disabled, unless a gate class disables it: that has its own GateReason
        public static void Bind(string name, Action onClick, string actionPath = null, bool canRepeat = false, string tip = null,
            Action whenLocked = null)
        {
            if (Instance == null) return;
            var binding = Instance.BindInternal(name, onClick, actionPath, canRepeat, tip, true);
            binding.WhenLocked = whenLocked;
        }

        // a key with no button of its own (its control is a segmented switch): it works while the element named
        // `enabledBy` is enabled. Its tooltip names the key: on the switch, or on its option number `option` where each
        // option has a key of its own (SetTip changes it by the name "key:" + actionPath). `whenLocked` is as for Bind
        public static void BindKey(string actionPath, Action onPress, string enabledBy, bool canRepeat = false, string tip = null,
            int option = -1, Action whenLocked = null)
        {
            if (Instance == null) return;
            var binding = Instance.BindInternal("key:" + actionPath, onPress, actionPath, canRepeat, tip, false);
            binding.WhenLocked = whenLocked;
            if (string.IsNullOrEmpty(enabledBy)) return;

            Do(r => r.Query(enabledBy).ForEach(e =>
            {
                binding.Elements.Add(e);

                VisualElement target = option < 0 ? e : option < e.childCount ? e[option] : null;
                if (target == null || string.IsNullOrEmpty(tip)) return;

                Instance.tipBindings[target] = binding;
                Instance.RegisterTooltip(target);
            }));
        }

        // a tooltip alone, for a control with no button of its own to bind (a switch bound with BindSeg): on every element
        // named `name`, or on its option number `option` where each option needs explaining. It names the key of
        // `actionPath`, if given (one that BindKey binds, such as the key that steps through the options)
        public static void Tip(string name, string tip, int option = -1, string actionPath = null)
        {
            if (Instance == null || string.IsNullOrEmpty(tip)) return;
            var binding = new Binding { Name = "tip:" + name, Tip = tip };
            if (!string.IsNullOrEmpty(actionPath) && KeybindManager.Instance != null)
                binding.Action = KeybindManager.Instance.Asset.FindAction(actionPath);

            Do(r => r.Query(name).ForEach(e =>
            {
                VisualElement target = option < 0 ? e : option < e.childCount ? e[option] : null;
                if (target == null) return;

                Instance.tipBindings[target] = binding;
                Instance.RegisterTooltip(target);
            }));
        }

        // another tooltip for what Bind bound, where what the control does has changed
        public static void SetTip(string name, string tip)
        {
            if (Instance != null && Instance.bindings.TryGetValue(name, out Binding binding)) binding.Tip = tip;
        }

        // elements whose tooltip comes from a binding of another name (a switch, or one of its options, and its key)
        readonly Dictionary<VisualElement, Binding> tipBindings = new Dictionary<VisualElement, Binding>();

        public static T Find<T>() where T : UnityEngine.Object => FindAnyObjectByType<T>(FindObjectsInactive.Include);

        // Up / Down / Left / Right don't repeat while a transform is latched (a press toggles them then)
        public static void SetRepeatSuppressed(string name, bool isSuppressed)
        {
            if (Instance != null && Instance.bindings.TryGetValue(name, out Binding binding)) binding.IsRepeatSuppressed = isSuppressed;
        }

        private Binding BindInternal(string name, Action onClick, string actionPath, bool canRepeat, string tip, bool attach)
        {
            var binding = new Binding { Name = name, OnClick = onClick, CanRepeat = canRepeat, Tip = tip };
            bindings[name] = binding;

            if (!string.IsNullOrEmpty(actionPath) && KeybindManager.Instance != null)
            {
                binding.Action = KeybindManager.Instance.Asset.FindAction(actionPath);
                if (binding.Action == null) Debug.LogWarning($"UI: no input action {actionPath} for {name}");
                else
                {
                    binding.Action.performed += OnKeyPerformed;
                    if (canRepeat)
                    {
                        binding.Action.started += OnKeyStarted;
                        binding.Action.canceled += OnKeyCanceled;
                    }
                    binding.Action.Enable();
                    keyBindings.Add(binding);
                }
            }

            if (attach) Do(r => r.Query(name).ForEach(element => Attach(binding, element)));
            return binding;
        }

        private void Attach(Binding binding, VisualElement element)
        {
            binding.Elements.Add(element);

            if (element is Button button)
            {
                if (binding.CanRepeat)
                {
                    // hold to repeat, as the old repeatable buttons did; a press fires at once
                    button.clickable = new Clickable(() =>
                    {
                        if (!binding.IsRepeatSuppressed || !IsHeldRepeat) binding.OnClick?.Invoke();
                    }, (long)(initialDelay * 1000), (long)(repeatRate * 1000));
                }
                else
                {
                    button.clicked += () => binding.OnClick?.Invoke();
                }
            }
            else
            {
                element.RegisterCallback<ClickEvent>(_ => binding.OnClick?.Invoke());
            }

            element.RegisterCallback<PointerDownEvent>(_ => heldSince = Time.unscaledTime, TrickleDown.TrickleDown);

            RegisterTooltip(element);
        }

        private void RegisterTooltip(VisualElement element)
        {
            element.RegisterCallback<PointerEnterEvent>(_ =>
            {
                tooltipTarget = element;
                tooltipAt = Time.unscaledTime + TooltipDelay;
                ShowTooltip(false);
            });
            element.RegisterCallback<PointerLeaveEvent>(_ =>
            {
                if (tooltipTarget == element) tooltipTarget = null;
                ShowTooltip(false);
            });
        }

        float heldSince;

        // a Clickable's repeats come after the initial delay; a latched direction only takes the first press
        bool IsHeldRepeat => Time.unscaledTime - heldSince > initialDelay * 0.9f;

        private bool IsAnyEnabled(Binding binding)
        {
            if (binding.Elements.Count == 0) return true;
            foreach (VisualElement element in binding.Elements)
            {
                if (element.enabledInHierarchy) return true;
            }
            return false;
        }

        private Binding FindKeyBinding(InputAction action)
        {
            foreach (Binding binding in keyBindings)
            {
                if (binding.Action == action) return binding;
            }
            return null;
        }

        // an open menu's list takes the arrows, so they don't change the frame or the BPM behind it
        private bool IsForOpenMenu(InputAction.CallbackContext context) =>
            context.control is KeyControl key &&
            (key.keyCode == Key.LeftArrow || key.keyCode == Key.RightArrow || key.keyCode == Key.UpArrow || key.keyCode == Key.DownArrow) &&
            root?.panel?.visualTree.Q(className: "unity-base-dropdown") != null;

        private void OnKeyPerformed(InputAction.CallbackContext context)
        {
            if (KeybindManager.Instance != null && KeybindManager.Instance.IsRebinding) return;
            if (IsForOpenMenu(context)) return;
            Binding binding = FindKeyBinding(context.action);
            if (binding == null) return;
            if (IsAnyEnabled(binding)) binding.OnClick?.Invoke();
            else SayWhyLocked(binding);
        }

        // a key that does nothing looks broken, so one whose control is locked says why: what the gate locks for, or else
        // the binding's own reason (Stop has none: there's nothing to stop)
        private static void SayWhyLocked(Binding binding)
        {
            if (GateReason != null && binding.Elements.Exists(IsGated)) LogMan.LogTemp(GateReason);
            else binding.WhenLocked?.Invoke();
        }

        // whether a gate class disables it, its own or that of an element it's in
        private static bool IsGated(VisualElement element)
        {
            for (; element != null; element = element.parent)
            {
                if (element.enabledSelf) continue;
                foreach (string className in element.GetClasses())
                {
                    if (className.StartsWith("gate-", StringComparison.Ordinal)) return true;
                }
            }
            return false;
        }

        private void OnKeyStarted(InputAction.CallbackContext context)
        {
            if (KeybindManager.Instance != null && KeybindManager.Instance.IsRebinding) return;
            if (IsForOpenMenu(context)) return;
            Binding binding = FindKeyBinding(context.action);
            if (binding == null || binding.IsRepeatSuppressed || !IsAnyEnabled(binding)) return;
            binding.NextRepeat = Time.unscaledTime + initialDelay;
        }

        private void OnKeyCanceled(InputAction.CallbackContext context)
        {
            Binding binding = FindKeyBinding(context.action);
            if (binding != null) binding.NextRepeat = -1f;
        }

        private void Update()
        {
            float now = Time.unscaledTime;

            foreach (Binding binding in keyBindings)
            {
                if (binding.NextRepeat < 0f || now < binding.NextRepeat) continue;
                if (binding.IsRepeatSuppressed || !IsAnyEnabled(binding))
                {
                    binding.NextRepeat = -1f;
                    continue;
                }
                binding.NextRepeat = now + repeatRate;
                binding.OnClick?.Invoke();
            }

            if (tooltipTarget != null && tooltipAt > 0f && now >= tooltipAt)
            {
                tooltipAt = -1f;
                ShowTooltip(true);
            }
            // an open one keeps up with its control: Play turns into Pause under the pointer
            else if (tooltipSource != null && tooltipTarget != null && TooltipSource(tooltipTarget) != tooltipSource)
            {
                ShowTooltip(true);
            }
        }

        // the tooltip: the button's name and its key
        private void ShowTooltip(bool isShown)
        {
            if (tooltip == null) return;
            tooltipSource = null;
            if (!isShown || tooltipTarget == null || tooltipTarget.panel == null)
            {
                tooltip.RemoveFromClassList("tooltip--shown");
                return;
            }

            string text = TooltipText(tooltipTarget);
            if (string.IsNullOrEmpty(text))
            {
                tooltip.RemoveFromClassList("tooltip--shown");
                return;
            }

            tooltipSource = TooltipSource(tooltipTarget);
            tooltip.text = text;
            tooltip.AddToClassList("tooltip--shown");
            tooltip.BringToFront();
            PlaceTooltip();
        }

        // under its control with their left edges in line; with their right edges in line where it would pass the window's
        // right edge, and above the control where there's no room below
        private void PlaceTooltip()
        {
            if (tooltipTarget == null || tooltipTarget.panel == null) return;

            VisualElement window = tooltip.parent;
            Rect target = window.WorldToLocal(tooltipTarget.worldBound);
            Vector2 size = tooltip.layout.size;
            if (float.IsNaN(size.x) || float.IsNaN(size.y)) size = Vector2.zero;

            float right = window.layout.width - TooltipMargin;
            float left = target.xMin + size.x <= right ? target.xMin : target.xMax - size.x;
            float top = target.yMax + TooltipGap;
            if (top + size.y > window.layout.height - TooltipMargin) top = target.yMin - TooltipGap - size.y;

            tooltip.style.left = Mathf.Max(TooltipMargin, Mathf.Min(left, right - size.x));
            tooltip.style.top = Mathf.Max(TooltipMargin, top);
        }

        private Binding TooltipBinding(VisualElement element) =>
            tipBindings.TryGetValue(element, out Binding binding) || bindings.TryGetValue(element.name, out binding) ? binding : null;

        // the words a tooltip is made from: the binding's, or the button's own
        private string TooltipSource(VisualElement element)
        {
            Binding binding = TooltipBinding(element);
            if (binding == null) return null;
            return string.IsNullOrEmpty(binding.Tip) && element is Button button ? button.text : binding.Tip;
        }

        private string TooltipText(VisualElement element)
        {
            Binding binding = TooltipBinding(element);
            if (binding == null) return null;

            string name = TooltipSource(element);
            // the words without the symbol beside them (► Play); a button showing only a symbol (↩, −) is named by its element
            name = HasLetter(name) ? WithoutSymbols(name) : SplitName(element.name);

            if (binding.Action == null || KeybindManager.Instance == null) return name;

            string key = KeybindManager.Instance.GetKeysText(binding.Action);
            return string.IsNullOrEmpty(key) ? name : $"{name}   ·   {key}";
        }

        // the key set for an action ("Map/Action"), as tooltips name it
        public static string KeyOf(string actionPath)
        {
            KeybindManager keybinds = KeybindManager.Instance;
            return keybinds == null ? "" : keybinds.GetBindingDisplayString(keybinds.Asset.FindAction(actionPath));
        }

        private static bool HasLetter(string text)
        {
            if (string.IsNullOrEmpty(text)) return false;
            foreach (char c in text)
            {
                if (char.IsLetterOrDigit(c)) return true;
            }
            return false;
        }

        private static string WithoutSymbols(string text)
        {
            int start = 0, end = text.Length;
            while (start < end && IsSymbol(text[start])) start++;
            while (end > start && IsSymbol(text[end - 1])) end--;
            return text.Substring(start, end - start);

            bool IsSymbol(char c) => char.IsSymbol(c) || char.IsWhiteSpace(c);
        }

        private static string SplitName(string name)
        {
            var builder = new System.Text.StringBuilder();
            for (int i = 0; i < name.Length; i++)
            {
                if (i > 0 && char.IsUpper(name[i]) && !char.IsUpper(name[i - 1])) builder.Append(' ');
                builder.Append(i > 0 && char.IsUpper(name[i]) ? char.ToLower(name[i]) : name[i]);
            }
            return builder.ToString();
        }

        // lets the harnesses press a button by name as a click would
        public bool Press(string name)
        {
            if (!bindings.TryGetValue(name, out Binding binding)) return false;
            if (!IsAnyEnabled(binding)) return false;
            binding.OnClick?.Invoke();
            return true;
        }

        public IEnumerable<string> BoundNames => bindings.Keys;
    }
}
