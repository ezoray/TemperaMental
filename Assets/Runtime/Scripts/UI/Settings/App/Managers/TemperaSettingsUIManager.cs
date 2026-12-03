using TemperaMental.Midi.IO;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.App
{
    // The Compose row (Load, Append, Save), Follow Tempera in Compose › Drawing, Save on the Record page, and the Control channel on the
    // Setup page (also named in the Record page's checks).
    public class TemperaSettingsUIManager : MonoBehaviour
    {
        private void Start()
        {
            var tempera = UiRoot.Find<TemperaSettingsEventController>();
            var files = UiRoot.Find<MidiFileEventController>();

            // no keys for these on purpose: the file dialog steals focus, which can leave held keys stuck
            UiRoot.Bind("Load", () => files.OnClickLoadMidiFileAsFrames(), tip: "Load a .mid file");
            UiRoot.Bind("Append", () => files.OnClickAppendMidiFileAsFrames(), tip: "Add a .mid file's frames at the end");
            UiRoot.Bind("Save", () => files.OnClickSaveFramesAsMidiFile(), tip: "Save as a .mid file");
            UiRoot.BindSeg("FollowSeg", index => { if ((index == 1) != isFollowing) tempera.OnClickToggleFollowTempera(); });

            UiRoot.Bind("ControlMinus", () => tempera.OnClickControlChannel(-1), tip: "Control channel down");
            UiRoot.Bind("ControlPlus", () => tempera.OnClickControlChannel(1), tip: "Control channel up");
        }

        public void ActionOnControlChannelChanged(int channel)
        {
            UiRoot.SetText("ControlValue", channel.ToString());
            UiRoot.SetText("CheckControlText", $"Listening on Control channel {channel}");
        }

        bool isFollowing;

        public void ActionOnFollowTemperaChanged(bool isOn)
        {
            isFollowing = isOn;
            UiRoot.SetSeg("FollowSeg", isOn ? 1 : 0);
        }
    }
}
