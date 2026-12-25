using System;
using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Settings;
using TemperaMental.Utils;
using UnityEngine;

namespace TemperaMental.Transforms
{
    public class RandomTransformService : TransformBaseService
    {
        int gridWidth;
        int gridHeight;
        int maxEmitters;
        int totalBits;

        int targetOffset;

        List<int> activeEmitterIds;
        List<int> occupiedPositions;
        List<int> emptyPositions;

        // System.Random rather than UnityEngine.Random: latched transforms run on the clock thread.
        // calls are serialised by TransformManager's lock
        readonly System.Random random = new System.Random();

        // how many emitters one press adds or removes
        public int TargetOffset => targetOffset;

        protected override void Awake()
        {
            base.Awake();

            gridWidth = ConfigRegistry.Grid.GridWidth;
            gridHeight = ConfigRegistry.Grid.GridHeight;
            maxEmitters = ConfigRegistry.Grid.MaxEmitters;

            totalBits = gridWidth * gridHeight;

            targetOffset = 1;

            activeEmitterIds = new List<int>(ConfigRegistry.Grid.EmitterCount);
            occupiedPositions = new List<int>(ConfigRegistry.Grid.MaxEmitters);
            emptyPositions = new List<int>(ConfigRegistry.Grid.MaxEmitters);

            allowedDirections = TransformDirections.Random;
            latchableDirections = TransformLatchableDirections.Random;
        }

        public override void ResetTransform()
        {
            base.ResetTransform();
            targetOffset = 1;
        }

        public override ulong[] DoTransform(ulong[] groups)
        {
            if (TransformMode == TransformMode.Simple)
            {
                TransformDirections directions = GetDirections();

                if (directions == TransformDirections.None)
                    return groups;

                return DoSingleTransform(groups, directions);
            }
            else
            {
                ulong[] result = groups;

                for (int i = 0; i < 4; i++)
                {
                    if (!ShouldEmitterFire(i))
                        continue;

                    TransformDirections direction = GetEmitterDirections(i);

                    if (direction == TransformDirections.None)
                        continue;

                    result = DoRandomTransform(result, direction, i);
                }

                return result;
            }
        }

        protected override ulong[] DoSingleTransform(ulong[] groups, TransformDirections direction)
        {
            if ((direction & TransformDirections.Up) != 0)
            {
                AdjustTargetOffset(1);
                return groups;
            }

            if ((direction & TransformDirections.Down) != 0)
            {
                AdjustTargetOffset(-1);
                return groups;
            }

            // simple mode only — build active emitter ids from active emitters
            activeEmitterIds.Clear();

            for (int i = 0; i < transformedGroups.Length; i++)
            {
                TransformActiveEmitters emitterFlag = (TransformActiveEmitters)(1 << i);

                if ((ActiveEmitters & emitterFlag) != 0)
                    activeEmitterIds.Add(i);
            }

            int count = EmitterUtils.GetEmitterCount(groups);

            int target =
                (direction & TransformDirections.Right) != 0
                    ? Mathf.Min(count + targetOffset, maxEmitters)
                    : Mathf.Max(count - targetOffset, 0);

            return DoRandomTransform(groups, target, activeEmitterIds);
        }

        // Random goes by what shows: it adds emitters in empty cells, and one it takes away goes with anything covered
        // there, as when it's erased
        protected override ulong[] TransformCovering(FrameSnapshot frame, bool isOver, Func<ulong[], ulong[]> transform,
            out CoveredEmitters covered)
        {
            ulong[] shown = TransformShown(frame, transform);
            covered = frame.Covered.Without(EmitterUtils.GetChangedCells(frame.StartGroups, shown), shown);

            return shown;
        }

