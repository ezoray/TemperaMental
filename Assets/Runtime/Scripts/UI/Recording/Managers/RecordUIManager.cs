using System.Collections;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Midi.Input;
using TemperaMental.Recording;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Recording
{
    // Record (the Record page's big button and the one in the transport): it flashes while armed and is red while
    // recording. The page also says what will happen and what's missing, and Rec results (the Transform row) shows
    // whether transform results become frames.
    public class RecordUIManager : MonoBehaviour
    {
        float flashInterval;
        RecordState temperaState;
        Coroutine flashing;
        MidiInputRouter inputRouter;
        float nextCheck;

        private void Awake()
        {
            flashInterval = ConfigRegistry.UI.RecordArmFlashInterval;
        }

        private void Start()
        {
            var record = UiRoot.Find<RecordEventController>();
            inputRouter = UiRoot.Find<MidiInputRouter>();

            UiRoot.Bind("RecordTransport", () => record.OnClickRecordTempera(), "Transform/Record", tip: "Record from the Tempera");
            UiRoot.Bind("RecordBig", () => record.OnClickRecordTempera(), tip: "Record from the Tempera");
            UiRoot.Bind("RecResults", () => record.OnClickRecordTransforms(), tip: "Each transform result becomes a new frame");

            ShowState();
        }

        private void Update()
        {
            if (Time.unscaledTime < nextCheck) return;
            nextCheck = Time.unscaledTime + 0.5f;

            bool isListening = inputRouter != null && inputRouter.IsListening;
            UiRoot.SetText("CheckInMark", isListening ? "✓" : "!");
            UiRoot.SetClass("CheckInMark", "check-mark--missing", !isListening);
            UiRoot.SetText("CheckInText", isListening ? "In is set" : "Choose the Tempera as In (top right)");
        }

        public void ActionOnRecordStateChanged(bool isOn)
        {
            UiRoot.SetText("RecResultsValue", isOn ? "On" : "Off");
            UiRoot.SetClass("RecResults", "row-btn--rec", isOn);
        }

        public void ActionOnTemperaRecordStateChanged(RecordState state)
        {
            temperaState = state;

            if (flashing != null)
            {
                StopCoroutine(flashing);
                flashing = null;
            }

            if (temperaState == RecordState.Armed && isActiveAndEnabled) flashing = StartCoroutine(Flash());
            else UiRoot.SetClass("RecordTransport", "btn--rec", temperaState == RecordState.Recording);

            ShowState();
        }

        private void ShowState()
        {
            bool isArmed = temperaState == RecordState.Armed;
            bool isRecording = temperaState == RecordState.Recording;

            UiRoot.SetText("RecordBig", isRecording ? "Recording" : isArmed ? "Armed" : "Record");
            UiRoot.SetClass("RecordBig", "record-big--armed", isArmed);
            UiRoot.SetClass("RecordBig", "record-big--recording", isRecording);
            if (!isArmed) UiRoot.SetClass("RecordBig", "record-big--flash", false);

            UiRoot.SetText("RecordHint", isRecording
                ? "Recording what you play on the Tempera. Press Record again to stop."
                : isArmed
                    ? "Armed: it starts as the Trigger says (a touch on the Tempera, Play, or both). Press Record again to disarm."
                    : "Press Record (Y), then play the Tempera. Mode, Length, Trigger and Start are in the row above.");
        }

        private IEnumerator Flash()
        {
            var wait = new WaitForSecondsRealtime(flashInterval);
            bool isOn = true;

            while (true)
            {
                UiRoot.SetClass("RecordTransport", "btn--rec", isOn);
                UiRoot.SetClass("RecordBig", "record-big--flash", isOn);
                isOn = !isOn;
                yield return wait;
            }
        }
    }
}
