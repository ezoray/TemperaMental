using System;
using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Logs;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.InputSystem;

namespace TemperaMental.Frames
{
    public class FrameManager : MonoBehaviour
    {
        readonly List<Frame> frames = new List<Frame>();

        // immutable copy of every frame, replaced after each change, read by the sequencer on the clock thread
        volatile FrameSnapshot[] publishedSequence = new FrameSnapshot[0];

        // immutable copy of the current frame, read by the transforms on the clock thread.
        // a new snapshot is published whenever the current frame changes, so a reference check detects changes
        volatile FrameSnapshot publishedCurrentFrame;

        Frame currentFrame;
        int currentFrameIndex;
        int currentEmitterId;
        Frame copiedFrame;

        bool isRecording;
        bool isFollowingTempera;

        // recording from the Tempera: following is paused while armed or recording, and drawing while recording
        RecordState temperaRecordState;

        PlaybackState playbackState;

        // a frame was inserted at, or removed from, this frame number (1-based): the loop range moves with its frames
        public event Action<int> FrameInserted;
        public event Action<int> FrameRemoved;

        public string onText;
        public string offText;

        [SerializeField] UnityEvent<int> onEmitterTypeChanged;
        [SerializeField] UnityEvent<EmitterDetail> onAddEmitter;
        [SerializeField] UnityEvent<EmitterDetail> onRemoveEmitter;
        [SerializeField] UnityEvent<FrameDetail> onFrameChanged;
        [SerializeField] UnityEvent<bool> onRecordingStateChanged;

        // (can undo, can redo), for the Undo and Redo buttons
        [SerializeField] UnityEvent<bool, bool> onUndoAvailabilityChanged = new UnityEvent<bool, bool>();

        // the Erase tool: a left click removes instead of drawing
        [SerializeField] UnityEvent<bool> onEraseToolChanged = new UnityEvent<bool>();

        // --- undo ---
        // A step is everything that changes between two of the user's key or mouse presses: a drawn stroke, a frame
        // command, a load, a transform press or a whole latched run, a whole recording. Changes made on the Tempera
        // (Follow) are steps of their own, split after a pause. Each step keeps the frames as they were before it, as
        // the immutable snapshots that are published anyway, so a step costs one array.
        const int UndoLimit = 100;
        const float TemperaEditPause = 2f;

        readonly struct HistoryState
        {
            public readonly FrameSnapshot[] Frames;
            public readonly int FrameIndex;
            public readonly string Label;

            public HistoryState(FrameSnapshot[] frames, int frameIndex, string label)
            {
                Frames = frames;
                FrameIndex = frameIndex;
                Label = label;
            }
        }

        readonly List<HistoryState> undoSteps = new List<HistoryState>();
        readonly List<HistoryState> redoSteps = new List<HistoryState>();
        string lastEditLabel;
        float lastEditTime;
        bool isNewStepPending = true;
        bool isTakeStepStarted;
        int gestureFrameSeen = -1;

        bool isErasing;


        private void Awake()
        {
            currentEmitterId = ConfigRegistry.Grid.DefaultEmitterId;

            onText = ConfigRegistry.UI.OnText;
            offText = ConfigRegistry.UI.OffText;

            AddFrame();
        }

        // the result of a transform: the start groups and the events carried along with them
        public void ReceiveTransformResult(FrameSnapshot result)
        {
            BeginEdit("transform");

            if (isRecording)
            {
                RecordFrame(result);
            }
            else
            {
                UpdateCurrentFrame(result);
            }
        }

        public void ToggleRecording()
        {
            SetRecording(!isRecording);
        }

        // turns recording transform results off (e.g. when the Record button is switched to recording the Tempera)
        public void StopTransformRecording()
        {
            SetRecording(false);
        }

        // --- recording from the Tempera (MidiRecorder) ---

        public void SetTemperaRecordState(RecordState state)
        {
            // each take is one undo step of its own, however it was started, and so is the first change after it
            if ((state == RecordState.Recording) != (temperaRecordState == RecordState.Recording))
            {
                isNewStepPending = true;
                isTakeStepStarted = false;
            }

            temperaRecordState = state;
            RaiseUndoAvailability();
        }

