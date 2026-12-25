using System.Collections.Generic;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Recording
{
    // Take history (the Record page's Takes < >): each recording from the Tempera keeps the whole sequence as it was
    // when it ended, and take 0 is the sequence before the first take. Stepping to one puts that sequence back as one
    // undo step, keeping the frame being looked at. A new take starts from whatever is showing and goes on the end.
    // The last TakeLimit takes are kept, under the numbers they were recorded with, until the app quits (not saved).
    // Undo and Redo go back to the take that was showing.
    public class TakeManager : MonoBehaviour, IUndoCompanion
    {
        const int TakeLimit = 20;

        [SerializeField] FrameManager frameManager;

        // (the take showing: 0 before the first, -1 none yet; how many takes are kept; what the showing one is)
        [SerializeField] UnityEvent<int, int, string> onTakesChanged = new UnityEvent<int, int, string>();

        sealed class Take
        {
            public readonly FrameSnapshot[] Sequence;
            public readonly string Description;

            public Take(FrameSnapshot[] sequence, string description)
            {
                Sequence = sequence;
                Description = description;
            }
        }

        readonly List<Take> takes = new List<Take>();
        // the oldest takes, gone to keep to the limit
        int dropped;
        Take before;
        int shown = -1;

        RecordState state = RecordState.Idle;
        FrameSnapshot[] sequenceBeforeRecording;

        private void Awake()
        {
            frameManager.AddUndoCompanion(this);
        }

        private void Start()
        {
            Raise();
        }

        public int Count => takes.Count;

        // the numbers of the takes kept
        public int First => dropped + 1;
        public int Last => dropped + takes.Count;

        public int Shown => shown;

        // for the Record page's list: take 0 (before the first take) exists once a take has been recorded
        public bool HasBefore => before != null;

        public string DescriptionOf(int number) => TakeOf(number)?.Description;

        // null for one that isn't kept, or never was
        private Take TakeOf(int number) =>
            number == 0 ? before : number >= First && number <= Last ? takes[number - First] : null;

        public void ActionOnRecordStateChanged(RecordState newState)
        {
            // what the frames were before this recording could change them
            if (state == RecordState.Idle && newState != RecordState.Idle) sequenceBeforeRecording = frameManager.PublishedSequence;

            state = newState;
        }

        public void ActionOnTakeFinished(string description)
        {
            if (takes.Count == 0 && sequenceBeforeRecording != null)
                before = new Take(sequenceBeforeRecording, "Before the first take");

            takes.Add(new Take(frameManager.PublishedSequence, description));

            if (takes.Count > TakeLimit)
            {
                takes.RemoveAt(0);
                dropped++;
            }

            shown = Last;
            sequenceBeforeRecording = null;

            LogMan.Log($"Take {shown}: {description}");
            Raise();
        }

        // -1 an earlier take, +1 a later one
        public void Step(int direction)
        {
            if (takes.Count == 0)
            {
                LogMan.LogTemp("No takes yet: record one first");
                return;
            }

            if (IsRefused()) return;

            // the sequence before the first take, then the takes kept
            int first = before != null ? 0 : First;
            int target;

            if (direction < 0) target = shown > First ? Mathf.Min(shown - 1, Last) : first;
            else target = shown < First ? First : Mathf.Min(shown + 1, Last);

            if (target == shown)
            {
                LogMan.LogTemp(target == first ? "That's the first take" : "That's the last take");
                return;
            }

            ShowTake(target);
        }

        // the frames are being written while it records
        private bool IsRefused()
        {
            if (state != RecordState.Recording) return false;

            LogMan.LogTemp("Stop recording to change takes");
            return true;
        }

        // a take's name in its row, the messages and the undo step; 0 is the sequence before the first take
        public static string NameOf(int number) => number == 0 ? "Before recording" : $"Take {number}";

        public void ShowTake(int number)
        {
            Take take = TakeOf(number);
            if (take == null || IsRefused()) return;

            if (!frameManager.RestoreTake(take.Sequence, frameManager.CurrentFrameIndex, NameOf(number))) return;

            shown = number;

            LogMan.LogTemp(number == 0 ? NameOf(0) : $"Take {number} of {Last}: {take.Description}");
            Raise();
        }

        // the take showing goes back with the frames, whatever the step was
        public object CaptureForUndo(UndoKind kind) => kind == UndoKind.Sound ? null : (object)shown;

        public void RestoreFromUndo(object state, UndoKind kind)
        {
            int number = (int)state;

            // back to before anything was recorded, which is kept as take 0
            if (number < 0 && before != null) number = 0;
            if (number == shown) return;

            shown = number;
            Raise();
        }

        private void Raise()
        {
            onTakesChanged?.Invoke(shown, takes.Count, DescriptionOf(shown) ?? "No takes yet");
        }
    }
}
