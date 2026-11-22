using TemperaMental.Core;
using TemperaMental.Midi.Input;
using UnityEngine;

namespace TemperaMental.Recording
{
    public class RecordEventController : MonoBehaviour
    {
        [SerializeField] MidiRecorder recorder;
        [SerializeField] TakeManager takeManager;

        // the Record page's Takes < > (keys - and =): -1 an earlier take, +1 a later one
        public void OnClickTake(int direction) => takeManager.Step(direction);

        MidiInputRouter inputRouter;

        // the Record page's Record: arms, disarms or stops a recording from the Tempera. It won't arm with no In, as
        // nothing could be heard (disarming and stopping always work)
        public void OnClickRecordTempera()
        {
            if (recorder.State == RecordState.Idle)
            {
                if (inputRouter == null) inputRouter = FindAnyObjectByType<MidiInputRouter>();
                if (inputRouter != null && !inputRouter.IsListening)
                {
                    Logs.LogMan.Log("Choose the Tempera as In (top right) to record");
                    return;
                }
            }

            recorder.ToggleRecordTempera();
        }

        // the Transform page's Rec results: toggles recording transform results as new frames
        public void OnClickRecordTransforms() => recorder.ToggleRecordTransforms();

        // wired after the device record and Follow Tempera listeners
        public void ActionOnTemperaControlEvent(TemperaControlEvent controlEvent) => recorder.ActionOnTemperaControlEvent(controlEvent);

        // notes played on the Tempera (any channel but the Control channel)
        public void ActionOnPlayedNote(TemperaNoteEvent noteEvent) => recorder.ActionOnPlayedNote(noteEvent);

        // Record settings
        public void ActionOnRecordTriggerChanged(RecordTrigger trigger) => recorder.SetTrigger(trigger);

        public void ActionOnRecordModeChanged(RecordMode mode) => recorder.SetMode(mode);

        public void ActionOnRecordStartStateChanged(RecordStartState startState) => recorder.SetStartState(startState);

        public void ActionOnRecordLengthChanged(int frames) => recorder.SetLength(frames);

        public void ActionOnCountInChanged(int beats) => recorder.SetCountIn(beats);

        public void ActionOnQuantiseChanged(int ticks) => recorder.SetQuantise(ticks);
    }
}
