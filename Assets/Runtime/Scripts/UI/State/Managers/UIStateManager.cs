using TemperaMental.Core;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.State
{
    // Locks controls by playback and recording state. Each control carries the class of the state that allows it
    // (gate-device, gate-file, …, in UIStates' bit order); what's allowed in each state is UIStates' presets.
    public class UIStateManager : MonoBehaviour
    {
        static readonly string[] GateClasses =
        {
            "gate-device", "gate-file", "gate-frame", "gate-transform", "gate-direction",
            "gate-record", "gate-playback", "gate-create", "gate-select", "gate-clock"
        };

        PlaybackState playbackState;
        RecordState recordState;

        private void Start()
        {
            Refresh();
        }

        private void ApplyState(UIStates uiState)
        {
            UiRoot.Do(root =>
            {
                for (int i = 0; i < GateClasses.Length; i++)
                {
                    bool isEnabled = ((int)uiState & (1 << i)) != 0;
                    root.Query(className: GateClasses[i]).ForEach(element => element.SetEnabled(isEnabled));
                }
            });
        }

        public void ActionOnPlaybackStateChanged(PlaybackState newPlaybackState)
        {
            playbackState = newPlaybackState;
            Refresh();
        }

        public void ActionOnTemperaRecordStateChanged(RecordState newRecordState)
        {
            recordState = newRecordState;
            Refresh();
        }

        private void Refresh()
        {
            if (recordState == RecordState.Recording)
            {
                ApplyState(UIStates.TemperaRecording);
                return;
            }

            switch (playbackState)
            {
                case PlaybackState.Playing:
                    ApplyState(UIStates.Playing);
                    break;
                case PlaybackState.Paused:
                    ApplyState(UIStates.Paused);
                    break;
                default:
                    ApplyState(UIStates.All);
                    break;
            }
        }
    }
}
