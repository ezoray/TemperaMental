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
    // Up to TakeLimit takes, until the app quits (not saved).
    public class TakeManager : MonoBehaviour
    {
        const int TakeLimit = 20;

        [SerializeField] FrameManager frameManager;

        // (the take showing: 0 before the first, -1 none yet; how many takes; what the showing one is)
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
        Take before;
        int shown = -1;

        RecordState state = RecordState.Idle;
        FrameSnapshot[] sequenceBeforeRecording;

        private void Start()
        {
            Raise();
        }

        public int Count => takes.Count;

        public int Shown => shown;

        // for the Record page's list: take 0 (before the first take) exists once a take has been recorded
        public bool HasBefore => before != null;

        public string DescriptionOf(int number) =>
            number == 0 ? before?.Description : number >= 1 && number <= takes.Count ? takes[number - 1].Description : null;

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
            if (takes.Count > TakeLimit) takes.RemoveAt(0);

            shown = takes.Count;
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

            if (state == RecordState.Recording)
            {
                LogMan.LogTemp("Stop recording to change takes");
                return;
            }

            int first = before != null ? 0 : 1;
            int target = Mathf.Clamp(shown + (direction < 0 ? -1 : 1), first, takes.Count);

            if (target == shown)
            {
                LogMan.LogTemp(target == first ? "That's the first take" : "That's the last take");
                return;
            }

            ShowTake(target);
        }

        // 0 is the sequence before the first take
        public void ShowTake(int number)
        {
            if (number < 0 || number > takes.Count || (number == 0 && before == null)) return;

            Take take = number == 0 ? before : takes[number - 1];
            string label = number == 0 ? "Before the takes" : $"Take {number}";

            if (!frameManager.RestoreTake(take.Sequence, frameManager.CurrentFrameIndex, label)) return;

            shown = number;

            LogMan.LogTemp(number == 0 ? "Before the first take" : $"Take {number} of {takes.Count}: {take.Description}");
            Raise();
        }

        private void Raise()
        {
            string description = shown < 0 ? "No takes yet" : shown == 0 ? before.Description : takes[shown - 1].Description;

            onTakesChanged?.Invoke(shown, takes.Count, description);
        }
    }
}
