using TemperaMental.Core;
using TMPro;
using UnityEngine;

namespace TemperaMental.UI.Playbacks
{
    // the loop range on the Play page: the readout beside its buttons, and a band behind the frame slider's handle
    public class LoopRangeUIManager : MonoBehaviour
    {
        [SerializeField] TextMeshProUGUI rangeText;

        // spans the handle's travel, so 0 and 1 are the first and last frames
        [SerializeField] RectTransform rangeBand;

        Vector2Int range;
        int frameTotal = 1;

        public void ActionOnLoopRangeChanged(Vector2Int newRange)
        {
            range = newRange;
            Refresh();
        }

        public void ActionOnFrameChanged(FrameDetail frameDetail)
        {
            if (frameDetail.FrameTotal == frameTotal) return;

            frameTotal = Mathf.Max(1, frameDetail.FrameTotal);
            Refresh();
        }

        private void Refresh()
        {
            bool hasRange = range.x > 0 && range.y >= range.x;
            int start = Mathf.Clamp(range.x, 1, frameTotal);
            int end = Mathf.Clamp(range.y, 1, frameTotal);

            if (rangeText != null)
                rangeText.text = hasRange ? $"Loop {start} - {end} of {frameTotal}" : "Loop all frames";

            if (rangeBand == null) return;

            rangeBand.gameObject.SetActive(hasRange);
            if (!hasRange) return;

            // half a frame either side, so a one-frame range still shows
            float step = frameTotal > 1 ? 1f / (frameTotal - 1) : 1f;
            float from = frameTotal > 1 ? (start - 1) * step - step / 2f : 0f;
            float to = frameTotal > 1 ? (end - 1) * step + step / 2f : 1f;

            rangeBand.anchorMin = new Vector2(Mathf.Clamp01(from), 0f);
            rangeBand.anchorMax = new Vector2(Mathf.Clamp01(to), 1f);
            rangeBand.offsetMin = Vector2.zero;
            rangeBand.offsetMax = Vector2.zero;
        }
    }
}
