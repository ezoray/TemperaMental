using System.Collections;
using System.Collections.Generic;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TMPro;
using UnityEngine;

namespace TemperaMental.UI.Display.MainView
{
    public class MainViewUIManager : MonoBehaviour
    {
        // the display's top line: four readouts, chosen by the page (see PageReadouts)
        [Header("Top line, left to right")]
        [SerializeField] TextMeshProUGUI[] readoutLabels = new TextMeshProUGUI[4];
        [SerializeField] TextMeshProUGUI[] readoutValues = new TextMeshProUGUI[4];

        [Tooltip("For the current frame's event and note counts")]
        [SerializeField] FrameManager frameManager;

        [SerializeField] TextMeshProUGUI logText;

        // status line: the clock on the left, the canvas and Hold in the middle, recording on the right
        [SerializeField] TextMeshProUGUI clockStatusText;
        [SerializeField] TextMeshProUGUI soundStatusText;
        [SerializeField] TextMeshProUGUI recordStatusText;

        enum Readout { Bpm, Frame, Emitters, Canvas, Loop, Clock, Type, Rate, Latch, Beat, Events, Notes, In, Out, Channel, Control, Set, Last }

        static readonly string[] ReadoutNames =
            { "BPM", "Frame", "Emitters", "Canvas", "Loop", "Clock", "Type", "Rate", "Latch", "Beat", "Events", "Notes", "In", "Out", "Channel", "Control", "Set", "Last" };

        // what each page shows, in AppPage order. A readout shown on several pages keeps its column (BPM first, Frame
        // second, Emitters third), so it's always in the same place
        static readonly Readout[][] PageReadouts =
        {
            new[] { Readout.Bpm, Readout.Frame, Readout.Emitters, Readout.Canvas },     // Compose
            new[] { Readout.Bpm, Readout.Frame, Readout.Loop, Readout.Clock },          // Play
            new[] { Readout.Type, Readout.Rate, Readout.Emitters, Readout.Latch },      // Transform
            new[] { Readout.Beat, Readout.Frame, Readout.Events, Readout.Notes },       // Record
            new[] { Readout.Set, Readout.Frame, Readout.Last, Readout.Canvas },         // Sound
            new[] { Readout.In, Readout.Out, Readout.Channel, Readout.Control }         // Setup
        };

        readonly string[] readoutTexts = new string[ReadoutNames.Length];
        Readout[] shownReadouts = PageReadouts[0];
        string noneText = "-";

        int canvas = -1;
        bool isHolding;

        ClockMode clockMode;
        bool isClockToNone;
        bool isExternalClockPresent;
        RecordState recordState;
        RecordTrigger recordTrigger;
        RecordMode recordMode;
        bool isRecordingTransforms;

        float tempMessageDuration;
        float tempMessageFadeDuration;

        private Coroutine tempMessageCoroutine;
        private string lastLogMessage;

        Dictionary<float, string> transformRates;


        private void Awake()
        {
            tempMessageDuration = ConfigRegistry.UI.TempMessageDuration;
            tempMessageFadeDuration = ConfigRegistry.UI.TempMessageFadeDuration;
            noneText = ConfigRegistry.UI.NoCanvasText;

            transformRates = new Dictionary<float, string>();

            foreach (var timePair in ConfigRegistry.Transform.RatePairs)
            {
                transformRates.Add(timePair.Value, timePair.Label);
            }

            // until their first change arrives. Other objects may already have sent theirs from their own Awake, so
            // only empty ones are filled
            SetDefault(Readout.Canvas, noneText);
            SetDefault(Readout.Loop, "Off");
            SetDefault(Readout.Latch, "Off");
            SetDefault(Readout.Beat, noneText);
            SetDefault(Readout.Events, "0");
            SetDefault(Readout.Notes, "0");
            SetDefault(Readout.In, noneText);
            SetDefault(Readout.Out, noneText);
            SetDefault(Readout.Set, "0");
            SetDefault(Readout.Last, noneText);
        }

        private void SetDefault(Readout readout, string text)
        {
            if (readoutTexts[(int)readout] == null) SetReadout(readout, text);
        }

        // --- top line ---

        public void ActionOnPageChanged(AppPage page)
        {
            int index = Mathf.Clamp((int)page, 0, PageReadouts.Length - 1);
            shownReadouts = PageReadouts[index];

            for (int slot = 0; slot < shownReadouts.Length && slot < readoutLabels.Length; slot++)
            {
                if (readoutLabels[slot] != null) readoutLabels[slot].text = ReadoutNames[(int)shownReadouts[slot]];
                RefreshSlot(slot);
            }
        }

        // the selected transform: its type, rate and latch
        public void ActionOnTransformChanged(TransformType type, TransformDetail transformDetail)
        {
            SetReadout(Readout.Type, type.ToString());
            SetRateTextLabel(transformDetail.Rate);
            SetReadout(Readout.Latch, transformDetail.IsLatched ? "On" : "Off");
        }

