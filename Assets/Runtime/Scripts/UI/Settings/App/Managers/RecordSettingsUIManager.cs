using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.App
{
    // Recording settings, all switches on the Record page: Mode, Trigger, Start from and Length in Recording,
    // Count-in and Quantise in Timing. A pick steps the setting until it matches (each step is saved).
    public class RecordSettingsUIManager : MonoBehaviour
    {
        string[] CountInLabels => ConfigRegistry.Midi.RecordCountInLabels;
        string[] QuantiseLabels => ConfigRegistry.Midi.RecordQuantiseLabels;

        int countIn;
        int quantise;
        RecordMode mode;
        RecordTrigger trigger;
        RecordStartState startState;
        int lengthIndex;

        private void Start()
        {
            var record = UiRoot.Find<RecordSettingsEventController>();

            int lengths = ConfigRegistry.Midi.RecordLengths.Length;

            UiRoot.BindSeg("RecordModeSeg", index => { for (int i = 0; i < 2 && (int)mode != index; i++) record.OnClickMode(); });
            UiRoot.BindSeg("RecordTriggerSeg", index => { for (int i = 0; i < 4 && (int)trigger != index; i++) record.OnClickTrigger(); });
            UiRoot.BindSeg("RecordStartSeg", index => { for (int i = 0; i < 3 && (int)startState != index; i++) record.OnClickStartState(); });
            UiRoot.BindSeg("RecordLengthSeg", index => { for (int i = 0; i < lengths && lengthIndex != index; i++) record.OnClickLength(); });

            UiRoot.BindSeg("CountInSeg", index => { for (int i = 0; i < CountInLabels.Length && countIn != index; i++) record.OnClickCountIn(); });
            UiRoot.BindSeg("QuantiseSeg", index => { for (int i = 0; i < QuantiseLabels.Length && quantise != index; i++) record.OnClickQuantise(); });
        }

        public void ActionOnTriggerChanged(RecordTrigger value)
        {
            trigger = value;
            UiRoot.SetSeg("RecordTriggerSeg", (int)value);
        }

        public void ActionOnModeChanged(RecordMode value)
        {
            mode = value;
            UiRoot.SetSeg("RecordModeSeg", (int)value);
        }

        public void ActionOnStartStateChanged(RecordStartState value)
        {
            startState = value;
            UiRoot.SetSeg("RecordStartSeg", (int)value);
        }

        public void ActionOnCountInLabelChanged(string label)
        {
            countIn = IndexOf(CountInLabels, label);
            UiRoot.SetSeg("CountInSeg", countIn);
        }

        public void ActionOnQuantiseLabelChanged(string label)
        {
            quantise = IndexOf(QuantiseLabels, label);
            UiRoot.SetSeg("QuantiseSeg", quantise);
        }

        // the settings manager's labels are the config's, so they match the page's options
        private static int IndexOf(string[] labels, string label)
        {
            int index = System.Array.IndexOf(labels, label);
            return index < 0 ? 0 : index;
        }

        // frames: one of the config's RecordLengths (0 = until you stop), which are the switch's options
        public void ActionOnLengthChanged(int frames)
        {
            lengthIndex = System.Array.IndexOf(ConfigRegistry.Midi.RecordLengths, frames);
            UiRoot.SetSeg("RecordLengthSeg", lengthIndex);
        }
    }
}
