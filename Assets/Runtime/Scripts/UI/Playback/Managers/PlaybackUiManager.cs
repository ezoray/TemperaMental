using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Logs;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Playbacks;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Playbacks
{
    // Transport (Play / Stop), tempo (the BPM value, − +, its slider, Tap), Click, Loop and Direction, wherever
    // they're shown. Tempo is on Compose, Play, Transform and Record; Record's has Click as a switch with a beat light.
    public class PlaybackUIManager : MonoBehaviour
    {
        int minBpm;
        int maxBpm = 1000;
        int bpm = 128;
        bool isBpmLocked;
        bool isLooped;

        FrameSequenceEventController sequence;
        MidiTempoEventController tempo;
        MetronomeManager metronome;

        private void Awake()
        {
            minBpm = ConfigRegistry.Midi.MinBpm;
        }

        private void Start()
        {
            sequence = UiRoot.Find<FrameSequenceEventController>();
            tempo = UiRoot.Find<MidiTempoEventController>();
            metronome = UiRoot.Find<MetronomeManager>();

            UiRoot.Bind("PlayPause", () => sequence.OnClickTogglePlayPause(), "Playback/PlayPause",
                whenLocked: () => LogMan.LogTemp("Choose the Tempera as Out to play"));
            UiRoot.Bind("Stop", () => sequence.OnClickStop(), "Playback/Stop");
            UiRoot.Bind("BpmMinus", OnClickDecrementBpm, "Playback/MinusBpm", true, "BPM down", SayBpmLocked);
            UiRoot.Bind("BpmPlus", OnClickIncrementBpm, "Playback/PlusBpm", true, "BPM up", SayBpmLocked);
            UiRoot.Bind("Tap", OnClickTap, "Playback/Tap", tip: "Tap the tempo", whenLocked: SayBpmLocked);
            // Click is a switch, so its key and tooltip go on the switch (there's no element named Click)
            UiRoot.BindKey("Playback/Click", () => metronome.ToggleClick(), "ClickSeg", tip: "Click on each beat");
            UiRoot.BindSeg("ClickSeg", index => { if ((index == 1) != metronome.IsClickOn) metronome.ToggleClick(); });
            UiRoot.SetSeg("ClickSeg", metronome.IsClickOn ? 1 : 0);

            // the slider runs from the lowest BPM to Max BPM (Setup); it doesn't take keys, so arrows never move it
            UiRoot.ForEach("BpmSlider", element =>
            {
                if (!(element is SliderInt slider)) return;
                slider.focusable = false;
                slider.lowValue = minBpm;
                slider.highValue = Mathf.Max(minBpm + 1, maxBpm);
                slider.SetValueWithoutNotify(bpm);
                slider.RegisterValueChangedCallback(evt =>
                {
                    if (isBpmLocked || evt.newValue == bpm) return;
                    tempo.ActionOnBpmValueChanged(evt.newValue);
                });
            });

            UiRoot.BindSeg("LoopSeg", index => { if ((index == 1) != isLooped) sequence.OnClickChangeLoopState(); });
            UiRoot.BindKey("Playback/Loop", () => sequence.OnClickChangeLoopState(), "LoopSeg", tip: "Loop");

            UiRoot.BindSeg("DirectionSeg", index => sequence.OnPickDirection(index));
            UiRoot.BindKey("Playback/Reverse", () => sequence.OnClickToggleReverse(), "DirectionSeg", tip: "Next direction");
        }

        public void ActionOnClockModeChanged(ClockMode clockMode)
        {
            isBpmLocked = clockMode == ClockMode.Receive;
            UiRoot.SetEnabled("BpmMinus", !isBpmLocked);
            UiRoot.SetEnabled("BpmPlus", !isBpmLocked);
            UiRoot.SetEnabled("Tap", !isBpmLocked);
            UiRoot.SetEnabled("BpmSlider", !isBpmLocked);
        }

        private static void SayBpmLocked() => LogMan.LogTemp("BPM follows the clock source");

        public void OnClickIncrementBpm()
        {
            if (isBpmLocked || bpm + 1 > maxBpm) return;
            tempo.ActionOnBpmValueChanged(bpm + 1);
        }

        public void OnClickDecrementBpm()
        {
            if (isBpmLocked || bpm - 1 < minBpm) return;
            tempo.ActionOnBpmValueChanged(bpm - 1);
        }

        // Tap: the average of the last few taps, reset after a pause
        const int MaxTaps = 5;
        const float TapTimeout = 2f;
        readonly System.Collections.Generic.List<float> taps = new System.Collections.Generic.List<float>();

        public void OnClickTap()
        {
            if (isBpmLocked)
            {
                SayBpmLocked();
                return;
            }

            float now = Time.realtimeSinceStartup;
            if (taps.Count > 0 && now - taps[taps.Count - 1] > TapTimeout) taps.Clear();

            taps.Add(now);
            if (taps.Count > MaxTaps) taps.RemoveAt(0);

            if (taps.Count < 2)
            {
                LogMan.LogTemp("Tap again to set the BPM");
                return;
            }

            float beat = (taps[taps.Count - 1] - taps[0]) / (taps.Count - 1);
            int tapped = Mathf.Clamp(Mathf.RoundToInt(60f / beat), minBpm, maxBpm > 0 ? maxBpm : int.MaxValue);

            tempo.ActionOnBpmValueChanged(tapped);
            LogMan.LogTemp($"Tap: {tapped} BPM");
        }

        public void ActionOnMaxBpmChanged(int newMaxBpm)
        {
            maxBpm = newMaxBpm;
            UiRoot.ForEach("BpmSlider", element =>
            {
                if (!(element is SliderInt slider)) return;
                slider.highValue = Mathf.Max(minBpm + 1, maxBpm);
                slider.SetValueWithoutNotify(bpm);
            });
        }

        public void ActionOnClickChanged(bool isOn)
        {
            UiRoot.SetSeg("ClickSeg", isOn ? 1 : 0);
        }

        int litDot = -1;

        // Record's beat light: the dot of the beat in the bar, lit until a beat and a half has gone by without another
        private void Update()
        {
            if (metronome == null) return;

            float window = Mathf.Max(0.3f, 90f / Mathf.Max(1, bpm));
            int dot = metronome.LastBeat >= 0 && Time.unscaledTime - metronome.LastBeatTime < window ? (int)(metronome.LastBeat % 4) : -1;

            if (dot == litDot) return;

            litDot = dot;
            for (int i = 0; i < 4; i++) UiRoot.SetClass($"BeatDot{i}", "beat-dot--lit", i == dot);
        }

        public void ActionOnDirectionChanged(PlaybackDirection newDirection)
        {
            UiRoot.SetSeg("DirectionSeg", (int)newDirection);
        }

        // the old Reverse button's light; Direction shows it now
        public void ActionReverseStateChanged(bool isOn) { }

        public void ActionLoopStateChanged(bool isOn)
        {
            isLooped = isOn;
            UiRoot.SetSeg("LoopSeg", isOn ? 1 : 0);
        }

        public void ActionOnBpmChanged(int newBpm)
        {
            bpm = newBpm;
            UiRoot.SetText("BpmValue", newBpm.ToString());
            UiRoot.ForEach("BpmSlider", element => { if (element is SliderInt slider) slider.SetValueWithoutNotify(newBpm); });
        }

        public void ActionOnPlaybackStateChanged(PlaybackState playbackState)
        {
            bool isPlaying = playbackState == PlaybackState.Playing;
            UiRoot.SetText("PlayPause", isPlaying ? "Pause" : "► Play");
            UiRoot.SetClass("PlayPause", "btn--on", isPlaying || playbackState == PlaybackState.Paused);

            PlaybackUIStates flags = playbackState switch
            {
                PlaybackState.Playing => PlaybackUIStates.Playing,
                PlaybackState.Paused => PlaybackUIStates.Paused,
                PlaybackState.Stopped => PlaybackUIStates.Stopped,
                _ => PlaybackUIStates.Reset
            };

            isStopAllowed = (flags & PlaybackUIStates.Stop) != 0;
            ApplyTransport();
        }

        bool isReady;
        bool isStopAllowed;

        public void ActionOnPlaybackReadyStateChanged(bool ready)
        {
            isReady = ready;
            ApplyTransport();
        }

        private void ApplyTransport()
        {
            UiRoot.SetEnabled("PlayPause", isReady);
            UiRoot.SetEnabled("Stop", isReady && isStopAllowed);
            UiRoot.SetEnabled("Hold", isReady);
            UiRoot.SetEnabled("HoldSeg", isReady);
        }
    }
}
