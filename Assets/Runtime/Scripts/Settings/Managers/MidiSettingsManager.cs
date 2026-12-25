using TemperaMental.Applications.Config;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Settings
{
    public class MidiSettingsManager : MonoBehaviour
    {
        string channelPrefsKey;
        string maxBpmPrefsKey;

        int midiChannel;
        int midiChannelCount;
        int maxBpm;
        int defaultMaxBpm;
        int minimumMaxBpm;

        [SerializeField] UnityEvent<int> onMidiChannelChanged;
        [SerializeField] UnityEvent<int> onMaxBpmChanged;

        private void Awake()
        {
            channelPrefsKey = ConfigRegistry.Midi.MidiChannelPrefsKey;
            maxBpmPrefsKey = ConfigRegistry.Midi.MaxBpmPrefsKey;

            midiChannelCount = ConfigRegistry.Midi.MidiChannelCount;
            midiChannel = Mathf.Clamp(PlayerPrefs.GetInt($"{channelPrefsKey}", ConfigRegistry.Midi.DefaultMidiChannel), 1, midiChannelCount);

            onMidiChannelChanged?.Invoke(midiChannel);

            minimumMaxBpm = ConfigRegistry.Midi.MinimumMaxBpm;
            defaultMaxBpm = ConfigRegistry.Midi.MaxBpm;
            maxBpm = Mathf.Clamp(PlayerPrefs.GetInt($"{maxBpmPrefsKey}", ConfigRegistry.Midi.MaxBpm), minimumMaxBpm, defaultMaxBpm);

            onMaxBpmChanged?.Invoke(maxBpm);
        }

        // both are false at either end, where nothing changes
        public bool UpdateMaxBpm(int directionValue)
        {
            int newMaxBpm = Mathf.Clamp(maxBpm + directionValue * 100, minimumMaxBpm, defaultMaxBpm);
            if (newMaxBpm == maxBpm) return false;

            maxBpm = newMaxBpm;
            onMaxBpmChanged?.Invoke(maxBpm);
            return true;
        }

        public bool UpdateMidiChannel(int directionValue)
        {
            int newChannel = Mathf.Clamp(midiChannel + directionValue, 1, midiChannelCount);
            if (newChannel == midiChannel) return false;

            midiChannel = newChannel;
            onMidiChannelChanged?.Invoke(midiChannel);
            return true;
        }

        public void SaveMidiSettings()
        {
            PlayerPrefs.SetInt($"{channelPrefsKey}", midiChannel);
            PlayerPrefs.SetInt($"{maxBpmPrefsKey}", maxBpm);
            PlayerPrefs.Save();
        }

        public int MaxBpm { get => maxBpm; }

        public int MidiChannel => midiChannel;
    }
}
