using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using UnityEngine.InputSystem.Utilities;

namespace TemperaMental.Input
{
    // A key and the modifiers held with it. Primary is Cmd on the Mac and Ctrl elsewhere.
    public readonly struct KeyChord : IEquatable<KeyChord>
    {
        public readonly string Path;
        public readonly bool Primary;
        public readonly bool Shift;
        public readonly bool Alt;
        // Ctrl on the Mac, the Windows key elsewhere. No action's key has it (IsReserved): only one just pressed can
        public readonly bool Other;

        public KeyChord(string path, bool primary, bool shift, bool alt, bool other = false)
        {
            Path = path;
            Primary = primary;
            Shift = shift;
            Alt = alt;
            Other = other;
        }

        public bool IsValid => !string.IsNullOrEmpty(Path);

        public string Interactions => $"Chord(primary={(Primary ? "true" : "false")},shift={(Shift ? "true" : "false")},alt={(Alt ? "true" : "false")})";

        public bool Equals(KeyChord other) =>
            string.Equals(Path, other.Path, StringComparison.OrdinalIgnoreCase) && Primary == other.Primary &&
            Shift == other.Shift && Alt == other.Alt && Other == other.Other;

        public override bool Equals(object obj) => obj is KeyChord other && Equals(other);

        public override int GetHashCode() => (Path ?? "").ToLowerInvariant().GetHashCode() ^ (Primary ? 1 : 0) ^ (Shift ? 2 : 0) ^ (Alt ? 4 : 0);

        // e.g. "Cmd+Shift+Z" on the Mac, "Ctrl+Shift+Z" elsewhere
        public override string ToString()
        {
            if (!IsValid) return "";
            bool isMac = ChordInteraction.IsMac;
            string text = "";
            if (Other) text += isMac ? "Ctrl+" : "Win+";
            if (Primary) text += isMac ? "Cmd+" : "Ctrl+";
            if (Shift) text += "Shift+";
            if (Alt) text += isMac ? "Option+" : "Alt+";
            return text + KeyName(Path);
        }

        // the key's name on the keyboard in use (so a German layout shows its own letters), else from its path
        public static string KeyName(string path)
        {
            string name = path;
            int slash = path.LastIndexOf('/');
            string controlName = slash >= 0 ? path.Substring(slash + 1) : path;

            KeyControl key = Keyboard.current?.TryGetChildControl<KeyControl>(controlName);
            if (key != null && !string.IsNullOrWhiteSpace(key.displayName)) name = key.displayName;
            else name = InputControlPath.ToHumanReadableString(path, InputControlPath.HumanReadableStringOptions.OmitDevice);

            name = name.Replace("Left Bracket", "[").Replace("Right Bracket", "]").Replace("Control", "Ctrl");
            return name.Length == 1 ? name.ToUpperInvariant() : name;
        }
    }

    // Every keyboard action's key. The input actions asset defines the defaults (single keys, and composites for keys
    // with modifiers); at start each action becomes one key with the Chord interaction, which needs exactly its
    // modifiers held. Ctrl in the asset is Cmd on the Mac. Changed keys are saved in PlayerPrefs (KeyChords); the
    // Setup page's Keys list changes them (StartCapture, then SetChord or Swap) and puts them back. The arrows are second
    // keys for the frames and the BPM (SecondKeys), which stay whatever their actions' own keys are.
    // Works on a copy of the asset, so nothing done in play mode reaches the asset in the Editor.
    public class KeybindManager : MonoBehaviour
    {
        [SerializeField] InputActionAsset inputActionAsset;

        public static KeybindManager Instance { get; private set; }

        // after any key is changed or put back (the Setup page's key list and the tooltips follow it)
        public event Action BindingsChanged;

        public InputActionAsset Asset => asset;

        // while waiting for a key, no action fires
        public bool IsRebinding => captureAction != null;

        const string PrefsKey = "KeyChords";
        // the keys 2.0's first builds saved (Unity's binding overrides); read once, to carry them over
        const string OldPrefsKey = "KeybindOverrides";
        const string MouseMapName = "Mouse";

        // ◀ ▶ step through the frames and ▲ ▼ change the BPM, beside those actions' own keys. They can't be changed, but an
        // arrow chosen as another action's own key is that action's for as long as it has it
        static readonly (string Action, string Path, string Symbol)[] SecondKeys =
        {
            ("Select/Previous", "<Keyboard>/leftArrow", "◀"), ("Select/Next", "<Keyboard>/rightArrow", "►"),
            ("Playback/PlusBpm", "<Keyboard>/upArrow", "▲"), ("Playback/MinusBpm", "<Keyboard>/downArrow", "▼")
        };

