using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.App
{
    // Recording settings, all switches on the Record page: Mode, Trigger, Start from and Length in Recording,
    // Count-in, Touch starts and Quantise in Timing, Keep in take in Voice. Count-in dims with the Touch trigger, Touch
    // starts with Start and Now, and both in Receive, where the recording starts with the clock followed: neither applies.
    public class RecordSettingsUIManager : MonoBehaviour
    {
        ClockSettingsManager clock;
        RecordTrigger trigger;

        private void Awake()
        {
            clock = UiRoot.Find<ClockSettingsManager>();
            if (clock != null) clock.ModeChanged += ShowWhatApplies;
        }

        private void OnDestroy()
        {
            if (clock != null) clock.ModeChanged -= ShowWhatApplies;
        }

        private void Start()
        {
            var record = UiRoot.Find<RecordSettingsEventController>();

            UiRoot.BindSeg("RecordModeSeg", record.OnPickMode);
            UiRoot.BindSeg("RecordTriggerSeg", record.OnPickTrigger);
            UiRoot.BindSeg("RecordStartSeg", record.OnPickStartState);
            UiRoot.BindSeg("RecordLengthSeg", record.OnPickLength);

            UiRoot.BindSeg("CountInSeg", record.OnPickCountIn);
            UiRoot.BindSeg("QuantiseSeg", record.OnPickQuantise);
            UiRoot.BindSeg("KeepHoldSeg", record.OnPickKeepHold);
            UiRoot.BindSeg("TouchStartSeg", record.OnPickTouchStart);
        }

        public void ActionOnTriggerChanged(RecordTrigger value)
        {
            trigger = value;
            UiRoot.SetSeg("RecordTriggerSeg", (int)value);
            ShowWhatApplies();
        }

        private void ShowWhatApplies()
        {
            bool isFollowing = clock != null && clock.ClockMode == ClockMode.Receive;

            UiRoot.SetEnabled("CountInField", trigger != RecordTrigger.Touch && !isFollowing);
            UiRoot.SetEnabled("TouchStartField", (trigger == RecordTrigger.Touch || trigger == RecordTrigger.Either) && !isFollowing);
        }

        public void ActionOnKeepHoldChanged(bool isKept) => UiRoot.SetSeg("KeepHoldSeg", isKept ? 1 : 0);

        // 0 On the beat, 1 At the press
        public void ActionOnTouchOnBeatChanged(bool isOnBeat) => UiRoot.SetSeg("TouchStartSeg", isOnBeat ? 0 : 1);

        public void ActionOnModeChanged(RecordMode value) => UiRoot.SetSeg("RecordModeSeg", (int)value);

        public void ActionOnStartStateChanged(RecordStartState value) => UiRoot.SetSeg("RecordStartSeg", (int)value);

        public void ActionOnCountInLabelChanged(string label) =>
            UiRoot.SetSeg("CountInSeg", IndexOf(ConfigRegistry.Midi.RecordCountInLabels, label));

        public void ActionOnQuantiseLabelChanged(string label) =>
            UiRoot.SetSeg("QuantiseSeg", IndexOf(ConfigRegistry.Midi.RecordQuantiseLabels, label));

        // the settings manager's labels are the config's, so they match the page's options
        private static int IndexOf(string[] labels, string label)
        {
            int index = System.Array.IndexOf(labels, label);
            return index < 0 ? 0 : index;
        }

        // frames: one of the config's RecordLengths (0 = until you stop), which are the switch's options
        public void ActionOnLengthChanged(int frames) =>
            UiRoot.SetSeg("RecordLengthSeg", System.Array.IndexOf(ConfigRegistry.Midi.RecordLengths, frames));
    }
}
