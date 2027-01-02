using System;
using System.Threading;
using System.Diagnostics;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Core;
using TemperaMental.Midi.Output;
using TemperaMental.Recording;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.Serialization;

namespace TemperaMental.Midi.Playbacks
{
    // Sequencer: plays one frame per beat of the ClockEngine.
    // Play, resume and seek restart the clock so the chosen frame is sent straight away.
    // Pause stays on the frame it's pressed on, and Play carries on from there (Continue), or begins afresh (Start) if
    // another frame has been chosen meanwhile. Stop goes back to the frame playback was started from, from wherever it
    // is, playback that ended by itself included; a frame chosen while not playing is where the next one starts.
    // Each frame's start groups are sent on its beat, then its events at their ticks: the sequencer asks the clock for
    // a step at the next event's tick. Reverse plays the frames backwards, but each frame's events forwards.
    // Note events are played on their channels. At each frame's start the notes that should be sounding there (from the
    // frames before it) are compared with those sounding, and corrected, so starting part way through, seeking, looping
    // and reverse leave the right notes on; pausing and stopping release them. A note being held live on the Tempera
    // isn't turned on again (e.g. while overdubbing it), and a Note Off is only sent for a note the sequencer turned on,
    // so a note played live is never cut.
    // Sound changes (Control events, the Sound page with Per frame on) work the same way: at each frame's start the
    // values the frames before it set (else the Sound page's own) are sent where the device doesn't have them already.
    // HandleBeat and HandleTick run on the clock thread. State shared with the main thread is guarded by
    // playbackStateLock, and UI notifications are raised from Update using volatile flags.
    //
    // Recording (driven by MidiRecorder): a recording belongs to one playback epoch. It starts on the transport's
    // start (from stopped or paused) when armed for it, or at a given moment (punching in when already playing,
    // otherwise starting playback with the clock's tick 0 at that moment). While a Replace recording runs nothing is
    // sent to the device and playback moves forward one frame per beat past the end of the frames, ignoring loop and
    // reverse. A recording ends when asked, after its length, when playback stops or pauses, or when the epoch changes
    // (seek, Song Position).
    public class FrameSequenceManager : MonoBehaviour, IUndoCompanion
    {
        [SerializeField] FrameManager frameManager;
        [SerializeField, FormerlySerializedAs("playbackManager")] MidiOutputScheduler outputScheduler;
        [SerializeField] MidiImmediateManager immediateManager;
        [SerializeField] ClockEngine clockEngine;

        [Tooltip("The Sound page's own values, for frames' sound changes to fall back to")]
        [SerializeField] SoundParameterManager soundParameters;

        volatile bool isNewPlayFrame;
        volatile bool isPlaybackFinished;
        volatile bool isPlaybackStateChanged;
        volatile bool isStateQuiet;     // the change isn't worth a message
        volatile bool isLooped;

        // the way playback is moving now; set by the direction, and turned round at the ends in ping-pong
        volatile bool isReversed;
        volatile PlaybackDirection direction;

        // the loop range (1-based frames, 0 when there's none): with Loop on, playback wraps inside it. Saved in files
        volatile int loopStart;
        volatile int loopEnd;

        // which range picked or loaded this is, however far it has moved with its frames since (Undo)
        int loopVersion;
        int lastLoopVersion;

        // count-in before a recording started by Play or Now: beats of the clock that play nothing (under the lock)
        volatile int countInBeats;
        bool isCountingIn;
        bool isCountInFinishing;
        volatile int countInLeft;
        int raisedCountInLeft = -1;

        // where Loop without a range goes back to: where playback was started, or where the direction was last changed
        int anchorFrame;
        volatile int playFrame;

        int returnFrame;    // where Stop goes back to: the frame playback was started from
        int pausedFrame;    // Play carries on only from the frame it was paused on

        // playback ran to its end by itself, and hasn't been stopped, started or moved since
        volatile bool hasFinished;

        // epoch of the clock restart that began the current playback; beats from other epochs are ignored
        long playEpoch = -1;

        // the frame being played and how far through its events it is (clock thread, under playbackStateLock)
        FrameSnapshot playingFrame;
        long playingFrameTick;
        bool isEpochPlayed;     // whether this epoch's first beat has been played
        int nextEventIndex;
        ulong[] playingGroups;

        // what the grid should show once a frame's events have played, posted to Update
        sealed class PlaybackView
        {
            public readonly int FrameNumber;
            public readonly ulong[] Groups;
            public readonly CoveredEmitters Covered;

            public PlaybackView(int frameNumber, ulong[] groups, CoveredEmitters covered)
            {
                FrameNumber = frameNumber;
                Groups = groups;
                Covered = covered;
            }
        }

        volatile PlaybackView pendingView;
        PlaybackView raisedView;

        // the frame playing has just been drawn with its events so far (onPlaybackEmittersChanged), as FrameManager.FrameDrawn
        public event Action EventsDrawn;

        // what's on the Tempera already though a take records it later than now, from the recorder; null for nothing (under
        // playbackStateLock)
        PlayedEvent[] playedAhead;

        // recording, under playbackStateLock
        bool isArmedForStart;
        RecordMode armedMode;
        int armedLength;
        bool isRecording;
        RecordMode recordMode;
        long recordStartBeat;
        int recordLength;
        int lastSessionId;
        volatile RecordingSession recordingSession;

        // notes the sequencer has turned on (channel * 128 + note), and the Out device it turned them on on, under
        // playbackStateLock
        const int NoteSlots = 16 * 128;
        readonly ulong[] soundingNotes = new ulong[NoteSlots / 64];
        int soundingOutput;

        // notes being held on the Tempera right now, from the recorder; replaced, never changed in place
        volatile ulong[] liveNotes = new ulong[NoteSlots / 64];

