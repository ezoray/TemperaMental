using System;
using System.Collections.Generic;
using System.Linq;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Settings;
using TemperaMental.Utils;
using UnityEngine;

namespace TemperaMental.Frames
{
    // One beat of the sequence: the emitters shown when the beat begins (the start groups), plus timed events
    // played during the beat. Drawing and transforms edit the start groups; the events are kept in tick order.
    // A transform can leave emitters covered by others (Overlap): they're kept beside the start groups.
    public class Frame
    {
        // slightly dangerous to assume ConfigRegistry is initialised here
        static readonly int EmitterCount = ConfigRegistry.Grid.EmitterCount;
        static readonly int CellCount = ConfigRegistry.Grid.GridWidth * ConfigRegistry.Grid.GridHeight;
        static readonly int TicksPerBeat = ConfigRegistry.Midi.TicksPerBeat;

        readonly ulong[] emitterGroups;

        // never changed in place, so they can be shared between frames and snapshots
        FrameEvent[] events = FrameEvent.None;
        CoveredEmitters covered = CoveredEmitters.None;

        // read-only copy for other threads, rebuilt only after the frame changes
        FrameSnapshot snapshot;

        public Frame()
        {
            emitterGroups = new ulong[EmitterCount];
        }

        public Frame(Frame otherFrame)
        {
            emitterGroups = new ulong[EmitterCount];
            Array.Copy(otherFrame.emitterGroups, emitterGroups, EmitterCount);
            events = otherFrame.events;
            covered = otherFrame.covered;
        }

        public Frame(ulong[] emitterGroups)
        {
            this.emitterGroups = (ulong[])emitterGroups.Clone();
        }

        public Frame(FrameSnapshot content)
        {
            emitterGroups = (ulong[])content.StartGroups.Clone();
            events = Normalise(content.Events);
            covered = content.Covered;
        }

        public void SetEmitterGroups(ulong[] groups)
        {
            Array.Copy(groups, emitterGroups, emitterGroups.Length);
            covered = CoveredEmitters.None;
            snapshot = null;
        }

        // replaces the start groups, the covered emitters and the events
        public void SetContent(FrameSnapshot content)
        {
            Array.Copy(content.StartGroups, emitterGroups, emitterGroups.Length);
            events = Normalise(content.Events);
            covered = content.Covered;
            snapshot = null;
        }

        public void SetEvents(IEnumerable<FrameEvent> newEvents)
        {
            events = Normalise(newEvents);
            snapshot = null;
        }

        // return reference to emitter array for direct access to up-to-date values
        public ulong[] GetEmitterGroups()
        {
            return emitterGroups;
        }

        public IReadOnlyList<FrameEvent> Events => events;

        public bool HasEvents => events.Length > 0;

        public CoveredEmitters Covered => covered;

        // no emitters and no events: Clear would change nothing
        public bool IsEmpty => EmitterUtils.GetEmitterCount(emitterGroups) == 0 && !HasEvents && !covered.IsAny;

        // copy that is never modified after it's returned, safe to hand to the clock thread
        public FrameSnapshot GetSnapshot()
        {
            if (snapshot == null)
            {
                snapshot = new FrameSnapshot((ulong[])emitterGroups.Clone(), events, covered);
            }

            return snapshot;
        }

        // the colour an emitter drawn in this cell gets: in a 2-Lane colour's lane, always that colour
        public static int GetDrawnColour(Vector2Int position, int emitterId)
        {
            int laneOwner = EmitterUtils.GetLaneOwner(EmitterUtils.PositionToIndex(position), EmitterSettingsManager.CurrentTwoLanes);

            return laneOwner != -1 ? laneOwner : emitterId;
        }

        // the cell holds this emitter alone: anything covered there goes with the one it replaces
        public int AddEmitter(Vector2Int position, int emitterId, bool enforceTwoLane = true)
        {
            int pos = EmitterUtils.PositionToIndex(position);

            if (enforceTwoLane) emitterId = GetDrawnColour(position, emitterId);

            for (int i = 0; i < EmitterCount; i++)
            {
                if (i == emitterId) continue;
                emitterGroups[i] &= ~(1UL << pos);
            }

            emitterGroups[emitterId] |= 1UL << pos;
            covered = covered.Without(1UL << pos, emitterGroups);
            snapshot = null;

            return emitterId;
        }

        // empties the cell, anything covered there included
        public bool TryRemoveEmitter(Vector2Int position, out int emitterId)
        {
            emitterId = -1;
            int index = EmitterUtils.PositionToIndex(position);
            for (int i = 0; i < EmitterCount; i++)
            {
                if ((emitterGroups[i] & (1UL << index)) != 0)
                {
                    emitterGroups[i] &= ~(1UL << index);
                    emitterId = i;
                    covered = covered.Without(1UL << index, emitterGroups);
                    snapshot = null;
                    return true;
                }
            }
            return false;
        }