        InputActionAsset asset;
        readonly Dictionary<InputAction, KeyChord> defaults = new Dictionary<InputAction, KeyChord>();
        readonly Dictionary<InputAction, KeyChord> current = new Dictionary<InputAction, KeyChord>();

        InputAction captureAction;
        Action<KeyChord> onCaptured;
        Action onCaptureCancelled;
        IDisposable captureListener;
        // what the listener heard, handled in Update (bindings can't change while the input system is in an update)
        KeyChord heardChord;
        bool isEscapeHeard;

        [Serializable]
        class Saved
        {
            public List<Entry> keys = new List<Entry>();
        }

        [Serializable]
        class Entry
        {
            public string action;
            public string path;
            public bool primary;
            public bool shift;
            public bool alt;
        }

        private void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }

            Instance = this;
            InputSystem.RegisterInteraction<ChordInteraction>("Chord");

            asset = InputActionAsset.FromJson(inputActionAsset.ToJson());
            asset.name = inputActionAsset.name;

            foreach (InputAction action in BindableActions())
            {
                KeyChord chord = ReadChord(action, false);
                if (chord.IsValid) defaults[action] = chord;
            }

            Dictionary<InputAction, KeyChord> saved = PlayerPrefs.HasKey(PrefsKey) ? Load() : CarryOverOldKeys();

            foreach (var pair in defaults)
            {
                KeyChord chord = saved.TryGetValue(pair.Key, out KeyChord changed) ? changed : pair.Value;
                Apply(pair.Key, chord);
            }

