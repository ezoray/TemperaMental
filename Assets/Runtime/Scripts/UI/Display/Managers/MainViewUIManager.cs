using System.Collections;
using System.Collections.Generic;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Devices;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Display.MainView
{
    public class MainViewUIManager : MonoBehaviour
    {
        // the display's top line: four readouts, chosen by the page (see PageReadouts)
        // the readouts panel (Main.uxml): ReadoutLabel0–3 / ReadoutName0–3 (what the value belongs to, for Last only) /
        // ReadoutValue0–3, then the status line (ClockStatus, SoundStatus, RecordStatus) and Message, which shows the log line
        // and temporary messages
        const int Slots = 4;

        [Tooltip("For the current frame's event and note counts")]
        [SerializeField] FrameManager frameManager;

        // live figures only: a setting the page shows in its sections never appears here too. Beat is the recorded beat
        // (Record), PlayBeat the playing one (Play); NextIn counts beats to the next latched transform
        enum Readout { Frame, Emitters, Beat, PlayBeat, Events, Notes, NextIn, Set, Last, Canvas }

        static readonly string[] ReadoutNames =
            { "Frame", "Emitters", "Beat", "Beat", "Events", "Notes", "Next in", "Set", "Last", "Canvas" };

        // what each page shows, in AppPage order. Frame is first on every page
        static readonly Readout[][] PageReadouts =
        {
            new[] { Readout.Frame, Readout.Emitters, Readout.Events, Readout.Notes },   // Compose
            new[] { Readout.Frame, Readout.PlayBeat, Readout.Emitters, Readout.Notes }, // Play
            new[] { Readout.Frame, Readout.Emitters, Readout.NextIn, Readout.Events },  // Transform
            new[] { Readout.Frame, Readout.Beat, Readout.Events, Readout.Notes },       // Record
            new[] { Readout.Frame, Readout.Set, Readout.Last, Readout.Canvas },         // Sound
            new[] { Readout.Frame, Readout.Emitters, Readout.Events, Readout.Notes }    // Setup
        };

        TemperaMental.Transforms.TransformManager transformManager;
        TemperaMental.Midi.Playbacks.MetronomeManager metronome;
        DeviceManager devices;
        SoundParameterManager sound;

        readonly string[] readoutTexts = new string[ReadoutNames.Length];
        // never serialized: a script reload restores private fields, and restoring this one wrote the old readout set
        // into the shared table it points at
        [System.NonSerialized] Readout[] shownReadouts = PageReadouts[0];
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

        private void Awake()
        {
            tempMessageDuration = ConfigRegistry.UI.TempMessageDuration;
            tempMessageFadeDuration = ConfigRegistry.UI.TempMessageFadeDuration;
            noneText = ConfigRegistry.UI.NoCanvasText;

            // until their first change arrives. Other objects may already have sent theirs from their own Awake, so
            // only empty ones are filled
            SetDefault(Readout.Canvas, noneText);
            SetDefault(Readout.Beat, noneText);
            SetDefault(Readout.PlayBeat, noneText);
            SetDefault(Readout.NextIn, noneText);
            SetDefault(Readout.Events, "0");
            SetDefault(Readout.Notes, "0");
            SetDefault(Readout.Set, "0");
            SetDefault(Readout.Last, noneText);
        }

        private void Start()
        {
            transformManager = UiRoot.Find<TemperaMental.Transforms.TransformManager>();
            metronome = UiRoot.Find<TemperaMental.Midi.Playbacks.MetronomeManager>();

            devices = UiRoot.Find<DeviceManager>();
            if (devices != null) devices.PortsChanged += RefreshClockStatus;
            sound = UiRoot.Find<SoundParameterManager>();
            if (sound != null) sound.RecordingMovesChanged += RefreshRecordStatus;
            RefreshClockStatus();
        }

        private void OnDestroy()
        {
            if (devices != null) devices.PortsChanged -= RefreshClockStatus;
            if (sound != null) sound.RecordingMovesChanged -= RefreshRecordStatus;
        }

        // the playing beat and the beats to the next transform change with the clock, so they're read while shown
        // the polled readouts' last values: their text is made only when they change, not every frame
        int shownNextIn = int.MinValue;
        long shownPlayBeat = long.MinValue;

        private void Update()
        {
            if (IsShown(Readout.NextIn) && transformManager != null)
            {
                int beats = transformManager.BeatsToNextTransform();
                if (beats != shownNextIn)
                {
                    shownNextIn = beats;
                    SetReadout(Readout.NextIn, beats > 0 ? (beats == 1 ? "1 beat" : $"{beats} beats") : noneText);
                }
            }
            else shownNextIn = int.MinValue;

            if (IsShown(Readout.PlayBeat) && metronome != null)
            {
                long beat = metronome.PlayingBeat;
                if (beat != shownPlayBeat)
                {
                    shownPlayBeat = beat;
                    SetReadout(Readout.PlayBeat, beat >= 0 ? $"{beat / 4 + 1}.{beat % 4 + 1}" : noneText);
                }
            }
            else shownPlayBeat = long.MinValue;
        }

        private bool IsShown(Readout readout) => System.Array.IndexOf(shownReadouts, readout) >= 0;

        private void SetDefault(Readout readout, string text)
        {
            if (readoutTexts[(int)readout] == null) SetReadout(readout, text);
        }

        // --- top line ---

        public void ActionOnPageChanged(AppPage page)
        {
            int index = Mathf.Clamp((int)page, 0, PageReadouts.Length - 1);
            shownReadouts = PageReadouts[index];

            for (int slot = 0; slot < shownReadouts.Length && slot < Slots; slot++)
            {
                UiRoot.SetText("ReadoutLabel" + slot, ReadoutNames[(int)shownReadouts[slot]].ToUpperInvariant());
                RefreshSlot(slot);
            }
        }

        // the selected transform: its type, rate and latch
        public void ActionOnTransformChanged(TransformType type, TransformDetail transformDetail)
        {
        }

        public void ActionOnLatchStateChanged(bool isLatched)
        {
        }

        public void ActionOnTransformsReset(TransformActiveEmitters activeEmitters)
        {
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
        }

        // the Sound page: the last change (the parameter beside the label, its value under them) and how many are set
        string lastSoundName = "";

        public void ActionOnSoundSummaryChanged(string lastName, string lastValue, int setCount, int total)
        {
            if (lastName != lastSoundName)
            {
                lastSoundName = lastName;
                RefreshReadout(Readout.Last);
            }

            SetReadout(Readout.Last, string.IsNullOrEmpty(lastValue) ? noneText : lastValue);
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
        }

        public void ActionOnControlChannelChanged(int channel)
        {
        }

        public void ActionOnOutputDeviceSelected(OutputDevice device)
        {
        }

        public void ActionOnOutputDeviceRemoved()
        {
        }

        public void ActionOnInputDeviceSelected(InputDevice device)
        {
        }

        public void ActionOnInputDeviceClosed()
        {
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
            RefreshReadout(readout);
        }

        private void RefreshReadout(Readout readout)
        {
            for (int slot = 0; slot < shownReadouts.Length; slot++)
            {
                if (shownReadouts[slot] == readout) RefreshSlot(slot);
            }
        }

        private void RefreshSlot(int slot)
        {
            if (slot >= Slots) return;

            UiRoot.SetText("ReadoutName" + slot, shownReadouts[slot] == Readout.Last ? lastSoundName : "");
            UiRoot.SetText("ReadoutValue" + slot, readoutTexts[(int)shownReadouts[slot]] ?? "");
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
            UiRoot.SetText("Message", Plain(message));
        }

        // LogMan colours its messages for the old LCD; the status line shows them in its own colour
        static readonly System.Text.RegularExpressions.Regex Tags = new System.Text.RegularExpressions.Regex("</?color[^>]*>");

        private static string Plain(string message) => message == null ? "" : Tags.Replace(message, "");

        private IEnumerator ShowTempMessage(string message)
        {
            UiRoot.SetText("Message", Plain(message));
            yield return new WaitForSeconds(tempMessageDuration);

            float elapsed = 0f;
            while (elapsed < tempMessageFadeDuration)
            {
                elapsed += Time.deltaTime;
                SetMessageAlpha(1f - (elapsed / tempMessageFadeDuration));
                yield return null;
            }

            SetMessageAlpha(1f);

            UiRoot.SetText("Message", Plain(lastLogMessage));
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
        }

        // --- status line ---

        public void ActionOnClockModeChanged(ClockMode mode)
        {
            clockMode = mode;
            RefreshClockStatus();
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
            string canvasText = canvas >= 0 ? $"Canvas {canvas + 1}" : "";
            string holdText = isHolding ? "Hold" : "";

            UiRoot.SetText("SoundStatus", canvasText.Length > 0 && holdText.Length > 0 ? $"{canvasText} · {holdText}" : canvasText + holdText);
        }

        // recording transform results
        public void ActionOnRecordingStateChanged(bool isRecording)
        {
            isRecordingTransforms = isRecording;
            RefreshRecordStatus();
        }

        // Send with nowhere to send it says so
        private string SendingStatus()
        {
            if (isClockToNone) return "Clock to: none";
            if (devices != null && devices.IsClockWithoutOutput) return "Clock to: no Out";
            return devices != null && devices.IsClockOutputMissing ? "Clock to: not connected" : "Sending clock";
        }

        // Receive with the chosen Clock from port gone says so
        private string ReceivingStatus()
        {
            if (isExternalClockPresent) return "External clock";
            return devices != null && devices.IsClockInputMissing ? "Clock from: not connected" : "No clock";
        }

        private void RefreshClockStatus()
        {
            UiRoot.SetText("ClockStatus", clockMode switch
            {
                ClockMode.Send => SendingStatus(),
                ClockMode.Receive => ReceivingStatus(),
                _ => "Internal clock"
            });
        }

        private void RefreshRecordStatus()
        {
            if (countInLeft > 0)
            {
                UiRoot.SetText("RecordStatus", "Count-in");
                return;
            }

            UiRoot.SetText("RecordStatus", recordState switch
            {
                RecordState.Armed => $"Armed: {recordTrigger}",
                RecordState.Recording => $"Rec {recordMode}",
                _ => isRecordingTransforms ? "Rec transforms" : sound != null && sound.IsRecordingMoves ? "Rec moves" : ""
            });
        }


        private void SetMessageAlpha(float alpha)
        {
            UiRoot.ForEach("Message", element => element.style.opacity = alpha);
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