        // the notes that should be sounding at the start of frame heldIndex (0-based) of heldSequence, worked out from
        // the frames before it; playing forward only adds one frame's notes each beat
        readonly ulong[] heldNotes = new ulong[NoteSlots / 64];
        readonly byte[] heldVelocities = new byte[NoteSlots];
        FrameSnapshot[] heldSequence;
        int heldIndex;

        // the Sound page values in effect at the frame being played, from the frames' sound changes (clock thread)
        readonly SoundState soundState = new SoundState();
        readonly bool[] isSetAtStart = new bool[SoundState.ControlCount];

        // which frame each recent beat played, so the recorder can place what arrives slightly late
        const int BeatHistorySize = 64;
        readonly object historyLock = new object();
        readonly long[] historyEpochs = new long[BeatHistorySize];
        readonly long[] historyBeats = new long[BeatHistorySize];
        readonly int[] historyFrames = new int[BeatHistorySize];

        volatile PlaybackState playbackState;

        readonly object playbackStateLock = new object();

        [SerializeField] UnityEvent<int> onPlaybackFrameChanged;
        [SerializeField] UnityEvent<PlaybackState> onPlaybackStateChanged;
        [SerializeField] UnityEvent<bool> onLoopStateChanged;
        [SerializeField] UnityEvent<bool> onReverseStateChanged;
        [SerializeField] UnityEvent<PlaybackDirection> onDirectionChanged = new UnityEvent<PlaybackDirection>();

        // (start, end) of the loop range, (0, 0) for none
        [SerializeField] UnityEvent<Vector2Int> onLoopRangeChanged = new UnityEvent<Vector2Int>();

        // beats left before a recording starts; 0 when not counting in
        [SerializeField] UnityEvent<int> onCountInChanged = new UnityEvent<int>();

        // the emitters shown as a frame's events play (the frame's start is shown through onPlaybackFrameChanged)
        [SerializeField] UnityEvent<FrameDetail> onPlaybackEmittersChanged = new UnityEvent<FrameDetail>();


        private void Awake()
        {
            playbackState = PlaybackState.Reset;

            for (int i = 0; i < BeatHistorySize; i++) historyEpochs[i] = -1;

            frameManager.AddUndoCompanion(this);
        }

        private void OnEnable()
        {
            clockEngine.OnBeat += HandleBeat;
            clockEngine.OnTick += HandleTick;
            clockEngine.OnExternalTransport += HandleExternalTransport;
            frameManager.FrameInserted += ActionOnFrameInserted;
            frameManager.FrameRemoved += ActionOnFrameRemoved;
        }

        private void Start()
        {
            onLoopStateChanged?.Invoke(isLooped);
            onReverseStateChanged?.Invoke(direction != PlaybackDirection.Forward);
            onDirectionChanged?.Invoke(direction);
            onLoopRangeChanged?.Invoke(LoopRange);
            onPlaybackStateChanged?.Invoke(playbackState);
        }

        private void Update()
        {
            FitLoopRange();

            int left = countInLeft;
            if (left != raisedCountInLeft)
            {
                raisedCountInLeft = left;
                onCountInChanged?.Invoke(left);
            }

            if (isNewPlayFrame)
            {
                isNewPlayFrame = false;
                onPlaybackFrameChanged?.Invoke(playFrame);
                FitPlayFrame();
            }

            // after the frame change, so the events are drawn over the frame's start; a view left over from an earlier
            // frame, or arriving once playback has stopped, is dropped
            PlaybackView view = pendingView;

            if (view != null && view != raisedView)
            {
                raisedView = view;

                if (playbackState == PlaybackState.Playing && view.FrameNumber == playFrame)
                {
                    onPlaybackEmittersChanged?.Invoke(new FrameDetail(view.FrameNumber, FrameCount, view.Groups, view.Covered));
                    EventsDrawn?.Invoke();
                }
            }

            if (isPlaybackStateChanged)
            {
                isPlaybackStateChanged = false;

                PlaybackState state = playbackState;
                bool isFinished = isPlaybackFinished;
                isPlaybackFinished = false;

                if (isFinished && state != PlaybackState.Playing) LogMan.Log("Finished");
                else if (!isStateQuiet) LogMan.Log((state == PlaybackState.Reset ? PlaybackState.Stopped : state).ToString());

                onPlaybackStateChanged?.Invoke(state);
            }

            FollowShownFrame();
        }

        // a Replace recording paused or stopped on the very beat has moved on to a frame after the last one, which it
        // then didn't fill: the last one is shown, and played from
        private void FitPlayFrame()
        {
            lock (playbackStateLock)
            {
                if (playbackState == PlaybackState.Playing || isNewPlayFrame || playFrame <= FrameCount) return;

                if (pausedFrame == playFrame) pausedFrame = FrameCount;
                playFrame = FrameCount;
            }
        }

        // while not playing, another frame can come to be shown without the sequencer being asked to go there: a new,
        // deleted or moved one, Undo, a take. That's then where playback starts, as with a frame picked on the slider
        private void FollowShownFrame()
        {
            if (frameManager.GetCurrentFrameNumber() != playFrame) StartFromShownFrame();
        }

        // the frame shown is where playback starts, with nothing before it for Stop to go back to. Not while playing
        public void StartFromShownFrame()
        {
            lock (playbackStateLock)
            {
                if (playbackState == PlaybackState.Playing || isNewPlayFrame) return;

                playFrame = frameManager.GetCurrentFrameNumber();
                SetOutFrom(playFrame);
            }
        }

        // under the lock, not playing: a frame has been chosen, and there's nothing to go back to from it. A pause is
        // still a pause, so Stop can end it
        private void SetOutFrom(int frame)
        {
            SetStartFrame(frame);
            hasFinished = false;

            if (playbackState == PlaybackState.Stopped) SetPlaybackState(PlaybackState.Reset, isQuiet: true);
        }