        public void ActionOnLatchStateChanged(bool isLatched)
        {
            SetReadout(Readout.Latch, isLatched ? "On" : "Off");
        }

        public void ActionOnTransformsReset(TransformActiveEmitters activeEmitters)
        {
            SetReadout(Readout.Latch, "Off");
        }

        bool isLooped;
        Vector2Int loopRange;

        public void ActionOnLoopStateChanged(bool looped)
        {
            isLooped = looped;
            RefreshLoop();
        }

        // the Loop readout shows the range while one is set, e.g. "On 3-6"
        public void ActionOnLoopRangeChanged(Vector2Int range)
        {
            loopRange = range;
            RefreshLoop();
        }

        private void RefreshLoop()
        {
            string state = isLooped ? "On" : "Off";
            SetReadout(Readout.Loop, loopRange.x > 0 ? $"{state} {loopRange.x}-{loopRange.y}" : state);
        }

        // the Sound page: the last change and how many are set
        public void ActionOnSoundSummaryChanged(string last, int setCount, int total)
        {
            SetReadout(Readout.Last, string.IsNullOrEmpty(last) ? noneText : last);
            SetReadout(Readout.Set, $"{setCount} / {total}");
        }

        // counting in before a recording: the Beat readout counts down and the status line says so
        int countInLeft;

        public void ActionOnCountInChanged(int beatsLeft)
        {
            countInLeft = beatsLeft;

            if (beatsLeft > 0) SetReadout(Readout.Beat, $"In {beatsLeft}");
            else if (readoutTexts[(int)Readout.Beat] != null && readoutTexts[(int)Readout.Beat].StartsWith("In ")) SetReadout(Readout.Beat, noneText);

            RefreshRecordStatus();
        }

        // 1–16, as shown on the Setup page
        public void ActionOnMidiChannelChanged(int channel)
        {
            SetReadout(Readout.Channel, channel.ToString());
        }

        public void ActionOnControlChannelChanged(int channel)
        {
            SetReadout(Readout.Control, channel.ToString());
        }

        public void ActionOnOutputDeviceSelected(OutputDevice device)
        {
            SetReadout(Readout.Out, device != null ? device.Name : noneText);
        }

        public void ActionOnOutputDeviceRemoved()
        {
            SetReadout(Readout.Out, noneText);
        }

        public void ActionOnInputDeviceSelected(InputDevice device)
        {
            SetReadout(Readout.In, device != null ? device.Name : noneText);
        }

        public void ActionOnInputDeviceClosed()
        {
            SetReadout(Readout.In, noneText);
        }

        // counted from 1 while recording from the Tempera, 0 otherwise
        public void ActionOnRecordedBeatChanged(int beat)
        {
            SetReadout(Readout.Beat, beat > 0 ? beat.ToString() : noneText);
        }

        private void SetReadout(Readout readout, string text)
        {
            if (readoutTexts[(int)readout] == text) return;

            readoutTexts[(int)readout] = text;

            for (int slot = 0; slot < shownReadouts.Length; slot++)
            {
                if (shownReadouts[slot] == readout) RefreshSlot(slot);
            }
        }

        private void RefreshSlot(int slot)
        {
            if (slot >= readoutValues.Length || readoutValues[slot] == null) return;

            readoutValues[slot].text = readoutTexts[(int)shownReadouts[slot]] ?? "";
        }

        // the frame's timed events (placements, removals, colour changes) and notes
        private void RefreshFrameEvents(int frameNumber)
        {
            FrameSnapshot[] sequence = frameManager != null ? frameManager.PublishedSequence : null;

            if (sequence == null || frameNumber < 1 || frameNumber > sequence.Length) return;

            int events = 0, notes = 0;

            foreach (FrameEvent frameEvent in sequence[frameNumber - 1].Events)
            {
                if (frameEvent.Type == FrameEventType.NoteOn) notes++;
                else if (!frameEvent.IsSound) events++;
            }

            SetReadout(Readout.Events, events.ToString());
            SetReadout(Readout.Notes, notes.ToString());
        }

        public void ActionOnTransformRateChanged(int rate)
        {
            SetRateTextLabel(rate);
        }

        public void ActionOnRemoveEmitter(EmitterDetail emitterDetail)
        {
            SetReadout(Readout.Emitters, emitterDetail.EmitterCount.ToString());
        }

        public void ActionOnAddEmitter(EmitterDetail emitterDetail)
        {
            SetReadout(Readout.Emitters, emitterDetail.EmitterCount.ToString());
        }

        public void ActionOnTempMessage(string message)
        {
            SetMessageAlpha(1f);

            if (tempMessageCoroutine != null) StopCoroutine(tempMessageCoroutine);
            tempMessageCoroutine = StartCoroutine(ShowTempMessage(message));
        }

