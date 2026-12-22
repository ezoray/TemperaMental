using TemperaMental.Utils;

namespace TemperaMental.Frames
{
    // The emitters of a frame that are there but don't show as themselves, kept by a transform while Overlap is Under or
    // Over: those behind another colour's emitter in the same cell, and those in a 2-Lane lane, where everything shows in
    // the lane's colour. What shows is the frame's start groups, and only that is sent to the Tempera.
    // Never changed once made, so frames, snapshots and threads share it
    public sealed class CoveredEmitters
    {
        public static readonly CoveredEmitters None = new CoveredEmitters(Empty(), Empty(), Empty());

        // the emitter in front in each cell, by its own colour, and those behind it. A colour is in a cell once at most
        readonly ulong[] front;
        readonly ulong[] behind;

        // the emitters that don't show as themselves, by their own colour, and how many they are
        public readonly ulong[] Groups;
        public readonly int Count;

        private CoveredEmitters(ulong[] front, ulong[] behind, ulong[] groups)
        {
            this.front = front;
            this.behind = behind;
            Groups = groups;
            Count = EmitterUtils.GetEmitterCount(groups);
        }

        // the arrays belong to the result from here on, apart from `shown`
        public static CoveredEmitters Create(ulong[] front, ulong[] behind, ulong[] shown)
        {
            ulong[] groups = Empty();
            ulong any = 0;

            for (int i = 0; i < groups.Length; i++)
            {
                groups[i] = (front[i] | behind[i]) & ~shown[i];
                any |= groups[i];
            }

            return any == 0 ? None : new CoveredEmitters(front, behind, groups);
        }

        public bool IsAny => Count > 0;

        // the emitters in front by their own colour: what shows, except in a 2-Lane lane. Not to be changed
        public ulong[] GetFront(ulong[] shown) => IsAny ? front : shown;

        // the emitters behind those. Not to be changed
        public ulong[] Behind => behind;

        // the emitters of a cell that don't show as themselves, from front to back: the order they'd show in if the ones
        // before them went. Gives how many there are
        public int GetColours(int cell, int[] colours)
        {
            int count = 0;

            if (IsAny)
            {
                AddColours(front, cell, colours, ref count);
                AddColours(behind, cell, colours, ref count);
            }

            return count;
        }

        private void AddColours(ulong[] emitters, int cell, int[] colours, ref int count)
        {
            for (int i = 0; i < emitters.Length; i++)
            {
                if ((emitters[i] & Groups[i] & (1UL << cell)) != 0) colours[count++] = i;
            }
        }

        // for a change that isn't a move (drawing, erasing, Random): the changed cells hold only what shows there now
        public CoveredEmitters Without(ulong cells, ulong[] shown)
        {
            if (!IsAny) return None;

            ulong[] newFront = Empty();
            ulong[] newBehind = Empty();

            for (int i = 0; i < newFront.Length; i++)
            {
                newFront[i] = (front[i] & ~cells) | (shown[i] & cells);
                newBehind[i] = behind[i] & ~cells;
            }

            return Create(newFront, newBehind, shown);
        }

        public bool IsSame(CoveredEmitters other)
        {
            if (ReferenceEquals(this, other)) return true;
            if (other == null || Count != other.Count) return false;

            for (int i = 0; i < front.Length; i++)
            {
                if (front[i] != other.front[i] || behind[i] != other.behind[i]) return false;
            }

            return true;
        }

        private static ulong[] Empty() => new ulong[EmitterUtils.LaneMasks.Length];
    }
}
