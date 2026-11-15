using TemperaMental.Frames;

namespace TemperaMental.Midi.Core
{
    // The Sound page's values in effect at a frame: the sequence's own values, overridden by the last change to each
    // parameter in the frames before it, in frame order whatever the playback direction (so looping back to frame 1
    // puts its values back). Only parameters that some frame changes are tracked ("automated"); the others are sent
    // when they're set, never by moving between frames.
    // Not thread-safe: the sequencer (clock thread) and the Sound page (main thread) keep one each. Allocates nothing
    // once made; moving on one frame reads only that frame's events.
    public sealed class SoundState
    {
        public const int ControlCount = 128;

        // the last value the frames set for each CC, -1 for none
        readonly int[] frameValues = new int[ControlCount];
        readonly bool[] isAutomated = new bool[ControlCount];
        readonly int[] automated = new int[ControlCount];
        int automatedCount;

        FrameSnapshot[] sequence;

        // frameValues covers frames [0, index)
        int index;

        public SoundState()
        {
            Reset();
        }

        public int AutomatedCount => automatedCount;

        // the i-th CC that some frame changes
        public int AutomatedControl(int i) => automated[i];

        public bool IsAutomated(int controlNumber) => isAutomated[controlNumber & 127];

        // the value the frames before the position set for this CC, -1 for none
        public int FrameValue(int controlNumber) => frameValues[controlNumber & 127];

        // the value in effect: the frames' last change, else the sequence's own (baseByControl[cc], -1 when unset)
        public int ValueOf(int controlNumber, int[] baseByControl)
        {
            int value = frameValues[controlNumber & 127];

            if (value >= 0 || baseByControl == null) return value;

            return baseByControl[controlNumber & 127];
        }

        // moves to the start of frame frameIndex (0-based) of the sequence; with includeFrame, past that frame's own
        // changes too (what a stopped frame sounds like)
        public void MoveTo(FrameSnapshot[] newSequence, int frameIndex, bool includeFrame)
        {
            if (newSequence == null) return;

            int end = includeFrame ? frameIndex + 1 : frameIndex;
            if (end < 0) end = 0;
            if (end > newSequence.Length) end = newSequence.Length;

            if (!ReferenceEquals(newSequence, sequence))
            {
                sequence = newSequence;
                FindAutomated();
                Reset();
            }
            else if (end < index)
            {
                Reset();
            }

            for (; index < end; index++)
            {
                foreach (FrameEvent frameEvent in sequence[index].Events)
                {
                    if (frameEvent.IsControl) frameValues[frameEvent.ControlNumber & 127] = frameEvent.Value;
                }
            }
        }

        // forgets the sequence, so the next MoveTo starts again
        public void Clear()
        {
            sequence = null;
            automatedCount = 0;
            System.Array.Clear(isAutomated, 0, isAutomated.Length);
            Reset();
        }

        private void Reset()
        {
            for (int i = 0; i < frameValues.Length; i++) frameValues[i] = -1;
            index = 0;
        }

        private void FindAutomated()
        {
            System.Array.Clear(isAutomated, 0, isAutomated.Length);
            automatedCount = 0;

            foreach (FrameSnapshot frame in sequence)
            {
                foreach (FrameEvent frameEvent in frame.Events)
                {
                    if (!frameEvent.IsControl) continue;

                    int number = frameEvent.ControlNumber & 127;
                    if (isAutomated[number]) continue;

                    isAutomated[number] = true;
                    automated[automatedCount++] = number;
                }
            }
        }
    }
}
