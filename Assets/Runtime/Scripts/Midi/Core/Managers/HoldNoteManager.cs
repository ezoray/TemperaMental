using TemperaMental.Applications.Config;
using TemperaMental.Logs;
using TemperaMental.Midi.Output;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Core
{
    // Hold: keeps one note on (middle C at 100 unless changed on the Sound page, on the app's MIDI channel), so the
    // Tempera sounds whatever emitters are placed without a note being played on it: drawing, transforms, and playback
    // of frames without notes. The Tempera needs a voice playing to make sound. Hold itself isn't remembered between
    // runs (the output scheduler releases it when the app quits); the note and velocity are.
    public class HoldNoteManager : MonoBehaviour
    {
        const string NotePrefsKey = "HoldNote";
        const string VelocityPrefsKey = "HoldVelocity";

        [SerializeField] MidiOutputScheduler outputScheduler;

        [SerializeField] UnityEvent<bool> onHoldChanged = new UnityEvent<bool>();

        // 0–127, and 1–127
        [SerializeField] UnityEvent<int> onNoteChanged = new UnityEvent<int>();
        [SerializeField] UnityEvent<int> onVelocityChanged = new UnityEvent<int>();

        int note;
        int velocity;
        int channel;
        bool isHolding;

        private void Awake()
        {
            note = Mathf.Clamp(PlayerPrefs.GetInt(NotePrefsKey, ConfigRegistry.Midi.HoldNote), 0, 127);
            velocity = Mathf.Clamp(PlayerPrefs.GetInt(VelocityPrefsKey, ConfigRegistry.Midi.HoldVelocity), 1, 127);
            channel = ConfigRegistry.Midi.DefaultMidiChannel - 1;
        }

        private void Start()
        {
            onHoldChanged?.Invoke(isHolding);
            onNoteChanged?.Invoke(note);
            onVelocityChanged?.Invoke(velocity);
        }

        public bool IsHolding => isHolding;

        public int Note => note;

        public int Velocity => velocity;

        // the Sound page's Hold note − + (repeats while held): a held note moves to the new one at once
        public void StepNote(int direction)
        {
            SetNote(note + (direction < 0 ? -1 : 1));
        }

        public void SetNote(int newNote)
        {
            newNote = Mathf.Clamp(newNote, 0, 127);
            if (newNote == note) return;

            if (isHolding) outputScheduler.EnqueueNoteOff(channel, note);

            note = newNote;

            if (isHolding) outputScheduler.EnqueueNoteOn(channel, note, velocity);

            PlayerPrefs.SetInt(NotePrefsKey, note);
            PlayerPrefs.Save();

            LogMan.LogTemp($"Hold note {Frames.FrameEvent.NoteName(note)}");
            onNoteChanged?.Invoke(note);
        }

        // the Sound page's Velocity − +: a held note is played again at the new velocity
        public void StepVelocity(int direction)
        {
            SetVelocity(velocity + (direction < 0 ? -1 : 1));
        }

        public void SetVelocity(int newVelocity)
        {
            newVelocity = Mathf.Clamp(newVelocity, 1, 127);
            if (newVelocity == velocity) return;

            velocity = newVelocity;

            if (isHolding)
            {
                outputScheduler.EnqueueNoteOff(channel, note);
                outputScheduler.EnqueueNoteOn(channel, note, velocity);
            }

            PlayerPrefs.SetInt(VelocityPrefsKey, velocity);
            PlayerPrefs.Save();

            LogMan.LogTemp($"Hold velocity {velocity}");
            onVelocityChanged?.Invoke(velocity);
        }

        public void ToggleHold() => SetHold(!isHolding);

        public void SetHold(bool hold)
        {
            if (hold == isHolding) return;

            isHolding = hold;

            if (isHolding) outputScheduler.EnqueueNoteOn(channel, note, velocity);
            else outputScheduler.EnqueueNoteOff(channel, note);

            LogMan.LogTemp(isHolding ? $"Holding note {Frames.FrameEvent.NoteName(note)}" : "Hold off");
            onHoldChanged?.Invoke(isHolding);
        }

        // 1–16: a held note moves to the new channel
        public void SetMidiChannel(int newChannel)
        {
            int zeroBased = Mathf.Clamp(newChannel - 1, 0, 15);

            if (zeroBased == channel) return;

            if (isHolding) outputScheduler.EnqueueNoteOff(channel, note);

            channel = zeroBased;

            if (isHolding) outputScheduler.EnqueueNoteOn(channel, note, velocity);
        }

        // a newly selected output device gets the held note too
        public void ActionOnPlaybackReadyStateChanged(bool isReady)
        {
            if (isReady && isHolding) outputScheduler.EnqueueNoteOn(channel, note, velocity);
        }
    }
}
