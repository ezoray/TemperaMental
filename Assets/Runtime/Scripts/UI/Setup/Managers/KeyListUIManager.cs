using System.Collections.Generic;
using TemperaMental.Input;
using TemperaMental.Logs;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Setup
{
    // Setup, Keys: every key in three columns of groups. Click a key, then press the new one (Escape cancels);
    // right-click puts it back; changed keys are amber. Rebinding from a button's right-click shows here too.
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

        static Item I(string map, string action, string name) => new Item(map, action, name);

        static readonly Group[] Layout =
        {
            new Group(0, "Playback", I("Playback", "PlayPause", "Play / pause"), I("Playback", "Stop", "Stop"), I("Playback", "Loop", "Loop"),
                I("Playback", "Reverse", "Direction"), I("Playback", "MinusBpm", "BPM down"), I("Playback", "PlusBpm", "BPM up"),
                I("Playback", "LoopStart", "Loop start"), I("Playback", "LoopEnd", "Loop end"), I("Playback", "LoopClear", "All frames"),
                I("Playback", "Tap", "Tap"), I("Playback", "Click", "Click")),
            new Group(0, "Pages", I("Page", "Compose", "Compose"), I("Page", "Play", "Play"), I("Page", "Transform", "Transform"),
                I("Page", "Record", "Record"), I("Page", "Sound", "Sound"), I("Page", "Setup", "Setup")),
            new Group(0, "Draw", I("Emitter", "Blue", "Blue"), I("Emitter", "Red", "Red"), I("Emitter", "Yellow", "Yellow"), I("Emitter", "Green", "Green")),

            new Group(1, "Frames", I("Select", "Start", "Start"), I("Select", "Previous", "Previous"), I("Select", "Next", "Next"),
                I("Select", "End", "End"), I("Create", "New", "New"), I("Create", "Duplicate", "Duplicate"), I("Create", "Clear", "Clear"),
                I("Create", "Delete", "Delete"), I("Create", "Copy", "Copy"), I("Create", "Paste", "Paste"), I("Create", "DeleteAll", "Delete all")),
            new Group(1, "Edit", I("Edit", "Undo", "Undo"), I("Edit", "Redo", "Redo"), I("Edit", "Erase", "Erase"),
                I("Edit", "ClearColour", "Clear colour"), I("Edit", "MoveEarlier", "Move earlier"), I("Edit", "MoveLater", "Move later")),
            new Group(1, "Record", I("Transform", "Record", "Record"), I("Takes", "Earlier", "Earlier take"), I("Takes", "Later", "Later take")),

            new Group(2, "Transform", I("Transform", "Random", "Random"), I("Transform", "Flip", "Flip"), I("Transform", "Rotate", "Rotate"),
                I("Transform", "Swap", "Swap"), I("Transform", "Shift", "Shift"), I("Transform", "Latch", "Latch"), I("Transform", "Wrap", "Wrap"),
                I("Transform", "Reset", "Reset"), I("Direction", "Up", "Up"), I("Direction", "Down", "Down"), I("Direction", "Left", "Left"),
                I("Direction", "Right", "Right"), I("TransformEmitter", "Blue", "Blue"), I("TransformEmitter", "Red", "Red"),
                I("TransformEmitter", "Yellow", "Yellow"), I("TransformEmitter", "Green", "Green")),
            new Group(2, "Mute", I("Mute", "Blue", "Blue"), I("Mute", "Red", "Red"), I("Mute", "Yellow", "Yellow"), I("Mute", "Green", "Green"))
        };

        sealed class Row
        {
            public InputAction Action;
            public string DisplayName;
            public Button Key;
        }

        readonly List<Row> rows = new List<Row>();
        Row waitingRow;
        KeybindManager keybinds;

        private void Start()
        {
            keybinds = KeybindManager.Instance;
            UiRoot.Bind("ResetAllKeys", OnClickResetAll, tip: "Every key back to its default");
            UiRoot.Do(Build);
            keybinds.BindingsChanged += Refresh;
        }

        public void ActionOnSectionChanged(int section)
        {
            if (keybinds != null) Refresh();
        }

        private void OnDestroy()
        {
            if (keybinds != null) keybinds.BindingsChanged -= Refresh;
        }

        private void Build(VisualElement root)
        {
            VisualElement container = root.Q("KeyColumns");
            container.Clear();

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

                    var row = new Row { Action = action, DisplayName = item.Name };
                    var line = new VisualElement { name = $"{item.Map}{item.Action}Key" };
                    line.AddToClassList("key-row");
                    var name = new Label(item.Name);
                    name.AddToClassList("key-name");
                    row.Key = new Button { name = $"{item.Map}{item.Action}KeyButton" };
                    row.Key.AddToClassList("key");
                    row.Key.clicked += () => OnRowClicked(row);
                    row.Key.RegisterCallback<PointerDownEvent>(evt =>
                    {
                        if (evt.button == 1) OnRowRightClicked(row);
                    }, TrickleDown.TrickleDown);
                    line.Add(name);
                    line.Add(row.Key);
                    columns[group.Column].Add(line);
                    rows.Add(row);
                }
            }

            UiRoot.MarkEnds(container);
            Refresh();
        }

        private void Refresh()
        {
            foreach (Row row in rows)
            {
                bool isWaiting = row == waitingRow;
                row.Key.text = isWaiting ? "Press a key" : ShortKeyName(keybinds.GetBindingDisplayString(row.Action));
                row.Key.EnableInClassList("key--waiting", isWaiting);
                row.Key.EnableInClassList("key--changed", !isWaiting && KeybindManager.IsChanged(row.Action));
            }
        }

        private static string ShortKeyName(string key)
        {
            return key.Replace("Control", "Ctrl").Replace("Left Bracket", "[").Replace("Right Bracket", "]");
        }

        private void OnRowClicked(Row row)
        {
            if (keybinds.IsRebinding) return;

            waitingRow = row;
            Refresh();
            LogMan.LogTemp($"Press a key for {row.DisplayName}. Escape cancels");

            keybinds.StartRebind(row.Action,
                action =>
                {
                    waitingRow = null;
                    Refresh();
                    LogMan.Log($"{row.DisplayName} is now {ShortKeyName(keybinds.GetBindingDisplayString(action))}");
                },
                (action, conflict) =>
                {
                    waitingRow = null;
                    Refresh();
                    LogMan.Log(conflict == null
                        ? $"{row.DisplayName} can't be changed"
                        : $"That key is already used ({conflict}), so {row.DisplayName} stays as it was");
                },
                () =>
                {
                    waitingRow = null;
                    Refresh();
                    LogMan.LogTemp("Key change cancelled");
                });
        }

        private void OnRowRightClicked(Row row)
        {
            if (keybinds.IsRebinding) return;

            if (!KeybindManager.IsChanged(row.Action))
            {
                LogMan.LogTemp($"{row.DisplayName} already has its own key");
                return;
            }

            keybinds.ResetToDefault(row.Action);
            LogMan.Log($"{row.DisplayName} is back to {ShortKeyName(keybinds.GetBindingDisplayString(row.Action))}");
        }

        public void OnClickResetAll()
        {
            keybinds.ResetAllToDefaults();
            LogMan.Log("Every key is back to its default");
        }
    }
}