            ApplySecondKeys();
        }

        private void OnDestroy()
        {
            ClearCapture();
            if (Instance == this) Instance = null;
            if (asset != null) Destroy(asset);
        }

        public IEnumerable<InputActionMap> GetBindableMaps()
        {
            foreach (var map in asset.actionMaps)
            {
                if (map.name == MouseMapName) continue;
                yield return map;
            }
        }

        private IEnumerable<InputAction> BindableActions()
        {
            foreach (InputActionMap map in GetBindableMaps())
                foreach (InputAction action in map.actions)
                    yield return action;
        }

        public KeyChord GetChord(InputAction action) => action != null && current.TryGetValue(action, out KeyChord chord) ? chord : default;

        public KeyChord GetDefault(InputAction action) => action != null && defaults.TryGetValue(action, out KeyChord chord) ? chord : default;

        public string GetBindingDisplayString(InputAction action) => GetChord(action).ToString();

        // the symbol of the action's second key, or null: it has none, or another action has that key
        public string GetSecondKey(InputAction action)
        {
            foreach (var second in SecondKeys)
            {
                if (asset.FindAction(second.Action) == action) return IsFree(PlainKey(second.Path)) ? second.Symbol : null;
            }
            return null;
        }

        // every key it has, as tooltips name them: "C or ►"
        public string GetKeysText(InputAction action)
        {
            string key = GetBindingDisplayString(action);
            string second = GetSecondKey(action);
            return second == null ? key : $"{key} or {second}";
        }

        private static KeyChord PlainKey(string path) => new KeyChord(path, false, false, false);

        private bool IsFree(KeyChord chord) => FindClash(null, chord) == null;

        // whether the key differs from the one the app comes with
        public static bool IsChanged(InputAction action) =>
            Instance != null && Instance.current.TryGetValue(action, out KeyChord chord) && !chord.Equals(Instance.GetDefault(action));

        // the action that already has this key, or null
        public InputAction FindClash(InputAction action, KeyChord chord)
        {
            foreach (var pair in current)
            {
                if (pair.Key != action && pair.Value.Equals(chord)) return pair.Key;
            }
            return null;
        }

        // keys the system keeps (the window's own shortcuts), and any with the modifier that stops every key
        // (ChordInteraction), which would never fire. Escape never gets this far: it cancels the capture
        public static bool IsReserved(KeyChord chord, out string reason)
        {
            string key = chord.Path.Substring(chord.Path.LastIndexOf('/') + 1).ToLowerInvariant();
            reason = null;

            if (chord.Other)
                reason = ChordInteraction.IsMac ? "Keys can't use Ctrl on the Mac (hold Cmd instead)" : "Keys can't use the Windows key (hold Ctrl instead)";
            else if (ChordInteraction.IsMac && chord.Primary && !chord.Shift && !chord.Alt && (key == "q" || key == "h" || key == "m" || key == "tab"))
                reason = $"{chord} belongs to macOS";
            else if (!ChordInteraction.IsMac && chord.Alt && !chord.Primary && !chord.Shift && (key == "f4" || key == "enter" || key == "tab"))
                reason = $"{chord} belongs to Windows";

            return reason != null;
        }

        // waits for the next key (with any modifiers held), then calls onCaptured with it; Escape or CancelCapture
        // calls onCancelled. Nothing fires while waiting
        public void StartCapture(InputAction action, Action<KeyChord> onCaptured, Action onCancelled)
        {
            CancelCapture();
            captureAction = action;
            this.onCaptured = onCaptured;
            onCaptureCancelled = onCancelled;
            heardChord = default;
            isEscapeHeard = false;
            captureListener = InputSystem.onAnyButtonPress.Call(OnAnyButtonPress);
        }

        // on the input system's update, as each key goes down: the modifiers are those already held
        private void OnAnyButtonPress(InputControl control)
        {
            if (captureAction == null || heardChord.IsValid || isEscapeHeard) return;
            if (!(control is KeyControl key) || !(key.device is Keyboard keyboard) || IsModifier(key.keyCode)) return;

            if (key.keyCode == Key.Escape)
            {
                isEscapeHeard = true;
                return;
            }

            heardChord = new KeyChord("<Keyboard>/" + key.name, ChordInteraction.IsPrimaryHeld(keyboard),
                keyboard.shiftKey.isPressed, keyboard.altKey.isPressed, ChordInteraction.IsOtherHeld(keyboard));
        }

        public void CancelCapture()
        {
            if (captureAction == null) return;
            Action cancelled = onCaptureCancelled;
            ClearCapture();
            cancelled?.Invoke();
        }

        private void ClearCapture()
        {
            captureListener?.Dispose();
            captureListener = null;
            heardChord = default;
            isEscapeHeard = false;
            captureAction = null;
            onCaptured = null;
            onCaptureCancelled = null;
        }

        private void Update()
        {
            if (captureAction == null) return;

            if (isEscapeHeard)
            {
                CancelCapture();
                return;
            }

            if (!heardChord.IsValid) return;

            KeyChord chord = heardChord;
            Action<KeyChord> captured = onCaptured;
            ClearCapture();
            captured?.Invoke(chord);
        }

        private static bool IsModifier(Key key) =>
            key == Key.LeftShift || key == Key.RightShift || key == Key.LeftCtrl || key == Key.RightCtrl ||
            key == Key.LeftAlt || key == Key.RightAlt || key == Key.LeftMeta || key == Key.RightMeta ||
            key == Key.CapsLock || key == Key.NumLock || key == Key.ContextMenu;

        public void SetChord(InputAction action, KeyChord chord)
        {
            Apply(action, chord);
            ApplySecondKeys();
            Save();
        }

        // gives `action` the key `chord` and the action that had it `action`'s old key
        public void Swap(InputAction action, KeyChord chord, InputAction other)
        {
            KeyChord old = GetChord(action);
            Apply(other, old);
            Apply(action, chord);
            ApplySecondKeys();
            Save();
        }

        public void ResetToDefault(InputAction action)
        {
            if (!defaults.TryGetValue(action, out KeyChord chord)) return;
            Apply(action, chord);
            ApplySecondKeys();
            Save();
        }

        public void ResetAllToDefaults()
        {
            CancelCapture();
            foreach (var pair in defaults) Apply(pair.Key, pair.Value);
            ApplySecondKeys();
            Save();
        }

        // the action's key from its bindings in the asset: a single key, or a composite's key and modifiers
        private static KeyChord ReadChord(InputAction action, bool withOverrides)
        {
            if (action.bindings.Count == 0) return default;

            InputBinding root = action.bindings[0];
            string PathOf(InputBinding binding) => withOverrides ? binding.effectivePath : binding.path;

            if (!root.isComposite)
                return PathOf(root).StartsWith("<Keyboard>", StringComparison.OrdinalIgnoreCase) ? new KeyChord(PathOf(root), false, false, false) : default;

            string key = null;
            bool primary = false, shift = false, alt = false;
            for (int i = 1; i < action.bindings.Count && action.bindings[i].isPartOfComposite; i++)
            {
                InputBinding part = action.bindings[i];
                string path = PathOf(part);
                if (string.Equals(part.name, "binding", StringComparison.OrdinalIgnoreCase))
                {
                    key = path;
                    continue;
                }

                string modifier = path.ToLowerInvariant();
                primary |= modifier.Contains("ctrl") || modifier.Contains("meta");
                shift |= modifier.Contains("shift");
                alt |= modifier.Contains("alt");
            }

            return key != null && key.StartsWith("<Keyboard>", StringComparison.OrdinalIgnoreCase) ? new KeyChord(key, primary, shift, alt) : default;
        }

        // once every action has its own key, as that decides which arrows are free
        private void ApplySecondKeys()
        {
            foreach (var second in SecondKeys)
            {
                InputAction action = asset.FindAction(second.Action);
                KeyChord arrow = PlainKey(second.Path);
                Apply(action, GetChord(action), IsFree(arrow) ? arrow : default);
            }
        }

        // makes the action's binding this one key, and the second one if there is one; the map is disabled while its
        // bindings change
        private void Apply(InputAction action, KeyChord chord, KeyChord second = default)
        {
            if (!chord.IsValid) return;

            InputActionMap map = action.actionMap;
            var enabled = new List<InputAction>();
            foreach (InputAction other in map.actions)
                if (other.enabled) enabled.Add(other);
            map.Disable();

            action.RemoveAllBindingOverrides();
            while (action.bindings.Count > 0) action.ChangeBinding(0).Erase();
            action.AddBinding(chord.Path, interactions: chord.Interactions);
            if (second.IsValid) action.AddBinding(second.Path, interactions: second.Interactions);
            current[action] = chord;

            foreach (InputAction other in enabled) other.Enable();
        }

        private void Save()
        {
            var saved = new Saved();
            foreach (var pair in current)
            {
                if (pair.Value.Equals(GetDefault(pair.Key))) continue;
                saved.keys.Add(new Entry
                {
                    action = $"{pair.Key.actionMap.name}/{pair.Key.name}", path = pair.Value.Path,
                    primary = pair.Value.Primary, shift = pair.Value.Shift, alt = pair.Value.Alt
                });
            }

            PlayerPrefs.SetString(PrefsKey, JsonUtility.ToJson(saved));
            PlayerPrefs.Save();

            BindingsChanged?.Invoke();
        }

        private Dictionary<InputAction, KeyChord> Load()
        {
            var result = new Dictionary<InputAction, KeyChord>();
            try
            {
                Saved saved = JsonUtility.FromJson<Saved>(PlayerPrefs.GetString(PrefsKey));
                if (saved?.keys == null) return result;
                foreach (Entry entry in saved.keys)
                {
                    InputAction action = asset.FindAction(entry.action);
                    if (action == null || !defaults.ContainsKey(action) || string.IsNullOrEmpty(entry.path)) continue;
                    result[action] = new KeyChord(entry.path, entry.primary, entry.shift, entry.alt);
                }
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"Saved keys couldn't be read, so the defaults apply: {ex.Message}");
            }
            return result;
        }

        // the keys saved as binding overrides by earlier builds, read on the asset before it's rebuilt; saved in the
        // new form at once, so this happens only once (the old key is left as it is)
        private Dictionary<InputAction, KeyChord> CarryOverOldKeys()
        {
            var result = new Dictionary<InputAction, KeyChord>();
            if (!PlayerPrefs.HasKey(OldPrefsKey)) return result;

            try
            {
                asset.LoadBindingOverridesFromJson(PlayerPrefs.GetString(OldPrefsKey));
                foreach (var pair in defaults)
                {
                    KeyChord chord = ReadChord(pair.Key, true);
                    if (chord.IsValid && !chord.Equals(pair.Value)) result[pair.Key] = chord;
                }
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"Keys saved by an earlier version couldn't be read: {ex.Message}");
            }

            foreach (var pair in defaults) pair.Key.RemoveAllBindingOverrides();

            var saved = new Saved();
            foreach (var pair in result)
            {
                saved.keys.Add(new Entry
                {
                    action = $"{pair.Key.actionMap.name}/{pair.Key.name}", path = pair.Value.Path,
                    primary = pair.Value.Primary, shift = pair.Value.Shift, alt = pair.Value.Alt
                });
            }
            PlayerPrefs.SetString(PrefsKey, JsonUtility.ToJson(saved));
            PlayerPrefs.Save();
            return result;
        }
    }
}
