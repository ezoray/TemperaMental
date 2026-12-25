using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Display.MainView
{
    // The beat light at the start of the status line: light blue on each beat while playing, or while a recording is armed,
    // and white on the first of every four.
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