        public FrameSnapshot GetFrameSnapshot(int frameNumber)
        {
            if (frameNumber < 1 || frameNumber > frames.Count) return null;

            return frames[frameNumber - 1].GetSnapshot();
        }

        // replaces a frame with recorded content, or adds it after the last frame
        public void SetRecordedFrame(int frameNumber, FrameSnapshot content)
        {
            if (frameNumber < 1) return;

            BeginEdit("recording");

            if (frameNumber <= frames.Count)
            {
                // the Tempera can't send sound changes, so a recording keeps the ones the frame had
                frames[frameNumber - 1].SetContent(KeepSoundChanges(frames[frameNumber - 1].Events, content));
            }
            else
            {
                while (frames.Count < frameNumber - 1) frames.Add(new Frame());

                frames.Add(new Frame(content));
            }

            NotifyFrameChanged();
        }

        // adds an overdubbed event to a frame
        public void AddRecordedEvent(int frameNumber, FrameEvent frameEvent)
        {
            if (frameNumber < 1 || frameNumber > frames.Count) return;

            BeginEdit("recording");

            Frame frame = frames[frameNumber - 1];
            var events = new List<FrameEvent>(frame.Events) { frameEvent };
            frame.SetEvents(events);

            NotifyFrameChanged();
        }

        private void UpdateCurrentFrame(FrameSnapshot content)
        {
            currentFrame.SetContent(content);

            NotifyFrameChanged();
        }

        private static FrameSnapshot KeepSoundChanges(IReadOnlyList<FrameEvent> original, FrameSnapshot content)
        {
            List<FrameEvent> merged = null;

            foreach (FrameEvent frameEvent in original)
            {
                if (!frameEvent.IsControl || System.Array.IndexOf(content.Events, frameEvent) >= 0) continue;

                merged ??= new List<FrameEvent>(content.Events);
                merged.Add(frameEvent);
            }

            // SetContent puts them back in tick order
            return merged == null ? content : new FrameSnapshot(content.StartGroups, merged.ToArray(), content.Covered);
        }

        // --- sound changes in frames (the Sound page with Per frame on) ---

        // sets a Sound parameter (by its CC) in the current frame, at its start, replacing any change to it there
        public void SetCurrentFrameControl(int controlNumber, int value)
        {
            if (IsDrawingBlocked) return;

            FrameEvent control = FrameEvent.Control(0, controlNumber, value);
            IReadOnlyList<FrameEvent> events = currentFrame.Events;

            int existing = 0;
            bool isSame = false;

            foreach (FrameEvent frameEvent in events)
            {
                if (!frameEvent.IsControl || frameEvent.ControlNumber != controlNumber) continue;

                existing++;
                isSame = frameEvent.Equals(control);
            }

            if (existing == 1 && isSame) return;

            BeginEdit("Sound in frame");

            var updated = new List<FrameEvent>(events.Count + 1);

            foreach (FrameEvent frameEvent in events)
            {
                if (!frameEvent.IsControl || frameEvent.ControlNumber != controlNumber) updated.Add(frameEvent);
            }

            updated.Add(control);
            currentFrame.SetEvents(updated);

            NotifyFrameChanged();
        }

        // takes a Sound parameter's changes out of the current frame; false if it had none
        public bool RemoveCurrentFrameControl(int controlNumber)
        {
            if (IsDrawingBlocked) return false;

            return RemoveCurrentFrameControls(e => e.ControlNumber == controlNumber, "Sound in frame");
        }

        // takes every sound change out of the current frame; false if it had none
        public bool ClearCurrentFrameControls()
        {
            if (IsDrawingBlocked) return false;

            return RemoveCurrentFrameControls(e => true, "Unset frame");
        }

        private bool RemoveCurrentFrameControls(System.Predicate<FrameEvent> isRemoved, string label)
        {
            var events = new List<FrameEvent>(currentFrame.Events);

            if (events.RemoveAll(e => e.IsControl && isRemoved(e)) == 0) return false;

            BeginEdit(label);

            currentFrame.SetEvents(events);

            NotifyFrameChanged();
            return true;
        }

