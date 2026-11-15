using System.Collections.Generic;
using TemperaMental.Input;
using TemperaMental.Logs;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;

namespace TemperaMental.UI.Setup
{
    // The Setup page's Keys: every key in three columns, grouped by job. Click a key and press the new one (Escape
    // cancels; a key already used is refused, as with right-click on a button); right-click puts back its default;
    // Reset all keys puts back all of them. Keys you've changed are cyan. The rows are made from templates at start.
    public class KeyListUIManager : MonoBehaviour
    {
        [Tooltip("The three columns, left to right; rows are placed from each one's top")]
        [SerializeField] RectTransform[] columns = new RectTransform[3];

        [SerializeField] TextMeshProUGUI headingTemplate;
        [SerializeField] KeyListRow rowTemplate;

        const float HeadingGap = 7f;
        const float HeadingHeight = 14f;
        const float RowHeight = 15f;
        const float RowGap = 2f;

        // (action map, action, what it's called in the list)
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

        readonly List<KeyListRow> rows = new List<KeyListRow>();
        KeyListRow waitingRow;
        KeybindManager keybinds;

        private void Start()
        {
            keybinds = KeybindManager.Instance;

            Build();
            Refresh();

            keybinds.BindingsChanged += Refresh;
        }

        // the Setup page's sections: key caps are sized when the list is shown
        public void ActionOnSectionChanged(int section)
        {
            if (keybinds != null) Refresh();
        }

        private void OnDestroy()
        {
            if (keybinds != null) keybinds.BindingsChanged -= Refresh;
        }

        private void Build()
        {
            headingTemplate.gameObject.SetActive(false);
            rowTemplate.gameObject.SetActive(false);

            var columnTops = new float[columns.Length];

            foreach (Group group in Layout)
            {
                RectTransform column = columns[group.Column];
                float y = columnTops[group.Column];

                if (y < 0f) y -= HeadingGap;

                TextMeshProUGUI heading = Instantiate(headingTemplate, column);
                heading.gameObject.SetActive(true);
                heading.name = group.Heading + "Heading";
                heading.text = group.Heading;
                Place((RectTransform)heading.transform, y, HeadingHeight);
                y -= HeadingHeight + RowGap;

                foreach (Item item in group.Items)
                {
                    InputAction action = keybinds.Asset.FindAction($"{item.Map}/{item.Action}");

                    if (action == null)
                    {
                        Debug.LogWarning($"Key list: no action {item.Map}/{item.Action}");
                        continue;
                    }

                    KeyListRow row = Instantiate(rowTemplate, column);
                    row.gameObject.SetActive(true);
                    row.name = $"{item.Map}{item.Action}Key";
                    row.Init(action, item.Name, OnRowClicked, OnRowRightClicked);
                    Place((RectTransform)row.transform, y, RowHeight);
                    y -= RowHeight + RowGap;

                    rows.Add(row);
                }

                columnTops[group.Column] = y;
            }
        }

        // a full-width line at this distance from the column's top
        private static void Place(RectTransform rect, float y, float height)
        {
            rect.anchorMin = new Vector2(0f, 1f);
            rect.anchorMax = new Vector2(1f, 1f);
            rect.pivot = new Vector2(0.5f, 1f);
            rect.anchoredPosition = new Vector2(0f, y);
            rect.sizeDelta = new Vector2(0f, height);
        }

        private void Refresh()
        {
            foreach (KeyListRow row in rows)
            {
                row.Show(ShortKeyName(keybinds.GetBindingDisplayString(row.Action)), KeybindManager.IsChanged(row.Action), row == waitingRow);
            }
        }

        // short enough for the key cap
        private static string ShortKeyName(string key)
        {
            return key.Replace("Control", "Ctrl").Replace("Backspace", "Bksp").Replace("Left Bracket", "[").Replace("Right Bracket", "]");
        }

        private void OnRowClicked(KeyListRow row)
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

        private void OnRowRightClicked(KeyListRow row)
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
