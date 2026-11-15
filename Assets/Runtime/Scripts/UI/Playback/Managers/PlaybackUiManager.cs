using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Logs;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace TemperaMental.UI.Playbacks
{
    public class PlaybackUIManager : MonoBehaviour
    {
        [SerializeField] CanvasGroup transportCanvasGroup;
        [SerializeField] Image playPauseButtonImage;
        [SerializeField] Image loopButtonImage;
        [SerializeField] Image reverseButtonImage;

        [Header("Order: Play, Stop")]
        [SerializeField] Button[] controlButtons;
        [SerializeField] TextMeshProUGUI playText;

        [SerializeField] Slider bpmSlider;

        string play;
        string pause;

        Color defaultOffColor;
        Color playOnColor;
        Color pauseOnColor;
        Color loopOnColor;
        Color reverseOnColor;

        int minBpm;
        int maxBpm;
        

        private void Awake()
        {
            play = ConfigRegistry.UI.Play;
            pause = ConfigRegistry.UI.Pause;

            defaultOffColor = ConfigRegistry.UI.DefaultColor;
            playOnColor = ConfigRegistry.UI.GreenColor;
            pauseOnColor = ConfigRegistry.UI.OrangeColor;
            loopOnColor = ConfigRegistry.UI.CyanColor;
            reverseOnColor = ConfigRegistry.UI.PurpleColor;

            minBpm = ConfigRegistry.Midi.MinBpm;

            bpmSlider.minValue = minBpm;
        }

        // while following external clock the tempo comes from the clock source, so the BPM controls are locked
        public void ActionOnClockModeChanged(ClockMode clockMode)
        {
            bpmSlider.interactable = clockMode != ClockMode.Receive;
        }

        public void OnClickIncrementBpm()
        {
            if (!bpmSlider.interactable) return;

            int newBpm = Mathf.RoundToInt(bpmSlider.value) + 1;

            if (newBpm <= maxBpm)
            {
                bpmSlider.value = newBpm;
            }
        }

        // Tap: the BPM from the last few taps; a pause of more than TapTimeout starts again
        const int MaxTaps = 5;
        const float TapTimeout = 2f;
        readonly System.Collections.Generic.List<float> taps = new System.Collections.Generic.List<float>();

        public void OnClickTap()
        {
            if (!bpmSlider.interactable)
            {
                LogMan.LogTemp("BPM follows the clock source");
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
            int bpm = Mathf.Clamp(Mathf.RoundToInt(60f / beat), minBpm, maxBpm > 0 ? maxBpm : int.MaxValue);

            bpmSlider.value = bpm;
            LogMan.LogTemp($"Tap: {bpm} BPM");
        }

        public void OnClickDecrementBpm()
        {
            if (!bpmSlider.interactable) return;

            int newBpm = Mathf.RoundToInt(bpmSlider.value) - 1;

            if (newBpm >= minBpm)
            {
                bpmSlider.value = newBpm;
            }
        }

        public void ActionOnMaxBpmChanged(int maxBpm)
        {
            this.maxBpm = maxBpm;

            bpmSlider.maxValue = maxBpm;
        }

        [SerializeField] TextMeshProUGUI directionText;
        [SerializeField] Image clickButtonImage;

        // Click (the metronome) lit while on
        public void ActionOnClickChanged(bool isOn)
        {
            if (clickButtonImage != null) clickButtonImage.color = isOn ? loopOnColor : defaultOffColor;
        }

        // the Direction button shows the direction under a dimmed caption
        public void ActionOnDirectionChanged(PlaybackDirection direction)
        {
            if (directionText == null) return;

            string name = direction switch
            {
                PlaybackDirection.Reverse => "Reverse",
                PlaybackDirection.PingPong => "Ping-pong",
                _ => "Forward"
            };

            directionText.text = $"<size=60%><alpha=#BB>DIRECTION</size>\n<alpha=#FF>{name}";
        }

        public void ActionReverseStateChanged(bool isOn)
        {
            reverseButtonImage.color = isOn ? reverseOnColor : defaultOffColor;
        }

        public void ActionLoopStateChanged(bool isOn)
        {
            loopButtonImage.color = isOn ? loopOnColor : defaultOffColor;
        }

        public void ActionOnBpmChanged(int newBpm)
        {
            if (Mathf.RoundToInt(bpmSlider.value) == newBpm) return;

            bpmSlider.value = newBpm;
        }

        public void ActionOnPlaybackStateChanged(PlaybackState playbackState)
        {
            switch (playbackState)
            {
                case PlaybackState.Reset:
                    playText.text = play;
                    playPauseButtonImage.color = defaultOffColor;
                    ApplyTransportState(PlaybackUIStates.Reset);
                    break;

                case PlaybackState.Playing:
                    playText.text = pause;
                    playPauseButtonImage.color = playOnColor;
                    ApplyTransportState(PlaybackUIStates.Playing);
                    break;

                case PlaybackState.Paused:
                    playText.text = play;
                    playPauseButtonImage.color = pauseOnColor;
                    ApplyTransportState(PlaybackUIStates.Paused);
                    break;

                case PlaybackState.Stopped:
                    playText.text = play;
                    playPauseButtonImage.color = defaultOffColor;
                    ApplyTransportState(PlaybackUIStates.Stopped);
                    break;
            }
        }

        public void ActionOnPlaybackReadyStateChanged(bool isReady)
        {
            transportCanvasGroup.interactable = isReady;
        }

        private void ApplyTransportState(PlaybackUIStates playbackFlags)
        {
            for (int i = 0; i < controlButtons.Length; i++)
            {
                bool isEnabled = ((int)playbackFlags & (1 << i)) != 0;

                controlButtons[i].interactable = isEnabled;
            }
        }
    }
}
