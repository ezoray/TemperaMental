using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.App
{
    // Recording settings: Mode, Length, Trigger and Start in the Record row; Count-in and Quantise on the page.
    // Each button steps through its choices, as before.
    public class RecordSettingsUIManager : MonoBehaviour
    {
        string[] CountInLabels => ConfigRegistry.Midi.RecordCountInLabels;
        string[] QuantiseLabels => ConfigRegistry.Midi.RecordQuantiseLabels;

        int countIn;
        int quantise;

        private void Start()
        {
            var record = UiRoot.Find<RecordSettingsEventController>();

            UiRoot.Bind("RecordMode", () => record.OnClickMode(), tip: "Replace the frames, or add to them (Overdub)");
            UiRoot.Bind("RecordLength", () => record.OnClickLength(), tip: "How many beats to record (Off: until you stop)");
            UiRoot.Bind("RecordTrigger", () => record.OnClickTrigger(), tip: "What starts the recording");
            UiRoot.Bind("RecordStart", () => record.OnClickStartState(), tip: "What the Tempera shows when you arm");

            UiRoot.BindSeg("CountInSeg", index => { for (int i = 0; i < CountInLabels.Length && countIn != index; i++) record.OnClickCountIn(); });
            UiRoot.BindSeg("QuantiseSeg", index => { for (int i = 0; i < QuantiseLabels.Length && quantise != index; i++) record.OnClickQuantise(); });
        }

        public void ActionOnTriggerChanged(RecordTrigger value) => UiRoot.SetText("RecordTriggerValue", value.ToString());

        public void ActionOnModeChanged(RecordMode value) => UiRoot.SetText("RecordModeValue", value.ToString());

        public void ActionOnStartStateChanged(RecordStartState value) => UiRoot.SetText("RecordStartValue", value.ToString());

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

        public void ActionOnLengthChanged(int frames) =>
            UiRoot.SetText("RecordLengthValue", frames > 0 ? $"{frames} beats" : ConfigRegistry.UI.RecordLengthOffText);
    }
}
