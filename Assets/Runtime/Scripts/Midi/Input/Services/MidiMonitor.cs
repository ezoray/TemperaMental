using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Output;
using TemperaMental.Utils;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace TemperaMental.Midi.Input
{
    // Logs every MIDI message received (IN) and sent (OUT) with timings, mainly for testing how devices such as the
    // Tempera behave. Written to Application.persistentDataPath/midi-monitor.log (the previous run is kept as
    // midi-monitor.prev.log) and to the Unity console, in columns, and incoming messages briefly to the status line, in
    // plain words.
    // Clock pulses are summarised (tempo and timing spread) instead of being logged one by one.
    public class MidiMonitor : MonoBehaviour
    {
        [SerializeField] MidiInputRouter inputRouter;
        [SerializeField] MidiInputRouter clockInputRouter;
        [SerializeField] MidiOutputScheduler outputScheduler;
        [SerializeField] ClockEngine clockEngine;

        // Keys from's device
        KeysThruManager keysThru;

        // knows the Tempera's Control channel
        TemperaControlDecoder decoder;

        // IN: the In device, CLK: a separate Clock from device, KEY: the Keys from device (CLK when it's Clock from's
        // too, so each message is logged once), OUT: everything the app sends
        enum Source { In, ClockIn, Keys, Out }

        readonly struct Entry
        {
            public readonly Source Source;
            public readonly MidiMessageData Message;

            public Entry(Source source, MidiMessageData message)
            {
                Source = source;
                Message = message;
            }

            public bool IsInput => Source != Source.Out;
        }

        // a source's column in the log file
        private static string DirectionOf(Source source) => source switch
        {
            Source.In => "IN ",
            Source.ClockIn => "CLK",
            Source.Keys => "KEY",
            _ => "OUT"
        };

        // on the message line, a source goes by the menu its port was chosen in
        private void ShowOnLine(Source source, string text)
        {
            string menu = source switch
            {
                Source.In => "In",
                Source.ClockIn => "Clock from",
                _ => "Keys from"
            };

            lastStatusMessage = $"{menu}: {text}";
        }

        class ClockStats
        {
            public bool IsRunning;
            public long LastPulse;
            public long PulseCount;

            public int WindowCount;
            public double WindowSum;
            public double WindowSumSquares;
            public double WindowMin;
            public double WindowMax;

            public void ResetWindow()
            {
                WindowCount = 0;
                WindowSum = 0;
                WindowSumSquares = 0;
                WindowMin = double.MaxValue;
                WindowMax = double.MinValue;
            }
        }

        static readonly string[] EmitterNames = { "Blue", "Red", "Yellow", "Green" };

        readonly ConcurrentQueue<Entry> entries = new ConcurrentQueue<Entry>();
        readonly List<Entry> batch = new List<Entry>();
        readonly StringBuilder lines = new StringBuilder();
        readonly ClockStats inClock = new ClockStats();
        readonly ClockStats clockInClock = new ClockStats();
        readonly ClockStats keysClock = new ClockStats();
        readonly ClockStats outClock = new ClockStats();

        StreamWriter writer;
        string logPath;

        double timestampToMs;
        long sessionStart;
        long lastLineTime;

        int pulsesPerBeat;
        int reportPulses;
        long clockTimeoutTicks;
        int selectFirstNote;
        int armFirstNote;
        int activateCC;
        int placeCC;
        int removeCC;
        int clearEmittersValue;
        int gridHeight;

        bool toConsole;
        bool toStatusLine;
        bool isActiveSensingReported;

        string lastStatusMessage;

        private void Awake()
        {
            timestampToMs = 1000.0 / Stopwatch.Frequency;

            pulsesPerBeat = ConfigRegistry.Midi.PulsesPerBeat;
            reportPulses = ConfigRegistry.Midi.MonitorClockReportBeats * pulsesPerBeat;
            clockTimeoutTicks = (long)(ConfigRegistry.Midi.MonitorClockTimeout * Stopwatch.Frequency);
            selectFirstNote = ConfigRegistry.Midi.ControlSelectFirstNote;
            armFirstNote = ConfigRegistry.Midi.ControlArmFirstNote;
            activateCC = ConfigRegistry.Midi.ActivateCC;
            placeCC = ConfigRegistry.Midi.PlaceCC;
            removeCC = ConfigRegistry.Midi.RemoveCC;
            clearEmittersValue = ConfigRegistry.Midi.ClearEmittersValue;
            gridHeight = ConfigRegistry.Grid.GridHeight;

            toConsole = ConfigRegistry.Midi.MonitorToConsole;
            toStatusLine = ConfigRegistry.Midi.MonitorToStatusLine;

            keysThru = FindAnyObjectByType<KeysThruManager>();
            decoder = FindAnyObjectByType<TemperaControlDecoder>();

            if (!ConfigRegistry.Midi.MonitorEnabled)
            {
                enabled = false;
            }
        }

        private void OnEnable()
        {
            if (!ConfigRegistry.Midi.MonitorEnabled) return;

            OpenLog();

            inputRouter.MessageReceived += OnMessageReceived;
            clockInputRouter.MessageReceived += OnClockInputReceived;
            if (keysThru != null) keysThru.MessageReceived += OnKeysReceived;
            outputScheduler.MessageSent += OnMessageSent;
        }

        private void OpenLog()
        {
            try
            {
                logPath = Path.Combine(Application.persistentDataPath, ConfigRegistry.Midi.MonitorFileName);
                string previousPath = Path.ChangeExtension(logPath, ".prev.log");

                if (File.Exists(logPath))
                {
                    File.Copy(logPath, previousPath, true);
                }

                // no byte order mark: it would show as a stray character before the first line in some readers
                writer = new StreamWriter(logPath, false, new UTF8Encoding(false)) { AutoFlush = true };
                writer.WriteLine($"TemperaMental MIDI monitor, started {DateTime.Now:yyyy-MM-dd HH:mm:ss}");
                writer.WriteLine("    time s       +ms  dir   message");
            }
            catch (Exception ex)
            {
                writer = null;
                LogMan.LogWarning($"MIDI monitor can't write its log file: {ex.Message}");
            }

            sessionStart = Stopwatch.GetTimestamp();
            lastLineTime = sessionStart;
        }

        // driver thread
        private void OnMessageReceived(MidiMessageData message)
        {
            entries.Enqueue(new Entry(Source.In, message));
        }

        // driver thread
        private void OnClockInputReceived(MidiMessageData message)
        {
            entries.Enqueue(new Entry(Source.ClockIn, message));
        }

        // driver thread
        private void OnKeysReceived(MidiMessageData message)
        {
            entries.Enqueue(new Entry(Source.Keys, message));
        }

        // clock thread
        private void OnMessageSent(MidiMessageData message)
        {
            entries.Enqueue(new Entry(Source.Out, message));
        }

        private void Update()
        {
            batch.Clear();

            while (entries.TryDequeue(out Entry entry))
            {
                batch.Add(entry);
            }

            // input and output arrive from different threads, so put them back in time order
            batch.Sort((a, b) => a.Message.Timestamp.CompareTo(b.Message.Timestamp));

            foreach (Entry entry in batch)
            {
                Process(entry);
            }

            long now = Stopwatch.GetTimestamp();
            CheckClockTimeout(Source.In, now);
            CheckClockTimeout(Source.ClockIn, now);
            CheckClockTimeout(Source.Keys, now);
            CheckClockTimeout(Source.Out, now);

            Flush();
        }

        private void Process(Entry entry)
        {
            MidiMessageData message = entry.Message;
            string direction = DirectionOf(entry.Source);

            switch (message.Kind)
            {
                case MidiMessageKind.TimingClock:
                    OnPulse(entry.Source, message.Timestamp);
                    return;

                case MidiMessageKind.ActiveSensing:
                    if (!isActiveSensingReported)
                    {
                        isActiveSensingReported = true;
                        AddLine(message.Timestamp, direction, "Active sensing (further ones not logged)");
                    }
                    return;
            }

            AddLine(message.Timestamp, direction, Describe(message, entry.Source));

            if (entry.IsInput)
            {
                string text = DescribeForLine(message, entry.Source);
                if (text != null) ShowOnLine(entry.Source, text);
            }
        }

        private ClockStats StatsOf(Source source) => source switch
        {
            Source.In => inClock,
            Source.ClockIn => clockInClock,
            Source.Keys => keysClock,
            _ => outClock
        };

        // in Receive the app says itself when the clock it follows is found or lost, so this doesn't cover that
        private bool IsClockShown => clockEngine == null || clockEngine.Mode != ClockMode.Receive;

        private void OnPulse(Source source, long timestamp)
        {
            ClockStats stats = StatsOf(source);

            if (!stats.IsRunning)
            {
                stats.IsRunning = true;
                stats.PulseCount = 0;
                stats.ResetWindow();

                AddLine(timestamp, DirectionOf(source), "Clock started");

                if (source != Source.Out && IsClockShown) ShowOnLine(source, "MIDI clock started");
            }
            else
            {
                double interval = (timestamp - stats.LastPulse) * timestampToMs;

                stats.WindowCount++;
                stats.WindowSum += interval;
                stats.WindowSumSquares += interval * interval;
                stats.WindowMin = Math.Min(stats.WindowMin, interval);
                stats.WindowMax = Math.Max(stats.WindowMax, interval);
            }

            stats.LastPulse = timestamp;
            stats.PulseCount++;

            if (stats.WindowCount >= reportPulses)
            {
                ReportClock(source, timestamp);
            }
        }

        private void ReportClock(Source source, long timestamp)
        {
            ClockStats stats = StatsOf(source);

            if (stats.WindowCount == 0) return;

            double mean = stats.WindowSum / stats.WindowCount;
            double variance = Math.Max(0, stats.WindowSumSquares / stats.WindowCount - mean * mean);
            double bpm = 60000.0 / (mean * pulsesPerBeat);

            string report = string.Format(
                "Clock {0:F2} BPM, pulse {1:F3} ms ±{2:F3} (min {3:F3}, max {4:F3}) over {5} pulses",
                bpm, mean, Math.Sqrt(variance), stats.WindowMin, stats.WindowMax, stats.WindowCount);

            // for the app's own clock, also say how punctual the clock thread was
            if (source == Source.Out && clockEngine != null)
            {
                ClockTimingStats timing = clockEngine.TakeTimingStats();
                report += $"; clock thread {timing.LateSteps} of {timing.Steps} steps over 1 ms late (worst {timing.MaxLatenessMs:F2} ms)";
            }

            AddLine(timestamp, DirectionOf(source), report);

            stats.ResetWindow();
        }

        private void CheckClockTimeout(Source source, long now)
        {
            ClockStats stats = StatsOf(source);

            if (!stats.IsRunning || now - stats.LastPulse < clockTimeoutTicks) return;

            ReportClock(source, stats.LastPulse);

            stats.IsRunning = false;
            AddLine(stats.LastPulse, DirectionOf(source),
                $"Clock stopped after {stats.PulseCount} pulses ({stats.PulseCount / (double)pulsesPerBeat:F1} beats)");

            if (source != Source.Out && IsClockShown) ShowOnLine(source, "MIDI clock stopped");
        }

        // for the log file
        private string Describe(MidiMessageData message, Source source)
        {
            string OnTempera(bool isNoteOn) => DescribeControlNote(MeaningOf(message, source, out int target), target, isNoteOn);

            string channel = message.IsChannelMessage ? $"ch{message.Channel + 1,-2} " : "";

            switch (message.Kind)
            {
                case MidiMessageKind.NoteOn:
                    return $"{channel}Note On  {message.Data1,3} v{message.Data2,-3}  {OnTempera(true)}";

                case MidiMessageKind.NoteOff:
                    return $"{channel}Note Off {message.Data1,3}        {OnTempera(false)}";

                case MidiMessageKind.ControlChange:
                    return $"{channel}CC {message.Data1,3} = {message.Data2,-3}   {DescribeEmitterCC(message.Data1, message.Data2)}";

                case MidiMessageKind.ProgramChange:
                    return $"{channel}Program change {message.Data1}";

                case MidiMessageKind.PitchBend:
                    return $"{channel}Pitch bend {message.Data1}";

                case MidiMessageKind.ChannelPressure:
                    return $"{channel}Channel pressure {message.Data1}";

                case MidiMessageKind.PolyPressure:
                    return $"{channel}Poly pressure note {message.Data1} = {message.Data2}";

                case MidiMessageKind.SongPosition:
                    return $"Song position {message.Data1} (beat {message.Data1 / 4.0:F2})";

                case MidiMessageKind.SysEx:
                    return $"SysEx ({message.Data1} bytes)";

                default:
                    return message.Kind.ToString();
            }
        }

        // what a note does on the Tempera
        enum Meaning { None, Select, Arm, Place }

        // only a note on its Control channel means anything but itself, and a keyboard's never does. The target is the
        // colour (0–3), the track (1–8) or the cell
        private Meaning MeaningOf(MidiMessageData message, Source source, out int target)
        {
            int note = message.Data1;
            target = 0;

            if (source == Source.Keys || decoder == null || !decoder.IsControlChannel(message.Channel)) return Meaning.None;

            if (note >= selectFirstNote && note < selectFirstNote + EmitterNames.Length)
            {
                target = note - selectFirstNote;
                return Meaning.Select;
            }

            if (note >= armFirstNote && note < armFirstNote + 8)
            {
                target = note - armFirstNote + 1;
                return Meaning.Arm;
            }

            return EmitterUtils.TryControlNoteToIndex(note, out target) ? Meaning.Place : Meaning.None;
        }

        // only the Note On of a select or an arm says anything
        private string DescribeControlNote(Meaning meaning, int target, bool isNoteOn) => meaning switch
        {
            Meaning.Select => isNoteOn ? $"Tempera: select {EmitterNames[target]}" : "",
            Meaning.Arm => isNoteOn ? $"Tempera: arm track {target}" : "",
            Meaning.Place => $"Tempera: {(isNoteOn ? "place" : "remove")} {DescribeCell(target)}",
            _ => ""
        };

        // an incoming message in plain words, for the message line; null where it has nothing to say
        private string DescribeForLine(MidiMessageData message, Source source)
        {
            bool isNoteOn = message.Kind == MidiMessageKind.NoteOn;
            bool isNote = isNoteOn || message.Kind == MidiMessageKind.NoteOff;

            if (isNote)
            {
                switch (MeaningOf(message, source, out int target))
                {
                    case Meaning.Select:
                        return isNoteOn ? $"Tempera selected {EmitterNames[target]}" : null;

                    case Meaning.Arm:
                        return isNoteOn ? $"Tempera pressed Arm, track {target}" : null;

                    case Meaning.Place:
                        return $"Tempera {(isNoteOn ? "placed" : "removed")} an emitter, " +
                            $"track {target / gridHeight + 1} row {target % gridHeight + 1}";
                }
            }

            string onChannel = $", channel {message.Channel + 1}";

            return message.Kind switch
            {
                MidiMessageKind.NoteOn => $"Note On {FrameEvent.NoteName(message.Data1)}, velocity {message.Data2}{onChannel}",
                MidiMessageKind.NoteOff => $"Note Off {FrameEvent.NoteName(message.Data1)}{onChannel}",
                MidiMessageKind.ControlChange => $"CC {message.Data1} = {message.Data2}{onChannel}",
                MidiMessageKind.ProgramChange => $"Program Change {message.Data1}{onChannel}",
                MidiMessageKind.PitchBend => $"Pitch Bend {message.Data1}{onChannel}",
                MidiMessageKind.ChannelPressure => $"Channel Pressure {message.Data1}{onChannel}",
                MidiMessageKind.PolyPressure => $"Poly Pressure {FrameEvent.NoteName(message.Data1)} = {message.Data2}{onChannel}",
                MidiMessageKind.SongPosition => $"Song Position {message.Data1}, beat {message.Data1 / 4.0:0.##}",
                MidiMessageKind.SysEx => $"SysEx, {message.Data1} bytes",
                MidiMessageKind.Other => "a MIDI message of another kind",
                _ => $"MIDI {message.Kind}" // Start, Continue, Stop, Reset
            };
        }

        // meaning of the emitter CCs the app sends
        private string DescribeEmitterCC(int controller, int value)
        {
            if (controller == activateCC)
            {
                return value < EmitterNames.Length ? $"select {EmitterNames[value]}" : "";
            }

            if (controller == placeCC)
            {
                return $"place {DescribeCell(value)}";
            }

            if (controller == removeCC)
            {
                return value == clearEmittersValue ? "clear all" : $"remove {DescribeCell(value)}";
            }

            return "";
        }

        private string DescribeCell(int index)
        {
            return $"track {index / gridHeight + 1} row {index % gridHeight + 1} (cell {index})";
        }

        private void AddLine(long timestamp, string direction, string text)
        {
            double time = (timestamp - sessionStart) * timestampToMs / 1000.0;
            double delta = (timestamp - lastLineTime) * timestampToMs;

            lastLineTime = timestamp;

            lines.AppendFormat("{0,10:F4} {1,9:F3}  {2}  {3}\n", time, delta, direction, text);
        }

        private void Flush()
        {
            if (lines.Length > 0)
            {
                string text = lines.ToString();
                lines.Clear();

                try
                {
                    writer?.Write(text);
                }
                catch (Exception ex)
                {
                    writer = null;
                    LogMan.LogWarning($"MIDI monitor stopped writing its log file: {ex.Message}");
                }

                if (toConsole)
                {
                    Debug.Log("MIDI monitor\n" + text);
                }
            }

            if (toStatusLine && lastStatusMessage != null)
            {
                LogMan.ShowTemp(lastStatusMessage);
            }

            lastStatusMessage = null;
        }

        private void OnDisable()
        {
            if (inputRouter != null) inputRouter.MessageReceived -= OnMessageReceived;
            if (clockInputRouter != null) clockInputRouter.MessageReceived -= OnClockInputReceived;
            if (keysThru != null) keysThru.MessageReceived -= OnKeysReceived;
            if (outputScheduler != null) outputScheduler.MessageSent -= OnMessageSent;

            Flush();

            writer?.Dispose();
            writer = null;
        }

        public string LogPath => logPath;
    }
}
