using TemperaMental.Midi.Core;
using TemperaMental.UI.Core;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace TemperaMental.UI.Sound
{
    // The Sound page's sheet: one slider (or, for the damper, an On / Off button) per SoundParameterManager.Parameters
    // entry. An unset one is dimmed, shows "-" and rests in the middle. With Per frame on, a value set in this frame is
    // highlighted. Moving a slider sets its parameter; right-clicking it unsets it. Also the row's Per frame and Unset
    // buttons, and the sheet's explanation, which follows the section and Per frame.
    public class SoundParameterUIManager : MonoBehaviour
    {
        [SerializeField] SoundParameterManager parameterManager;

        [Header("In SoundParameterManager.Parameters order")]
        [SerializeField] Slider[] sliders = new Slider[0];
        [SerializeField] TextMeshProUGUI[] valueTexts = new TextMeshProUGUI[0];
        [SerializeField] CanvasGroup[] rows = new CanvasGroup[0];

        [Tooltip("Index-aligned with the parameters; set only for a switch (the damper)")]
        [SerializeField] Button[] switchButtons = new Button[0];

        [Header("Row")]
        [SerializeField] TextMeshProUGUI loadSendsValue;
        [SerializeField] TextMeshProUGUI perFrameValue;
        [SerializeField] TextMeshProUGUI unsetText;

        [Header("Sheet")]
        [SerializeField] TextMeshProUGUI subtitle;

        const float UnsetAlpha = 0.4f;
        const string ThisFrameColour = "#7FF0F5";
        const string ThisFrameMark = "#7FF0F540";
        const int TracksSection = 2;

        int section;
        bool isPerFrame;
        int frameNumber = 1;
        int controlChannel = 16;

        private void Awake()
        {
            for (int i = 0; i < sliders.Length; i++)
            {
                if (sliders[i] == null) continue;

                int index = i;
                sliders[i].minValue = 0;
                sliders[i].maxValue = 127;
                sliders[i].wholeNumbers = true;
                sliders[i].onValueChanged.AddListener(value => parameterManager.SetValue(index, Mathf.RoundToInt(value)));
                sliders[i].gameObject.AddComponent<RightClickRelay>().OnRightClick = () => parameterManager.UnsetValue(index);
            }

            for (int i = 0; i < switchButtons.Length; i++)
            {
                if (switchButtons[i] == null) continue;

                int index = i;
                switchButtons[i].onClick.AddListener(() => parameterManager.ToggleSwitch(index));
                switchButtons[i].gameObject.AddComponent<RightClickRelay>().OnRightClick = () => parameterManager.UnsetValue(index);
            }
        }

        public void ActionOnParameterShown(int index, int value, int kind)
        {
            bool isSet = value != SoundParameterManager.Unset;
            bool isThisFrame = kind == (int)SoundParameterManager.ValueKind.ThisFrame;

            if (index < sliders.Length && sliders[index] != null) sliders[index].SetValueWithoutNotify(isSet ? value : 64);

            if (index < valueTexts.Length && valueTexts[index] != null)
            {
                string text = !isSet ? "-"
                    : index < switchButtons.Length && switchButtons[index] != null ? (value >= 64 ? "On" : "Off")
                    : value.ToString();

                valueTexts[index].text = isThisFrame ? $"<color={ThisFrameColour}><mark={ThisFrameMark}>{text}</mark></color>" : text;
            }

            if (index < rows.Length && rows[index] != null) rows[index].alpha = isSet ? 1f : UnsetAlpha;
        }

        public void ActionOnLoadSendsChanged(bool isOn)
        {
            if (loadSendsValue != null) loadSendsValue.text = isOn ? "On" : "Off";
        }

        public void ActionOnPerFrameChanged(bool isOn, int currentFrame)
        {
            isPerFrame = isOn;
            frameNumber = currentFrame;

            if (perFrameValue != null) perFrameValue.text = isOn ? "On" : "Off";
            if (unsetText != null) unsetText.text = isOn ? "Unset frame" : "Unset all";

            ShowSubtitle();
        }

        // the sheet's tabs: 0 Emitters, 1 Effects, 2 Tracks
        public void ActionOnSectionChanged(int newSection)
        {
            section = newSection;
            ShowSubtitle();
        }

        public void ActionOnControlChannelChanged(int channel)
        {
            controlChannel = channel;
            ShowSubtitle();
        }

        private void ShowSubtitle()
        {
            if (subtitle == null) return;

            if (isPerFrame)
            {
                subtitle.text = $"Per frame is on: a change goes into frame {frameNumber} and lasts until a later frame changes it. " +
                                "Highlighted values are set in this frame; the others come from earlier frames or the whole " +
                                "sequence. Right-click a slider to unset it.";
            }
            else if (section == TracksSection)
            {
                subtitle.text = "Track volumes and modulator sizes. Arm gets a track ready to record audio on the Tempera: it " +
                                $"sends notes 100 to 107 on the Control channel ({controlChannel}), which the Tempera has to receive " +
                                "as well as send. Lit means armed.";
            }
            else
            {
                subtitle.text = "Sent to the Tempera as you move them. - means not set yet: the Tempera can't report its own " +
                                "settings. Set values are saved with the sequence. Right-click a slider to unset it.";
            }
        }
    }
}
