using UnityEngine;
using UnityEngine.UI;

namespace TemperaMental.UI.Display.MainView
{
    // a small light in the display's corner that flashes on each beat while playing or counting in, brighter on the
    // first beat of each bar
    public class BeatLightUIManager : MonoBehaviour
    {
        [SerializeField] Image beatLight;
        [SerializeField] Color offColour = new Color(0.12f, 0.35f, 0.17f, 1f);
        [SerializeField] Color beatColour = new Color(0.42f, 0.95f, 0.42f, 1f);
        [SerializeField] Color accentColour = new Color(0.85f, 1f, 0.85f, 1f);
        [SerializeField] float flashSeconds = 0.12f;

        float flashEnd;

        private void Awake()
        {
            if (beatLight != null) beatLight.color = offColour;
        }

        public void ActionOnBeat(bool isAccent)
        {
            if (beatLight == null) return;

            beatLight.color = isAccent ? accentColour : beatColour;
            flashEnd = Time.unscaledTime + flashSeconds;
        }

        private void Update()
        {
            if (beatLight != null && flashEnd > 0 && Time.unscaledTime >= flashEnd)
            {
                flashEnd = 0;
                beatLight.color = offColour;
            }
        }
    }
}