        public bool HasEmitterAt(Vector2Int position)
        {
            ulong bit = 1UL << EmitterUtils.PositionToIndex(position);

            for (int i = 0; i < EmitterCount; i++)
                if ((emitterGroups[i] & bit) != 0) return true;

            return false;
        }

        public bool CheckSameEmitterAtPosition(Vector2Int position, int currentEmitterId)
        {
            int pos = EmitterUtils.PositionToIndex(position);
            return (emitterGroups[currentEmitterId] & (1UL << pos)) != 0;
        }

        // whether the frame has emitters of this colour, showing or covered. In a 2-Lane lane others may show in it
        public bool HasColour(int emitterId)
        {
            return (covered.GetFront(emitterGroups)[emitterId] | covered.Behind[emitterId]) != 0;
        }

        // takes every emitter of a colour out, the covered ones too. Where one was in front of others, the next shows
        public void RemoveColour(int emitterId)
        {
            ulong[] front = (ulong[])covered.GetFront(emitterGroups).Clone();
            ulong[] behind = (ulong[])covered.Behind.Clone();
            ulong[] next = new ulong[EmitterCount];

            ulong cells = front[emitterId];
            ulong open = cells;
            front[emitterId] = 0;
            behind[emitterId] = 0;

            for (int i = 0; i < EmitterCount; i++)
            {
                next[i] = behind[i] & open;
                front[i] |= next[i];
                behind[i] &= ~next[i];
                open &= ~next[i];
            }

            EmitterUtils.ReassignLaneBitsAcrossActive(next, EmitterSettingsManager.CurrentTwoLanes);

            for (int i = 0; i < EmitterCount; i++)
                emitterGroups[i] = (emitterGroups[i] & ~cells) | next[i];

            covered = CoveredEmitters.Create(front, behind, emitterGroups);
            snapshot = null;
        }

        // removes the emitters and the events
        public void Clear()
        {
            for (int i = 0; i < EmitterCount; i++)
            {
                emitterGroups[i] = 0;
            }

            covered = CoveredEmitters.None;
            events = FrameEvent.None;
            snapshot = null;
        }

        // events in tick order, keeping the order of events on the same tick. Ticks outside the beat are clamped
        // into it, and events with an emitter or cell out of range are dropped
        private static FrameEvent[] Normalise(IEnumerable<FrameEvent> source)
        {
            if (source == null) return FrameEvent.None;

            var valid = new List<FrameEvent>();
            bool isSorted = true;
            int lastTick = 0;

            foreach (FrameEvent frameEvent in source)
            {
                if (!IsValid(frameEvent)) continue;

                FrameEvent clamped = frameEvent.Tick < 0 || frameEvent.Tick >= TicksPerBeat
                    ? frameEvent.WithTick(Mathf.Clamp(frameEvent.Tick, 0, TicksPerBeat - 1))
                    : frameEvent;

                if (clamped.Tick < lastTick) isSorted = false;
                lastTick = clamped.Tick;

                valid.Add(clamped);
            }

            if (valid.Count == 0) return FrameEvent.None;

            // OrderBy is a stable sort, so events on the same tick keep their order
            return isSorted ? valid.ToArray() : valid.OrderBy(e => e.Tick).ToArray();
        }

        private static bool IsValid(FrameEvent frameEvent)
        {
            bool isEmitterValid = frameEvent.EmitterId >= 0 && frameEvent.EmitterId < EmitterCount;
            bool isCellValid = frameEvent.Cell >= 0 && frameEvent.Cell < CellCount;

            bool isNoteValid = frameEvent.Channel >= 0 && frameEvent.Channel < 16 && frameEvent.Note >= 0 && frameEvent.Note < 128;

            return frameEvent.Type switch
            {
                FrameEventType.Select => isEmitterValid,
                FrameEventType.Place => isEmitterValid && isCellValid,
                FrameEventType.Remove => isCellValid,
                FrameEventType.ClearAll => true,
                FrameEventType.NoteOn => isNoteValid && frameEvent.Velocity > 0 && frameEvent.Velocity < 128,
                FrameEventType.NoteOff => isNoteValid,
                FrameEventType.Control => frameEvent.ControlNumber >= 0 && frameEvent.ControlNumber < 120 &&
                                          frameEvent.ControlNumber != 10 && frameEvent.ControlNumber != 11 &&
                                          frameEvent.ControlNumber != 12 && frameEvent.Value >= 0 && frameEvent.Value < 128,
                _ => false
            };
        }
    }
}
