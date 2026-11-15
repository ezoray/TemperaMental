using TemperaMental.Frames;
using UnityEngine;

namespace TemperaMental.Midi.Playbacks
{
    public class FrameSequenceEventController : MonoBehaviour
    {
        [SerializeField] FrameSequenceManager sequenceManager;
        [SerializeField] FrameManager frameManager;

        public void ActionOnPlaybackReadyStateChanged(bool isReady)
        {
            if (!isReady)
            {
                sequenceManager.Stop();
            }
        }

        // frame slider
        public void ActionOnSelectedFrameChanged(float selectedFrame) => sequenceManager.SeekToFrame(Mathf.RoundToInt(selectedFrame));

        // the Direction button (was Reverse): Forward, Reverse, Ping-pong
        public void OnClickToggleReverse() => sequenceManager.StepDirection();

        // the loop range starts or ends at the current frame (the playing one while playing)
        public void OnClickLoopStart() => sequenceManager.SetLoopStart(frameManager.GetCurrentFrameNumber());

        public void OnClickLoopEnd() => sequenceManager.SetLoopEnd(frameManager.GetCurrentFrameNumber());

        public void OnClickClearLoopRange() => sequenceManager.ClearLoopRange();

        // a file's loop range, (0, 0) for none
        public void ActionOnLoopRangeLoaded(Vector2Int range) => sequenceManager.SetLoopRange(range.x, range.y);

        public void OnClickChangeLoopState() => sequenceManager.ToggleLooping();

        public void OnClickStop() => sequenceManager.Stop();

        public void OnClickTogglePlayPause()
        {
            int initialFrame = frameManager.GetCurrentFrameNumber();
            sequenceManager.TogglePlayPause(initialFrame);
        }
    }
}
