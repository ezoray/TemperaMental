using UnityEngine;

namespace TemperaMental.Settings
{
    // clock settings are saved as soon as they change
    public class ClockSettingsEventController : MonoBehaviour
    {
        [SerializeField] ClockSettingsManager settingsManager;

        // the Play page's Clock button steps through Internal, Send and Receive
        public void OnClickNextClockMode()
        {
            settingsManager.StepClockMode(1);
            settingsManager.SaveClockSettings();
        }

        public void OnClickToggleSendStartStop()
        {
            settingsManager.ToggleSendStartStop();
            settingsManager.SaveClockSettings();
        }

        // the Play page's To and From buttons step forward through the choices (+1)
        public void OnClickClockFrom(int directionValue)
        {
            settingsManager.StepClockFrom(directionValue);
            settingsManager.SaveClockSettings();
        }

        public void OnClickClockTo(int directionValue)
        {
            settingsManager.StepClockTo(directionValue);
            settingsManager.SaveClockSettings();
        }

        // the Clock from / to menus (Play and Setup): "" for the same as In / Out, otherwise a choice from the manager
        public void OnPickClockFrom(string choice)
        {
            if (choice == settingsManager.ClockFrom) return;
            settingsManager.SetClockFrom(choice);
            settingsManager.SaveClockSettings();
        }

        public void OnPickClockTo(string choice)
        {
            if (choice == settingsManager.ClockTo) return;
            settingsManager.SetClockTo(choice);
            settingsManager.SaveClockSettings();
        }
    }
}
