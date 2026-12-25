using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using TemperaMental.Logs;
using TemperaMental.Midi.Input;
using UnityEngine;
using UnityEngine.UIElements;
using TemperaMental.UI.Toolkit;

namespace TemperaMental.UI.Setup
{
    // The Setup page's Log: everything the display has said (LogMan's history, temporary messages too), newest last,
    // with the time; warnings amber, errors red. Copy all, Show MIDI log file (the MIDI monitor's log, selected in
    // Finder or Explorer) and Clear. Redrawn only while shown.
    public class LogListUIManager : MonoBehaviour
    {
        [SerializeField] MidiMonitor midiMonitor;

        bool isDirty = true;

        private void Awake()
        {
            LogMan.HistoryChanged += MarkDirty;
        }

        private void OnDestroy()
        {
            LogMan.HistoryChanged -= MarkDirty;
        }

        private void MarkDirty() => isDirty = true;

        // the Setup page's sections: the Log is redrawn when it's shown
        public void ActionOnSectionChanged(int section) => isDirty = true;

        private void Start()
        {
            UiRoot.Bind("CopyAll", OnClickCopyAll, tip: "Copy the log as text");
            UiRoot.Bind("ShowMidiLog", OnClickShowMidiLog, tip: "Show the MIDI monitor's log file");
            UiRoot.Bind("ClearLog", OnClickClear, tip: "Clear the log");
        }

        private void LateUpdate()
        {
            if (!isDirty || UiRoot.Instance == null || !UiRoot.Instance.IsReady) return;

            ScrollView list = UiRoot.Instance.Root.Q<ScrollView>("LogList");
            // only while it's shown: the Setup page with its Log section
            VisualElement root = UiRoot.Instance.Root;
            if (list == null || !root.Q("PageSetup").ClassListContains("page--shown") || !root.Q("SetupLog").ClassListContains("sound-section--shown")) return;

            isDirty = false;
            Redraw(list);
        }

        private void Redraw(ScrollView list)
        {
            list.Clear();

            var history = LogMan.History;

            for (int i = 0; i < history.Count; i++)
            {
                LogMan.Entry entry = history[i];

                var row = new VisualElement();
                row.AddToClassList("log-entry");
                var time = new Label(entry.Time.ToString("HH:mm:ss"));
                time.AddToClassList("log-time");
                // the message as plain text: no rich text tags taken from it
                var text = new Label(entry.Text) { enableRichText = false };
                text.AddToClassList("log-text");
                text.EnableInClassList("log-text--warning", entry.Level == LogMan.Level.Warning);
                text.EnableInClassList("log-text--error", entry.Level == LogMan.Level.Error);
                row.Add(time);
                row.Add(text);
                list.Add(row);
            }

            if (history.Count == 0)
            {
                var none = new Label("Nothing yet");
                none.AddToClassList("log-time");
                none.style.width = StyleKeyword.Auto;
                none.style.paddingLeft = 10;
                list.Add(none);
            }

            // newest at the bottom, in view
            list.schedule.Execute(() => list.scrollOffset = new Vector2(0, float.MaxValue)).ExecuteLater(1);
        }

        public void OnClickCopyAll()
        {
            var plain = new StringBuilder();

            foreach (LogMan.Entry entry in LogMan.History)
            {
                plain.Append(entry.Time.ToString("HH:mm:ss")).Append("  ").Append(entry.Text).Append('\n');
            }

            GUIUtility.systemCopyBuffer = plain.ToString();
            int count = LogMan.History.Count;
            LogMan.LogTemp($"Copied {count} message{(count == 1 ? "" : "s")}");
        }

        public void OnClickClear()
        {
            LogMan.ClearHistory();
        }

        // shows the MIDI monitor's log file in Finder or Explorer
        public void OnClickShowMidiLog()
        {
            string path = midiMonitor != null ? midiMonitor.LogPath : null;

            if (string.IsNullOrEmpty(path))
            {
                LogMan.LogTemp("The MIDI log isn't being written");
                return;
            }

            try
            {
                bool exists = File.Exists(path);
                string folder = Path.GetDirectoryName(path);

                switch (Application.platform)
                {
                    case RuntimePlatform.OSXPlayer:
                    case RuntimePlatform.OSXEditor:
                        Process.Start("open", exists ? $"-R \"{path}\"" : $"\"{folder}\"");
                        break;

                    case RuntimePlatform.WindowsPlayer:
                    case RuntimePlatform.WindowsEditor:
                        Process.Start("explorer.exe", exists ? $"/select,\"{path}\"" : $"\"{folder}\"");
                        break;

                    default:
                        Application.OpenURL("file://" + folder);
                        break;
                }
            }
            catch (Exception ex)
            {
                LogMan.LogWarning($"Couldn't show the MIDI log: {ex.Message}");
            }
        }
    }
}
