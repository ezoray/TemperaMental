using TemperaMental.Applications.Config;
using TemperaMental.Logs;
using TemperaMental.Settings;
using UnityEngine;

namespace TemperaMental.Midi.Core
{
    public class MidiTempoEventController : MonoBehaviour
    {
        [SerializeField] MidiSettingsManager settingsManager;
        [SerializeField] MidiTempoManager tempoManager;


        public void ActionOnBpmLoaded(int newBpm)
        {
            int minBpm = ConfigRegistry.Midi.MinBpm;
            int maxBpm = settingsManager.MaxBpm;

            if (newBpm > maxBpm)
            {
                LogMan.LogTemp($"File BPM {newBpm} exceeds maximum, setting to {maxBpm}");
                newBpm = maxBpm;
            }
            else if (newBpm < minBpm)
            {
                LogMan.LogTemp($"File BPM {newBpm} is below the minimum, setting to {minBpm}");
                newBpm = minBpm;
            }

            tempoManager.SetBpm(newBpm);
        }

        // slider
        public void ActionOnBpmValueChanged(float bpm) => tempoManager.SetBpm(Mathf.RoundToInt(bpm));

        // tempo measured while following external clock
        public void ActionOnExternalTempoChanged(int bpm) => tempoManager.SetBpm(bpm);
    }
}
