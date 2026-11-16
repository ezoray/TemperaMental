using TemperaMental.Core;
using TemperaMental.Midi.Playbacks;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Playbacks
{
    // The loop range: Loop start, Loop end and All frames (under the grid and on the Play page), and the
    // "Loop 2 - 5 of 8" box.
    public class LoopRangeUIManager : MonoBehaviour
    {
        Vector2Int range;
        int frameTotal = 1;

        private void Start()
        {
            var sequence = UiRoot.Find<FrameSequenceEventController>();

            UiRoot.Bind("LoopStart", () => sequence.OnClickLoopStart(), "Playback/LoopStart", tip: "Loop starts at this frame");
            UiRoot.Bind("LoopEnd", () => sequence.OnClickLoopEnd(), "Playback/LoopEnd", tip: "Loop ends at this frame");
            UiRoot.Bind("AllFrames", () => sequence.OnClickClearLoopRange(), "Playback/LoopClear", tip: "Loop all frames");
            Refresh();
        }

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

            UiRoot.SetText("LoopRange", hasRange ? $"Loop {start} – {end} of {frameTotal}" : "Loop all frames");
        }
    }
}