        public void ActionOnLogMessage(string message)
        {
            lastLogMessage = message;
            if (tempMessageCoroutine != null)
            {
                StopCoroutine(tempMessageCoroutine);
                tempMessageCoroutine = null;

                SetMessageAlpha(1f);
            }
            logText.text = message;
        }

        private IEnumerator ShowTempMessage(string message)
        {
            logText.text = message;
            yield return new WaitForSeconds(tempMessageDuration);

            float elapsed = 0f;
            while (elapsed < tempMessageFadeDuration)
            {
                elapsed += Time.deltaTime;
                SetMessageAlpha(1f - (elapsed / tempMessageFadeDuration));
                yield return null;
            }

            SetMessageAlpha(1f);

            logText.text = lastLogMessage;
            tempMessageCoroutine = null;
        }

        public void ActionOnFrameChanged(FrameDetail frameDetail)
        {
            SetReadout(Readout.Frame, $"{frameDetail.FrameNumber} / {frameDetail.FrameTotal}");
            SetReadout(Readout.Emitters, frameDetail.EmitterCount.ToString());

            RefreshFrameEvents(frameDetail.FrameNumber);
        }

        public void ActionOnBpmChanged(int bpm)
        {
            SetReadout(Readout.Bpm, bpm.ToString());
        }

        // --- status line ---

        public void ActionOnClockModeChanged(ClockMode mode)
        {
            clockMode = mode;
            RefreshClockStatus();

            SetReadout(Readout.Clock, mode.ToString());
        }

        // where the clock goes: "" is the Out device, ClockToNoneValue is nowhere
        public void ActionOnClockToChanged(string choice)
        {
            isClockToNone = choice == ConfigRegistry.Midi.ClockToNoneValue;
            RefreshClockStatus();
        }

        public void ActionOnExternalClockPresenceChanged(bool isPresent)
        {
            isExternalClockPresent = isPresent;
            RefreshClockStatus();
        }

        public void ActionOnTemperaRecordStateChanged(RecordState state)
        {
            recordState = state;
            RefreshRecordStatus();
        }

        public void ActionOnRecordTriggerChanged(RecordTrigger trigger)
        {
            recordTrigger = trigger;
            RefreshRecordStatus();
        }

        public void ActionOnRecordModeChanged(RecordMode mode)
        {
            recordMode = mode;
            RefreshRecordStatus();
        }

        // the Tempera canvas (Program Change 0–127, shown 1–128), or -1
        public void ActionOnCanvasChanged(int program)
        {
            canvas = program;
            RefreshSoundStatus();

            SetReadout(Readout.Canvas, program >= 0 ? (program + 1).ToString() : noneText);
        }

        public void ActionOnHoldChanged(bool isHold)
        {
            isHolding = isHold;
            RefreshSoundStatus();
        }

        private void RefreshSoundStatus()
        {
            if (soundStatusText == null) return;

            string canvasText = canvas >= 0 ? $"Canvas {canvas + 1}" : "";
            string holdText = isHolding ? "Hold" : "";

            soundStatusText.text = canvasText.Length > 0 && holdText.Length > 0 ? $"{canvasText}  {holdText}" : canvasText + holdText;
        }

        // recording transform results
        public void ActionOnRecordingStateChanged(bool isRecording)
        {
            isRecordingTransforms = isRecording;
            RefreshRecordStatus();
        }

        private void RefreshClockStatus()
        {
            if (clockStatusText == null) return;

            clockStatusText.text = clockMode switch
            {
                ClockMode.Send => isClockToNone ? "Clock to: none" : "Sending clock",
                ClockMode.Receive => isExternalClockPresent ? "External clock" : "No clock",
                _ => "Internal clock"
            };
        }

        private void RefreshRecordStatus()
        {
            if (recordStatusText == null) return;

            if (countInLeft > 0)
            {
                recordStatusText.text = "Count-in";
                return;
            }

            recordStatusText.text = recordState switch
            {
                RecordState.Armed => $"Armed: {recordTrigger}",
                RecordState.Recording => $"Rec {recordMode}",
                _ => isRecordingTransforms ? "Rec transforms" : ""
            };
        }

        private void SetRateTextLabel(int rate)
        {
            if (transformRates.TryGetValue(rate, out var rateLabel))
            {
                SetReadout(Readout.Rate, rateLabel);
            }
        }

        private void SetMessageAlpha(float alpha)
        {
            Color color = logText.color;
            color.a = alpha;
            logText.color = color;
        }

        private void OnDisable()
        {
            if (tempMessageCoroutine != null)
            {
                StopCoroutine(tempMessageCoroutine);
                tempMessageCoroutine = null;
            }
        }
    }
}
