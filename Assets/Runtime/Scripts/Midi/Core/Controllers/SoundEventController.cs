using TemperaMental.Core;
using TemperaMental.Midi.Input;
using UnityEngine;

namespace TemperaMental.Midi.Core
{
    // the canvas and Hold controls, the Sound page (parameters, where changes go, what Hold plays, Arm), and what they follow
    public class SoundEventController : MonoBehaviour
    {
        [SerializeField] CanvasManager canvasManager;
        [SerializeField] HoldNoteManager holdNoteManager;
        [SerializeField] SoundParameterManager parameterManager;
        [SerializeField] TrackArmManager trackArmManager;

        // -1 or +1 from the Canvas buttons
        public void OnClickCanvas(int directionValue) => canvasManager.StepCanvas(directionValue);

        public void OnClickHold() => holdNoteManager.ToggleHold();

        // -1 or +1 from the Sound page's Hold note and Velocity buttons
        public void OnClickHoldNote(int directionValue) => holdNoteManager.StepNote(directionValue);

        public void OnClickHoldVelocity(int directionValue) => holdNoteManager.StepVelocity(directionValue);

        // the Sound page's row
        public void OnClickSendAllParameters() => parameterManager.SendAll();

        // Unset all, or Unset frame where changes go into frames
        public void OnClickUnsetAllParameters() => parameterManager.UnsetAllOrFrame();

        public void OnClickToggleLoadSends() => parameterManager.ToggleLoadSends();

        // 0–2 from the switch: Sequence, Frame, Rec moves
        public void OnPickTarget(int option) => parameterManager.SetTarget((SoundTarget)option);

        // track 0–7 from the Tracks section's Arm buttons
        public void OnClickArm(int track) => trackArmManager.ToggleArm(track);

        // a file was loaded (not appended): its parameters as (CC, value)
        public void ActionOnParametersLoaded(System.Collections.Generic.List<Vector2Int> parameters) => parameterManager.SetFromFile(parameters);

        // a file was loaded (not appended): its canvas, or -1
        public void ActionOnCanvasLoaded(int program) => canvasManager.SetCanvasFromFile(program, parameterManager.IsLoadSending);

        public void ActionOnMidiChannelChanged(int channel) => holdNoteManager.SetMidiChannel(channel);

        public void ActionOnPlaybackReadyStateChanged(bool isReady) => holdNoteManager.ActionOnPlaybackReadyStateChanged(isReady);

        // the frames' sound changes follow the current frame and playback
        public void ActionOnFrameChanged(FrameDetail detail) => parameterManager.ActionOnFrameChanged(detail);

        public void ActionOnPlaybackStateChanged(PlaybackState state) => parameterManager.ActionOnPlaybackStateChanged(state);

        // arm notes from the Tempera
        public void ActionOnTemperaControlEvent(TemperaControlEvent controlEvent) => trackArmManager.ActionOnTemperaControlEvent(controlEvent);

        public void ActionOnControlChannelChanged(int channel) => trackArmManager.SetControlChannel(channel);
    }
}