        public void TogglePlayPause(int initialFrame)
        {
            lock (playbackStateLock)
            {
                switch (playbackState)
                {
                    case PlaybackState.Playing:
                        pausedFrame = playFrame;
                        SetPlaybackState(PlaybackState.Paused);
                        clockEngine.SendTransport(ClockTransport.Stop);
                        break;

                    case PlaybackState.Paused when !isArmedForStart && initialFrame == pausedFrame:
                        StartPlayback(ClockTransport.Continue);
                        break;

                    // from a pause too, if another frame has been chosen since: gear in sync then starts again with it
                    // instead of carrying on from the old place. And if armed for the start, a recording begins from a
                    // pause as it does from stopped: on the paused frame
                    case PlaybackState.Paused:
                    case PlaybackState.Reset:
                    case PlaybackState.Stopped:
                        SetStartFrame(initialFrame);
                        SetPlayFrame(initialFrame);

                        SetOffForwards();

                        // a recording waits for the count-in; following clock it starts with the source instead
                        if (isArmedForStart && countInBeats > 0 && clockEngine.Mode != ClockMode.Receive)
                        {
                            isCountingIn = true;
                            countInLeft = countInBeats;
                            SetPlaybackState(PlaybackState.Playing);
                            SetPlayEpoch(clockEngine.Restart(ClockTransport.None));
                            break;
                        }

                        StartPlayback(ClockTransport.Start);

                        if (isArmedForStart)
                            BeginRecording(armedMode, armedLength, 0, anchorFrame, 0, Stopwatch.GetTimestamp(), false);
                        break;
                }
            }
        }

        // back to the frame playback was started from, whether it's playing, paused or has ended by itself
        public void Stop()
        {
            lock (playbackStateLock)
            {
                if (playbackState == PlaybackState.Reset) return;

                bool wasPlaying = playbackState == PlaybackState.Playing;

                if (playFrame != returnFrame) SetPlayFrame(returnFrame);
                hasFinished = false;
                SetPlaybackState(PlaybackState.Reset);

                if (wasPlaying) clockEngine.SendTransport(ClockTransport.Stop);
            }
        }

        // Out has gone, which nobody pressed: playback ends on the frame it's on, and Stop can still go back from there
        public void StopInPlace()
        {
            lock (playbackStateLock)
            {
                if (playbackState != PlaybackState.Playing && playbackState != PlaybackState.Paused) return;

                bool wasPlaying = playbackState == PlaybackState.Playing;

                SetPlaybackState(EndedState);

                if (wasPlaying) clockEngine.SendTransport(ClockTransport.Stop);
            }
        }

        // ended somewhere else than it started from, there's a way back for Stop to take
        private PlaybackState EndedState => playFrame == returnFrame ? PlaybackState.Reset : PlaybackState.Stopped;

        // whether playback has run to its end by itself, rather than been paused or stopped
        public bool HasFinished => hasFinished;

        public void SeekToFrame(int newSeekFrame)
        {
            lock (playbackStateLock)
            {
                switch (playbackState)
                {
                    case PlaybackState.Playing:
                        // restart the clock so the new frame plays immediately for a full beat;
                        // Start realigns the receiving device's beat with the restart. A count-in is abandoned
                        isCountingIn = false;
                        isCountInFinishing = false;
                        countInLeft = 0;
                        EndRecording(TickNow());
                        SetPlayFrame(newSeekFrame);
                        SetPlayEpoch(clockEngine.Restart(ClockTransport.Start));
                        break;

                    case PlaybackState.Paused:
                    case PlaybackState.Stopped:
                    case PlaybackState.Reset:
                        SetPlayFrame(newSeekFrame);
                        SetOutFrom(newSeekFrame);
                        break;
                }
            }
        }

        // the Direction button: Forward, Reverse, Ping-pong
        public void StepDirection()
        {
            SetDirection((PlaybackDirection)(((int)direction + 1) % 3));
        }

        // kept for the old Reverse binding: steps the direction
        public void ToggleReverse() => StepDirection();

        public void SetDirection(PlaybackDirection newDirection)
        {
            lock (playbackStateLock)
            {
                direction = newDirection;

                // ping-pong carries on the way it's going
                if (newDirection != PlaybackDirection.PingPong)
                    isReversed = newDirection == PlaybackDirection.Reverse;

                SetAnchorFrame(playFrame);
            }

            LogMan.LogTemp("Direction: " + (newDirection == PlaybackDirection.PingPong ? "Ping-pong" : newDirection.ToString()));

            onReverseStateChanged?.Invoke(newDirection != PlaybackDirection.Forward);
            onDirectionChanged?.Invoke(newDirection);
        }

        public PlaybackDirection Direction => direction;

        // --- loop range ---

        public Vector2Int LoopRange => new Vector2Int(loopStart, loopEnd);

        public bool HasLoopRange => loopStart > 0 && loopEnd >= loopStart;

        // the range starts at this frame; it ends at the last frame unless an end after it is already set
        public void SetLoopStart(int frame)
        {
            int start = Mathf.Clamp(frame, 1, Math.Max(1, FrameCount));
            int end = loopEnd >= start ? loopEnd : FrameCount;

            SetLoopRange(start, end);
        }

        // the range ends at this frame; it starts at frame 1 unless a start before it is already set
        public void SetLoopEnd(int frame)
        {
            int end = Mathf.Clamp(frame, 1, Math.Max(1, FrameCount));
            int start = loopStart > 0 && loopStart <= end ? loopStart : 1;

            SetLoopRange(start, end);
        }

        public void ClearLoopRange() => SetLoopRange(0, 0);

        // (0, 0) clears it
        public void SetLoopRange(int start, int end)
        {
            LoadLoopRange(start, end);

            LogMan.LogTemp(HasLoopRange ? $"Loop range: {loopStart} to {loopEnd}" : "Loop range: all frames");
        }

