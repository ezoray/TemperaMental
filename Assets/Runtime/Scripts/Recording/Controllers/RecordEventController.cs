using TemperaMental.Core;
using TemperaMental.Midi.Input;
using UnityEngine;

namespace TemperaMental.Recording
{
    public class RecordEventController : MonoBehaviour
    {
        [SerializeField] MidiRecorder recorder;
        [SerializeField] TakeManager takeManager;

        [Tooltip("The In device's router, not the one for a separate Clock from: recording from the Tempera needs it")]
        [SerializeField] MidiInputRouter inputRouter;

        // whether In is set and heard. The Record page's Status shows it too, so it always agrees with the button
        public bool IsInputListening => inputRouter != null && inputRouter.IsListening;

        // the Record page's Takes < > (keys - and =): -1 an earlier take, +1 a later one
        public void OnClickTake(int direction) => takeManager.Step(direction);

        // the Record page's Record: arms, disarms or stops a recording from the Tempera. It won't arm with no In, as
        // nothing could be heard (disarming and stopping always work)
        public void OnClickRecordTempera()
        {
            if (recorder.State == RecordState.Idle && !IsInputListening)
            {
                Logs.LogMan.Log("Choose the Tempera as In (top right) to record");
                return;
            }

            recorder.ToggleRecordTempera();
        }

        // the Transform page's Rec results: toggles recording transform results as new frames
        public void OnClickRecordTransforms() => recorder.ToggleRecordTransforms();

        // wired after the device record and Follow Tempera listeners
        public void ActionOnTemperaControlEvent(TemperaControlEvent controlEvent) => recorder.ActionOnTemperaControlEvent(controlEvent);

        // notes played on the Tempera (any channel but the Control channel)
        public void ActionOnPlayedNote(TemperaNoteEvent noteEvent) => recorder.ActionOnPlayedNote(noteEvent);

        // notes played through the app (Record › Voice › Keys from), as sent to the Tempera
        public void ActionOnKeysNote(TemperaNoteEvent noteEvent) => recorder.ActionOnKeysNote(noteEvent);

        // Hold's note going on and off
        public void ActionOnHoldNote(TemperaNoteEvent noteEvent) => recorder.ActionOnHoldNote(noteEvent);

        public void ActionOnKeepHoldChanged(bool isKept) => recorder.SetKeepHold(isKept);

        public void ActionOnTouchOnBeatChanged(bool isOnBeat) => recorder.SetTouchOnBeat(isOnBeat);

        // Record settings
        public void ActionOnRecordTriggerChanged(RecordTrigger trigger) => recorder.SetTrigger(trigger);

        public void ActionOnRecordModeChanged(RecordMode mode) => recorder.SetMode(mode);

        public void ActionOnRecordStartStateChanged(RecordStartState startState) => recorder.SetStartState(startState);

        public void ActionOnRecordLengthChanged(int frames) => recorder.SetLength(frames);

        public void ActionOnCountInChanged(int beats) => recorder.SetCountIn(beats);

        public void ActionOnQuantiseChanged(int ticks) => recorder.SetQuantise(ticks);
    }
}
