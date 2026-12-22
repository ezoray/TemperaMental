using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Input;
using TemperaMental.Settings;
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

        bool isStarted;

        // the first page's hint leaves a warning or an error from starting up (no MIDI devices, a port that wouldn't open)
        // on the line
        public void ActionOnPageChanged(AppPage page)
        {
            bool isStarting = !isStarted;
            isStarted = true;

            if (isStarting && IsWarningShown()) return;

            LogMan.Log(GetHint(page));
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
                    // Clock to None is said once, under Clock to in the Clock section
                    return "Space plays from the current frame";

                case AppPage.Transform:
                    if (IsFrameEmpty()) return "Draw some emitters first, then transform them";
                    return "Pick a transform, then press a direction";

                case AppPage.Record:
                    if (inputRouter != null && !inputRouter.IsListening) return "Choose the Tempera as In to record";
                    return "Press Record, then touch the Tempera";

                case AppPage.Sound:
                    return "Values are sent as you move them";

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
