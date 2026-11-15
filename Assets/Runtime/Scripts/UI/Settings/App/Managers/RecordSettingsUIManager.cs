using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TMPro;
using UnityEngine;

namespace TemperaMental.UI.Settings.App
{
    public class RecordSettingsUIManager : MonoBehaviour
    {
        [SerializeField] TextMeshProUGUI trigger;
        [SerializeField] TextMeshProUGUI mode;
        [SerializeField] TextMeshProUGUI startState;
        [SerializeField] TextMeshProUGUI length;

        public void ActionOnTriggerChanged(RecordTrigger value) => trigger.text = value.ToString();

        public void ActionOnModeChanged(RecordMode value) => mode.text = value.ToString();

        public void ActionOnStartStateChanged(RecordStartState value) => startState.text = value.ToString();

        // the Record page's left column: a dimmed caption over the value
        [SerializeField] TextMeshProUGUI countIn;
        [SerializeField] TextMeshProUGUI quantise;

        public void ActionOnCountInLabelChanged(string label) => SetColumnButton(countIn, "COUNT-IN", label);

        public void ActionOnQuantiseLabelChanged(string label) => SetColumnButton(quantise, "QUANTISE", label);

        private static void SetColumnButton(TextMeshProUGUI text, string caption, string value)
        {
            if (text != null) text.text = $"<size=60%><alpha=#BB>{caption}</size>\n<alpha=#FF>{value}";
        }

        public void ActionOnLengthChanged(int frames) => length.text = frames > 0 ? frames.ToString() : ConfigRegistry.UI.RecordLengthOffText;
    }
}