        // a loaded file's own, without the message: Load has one for the whole file
        public void LoadLoopRange(int start, int end)
        {
            loopVersion = ++lastLoopVersion;
            MoveLoopRange(start, end);
        }

        // a frame inserted before the range moves it on; one inserted inside it makes it longer
        private void ActionOnFrameInserted(int frameNumber)
        {
            if (!HasLoopRange) return;

            if (frameNumber <= loopStart) MoveLoopRange(loopStart + 1, loopEnd + 1);
            else if (frameNumber <= loopEnd) MoveLoopRange(loopStart, loopEnd + 1);
        }

        // a frame removed before the range moves it back; one removed inside it makes it shorter, and the range goes
        // when its last frame does
        private void ActionOnFrameRemoved(int frameNumber)
        {
            if (!HasLoopRange) return;

            if (frameNumber < loopStart) MoveLoopRange(loopStart - 1, loopEnd - 1);
            else if (frameNumber <= loopEnd) MoveLoopRange(loopStart, loopEnd - 1);
        }

        // frames that went another way (Delete all, Undo, a recording that shortened them): the range never reaches past
        // the last frame, so it never plays or saves frames that aren't there
        private void FitLoopRange()
        {
            int count = FrameCount;
            if (count == fittedFrameCount) return;

            fittedFrameCount = count;
            if (!HasLoopRange || count == 0 || loopEnd <= count) return;

            MoveLoopRange(loopStart > count ? 0 : loopStart, loopStart > count ? 0 : count);
        }

        int fittedFrameCount;

        // still the range that was picked: only the frames changed
        private void MoveLoopRange(int start, int end)
        {
            if (start <= 0 || end < start)
            {
                start = 0;
                end = 0;
            }

            loopStart = start;
            loopEnd = end;
            onLoopRangeChanged?.Invoke(LoopRange);
        }

        sealed class LoopRangeState
        {
            public Vector2Int Range;
            public int Version;
        }

        // the loop range, which moves and shrinks with its frames, goes back with them
        public object CaptureForUndo(UndoKind kind) =>
            kind == UndoKind.Sound ? null : new LoopRangeState { Range = LoopRange, Version = loopVersion };

        public void RestoreFromUndo(object state, UndoKind kind)
        {
            var kept = (LoopRangeState)state;

            // one picked since then stays, except that a file's own goes when the file does
            if (kind != UndoKind.Load && kept.Version != loopVersion) return;

            loopVersion = kept.Version;
            if (kept.Range != LoopRange) MoveLoopRange(kept.Range.x, kept.Range.y);
        }

        // the count-in before a recording started by Play or Now, in beats (0 for none)
        public void SetCountInBeats(int beats)
        {
            countInBeats = Math.Max(0, beats);
        }

        public int CountInBeats => countInBeats;

        public bool IsCountingIn => countInLeft > 0;

        // beats until the recording begins, 0 when not counting in
        public int CountInLeft => countInLeft;

        public long PlayEpoch => playEpoch;

        public void ToggleLooping()
        {
            isLooped = !isLooped;

            onLoopStateChanged?.Invoke(isLooped);
        }

        // clock thread
        private void HandleBeat(ClockBeat beat)
        {
            lock (playbackStateLock)
            {
                if (playbackState != PlaybackState.Playing || beat.Epoch != playEpoch) return;

                // counting in: these beats play nothing. On the last one the clock restarts at this beat's moment,
                // so Start goes out with the recording's first beat and the beats carry on evenly
                if (isCountingIn)
                {
                    if (beat.Beat < countInBeats)
                    {
                        countInLeft = (int)(countInBeats - beat.Beat);
                        return;
                    }

                    isCountingIn = false;
                    isCountInFinishing = true;
                    countInLeft = 0;
                    SetPlayEpoch(clockEngine.Restart(ClockTransport.Start, beat.Timestamp));
                    return;
                }

                // beat 0 is the restart that started (or resumed) playback: play the current frame
                if (beat.Beat == 0)
                {
                    if (isCountInFinishing)
                    {
                        isCountInFinishing = false;

                        if (isArmedForStart)
                            BeginRecording(armedMode, armedLength, 0, anchorFrame, 0, beat.Timestamp, false);
                    }

                    PlayCurrentFrame(0);
                }
                else
                {
                    // events the clock couldn't step to before the beat (a pulse late when following clock) still play,
                    // before the next frame
                    PlayDueEvents(long.MaxValue);

                    if (isRecording && recordLength > 0 && beat.Beat - recordStartBeat >= recordLength)
                        EndRecording(beat.Beat * clockEngine.TicksPerBeat);

                    AdvancePlayback(beat.Beat * clockEngine.TicksPerBeat);
                }
            }
        }

        // clock thread
        private void HandleTick(ClockTick tick)
        {
            lock (playbackStateLock)
            {
                if (playbackState != PlaybackState.Playing || tick.Epoch != playEpoch) return;

                PlayDueEvents(tick.Tick - playingFrameTick);
            }
        }

