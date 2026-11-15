using TemperaMental.Applications.Config;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace TemperaMental.UI.Sound
{
    // the canvas number (Compose and Play pages) and the Hold switch (next to Play and Stop on every page)
    public class SoundUIManager : MonoBehaviour
    {
        [SerializeField] TextMeshProUGUI canvasValue;

        [Tooltip("Optional ON / OFF text")]
        [SerializeField] TextMeshProUGUI holdValue;

        [Tooltip("Optional: lit while a note is held")]
        [SerializeField] Image holdImage;

        [Header("Sound page: what Hold plays")]
        [SerializeField] TextMeshProUGUI holdNoteValue;
        [SerializeField] TextMeshProUGUI holdVelocityValue;

        [Header("Sound page, Tracks: lit while armed, tracks 1–8")]
        [SerializeField] Image[] armImages = new Image[0];

        // Program Change 0–127, shown 1–128; -1 is no canvas
        public void ActionOnCanvasChanged(int program)
        {
            canvasValue.text = program >= 0 ? (program + 1).ToString() : ConfigRegistry.UI.NoCanvasText;
        }

        // as the Tempera manual names notes: 60 is C4
        public void ActionOnHoldNoteChanged(int note)
        {
            if (holdNoteValue != null) holdNoteValue.text = global::TemperaMental.Frames.FrameEvent.NoteName(note);
        }

        public void ActionOnHoldVelocityChanged(int velocity)
        {
            if (holdVelocityValue != null) holdVelocityValue.text = velocity.ToString();
        }

        // track 0–7
        public void ActionOnArmChanged(int track, bool isArmed)
        {
            if (track < 0 || track >= armImages.Length || armImages[track] == null) return;

            armImages[track].color = isArmed ? ConfigRegistry.UI.RedColor : ConfigRegistry.UI.DefaultColor;
        }

        public void ActionOnHoldChanged(bool isHolding)
        {
            if (holdValue != null) holdValue.text = isHolding ? ConfigRegistry.UI.OnText : ConfigRegistry.UI.OffText;
            if (holdImage != null) holdImage.color = isHolding ? ConfigRegistry.UI.CyanColor : ConfigRegistry.UI.DefaultColor;
        }
    }
}
