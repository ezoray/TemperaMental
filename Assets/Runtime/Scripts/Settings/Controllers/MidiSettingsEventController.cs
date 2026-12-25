using TemperaMental.Logs;
using UnityEngine;

namespace TemperaMental.Settings
{
    // the MIDI channel and max BPM are saved, and named on the message line, as soon as they change
    public class MidiSettingsEventController : MonoBehaviour
    {
        [SerializeField] MidiSettingsManager settingsManager;

        // -1 or +1 from the - and + buttons
        public void OnClickMaxBpm(int directionValue)
        {
            if (settingsManager.UpdateMaxBpm(directionValue)) Save("Max BPM", settingsManager.MaxBpm);
        }

        public void OnClickMidiChannel(int directionValue)
        {
            if (settingsManager.UpdateMidiChannel(directionValue)) Save("MIDI channel", settingsManager.MidiChannel);
        }

        private void Save(string setting, int value)
        {
            settingsManager.SaveMidiSettings();
            LogMan.LogTemp($"{setting}: {value}");
        }
    }
}
