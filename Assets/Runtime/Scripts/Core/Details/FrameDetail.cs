using TemperaMental.Frames;
using TemperaMental.Utils;

namespace TemperaMental.Core
{
    public struct FrameDetail
    {
        public readonly int FrameNumber;
        public readonly int FrameTotal;
        public readonly ulong[] EmitterGroups;
        public readonly int EmitterCount;

        readonly CoveredEmitters covered;

        public FrameDetail(int frameNumber, int frameTotal, ulong[] emitterGroups, CoveredEmitters covered = null)
        {
            FrameNumber = frameNumber;
            FrameTotal = frameTotal;
            EmitterGroups = emitterGroups;

            EmitterCount = EmitterUtils.GetEmitterCount(emitterGroups);

            this.covered = covered;
        }

        // the emitters that are there but don't show as themselves (Overlap)
        public CoveredEmitters Covered => covered ?? CoveredEmitters.None;
    }
}
