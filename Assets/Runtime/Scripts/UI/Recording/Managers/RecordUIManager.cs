using System.Collections;
using System.Collections.Generic;
using System.Linq;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Devices;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Recording;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Recording
{
    // Record (the transport's): it flashes while armed and is red while recording. The Record page's Status says
    // what's missing or what's happening, including whether a note is playing (the Tempera is silent without one),
    // Voice's Keys from menu lists the inputs a keyboard can be played through, and Rec results (Transform › Settings)
    // shows whether transform results become frames.
    public class RecordUIManager : MonoBehaviour
    {
        float flashInterval;
        RecordState temperaState;
        Coroutine flashing;
        RecordEventController record;
        MidiRecorder recorder;
        float nextCheck;
        bool isListening;

        const string NoKeysText = "None";

        HoldNoteManager hold;
        KeysThruManager keys;
        DeviceManager devices;
        FrameSequenceManager sequencer;
        TemperaSettingsManager tempera;

        private void Awake()
        {
            flashInterval = ConfigRegistry.UI.RecordArmFlashInterval;
        }

        private void Start()
        {
            record = UiRoot.Find<RecordEventController>();
            recorder = UiRoot.Find<MidiRecorder>();

            UiRoot.Bind("RecordTransport", () => record.OnClickRecordTempera(), "Transform/Record", tip: "Record from the Tempera");
            UiRoot.BindSeg("RecResultsSeg", index => { if ((index == 1) != isRecordingResults) record.OnClickRecordTransforms(); });
            UiRoot.SetSeg("RecResultsSeg", isRecordingResults ? 1 : 0);

            hold = UiRoot.Find<HoldNoteManager>();
            keys = UiRoot.Find<KeysThruManager>();
            devices = UiRoot.Find<DeviceManager>();
            sequencer = UiRoot.Find<FrameSequenceManager>();
            tempera = UiRoot.Find<TemperaSettingsManager>();

            if (devices != null)
            {
                devices.KeysChoicesChanged += ShowKeysChoices;

                UiRoot.ForEach("KeysFrom", element =>
                {
                    if (element is DropdownField field)
                        field.RegisterValueChangedCallback(evt => devices.SetKeysInput(evt.newValue == NoKeysText ? "" : evt.newValue));
                });
            }

            ShowKeysChoices();
            ShowState();
        }

        private void OnDestroy()
        {
            if (devices != null) devices.KeysChoicesChanged -= ShowKeysChoices;
        }

        // None, then every input but In; a chosen device that isn't connected stays shown
        private void ShowKeysChoices()
        {
            if (devices == null) return;

            var choices = new List<string> { NoKeysText };
            choices.AddRange(devices.KeysChoices);

            string choice = devices.KeysChoice;
            if (choice != "" && !choices.Contains(choice)) choices.Add(choice);

            UiRoot.ForEach("KeysFrom", element =>
            {
                if (!(element is DropdownField field)) return;

                field.choices = choices;
                field.SetValueWithoutNotify(choice == "" ? NoKeysText : choice);
            });
        }

        // the Status line about the voice: what's sounding, or that nothing is
        private void ShowVoice()
        {
            var parts = new List<string>();

            if (hold != null && hold.IsHolding) parts.Add("Hold " + FrameEvent.NoteName(hold.Note));

            string keysName = keys != null ? keys.DeviceName : null;
            if (keys != null && keys.HeldNotes.Count > 0)
                parts.Add((keysName ?? "Keys") + " " + string.Join(" ", keys.HeldNotes.Take(4).Select(FrameEvent.NoteName)));

            string tempera = recorder != null ? recorder.TemperaNoteNames : "";
            if (tempera != "") parts.Add("Tempera " + tempera);

            if (sequencer != null && sequencer.HasSoundingNotes) parts.Add("the frames' notes");

            bool isSounding = parts.Count > 0;

            UiRoot.SetText("CheckVoiceMark", isSounding ? "✓" : "!");
            UiRoot.SetClass("CheckVoiceMark", "check-mark--missing", !isSounding);
            UiRoot.SetText("CheckVoiceText", isSounding
                ? "Notes: " + string.Join(", ", parts)
                : keysName != null
                    ? $"No note yet: play {keysName}, or turn on Hold"
                    : "No note is playing: the Tempera will be silent");
        }

        private void Update()
        {
            if (Time.unscaledTime < nextCheck) return;
            nextCheck = Time.unscaledTime + 0.1f;

            isListening = record != null && record.IsInputListening;
            UiRoot.SetText("CheckInMark", isListening ? "✓" : "!");
            UiRoot.SetClass("CheckInMark", "check-mark--missing", !isListening);
            // the port and the channel, as either can be the wrong one
            UiRoot.SetText("CheckInText", isListening
                ? $"Listening to {devices.InputName} on Control channel {tempera.ControlChannel}"
                : "Choose the Tempera as In (top right)");

            ShowVoice();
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

            // these are settled when a recording is armed, and what's already on the Tempera follows from them
            bool isIdle = temperaState == RecordState.Idle;
            UiRoot.SetEnabled("RecordModeField", isIdle);
            UiRoot.SetEnabled("RecordTriggerField", isIdle);
            UiRoot.SetEnabled("RecordStartField", isIdle);
            UiRoot.SetEnabled("RecordLengthField", isIdle);

            ShowState();
        }

        private void ShowState()
        {
            bool isArmed = temperaState == RecordState.Armed;
            bool isRecording = temperaState == RecordState.Recording;
            int countInLeft = sequencer != null ? sequencer.CountInLeft : 0;

            string title;
            if (isRecording)
            {
                int beat = recorder != null ? recorder.RecordingBeat : 0;
                int length = recorder != null ? recorder.RecordingLength : 0;
                title = beat <= 0 ? "Recording" : length > 0 ? $"Recording beat {beat} of {length}" : $"Recording beat {beat}";
            }
            else if (isArmed && countInLeft > 0) title = $"Counting in: {countInLeft}";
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
