using TMPro;
using UnityEngine;

namespace TemperaMental.UI.Recording
{
    // the Record page's Takes: which take is showing ("3/4") and what it was
    public class TakeUIManager : MonoBehaviour
    {
        [SerializeField] TextMeshProUGUI takeValue;
        [SerializeField] TextMeshProUGUI takeCaption;

        // shown: 0 before the first take, -1 none yet
        public void ActionOnTakesChanged(int shown, int count, string description)
        {
            if (takeValue != null) takeValue.text = shown < 0 ? "-" : $"{shown}/{count}";
            if (takeCaption != null) takeCaption.text = description;
        }
    }
}
