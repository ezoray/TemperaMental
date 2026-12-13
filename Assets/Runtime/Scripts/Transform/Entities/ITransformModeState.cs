using TemperaMental.Core;

namespace TemperaMental.Transforms
{
    public interface ITransformModeState
    {
        TransformActiveEmitters GetEmitter();
        void SetEmitter(int emitterId);
        TransformActiveEmitters GetActiveEmitters();
        TransformDirections GetDirections();
        TransformDirections GetDirections(int emitterId);
        void SetDirections(TransformDirections directions);
        // every colour's, where each has its own
        void ClearDirections();
        int GetRate();
        void SetRate(int rate);
        bool ShouldFire(int tickCounter);
        bool ShouldEmitterFire(int emitterId, int tickCounter);
        // beats until the next one with a direction set fires (1 = the next beat), or -1 if none will
        int BeatsToNextFire(int tickCounter);
        void Reset();
    }
}