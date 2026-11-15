using TemperaMental.Midi.Core;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace TemperaMental.UI.Sound
{
    // the Sound page's sliders, one per SoundParameterManager.Parameters entry: an unset one is dimmed, shows "-" and
    // rests in the middle. Moving a slider sets its parameter, which sends it
    public class SoundParameterUIManager : MonoBehaviour
    {
        [SerializeField] SoundParameterManager parameterManager;

        [Header("In SoundParameterManager.Parameters order")]
        [SerializeField] Slider[] sliders = new Slider[0];
        [SerializeField] TextMeshProUGUI[] valueTexts = new TextMeshProUGUI[0];
        [SerializeField] CanvasGroup[] rows = new CanvasGroup[0];

        [SerializeField] TextMeshProUGUI loadSendsValue;

        const float UnsetAlpha = 0.4f;

        private void Start()
        {
            for (int i = 0; i < sliders.Length; i++)
            {
                int index = i;
                sliders[i].minValue = 0;
                sliders[i].maxValue = 127;
                sliders[i].wholeNumbers = true;
                sliders[i].onValueChanged.AddListener(value => parameterManager.SetValue(index, Mathf.RoundToInt(value)));
            }
        }

        public void ActionOnParameterChanged(int index, int value)
        {
            bool isSet = value != SoundParameterManager.Unset;

            if (index < sliders.Length && sliders[index] != null) sliders[index].SetValueWithoutNotify(isSet ? value : 64);
            if (index < valueTexts.Length && valueTexts[index] != null) valueTexts[index].text = isSet ? value.ToString() : "-";
            if (index < rows.Length && rows[index] != null) rows[index].alpha = isSet ? 1f : UnsetAlpha;
        }

        public void ActionOnLoadSendsChanged(bool isOn)
        {
            if (loadSendsValue != null) loadSendsValue.text = isOn ? "On" : "Off";
        }
    }
}
