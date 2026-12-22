using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Logs;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Devices;
using TemperaMental.Midi.Output;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Input
{
    // Keys from (Record › Voice): a keyboard or sequencer played through the app. Its notes go straight on to the
    // Tempera on the app's MIDI channel (as Hold's do), from the driver's thread so nothing waits for a Unity frame,
    // and are passed to the recorder from Update, with the moment each arrived, like the notes played on the Tempera.
    // The DeviceManager opens and disposes the device; this class only listens to it.
    public class KeysThruManager : MonoBehaviour
    {
        [SerializeField] DeviceManager deviceManager;
        [SerializeField] MidiOutputScheduler outputScheduler;

        // each note as it was sent to the Tempera (on the app's MIDI channel)
        [SerializeField] UnityEvent<TemperaNoteEvent> onPlayedNote = new UnityEvent<TemperaNoteEvent>();

        // every message from the device as it came, for the MIDI log (driver thread). Not raised while Clock from is the
        // same port: its router passes them on already
        public event Action<MidiMessageData> MessageReceived;

        InputDevice device;
        string deviceName;

        // driver thread: the channel each note was turned on with (-1 when off), so its Note Off goes to the same one
        readonly int[] sentChannels = new int[128];

        readonly ConcurrentQueue<TemperaNoteEvent> mainThreadQueue = new ConcurrentQueue<TemperaNoteEvent>();
        readonly ConcurrentQueue<Exception> errors = new ConcurrentQueue<Exception>();

        // main thread: the notes held now, lowest first
        readonly SortedSet<int> heldNotes = new SortedSet<int>();

        public string DeviceName => device != null ? deviceName : null;

        public IReadOnlyCollection<int> HeldNotes => heldNotes;

        private void Awake()
        {
            for (int i = 0; i < sentChannels.Length; i++) sentChannels[i] = -1;
        }

        private void OnEnable()
        {
            deviceManager.KeysInputChanged += SetDevice;
        }

        private void OnDisable()
        {
            deviceManager.KeysInputChanged -= SetDevice;
            SetDevice(null, null);
        }

        // null for none
        public void SetDevice(InputDevice newDevice, string newName)
        {
            if (newDevice == device) return;

            if (device != null)
            {
                try
                {
                    // only unsubscribes: the DeviceManager stops listening when it closes the device, which Clock from
                    // may share
                    device.EventReceived -= OnEventReceived;
                }
                catch (Exception ex)
                {
                    // expected when the device has been unplugged
                    UnityEngine.Debug.Log($"Keys from stopped with: {ex.Message}");
                }

                device = null;
                deviceName = null;
                ReleaseAll();
            }

            if (newDevice == null) return;

            try
            {
                newDevice.SilentNoteOnPolicy = SilentNoteOnPolicy.NoteOff;
                newDevice.EventReceived += OnEventReceived;
                if (!newDevice.IsListeningForEvents) newDevice.StartEventsListening();

                device = newDevice;
                deviceName = newName;
                LogMan.Log($"Keys from '{newName}': its notes go on to the Tempera");
            }
            catch (Exception ex)
            {
                newDevice.EventReceived -= OnEventReceived;
                LogMan.LogError($"Failed to listen to {newName} for Keys from: {ex.Message}");
            }
        }

        // driver thread
        private void OnEventReceived(object sender, MidiEventReceivedEventArgs eventArgs)
        {
            try
            {
                MidiMessageData message = MidiMessageData.FromEvent(eventArgs.Event, Stopwatch.GetTimestamp());

                if (!deviceManager.IsKeysInputShared) MessageReceived?.Invoke(message);

                if (message.Kind != MidiMessageKind.NoteOn && message.Kind != MidiMessageKind.NoteOff) return;

                int note = message.Data1 & 127;
                bool isOn = message.Kind == MidiMessageKind.NoteOn && message.Data2 > 0;

                Play(isOn, note, message.Data2, message.Timestamp);
            }
            catch (Exception ex)
            {
                errors.Enqueue(ex);
            }
        }

        // any thread, for tests too: sends the note on and queues it for the recorder
        public void Play(bool isOn, int note, int velocity, long timestamp)
        {
            int channel;

            lock (sentChannels)
            {
                if (isOn)
                {
                    // a note already on (a repeat) is turned off first, so the Tempera never holds two, and the take
                    // gets the same Note Off
                    if (sentChannels[note] >= 0)
                    {
                        outputScheduler.EnqueueNoteOff(sentChannels[note], note);
                        mainThreadQueue.Enqueue(new TemperaNoteEvent(false, sentChannels[note], note, 0, timestamp));
                    }

                    channel = outputScheduler.MidiChannel;
                    sentChannels[note] = channel;
                    outputScheduler.EnqueueNoteOn(channel, note, Mathf.Clamp(velocity, 1, 127));
                }
                else
                {
                    channel = sentChannels[note];
                    if (channel < 0) return;

                    sentChannels[note] = -1;
                    outputScheduler.EnqueueNoteOff(channel, note);
                }
            }

            mainThreadQueue.Enqueue(new TemperaNoteEvent(isOn, channel, note, isOn ? Mathf.Clamp(velocity, 1, 127) : 0, timestamp));
        }

        // a closed or unplugged device leaves nothing sounding
        private void ReleaseAll()
        {
            long now = Stopwatch.GetTimestamp();

            for (int note = 0; note < 128; note++)
            {
                if (sentChannels[note] >= 0) Play(false, note, 0, now);
            }
        }

        private void Update()
        {
            while (errors.TryDequeue(out Exception ex))
            {
                LogMan.LogError($"Keys from error: {ex.Message}");
            }

            while (mainThreadQueue.TryDequeue(out TemperaNoteEvent noteEvent))
            {
                if (noteEvent.IsOn) heldNotes.Add(noteEvent.Note);
                else heldNotes.Remove(noteEvent.Note);

                onPlayedNote?.Invoke(noteEvent);
            }
        }
    }
}
