using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Logs;
using UnityEngine;

namespace TemperaMental.Settings
{
    // the switches on the Record page: each goes straight to the option picked (its place in the switch), which is saved
    // and named on the message line. One already chosen changes nothing
    public class RecordSettingsEventController : MonoBehaviour
    {
        [SerializeField] RecordSettingsManager settingsManager;

        public void OnPickMode(int option)
        {
            var mode = (RecordMode)option;
            if (settingsManager.SetMode(mode)) Save("Record mode", mode.ToString());
        }

        public void OnPickTrigger(int option)
        {
            var trigger = (RecordTrigger)option;
            if (settingsManager.SetTrigger(trigger)) Save("Trigger", trigger.ToString());
        }

        public void OnPickStartState(int option)
        {
            var startState = (RecordStartState)option;
            if (settingsManager.SetStartState(startState)) Save("Start from", startState.ToString());
        }

        public void OnPickLength(int option)
        {
            if (settingsManager.SetLength(option)) Save("Length", settingsManager.LengthLabel);
        }

        public void OnPickCountIn(int option)
        {
            if (settingsManager.SetCountIn(option)) Save("Count-in", settingsManager.CountInLabel);
        }

        public void OnPickQuantise(int option)
        {
            if (settingsManager.SetQuantise(option)) Save("Quantise", settingsManager.QuantiseLabel);
        }

        // 0 Off, 1 On
        public void OnPickKeepHold(int option)
        {
            bool isKept = option == 1;
            if (settingsManager.SetKeepHold(isKept)) Save("Keep in take", isKept ? ConfigRegistry.UI.OnText : ConfigRegistry.UI.OffText);
        }

        // 0 On the beat, 1 At the press
        public void OnPickTouchStart(int option)
        {
            bool isOnBeat = option == 0;
            if (settingsManager.SetTouchOnBeat(isOnBeat)) Save("Touch starts", isOnBeat ? "On the beat" : "At the press");
        }

        private void Save(string setting, string option)
        {
            settingsManager.SaveRecordSettings();
            LogMan.LogTemp($"{setting}: {option}");
        }
    }
}
