using System.Collections;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Midi.Input;
using TemperaMental.Recording;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Recording
{
    // Record (the transport's): it flashes while armed and is red while recording. The Record page's Status says
    // what's missing or what's happening, and Rec results (Transform › Settings) shows whether transform results
    // become frames.
    public class RecordUIManager : MonoBehaviour
    {
        float flashInterval;
        RecordState temperaState;
        Coroutine flashing;
        MidiInputRouter inputRouter;
        MidiRecorder recorder;
        float nextCheck;
        bool isListening;

        private void Awake()
        {
            flashInterval = ConfigRegistry.UI.RecordArmFlashInterval;
        }

        private void Start()
        {
            var record = UiRoot.Find<RecordEventController>();
            inputRouter = UiRoot.Find<MidiInputRouter>();
            recorder = UiRoot.Find<MidiRecorder>();

            UiRoot.Bind("RecordTransport", () => record.OnClickRecordTempera(), "Transform/Record", tip: "Record from the Tempera");
            UiRoot.BindSeg("RecResultsSeg", index => { if ((index == 1) != isRecordingResults) record.OnClickRecordTransforms(); });
            UiRoot.SetSeg("RecResultsSeg", isRecordingResults ? 1 : 0);

            ShowState();
        }

        private void Update()
        {
            if (Time.unscaledTime < nextCheck) return;
            nextCheck = Time.unscaledTime + 0.1f;

            isListening = inputRouter != null && inputRouter.IsListening;
            UiRoot.SetText("CheckInMark", isListening ? "✓" : "!");
            UiRoot.SetClass("CheckInMark", "check-mark--missing", !isListening);
            UiRoot.SetText("CheckInText", isListening ? "In is set" : "Choose the Tempera as In (top right)");

            ShowState();
        }

        bool isRecordingResults;

        public void ActionOnRecordStateChanged(bool isOn)
        {
            isRecordingResults = isOn;
            UiRoot.SetSeg("RecResultsSeg", isOn ? 1 : 0);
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
            else SetRecordLit(temperaState == RecordState.Recording);

            ShowState();
        }

        private void ShowState()
        {
            bool isArmed = temperaState == RecordState.Armed;
            bool isRecording = temperaState == RecordState.Recording;

            string title;
            if (isRecording)
            {
                int beat = recorder != null ? recorder.RecordingBeat : 0;
                int length = recorder != null ? recorder.RecordingLength : 0;
                title = beat <= 0 ? "Recording" : length > 0 ? $"Recording beat {beat} of {length}" : $"Recording beat {beat}";
            }
            else if (isArmed)
            {
                title = (recorder != null ? recorder.Trigger : RecordTrigger.Either) switch
                {
                    RecordTrigger.Start => "Armed: waiting for Play",
                    RecordTrigger.Touch => "Armed: waiting for a touch",
                    RecordTrigger.Either => "Armed: waiting for Play or a touch",
                    _ => "Armed"
                };
            }
            else title = isListening ? "Ready" : "Not ready";

            UiRoot.SetText("RecordStatusTitle", title);
            UiRoot.SetClass("RecordStatusTitle", "status-title--rec", isArmed || isRecording);

            UiRoot.SetText("RecordHint", isRecording
                ? "Recording what you play on the Tempera. Press Record again to stop."
                : isArmed
                    ? "Press Record again to disarm."
                    : isListening
                        ? "Press Record (Y) and play the Tempera."
                        : "Then press Record (Y) and play the Tempera.");
        }

        // the transport's Record lights red: flashing while armed, steady while recording
        private static void SetRecordLit(bool isLit)
        {
            UiRoot.SetClass("RecordTransport", "btn--rec", isLit);
        }

        private IEnumerator Flash()
        {
            var wait = new WaitForSecondsRealtime(flashInterval);
            bool isOn = true;

            while (true)
            {
                SetRecordLit(isOn);
                isOn = !isOn;
                yield return wait;
            }
        }
    }
}
