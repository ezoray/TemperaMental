using System;
using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Settings;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Transforms
{
    public abstract class TransformBaseService : MonoBehaviour
    {
        protected TransformDirections allowedDirections;
        protected TransformLatchableDirections latchableDirections;

        TransformMode transformMode;
        bool isLatched;

        int tickCounter;

        SimpleModeState simpleModeState;
        IndividualModeState individualModeState;
        ITransformModeState currentModeState;

        protected ulong[] transformedGroups;

        // which way each colour goes in the step being made (None: it stays where it is)
        TransformDirections[] stepDirections;

        // scratch buffers for transforming a frame, used under the manager's transformLock like everything else
        ulong[] inputGroups;
        ulong[] eventGroups;
        ulong[] probeGroups;
        readonly List<FrameEvent> transformedEvents = new List<FrameEvent>();
        Func<ulong[], ulong[]> latchedTransform;

        public event Action<TransformDirections, bool> OnDirectionLatchStateChanged;
        public event Action<FrameSnapshot> OnEmittersTransformed;

        [SerializeField] UnityEvent<int, TransformDetail> onEmitterSelected;
        [SerializeField] UnityEvent<bool> onLatchStateChanged;
        [SerializeField] UnityEvent<int> onTransformRateChanged;

        protected abstract ulong[] DoSingleTransform(ulong[] groups, TransformDirections direction);
        public abstract ulong[] DoTransform(ulong[] groups);

        // immediate (unlatched) single-press transform for Individual mode — applies
        // 'direction' to the currently selected emitter only (IndividualEmitter) and
        // returns the result. Mirrors DoSingleTransform's role for Simple mode, since
        // Individual mode's per-emitter direction state is only populated via latching
        // and is otherwise empty for a one-shot unlatched press, leaving ActiveEmitters
        // empty and DoSingleTransform's active-emitter loop with nothing to process.
        protected abstract ulong[] DoSingleTransformForSelectedEmitter(ulong[] groups, TransformDirections direction);

        // where a colour's emitters go in these directions, with nothing in their way (Shift, Flip and Rotate)
        protected virtual ulong MoveEmitters(ulong mask, TransformDirections directions) => mask;

        protected virtual void Awake()
        {
            transformedGroups = new ulong[ConfigRegistry.Grid.EmitterCount];
            stepDirections = new TransformDirections[ConfigRegistry.Grid.EmitterCount];
            inputGroups = new ulong[ConfigRegistry.Grid.EmitterCount];
            eventGroups = new ulong[ConfigRegistry.Grid.EmitterCount];
            probeGroups = new ulong[ConfigRegistry.Grid.EmitterCount];
            latchedTransform = DoTransform;

            simpleModeState = new SimpleModeState(ConfigRegistry.Transform.DefaultRate);
            individualModeState = new IndividualModeState(ConfigRegistry.Transform.DefaultRate);

            // Start in simple mode
            currentModeState = simpleModeState;
        }

        public TransformDetail GetTransformDetail()
        {
            return new TransformDetail(
                transformMode,
                currentModeState.GetEmitter(),
                isLatched,
                allowedDirections,
                latchableDirections,
                currentModeState.GetDirections(),
                currentModeState.GetRate());
        }

        public void HandleDirectionChange(FrameSnapshot frame, int directionValue, TransformOverlap overlap)
        {
            TransformDirections direction = (TransformDirections)(1 << directionValue);

            if ((allowedDirections & direction) == 0)
                return;

            TransformLatchableDirections latchableDirection = (TransformLatchableDirections)(1 << directionValue);
            bool canLatch = (latchableDirections & latchableDirection) != 0;

            // non-latched or non-latchable direction:
            // perform immediate transform
            if (!isLatched || !canLatch)
            {
                Func<ulong[], ulong[]> transform = transformMode == TransformMode.Individual
                    ? groups => DoSingleTransformForSelectedEmitter(groups, direction)
                    : groups => DoSingleTransform(groups, direction);

                for (int i = 0; i < stepDirections.Length; i++)
                {
                    bool isMoving = transformMode == TransformMode.Individual ? i == IndividualEmitter : IsTakingPart(i);
                    stepDirections[i] = isMoving ? direction : TransformDirections.None;
                }

                OnEmittersTransformed?.Invoke(Transform(frame, overlap, transform));
                return;
            }

            TransformDirections activeDirections = currentModeState.GetDirections();

            // toggle off existing latched direction
            if ((activeDirections & direction) != 0)
            {
                activeDirections &= ~direction;
                currentModeState.SetDirections(activeDirections);
                OnDirectionLatchStateChanged?.Invoke(direction, false);
                return;
            }

            // remove opposing direction
            TransformDirections opposing = (TransformDirections)(1 << (directionValue ^ 1));

            if ((activeDirections & opposing) != 0)
            {
                activeDirections &= ~opposing;
                currentModeState.SetDirections(activeDirections);
                OnDirectionLatchStateChanged?.Invoke(opposing, false);
            }

            // the first direction to repeat starts the count of beats, so at a rate of N it first fires N beats from
            // now, not after whatever the counter had reached while nothing repeated
            if (currentModeState.BeatsToNextFire(tickCounter) < 0)
                tickCounter = 0;

            // enable new direction
            activeDirections |= direction;
            currentModeState.SetDirections(activeDirections);
            OnDirectionLatchStateChanged?.Invoke(direction, true);
        }

        // a latched step, once TickAndCheck has said that it's due
        public FrameSnapshot TransformLatched(FrameSnapshot frame, TransformOverlap overlap)
        {
            for (int i = 0; i < stepDirections.Length; i++)
            {
                stepDirections[i] = transformMode == TransformMode.Individual
                    ? ShouldEmitterFire(i) ? GetEmitterDirections(i) : TransformDirections.None
                    : IsTakingPart(i) ? GetDirections() : TransformDirections.None;
            }

            return Transform(frame, overlap, latchedTransform);
        }

        private bool IsTakingPart(int emitterId) => (ActiveEmitters & (TransformActiveEmitters)(1 << emitterId)) != 0;

        // one step of a whole frame: the emitters that show, those covered and the timed events
        private FrameSnapshot Transform(FrameSnapshot frame, TransformOverlap overlap, Func<ulong[], ulong[]> transform)
        {
            ulong[] shown;
            CoveredEmitters covered;

            if (overlap == TransformOverlap.Delete)
            {
                shown = TransformShown(frame, transform);

                // any still covered from before are lost with the first change
                covered = EmitterUtils.CheckGroupsDifferent(frame.StartGroups, shown) ? CoveredEmitters.None : frame.Covered;
            }
            else
            {
                shown = TransformCovering(frame, overlap == TransformOverlap.Over, transform, out covered);
            }

            return new FrameSnapshot(shown, TransformEvents(frame.StartGroups, shown, frame.Events, transform), covered);
        }

        // the emitters that show passed through the transform, as if there were no others
        protected ulong[] TransformShown(FrameSnapshot frame, Func<ulong[], ulong[]> transform)
        {
            // the snapshot is shared, so the transforms work on a copy
            Array.Copy(frame.StartGroups, inputGroups, inputGroups.Length);

            return (ulong[])transform(inputGroups).Clone();
        }

        // Overlap, Under or Over: every emitter goes where its colour goes, the covered ones too, and none is lost to
        // another. Where some meet, those that move go under those that stay (or over them), the ones in front before
        // the ones behind and then Blue, Red, Yellow, Green. Gives what shows, and what's covered.
        // This is for the transforms that move emitters; Random and Swap have their own
        protected virtual ulong[] TransformCovering(FrameSnapshot frame, bool isOver, Func<ulong[], ulong[]> transform,
            out CoveredEmitters covered)
        {
            ulong[] oldFront = frame.Covered.GetFront(frame.StartGroups);
            ulong[] oldBehind = frame.Covered.Behind;
            ulong[] front = new ulong[oldFront.Length];
            ulong[] behind = new ulong[oldFront.Length];
            ulong taken = 0;

            PlaceEmitters(oldFront, isOver, front, behind, ref taken);
            PlaceEmitters(oldBehind, isOver, front, behind, ref taken);
            PlaceEmitters(oldFront, !isOver, front, behind, ref taken);
            PlaceEmitters(oldBehind, !isOver, front, behind, ref taken);

            return Show(frame, front, behind, out covered);
        }

        // puts the colours that move in this step, or those that don't, in the cells they go to: in front where nothing
        // is yet, behind elsewhere
        private void PlaceEmitters(ulong[] groups, bool isMoving, ulong[] front, ulong[] behind, ref ulong taken)
        {
            for (int i = 0; i < groups.Length; i++)
            {
                if ((stepDirections[i] != TransformDirections.None) != isMoving) continue;

                ulong mask = isMoving ? MoveEmitters(groups[i], stepDirections[i]) : groups[i];

                front[i] |= mask & ~taken;
                behind[i] |= mask & taken;
                taken |= mask;
            }
        }

        // what shows with these emitters in front and behind: each in its own colour, or in an active 2-Lane lane in the
        // lane's, with its own to come back to when it leaves. A step that moved nothing leaves the frame as it was
        protected static ulong[] Show(FrameSnapshot frame, ulong[] front, ulong[] behind, out CoveredEmitters covered)
        {
            if (!EmitterUtils.CheckGroupsDifferent(frame.Covered.GetFront(frame.StartGroups), front) &&
                !EmitterUtils.CheckGroupsDifferent(frame.Covered.Behind, behind))
            {
                covered = frame.Covered;
                return frame.StartGroups;
            }

            ulong[] shown = (ulong[])front.Clone();
            EmitterUtils.ReassignLaneBitsAcrossActive(shown, EmitterSettingsManager.CurrentTwoLanes);
            covered = CoveredEmitters.Create(front, behind, shown);

            return shown;
        }

        // moves a frame's events with its emitters. Each placement or removal is passed through the transform as a
        // lone emitter of its colour, so it lands where that emitter would (including 2-Lane reassignment), without
        // being blocked by the frame's other emitters; one moved off the grid is dropped. A removal takes the colour
        // of the emitter at its cell when it plays. Colour selects only change where a transform swaps colours.
        // Returns the same array when nothing moved
        protected virtual FrameEvent[] TransformEvents(ulong[] startGroups, ulong[] resultGroups, FrameEvent[] events,
            Func<ulong[], ulong[]> transform)
        {
            if (events.Length == 0) return events;

            Array.Copy(startGroups, eventGroups, eventGroups.Length);
            transformedEvents.Clear();
            bool isChanged = false;

            foreach (FrameEvent frameEvent in events)
            {
                FrameEvent moved = frameEvent;
                bool isKept = true;

                switch (frameEvent.Type)
                {
                    case FrameEventType.Place:
                        isKept = TryMoveEmitter(frameEvent.EmitterId, frameEvent.Cell, transform, out int placeEmitter, out int placeCell);
                        moved = frameEvent.MovedTo(placeEmitter, placeCell);
                        break;

                    case FrameEventType.Remove:
                        int removedEmitter = GetEmitterAt(eventGroups, frameEvent.Cell);
                        isKept = false;

                        // nothing there to remove, so nothing to move
                        if (removedEmitter >= 0 &&
                            TryMoveEmitter(removedEmitter, frameEvent.Cell, transform, out _, out int removeCell))
                        {
                            isKept = true;
                            moved = frameEvent.MovedTo(-1, removeCell);
                        }
                        break;

                    case FrameEventType.Select:
                        moved = frameEvent.MovedTo(TransformSelectedEmitter(frameEvent.EmitterId, transform), -1);
                        break;
                }

                frameEvent.ApplyTo(eventGroups);

                if (!isKept || !moved.Equals(frameEvent)) isChanged = true;
                if (isKept) transformedEvents.Add(moved);
            }

            return isChanged ? transformedEvents.ToArray() : events;
        }

        // the colour a colour select becomes; only transforms that swap colours change it
        protected virtual int TransformSelectedEmitter(int emitterId, Func<ulong[], ulong[]> transform)
        {
            return emitterId;
        }

        // passes one emitter through the transform on an otherwise empty grid
        protected bool TryMoveEmitter(int emitterId, int cell, Func<ulong[], ulong[]> transform, out int newEmitterId, out int newCell)
        {
            Array.Clear(probeGroups, 0, probeGroups.Length);
            probeGroups[emitterId] = 1UL << cell;

            ulong[] result = transform(probeGroups);

            for (int i = 0; i < result.Length; i++)
            {
                if (result[i] == 0) continue;

                newEmitterId = i;
                newCell = LowestBit(result[i]);
                return true;
            }

            newEmitterId = -1;
            newCell = -1;
            return false;
        }

        private static int GetEmitterAt(ulong[] groups, int cell)
        {
            ulong bit = 1UL << cell;

            for (int i = 0; i < groups.Length; i++)
            {
                if ((groups[i] & bit) != 0) return i;
            }

            return -1;
        }

        private static int LowestBit(ulong value)
        {
            int index = 0;

            while ((value & 1UL) == 0)
            {
                value >>= 1;
                index++;
            }

            return index;
        }

        public void SetTransformRate(int rate)
        {
            currentModeState.SetRate(rate);
        }

        public bool TickAndCheck()
        {
            tickCounter++;
            return currentModeState.ShouldFire(tickCounter);
        }

        public TransformActiveEmitters GetActiveEmitters()
        {
            return currentModeState.GetEmitter();
        }

        public void SelectEmitter(int emitterId)
        {
            currentModeState.SetEmitter(emitterId);

            onEmitterSelected?.Invoke(emitterId, GetTransformDetail());
            onTransformRateChanged?.Invoke(currentModeState.GetRate());
        }

        public void ToggleLatch()
        {
            isLatched = !isLatched;

            if (!isLatched)
                ClearDirections();
            else
                tickCounter = 0;

            onLatchStateChanged?.Invoke(isLatched);
        }

        public void ClearLatch()
        {
            isLatched = false;
            ClearDirections();

            onLatchStateChanged?.Invoke(isLatched);
        }

        // in both modes and for every colour, not only those shown: any left would repeat again, unlit, the next time
        // this transform is latched
        private void ClearDirections()
        {
            simpleModeState.ClearDirections();
            individualModeState.ClearDirections();
        }

        public virtual void ResetTransform()
        {
            isLatched = false;

            simpleModeState.Reset();
            individualModeState.Reset();

            tickCounter = 0;
        }

        public TransformMode ChangeTransformMode()
        {
            transformMode = transformMode == TransformMode.Simple
                ? TransformMode.Individual
                : TransformMode.Simple;

            currentModeState = transformMode == TransformMode.Simple
                ? simpleModeState
                : individualModeState;

            return transformMode;
        }

        public bool IsLatched => isLatched;

        // beats until this latched transform next runs, or -1 if it won't (not latched, rate Off, no direction)
        public int BeatsToNextFire => isLatched ? currentModeState.BeatsToNextFire(tickCounter) : -1;
        public TransformMode TransformMode => transformMode;

        protected TransformActiveEmitters ActiveEmitters => currentModeState.GetActiveEmitters();
        protected bool ShouldEmitterFire(int emitterId) => individualModeState.ShouldEmitterFire(emitterId, tickCounter);
        protected TransformDirections GetEmitterDirections(int emitterId) => individualModeState.GetDirections(emitterId);
        protected TransformDirections GetDirections() => currentModeState.GetDirections();
        protected int IndividualEmitter => individualModeState.SelectedEmitter;
    }
}