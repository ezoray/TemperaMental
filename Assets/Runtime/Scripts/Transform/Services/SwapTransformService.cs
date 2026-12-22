using System;
using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Settings;
using TemperaMental.Utils;

namespace TemperaMental.Transforms
{
    public class SwapTransformService : TransformBaseService
    {
        List<int> activeEmitterIds;
        ulong[] pinnedBits;
        ulong[] freeBits;

        protected override void Awake()
        {
            base.Awake();
            activeEmitterIds = new List<int>(ConfigRegistry.Grid.EmitterCount);
            pinnedBits = new ulong[ConfigRegistry.Grid.EmitterCount];
            freeBits = new ulong[ConfigRegistry.Grid.EmitterCount];
            allowedDirections = TransformDirections.Swap;
            latchableDirections = TransformLatchableDirections.Swap;
        }
        public override ulong[] DoTransform(ulong[] groups)
        {
            // swap has no meaningful individual mode — always operates in simple mode
            TransformDirections directions = GetDirections();
            if (directions == TransformDirections.None)
                return groups;
            return DoSingleTransform(groups, directions);
        }

        // the covered emitters change colour with the rest. In an active lane none do, whatever colour they are: what shows
        // there keeps the lane's colour
        protected override ulong[] TransformCovering(FrameSnapshot frame, bool isOver, Func<ulong[], ulong[]> transform,
            out CoveredEmitters covered)
        {
            ulong[] front = SwapOutsideLanes(frame.Covered.GetFront(frame.StartGroups), transform);
            ulong[] behind = SwapOutsideLanes(frame.Covered.Behind, transform);

            return Show(frame, front, behind, out covered);
        }

        private static ulong[] SwapOutsideLanes(ulong[] groups, Func<ulong[], ulong[]> transform)
        {
            ulong lanes = EmitterUtils.GetActiveLanes(EmitterSettingsManager.CurrentTwoLanes);
            ulong[] free = new ulong[groups.Length];

            for (int i = 0; i < groups.Length; i++)
                free[i] = groups[i] & ~lanes;

            ulong[] result = (ulong[])transform(free).Clone();

            for (int i = 0; i < groups.Length; i++)
                result[i] |= groups[i] & lanes;

            return result;
        }

        // a colour select follows its colour's emitters: one is passed through on a cell outside that colour's own
        // lane, where 2-Lane can't pin it
        protected override int TransformSelectedEmitter(int emitterId, Func<ulong[], ulong[]> transform)
        {
            ulong ownLane = EmitterUtils.LaneMasks[emitterId];
            int cell = 0;

            while (cell < 63 && (ownLane & (1UL << cell)) != 0)
                cell++;

            return TryMoveEmitter(emitterId, cell, transform, out int newEmitterId, out _) ? newEmitterId : emitterId;
        }

        // swap has no meaningful individual mode — an immediate unlatched press while
        // in Individual mode is a no-op, consistent with DoTransform ignoring mode entirely
        protected override ulong[] DoSingleTransformForSelectedEmitter(ulong[] groups, TransformDirections direction)
        {
            return groups;
        }
        protected override ulong[] DoSingleTransform(ulong[] groups, TransformDirections direction)
        {
            int groupCount = groups.Length;
            bool[] twoLaneActive = EmitterSettingsManager.CurrentTwoLanes;

            // split each mask into the portion pinned to its own active lane (never
            // moves) and the free portion (rotates/swaps exactly as it always has)
            for (int i = 0; i < groupCount; i++)
            {
                if (twoLaneActive[i])
                {
                    ulong laneMask = EmitterUtils.LaneMasks[i];
                    pinnedBits[i] = groups[i] & laneMask;
                    freeBits[i] = groups[i] & ~laneMask;
                }
                else
                {
                    pinnedBits[i] = 0;
                    freeBits[i] = groups[i];
                }
            }

            Array.Copy(freeBits, transformedGroups, groupCount);

            bool hasLeft = (direction & TransformDirections.Left) != 0;
            bool hasRight = (direction & TransformDirections.Right) != 0;
            if (hasLeft || hasRight)
            {
                activeEmitterIds.Clear();
                for (int i = 0; i < groupCount; i++)
                {
                    TransformActiveEmitters emitterFlag = (TransformActiveEmitters)(1 << i);
                    if ((ActiveEmitters & emitterFlag) != 0)
                        activeEmitterIds.Add(i);
                }
                int activeCount = activeEmitterIds.Count;
                if (activeCount > 1)
                {
                    // rotate left
                    if (hasLeft)
                    {
                        int lastIndex = activeCount - 1;
                        ulong last = transformedGroups[activeEmitterIds[lastIndex]];
                        for (int i = lastIndex; i > 0; i--)
                        {
                            transformedGroups[activeEmitterIds[i]] =
                                transformedGroups[activeEmitterIds[i - 1]];
                        }
                        transformedGroups[activeEmitterIds[0]] = last;
                    }
                    // rotate right
                    else
                    {
                        int lastIndex = activeCount - 1;
                        ulong first = transformedGroups[activeEmitterIds[0]];
                        for (int i = 0; i < lastIndex; i++)
                        {
                            transformedGroups[activeEmitterIds[i]] =
                                transformedGroups[activeEmitterIds[i + 1]];
                        }
                        transformedGroups[activeEmitterIds[lastIndex]] = first;
                    }
                }
            }

            // Up and Down can't both be latched (they're opposites), but either can be latched with Left or Right:
            // the pair swap follows the rotation
            bool isUp = (direction & TransformDirections.Up) != 0;
            bool isDown = (direction & TransformDirections.Down) != 0;
            if (isUp || isDown)
            {
                int a = isUp ? 0 : 1;
                int b = isUp ? 3 : 2;

                TransformActiveEmitters emitterFlagA = (TransformActiveEmitters)(1 << a);
                TransformActiveEmitters emitterFlagB = (TransformActiveEmitters)(1 << b);
                bool aActive = (ActiveEmitters & emitterFlagA) != 0;
                bool bActive = (ActiveEmitters & emitterFlagB) != 0;
                if (aActive && bActive)
                {
                    (transformedGroups[a], transformedGroups[b]) =
                        (transformedGroups[b], transformedGroups[a]);
                }
            }

            // re-merge each emitter's pinned (in-lane) bits back into its own slot —
            // these never participated in the rotation/pair-swap above
            for (int i = 0; i < groupCount; i++)
            {
                transformedGroups[i] |= pinnedBits[i];
            }

            return transformedGroups;
        }
    }
}