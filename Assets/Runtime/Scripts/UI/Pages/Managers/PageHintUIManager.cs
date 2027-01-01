using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.Output;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Pages
{
    // When a page opens, the display's message line says what to do there, or what's missing first
    public class PageHintUIManager : MonoBehaviour
    {
        [SerializeField] FrameManager frameManager;
        [Tooltip("The In device's router: recording from the Tempera needs it")]
        [SerializeField] MidiInputRouter inputRouter;
        [SerializeField] ClockSettingsManager clockSettings;

        MidiOutputScheduler outputScheduler;
        RecordSettingsManager recordSettings;

        bool isStarted;
        AppPage shownPage;
        string shownHint;

        private void Awake()
        {
            outputScheduler = UiRoot.Find<MidiOutputScheduler>();
            recordSettings = UiRoot.Find<RecordSettingsManager>();
            if (recordSettings != null) recordSettings.TriggerChanged += FollowTrigger;
        }

        private void OnDestroy()
        {
            if (recordSettings != null) recordSettings.TriggerChanged -= FollowTrigger;
        }

        // the first page's hint leaves a warning or an error from starting up (no MIDI devices, a port that wouldn't open)
        // on the line
        public void ActionOnPageChanged(AppPage page)
        {
            bool isStarting = !isStarted;
            isStarted = true;
            shownPage = page;

            if (isStarting && IsWarningShown()) return;

            shownHint = GetHint(page);
            LogMan.Log(shownHint);
        }

        // Record's hint names what starts a recording, so while the line rests on it, it changes with the Trigger
        private void FollowTrigger()
        {
            if (shownPage != AppPage.Record || LogMan.Resting != shownHint) return;

            shownHint = GetHint(shownPage);
            LogMan.Amend(shownHint);
        }

        private static bool IsWarningShown()
        {
            var history = LogMan.History;
            return history.Count > 0 && history[history.Count - 1].Level != LogMan.Level.Info;
        }

        private string GetHint(AppPage page)
        {
            switch (page)
            {
                case AppPage.Compose:
                    return "Draw, then New or Duplicate for the next frame";

                case AppPage.Play:
                    // a clock with nowhere to go is said in the status line and under Clock to
                    string playKey = UiRoot.KeyOf("Playback/PlayPause");
                    return outputScheduler != null && !outputScheduler.HasOutput
                        ? $"{playKey} plays on the grid only until you choose an Out"
                        : $"{playKey} plays from the current frame";

                case AppPage.Transform:
                    if (IsFrameEmpty()) return "Draw some emitters first, then transform them";
                    return "Pick a transform, then press a direction";

                case AppPage.Record:
                    if (inputRouter != null && !inputRouter.IsListening) return "Choose the Tempera as In to record";
                    return (recordSettings != null ? recordSettings.Trigger : RecordTrigger.Either) switch
                    {
                        RecordTrigger.Start => "Press Record, then Play",
                        RecordTrigger.Touch => "Press Record, then touch the Tempera",
                        RecordTrigger.Now => "Press Record to start recording",
                        _ => "Press Record, then Play or touch the Tempera"
                    };

                case AppPage.Sound:
                    return "Changed values sent in real time";

                default:
                    return "Set these once to match your Tempera";
            }
        }

        private bool IsFrameEmpty()
        {
            if (frameManager == null) return false;

            var frame = frameManager.PublishedCurrentFrame;
            if (frame == null) return true;

            foreach (ulong group in frame.StartGroups)
            {
                if (group != 0) return false;
            }
            return true;
        }
    }
}
