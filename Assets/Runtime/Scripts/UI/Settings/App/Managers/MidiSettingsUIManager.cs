using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.App
{
    // The MIDI channel and Max BPM on the Setup page.
    public class MidiSettingsUIManager : MonoBehaviour
    {
        private void Start()
        {
            var midi = UiRoot.Find<MidiSettingsEventController>();
            UiRoot.Bind("ChannelMinus", () => midi.OnClickMidiChannel(-1), tip: "MIDI channel down");
            UiRoot.Bind("ChannelPlus", () => midi.OnClickMidiChannel(1), tip: "MIDI channel up");
            UiRoot.Bind("MaxBpmMinus", () => midi.OnClickMaxBpm(-1), tip: "Max BPM down");
            UiRoot.Bind("MaxBpmPlus", () => midi.OnClickMaxBpm(1), tip: "Max BPM up");
        }

        public void ActionOnMaxBpmChanged(int maxBpm) => UiRoot.SetText("MaxBpmValue", maxBpm.ToString());

        public void ActionOnMidiChannelChanged(int channel) => UiRoot.SetText("ChannelValue", channel.ToString());
    }
}
