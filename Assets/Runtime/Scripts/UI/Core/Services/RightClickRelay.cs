using UnityEngine;
using UnityEngine.EventSystems;

namespace TemperaMental.UI.Core
{
    // passes on a right-click, e.g. on a slider, which only answers the left button. Added from code
    public class RightClickRelay : MonoBehaviour, IPointerClickHandler
    {
        public System.Action OnRightClick;

        public void OnPointerClick(PointerEventData eventData)
        {
            if (eventData.button == PointerEventData.InputButton.Right) OnRightClick?.Invoke();
        }
    }
}
