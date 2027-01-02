using System.Diagnostics;
using TemperaMental.Frames;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Playbacks;

namespace TemperaMental.Midi.Core
{
    // Writes a move of a Sound slider into the frames as they're played (Rec moves). From the moment the slider is taken
    // until it's let go, every change to its parameter in the stretch that goes by is replaced with what the hand does,
    // keeping still included; what comes after is left alone. Each frame entered meanwhile starts with the value held, so
    // the move plays right from any frame, whichever way playback goes. Main thread only.
    public sealed class SoundMoveRecorder
    {
        // a move is kept at the clock's own resolution (24 a beat), the last value in each step
        const int TicksPerStep = 4;

        readonly FrameManager frameManager;
        readonly FrameSequenceManager sequencer;
        readonly ClockEngine clockEngine;

        int moveId;
        string label;
        int controlNumber;
        int value;
        long epoch = -1;

        // the transport tick the move has been written up to, itself included
        long doneTick;

        public SoundMoveRecorder(FrameManager frameManager, FrameSequenceManager sequencer, ClockEngine clockEngine)
        {
            this.frameManager = frameManager;
            this.sequencer = sequencer;
            this.clockEngine = clockEngine;
        }

        public bool IsMoving { get; private set; }

        public int ControlNumber => controlNumber;

        // the frame being played and how far into it playback is, as far as the sequencer has got
        public bool TryGetPosition(out int frameNumber, out int tickInFrame)
        {
            frameNumber = 0;
            tickInFrame = 0;

            if (!clockEngine.TryGetTickAt(Stopwatch.GetTimestamp(), out long nowEpoch, out long tick) ||
                nowEpoch != sequencer.PlayEpoch || tick < 0) return false;

            tickInFrame = (int)(tick % clockEngine.TicksPerBeat);
            return sequencer.TryGetFrameAtBeat(nowEpoch, tick / clockEngine.TicksPerBeat, out frameNumber);
        }

        public void Begin(int newControlNumber, int startValue, string parameterName)
        {
            moveId++;
            label = parameterName + " move";
            controlNumber = newControlNumber;
            value = startValue;
            epoch = -1;
            IsMoving = true;

            Advance();
        }

        public void SetValue(int newValue)
        {
            if (!IsMoving) return;

            Advance();

            value = newValue;
            if (epoch >= 0) WriteValue(doneTick);
        }

        // writes what has gone by since the last time
        public void Advance()
        {
            if (!IsMoving || !clockEngine.TryGetTickAt(Stopwatch.GetTimestamp(), out long nowEpoch, out long now) ||
                nowEpoch != sequencer.PlayEpoch || now < 0) return;

            int ticksPerBeat = clockEngine.TicksPerBeat;

            if (nowEpoch != epoch)
            {
                // playback has (re)started under the hand: the move goes on from here
                if (!sequencer.TryGetFrameAtBeat(nowEpoch, now / ticksPerBeat, out _)) return;

                epoch = nowEpoch;
                doneTick = now;
                WriteValue(now);
                return;
            }

            while (doneTick < now)
            {
                long from = doneTick + 1;
                long beat = from / ticksPerBeat;

                // not played yet: next time
                if (!sequencer.TryGetFrameAtBeat(epoch, beat, out int frameNumber)) return;

                long beatTick = beat * ticksPerBeat;
                long to = System.Math.Min(now, beatTick + ticksPerBeat - 1);
                bool isEntered = from == beatTick;

                frameManager.RecordControlMove(moveId, label, frameNumber, controlNumber, (int)(from - beatTick),
                    (int)(to - beatTick), isEntered ? 0 : -1, value);

                doneTick = to;
            }
        }

        public void End()
        {
            Advance();
            IsMoving = false;
        }

        private void WriteValue(long tick)
        {
            int ticksPerBeat = clockEngine.TicksPerBeat;
            if (!sequencer.TryGetFrameAtBeat(epoch, tick / ticksPerBeat, out int frameNumber)) return;

            int tickInFrame = (int)(tick % ticksPerBeat);
            int step = tickInFrame - tickInFrame % TicksPerStep;

            frameManager.RecordControlMove(moveId, label, frameNumber, controlNumber, step, tickInFrame, step, value);
        }
    }
}