        // clock thread: transport from the clock source while following external clock.
        // Start plays from the current frame (or restarts from the anchor if already playing), Stop pauses,
        // Continue resumes, Song Position moves to the frame for that beat. The clock is already running,
        // so nothing here restarts it; the epoch says which beats belong to this playback
        private void HandleExternalTransport(ClockTransport transport, long epoch, int songBeat)
        {
            lock (playbackStateLock)
            {
                switch (transport)
                {
                    case ClockTransport.Start:
                        EndRecording(TickNow());

                        int startFrame = playbackState == PlaybackState.Playing ? anchorFrame : frameManager.GetCurrentFrameNumber();
                        SetOffForwards();
                        SetStartFrame(startFrame);
                        SetPlayFrame(startFrame);
                        SetPlaybackState(PlaybackState.Playing);
                        SetPlayEpoch(epoch);

                        // the first pulse after Start is frame 1's tick 0
                        if (isArmedForStart)
                            BeginRecording(armedMode, armedLength, 0, anchorFrame, 0, Stopwatch.GetTimestamp(), false);
                        break;

                    case ClockTransport.Continue:
                        bool isStarting = playbackState != PlaybackState.Playing;

                        // carries on from the sequencer's position: where it paused, or where a Song Position put it
                        if (isStarting && playbackState != PlaybackState.Paused)
                        {
                            SetStartFrame(playFrame);
                        }

                        SetPlaybackState(PlaybackState.Playing);
                        SetPlayEpoch(epoch);

                        // part way through a beat if that's where the source paused
                        if (isStarting && isArmedForStart)
                        {
                            long now = Stopwatch.GetTimestamp();
                            long tick = PlaybackTickAt(now);
                            long beat = tick / clockEngine.TicksPerBeat;

                            BeginRecording(armedMode, armedLength, beat, playFrame, (int)(tick - beat * clockEngine.TicksPerBeat), now, false);
                        }
                        break;

                    case ClockTransport.Stop:
                        if (playbackState == PlaybackState.Playing)
                        {
                            pausedFrame = playFrame;
                            SetPlaybackState(PlaybackState.Paused);
                        }
                        break;

                    case ClockTransport.SongPosition:
                        EndRecording(TickNow());

                        SetPlayFrame(songBeat + 1);

                        if (playbackState != PlaybackState.Playing)
                            SetOutFrom(songBeat + 1);

                        SetPlayEpoch(epoch);
                        break;
                }
            }
        }

        private void StartPlayback(ClockTransport transport)
        {
            SetPlaybackState(PlaybackState.Playing);
            SetPlayEpoch(clockEngine.Restart(transport));
        }

        // playback carries on in this epoch of the clock; a new one counts its beats from 0
        private void SetPlayEpoch(long epoch)
        {
            if (playEpoch == epoch) return;

            playEpoch = epoch;
            playingFrameTick = 0;
            isEpochPlayed = false;
        }

        // --- recording ---

        // the published recording: a new instance when one starts and when it ends; null before the first
        public RecordingSession RecordingSession => recordingSession;

        // the next start of the transport (Play from stopped or paused, or the clock source starting or carrying on)
        // begins a recording
        public void ArmRecording(RecordMode mode, int lengthBeats)
        {
            lock (playbackStateLock)
            {
                isArmedForStart = true;
                armedMode = mode;
                armedLength = lengthBeats;
            }
        }

        public void DisarmRecording()
        {
            lock (playbackStateLock)
            {
                isArmedForStart = false;

                // a count-in was for the recording: nothing has played, so nothing starts after it
                if (isCountingIn) SetPlaybackState(PlaybackState.Reset);
            }
        }

        // starts recording at a moment (a touch on the Tempera, or now). When playing it punches in at that moment;
        // otherwise playback starts from the given frame, with the clock's tick 0 at that moment. Null when the clock
        // thread is only about to play the beat that moment is in, so its frame isn't known yet: ask again shortly
        public RecordingSession StartRecordingAt(RecordMode mode, int lengthBeats, long timestamp, int currentFrame)
        {
            lock (playbackStateLock)
            {
                bool isPlaying = playbackState == PlaybackState.Playing;
                int ticksPerBeat = clockEngine.TicksPerBeat;
                long tick = isPlaying ? PlaybackTickAt(timestamp) : 0;
                long beat = tick / ticksPerBeat;

                if (isPlaying && beat > LastBeat) return null;

                isArmedForStart = false;
                EndRecording(TickNow());

                if (isPlaying)
                {
                    int frame = TryGetFrameAtBeat(playEpoch, beat, out int beatFrame) ? beatFrame : playFrame;

                    // a punch-in, unless playback is still waiting for its first beat (following clock)
                    BeginRecording(mode, lengthBeats, beat, frame, (int)(tick - beat * ticksPerBeat), timestamp, isEpochPlayed);
                }
                else
                {
                    SetOffForwards();
                    SetStartFrame(currentFrame);
                    SetPlayFrame(currentFrame);
                    SetPlaybackState(PlaybackState.Playing);
                    SetPlayEpoch(clockEngine.Restart(ClockTransport.Start, timestamp));

                    BeginRecording(mode, lengthBeats, 0, anchorFrame, 0, timestamp, false);
                }

                return recordingSession;
            }
        }

        public void StopRecording()
        {
            lock (playbackStateLock)
            {
                EndRecording(TickNow());
            }
        }

        // What's been played on the Tempera and is recorded later than now (null for nothing). A beat's frame is sent with
        // it, and the frame's own events before it, in the same cell, aren't sent: either would take it off the Tempera
        public void SetPlayedAhead(PlayedEvent[] events)
        {
            lock (playbackStateLock)
            {
                playedAhead = events;
            }
        }

        private ulong[] WithPlayedAhead(ulong[] startGroups, long frameTick)
        {
            if (playedAhead == null) return startGroups;

            ulong[] groups = (ulong[])startGroups.Clone();

            foreach (PlayedEvent played in playedAhead)
            {
                if (played.Tick >= frameTick) played.Event.ApplyTo(groups);
            }

            return groups;
        }

        // an event of the frame's own that comes before one played in the same cell already
        private bool IsPlayedOver(FrameEvent frameEvent)
        {
            if (playedAhead == null || !frameEvent.IsCellChange) return false;

            foreach (PlayedEvent played in playedAhead)
            {
                if (played.Event.Cell == frameEvent.Cell && played.Tick >= playingFrameTick + frameEvent.Tick) return true;
            }

            return false;
        }