        // --- takes (TakeManager) ---

        // puts back a whole sequence kept from a recording, as one undo step
        public bool RestoreTake(FrameSnapshot[] sequence, int frameIndex, string label)
        {
            if (temperaRecordState == RecordState.Recording || sequence == null) return false;

            BeginEdit(label, isAlwaysNew: true);
            Restore(new HistoryState(sequence, frameIndex, label));

            return true;
        }

        public int CurrentFrameIndex => currentFrameIndex;

        // replaces the current frame's timed events
        public void SetCurrentFrameEvents(IEnumerable<FrameEvent> events)
        {
            BeginEdit("frame events");

            currentFrame.SetEvents(events);

            NotifyFrameChanged();
        }

        private void SetRecording(bool recordingValue)
        {
            if (isRecording == recordingValue) return;

            isRecording = recordingValue;
            isNewStepPending = true;

            LogMan.Log("Recording " + (isRecording ? onText : offText));

            onRecordingStateChanged?.Invoke(isRecording);
        }

        public ulong[] GetCurrentFrameEmitters()
        {
            return currentFrame.GetEmitterGroups();
        }

        public FrameSnapshot GetCurrentFrameSnapshot()
        {
            return currentFrame.GetSnapshot();
        }

        public void SetPlaybackState(PlaybackState newPlaybackState)
        {
            bool wasPlaying = playbackState == PlaybackState.Playing;

            playbackState = newPlaybackState;

            if(playbackState == PlaybackState.Playing)
            {
                SetRecording(false);
            }
            else if (wasPlaying)
            {
                // playback may have stopped part way through a frame's events: show and send the frame as it
                // starts again, which is what editing and transforms work on
                NotifyFrameChanged();
            }
        }

        public void DeleteFrame()
        {
            if (frames.Count == 0) return;

            BeginEdit("Delete frame");

            LogMan.Log("Frame deleted");

            // the only frame is cleared instead, as part of this step
            if (frames.Count == 1)
            {
                currentFrame.Clear();
                NotifyFrameChanged();
                return;
            }

            int removedNumber = currentFrameIndex + 1;
            frames.RemoveAt(currentFrameIndex);

            SetCurrentFrame(currentFrameIndex);
            FrameRemoved?.Invoke(removedNumber);
        }

        public void DeleteAllFrames()
        {
            BeginEdit("Delete all");

            frames.Clear();
            AddFrame();

            LogMan.Log("All frames deleted");
        }

        public void ClearFrame()
        {
            BeginEdit("Clear frame");

            currentFrame.Clear();

            LogMan.Log("Frame cleared");

            NotifyFrameChanged();
        }

        public void DuplicateFrame()
        {
            BeginEdit("Duplicate");

            LogMan.Log($"Frame duplicated");

            InsertFrameAt(currentFrameIndex + 1, new Frame(frames[currentFrameIndex]));
        }

        public void InsertFrame()
        {
            BeginEdit("New frame");

            InsertFrameAt(currentFrameIndex + 1, new Frame());

            LogMan.Log("New frame");
        }

        public void PasteOntoFrame()
        {
            if (copiedFrame == null) return;

            BeginEdit("Paste");

            frames[currentFrameIndex] = new Frame(copiedFrame);
            SetCurrentFrame(currentFrameIndex);

            LogMan.Log("Frame pasted");
        }

        public void CopyFrame()
        {
            copiedFrame = new Frame(currentFrame);
            LogMan.Log($"Frame copied");
        }

        public void GoToPlaybackFrame(int frameNumber)
        {
            SetCurrentFrame(frameNumber - 1);
        }

        public void GoToSelectedFrame(int frameNumber)
        {
            if (playbackState == PlaybackState.Playing) return;

            SetCurrentFrame(frameNumber - 1);
        }

        public void AppendFrames(List<Frame> newFrames)
        {
            if (newFrames == null || newFrames.Count == 0)
            {
                LogMan.LogWarning("No frames to append");
                return;
            }

            BeginEdit("Append", isAlwaysNew: true);

            frames.AddRange(newFrames);

            LogMan.Log($"{newFrames.Count} frames appended");

            SetCurrentFrame(frames.Count - newFrames.Count);
        }

