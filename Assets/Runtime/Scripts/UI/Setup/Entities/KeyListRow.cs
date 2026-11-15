using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace TemperaMental.UI.Setup
{
    // one line of the Setup page's key list: what the key does, and the key. Left-click to change it, right-click to
    // put back its default. Made from a template by KeyListUIManager
    public class KeyListRow : MonoBehaviour, IPointerClickHandler
    {
        [SerializeField] TextMeshProUGUI nameText;
        [SerializeField] TextMeshProUGUI keyText;
        [SerializeField] Image keyImage;

        static readonly Color KeyColour = new Color32(0x3A, 0x3E, 0x42, 0xFF);
        static readonly Color WaitingColour = new Color32(0xE8, 0xA3, 0x3D, 0xFF);
        static readonly Color TextColour = new Color32(0xF0, 0xF0, 0xF0, 0xFF);
        static readonly Color ChangedColour = new Color32(0x7F, 0xF0, 0xF5, 0xFF);
        static readonly Color WaitingTextColour = new Color32(0x1D, 0x1F, 0x21, 0xFF);

        const float KeyPadding = 10f;

        System.Action<KeyListRow> onClick;
        System.Action<KeyListRow> onRightClick;

        public InputAction Action { get; private set; }

        public string DisplayName { get; private set; }

        public void Init(InputAction action, string displayName, System.Action<KeyListRow> clicked, System.Action<KeyListRow> rightClicked)
        {
            Action = action;
            DisplayName = displayName;
            onClick = clicked;
            onRightClick = rightClicked;

            nameText.text = displayName;
        }

        public void Show(string key, bool isChanged, bool isWaiting)
        {
            keyText.text = isWaiting ? "Press a key" : key;
            keyText.color = isWaiting ? WaitingTextColour : isChanged ? ChangedColour : TextColour;
            keyImage.color = isWaiting ? WaitingColour : KeyColour;

            // the key cap fits its text, from the right-hand edge
            var keyRect = (RectTransform)keyImage.transform;
            keyRect.sizeDelta = new Vector2(keyText.GetPreferredValues(keyText.text).x + KeyPadding, keyRect.sizeDelta.y);
        }

        public void OnPointerClick(PointerEventData eventData)
        {
            if (eventData.button == PointerEventData.InputButton.Left) onClick?.Invoke(this);
            else if (eventData.button == PointerEventData.InputButton.Right) onRightClick?.Invoke(this);
        }
    }
}
