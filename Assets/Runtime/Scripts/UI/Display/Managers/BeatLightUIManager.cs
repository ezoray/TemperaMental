using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Display.MainView
{
    // The beat light at the start of the status line: amber on each beat of the click, brighter on the bar's first.
    public class BeatLightUIManager : MonoBehaviour
    {
        [SerializeField] float flashSeconds = 0.12f;

        float flashEnd;

        public void ActionOnBeat(bool isAccent)
        {
            UiRoot.SetClass("BeatLight", "beat-light--beat", !isAccent);
            UiRoot.SetClass("BeatLight", "beat-light--accent", isAccent);
            flashEnd = Time.unscaledTime + flashSeconds;
        }

        private void Update()
        {
            if (flashEnd > 0 && Time.unscaledTime >= flashEnd)
            {
                flashEnd = 0;
                UiRoot.SetClass("BeatLight", "beat-light--beat", false);
                UiRoot.SetClass("BeatLight", "beat-light--accent", false);
            }
        }
    }
}