        public void SetFrames(List<Frame> newFrames)
        {
            if (newFrames == null || newFrames.Count == 0)
            {
                LogMan.LogWarning("No frames found");
                return;
            }

            BeginEdit("Load", isAlwaysNew: true);

            frames.Clear();
            frames.AddRange(newFrames);

            SetCurrentFrame(0);
        }

        public void SetEmitterType(int emitterId)
        {
            if (emitterId != currentEmitterId)
            {
                currentEmitterId = emitterId;

                onEmitterTypeChanged?.Invoke(currentEmitterId);
            }
        }

        // --- changes made on the Tempera (Follow Tempera) ---
        // applied to the current frame only while following and while the sequencer isn't playing (it then owns the
        // device). Raised with IsFromTempera so nothing is sent back. A repeat of what the frame already holds is
        // ignored, so an echo of the app's own output can't loop

        public void SetFollowTempera(bool isFollowing)
        {
            isFollowingTempera = isFollowing;
        }

        private bool CanFollowTempera => isFollowingTempera && playbackState != PlaybackState.Playing && temperaRecordState == RecordState.Idle;

        // a recording from the Tempera writes the frames; drawing on them meanwhile would be overwritten
        private bool IsDrawingBlocked => temperaRecordState == RecordState.Recording;

        public void SetEmitterTypeFromTempera(int emitterId)
        {
            if (!CanFollowTempera) return;

            SetEmitterType(emitterId);
        }

        public void AddEmitterFromTempera(Vector2Int position, int emitterId)
        {
            if (!CanFollowTempera || currentFrame.CheckSameEmitterAtPosition(position, emitterId)) return;

            BeginEdit("Tempera edit");

            // the colour is already resolved for 2-Lane by the decoder
            currentFrame.AddEmitter(position, emitterId, enforceTwoLane: false);
            PublishSequence();

            int emitterCount = EmitterUtils.GetEmitterCount(currentFrame.GetEmitterGroups());
            onAddEmitter?.Invoke(new EmitterDetail(position, emitterId, emitterCount, isFromTempera: true, currentFrame.Covered.Count));
        }

        public void RemoveEmitterFromTempera(Vector2Int position)
        {
            if (!CanFollowTempera || !currentFrame.HasEmitterAt(position)) return;

            BeginEdit("Tempera edit");

            if (currentFrame.TryRemoveEmitter(position, out int emitterId))
            {
                PublishSequence();

                int emitterCount = EmitterUtils.GetEmitterCount(currentFrame.GetEmitterGroups());
                onRemoveEmitter?.Invoke(new EmitterDetail(position, emitterId, emitterCount, isFromTempera: true, currentFrame.Covered.Count));
            }
        }

        public void RemoveEmitter(Vector2Int position)
        {
            if (IsDrawingBlocked || !currentFrame.HasEmitterAt(position)) return;

            BeginEdit("drawing");

            if (currentFrame.TryRemoveEmitter(position, out int emitterId))
            {
                PublishSequence();

                int emitterCount = EmitterUtils.GetEmitterCount(currentFrame.GetEmitterGroups());
                onRemoveEmitter?.Invoke(new EmitterDetail(position, emitterId, emitterCount, coveredCount: currentFrame.Covered.Count));
            }
        }

        public void AddEmitter(Vector2Int cellPosition)
        {
            if (IsDrawingBlocked) return;

            // nothing changes when the cell already holds the colour it would get, which in a 2-Lane lane is the lane's
            int drawnColour = Frame.GetDrawnColour(cellPosition, currentEmitterId);
            if (currentFrame.CheckSameEmitterAtPosition(cellPosition, drawnColour)) return;

            BeginEdit("drawing");

            int actualEmitterId = currentFrame.AddEmitter(cellPosition, currentEmitterId);
            PublishSequence();

            int emitterCount = EmitterUtils.GetEmitterCount(currentFrame.GetEmitterGroups());
            EmitterDetail emitterDetail = new EmitterDetail(cellPosition, actualEmitterId, emitterCount, coveredCount: currentFrame.Covered.Count);
            onAddEmitter?.Invoke(emitterDetail);
        }

