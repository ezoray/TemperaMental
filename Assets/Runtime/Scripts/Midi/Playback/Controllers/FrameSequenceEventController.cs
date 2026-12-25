using TemperaMental.Core;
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
                sequenceManager.StopInPlace();
            }
        }

        // frame slider
        public void ActionOnSelectedFrameChanged(float selectedFrame) => sequenceManager.SeekToFrame(Mathf.RoundToInt(selectedFrame));

        // the Direction key (was Reverse): Forward, Reverse, Ping-pong
        public void OnClickToggleReverse() => sequenceManager.StepDirection();

        // the Direction switch: straight to the option picked, not through the others, which would turn playback round
        public void OnPickDirection(int option)
        {
            if ((int)sequenceManager.Direction != option) sequenceManager.SetDirection((PlaybackDirection)option);
        }

        // the loop range starts or ends at the current frame (the playing one while playing)
        public void OnClickLoopStart() => sequenceManager.SetLoopStart(frameManager.GetCurrentFrameNumber());

        public void OnClickLoopEnd() => sequenceManager.SetLoopEnd(frameManager.GetCurrentFrameNumber());

        public void OnClickClearLoopRange() => sequenceManager.ClearLoopRange();

        // a file has been loaded: its loop range, (0, 0) for none, and nothing in it has been played for Stop to go back
        public void ActionOnLoopRangeLoaded(Vector2Int range)
        {
            sequenceManager.LoadLoopRange(range.x, range.y);
            sequenceManager.StartFromShownFrame();
        }

        public void OnClickChangeLoopState() => sequenceManager.ToggleLooping();

        public void OnClickStop() => sequenceManager.Stop();

        public void OnClickTogglePlayPause()
        {
            int initialFrame = frameManager.GetCurrentFrameNumber();
            sequenceManager.TogglePlayPause(initialFrame);
        }
    }
}
