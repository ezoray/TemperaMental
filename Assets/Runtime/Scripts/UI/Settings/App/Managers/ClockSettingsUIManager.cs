using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.App
{
    // The clock: Clock, To, From and Start/Stop in the Play row, and the same on the Play page.
    public class ClockSettingsUIManager : MonoBehaviour
    {
        ClockMode mode;
        bool isStartStopSent;

        private void Start()
        {
            var clock = UiRoot.Find<ClockSettingsEventController>();

            UiRoot.Bind("ClockMode", () => clock.OnClickNextClockMode(), tip: "Internal, Send or Receive");
            UiRoot.Bind("ClockTo", () => clock.OnClickClockTo(1), tip: "Where the clock goes");
            UiRoot.Bind("ClockFrom", () => clock.OnClickClockFrom(1), tip: "Where the clock comes from (Receive)");
            UiRoot.Bind("StartStop", () => clock.OnClickToggleSendStartStop(), tip: "Send Start, Stop and Continue with the clock");

            UiRoot.BindSeg("ClockModeSeg", index => { for (int i = 0; i < 3 && (int)mode != index; i++) clock.OnClickNextClockMode(); });
            UiRoot.BindSeg("StartStopSeg", index => { if ((index == 1) != isStartStopSent) clock.OnClickToggleSendStartStop(); });
        }

        public void ActionOnClockModeChanged(ClockMode newMode)
        {
            mode = newMode;
            UiRoot.SetText("ClockModeValue", newMode.ToString());
            UiRoot.SetClass("ClockMode", "row-btn--on", newMode != ClockMode.Internal);
            UiRoot.SetSeg("ClockModeSeg", (int)newMode);
            UiRoot.SetEnabled("ClockFromField", newMode == ClockMode.Receive);
        }

        public void ActionOnSendStartStopChanged(bool isSent)
        {
            isStartStopSent = isSent;
            UiRoot.SetText("StartStopValue", isSent ? "On" : "Off");
            UiRoot.SetClass("StartStop", "row-btn--on", isSent);
            UiRoot.SetSeg("StartStopSeg", isSent ? 1 : 0);
        }

        public void ActionOnClockFromChanged(string choice)
        {
            UiRoot.SetText("ClockFromValue", string.IsNullOrEmpty(choice) ? ConfigRegistry.UI.SameAsInText : choice);
        }

        public void ActionOnClockToChanged(string choice)
        {
            UiRoot.SetText("ClockToValue", string.IsNullOrEmpty(choice) ? ConfigRegistry.UI.SameAsOutText
                : choice == ConfigRegistry.Midi.ClockToNoneValue ? ConfigRegistry.UI.NoneText
                : choice);
        }
    }
}