        // --- edit tools ---

        public bool IsErasing => isErasing;

        public void ToggleEraseTool()
        {
            isErasing = !isErasing;

            LogMan.LogTemp(isErasing ? "Erase on: click or drag to remove" : "Erase off");
            onEraseToolChanged?.Invoke(isErasing);
        }

        public int DrawColour => currentEmitterId;

        // removes the draw colour from this frame: its emitters, the covered ones too, and the events that place it
        public void ClearDrawColour()
        {
            if (IsDrawingBlocked) return;

            var events = new List<FrameEvent>(currentFrame.Events);
            int removedEvents = events.RemoveAll(e => e.Type == FrameEventType.Place && e.EmitterId == currentEmitterId);

            if (!currentFrame.HasColour(currentEmitterId) && removedEvents == 0)
            {
                LogMan.LogTemp($"No {EmitterUtils.GetColourName(currentEmitterId)} in this frame");
                return;
            }

            BeginEdit("Clear " + EmitterUtils.GetColourName(currentEmitterId));

            currentFrame.RemoveColour(currentEmitterId);
            currentFrame.SetEvents(events);

            LogMan.Log($"{EmitterUtils.GetColourName(currentEmitterId)} cleared from frame {currentFrameIndex + 1}");

            NotifyFrameChanged();
        }

        // swaps the current frame with the one before (-1) or after (+1), and follows it
        public void MoveFrame(int direction)
        {
            int target = currentFrameIndex + (direction < 0 ? -1 : 1);

            if (target < 0 || target >= frames.Count) return;

            BeginEdit("Move frame");

            (frames[currentFrameIndex], frames[target]) = (frames[target], frames[currentFrameIndex]);

            LogMan.Log($"Frame moved to {target + 1}");

            SetCurrentFrame(target);
        }

        // --- undo and redo ---

        private void Update()
        {
            CheckGesture();
        }

        // a key or mouse press ends the step in progress, so the next change starts a new one. Read here and when an
        // edit begins, since a button's click can come before this Update in the same frame
        private void CheckGesture()
        {
            if (gestureFrameSeen == Time.frameCount) return;

            Mouse mouse = Mouse.current;
            Keyboard keyboard = Keyboard.current;

            bool isPressed = (mouse != null && (mouse.leftButton.wasPressedThisFrame || mouse.rightButton.wasPressedThisFrame ||
                                               mouse.middleButton.wasPressedThisFrame)) ||
                             (keyboard != null && keyboard.anyKey.wasPressedThisFrame);

            if (!isPressed) return;

            gestureFrameSeen = Time.frameCount;
            isNewStepPending = true;
        }

        // starts the next change as a new undo step (for tests and scripted edits)
        public void MarkUndoStep()
        {
            isNewStepPending = true;
        }

        // called before every change to the frames: keeps the frames as they were if this change starts a new step
        private void BeginEdit(string label, bool isAlwaysNew = false)
        {
            CheckGesture();

            float now = Time.unscaledTime;
            bool isTemperaPause = label == "Tempera edit" && now - lastEditTime > TemperaEditPause;
            bool isNewStep = isNewStepPending || isAlwaysNew || label != lastEditLabel || isTemperaPause || undoSteps.Count == 0;

            // a take is one step, whatever is pressed while it runs
            if (temperaRecordState == RecordState.Recording)
            {
                isNewStep = !isTakeStepStarted;
                isTakeStepStarted = true;
            }

            lastEditLabel = label;
            lastEditTime = now;

            if (!isNewStep) return;

            isNewStepPending = false;

            undoSteps.Add(new HistoryState(publishedSequence, currentFrameIndex, label));
            if (undoSteps.Count > UndoLimit) undoSteps.RemoveAt(0);

            redoSteps.Clear();
            RaiseUndoAvailability();
        }

        public bool CanUndo => undoSteps.Count > 0 && temperaRecordState != RecordState.Recording;

        public bool CanRedo => redoSteps.Count > 0 && temperaRecordState != RecordState.Recording;