        // the Random slider: this many emitters in all, whatever Overlap is. Its timed emitter events are dropped, as for
        // any random change, and its notes kept
        public FrameSnapshot SetEmitterCount(FrameSnapshot frame, int targetCount, TransformOverlap overlap)
        {
            ulong[] shown = TransformShown(frame, groups => DoRandomTransform(groups, targetCount, TransformMode));
            ulong changed = EmitterUtils.GetChangedCells(frame.StartGroups, shown);

            CoveredEmitters covered = overlap == TransformOverlap.Delete && changed != 0
                ? CoveredEmitters.None
                : frame.Covered.Without(changed, shown);

            return new FrameSnapshot(shown, KeepNotes(frame.Events), covered);
        }

        // random placements can't be matched to a frame's timed emitter events, so they're dropped whenever Random
        // changes the emitters (notes and sound changes are kept). A step that changes nothing (Up and Down only adjust the count) keeps them
        protected override FrameEvent[] TransformEvents(ulong[] startGroups, ulong[] resultGroups, FrameEvent[] events,
            Func<ulong[], ulong[]> transform)
        {
            if (!EmitterUtils.CheckGroupsDifferent(startGroups, resultGroups)) return events;

            return KeepNotes(events);
        }

        // the notes and sound changes, which have nothing to do with the emitters
        public static FrameEvent[] KeepNotes(FrameEvent[] events)
        {
            int noteCount = 0;
            foreach (FrameEvent frameEvent in events) if (frameEvent.IsSound) noteCount++;

            if (noteCount == 0) return FrameEvent.None;
            if (noteCount == events.Length) return events;

            var notes = new FrameEvent[noteCount];
            int index = 0;
            foreach (FrameEvent frameEvent in events) if (frameEvent.IsSound) notes[index++] = frameEvent;

            return notes;
        }

        // Up and Down, which don't latch, so this only runs on the main thread
        public void AdjustTargetOffset(int change)
        {
            targetOffset += change;
            targetOffset = Mathf.Clamp(targetOffset, 1, maxEmitters);

            LogMan.LogTemp($"Random: {targetOffset} at a time");
        }

        // immediate (unlatched) single-press transform for Individual mode — delegates
        // to the same per-emitter overload already used by the latched Individual path
        protected override ulong[] DoSingleTransformForSelectedEmitter(ulong[] groups, TransformDirections direction)
        {
            return DoRandomTransform(groups, direction, IndividualEmitter);
        }

        private ulong[] DoRandomTransform(ulong[] groups, TransformDirections direction, int emitterId)
        {
            // Up/Down adjusts the shared density offset and never touches groups directly —
            // same as Simple mode. This check was previously only present in DoSingleTransform,
            // meaning Individual mode (latched or unlatched) never handled Up/Down at all.
            if ((direction & TransformDirections.Up) != 0)
            {
                AdjustTargetOffset(1);
                return groups;
            }

            if ((direction & TransformDirections.Down) != 0)
            {
                AdjustTargetOffset(-1);
                return groups;
            }

            activeEmitterIds.Clear();
            activeEmitterIds.Add(emitterId);

            int currentCount = EmitterUtils.GetEmitterCount(groups);

            int targetCount =
                (direction & TransformDirections.Right) != 0
                    ? Mathf.Min(currentCount + targetOffset, maxEmitters)
                    : Mathf.Max(currentCount - targetOffset, 0);

            return DoRandomTransform(groups, targetCount, activeEmitterIds);
        }

        public ulong[] DoRandomTransform(ulong[] groups, int targetCount, TransformMode mode)
        {
            activeEmitterIds.Clear();

            if (mode == TransformMode.Individual)
            {
                // scope to selected emitter only
                activeEmitterIds.Add(IndividualEmitter);
            }
            else
            {
                // build from active emitters
                for (int i = 0; i < groups.Length; i++)
                {
                    TransformActiveEmitters emitterFlag = (TransformActiveEmitters)(1 << i);

                    if ((ActiveEmitters & emitterFlag) != 0)
                        activeEmitterIds.Add(i);
                }
            }

            return DoRandomTransform(groups, targetCount, activeEmitterIds);
        }

