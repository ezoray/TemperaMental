using UnityEngine;
using UnityEngine.UI;

namespace TemperaMental.UI.Playbacks
{
    // the Play page's mute buttons: a muted colour's button is dimmed and struck through
    public class MuteUIManager : MonoBehaviour
    {
        [Header("Order: Blue, Red, Yellow, Green")]
        [SerializeField] Image[] buttonImages = new Image[4];
        [SerializeField] GameObject[] strikes = new GameObject[4];

        const float MutedAlpha = 0.4f;

        public void ActionOnMuteChanged(int emitterId, bool isMuted)
        {
            if (emitterId < 0 || emitterId >= buttonImages.Length) return;

            if (buttonImages[emitterId] != null)
            {
                Color colour = buttonImages[emitterId].color;
                colour.a = isMuted ? MutedAlpha : 1f;
                buttonImages[emitterId].color = colour;
            }

            if (emitterId < strikes.Length && strikes[emitterId] != null) strikes[emitterId].SetActive(isMuted);
        }
    }
}