        public void Undo()
        {
            if (temperaRecordState == RecordState.Recording)
            {
                LogMan.LogTemp("Stop recording to undo");
                return;
            }

            if (undoSteps.Count == 0)
            {
                LogMan.LogTemp("Nothing to undo");
                return;
            }

            HistoryState step = undoSteps[undoSteps.Count - 1];
            undoSteps.RemoveAt(undoSteps.Count - 1);
            redoSteps.Add(new HistoryState(publishedSequence, currentFrameIndex, step.Label));

            Restore(step);
            LogMan.Log("Undo: " + step.Label);
        }

        public void Redo()
        {
            if (temperaRecordState == RecordState.Recording)
            {
                LogMan.LogTemp("Stop recording to redo");
                return;
            }

            if (redoSteps.Count == 0)
            {
                LogMan.LogTemp("Nothing to redo");
                return;
            }

            HistoryState step = redoSteps[redoSteps.Count - 1];
            redoSteps.RemoveAt(redoSteps.Count - 1);
            undoSteps.Add(new HistoryState(publishedSequence, currentFrameIndex, step.Label));

            Restore(step);
            LogMan.Log("Redo: " + step.Label);
        }

        private void Restore(HistoryState state)
        {
            frames.Clear();

            foreach (FrameSnapshot snapshot in state.Frames)
                frames.Add(new Frame(snapshot));

            if (frames.Count == 0) frames.Add(new Frame());

            // the next change is a new step, whatever it is
            isNewStepPending = true;
            lastEditLabel = null;

            SetCurrentFrame(state.FrameIndex);
            RaiseUndoAvailability();
        }

        private void RaiseUndoAvailability()
        {
            onUndoAvailabilityChanged?.Invoke(CanUndo, CanRedo);
        }

        public IReadOnlyList<Frame> GetFramesFromCurrentPosition()
        {
            int count = frames.Count - currentFrameIndex;

            List<Frame> range = frames.GetRange(currentFrameIndex, count);

            LogMan.Log("Frame Count: " + range.Count);

            return range;
        }

        public int GetCurrentFrameNumber()
        {
            return currentFrameIndex + 1;
        }

        public IReadOnlyList<Frame> GetFrames()
        {
            return frames;
        }

        private FrameDetail GetFrameDetail(Frame frame)
        {
            return new FrameDetail(currentFrameIndex + 1, frames.Count, frame.GetEmitterGroups(), frame.Covered);
        }

        private void RecordFrame(FrameSnapshot content)
        {
            if (playbackState == PlaybackState.Playing) return;

            InsertFrameAt(currentFrameIndex + 1, new Frame(content));
        }

        private void SetCurrentFrame(int index)
        {
            int newIndex = Mathf.Clamp(index, 0, frames.Count - 1);

            currentFrame = frames[newIndex];
            currentFrameIndex = newIndex;

            NotifyFrameChanged();
        }

        private void AddFrame()
        {
            if (frames.Count == 0)
            {
                frames.Add(new Frame());
                SetCurrentFrame(0);
            }
            else
            {
                InsertFrameAt(currentFrameIndex + 1, new Frame());
            }
        }

        private void InsertFrameAt(int index, Frame frame)
        {        
            frames.Insert(index, frame);
            SetCurrentFrame(index);
            FrameInserted?.Invoke(index + 1);
        }

        public FrameSnapshot[] PublishedSequence => publishedSequence;

        public FrameSnapshot PublishedCurrentFrame => publishedCurrentFrame;

        private void PublishSequence()
        {
            var sequence = new FrameSnapshot[frames.Count];

            for (int i = 0; i < sequence.Length; i++)
            {
                sequence[i] = frames[i].GetSnapshot();
            }

            publishedSequence = sequence;

            if (currentFrame != null)
            {
                publishedCurrentFrame = currentFrame.GetSnapshot();
            }
        }

        private void NotifyFrameChanged()
        {
            // every structural or content change ends here, apart from single emitter edits
            PublishSequence();

            onFrameChanged?.Invoke(GetFrameDetail(currentFrame));
        }
    }
}