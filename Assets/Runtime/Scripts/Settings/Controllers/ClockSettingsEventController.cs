using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Logs;
using UnityEngine;

namespace TemperaMental.Settings
{
    // clock settings are saved, and named on the message line, as soon as they change
    public class ClockSettingsEventController : MonoBehaviour
    {
        [SerializeField] ClockSettingsManager settingsManager;

        // the Clock Mode switch: straight to the option picked, as passing through Receive would cut the clock
        public void OnPickClockMode(int option)
        {
            if ((int)settingsManager.ClockMode == option) return;

            Say("Clock mode", ((ClockMode)option).ToString());
            settingsManager.SetClockMode((ClockMode)option);
            settingsManager.SaveClockSettings();
        }

        public void OnClickToggleSendStartStop()
        {
            settingsManager.ToggleSendStartStop();
            settingsManager.SaveClockSettings();
            Say("Start/Stop", settingsManager.IsStartStopSent ? ConfigRegistry.UI.OnText : ConfigRegistry.UI.OffText);
        }

        // the names ClockTo and ClockFrom step forward through the choices (+1), for the harnesses
        public void OnClickClockFrom(int directionValue) => OnPickClockFrom(settingsManager.NextClockFrom(directionValue));

        public void OnClickClockTo(int directionValue) => OnPickClockTo(settingsManager.NextClockTo(directionValue));

        // the Clock from / to menus (Play and Setup): "" for the same as In / Out, otherwise a choice from the manager.
        // Said before the port is opened, so that one that won't open has the last word
        public void OnPickClockFrom(string choice)
        {
            if (choice == settingsManager.ClockFrom) return;

            Say("Clock from", ClockSettingsManager.ClockFromText(choice));
            settingsManager.SetClockFrom(choice);
            settingsManager.SaveClockSettings();
        }

        public void OnPickClockTo(string choice)
        {
            if (choice == settingsManager.ClockTo) return;

            Say("Clock to", ClockSettingsManager.ClockToText(choice));
            settingsManager.SetClockTo(choice);
            settingsManager.SaveClockSettings();
        }

        private static void Say(string setting, string option) => LogMan.LogTemp($"{setting}: {option}");
    }
}