        private ulong[] DoRandomTransform(ulong[] groups, int targetCount, List<int> emitterIds)
        {
            System.Array.Copy(groups, transformedGroups, groups.Length);

            int groupCount = transformedGroups.Length;
            bool[] twoLaneActive = EmitterSettingsManager.CurrentTwoLanes;

            // total count across all emitters
            int currentCount = 0;

            for (int i = 0; i < groupCount; i++)
            {
                ulong mask = transformedGroups[i];

                for (int bit = 0; bit < totalBits; bit++)
                {
                    if ((mask & (1UL << bit)) != 0)
                        currentCount++;
                }
            }

            // collect occupied positions from the specified emitters only
            occupiedPositions.Clear();

            foreach (int id in emitterIds)
            {
                ulong mask = transformedGroups[id];

                for (int bit = 0; bit < totalBits; bit++)
                {
                    if ((mask & (1UL << bit)) != 0)
                        occupiedPositions.Add(bit);
                }
            }

            if (targetCount == currentCount)
                return transformedGroups;

            if (targetCount > currentCount && emitterIds.Count == 0)
                return transformedGroups;

            if (targetCount < currentCount && occupiedPositions.Count == 0)
                return transformedGroups;

            // add emitters
            if (targetCount > currentCount)
            {
                ulong allOccupied = 0;

                for (int i = 0; i < groupCount; i++)
                    allOccupied |= transformedGroups[i];

                emptyPositions.Clear();

                for (int bit = 0; bit < totalBits; bit++)
                {
                    if ((allOccupied & (1UL << bit)) != 0)
                        continue;

                    int bitLaneOwner = EmitterUtils.GetLaneOwner(bit, twoLaneActive);

                    // a position inside a 2-Lane lane is only a valid candidate if its
                    // owner is part of the scope for this call. Using emitterIds rather
                    // than ActiveEmitters matters specifically for Individual mode: there,
                    // ActiveEmitters means "has a latched direction set", NOT "is the
                    // emitter selected for this random call" — a selected-but-unlatched
                    // emitter would otherwise have its own lane wrongly excluded
                    if (bitLaneOwner != -1 && !emitterIds.Contains(bitLaneOwner))
                        continue;

                    emptyPositions.Add(bit);
                }

                int toAdd = Mathf.Min(
                    targetCount - currentCount,
                    emptyPositions.Count);

                for (int i = 0; i < toAdd; i++)
                {
                    int randomIndex = random.Next(i, emptyPositions.Count);

                    (emptyPositions[i], emptyPositions[randomIndex]) =
                        (emptyPositions[randomIndex], emptyPositions[i]);

                    int pos = emptyPositions[i];

                    // a position inside an active 2-Lane lane is always claimed by that
                    // lane's owner, regardless of which emitter was scoped for this call
                    int laneOwner = EmitterUtils.GetLaneOwner(pos, twoLaneActive);
                    int emitterId = laneOwner != -1
                        ? laneOwner
                        : emitterIds[random.Next(0, emitterIds.Count)];

                    transformedGroups[emitterId] |= 1UL << pos;
                }
            }
            // remove emitters
            else if (targetCount < currentCount)
            {
                int toRemove = Mathf.Min(
                    currentCount - targetCount,
                    occupiedPositions.Count);

                for (int i = 0; i < toRemove; i++)
                {
                    int randomIndex = random.Next(i, occupiedPositions.Count);

                    (occupiedPositions[i], occupiedPositions[randomIndex]) =
                        (occupiedPositions[randomIndex], occupiedPositions[i]);

                    int pos = occupiedPositions[i];
                    ulong clearBitMask = ~(1UL << pos);

                    foreach (int id in emitterIds)
                    {
                        transformedGroups[id] &= clearBitMask;
                    }
                }
            }

            return transformedGroups;
        }
    }
}