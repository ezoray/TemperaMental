using TemperaMental.Core;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.State
{
    // Locks controls by playback and recording state. Each control carries the class of the state that allows it
    // (gate-device, gate-file, …, in UIStates' bit order); what's allowed in each state is UIStates' presets. A key whose
    // control is locked here says the state's reason (UiRoot.GateReason).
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

        private void ApplyState(UIStates uiState, string reason)
        {
            UiRoot.GateReason = reason;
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
                ApplyState(UIStates.TemperaRecording, "Stop recording first");
                return;
            }

            switch (playbackState)
            {
                // of what these two lock, only the transforms have keys
                case PlaybackState.Playing:
                    ApplyState(UIStates.Playing, "Stop playback to transform");
                    break;
                case PlaybackState.Paused:
                    ApplyState(UIStates.Paused, "Stop playback to transform");
                    break;
                default:
                    ApplyState(UIStates.All, null);
                    break;
            }
        }
    }
}