        // the frame a recent beat of an epoch played
        public bool TryGetFrameAtBeat(long epoch, long beat, out int frame)
        {
            lock (historyLock)
            {
                int index = (int)(beat % BeatHistorySize);
                bool isKnown = historyEpochs[index] == epoch && historyBeats[index] == beat;

                frame = isKnown ? historyFrames[index] : 0;
                return isKnown;
            }
        }

        public int PlayFrame => playFrame;

        private bool IsRecordingReplace => isRecording && recordMode == RecordMode.Replace;

        // the tick of this playback a moment falls on, or the start of the beat being played if the clock can't say
        private long PlaybackTickAt(long timestamp)
        {
            bool isKnown = clockEngine.TryGetTickAt(timestamp, out long epoch, out long tick) && epoch == playEpoch && tick >= 0;

            return isKnown ? tick : LastBeat * clockEngine.TicksPerBeat;
        }

        // the latest beat played in this playback's epoch
        private long LastBeat => playingFrameTick / Math.Max(1, clockEngine.TicksPerBeat);

        private long TickNow()
        {
            return clockEngine.TryGetTickAt(Stopwatch.GetTimestamp(), out long epoch, out long tick) && epoch == playEpoch
                ? tick
                : long.MaxValue;
        }

        private void BeginRecording(RecordMode mode, int lengthBeats, long startBeat, int startFrame, int startTick, long timestamp,
            bool isPunchIn)
        {
            isArmedForStart = false;
            isRecording = true;
            recordMode = mode;
            recordStartBeat = startBeat;
            recordLength = lengthBeats;

            recordingSession = new RecordingSession(++lastSessionId, mode, playEpoch, startBeat, startFrame, startTick,
                timestamp, isPunchIn, lengthBeats);

            // the Tempera is played live while a Replace recording runs
            if (mode == RecordMode.Replace) ReleaseNotes();
        }

        private void EndRecording(long endTick)
        {
            if (!isRecording) return;

            isRecording = false;
            recordingSession = recordingSession.Ended(endTick);

            // nothing's waiting for its beat any more: the next frame is sent as it is
            playedAhead = null;
        }

        private void RememberBeat(long beat, int frame)
        {
            lock (historyLock)
            {
                int index = (int)(beat % BeatHistorySize);
                historyEpochs[index] = playEpoch;
                historyBeats[index] = beat;
                historyFrames[index] = frame;
            }
        }

        // it stays on the last frame it played, and Stop goes back from there
        private void FinishPlayback()
        {
            hasFinished = true;
            isPlaybackFinished = true;
            SetPlaybackState(EndedState);
            clockEngine.SendTransport(ClockTransport.Stop);
        }

        // read on the clock thread by the transform manager, so it's always current
        public PlaybackState State => playbackState;

        // sends the frame's start groups, then any events on its first tick, and asks the clock for the next event.
        // A Replace recording sends nothing: the frame is being recorded from the Tempera
        private void PlayCurrentFrame(long frameTick)
        {
            playingFrameTick = frameTick;
            isEpochPlayed = true;
            nextEventIndex = 0;
            RememberBeat(frameTick / clockEngine.TicksPerBeat, playFrame);

            if (IsRecordingReplace)
            {
                playingFrame = null;
                return;
            }

            FrameSnapshot[] sequence = frameManager.PublishedSequence;
            int index = Mathf.Clamp(playFrame, 1, sequence.Length) - 1;
            FrameSnapshot frame = sequence[index];
            ulong[] startGroups = WithPlayedAhead(frame.StartGroups, frameTick);

            outputScheduler.EnqueueFrame(startGroups);
            CorrectSoundingNotes(sequence, index);
            CorrectSound(sequence, index);

            playingFrame = frame;

            if (!frame.HasEvents) return;

            playingGroups = (ulong[])startGroups.Clone();
            PlayDueEvents(0);
        }

        // plays the current frame's events up to this tick into its beat
        private void PlayDueEvents(long tickInFrame)
        {
            // a Replace recording punched in part way through this frame: the rest of it is recorded instead
            if (playingFrame == null || IsRecordingReplace) return;

            FrameEvent[] events = playingFrame.Events;
            int firstIndex = nextEventIndex;

            while (nextEventIndex < events.Length && events[nextEventIndex].Tick <= tickInFrame)
            {
                FrameEvent frameEvent = events[nextEventIndex++];

                if (IsPlayedOver(frameEvent)) continue;

                SendEvent(frameEvent);
                frameEvent.ApplyTo(playingGroups);
            }

            if (nextEventIndex > firstIndex)
            {
                pendingView = new PlaybackView(playFrame, (ulong[])playingGroups.Clone(), GetCoveredNow());
            }

            if (nextEventIndex < events.Length)
            {
                clockEngine.ScheduleTick(playingFrameTick + events[nextEventIndex].Tick);
            }
        }

        // the frame's covered emitters, but for those in cells its events have changed since its beat began
        private CoveredEmitters GetCoveredNow()
        {
            return playingFrame.Covered.Without(EmitterUtils.GetChangedCells(playingFrame.StartGroups, playingGroups), playingGroups);
        }

