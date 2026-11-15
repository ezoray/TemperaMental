using TemperaMental.Applications.Config;
using TemperaMental.Utils;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace TemperaMental.UI.Frames
{
    // Undo and Redo in the header (dimmed when there's nothing to take back), and the Compose page's edit tools: Erase
    // lit while on, and Clear naming the draw colour it clears
    public class EditUIManager : MonoBehaviour
    {
        [SerializeField] Button undoButton;
        [SerializeField] Button redoButton;
        [SerializeField] Image eraseButtonImage;
        [SerializeField] TextMeshProUGUI clearColourText;

        static readonly string[] ColourHex = { "#8FC8FF", "#FF9A9A", "#FFF08A", "#A8FFA8" };

        public void ActionOnUndoAvailabilityChanged(bool canUndo, bool canRedo)
        {
            if (undoButton != null) undoButton.interactable = canUndo;
            if (redoButton != null) redoButton.interactable = canRedo;
        }

        public void ActionOnEraseToolChanged(bool isErasing)
        {
            if (eraseButtonImage != null)
                eraseButtonImage.color = isErasing ? ConfigRegistry.UI.OrangeColor : ConfigRegistry.UI.DefaultColor;
        }

        public void ActionOnEmitterTypeChanged(int emitterId)
        {
            if (clearColourText == null) return;

            string hex = emitterId >= 0 && emitterId < ColourHex.Length ? ColourHex[emitterId] : "#FFFFFF";
            clearColourText.text = $"Clear\n<size=80%><color={hex}>{EmitterUtils.GetColourName(emitterId)}</color>";
        }
    }
}
