using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Threading;
using Melanchall.DryWetMidi.Common;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Applications.Config;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Output
{
    // The single path for all MIDI sent to the output device.
    // Any thread can queue commands; only the clock thread (ClockEngine) sends them, spaced EventIntervalMS apart.
    // Frames are sent as a diff against what the device currently shows, and back-to-back frame commands are
    // collapsed so only the newest one is sent.
    public class MidiOutputScheduler : MonoBehaviour
    {
        // 4 emitter selects + 64 cells is the largest frame diff
        const int MaxBurstEvents = 68;

        enum CommandType
        {
            Frame,
            AddEmitter,
            RemoveEmitter,
            SelectEmitter,
            ResetDevice,

            // the device changed on its own (e.g. a placement made on the Tempera): update what we know it shows,
            // without sending anything
            DevicePlaced,
            DeviceRemoved,
            DeviceSelected,

            // the mute settings changed: send what the app wants shown again, without the muted colours
            Refresh,

            // notes (on the given channel) and Program Change (on the MIDI channel), sent as they are
            NoteOn,
            NoteOff,
            ProgramChange,

            // a Tempera parameter (CellIndex is the CC number, Value its value), on the MIDI channel
            ControlChange
        }

        // for notes, EmitterId is the channel, CellIndex the note and Value the velocity; for Program Change, Value is
        // the program
        readonly struct OutputCommand
        {
            public readonly CommandType Type;
            public readonly ulong[] Groups;
            public readonly byte EmitterId;
            public readonly byte CellIndex;
            public readonly byte Value;

            // for notes: the Out device it's for (OutputNumber), -1 for whichever is chosen
            public readonly int Output;

            public OutputCommand(CommandType type, ulong[] groups = null, byte emitterId = 0, byte cellIndex = 0, byte value = 0,
                                 int output = -1)
            {
                Type = type;
                Groups = groups;
                EmitterId = emitterId;
                CellIndex = cellIndex;
                Value = value;
                Output = output;
            }
        }

        const int NoteSlots = 16 * 128;

        int activateCC;
        int placeCC;
        int removeCC;
        byte clearEmittersValue;
        int emitterCount;
        int gridSize;
        long intervalTicks;

        // any IOutputDevice, so tests can capture what would be sent without a real MIDI port
        volatile IOutputDevice outputDevice;

        // clock and transport messages go to the Out device, a separate Clock to device, or nowhere
        volatile IOutputDevice clockOutputDevice;
        volatile int clockDestination;

        volatile byte midiChannel;
        volatile bool isMidiChannelSet;
        volatile EventWaitHandle wakeHandle;

        readonly ConcurrentQueue<OutputCommand> commands = new ConcurrentQueue<OutputCommand>();

        // what the device shows, copied for other threads whenever it changes, and the commands not yet worked into it
        volatile ulong[] publishedDeviceGroups;
        int unprocessedCommands;

        volatile bool areEditsHeld;

        // colours muted on the Playback page (bit n = colour n): they're kept off the device
        volatile int muteMask;

        // owned by the clock thread
        ulong[] deviceGroups;

        // what the app wants the device to show, muted colours included; the device gets this minus the muted ones
        ulong[] desiredGroups;
        ulong[] targetGroups;
        bool isDeviceChanged;
        int deviceActiveEmitter = -1;   // the emitter the device has selected, -1 when unknown
        MidiEvent[] burst;
        ControlChangeEvent[] controlChanges;
        int burstCount;
        int burstIndex;
        long nextSendTime;

        // realtime messages carry no data, so single instances are reused
        readonly TimingClockEvent timingClockEvent = new TimingClockEvent();
        readonly StartEvent startEvent = new StartEvent();
        readonly ContinueEvent continueEvent = new ContinueEvent();
        readonly StopEvent stopEvent = new StopEvent();

        // only the clock thread forwards Song Position, so one instance is enough
        readonly SongPositionPointerEvent songPositionEvent = new SongPositionPointerEvent();

        // a note or Program Change command is a burst of one message, so one instance of each is enough
        readonly NoteOnEvent noteOnEvent = new NoteOnEvent();
        readonly NoteOffEvent noteOffEvent = new NoteOffEvent();
        readonly ProgramChangeEvent programChangeEvent = new ProgramChangeEvent();

        // the last value queued for each of the Tempera's parameters (by CC), -1 while unknown. Written on any thread when
        // a CC is queued, so the sequencer and the Sound page can skip sending what the device already has; reset when
        // the output device changes
        readonly int[] queuedControls = NewUnknownControls();

        // how many Note Ons of each note (channel * 128 + note) haven't been ended yet. Hold, Keys from and the frames
        // can play the same note: a Note Off goes out only when the last of them ends it, so one never cuts another's.
        // Under deviceLock; released at quit and before the Out device closes
        readonly byte[] noteCounts = new byte[NoteSlots];

        // the output device is never used by the clock thread while the main thread releases notes on it and closes it
        readonly object deviceLock = new object();

        // goes up each time an Out device is chosen
        int outputNumber;

        // any thread: which Out device is chosen, to see that another has been since. The sequencer sends the notes its
        // frames hold again to a new one, which has none of them
        public int OutputNumber => Volatile.Read(ref outputNumber);

        // whether there's an Out to send to
        public bool HasOutput => outputDevice != null;

        // called after every message sent (used by the MIDI monitor): on the clock thread, or the main thread for the
        // Note Offs sent when the Out device closes
        public event Action<MidiMessageData> MessageSent;

        [SerializeField] UnityEvent<bool> onPlaybackReadyStateChanged;

        private void Awake()
        {
            activateCC = ConfigRegistry.Midi.ActivateCC;
            placeCC = ConfigRegistry.Midi.PlaceCC;
            removeCC = ConfigRegistry.Midi.RemoveCC;
            clearEmittersValue = ConfigRegistry.Midi.ClearEmittersValue;
            emitterCount = ConfigRegistry.Grid.EmitterCount;
            gridSize = ConfigRegistry.Grid.GridWidth * ConfigRegistry.Grid.GridHeight;
            intervalTicks = (long)(Stopwatch.Frequency * ConfigRegistry.Midi.EventIntervalMS);

            // the saved channel may already have been set by MidiSettingsManager, whose Awake can run first
            if (!isMidiChannelSet)
                midiChannel = (byte)(ConfigRegistry.Midi.DefaultMidiChannel - 1);

            deviceGroups = new ulong[emitterCount];
            desiredGroups = new ulong[emitterCount];
            targetGroups = new ulong[emitterCount];
            publishedDeviceGroups = new ulong[emitterCount];

            burst = new MidiEvent[MaxBurstEvents];
            controlChanges = new ControlChangeEvent[MaxBurstEvents];
            for (int i = 0; i < controlChanges.Length; i++)
            {
                controlChanges[i] = new ControlChangeEvent((SevenBitNumber)0, (SevenBitNumber)0);
            }
        }

        // the clock engine passes its wake signal so queued commands are sent without waiting for the next beat
        public void SetWakeHandle(EventWaitHandle handle)
        {
            wakeHandle = handle;
        }

        // any thread: the app's MIDI channel, 0–15
        public int MidiChannel => midiChannel;

        public void SetMidiChannel(int channel)
        {
            midiChannel = (byte)(channel - 1);
            isMidiChannelSet = true;
        }

        public void SetOutputDevice(IOutputDevice device)
        {
            lock (deviceLock)
            {
                outputDevice = device;

                // a new device holds no notes
                Array.Clear(noteCounts, 0, noteCounts.Length);
                Interlocked.Increment(ref outputNumber);
            }

            ForgetControls();
            Enqueue(new OutputCommand(CommandType.ResetDevice));

            onPlaybackReadyStateChanged?.Invoke(true);
        }

        public void SetClockDestination(ClockDestination destination, IOutputDevice separateDevice)
        {
            clockOutputDevice = destination == ClockDestination.Separate ? separateDevice : null;
            clockDestination = (int)destination;
        }

        public void ClearOutputDevice()
        {
            outputDevice = null;

            while (commands.TryDequeue(out _)) Interlocked.Decrement(ref unprocessedCommands);

            onPlaybackReadyStateChanged?.Invoke(false);
        }

        // the groups are copied, so callers can pass live arrays
        public void EnqueueFrame(ulong[] emitterGroups)
        {
            Enqueue(new OutputCommand(CommandType.Frame, (ulong[])emitterGroups.Clone()));
        }

        public void EnqueueAddEmitter(int emitterId, int cellIndex)
        {
            Enqueue(new OutputCommand(CommandType.AddEmitter, emitterId: (byte)emitterId, cellIndex: (byte)cellIndex));
        }

        public void EnqueueRemoveEmitter(int cellIndex)
        {
            Enqueue(new OutputCommand(CommandType.RemoveEmitter, cellIndex: (byte)cellIndex));
        }

        // keeps the record of what the device shows in step with changes made on the device itself,
        // so later frame diffs are right. Nothing is sent
        public void NoteDevicePlaced(int emitterId, int cellIndex)
        {
            Enqueue(new OutputCommand(CommandType.DevicePlaced, emitterId: (byte)emitterId, cellIndex: (byte)cellIndex));
        }

        public void NoteDeviceRemoved(int cellIndex)
        {
            Enqueue(new OutputCommand(CommandType.DeviceRemoved, cellIndex: (byte)cellIndex));
        }

        public void NoteDeviceSelected(int emitterId)
        {
            Enqueue(new OutputCommand(CommandType.DeviceSelected, emitterId: (byte)emitterId));
        }

        public void EnqueueSelectEmitter(int emitterId)
        {
            Enqueue(new OutputCommand(CommandType.SelectEmitter, emitterId: (byte)emitterId));
        }

        // removes every emitter from the device, as when a device is selected
        public void EnqueueClearAll()
        {
            Enqueue(new OutputCommand(CommandType.ResetDevice));
        }

        // channel 0–15, note and velocity 0–127. With an output (OutputNumber), the note is for that device only: it isn't
        // sent if another has been chosen by the time its turn comes
        public void EnqueueNoteOn(int channel, int note, int velocity, int output = -1)
        {
            Enqueue(new OutputCommand(CommandType.NoteOn, emitterId: (byte)channel, cellIndex: (byte)note, value: (byte)velocity,
                output: output));
        }

        public void EnqueueNoteOff(int channel, int note, int output = -1)
        {
            Enqueue(new OutputCommand(CommandType.NoteOff, emitterId: (byte)channel, cellIndex: (byte)note, output: output));
        }

        // program 0–127, on the MIDI channel (on the Tempera: loads a canvas)
        public void EnqueueProgramChange(int program)
        {
            Enqueue(new OutputCommand(CommandType.ProgramChange, value: (byte)program));
        }

        // a CC 0–119 with a value 0–127 on the MIDI channel (the Tempera's parameters)
        public void EnqueueControlChange(int controlNumber, int value)
        {
            int number = controlNumber & 127;
            int clamped = Math.Clamp(value, 0, 127);

            Volatile.Write(ref queuedControls[number], clamped);
            Enqueue(new OutputCommand(CommandType.ControlChange, cellIndex: (byte)number, value: (byte)clamped));
        }

        // any thread: sends it only if it isn't the last value queued for that CC; true if sent
        public bool EnqueueControlChangeIfChanged(int controlNumber, int value)
        {
            if (Volatile.Read(ref queuedControls[controlNumber & 127]) == Math.Clamp(value, 0, 127)) return false;

            EnqueueControlChange(controlNumber, value);
            return true;
        }

        // the device's parameters are unknown again (another device, or the Tempera may have been switched off)
        public void ForgetControls()
        {
            for (int i = 0; i < queuedControls.Length; i++) Volatile.Write(ref queuedControls[i], -1);
        }

        private static int[] NewUnknownControls()
        {
            var controls = new int[128];
            for (int i = 0; i < controls.Length; i++) controls[i] = -1;
            return controls;
        }

        // a muted colour is taken off the device and kept off; unmuting sends it back. Frames are untouched
        public void SetMuted(int emitterId, bool isMuted)
        {
            if (emitterId < 0 || emitterId >= 32) return;

            int bit = 1 << emitterId;
            int current, updated;

            do
            {
                current = muteMask;
                updated = isMuted ? current | bit : current & ~bit;
            }
            while (Interlocked.CompareExchange(ref muteMask, updated, current) != current);

            if (updated != current) Enqueue(new OutputCommand(CommandType.Refresh));
        }

        public bool IsMuted(int emitterId) => (muteMask & (1 << emitterId)) != 0;

        // main thread, only once the clock thread has stopped (ClockEngine.OnDisable): sends a Note Off for every note
        // still on, so nothing keeps sounding on the device after the app quits
        public void ReleaseNotesNow()
        {
            lock (deviceLock)
            {
                IOutputDevice device = outputDevice;
                if (device != null) SendNoteOffs(device);

                Array.Clear(noteCounts, 0, noteCounts.Length);
            }
        }

        // main thread, just before the Out device is closed (changed or unplugged): a Note Off for every note still on,
        // so nothing keeps sounding on it. The clock thread stops using it here, before it's disposed; Hold sends its
        // note again to the next device
        public void ReleaseNotes(IOutputDevice device)
        {
            if (device == null) return;

            lock (deviceLock)
            {
                if (outputDevice == device) outputDevice = null;

                SendNoteOffs(device);
                Array.Clear(noteCounts, 0, noteCounts.Length);
            }
        }

        // under deviceLock. A note Off of its own, as the clock thread's may be in a burst being sent
        readonly NoteOffEvent releaseEvent = new NoteOffEvent();

        private void SendNoteOffs(IOutputDevice device)
        {
            for (int slot = 0; slot < NoteSlots; slot++)
            {
                if (noteCounts[slot] == 0) continue;

                releaseEvent.Channel = (FourBitNumber)(slot >> 7);
                releaseEvent.NoteNumber = (SevenBitNumber)(slot & 127);
                releaseEvent.Velocity = (SevenBitNumber)0;

                try
                {
                    device.SendEvent(releaseEvent);
                    MessageSent?.Invoke(MidiMessageData.FromEvent(releaseEvent, Stopwatch.GetTimestamp()));
                }
                catch (Exception)
                {
                    // unplugged: nothing can reach it
                    return;
                }
            }
        }

        // any thread, for tests: how many unended Note Ons the note has
        public int NoteCount(int channel, int note)
        {
            lock (deviceLock)
            {
                return noteCounts[(channel & 15) * 128 + (note & 127)];
            }
        }

        // any thread: a copy of what the device is known to show (what's been sent, and changes made on the Tempera).
        // Commands still queued aren't included
        public ulong[] GetDeviceGroups()
        {
            return (ulong[])publishedDeviceGroups.Clone();
        }

        // any thread: the same without copying it, so never modify it (it's replaced whenever it changes). False while
        // commands are still queued, as they may change it
        public bool TryGetSettledGroups(out ulong[] groups)
        {
            bool isSettled = Volatile.Read(ref unprocessedCommands) == 0;

            groups = isSettled ? publishedDeviceGroups : null;
            return isSettled;
        }

        // on while a recording that starts from a cleared device is armed: edits made in the app (drawing, another frame,
        // a transform's result) aren't sent, so it stays clear. Playback isn't an edit. Any thread
        public bool AreEditsHeld
        {
            get => areEditsHeld;
            set => areEditsHeld = value;
        }

        private void Enqueue(OutputCommand command)
        {
            Interlocked.Increment(ref unprocessedCommands);
            commands.Enqueue(command);
            wakeHandle?.Set();
        }

        // --- clock thread only below ---

        public bool HasWork => burstIndex < burstCount || !commands.IsEmpty;

        public long NextSendTime => nextSendTime;

        // sends the next due message; returns false if nothing was sent
        public bool TrySendNext(long now)
        {
            if (burstIndex >= burstCount && !BuildNextBurst()) return false;

            if (now < nextSendTime) return false;

            MidiEvent midiEvent = burst[burstIndex++];

            if (Send(midiEvent))
            {
                MessageSent?.Invoke(MidiMessageData.FromEvent(midiEvent, Stopwatch.GetTimestamp()));
            }

            nextSendTime = now + intervalTicks;

            return true;
        }

        // sends a clock or transport message straight away, ahead of any queued CCs.
        // only TimingClock, Start, Continue and Stop are supported
        public void SendRealtime(MidiMessageKind kind)
        {
            MidiEvent realtimeEvent = kind switch
            {
                MidiMessageKind.TimingClock => timingClockEvent,
                MidiMessageKind.Start => startEvent,
                MidiMessageKind.Continue => continueEvent,
                MidiMessageKind.Stop => stopEvent,
                _ => null
            };

            if (realtimeEvent == null) return;

            bool isSent = clockDestination switch
            {
                (int)ClockDestination.SameAsOut => Send(realtimeEvent),
                (int)ClockDestination.Separate => SendToClockOutput(realtimeEvent),
                _ => false
            };

            if (isSent)
            {
                MessageSent?.Invoke(new MidiMessageData(Stopwatch.GetTimestamp(), kind));
            }
        }

        // sends a Song Position (in sixteenths) to the clock destination straight away. Clock thread only
        public void SendSongPosition(int sixteenths)
        {
            songPositionEvent.PointerValue = (ushort)Math.Clamp(sixteenths, 0, 16383);

            bool isSent = clockDestination switch
            {
                (int)ClockDestination.SameAsOut => Send(songPositionEvent),
                (int)ClockDestination.Separate => SendToClockOutput(songPositionEvent),
                _ => false
            };

            if (isSent)
            {
                MessageSent?.Invoke(new MidiMessageData(Stopwatch.GetTimestamp(), MidiMessageKind.SongPosition,
                    data1: songPositionEvent.PointerValue));
            }
        }

        private bool Send(MidiEvent midiEvent)
        {
            lock (deviceLock)
            {
                IOutputDevice device = outputDevice;

                if (device == null) return false;

                try
                {
                    device.SendEvent(midiEvent);
                    return true;
                }
                catch (ObjectDisposedException)
                {
                    // only drop the device we failed on, not one selected in the meantime
                    Interlocked.CompareExchange(ref outputDevice, null, device);
                }
                catch (MidiDeviceException)
                {
                    Interlocked.CompareExchange(ref outputDevice, null, device);
                }

                return false;
            }
        }

        private bool SendToClockOutput(MidiEvent midiEvent)
        {
            IOutputDevice device = clockOutputDevice;

            if (device == null) return false;

            try
            {
                device.SendEvent(midiEvent);
                return true;
            }
            catch (ObjectDisposedException)
            {
                Interlocked.CompareExchange(ref clockOutputDevice, null, device);
            }
            catch (MidiDeviceException)
            {
                Interlocked.CompareExchange(ref clockOutputDevice, null, device);
            }

            return false;
        }

        private bool BuildNextBurst()
        {
            burstCount = 0;
            burstIndex = 0;

            isDeviceChanged = false;
            int processed = 0;

            while (burstCount == 0 && commands.TryDequeue(out OutputCommand command))
            {
                processed++;

                // emitter commands (other than selects) change what the device shows
                isDeviceChanged |= command.Type < CommandType.NoteOn &&
                                   command.Type != CommandType.SelectEmitter && command.Type != CommandType.DeviceSelected;

                switch (command.Type)
                {
                    case CommandType.Frame:
                        // a newer frame is already waiting, so skip straight to it
                        if (commands.TryPeek(out OutputCommand next) && next.Type == CommandType.Frame) continue;
                        BuildFrameDiff(command.Groups);
                        break;

                    case CommandType.AddEmitter:
                        BuildAddEmitter(command.EmitterId, command.CellIndex);
                        break;

                    case CommandType.RemoveEmitter:
                        BuildRemoveEmitter(command.CellIndex);
                        break;

                    case CommandType.SelectEmitter:
                        // already selected on the device (e.g. it was just picked on the Tempera)
                        if (command.EmitterId == deviceActiveEmitter) continue;
                        AddToBurst(activateCC, command.EmitterId);
                        break;

                    case CommandType.DevicePlaced:
                        SetDeviceCell(command.EmitterId, command.CellIndex);
                        SetCell(desiredGroups, command.EmitterId, command.CellIndex);
                        break;

                    case CommandType.DeviceRemoved:
                        SetDeviceCell(-1, command.CellIndex);
                        SetCell(desiredGroups, -1, command.CellIndex);
                        break;

                    case CommandType.Refresh:
                        BuildFrameDiff((ulong[])desiredGroups.Clone());
                        break;

                    case CommandType.DeviceSelected:
                        deviceActiveEmitter = command.EmitterId;
                        break;

                    case CommandType.ResetDevice:
                        BuildResetDevice();
                        break;

                    case CommandType.NoteOn:
                    case CommandType.NoteOff:
                        // for a device that has been replaced since
                        if (command.Output >= 0 && command.Output != OutputNumber) continue;
                        BuildNote(command.Type == CommandType.NoteOn, command.EmitterId, command.CellIndex, command.Value);
                        break;

                    case CommandType.ProgramChange:
                        programChangeEvent.Channel = (FourBitNumber)midiChannel;
                        programChangeEvent.ProgramNumber = (SevenBitNumber)Math.Min(command.Value, (byte)127);
                        burst[burstCount++] = programChangeEvent;
                        break;

                    case CommandType.ControlChange:
                        AddToBurst(command.CellIndex, command.Value);
                        break;
                }
            }

            if (isDeviceChanged)
                publishedDeviceGroups = (ulong[])deviceGroups.Clone();

            if (processed > 0) Interlocked.Add(ref unprocessedCommands, -processed);

            return burstCount > 0;
        }

        private void BuildFrameDiff(ulong[] wantedGroups)
        {
            Array.Copy(wantedGroups, desiredGroups, emitterCount);

            // muted colours are left off
            int muted = muteMask;
            for (int emitterId = 0; emitterId < emitterCount; emitterId++)
                targetGroups[emitterId] = (muted & (1 << emitterId)) != 0 ? 0UL : wantedGroups[emitterId];

            ulong[] emitterGroups = targetGroups;

            // a cell taken over by another emitter is simply placed; removing it first is unnecessary
            ulong allAdds = 0;
            for (int emitterId = 0; emitterId < emitterCount; emitterId++)
                allAdds |= emitterGroups[emitterId] & ~deviceGroups[emitterId];

            for (byte emitterId = 0; emitterId < emitterCount; emitterId++)
            {
                ulong current = emitterGroups[emitterId];
                ulong previous = deviceGroups[emitterId];

                ulong toRemove = (previous & ~current) & ~allAdds;
                ulong toAdd = current & ~previous;

                if (toRemove == 0 && toAdd == 0) continue;

                AddToBurst(activateCC, emitterId);

                for (byte pos = 0; pos < gridSize; pos++)
                {
                    if ((toRemove & (1UL << pos)) != 0)
                        AddToBurst(removeCC, pos);
                    else if ((toAdd & (1UL << pos)) != 0)
                        AddToBurst(placeCC, pos);
                }
            }

            Array.Copy(emitterGroups, deviceGroups, emitterCount);
        }

        private void BuildAddEmitter(byte emitterId, byte cellIndex)
        {
            ulong bit = 1UL << cellIndex;

            SetCell(desiredGroups, emitterId, cellIndex);

            // a muted colour isn't placed, but it still takes the cell from whatever the device showed there
            if ((muteMask & (1 << emitterId)) != 0)
            {
                if (IsCellShown(cellIndex)) RemoveFromDevice(cellIndex);
                return;
            }

            for (int i = 0; i < emitterCount; i++)
                deviceGroups[i] &= ~bit;

            deviceGroups[emitterId] |= bit;

            AddToBurst(activateCC, emitterId);
            AddToBurst(placeCC, cellIndex);
        }

        private void BuildRemoveEmitter(byte cellIndex)
        {
            SetCell(desiredGroups, -1, cellIndex);
            RemoveFromDevice(cellIndex);
        }

        private void RemoveFromDevice(byte cellIndex)
        {
            ulong bit = 1UL << cellIndex;

            for (int i = 0; i < emitterCount; i++)
                deviceGroups[i] &= ~bit;

            AddToBurst(removeCC, cellIndex);
        }

        private bool IsCellShown(byte cellIndex)
        {
            ulong bit = 1UL << cellIndex;

            for (int i = 0; i < emitterCount; i++)
                if ((deviceGroups[i] & bit) != 0) return true;

            return false;
        }

        // emitterId -1 clears the cell
        private void SetCell(ulong[] groups, int emitterId, byte cellIndex)
        {
            ulong bit = 1UL << cellIndex;

            for (int i = 0; i < emitterCount; i++)
                groups[i] &= ~bit;

            if (emitterId >= 0 && emitterId < emitterCount)
                groups[emitterId] |= bit;
        }

        // CC 12 = 64 clears every placed emitter whatever colour is selected (Tempera manual), so it's sent once.
        // Saved files still write it per colour, so the file format doesn't change.
        private void BuildResetDevice()
        {
            Array.Clear(deviceGroups, 0, deviceGroups.Length);
            Array.Clear(desiredGroups, 0, desiredGroups.Length);

            // a device just chosen (or plugged back in) may have any colour selected, so the next select is sent
            deviceActiveEmitter = -1;

            AddToBurst(removeCC, clearEmittersValue);
        }

        // emitterId -1 clears the cell
        private void SetDeviceCell(int emitterId, byte cellIndex)
        {
            ulong bit = 1UL << cellIndex;

            for (int i = 0; i < emitterCount; i++)
                deviceGroups[i] &= ~bit;

            if (emitterId >= 0)
                deviceGroups[emitterId] |= bit;
        }

        private void BuildNote(bool isOn, byte channel, byte note, byte velocity)
        {
            int slot = (channel & 15) * 128 + (note & 127);

            if (isOn && velocity > 0)
            {
                noteOnEvent.Channel = (FourBitNumber)(channel & 15);
                noteOnEvent.NoteNumber = (SevenBitNumber)(note & 127);
                noteOnEvent.Velocity = (SevenBitNumber)Math.Min(velocity, (byte)127);
                burst[burstCount++] = noteOnEvent;

                lock (deviceLock)
                {
                    if (noteCounts[slot] < byte.MaxValue) noteCounts[slot]++;
                }
            }
            else
            {
                lock (deviceLock)
                {
                    // another player still holds the note (Hold, Keys from or a frame): it keeps sounding
                    if (noteCounts[slot] > 1)
                    {
                        noteCounts[slot]--;
                        return;
                    }

                    noteCounts[slot] = 0;
                }

                noteOffEvent.Channel = (FourBitNumber)(channel & 15);
                noteOffEvent.NoteNumber = (SevenBitNumber)(note & 127);
                noteOffEvent.Velocity = (SevenBitNumber)0;
                burst[burstCount++] = noteOffEvent;
            }
        }

        private void AddToBurst(int cc, byte value)
        {
            if (cc == activateCC) deviceActiveEmitter = value;

            ControlChangeEvent controlChange = controlChanges[burstCount];
            controlChange.ControlNumber = (SevenBitNumber)cc;
            controlChange.ControlValue = (SevenBitNumber)value;
            controlChange.Channel = (FourBitNumber)midiChannel;
            burst[burstCount++] = controlChange;
        }
    }
}