        private void SendEvent(FrameEvent frameEvent)
        {
            switch (frameEvent.Type)
            {
                case FrameEventType.Select:
                    outputScheduler.EnqueueSelectEmitter(frameEvent.EmitterId);
                    break;

                case FrameEventType.Place:
                    outputScheduler.EnqueueAddEmitter(frameEvent.EmitterId, frameEvent.Cell);
                    break;

                case FrameEventType.Remove:
                    outputScheduler.EnqueueRemoveEmitter(frameEvent.Cell);
                    break;

                case FrameEventType.ClearAll:
                    outputScheduler.EnqueueClearAll();
                    break;

                case FrameEventType.NoteOn:
                    ForgetReplacedOutput();
                    if (IsBitSet(liveNotes, NoteSlot(frameEvent))) break;
                    outputScheduler.EnqueueNoteOn(frameEvent.Channel, frameEvent.Note, frameEvent.Velocity, soundingOutput);
                    SetBit(soundingNotes, NoteSlot(frameEvent), true);
                    break;

                case FrameEventType.NoteOff:
                    ForgetReplacedOutput();
                    if (!IsBitSet(soundingNotes, NoteSlot(frameEvent))) break;
                    outputScheduler.EnqueueNoteOff(frameEvent.Channel, frameEvent.Note, soundingOutput);
                    SetBit(soundingNotes, NoteSlot(frameEvent), false);
                    break;

                case FrameEventType.Control:
                    // being moved by hand, and recorded over this
                    if (soundParameters != null && soundParameters.IsMovedByHand(frameEvent.ControlNumber)) break;
                    if (soundParameters != null) soundParameters.ReleaseLiveValue(frameEvent.ControlNumber);
                    outputScheduler.EnqueueControlChangeIfChanged(frameEvent.ControlNumber, frameEvent.Value);
                    break;
            }
        }

        // sends the sound values that should be in effect at the start of this frame (those some frame changes), where
        // the device doesn't have them already: a slider moved during playback, else the frames before it in order, else the
        // Sound page's own value. One the frame itself changes on its first tick is left to that event, so it doesn't jump
        // to the old value first
        private void CorrectSound(FrameSnapshot[] sequence, int index)
        {
            soundState.MoveTo(sequence, index, includeFrame: false);

            if (soundState.AutomatedCount == 0) return;

            FrameEvent[] events = sequence[index].Events;
            MarkSetAtStart(events, true);

            int[] baseValues = soundParameters != null ? soundParameters.PublishedBaseByControl : null;

            for (int i = 0; i < soundState.AutomatedCount; i++)
            {
                int controlNumber = soundState.AutomatedControl(i);
                if (isSetAtStart[controlNumber]) continue;

                int value = soundParameters != null ? soundParameters.HeldLiveValue(controlNumber) : -1;
                if (value < 0) value = soundState.ValueOf(controlNumber, baseValues);
                if (value >= 0) outputScheduler.EnqueueControlChangeIfChanged(controlNumber, value);
            }

            MarkSetAtStart(events, false);
        }

        // the CCs a frame changes on its first tick (events are in tick order)
        private void MarkSetAtStart(FrameEvent[] events, bool isSet)
        {
            foreach (FrameEvent frameEvent in events)
            {
                if (frameEvent.Tick > 0) break;
                if (frameEvent.IsControl) isSetAtStart[frameEvent.ControlNumber & 127] = isSet;
            }
        }

        // an Out device chosen since the last note has none of the notes turned on before (they were ended on the old
        // one), so the next frame turns on those it still holds
        private void ForgetReplacedOutput()
        {
            int output = outputScheduler.OutputNumber;
            if (output == soundingOutput) return;

            soundingOutput = output;
            Array.Clear(soundingNotes, 0, soundingNotes.Length);
        }

        // turns off the notes that shouldn't be sounding at the start of this frame and turns on those that should
        private void CorrectSoundingNotes(FrameSnapshot[] sequence, int index)
        {
            ForgetReplacedOutput();

            if (!ReferenceEquals(sequence, heldSequence) || index < heldIndex)
            {
                Array.Clear(heldNotes, 0, heldNotes.Length);
                heldSequence = sequence;
                heldIndex = 0;
            }

            for (; heldIndex < index; heldIndex++)
            {
                foreach (FrameEvent frameEvent in sequence[heldIndex].Events)
                {
                    if (!frameEvent.IsNote) continue;

                    int slot = NoteSlot(frameEvent);
                    bool isOn = frameEvent.Type == FrameEventType.NoteOn;

                    SetBit(heldNotes, slot, isOn);
                    if (isOn) heldVelocities[slot] = (byte)frameEvent.Velocity;
                }
            }

            ulong[] live = liveNotes;

            for (int word = 0; word < soundingNotes.Length; word++)
            {
                ulong toStop = soundingNotes[word] & ~heldNotes[word];
                ulong toStart = heldNotes[word] & ~soundingNotes[word] & ~live[word];
                ulong started = toStart;

                for (int bit = 0; (toStop | toStart) != 0 && bit < 64; bit++)
                {
                    ulong mask = 1UL << bit;
                    int slot = word * 64 + bit;

                    if ((toStop & mask) != 0) outputScheduler.EnqueueNoteOff(slot >> 7, slot & 127, soundingOutput);
                    else if ((toStart & mask) != 0) outputScheduler.EnqueueNoteOn(slot >> 7, slot & 127, heldVelocities[slot], soundingOutput);

                    toStop &= ~mask;
                    toStart &= ~mask;
                }

                soundingNotes[word] = (soundingNotes[word] & heldNotes[word]) | started;
            }
        }

        // any thread, for display: whether any note the sequencer turned on is still sounding
        public bool HasSoundingNotes
        {
            get
            {
                for (int word = 0; word < soundingNotes.Length; word++)
                {
                    if (Volatile.Read(ref soundingNotes[word]) != 0) return true;
                }
                return false;
            }
        }

        // any thread: the notes held on the Tempera now (channel * 128 + note bits); the array mustn't change afterwards
        public void SetLiveNotes(ulong[] notes)
        {
            liveNotes = notes;
        }

        private static bool IsBitSet(ulong[] bits, int slot) => (bits[slot >> 6] & (1UL << (slot & 63))) != 0;

        // turns off every note the sequencer turned on
        private void ReleaseNotes()
        {
            ForgetReplacedOutput();

            for (int word = 0; word < soundingNotes.Length; word++)
            {
                ulong sounding = soundingNotes[word];

                for (int bit = 0; sounding != 0 && bit < 64; bit++)
                {
                    if ((sounding & (1UL << bit)) == 0) continue;

                    int slot = word * 64 + bit;
                    outputScheduler.EnqueueNoteOff(slot >> 7, slot & 127, soundingOutput);
                    sounding &= ~(1UL << bit);
                }

                soundingNotes[word] = 0;
            }
        }

