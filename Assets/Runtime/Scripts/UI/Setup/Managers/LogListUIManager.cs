using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using TemperaMental.Logs;
using TemperaMental.Midi.Input;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace TemperaMental.UI.Setup
{
    // The Setup page's Log: everything the display has said (LogMan's history, temporary messages too), newest last,
    // with the time; warnings amber, errors red. Copy all, Show MIDI log file (the MIDI monitor's log, selected in
    // Finder or Explorer) and Clear. Redrawn only while shown.
    public class LogListUIManager : MonoBehaviour
    {
        [SerializeField] TextMeshProUGUI logText;
        [SerializeField] ScrollRect scrollRect;
        [SerializeField] MidiMonitor midiMonitor;

        const string TimeColour = "#4FA24F";
        const string InfoColour = "#6CF26C";
        const string WarningColour = "#F2C86C";
        const string ErrorColour = "#FF8A7A";
        const string MessageIndent = "21%";

        readonly StringBuilder builder = new StringBuilder();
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

        private void LateUpdate()
        {
            if (!isDirty || !logText.gameObject.activeInHierarchy) return;

            isDirty = false;
            Redraw();
        }

        private void Redraw()
        {
            builder.Clear();

            var history = LogMan.History;

            for (int i = 0; i < history.Count; i++)
            {
                LogMan.Entry entry = history[i];
                string colour = entry.Level == LogMan.Level.Error ? ErrorColour : entry.Level == LogMan.Level.Warning ? WarningColour : InfoColour;

                if (i > 0) builder.Append('\n');
                // a long message wraps under itself, not under the time
                builder.Append("<color=").Append(TimeColour).Append('>').Append(entry.Time.ToString("HH:mm:ss")).Append("</color>");
                builder.Append("<indent=").Append(MessageIndent).Append("><color=").Append(colour).Append("><noparse>").Append(entry.Text)
                    .Append("</noparse></color></indent>");
            }

            if (history.Count == 0) builder.Append("<color=").Append(TimeColour).Append(">Nothing yet</color>");

            logText.text = builder.ToString();

            // newest at the bottom, in view
            Canvas.ForceUpdateCanvases();
            if (scrollRect != null) scrollRect.verticalNormalizedPosition = 0f;
        }

        public void OnClickCopyAll()
        {
            var plain = new StringBuilder();

            foreach (LogMan.Entry entry in LogMan.History)
            {
                plain.Append(entry.Time.ToString("HH:mm:ss")).Append("  ").Append(entry.Text).Append('\n');
            }

            GUIUtility.systemCopyBuffer = plain.ToString();
            LogMan.LogTemp($"Copied {LogMan.History.Count} messages");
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
