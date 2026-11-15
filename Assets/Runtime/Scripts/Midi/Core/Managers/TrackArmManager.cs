using TemperaMental.Applications.Config;
using TemperaMental.Logs;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.Output;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Core
{
    // The Sound page's Arm buttons: arming gets one of the Tempera's 8 tracks ready to record audio. The Tempera arms
    // and disarms a track with notes 100–107 on its Control channel, both ways: the app sends one (Note On then Note
    // Off) for a press, and hears one when a track is armed on the Tempera. The manual doesn't say which note does what,
    // so each note is taken as a switch; a note heard straight after the app sent the same one is its echo and ignored.
    // Not remembered between runs: the Tempera keeps its own.
    public class TrackArmManager : MonoBehaviour
    {
        const int TrackCount = 8;
        const float EchoWindow = 0.3f;
        const int ArmVelocity = 127;

        [SerializeField] MidiOutputScheduler outputScheduler;

        // (track 0–7, armed)
        [SerializeField] UnityEvent<int, bool> onArmChanged = new UnityEvent<int, bool>();

        readonly bool[] isArmed = new bool[TrackCount];
        readonly float[] sentTimes = new float[TrackCount];

        // 0–15
        int controlChannel;
        int armFirstNote;

        private void Awake()
        {
            controlChannel = ConfigRegistry.Midi.DefaultControlChannel - 1;
            armFirstNote = ConfigRegistry.Midi.ControlArmFirstNote;

            for (int i = 0; i < TrackCount; i++) sentTimes[i] = float.NegativeInfinity;
        }

        private void Start()
        {
            for (int i = 0; i < TrackCount; i++) onArmChanged?.Invoke(i, isArmed[i]);
        }

        public bool IsArmed(int track) => track >= 0 && track < TrackCount && isArmed[track];

        // channel 1–16, as the Setup page shows it
        public void SetControlChannel(int channel)
        {
            controlChannel = Mathf.Clamp(channel - 1, 0, 15);
        }

        // track 0–7, from an Arm button
        public void ToggleArm(int track)
        {
            if (track < 0 || track >= TrackCount) return;

            int note = armFirstNote + track;
            outputScheduler.EnqueueNoteOn(controlChannel, note, ArmVelocity);
            outputScheduler.EnqueueNoteOff(controlChannel, note);

            sentTimes[track] = Time.realtimeSinceStartup;
            SetArmed(track, !isArmed[track]);

            LogMan.LogTemp(isArmed[track] ? $"Track {track + 1} armed" : $"Track {track + 1} disarmed");
        }

        // an arm note from the Tempera (decoded on its Control channel)
        public void ActionOnTemperaControlEvent(TemperaControlEvent controlEvent)
        {
            if (controlEvent.Kind != TemperaControlKind.ArmTrack) return;

            int track = controlEvent.Track - 1;
            if (track < 0 || track >= TrackCount) return;

            // the Tempera repeating the app's own press
            if (Time.realtimeSinceStartup - sentTimes[track] < EchoWindow) return;

            SetArmed(track, !isArmed[track]);
            LogMan.Log(isArmed[track] ? $"Track {track + 1} armed on the Tempera" : $"Track {track + 1} disarmed on the Tempera");
        }

        private void SetArmed(int track, bool armed)
        {
            isArmed[track] = armed;
            onArmChanged?.Invoke(track, armed);
        }
    }
}
