using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.App
{
    // The clock, in the Play page's Clock section: Mode, Clock to (with a warning while it's None in Send), Clock from
    // and Start/Stop.
    public class ClockSettingsUIManager : MonoBehaviour
    {
        ClockMode mode;
        bool isStartStopSent;
        bool isClockToNone;

        private void Start()
        {
            var clock = UiRoot.Find<ClockSettingsEventController>();

            UiRoot.Bind("ClockTo", () => clock.OnClickClockTo(1), tip: "Where the clock goes");
            UiRoot.Bind("ClockFrom", () => clock.OnClickClockFrom(1), tip: "Where the clock comes from (Receive)");

            UiRoot.BindSeg("ClockModeSeg", index => { for (int i = 0; i < 3 && (int)mode != index; i++) clock.OnClickNextClockMode(); });
            UiRoot.BindSeg("StartStopSeg", index => { if ((index == 1) != isStartStopSent) clock.OnClickToggleSendStartStop(); });
        }

        public void ActionOnClockModeChanged(ClockMode newMode)
        {
            mode = newMode;
            UiRoot.SetSeg("ClockModeSeg", (int)newMode);
            UiRoot.SetEnabled("ClockFromField", newMode == ClockMode.Receive);
            ShowWarning();
        }

        public void ActionOnSendStartStopChanged(bool isSent)
        {
            isStartStopSent = isSent;
            UiRoot.SetSeg("StartStopSeg", isSent ? 1 : 0);
        }

        public void ActionOnClockFromChanged(string choice)
        {
            UiRoot.SetText("ClockFromValue", string.IsNullOrEmpty(choice) ? ConfigRegistry.UI.SameAsInText : choice);
        }

        public void ActionOnClockToChanged(string choice)
        {
            isClockToNone = choice == ConfigRegistry.Midi.ClockToNoneValue;
            ShowWarning();

            UiRoot.SetText("ClockToValue", string.IsNullOrEmpty(choice) ? ConfigRegistry.UI.SameAsOutText
                : choice == ConfigRegistry.Midi.ClockToNoneValue ? ConfigRegistry.UI.NoneText
                : choice);
        }

        // only Send sends a clock, so None only matters there
        private void ShowWarning() => UiRoot.SetClass("ClockToWarning", "warning--shown", mode == ClockMode.Send && isClockToNone);
    }
}