        private static int NoteSlot(FrameEvent frameEvent) => (frameEvent.Channel & 15) * 128 + (frameEvent.Note & 127);

        private static void SetBit(ulong[] bits, int slot, bool isSet)
        {
            if (isSet) bits[slot >> 6] |= 1UL << (slot & 63);
            else bits[slot >> 6] &= ~(1UL << (slot & 63));
        }

        private int FrameCount => frameManager.PublishedSequence.Length;

        private void SetAnchorFrame(int frame)
        {
            anchorFrame = Mathf.Clamp(frame, 1, FrameCount);
        }

        // where playback starts from, so where Stop and Loop go back to
        private void SetStartFrame(int frame)
        {
            SetAnchorFrame(frame);
            returnFrame = anchorFrame;
        }

        // a Replace recording can run past the last frame; the recorder adds the frames
        private void SetPlayFrame(int frame, bool isPastEndAllowed = false)
        {
            playFrame = isPastEndAllowed ? Math.Max(1, frame) : Mathf.Clamp(frame, 1, FrameCount);
            isNewPlayFrame = true;
        }

        private void SetPlaybackState(PlaybackState state, bool isQuiet = false)
        {
            if (playbackState != state)
            {
                playbackState = state;
                immediateManager.SetPlaybackState(state);

                if (state == PlaybackState.Playing) hasFinished = false;

                // a frame's remaining events don't carry over a pause or stop, nor do notes, a recording or a
                // count-in (the recording stays armed)
                if (state != PlaybackState.Playing)
                {
                    isCountingIn = false;
                    isCountInFinishing = false;
                    countInLeft = 0;
                    playingFrame = null;
                    ReleaseNotes();
                    EndRecording(TickNow());
                }

                isStateQuiet = isQuiet;
                isPlaybackStateChanged = true;
            }
        }

        private void AdvancePlayback(long frameTick)
        {
            if (IsRecordingReplace)
            {
                SetPlayFrame(playFrame + 1, isPastEndAllowed: true);
                PlayCurrentFrame(frameTick);
                return;
            }

            int frameCount = FrameCount;

            // with Loop on, the loop range: inside it playback wraps (or turns, in ping-pong) at its ends, and from
            // outside it playback runs into it, or wraps into it at the end of the frames
            int rangeStart = Mathf.Clamp(loopStart, 1, frameCount);
            int rangeEnd = Mathf.Clamp(loopEnd, 1, frameCount);
            bool hasRange = isLooped && loopStart > 0 && loopEnd >= loopStart;
            bool isInRange = hasRange && playFrame >= rangeStart && playFrame <= rangeEnd;

            if (direction == PlaybackDirection.PingPong)
            {
                // from outside the range, turning at the first and last frames always leads into it
                int low = isInRange ? rangeStart : hasRange ? 1 : anchorFrame;
                AdvancePingPong(frameTick, low, isInRange ? rangeEnd : frameCount);
                return;
            }

            int nextFrame = playFrame + (isReversed ? -1 : 1);

            if (hasRange)
            {
                int low = isInRange ? rangeStart : 1;
                int high = isInRange ? rangeEnd : frameCount;

                if (nextFrame > high || nextFrame < low)
                {
                    // looping over a single frame stops playback, as without a range
                    if (rangeStart == rangeEnd)
                    {
                        FinishPlayback();
                        return;
                    }

                    nextFrame = isReversed ? rangeEnd : rangeStart;
                }

                SetPlayFrame(nextFrame);
                PlayCurrentFrame(frameTick);
                return;
            }

            bool reachedEnd = isReversed ? nextFrame < 1 : nextFrame > frameCount;

            if (reachedEnd)
            {
                if (isLooped)
                {
                    // check anchor frame isn't the same as final frame, prevents looping over single frame
                    // no emitter data would be sent anyway and static playback could be confusing
                    if (frameCount == 1 || (isReversed ? anchorFrame == 1 : anchorFrame == frameCount))
                    {
                        FinishPlayback();
                        return;
                    }
                    SetPlayFrame(anchorFrame);
                }
                else
                {
                    FinishPlayback();
                    return;
                }
            }
            else
            {
                SetPlayFrame(nextFrame);
            }

            PlayCurrentFrame(frameTick);
        }

        // ping-pong always sets off forwards when playback starts, however it's started
        private void SetOffForwards()
        {
            if (direction == PlaybackDirection.PingPong) isReversed = false;
        }

        // goes forwards to high, then back to low without playing either end twice; with Loop off it stops back at low
        private void AdvancePingPong(long frameTick, int low, int high)
        {
            if (high <= low)
            {
                FinishPlayback();
                return;
            }

            int nextFrame = playFrame + (isReversed ? -1 : 1);

            if (!isReversed && nextFrame > high)
            {
                isReversed = true;
                nextFrame = playFrame - 1;
            }
            else if (isReversed && nextFrame < low)
            {
                if (!isLooped)
                {
                    FinishPlayback();
                    return;
                }

                isReversed = false;
                nextFrame = playFrame + 1;
            }

            SetPlayFrame(Mathf.Clamp(nextFrame, 1, FrameCount));
            PlayCurrentFrame(frameTick);
        }

        private void OnDisable()
        {
            clockEngine.OnBeat -= HandleBeat;
            clockEngine.OnTick -= HandleTick;
            clockEngine.OnExternalTransport -= HandleExternalTransport;
            frameManager.FrameInserted -= ActionOnFrameInserted;
            frameManager.FrameRemoved -= ActionOnFrameRemoved;
        }
    }
}
