using System.Collections.Generic;
using TemperaMental.Input;
using TemperaMental.Logs;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Setup
{
    // Setup, Keys: every key in three columns of groups, the one place keys are changed. Click a key and it waits
    // ("Press a key…") for the next key, with any modifiers held (Shift, Cmd / Ctrl, Option / Alt); Escape or a click
    // elsewhere cancels. A key another action has shows a line under the row naming it, with Swap and Cancel. A
    // changed key is amber, with ↺ beside it to put it back; Reset all keys puts every one back. The messages name an
    // action as its row does, and where that isn't enough on its own, by what it's for (NameOf).
    public class KeyListUIManager : MonoBehaviour
    {
        readonly struct Item
        {
            public readonly string Map;
            public readonly string Action;
            public readonly string Name;

            public Item(string map, string action, string name)
            {
                Map = map;
                Action = action;
                Name = name;
            }
        }

        readonly struct Group
        {
            public readonly int Column;
            public readonly string Heading;
            public readonly Item[] Items;

            public Group(int column, string heading, params Item[] items)
            {
                Column = column;
                Heading = heading;
                Items = items;
            }
        }

        const string PagesHeading = "Pages";

        static Item I(string map, string action, string name) => new Item(map, action, name);

        static readonly Group[] Layout =
        {
            new Group(0, "Playback", I("Playback", "PlayPause", "Play / pause"), I("Playback", "Stop", "Stop"), I("Playback", "Loop", "Loop"),
                I("Playback", "Reverse", "Direction"), I("Playback", "MinusBpm", "BPM down"), I("Playback", "PlusBpm", "BPM up"),
                I("Playback", "LoopStart", "Loop start"), I("Playback", "LoopEnd", "Loop end"), I("Playback", "LoopClear", "All frames"),
                I("Playback", "Tap", "Tap"), I("Playback", "Click", "Click")),
            new Group(0, PagesHeading, I("Page", "Compose", "Compose"), I("Page", "Play", "Play"), I("Page", "Transform", "Transform"),
                I("Page", "Record", "Record"), I("Page", "Sound", "Sound"), I("Page", "Setup", "Setup")),
            new Group(0, "Draw", I("Emitter", "Blue", "Blue"), I("Emitter", "Red", "Red"), I("Emitter", "Yellow", "Yellow"), I("Emitter", "Green", "Green")),

            new Group(1, "Frames", I("Select", "Start", "Start"), I("Select", "Previous", "Previous"), I("Select", "Next", "Next"),
                I("Select", "End", "End"), I("Create", "New", "New"), I("Create", "Duplicate", "Duplicate"), I("Create", "Clear", "Clear"),
                I("Create", "Delete", "Delete"), I("Create", "Copy", "Copy"), I("Create", "Paste", "Paste"), I("Create", "DeleteAll", "Delete all")),
            new Group(1, "Edit", I("Edit", "Undo", "Undo"), I("Edit", "Redo", "Redo"), I("Edit", "Erase", "Erase"),
                I("Edit", "ClearColour", "Clear colour"), I("Edit", "MoveEarlier", "Move earlier"), I("Edit", "MoveLater", "Move later")),
            new Group(1, "Record", I("Transform", "Record", "Record"), I("Takes", "Earlier", "Earlier take"), I("Takes", "Later", "Later take")),

            new Group(2, "Transform", I("Transform", "Shift", "Shift"), I("Transform", "Swap", "Swap"), I("Transform", "Rotate", "Rotate"),
                I("Transform", "Flip", "Flip"), I("Transform", "Random", "Random"), I("Transform", "Latch", "Latch"), I("Transform", "Wrap", "Wrap"),
                I("Transform", "Overlap", "Overlap"), I("Transform", "Reset", "Reset"), I("Direction", "Up", "Up"), I("Direction", "Down", "Down"), I("Direction", "Left", "Left"),
                I("Direction", "Right", "Right"), I("TransformEmitter", "Blue", "Blue"), I("TransformEmitter", "Red", "Red"),
                I("TransformEmitter", "Yellow", "Yellow"), I("TransformEmitter", "Green", "Green")),
            new Group(2, "Mute", I("Mute", "Blue", "Blue"), I("Mute", "Red", "Red"), I("Mute", "Yellow", "Yellow"), I("Mute", "Green", "Green"))
        };

        sealed class Row
        {
            public InputAction Action;
            public string DisplayName;
            public string GroupName;
            public Label Second;
            public Button Key;
            public Button Reset;
            public VisualElement Clash;
            public Label ClashText;
        }

        readonly List<Row> rows = new List<Row>();
        Row waitingRow;
        Row clashRow;
        KeyChord clashChord;
        InputAction clashWith;
        KeybindManager keybinds;

        private void Start()
        {
            keybinds = KeybindManager.Instance;
            UiRoot.Bind("ResetAllKeys", OnClickResetAll, tip: "Every key back to its default");
            UiRoot.Do(Build);
            UiRoot.SetText("KeysHelp", ChordInteraction.IsMac
                ? "Click a key, then press the new one, with Shift, Cmd or Option if you like. Escape cancels; ↺ puts a key back. Changed keys are amber."
                : "Click a key, then press the new one, with Shift, Ctrl or Alt if you like. Escape cancels; ↺ puts a key back. Changed keys are amber.");
            keybinds.BindingsChanged += Refresh;
        }

        public void ActionOnSectionChanged(int section)
        {
            if (keybinds == null) return;
            StopWaiting();
            ClearClash();
            Refresh();
        }

        private void OnDestroy()
        {
            if (keybinds != null) keybinds.BindingsChanged -= Refresh;
        }

        private void Build(VisualElement root)
        {
            VisualElement container = root.Q("KeyColumns");
            container.Clear();
            rows.Clear();

            var columns = new VisualElement[3];
            for (int i = 0; i < columns.Length; i++)
            {
                columns[i] = new VisualElement();
                columns[i].AddToClassList("key-column");
                UiRoot.AddSectionLayer(columns[i]);
                container.Add(columns[i]);
            }

            foreach (Group group in Layout)
            {
                var heading = new Label(group.Heading.ToUpperInvariant());
                heading.AddToClassList("cap");
                heading.AddToClassList("key-group");
                columns[group.Column].Add(heading);

                foreach (Item item in group.Items)
                {
                    InputAction action = keybinds.Asset.FindAction($"{item.Map}/{item.Action}");
                    if (action == null)
                    {
                        Debug.LogWarning($"Key list: no action {item.Map}/{item.Action}");
                        continue;
                    }

                    var row = new Row { Action = action, DisplayName = item.Name, GroupName = group.Heading };
                    var line = new VisualElement { name = $"{item.Map}{item.Action}Key" };
                    line.AddToClassList("key-row");
                    var name = new Label(item.Name);
                    name.AddToClassList("key-name");

                    row.Key = new Button { name = $"{item.Map}{item.Action}KeyButton" };
                    row.Key.AddToClassList("key");
                    row.Key.focusable = false;
                    row.Key.clicked += () => OnRowClicked(row);

                    // ↺ keeps its place when hidden, so the keys line up whether changed or not
                    row.Reset = new Button { name = $"{item.Map}{item.Action}KeyReset", text = "↺" };
                    row.Reset.AddToClassList("key-reset");
                    row.Reset.focusable = false;
                    row.Reset.clicked += () => OnResetClicked(row);

                    // the arrow that does the same, for the few that have one
                    row.Second = new Label { name = $"{item.Map}{item.Action}KeySecond" };
                    row.Second.AddToClassList("key-second");

                    line.Add(name);
                    line.Add(row.Second);
                    line.Add(row.Key);
                    line.Add(row.Reset);
                    columns[group.Column].Add(line);

                    // under the row while its new key is another's: who has it, Swap, Cancel
                    row.Clash = new VisualElement();
                    row.Clash.AddToClassList("key-clash");
                    row.ClashText = new Label();
                    row.ClashText.AddToClassList("key-clash-text");
                    var swap = new Button(() => OnSwapClicked(row)) { text = "Swap" };
                    swap.AddToClassList("btn");
                    swap.AddToClassList("btn--tiny");
                    swap.focusable = false;
                    var cancel = new Button(() => { ClearClash(); Refresh(); LogMan.LogTemp("Key change cancelled"); }) { text = "Cancel" };
                    cancel.AddToClassList("btn");
                    cancel.AddToClassList("btn--tiny");
                    cancel.focusable = false;
                    row.Clash.Add(row.ClashText);
                    row.Clash.Add(swap);
                    row.Clash.Add(cancel);
                    columns[group.Column].Add(row.Clash);

                    rows.Add(row);
                }
            }

            // a click anywhere but the waiting key stops waiting (a click on another key then starts on that one)
            root.RegisterCallback<PointerDownEvent>(evt =>
            {
                if (waitingRow != null && evt.target != waitingRow.Key) StopWaiting();
            }, TrickleDown.TrickleDown);

            UiRoot.MarkEnds(container);
            Refresh();
        }

        private void Refresh()
        {
            foreach (Row row in rows)
            {
                bool isWaiting = row == waitingRow;
                bool isClash = row == clashRow;
                bool isChanged = KeybindManager.IsChanged(row.Action);

                row.Key.text = isWaiting ? "Press a key…" : isClash ? clashChord.ToString() : keybinds.GetBindingDisplayString(row.Action);
                string second = keybinds.GetSecondKey(row.Action);
                row.Second.text = second == null ? "" : $"{second}  or";
                row.Key.EnableInClassList("key--waiting", isWaiting);
                row.Key.EnableInClassList("key--clash", isClash);
                row.Key.EnableInClassList("key--changed", !isWaiting && !isClash && isChanged);
                row.Reset.style.visibility = isChanged && !isWaiting && !isClash ? Visibility.Visible : Visibility.Hidden;
                row.Clash.EnableInClassList("key-clash--shown", isClash);
            }
        }

        private void OnRowClicked(Row row)
        {
            ClearClash();

            if (row == waitingRow)
            {
                StopWaiting();
                return;
            }

            waitingRow = row;
            Refresh();
            LogMan.LogTemp($"Press a key for {NameOf(row)}. Escape cancels");
            keybinds.StartCapture(row.Action, chord => OnCaptured(row, chord), () =>
            {
                if (waitingRow == row) waitingRow = null;
                Refresh();
            });
        }

        private void StopWaiting()
        {
            if (waitingRow == null) return;
            waitingRow = null;
            keybinds.CancelCapture();
            Refresh();
        }

        // the key pressed while waiting: kept, refused, or (if another action has it) offered as a swap
        private void OnCaptured(Row row, KeyChord chord)
        {
            waitingRow = null;

            if (KeybindManager.IsReserved(chord, out string reason))
            {
                LogMan.Log($"{reason}, so {NameOf(row)} stays {keybinds.GetBindingDisplayString(row.Action)}");
            }
            else if (chord.Equals(keybinds.GetChord(row.Action)))
            {
                LogMan.LogTemp($"{StartWith(row)} is already {chord}");
            }
            else
            {
                InputAction other = keybinds.FindClash(row.Action, chord);
                if (other == null)
                {
                    keybinds.SetChord(row.Action, chord);
                    LogMan.Log($"{StartWith(row)} is now {chord}");
                }
                else
                {
                    clashRow = row;
                    clashChord = chord;
                    clashWith = other;
                    row.ClashText.text = $"{chord} is {NameOf(other)}'s key";
                }
            }

            Refresh();
        }

        private void OnSwapClicked(Row row)
        {
            if (row != clashRow || clashWith == null) return;

            InputAction other = clashWith;
            KeyChord chord = clashChord;
            string oldKey = keybinds.GetBindingDisplayString(row.Action);
            ClearClash();
            keybinds.Swap(row.Action, chord, other);
            LogMan.Log($"{StartWith(row)} is now {chord}, and {NameOf(other)} is {oldKey}");
            Refresh();
        }

        private void ClearClash()
        {
            clashRow = null;
            clashWith = null;
            clashChord = default;
        }

        private void OnResetClicked(Row row)
        {
            if (!KeybindManager.IsChanged(row.Action)) return;

            ClearClash();
            KeyChord chord = keybinds.GetDefault(row.Action);
            InputAction other = keybinds.FindClash(row.Action, chord);
            if (other != null)
            {
                // its own key went to another action since: swap them back
                keybinds.Swap(row.Action, chord, other);
                LogMan.Log($"{StartWith(row)} is back to {chord}, and {NameOf(other)} is {keybinds.GetBindingDisplayString(other)}");
            }
            else
            {
                keybinds.ResetToDefault(row.Action);
                LogMan.Log($"{StartWith(row)} is back to {chord}");
            }
            Refresh();
        }

        private string NameOf(InputAction action)
        {
            Row row = rows.Find(r => r.Action == action);
            return row != null ? NameOf(row) : action.name;
        }

        // "Loop", "the Record page" for a page's key, or "Mute Blue" where other groups have the name too
        private string NameOf(Row row)
        {
            if (row.GroupName == PagesHeading) return $"the {row.DisplayName} page";

            bool isShared = rows.Exists(r => r != row && r.GroupName != PagesHeading && r.DisplayName == row.DisplayName);
            return isShared ? $"{row.GroupName} {row.DisplayName}" : row.DisplayName;
        }

        // the name to start a message with: "The Record page is now F7"
        private string StartWith(Row row)
        {
            string name = NameOf(row);
            return char.ToUpperInvariant(name[0]) + name.Substring(1);
        }

        public void OnClickResetAll()
        {
            StopWaiting();
            ClearClash();
            keybinds.ResetAllToDefaults();
            LogMan.Log("Every key is back to its default");
        }
    }
}
