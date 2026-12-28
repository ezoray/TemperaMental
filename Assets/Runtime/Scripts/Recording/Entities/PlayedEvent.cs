using TemperaMental.Frames;

namespace TemperaMental.Recording
{
    // A placement or removal played on the Tempera during a take and recorded later than it was played: at a beat still to
    // come (the touch a take begins with, or one that Quantise moves there), or further on in its own beat. Tick is where
    // it's recorded, as the clock counts; MaxValue while that isn't known yet
    public readonly struct PlayedEvent
    {
        public readonly long Tick;
        public readonly FrameEvent Event;

        public PlayedEvent(long tick, FrameEvent frameEvent)
        {
            Tick = tick;
            Event = frameEvent;
        }
    }
}
