using System.Collections.Generic;
using System.Diagnostics;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Recording
{
    // Records what's played on the Tempera into frames as timed events (main thread).
    //
    // Record arms; the trigger starts the recording: the transport starting (Play, or the clock source's MIDI Start),
    // the first placement on the Tempera, either of those, or straight away. The sequencer runs the recording
    // (RecordingSession): it starts playback or punches in, and ends it. This class turns the Tempera's decoded notes
    // into frame events: the clock converts each note's arrival time to a transport tick, which gives its frame and its
    // tick in that frame.
    //
    // Replace: frames are rebuilt as the playhead reaches them, each starting from what the Tempera shows at that beat,
    //   then what's played during it. Frames past the end are added. Arming one while stopped puts the starting state
    //   chosen in the Record settings on the Tempera; begun from stopped, it starts from what the Tempera shows by then.
    // Overdub: the frames play as usual, and placements and removals played are added to the frame playing at the
    //   time (colour selects aren't: playback sends its own).
    // In both, a note that changes nothing (an echo of what the app sent, or a repeat) isn't recorded.
    // Notes played on the Tempera (Send MIDI notes on) are recorded too, on their channels, and so are notes played
    // through the app (Keys from) and, with Keep in take on, Hold's note, both on the app's MIDI channel. Notes already
    // held when a recording starts are recorded as starting there, and notes still on when it ends are ended there.
    // A note played (not Hold's) counts as a touch, like a placement. With Touch starts On the beat, a touch starts the
    // recording on the beat nearest it, in time with the click; a later beat is waited for.
    // While a take runs, the grid shows what the Tempera shows, whatever else draws the frame (RaiseView).
    //
    // With Source set to Transforms, the Record button toggles FrameManager's recording of transform results instead.
    [DefaultExecutionOrder(-10)] // before the sequencer's Update, so a recorded frame exists when playback moves to it
    public class MidiRecorder : MonoBehaviour
    {
        // pending notes the clock can't place yet are dropped after this long (e.g. following a clock that has stopped)
        const double PendingTimeoutSeconds = 2;

        [SerializeField] FrameSequenceManager sequencer;
        [SerializeField] FrameManager frameManager;
        [SerializeField] ClockEngine clockEngine;
        [SerializeField] MidiOutputScheduler outputScheduler;

        [SerializeField] UnityEvent<RecordState> onRecordStateChanged = new UnityEvent<RecordState>();

        // what the Tempera shows while recording, for the grid
        [SerializeField] UnityEvent<FrameDetail> onRecordingEmittersChanged = new UnityEvent<FrameDetail>();

        // the beat being recorded, counted from 1 at the start of the recording; 0 when not recording (for the display)
        [SerializeField] UnityEvent<int> onRecordedBeatChanged = new UnityEvent<int>();

        // a recording from the Tempera ended and its frames are written: what it was ("Replace, 8 frames"), for the takes
        [SerializeField] UnityEvent<string> onTakeFinished = new UnityEvent<string>();

        enum Outcome { Recorded, Ignored, NotReady }

        // something played on the Tempera waiting to be placed in time: when it arrived, and the event (its tick is
        // filled in once placed)
        readonly struct InputEvent
        {
            public readonly long Timestamp;
            public readonly FrameEvent Event;

            public InputEvent(long timestamp, FrameEvent frameEvent)
            {
                Timestamp = timestamp;
                Event = frameEvent;
            }
        }

        const int NoteSlots = 16 * 128;

        sealed class RecordedFrame
        {
            public ulong[] Start;
            public CoveredEmitters Covered = CoveredEmitters.None;
            public readonly List<FrameEvent> Events = new List<FrameEvent>();
            public bool IsDirty = true;
        }

        int ticksPerBeat;
        int shownBeat;

        // recording quantise in ticks (0 for off), and where each note's quantised Note On landed this session
        int quantiseTicks;
        readonly long[] noteOnTicks = new long[NoteSlots];

        // the tick each note's last Note Off was recorded at: a Note On of the same note never goes before it
        readonly long[] noteOffTicks = new long[NoteSlots];
        int emitterCount;
        long pendingTimeoutTicks;

        RecordSource source;
        RecordTrigger trigger;
        RecordMode mode;
        RecordStartState startState;
        int lengthBeats;

        RecordState state;

        // armed: what the Tempera shows, less what's been played on it since (FollowShown), and the device record that was
        // last compared with
        ulong[] armedStart;
        readonly List<InputEvent> armedEvents = new List<InputEvent>();
        ulong[] seenGroups;

        // the starting state it was armed with (null for Overdub), whether it has been put on the Tempera, and whether
        // playback was running at the last look
        RecordStartState? armedStartState;
        bool isStartStateSent;
        bool wasPlaying;

        // notes held now (channel * 128 + note): played on the Tempera or through Keys from (always recorded), on the
        // Tempera alone (for Status), and by Hold (recorded with Keep in take on); and the velocity each was last played with
        readonly bool[] heldInputNotes = new bool[NoteSlots];
        readonly bool[] temperaNotes = new bool[NoteSlots];
        readonly bool[] holdNotes = new bool[NoteSlots];
        readonly byte[] inputVelocities = new byte[NoteSlots];

        enum NoteSource { Tempera, Keys, Hold }

        bool isKeepHold = true;
        bool isTouchOnBeat = true;

        // a touch between beats waits for the next one to start the recording. While playing, pausing or stopping
        // meanwhile calls it off
        bool isStartWaiting;
        bool isPunchInWaiting;
        long waitingStart;

        // and what was played from that touch until the beat belongs at the start (not before it); MaxValue for none
        long touchTimestamp = long.MaxValue;

        // notes the recording has turned on and not yet off, ended when it ends
        readonly bool[] openNotes = new bool[NoteSlots];

        // recording
        RecordingSession session;
        int lastSessionId;
        ulong[] initialGroups;
        readonly List<InputEvent> pending = new List<InputEvent>();
        readonly List<RecordedFrame> recorded = new List<RecordedFrame>();
        int lastSelected;
        int recordedCount;

        // the grid isn't showing what the Tempera shows, as something has been played or the frame has been drawn; while
        // frames are being written, that waits until they all are
        bool isViewChanged;
        bool isWriting;

        // Overdub: placements and removals that Quantise has recorded further on in their beat than now
        readonly List<PlayedEvent> recordedAhead = new List<PlayedEvent>();

        // the Overdub take that ended last: what was played shows until the beat it ended in is over
        RecordingSession finishedOverdub;

        // whether the sequencer has been told of something played ahead (ShareAhead)
        bool isAheadShared;

        private void Awake()
        {
            ticksPerBeat = ConfigRegistry.Midi.TicksPerBeat;
            emitterCount = ConfigRegistry.Grid.EmitterCount;
            pendingTimeoutTicks = (long)(Stopwatch.Frequency * PendingTimeoutSeconds);
        }

        private void OnEnable()
        {
            frameManager.FrameDrawn += ActionOnFrameDrawn;
            sequencer.EventsDrawn += ActionOnFrameDrawn;
        }

        private void OnDisable()
        {
            frameManager.FrameDrawn -= ActionOnFrameDrawn;
            sequencer.EventsDrawn -= ActionOnFrameDrawn;
        }

        // --- settings (the Record page row; the source comes from which Record button is pressed) ---

        public void SetSource(RecordSource newSource)
        {
            if (source == newSource) return;

            // the button now does the other kind of recording
            if (newSource == RecordSource.Transforms) StopTempera();
            else frameManager.StopTransformRecording();

            source = newSource;
        }

        // the others apply from the next time Record is armed
        public void SetTrigger(RecordTrigger newTrigger) => trigger = newTrigger;

        public void SetMode(RecordMode newMode) => mode = newMode;

        public void SetQuantise(int ticks) => quantiseTicks = Mathf.Max(0, ticks);

        // the sequencer counts in; it applies to recordings started by Play or Now from stopped
        public void SetCountIn(int beats) => sequencer.SetCountInBeats(beats);

        public void SetStartState(RecordStartState newStartState) => startState = newStartState;

        public void SetLength(int beats) => lengthBeats = Mathf.Max(0, beats);

        // Record › Voice › Keep in take: Hold's note is recorded like a played one
        public void SetKeepHold(bool isKept) => isKeepHold = isKept;

        // Record › Timing › Touch starts: On the beat (true) or At the press
        public void SetTouchOnBeat(bool isOnBeat) => isTouchOnBeat = isOnBeat;

        // for the Record page's Status: the notes held on the Tempera now ("D4 F4"), "" for none
        public string TemperaNoteNames => NoteNames(temperaNotes);

        private static string NoteNames(bool[] notes)
        {
            var names = new List<string>();

            for (int slot = 0; slot < NoteSlots; slot++)
            {
                if (!notes[slot]) continue;

                if (names.Count == 4)
                {
                    names.Add("…");
                    break;
                }

                names.Add(FrameEvent.NoteName(slot & 127));
            }

            return string.Join(" ", names);
        }

        public RecordState State => state;

        // for the Record page's Status: the trigger it's armed with, and the beat being recorded (counted from 1) of
        // how many (0 = until stopped)
        public RecordTrigger Trigger => trigger;
        public int RecordingBeat => shownBeat;
        public int RecordingLength => session != null ? session.LengthBeats : lengthBeats;

        // --- Record buttons ---

        // the Record page's Record: arm, start or stop recording from the Tempera
        public void ToggleRecordTempera()
        {
            SetSource(RecordSource.Tempera);
            ToggleRecord();
        }

        // the Transform page's Rec results: each transform result becomes a new frame
        public void ToggleRecordTransforms()
        {
            SetSource(RecordSource.Transforms);
            ToggleRecord();
        }

        // toggles recording for the current source
        public void ToggleRecord()
        {
            if (source == RecordSource.Transforms)
            {
                // transform results are only recorded while stopped (Rec results is locked while playing)
                if (sequencer.State == PlaybackState.Playing) return;

                frameManager.ToggleRecording();
                return;
            }

            switch (state)
            {
                case RecordState.Idle:
                    Arm();
                    break;

                case RecordState.Armed:
                    Disarm();
                    break;

                case RecordState.Recording:
                    sequencer.StopRecording();
                    break;
            }
        }

        private void StopTempera()
        {
            if (state == RecordState.Armed) Disarm();
            else if (state == RecordState.Recording) sequencer.StopRecording();
        }

        private void Arm()
        {
            bool isPlaying = sequencer.State == PlaybackState.Playing;

            armedEvents.Clear();
            isStartWaiting = false;
            touchTimestamp = long.MaxValue;
            armedStart = outputScheduler.GetDeviceGroups();
            seenGroups = null;
            wasPlaying = isPlaying;

            // the starting state is for a Replace recording begun from stopped; otherwise playback decides what's shown
            armedStartState = mode == RecordMode.Replace ? startState : (RecordStartState?)null;
            outputScheduler.AreEditsHeld = armedStartState == RecordStartState.Clear;
            isStartStateSent = false;

            if (!isPlaying) SendStartState();

            if (trigger == RecordTrigger.Now)
            {
                // from stopped with a count-in: armed for the start, and playback starts now with the count-in
                if (!isPlaying && sequencer.CountInBeats > 0 && clockEngine.Mode != ClockMode.Receive)
                {
                    sequencer.ArmRecording(mode, lengthBeats);
                    SetState(RecordState.Armed);
                    sequencer.TogglePlayPause(frameManager.GetCurrentFrameNumber());
                    LogMan.Log($"Recording after the count-in ({mode})");
                    return;
                }

                StartAt(Stopwatch.GetTimestamp());
                return;
            }

            if (trigger == RecordTrigger.Start || trigger == RecordTrigger.Either)
                sequencer.ArmRecording(mode, lengthBeats);

            SetState(RecordState.Armed);
            LogMan.Log($"Recording armed ({trigger}, {mode})");
        }

        private void Disarm()
        {
            sequencer.DisarmRecording();
            armedEvents.Clear();
            isStartWaiting = false;
            touchTimestamp = long.MaxValue;
            outputScheduler.AreEditsHeld = false;
            ShareAhead(armedEvents, touchTimestamp);

            // the current frame goes back on the Tempera
            if (isStartStateSent && sequencer.State != PlaybackState.Playing)
                outputScheduler.EnqueueFrame(frameManager.GetCurrentFrameSnapshot().StartGroups);

            SetState(RecordState.Idle);
            LogMan.Log("Recording disarmed");
        }

        // Start from: Clear and Send take everything off the Tempera, and Send puts the current frame on it
        private void SendStartState()
        {
            if (armedStartState == null || armedStartState == RecordStartState.Keep) return;

            outputScheduler.EnqueueClearAll();
            armedStart = new ulong[emitterCount];
            DropArmedEmitters();

            if (armedStartState == RecordStartState.Send)
            {
                FrameSnapshot current = frameManager.GetCurrentFrameSnapshot();
                outputScheduler.EnqueueFrame(current.StartGroups);
                armedStart = (ulong[])current.StartGroups.Clone();
            }

            isStartStateSent = true;
        }

        // armed, each Update: a frame picked, drawn on, transformed or played in the app changes what the Tempera shows,
        // and so what a recording begun from stopped starts from and what counts as a touch
        private void FollowShown()
        {
            bool isPlaying = sequencer.State == PlaybackState.Playing;

            // playback ran while armed and has ended, leaving its last frame on the Tempera (with Send and Keep the
            // current frame has been sent since, as usual)
            if (wasPlaying && !isPlaying && armedStartState == RecordStartState.Clear) SendStartState();
            wasPlaying = isPlaying;

            if (!outputScheduler.TryGetSettledGroups(out ulong[] shown) || shown == seenGroups) return;

            seenGroups = shown;

            // the same if only the Tempera was played, and then when each thing was played is kept
            if (!EmitterUtils.CheckGroupsDifferent(shown, Replay(armedStart, armedEvents))) return;

            armedStart = shown;
            DropArmedEmitters();
        }

        private void DropArmedEmitters() => armedEvents.RemoveAll(input => !input.Event.IsNote);

        // --- notes from the Tempera (after the device record and Follow Tempera have seen them) ---

        public void ActionOnTemperaControlEvent(TemperaControlEvent controlEvent)
        {
            if (controlEvent.Kind == TemperaControlKind.ArmTrack) return;

            var input = new InputEvent(controlEvent.Timestamp, ToFrameEvent(controlEvent, 0));

            if (state == RecordState.Armed)
            {
                // a placement that changes what the Tempera shows is a touch; selecting a colour isn't
                bool isTouch = IsTouchArmed && controlEvent.Kind == TemperaControlKind.PlaceEmitter &&
                               IsChange(Replay(armedStart, armedEvents), input.Event);

                armedEvents.Add(input);

                if (isTouch) Touch(controlEvent.Timestamp);
                if (isStartWaiting) ShareAhead(armedEvents, touchTimestamp);
            }
            else if (state == RecordState.Recording)
            {
                AddPending(input);
            }
        }

        // notes played on the Tempera; always followed, so notes already held when a recording starts are known
        public void ActionOnPlayedNote(TemperaNoteEvent noteEvent) => TrackNote(noteEvent, NoteSource.Tempera);

        // notes played through the app (Keys from), as they were sent to the Tempera
        public void ActionOnKeysNote(TemperaNoteEvent noteEvent) => TrackNote(noteEvent, NoteSource.Keys);

        // Hold's note going on and off
        public void ActionOnHoldNote(TemperaNoteEvent noteEvent) => TrackNote(noteEvent, NoteSource.Hold);

        private bool IsTouchArmed => (trigger == RecordTrigger.Touch || trigger == RecordTrigger.Either) && !sequencer.IsCountingIn;

        private void TrackNote(TemperaNoteEvent noteEvent, NoteSource source)
        {
            int slot = (noteEvent.Channel & 15) * 128 + (noteEvent.Note & 127);
            bool isOn = noteEvent.IsOn && noteEvent.Velocity > 0;

            if (source == NoteSource.Hold)
            {
                holdNotes[slot] = isOn;
            }
            else
            {
                heldInputNotes[slot] = isOn;
                if (source == NoteSource.Tempera) temperaNotes[slot] = isOn;
            }

            if (isOn) inputVelocities[slot] = (byte)noteEvent.Velocity;

            // the sequencer doesn't double a note that's being played live
            var live = new ulong[NoteSlots / 64];
            for (int i = 0; i < NoteSlots; i++)
            {
                if (heldInputNotes[i] || holdNotes[i]) live[i >> 6] |= 1UL << (i & 63);
            }
            sequencer.SetLiveNotes(live);

            if (source == NoteSource.Hold && !isKeepHold) return;

            FrameEvent frameEvent = isOn
                ? FrameEvent.NoteOn(0, noteEvent.Channel, noteEvent.Note, noteEvent.Velocity)
                : FrameEvent.NoteOff(0, noteEvent.Channel, noteEvent.Note);

            var input = new InputEvent(noteEvent.Timestamp, frameEvent);

            if (state == RecordState.Armed)
            {
                armedEvents.Add(input);

                // a note played counts as a touch; Hold going on doesn't
                if (isOn && source != NoteSource.Hold && IsTouchArmed) Touch(noteEvent.Timestamp);
            }
            else if (state == RecordState.Recording)
            {
                AddPending(input);
            }
        }

        // a touch while armed: the recording starts at it, or on the beat nearest it (Touch starts On the beat). That
        // beat may be the one before, or the next one, which is waited for (Update). Sending clock, the recording can't
        // start in the past without the gear following it falling behind, so it starts on the next beat unless the
        // touch is within a pulse of the one before
        private void Touch(long timestamp)
        {
            if (isStartWaiting) return;

            long start = timestamp;

            if (isTouchOnBeat && clockEngine.TryGetBeatTimes(timestamp, out long before, out long after))
            {
                bool isBeforeNearer = timestamp - before <= after - timestamp;

                if (clockEngine.Mode == ClockMode.Send)
                    isBeforeNearer = timestamp - before <= (after - before) / 24;

                start = isBeforeNearer ? before : after;
            }

            touchTimestamp = timestamp;

            if (start > Stopwatch.GetTimestamp()) WaitToStart(start);
            else StartAt(start);
        }

        private void AddPending(InputEvent input)
        {
            pending.Add(input);
            isViewChanged = true;
            WriteFrames();
        }

        // records what's been played, as far as it can be placed yet, then shows what the Tempera shows
        private void WriteFrames()
        {
            isWriting = true;

            ProcessPending();
            DropPassed();
            ShareAhead(pending, long.MinValue);

            if (session.Mode == RecordMode.Replace)
                AdvanceReplaceFrames();

            FlushFrames();

            isWriting = false;
            RaiseView();
        }

        // what Quantise recorded further on, and has come round since
        private void DropPassed()
        {
            if (recordedAhead.Count == 0 || !clockEngine.TryGetTickAt(Stopwatch.GetTimestamp(), out _, out long now)) return;

            for (int i = recordedAhead.Count - 1; i >= 0; i--)
            {
                if (recordedAhead[i].Tick < now) recordedAhead.RemoveAt(i);
            }
        }

        // tells the sequencer which placements and removals are on the Tempera already though they're recorded later than
        // now, so that it leaves them there: those waiting for their beat, from this moment on, and those recorded ahead
        private void ShareAhead(List<InputEvent> waiting, long from)
        {
            List<PlayedEvent> ahead = recordedAhead.Count > 0 ? new List<PlayedEvent>(recordedAhead) : null;

            foreach (InputEvent input in waiting)
            {
                if (input.Timestamp < from || !input.Event.IsCellChange) continue;

                ahead ??= new List<PlayedEvent>();
                ahead.Add(new PlayedEvent(long.MaxValue, input.Event));
            }

            if (ahead == null && !isAheadShared) return;

            isAheadShared = ahead != null;
            sequencer.SetPlayedAhead(ahead?.ToArray());
        }

        // a touch, or Now: the sequencer starts playback (or punches in) with the recording beginning at this moment
        private void StartAt(long timestamp)
        {
            // from stopped, the frame is sent as the take begins
            if (sequencer.State != PlaybackState.Playing) ShareAhead(armedEvents, System.Math.Min(timestamp, touchTimestamp));

            RecordingSession started = sequencer.StartRecordingAt(mode, lengthBeats, timestamp, frameManager.GetCurrentFrameNumber());

            // the beat that moment is in is only now due, so Update tries again once it has played
            if (started == null) WaitToStart(timestamp);
            else BeginSession(started);
        }

        private void WaitToStart(long timestamp)
        {
            waitingStart = timestamp;
            isStartWaiting = true;
            isPunchInWaiting = trigger != RecordTrigger.Now && sequencer.State == PlaybackState.Playing;

            if (state != RecordState.Armed) SetState(RecordState.Armed);
        }

        private void UpdateArmed()
        {
            RecordingSession published = sequencer.RecordingSession;

            // armed for the transport's start, and it has started
            if (published != null && published.Id > lastSessionId)
            {
                BeginSession(published);
                return;
            }

            // paused or stopped before the beat a touch was waiting for: nothing starts by itself, and it stays armed.
            // If playback only ran to its end, the recording starts it again on that beat
            if (isStartWaiting && isPunchInWaiting && sequencer.State != PlaybackState.Playing && !sequencer.HasFinished)
            {
                isStartWaiting = false;
                touchTimestamp = long.MaxValue;
                ShareAhead(armedEvents, touchTimestamp);
            }

            if (!isStartWaiting) FollowShown();
            else if (Stopwatch.GetTimestamp() >= waitingStart) StartAt(waitingStart);
        }

        private void Update()
        {
            if (state == RecordState.Armed) UpdateArmed();

            if (state != RecordState.Recording || session == null) return;

            RecordingSession published = sequencer.RecordingSession;

            if (published != null && published.Id == session.Id && published.IsEnded)
                session = published;

            WriteFrames();
            RaiseBeat();

            if (session.IsEnded) FinishSession();
        }

        private void BeginSession(RecordingSession started)
        {
            session = started;
            lastSessionId = started.Id;
            isStartWaiting = false;
            outputScheduler.AreEditsHeld = false;
            for (int i = 0; i < noteOnTicks.Length; i++) noteOnTicks[i] = noteOffTicks[i] = -1;
            lastSelected = -1;
            recordedCount = 0;
            finishedOverdub = null;
            recorded.Clear();
            recordedAhead.Clear();
            pending.Clear();

            // what was played on the Tempera before the trigger is where the recording starts from; the trigger and
            // anything after it are recorded
            var before = new List<InputEvent>();

            // a touch that waited for the next beat: it and what followed are recorded at the start
            foreach (InputEvent armedEvent in armedEvents)
            {
                if (armedEvent.Timestamp < started.StartTimestamp && armedEvent.Timestamp < touchTimestamp) before.Add(armedEvent);
                else pending.Add(armedEvent);
            }

            touchTimestamp = long.MaxValue;

            initialGroups = Replay(armedStart ?? new ulong[emitterCount], before);
            armedEvents.Clear();

            // notes held at the trigger start there: those held now, less the effect of what was played after it
            var heldAtStart = (bool[])heldInputNotes.Clone();

            if (isKeepHold)
            {
                for (int slot = 0; slot < NoteSlots; slot++) heldAtStart[slot] |= holdNotes[slot];
            }

            for (int i = pending.Count - 1; i >= 0; i--)
            {
                FrameEvent later = pending[i].Event;
                if (later.IsNote) heldAtStart[NoteSlot(later)] = later.Type == FrameEventType.NoteOff;
            }

            var startNotes = new List<InputEvent>();

            for (int slot = 0; slot < NoteSlots; slot++)
            {
                if (!heldAtStart[slot]) continue;

                int velocity = inputVelocities[slot] > 0 ? inputVelocities[slot] : 100;
                startNotes.Add(new InputEvent(started.StartTimestamp, FrameEvent.NoteOn(0, slot >> 7, slot & 127, velocity)));
            }

            pending.InsertRange(0, startNotes);
            System.Array.Clear(openNotes, 0, openNotes.Length);

            if (started.Mode == RecordMode.Replace) StartReplace();

            SetState(RecordState.Recording);
            LogMan.Log("Recording");

            isViewChanged = true;
            WriteFrames();
        }

        // the first frame: punched in, it keeps what it held before the punch-in; otherwise it starts from what the
        // Tempera showed at the trigger
        private void StartReplace()
        {
            var first = new RecordedFrame();
            FrameSnapshot original = frameManager.GetFrameSnapshot(session.StartFrame);

            if (session.IsPunchIn && original != null)
            {
                first.Start = (ulong[])original.StartGroups.Clone();
                first.Covered = original.Covered;

                foreach (FrameEvent frameEvent in original.Events)
                {
                    if (frameEvent.Tick < session.StartTick) first.Events.Add(frameEvent);
                }
            }
            else
            {
                first.Start = initialGroups;

                // Send: the current frame's muted colours aren't on the Tempera, but stay in the frame
                if (armedStartState == RecordStartState.Send && original != null) AddMuted(first.Start, original.StartGroups);
            }

            recorded.Add(first);
        }

        private void AddMuted(ulong[] groups, ulong[] frameGroups)
        {
            ulong taken = 0;
            foreach (ulong group in groups) taken |= group;

            for (int i = 0; i < groups.Length; i++)
            {
                if (outputScheduler.IsMuted(i)) groups[i] |= frameGroups[i] & ~taken;
            }
        }

        private void FinishSession()
        {
            isWriting = true;
            EndOpenNotes();
            FlushFrames();
            isWriting = false;
            RaiseView();

            int frameCount = recorded.Count;
            RecordMode finishedMode = session.Mode;

            finishedOverdub = finishedMode == RecordMode.Overdub ? session : null;
            session = null;
            pending.Clear();
            recorded.Clear();
            recordedAhead.Clear();
            ShareAhead(pending, long.MinValue);

            SetState(RecordState.Idle);
            SetShownBeat(0);

            // named as a take, in the list and on the message line
            string events = $"{recordedCount} event{(recordedCount == 1 ? "" : "s")}";

            onTakeFinished?.Invoke(finishedMode == RecordMode.Replace
                ? $"Replace, {frameCount} frame{(frameCount == 1 ? "" : "s")}, {events}"
                : $"Overdub, {events}");
        }

        // --- placing notes ---

        private void ProcessPending()
        {
            if (session == null) return;

            long now = Stopwatch.GetTimestamp();

            // in arrival order; once one can't be placed yet, neither can the ones after it
            while (pending.Count > 0)
            {
                InputEvent input = pending[0];
                Outcome outcome = Record(input);

                if (outcome == Outcome.NotReady && now - input.Timestamp < pendingTimeoutTicks) break;

                pending.RemoveAt(0);
            }
        }

        private Outcome Record(InputEvent input)
        {
            if (!clockEngine.TryGetTickAt(input.Timestamp, out long epoch, out long tick)) return Outcome.NotReady;

            // the clock hasn't reached the recording's epoch yet (following clock, it starts on a pulse)
            if (epoch < session.Epoch) return Outcome.NotReady;

            // a later epoch only comes after the recording has ended
            if (epoch > session.Epoch) return Outcome.Ignored;

            // between the trigger and the clock's first step it belongs at the start
            long start = session.StartPosition(ticksPerBeat);
            if (tick < start) tick = start;

            if (tick >= session.EndTick) return Outcome.Ignored;

            tick = Quantise(input.Event, tick, start);

            long beat = tick / ticksPerBeat;
            int tickInFrame = (int)(tick - beat * ticksPerBeat);
            FrameEvent frameEvent = input.Event.WithTick(tickInFrame);

            if (frameEvent.IsNote)
            {
                return session.Mode == RecordMode.Replace
                    ? RecordReplaceNote((int)(beat - session.StartBeat), frameEvent)
                    : RecordOverdubNote(epoch, beat, frameEvent);
            }

            return session.Mode == RecordMode.Replace
                ? RecordReplace((int)(beat - session.StartBeat), frameEvent)
                : RecordOverdub(epoch, beat, frameEvent);
        }

        // moves placements, removals, selects and Note Ons to the nearest step (monotonic, so their order is kept). A
        // Note Off keeps its time, but never comes before its own Note On (quantised, or moved to the start), and the
        // next Note On of that note never comes before the Off (a key played again at once: On, Off, On)
        private long Quantise(FrameEvent frameEvent, long tick, long start)
        {
            int slot = frameEvent.IsNote ? NoteSlot(frameEvent) : -1;

            if (frameEvent.Type == FrameEventType.NoteOff)
            {
                long on = noteOnTicks[slot];
                long off = on >= 0 && tick <= on ? on + 1 : tick;
                noteOffTicks[slot] = off;
                return off;
            }

            long snapped = tick;

            if (quantiseTicks > 0)
            {
                snapped = (tick + quantiseTicks / 2) / quantiseTicks * quantiseTicks;

                if (snapped < start) snapped = start;
                if (snapped >= session.EndTick) snapped = tick;
            }

            if (frameEvent.Type == FrameEventType.NoteOn)
            {
                if (snapped < noteOffTicks[slot]) snapped = noteOffTicks[slot];
                noteOnTicks[slot] = snapped;
            }

            return snapped;
        }

        // notes are recorded as played: they change nothing on the grid, so nothing after them moves
        private Outcome RecordReplaceNote(int frameIndex, FrameEvent frameEvent)
        {
            if (frameIndex < 0) return Outcome.Ignored;
            if (session.LengthBeats > 0 && frameIndex >= session.LengthBeats) return Outcome.Ignored;

            EnsureFrames(frameIndex);
            RecordedFrame frame = recorded[frameIndex];

            Insert(frame.Events, frameEvent);
            frame.IsDirty = true;

            NoteRecorded(frameEvent);
            return Outcome.Recorded;
        }

        private Outcome RecordOverdubNote(long epoch, long beat, FrameEvent frameEvent)
        {
            if (!sequencer.TryGetFrameAtBeat(epoch, beat, out int frameNumber)) return Outcome.NotReady;

            if (session.LengthBeats > 0 && beat - session.StartBeat >= session.LengthBeats) return Outcome.Ignored;

            if (frameManager.GetFrameSnapshot(frameNumber) == null) return Outcome.Ignored;

            frameManager.AddRecordedEvent(frameNumber, frameEvent);

            NoteRecorded(frameEvent);
            return Outcome.Recorded;
        }

        private void NoteRecorded(FrameEvent frameEvent)
        {
            openNotes[NoteSlot(frameEvent)] = frameEvent.Type == FrameEventType.NoteOn;
            recordedCount++;
        }

        // notes still on when the recording ends are ended where it ends, so nothing hangs on replay
        private void EndOpenNotes()
        {
            if (session == null) return;

            long endTick = session.EndTick != long.MaxValue ? session.EndTick - 1 : -1;

            for (int slot = 0; slot < NoteSlots; slot++)
            {
                if (!openNotes[slot]) continue;

                openNotes[slot] = false;

                if (session.Mode == RecordMode.Replace)
                {
                    if (recorded.Count == 0) continue;

                    int frameIndex = recorded.Count - 1;
                    int tick = ticksPerBeat - 1;

                    if (endTick >= 0)
                    {
                        frameIndex = Mathf.Clamp((int)(endTick / ticksPerBeat - session.StartBeat), 0, recorded.Count - 1);
                        tick = (int)(endTick % ticksPerBeat);
                    }

                    Insert(recorded[frameIndex].Events, FrameEvent.NoteOff(tick, slot >> 7, slot & 127));
                    recorded[frameIndex].IsDirty = true;
                }
                else if (endTick >= 0 && sequencer.TryGetFrameAtBeat(session.Epoch, endTick / ticksPerBeat, out int frameNumber))
                {
                    frameManager.AddRecordedEvent(frameNumber, FrameEvent.NoteOff((int)(endTick % ticksPerBeat), slot >> 7, slot & 127));
                }
            }
        }

        private static int NoteSlot(FrameEvent frameEvent) => (frameEvent.Channel & 15) * 128 + (frameEvent.Note & 127);

        private Outcome RecordReplace(int frameIndex, FrameEvent frameEvent)
        {
            if (frameIndex < 0) return Outcome.Ignored;
            if (session.LengthBeats > 0 && frameIndex >= session.LengthBeats) return Outcome.Ignored;

            EnsureFrames(frameIndex);
            RecordedFrame frame = recorded[frameIndex];

            if (!IsNew(frameEvent, StateAt(frame.Start, frame.Events, frameEvent.Tick))) return Outcome.Ignored;

            Insert(frame.Events, frameEvent);
            frame.IsDirty = true;

            // a note that arrived after playback moved on: the frames after it start from where it leaves things
            for (int i = frameIndex + 1; i < recorded.Count; i++)
            {
                recorded[i].Start = EndOf(recorded[i - 1]);
                recorded[i].IsDirty = true;
            }

            recordedCount++;
            return Outcome.Recorded;
        }

        private Outcome RecordOverdub(long epoch, long beat, FrameEvent frameEvent)
        {
            // playback sends a colour select before every placement, which the Tempera may echo; placements carry their
            // own colour, so selects aren't overdubbed
            if (frameEvent.Type == FrameEventType.Select) return Outcome.Ignored;

            if (!sequencer.TryGetFrameAtBeat(epoch, beat, out int frameNumber)) return Outcome.NotReady;

            if (session.LengthBeats > 0 && beat - session.StartBeat >= session.LengthBeats) return Outcome.Ignored;

            FrameSnapshot frame = frameManager.GetFrameSnapshot(frameNumber);

            if (frame == null) return Outcome.Ignored;

            if (!IsNew(frameEvent, StateAt(frame.StartGroups, frame.Events, frameEvent.Tick))) return Outcome.Ignored;

            frameManager.AddRecordedEvent(frameNumber, frameEvent);

            recordedAhead.Add(new PlayedEvent(beat * ticksPerBeat + frameEvent.Tick, frameEvent));
            recordedCount++;

            return Outcome.Recorded;
        }

        // a colour select that's already selected, a placement already there or a removal of nothing changes nothing:
        // a repeat, or the Tempera echoing what the app sent
        private bool IsNew(FrameEvent frameEvent, ulong[] groupsAtTick)
        {
            if (frameEvent.Type != FrameEventType.Select) return IsChange(groupsAtTick, frameEvent);

            if (frameEvent.EmitterId == lastSelected) return false;

            lastSelected = frameEvent.EmitterId;
            return true;
        }

        private static bool IsChange(ulong[] groups, FrameEvent frameEvent)
        {
            ulong bit = 1UL << frameEvent.Cell;

            switch (frameEvent.Type)
            {
                case FrameEventType.Place:
                    return (groups[frameEvent.EmitterId] & bit) == 0;

                case FrameEventType.Remove:
                    for (int i = 0; i < groups.Length; i++)
                    {
                        if ((groups[i] & bit) != 0) return true;
                    }
                    return false;

                default:
                    return true;
            }
        }

        // adds frames, each starting from where the one before ends, as the playhead reaches them
        private void AdvanceReplaceFrames()
        {
            long limit;

            if (session.IsEnded)
            {
                if (session.EndTick == long.MaxValue) return;
                limit = session.EndTick - 1;
            }
            else
            {
                if (!clockEngine.TryGetTickAt(Stopwatch.GetTimestamp(), out long epoch, out long tick) || epoch != session.Epoch) return;
                limit = tick;
            }

            int frameIndex = (int)(limit / ticksPerBeat - session.StartBeat);

            if (session.LengthBeats > 0) frameIndex = Mathf.Min(frameIndex, session.LengthBeats - 1);

            EnsureFrames(frameIndex);
        }

        private void EnsureFrames(int frameIndex)
        {
            while (recorded.Count <= frameIndex)
            {
                recorded.Add(new RecordedFrame { Start = EndOf(recorded[recorded.Count - 1]) });
            }
        }

        private void FlushFrames()
        {
            if (session == null || session.Mode != RecordMode.Replace) return;

            bool isAnyWritten = false;

            for (int i = 0; i < recorded.Count; i++)
            {
                RecordedFrame frame = recorded[i];

                if (!frame.IsDirty) continue;

                frameManager.SetRecordedFrame(session.StartFrame + i, new FrameSnapshot((ulong[])frame.Start.Clone(), frame.Events.ToArray(), frame.Covered));
                frame.IsDirty = false;
                isAnyWritten = true;
            }

            // playback may have moved past the last frame before this one was added
            int playFrame = sequencer.PlayFrame;

            if (isAnyWritten && playFrame == session.StartFrame + recorded.Count - 1 &&
                frameManager.GetCurrentFrameNumber() != playFrame && sequencer.State == PlaybackState.Playing)
            {
                frameManager.GoToPlaybackFrame(playFrame);
            }
        }

        // the grid has been drawn with the frame as it starts (a new beat, something written into the frame), or with the
        // frame's own events so far: neither has what's being played
        private void ActionOnFrameDrawn()
        {
            isViewChanged = true;

            if (!isWriting) RaiseView();
        }

        // draws what the Tempera shows on the grid, while a take runs
        private void RaiseView()
        {
            if (!isViewChanged) return;

            isViewChanged = false;

            int frameNumber = frameManager.GetCurrentFrameNumber();

            if (TryGetShown(frameNumber, out ulong[] groups, out CoveredEmitters covered))
                onRecordingEmittersChanged?.Invoke(new FrameDetail(frameNumber, frameManager.GetFrames().Count, groups, covered));
        }

        // What the Tempera shows now, if a take is running in this frame. Paused or stopped, the frame as it starts is
        // what's shown, and sent
        private bool TryGetShown(int frameNumber, out ulong[] groups, out CoveredEmitters covered)
        {
            groups = null;
            covered = null;

            RecordingSession take = session ?? finishedOverdub;

            if (take == null || sequencer.State != PlaybackState.Playing) return false;

            // following clock, the take may still be waiting for the pulse it starts on
            bool isStarted = clockEngine.TryGetTickAt(Stopwatch.GetTimestamp(), out long epoch, out long tick) && epoch >= take.Epoch;

            if (!isStarted) tick = take.StartPosition(ticksPerBeat);

            long beat = tick / ticksPerBeat;

            // its end is known here before Update has seen it; what's played goes on showing until that beat is over
            RecordingSession published = sequencer.RecordingSession;
            long endTick = published != null && published.Id == take.Id ? published.EndTick : take.EndTick;

            if (isStarted && (epoch > take.Epoch || beat > (endTick - 1) / ticksPerBeat)) return false;

            ulong[] start;

            if (take.Mode == RecordMode.Replace)
            {
                if (frameNumber < take.StartFrame || frameNumber >= take.StartFrame + recorded.Count) return false;

                // the frame being recorded, or the next one if Quantise has moved something there already
                RecordedFrame last = recorded[recorded.Count - 1];

                start = last.Start;
                covered = last.Covered;
                groups = EndOf(last);
            }
            else
            {
                int playingFrame = take.StartFrame;

                // a beat that's due but hasn't been played is drawn when it is
                if (isStarted && !sequencer.TryGetFrameAtBeat(epoch, beat, out playingFrame)) return false;

                FrameSnapshot frame = playingFrame == frameNumber ? frameManager.GetFrameSnapshot(frameNumber) : null;

                if (frame == null) return false;

                start = frame.StartGroups;
                covered = frame.Covered;
                groups = StateAt(start, frame.Events, (int)(tick - beat * ticksPerBeat));

                foreach (PlayedEvent played in recordedAhead)
                {
                    if (played.Tick > tick) played.Event.ApplyTo(groups);
                }
            }

            // played, but waiting for the beat it goes in
            foreach (InputEvent input in pending)
                input.Event.ApplyTo(groups);

            covered = covered.Without(EmitterUtils.GetChangedCells(start, groups), groups);
            return true;
        }

        private void RaiseBeat()
        {
            if (!clockEngine.TryGetTickAt(Stopwatch.GetTimestamp(), out long epoch, out long tick) || epoch != session.Epoch) return;

            long beat = tick / ticksPerBeat - session.StartBeat + 1;

            if (session.LengthBeats > 0) beat = System.Math.Min(beat, session.LengthBeats);

            SetShownBeat((int)System.Math.Max(1, beat));
        }

        private void SetShownBeat(int beat)
        {
            if (beat == shownBeat) return;

            shownBeat = beat;
            onRecordedBeatChanged?.Invoke(beat);
        }

        // --- helpers ---

        private FrameEvent ToFrameEvent(TemperaControlEvent controlEvent, int tick)
        {
            return controlEvent.Kind switch
            {
                TemperaControlKind.SelectEmitter => FrameEvent.Select(tick, controlEvent.EmitterId),
                TemperaControlKind.PlaceEmitter => FrameEvent.Place(tick, controlEvent.EmitterId, controlEvent.Cell),
                _ => FrameEvent.Remove(tick, controlEvent.Cell)
            };
        }

        private static ulong[] Replay(ulong[] start, List<InputEvent> events)
        {
            ulong[] groups = (ulong[])start.Clone();

            foreach (InputEvent input in events)
            {
                input.Event.ApplyTo(groups);
            }

            return groups;
        }

        private static ulong[] StateAt(ulong[] start, IReadOnlyList<FrameEvent> events, int tick)
        {
            ulong[] groups = (ulong[])start.Clone();

            foreach (FrameEvent frameEvent in events)
            {
                if (frameEvent.Tick > tick) break;
                frameEvent.ApplyTo(groups);
            }

            return groups;
        }

        private static ulong[] EndOf(RecordedFrame frame) => StateAt(frame.Start, frame.Events, int.MaxValue);

        // after any events already on the same tick
        private static void Insert(List<FrameEvent> events, FrameEvent frameEvent)
        {
            int index = events.Count;

            while (index > 0 && events[index - 1].Tick > frameEvent.Tick) index--;

            events.Insert(index, frameEvent);
        }

        private void SetState(RecordState newState)
        {
            if (state == newState) return;

            state = newState;
            frameManager.SetTemperaRecordState(state);

            onRecordStateChanged?.Invoke(state);
        }
    }
}
