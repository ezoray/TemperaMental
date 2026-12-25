using TemperaMental.Applications.Config;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Logs
{
    [DefaultExecutionOrder(-99)]
    public class LogMan : MonoBehaviour
    {
        static string info;
        static string warn;
        static string error;

        public static LogMan Instance;

        [SerializeField] UnityEvent<string> onLogMessage;
        [SerializeField] UnityEvent<string> onTempMessage;

        // everything the display has said, newest last, for the Setup page's Log (main thread only)
        public const int HistoryLimit = 100;

        public enum Level { Info, Warning, Error }

        public readonly struct Entry
        {
            public readonly System.DateTime Time;
            public readonly Level Level;
            public readonly string Text;

            public Entry(System.DateTime time, Level level, string text)
            {
                Time = time;
                Level = level;
                Text = text;
            }
        }

        static readonly System.Collections.Generic.List<Entry> history = new System.Collections.Generic.List<Entry>();

        public static System.Collections.Generic.IReadOnlyList<Entry> History => history;

        // raised after the history changes
        public static event System.Action HistoryChanged;

        public static void ClearHistory()
        {
            history.Clear();
            HistoryChanged?.Invoke();
        }

        private static void AddToHistory(Level level, string text)
        {
            history.Add(new Entry(System.DateTime.Now, level, text));
            if (history.Count > HistoryLimit) history.RemoveAt(0);

            HistoryChanged?.Invoke();
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        private static void OnRuntimeMethodLoad()
        {
            Instance = null;
            Resting = null;
            history.Clear();
            HistoryChanged = null;
        }

        void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }

            Instance = this;

            info = ConfigRegistry.Logging.ColorInfo;
            warn = ConfigRegistry.Logging.ColorWarn;
            error = ConfigRegistry.Logging.ColorError;
        }

        public static void LogTemp(string message)
        {
            if (Instance == null) return;

            AddToHistory(Level.Info, message);
            Instance.LogTempToDisplay(message);
        }

        // shown on the status line only, not kept in Setup › Log: incoming MIDI, which would soon fill its 100 entries
        // (the MIDI monitor's own log file keeps every message)
        public static void ShowTemp(string message)
        {
            if (Instance == null) return;

            Instance.LogTempToDisplay(message);
        }

        // the message the line rests on: the last lasting one
        public static string Resting { get; private set; }

        // changes that message without a new entry in Setup › Log: a page's hint that a setting has just made out of date
        public static void Amend(string message)
        {
            if (Instance == null) return;

            Resting = message;
            Instance.LogToDisplay($"<color={info}>{message}</color>");
        }

        public static void Log(string message)
        {
            ProcessLog(message, info, LogType.Log);
        }

        public static void LogWarning(string message)
        {
            ProcessLog(message, warn, LogType.Warning);
        }

        public static void LogError(string message)
        {
            ProcessLog(message, error, LogType.Error);
        }

        private static void ProcessLog(string message, string colorHex, LogType type)
        {
            if (Instance == null) return;

            Resting = message;
            string formattedMessage = $"<color={colorHex}>{message}</color>";
            AddToHistory(type == LogType.Error ? Level.Error : type == LogType.Warning ? Level.Warning : Level.Info, message);
            Instance.LogToDisplay(formattedMessage);

            switch (type)
            {
                case LogType.Warning: Debug.LogWarning(message);
                    break;

                case LogType.Error: Debug.LogError(message);
                    break;

                default: Debug.Log(message);
                    break;
            }
        }

        private void LogTempToDisplay(string message)
        {
            onTempMessage?.Invoke(message);
        }

        private void LogToDisplay(string message)
        {
            onLogMessage?.Invoke(message);
        }
    }
}
