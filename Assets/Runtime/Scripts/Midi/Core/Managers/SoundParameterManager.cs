using System;
using System.Collections.Generic;
using System.Threading;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Core
{
    // The Sound page: the Tempera's own parameters, sent as CCs on the MIDI channel (CC numbers from the Tempera
    // manual's MIDI page). The Tempera can't report its settings, so a parameter is unset (-1) until it's set here or
    // by a file; only set ones are sent, saved with the sequence and sent when it's loaded, so a file never overwrites
    // sounds it doesn't mention. A slider being dragged sends at most once a frame.
    //
    // Frame (SoundTarget): a change goes into the current frame (a Control event at its start) and lasts until a later
    // frame changes it; the frames before a frame decide what's in effect there (SoundState), else the sequence's own
    // value. Stepping between frames while stopped sends the values in effect there, so a frame sounds as it will play;
    // the sequencer does the same while playing. Only parameters some frame changes are sent that way. While playing, a
    // slider move changes no frame: it's heard until a frame sets that parameter itself, or playback stops.
    //
    // Rec moves: as Frame while stopped, but while playing a slider's move goes into the frames as they pass
    // (SoundMoveRecorder), from when it's taken (Press) until it's let go (Release). Meanwhile the sequencer leaves that
    // parameter to the hand. Not during a recording from the Tempera: moves are then only heard.
    //
    // Undo: a change to a frame is a step of the frames' own; one to the sequence's own values is a step that holds
    // just those (FrameManager.BeginSoundEdit).
    public class SoundParameterManager : MonoBehaviour, IUndoCompanion
    {
        public const int Unset = -1;
        const string LoadSendsPrefsKey = "SoundLoadSends";

        public enum Section { Emitters, Effects, Tracks }

        // how a shown value came about, for the sheet
        public enum ValueKind { Unset, Sequence, EarlierFrame, ThisFrame, Moving }

        public readonly struct Parameter
        {
            public readonly string Name;
            public readonly int ControlNumber;
            public readonly Section Section;

            // On / Off (0 / 127) rather than a slider: the damper
            public readonly bool IsSwitch;

            public Parameter(string name, int controlNumber, Section section, bool isSwitch = false)
            {
                Name = name;
                ControlNumber = controlNumber;
                Section = section;
                IsSwitch = isSwitch;
            }
        }

        public static readonly string[] ColourNames = { "Blue", "Red", "Yellow", "Green" };

        // each colour's 16 parameters, in the manual's order
        public static readonly string[] EmitterRowNames =
        {
            "Volume", "Length cell", "Length note", "Density", "Shape", "Shape attack", "Pan", "Tune spread",
            "Octave", "Relative X", "Relative Y", "Spray X", "Spray Y", "Tone width", "Tone centre", "FX send"
        };

        // CC for each colour's parameters, in EmitterRowNames order (Red and Green skip CCs used for other things)
        static readonly int[][] EmitterControls =
        {
            new[] { 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55 },
            new[] { 56, 57, 58, 59, 60, 61, 62, 63, 65, 67, 68, 69, 70, 72, 73, 75 },
            new[] { 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91 },
            new[] { 92, 93, 94, 95, 96, 97, 98, 99, 102, 103, 104, 105, 106, 107, 108, 109 }
        };

        public const int EmitterParameterCount = 64;
        public const int EffectParameterCount = 19;
        public const int FirstTrackIndex = EmitterParameterCount + EffectParameterCount;

        // the sheet's order: the Emitters section row by row (index = row * 4 + colour), then Effects (its left column,
        // then its right), then Tracks (track volumes, then modulator sizes)
        public static readonly Parameter[] Parameters = BuildParameters();

        public static int TrackVolumeIndex(int track) => FirstTrackIndex + track;

        public static int ModulatorIndex(int modulator) => FirstTrackIndex + 8 + modulator;

        // a row's name after its colour's: "volume" and "relative X", but "FX send"
        private static string AfterAnother(string name) =>
            char.IsUpper(name[1]) ? name : char.ToLowerInvariant(name[0]) + name.Substring(1);

        private static Parameter[] BuildParameters()
        {
            var list = new List<Parameter>();

            for (int row = 0; row < EmitterRowNames.Length; row++)
            {
                for (int colour = 0; colour < 4; colour++)
                {
                    list.Add(new Parameter($"{ColourNames[colour]} {AfterAnother(EmitterRowNames[row])}",
                        EmitterControls[colour][row], Section.Emitters));
                }
            }

            void Effect(string name, int cc, bool isSwitch = false) =>
                list.Add(new Parameter(name, cc, Section.Effects, isSwitch));

            Effect("Filter cutoff", 24);
            Effect("Filter resonance", 25);
            Effect("Reverb size", 17);
            Effect("Reverb colour", 18);
            Effect("Reverb mix", 19);
            Effect("Delay feedback", 20);
            Effect("Delay time", 21);
            Effect("Delay colour", 22);
            Effect("Delay mix", 23);
            Effect("Chorus depth", 26);
            Effect("Chorus speed", 27);
            Effect("Chorus flange", 28);
            Effect("Chorus mix", 29);
            Effect("Attack", 13);
            Effect("Decay", 14);
            Effect("Sustain", 15);
            Effect("Release", 16);
            Effect("Mod wheel", 1);
            Effect("Damper", 64, isSwitch: true);

            Debug.Assert(list.Count == FirstTrackIndex, "Sound parameters: the effects count is out of step");

            int[] trackVolumes = { 30, 31, 33, 34, 35, 36, 37, 39 };
            for (int track = 0; track < trackVolumes.Length; track++)
                list.Add(new Parameter($"Track {track + 1} volume", trackVolumes[track], Section.Tracks));

            for (int modulator = 0; modulator < 10; modulator++)
                list.Add(new Parameter($"Modulator {modulator + 1} size", 110 + modulator, Section.Tracks));

            return list.ToArray();
        }

        [SerializeField] MidiOutputScheduler outputScheduler;
        [SerializeField] FrameManager frameManager;

        // (index into Parameters, value 0–127 or Unset, ValueKind)
        [SerializeField] UnityEvent<int, int, int> onParameterShown = new UnityEvent<int, int, int>();

        // the last change ("Filter cutoff", "88"; both empty when there's none to show), how many of the sequence's own values
        // are set, and out of how many, for the display
        [SerializeField] UnityEvent<string, string, int, int> onSummaryChanged = new UnityEvent<string, string, int, int>();

        [SerializeField] UnityEvent<bool> onLoadSendsChanged = new UnityEvent<bool>();

        // (changes go into frames, the current frame number)
        [SerializeField] UnityEvent<bool, int> onPerFrameChanged = new UnityEvent<bool, int>();

        // the sequence's own values
        readonly int[] values = new int[Parameters.Length];
        readonly bool[] isSendPending = new bool[Parameters.Length];

        // the values a slider was dragged to while playing, unless they're the sequence's own: to be sent
        readonly int[] liveValues = new int[Parameters.Length];

        // the same by CC, in effect over what the frames before set. The clock thread lets one go when a frame sets it
        readonly int[] heldLiveValues = NewByControl();

        // what the sheet shows now
        readonly int[] shownValues = new int[Parameters.Length];
        readonly int[] shownKinds = new int[Parameters.Length];

        readonly SoundState frameState = new SoundState();
        readonly bool[] isSetInFrame = new bool[SoundState.ControlCount];
        readonly int[] frameOwnValues = new int[SoundState.ControlCount];
        readonly bool[] wasAutomated = new bool[SoundState.ControlCount];
        FrameSnapshot[] checkedSequence;

        volatile int[] publishedBaseByControl = NewByControl();

        bool isLoadSending;
        SoundTarget target;
        bool isPlaying;
        bool isApplyPending;
        int currentFrameNumber = 1;

        // the slider held, -1 for none; and whether its move is over though it's still held, as playback has ended
        int pressedIndex = Unset;
        bool isPressSpent;
        bool isNotKeptSaid;

        SoundMoveRecorder moves;

        // the CC being moved, read by the sequencer
        volatile int movedControl = Unset;

        string lastName = "";
        string lastValue = "";

        private void Awake()
        {
            for (int i = 0; i < values.Length; i++)
            {
                values[i] = Unset;
                liveValues[i] = Unset;
                shownValues[i] = int.MinValue;
            }

            isLoadSending = PlayerPrefs.GetInt(LoadSendsPrefsKey, 1) == 1;
            frameManager.AddUndoCompanion(this);

            moves = new SoundMoveRecorder(frameManager, FindAnyObjectByType<FrameSequenceManager>(),
                FindAnyObjectByType<ClockEngine>());
        }

        private void Start()
        {
            RefreshShown(force: true);

            onLoadSendsChanged?.Invoke(isLoadSending);
            onPerFrameChanged?.Invoke(isPerFrame, currentFrameNumber);
            RaiseSummary();
        }

        public SoundTarget Target => target;

        // changes go into frames, not into the sequence's own values
        private bool isPerFrame => target != SoundTarget.Sequence;

        // Rec moves chosen and playing: a move would be recorded
        public bool IsRecordingMoves => target == SoundTarget.Moves && isPlaying && !frameManager.IsTemperaRecording;

        // whether IsRecordingMoves may have changed
        public event Action RecordingMovesChanged;

        // a slider is moving this one into the frames, so what they had for it isn't played. From any thread
        public bool IsMovedByHand(int controlNumber) => movedControl == controlNumber;

        // whether a loaded file's canvas and values are sent to the Tempera
        public bool IsLoadSending => isLoadSending;

        public int CurrentFrameNumber => currentFrameNumber;

        // the sequence's own values by CC (-1 unset), for the sequencer on the clock thread; never changed in place
        public int[] PublishedBaseByControl => publishedBaseByControl;

        // the value a slider was moved to during playback, where that isn't the sequence's own, or -1. From any thread
        public int HeldLiveValue(int controlNumber) => Volatile.Read(ref heldLiveValues[controlNumber & 127]);

        // a frame has set this one itself
        public void ReleaseLiveValue(int controlNumber) => Volatile.Write(ref heldLiveValues[controlNumber & 127], Unset);

        // a slider moved (or the damper switched)
        public void SetValue(int index, int value)
        {
            if (index < 0 || index >= values.Length) return;

            // still held after the playback its move was for
            if (isPressSpent && index == pressedIndex)
            {
                ShowValue(index, shownValues[index], (ValueKind)shownKinds[index]);
                return;
            }

            value = Mathf.Clamp(value, 0, 127);
            Parameter parameter = Parameters[index];
            SetLastChange(index, value);

            if (isPerFrame && isPlaying)
            {
                if (IsRecordingMoves)
                {
                    RecordMove(index, value);
                }
                else
                {
                    // playback owns the frames' values: this is heard until a frame sets it, and kept nowhere
                    SetLiveValue(index, value);
                    ShowValue(index, value, ValueKind.Sequence);
                    if (target == SoundTarget.Moves) SayNotKept();
                }
            }
            else if (isPerFrame)
            {
                frameManager.SetCurrentFrameControl(parameter.ControlNumber, value);
                outputScheduler.EnqueueControlChangeIfChanged(parameter.ControlNumber, value);
            }
            else
            {
                if (values[index] == value) return;

                frameManager.BeginSoundEdit(parameter.Name);

                values[index] = value;
                isSendPending[index] = true;
                ReleaseLiveValue(parameter.ControlNumber);
                Publish();
                ShowValue(index, value, ValueKind.Sequence);
            }

            RaiseSummary();
        }

        // heard from now on, whatever the frames before have set
        private void SetLiveValue(int index, int value)
        {
            Volatile.Write(ref heldLiveValues[Parameters[index].ControlNumber & 127], value);
            liveValues[index] = value;
            isSendPending[index] = true;
        }

        // --- recording moves ---

        // a slider taken hold of, before it changes anything
        public void Press(int index)
        {
            Release();

            pressedIndex = index;
            isPressSpent = false;
            isNotKeptSaid = false;

            HoldMove();
        }

        public void Release()
        {
            EndMove();
            pressedIndex = Unset;
            isPressSpent = false;
        }

        // begins the move of the slider held, if it's to be recorded: held still, it replaces what goes by too. One that has
        // no value yet begins with its first
        private void HoldMove()
        {
            if (pressedIndex == Unset || isPressSpent || moves.IsMoving || !IsRecordingMoves) return;

            int value = shownValues[pressedIndex];
            if (value >= 0) BeginMove(pressedIndex, value);
        }

        private void BeginMove(int index, int value)
        {
            Parameter parameter = Parameters[index];

            // heard before the sequencer leaves it to the hand, so no value of the frames' comes between
            SetLiveValue(index, value);
            movedControl = parameter.ControlNumber;
            moves.Begin(parameter.ControlNumber, value, parameter.Name);
            ShowValue(index, value, ValueKind.Moving);

            if (index == pressedIndex) LogMan.ShowTemp($"{parameter.Name} goes into the frames until you let go");
        }

        private void RecordMove(int index, int value)
        {
            bool isHeld = index == pressedIndex;

            if (!moves.IsMoving || moves.ControlNumber != Parameters[index].ControlNumber)
            {
                EndMove();
                BeginMove(index, value);
            }
            else
            {
                SetLiveValue(index, value);
                moves.SetValue(value);
                ShowValue(index, value, ValueKind.Moving);
            }

            // the damper, switched and not held
            if (!isHeld) EndMove();
        }

        private void EndMove()
        {
            if (!moves.IsMoving) return;

            moves.End();

            // the frames have it now, so they say what's in effect; the last value is still to be sent
            movedControl = Unset;
            ReleaseLiveValue(moves.ControlNumber);
            RefreshShown(force: false);
        }

        // once for each slider held
        private void SayNotKept()
        {
            if (isNotKeptSaid) return;

            isNotKeptSaid = pressedIndex != Unset;
            LogMan.LogTemp("Sound moves aren't kept while recording from the Tempera");
        }

        // while playing: the move goes on, and the sliders follow what the frames change
        private void FollowPlayback()
        {
            if (!isPlaying || !isPerFrame) return;

            if (moves.IsMoving && !IsRecordingMoves) EndMove();

            HoldMove();
            moves.Advance();
            RefreshShown(force: false);
        }

        // "Filter cutoff" and "88", "Damper" and "On"
        private void SetLastChange(int index, int value)
        {
            Parameter parameter = Parameters[index];

            lastName = parameter.Name;
            lastValue = !parameter.IsSwitch ? value.ToString() : value >= 64 ? "On" : "Off";
        }

        private void ClearLastChange()
        {
            lastName = "";
            lastValue = "";
        }

        // switches an On / Off parameter (the damper)
        public void ToggleSwitch(int index)
        {
            if (index < 0 || index >= values.Length || !Parameters[index].IsSwitch) return;

            SetValue(index, shownValues[index] >= 64 ? 0 : 127);
        }

        public int GetValue(int index) => index >= 0 && index < values.Length ? values[index] : Unset;

        // a slider right-clicked: forgets the sequence's value, or where changes go into frames, this frame's change to it
        public void UnsetValue(int index)
        {
            if (index < 0 || index >= values.Length) return;

            Parameter parameter = Parameters[index];

            // it happens on the press itself, so it's not left to the press being noticed first to be an undo step of its own
            frameManager.MarkUndoStep();

            if (isPerFrame)
            {
                if (isPlaying)
                {
                    LogMan.LogTemp("Stop playback to change a frame's sound");
                    return;
                }

                if (!frameManager.RemoveCurrentFrameControl(parameter.ControlNumber))
                {
                    LogMan.LogTemp($"Frame {currentFrameNumber} doesn't change {parameter.Name}");
                    return;
                }

                ClearLastChange();
                LogMan.LogTemp($"{parameter.Name} unset in frame {currentFrameNumber}");
                RaiseSummary();
                return;
            }

            if (values[index] == Unset) return;

            frameManager.BeginSoundEdit(parameter.Name);

            values[index] = Unset;
            isSendPending[index] = false;
            ClearLastChange();
            Publish();
            RefreshShown(force: false);

            LogMan.LogTemp($"{parameter.Name} unset");
            RaiseSummary();
        }

        private void Update()
        {
            FollowPlayback();

            for (int i = 0; i < values.Length; i++)
            {
                if (!isSendPending[i]) continue;

                isSendPending[i] = false;

                int value = liveValues[i] != Unset ? liveValues[i] : values[i];
                liveValues[i] = Unset;

                if (value != Unset) outputScheduler.EnqueueControlChange(Parameters[i].ControlNumber, value);
            }

            if (isApplyPending)
            {
                isApplyPending = false;
                ApplyFrameSound();
            }

            if (isPlaying) ReturnUnautomated();
        }

        // --- following the frames ---

        public void ActionOnFrameChanged(FrameDetail detail)
        {
            currentFrameNumber = Mathf.Max(1, detail.FrameNumber);

            RefreshShown(force: false);
            if (isPerFrame) onPerFrameChanged?.Invoke(isPerFrame, currentFrameNumber);

            // the sequencer sends them while playing
            if (!isPlaying) isApplyPending = true;
        }

        public void ActionOnPlaybackStateChanged(PlaybackState state)
        {
            bool wasPlaying = isPlaying;
            isPlaying = state == PlaybackState.Playing;

            if (!isPlaying && moves.IsMoving)
            {
                EndMove();
                isPressSpent = true;
            }

            if (isPlaying != wasPlaying) ReleaseLiveValues();
            // a stopped frame has the values its beat ends with: once it plays, they'd come too soon
            isApplyPending = !isPlaying;
            if (isPlaying != wasPlaying) RecordingMovesChanged?.Invoke();
        }

        // what was moved during playback goes with it: the frames' and the sequence's own values are in effect again
        private void ReleaseLiveValues()
        {
            for (int controlNumber = 0; controlNumber < heldLiveValues.Length; controlNumber++)
            {
                if (HeldLiveValue(controlNumber) < 0) continue;

                ReleaseLiveValue(controlNumber);
                // so that one no frame changes goes back to the sequence's own value too (ApplyFrameSound)
                wasAutomated[controlNumber] = true;
            }

            if (isPerFrame) RefreshShown(force: false);
        }

        // sends the values in effect at the current frame for the parameters some frame changes, where the device
        // doesn't have them already
        private void ApplyFrameSound()
        {
            frameState.MoveTo(frameManager.PublishedSequence, currentFrameNumber - 1, includeFrame: true);

            int[] baseValues = publishedBaseByControl;

            for (int i = 0; i < frameState.AutomatedCount; i++)
            {
                int controlNumber = frameState.AutomatedControl(i);
                int value = frameState.ValueOf(controlNumber, baseValues);

                if (value >= 0) outputScheduler.EnqueueControlChangeIfChanged(controlNumber, value);
            }

            // a parameter no frame changes any more (an undo, Unset frame) goes back to the sequence's own value
            for (int controlNumber = 0; controlNumber < wasAutomated.Length; controlNumber++)
            {
                bool isAutomated = frameState.IsAutomated(controlNumber);

                if (wasAutomated[controlNumber] && !isAutomated && baseValues[controlNumber] >= 0)
                    outputScheduler.EnqueueControlChangeIfChanged(controlNumber, baseValues[controlNumber]);

                wasAutomated[controlNumber] = isAutomated;
            }
        }

        // while playing: a parameter that no frame changes any more (an undo, or taken out of every frame) goes back to the
        // sequence's own value. The sequencer only sends those that some frame changes
        private void ReturnUnautomated()
        {
            FrameSnapshot[] sequence = frameManager.PublishedSequence;
            if (ReferenceEquals(sequence, checkedSequence)) return;

            checkedSequence = sequence;
            frameState.MoveTo(sequence, 0, includeFrame: false);

            int[] baseValues = publishedBaseByControl;

            for (int controlNumber = 0; controlNumber < wasAutomated.Length; controlNumber++)
            {
                bool isAutomated = frameState.IsAutomated(controlNumber);

                if (wasAutomated[controlNumber] && !isAutomated && baseValues[controlNumber] >= 0 && HeldLiveValue(controlNumber) < 0)
                    outputScheduler.EnqueueControlChangeIfChanged(controlNumber, baseValues[controlNumber]);

                wasAutomated[controlNumber] = isAutomated;
            }
        }

        // --- the page's actions ---

        // sends every set value again (what's in effect at this frame), e.g. after the Tempera was switched on or
        // another canvas loaded
        public void SendAll()
        {
            frameState.MoveTo(frameManager.PublishedSequence, currentFrameNumber - 1, includeFrame: true);

            int count = 0;

            for (int i = 0; i < values.Length; i++)
            {
                int value = HeldLiveValue(Parameters[i].ControlNumber);
                if (value == Unset) value = frameState.ValueOf(Parameters[i].ControlNumber, publishedBaseByControl);
                if (value == Unset) continue;

                outputScheduler.EnqueueControlChange(Parameters[i].ControlNumber, value);
                isSendPending[i] = false;
                count++;
            }

            LogMan.LogTemp(count > 0 ? $"Sent {count} Sound value{(count == 1 ? "" : "s")}" : "Nothing set to send");
        }

        // Unset all, or where changes go into frames, Unset frame
        public void UnsetAllOrFrame()
        {
            if (!isPerFrame)
            {
                UnsetAll();
                return;
            }

            if (isPlaying)
            {
                LogMan.LogTemp("Stop playback to change a frame's sound");
                return;
            }

            if (!frameManager.ClearCurrentFrameControls())
            {
                LogMan.LogTemp($"Frame {currentFrameNumber} has no sound changes");
                return;
            }

            ClearLastChange();
            LogMan.LogTemp($"Sound changes taken out of frame {currentFrameNumber}");
            RaiseSummary();
        }

        // forgets the sequence's own values without sending anything: the Tempera keeps what it has
        public void UnsetAll()
        {
            if (Array.Exists(values, value => value != Unset)) frameManager.BeginSoundEdit("Unset all");

            for (int i = 0; i < values.Length; i++)
            {
                values[i] = Unset;
                isSendPending[i] = false;
            }

            ClearLastChange();
            Publish();
            RefreshShown(force: false);

            LogMan.LogTemp("Sound values unset");
            RaiseSummary();
        }

        public void ToggleLoadSends()
        {
            isLoadSending = !isLoadSending;

            PlayerPrefs.SetInt(LoadSendsPrefsKey, isLoadSending ? 1 : 0);
            PlayerPrefs.Save();

            LogMan.LogTemp(isLoadSending ? "Loading a file sends its canvas and Sound values" : "Loading a file doesn't send its canvas or Sound values");
            onLoadSendsChanged?.Invoke(isLoadSending);
        }

        public void SetTarget(SoundTarget newTarget)
        {
            if (target == newTarget) return;

            EndMove();
            target = newTarget;
            RefreshShown(force: false);

            LogMan.LogTemp(target switch
            {
                SoundTarget.Frame => $"Frame: changes go into frame {currentFrameNumber}",
                SoundTarget.Moves => isPlaying ? "Rec moves: move a slider" : "Rec moves: play, then move a slider",
                _ => "Sequence: changes are for the whole sequence"
            });

            onPerFrameChanged?.Invoke(isPerFrame, currentFrameNumber);
            RecordingMovesChanged?.Invoke();
        }

        // takes a parameter's changes out of every frame (Shift + right-click)
        public void UnsetInEveryFrame(int index)
        {
            if (index < 0 || index >= values.Length) return;

            if (!isPerFrame)
            {
                UnsetValue(index);
                return;
            }

            Parameter parameter = Parameters[index];

            if (frameManager.IsTemperaRecording)
            {
                LogMan.LogTemp("Stop recording to change the frames' sound");
                return;
            }

            if (!frameManager.RemoveControlEverywhere(parameter.ControlNumber, $"{parameter.Name} in every frame"))
            {
                LogMan.LogTemp($"No frame changes {parameter.Name}");
                return;
            }

            ReleaseLiveValue(parameter.ControlNumber);
            ClearLastChange();
            RefreshShown(force: false);
            LogMan.LogTemp($"{parameter.Name} unset in every frame");
            RaiseSummary();
        }

        // --- files ---

        // a loaded file's own parameters as (CC, value): they replace the set ones; CCs not on the page are ignored.
        // Comes straight after the file's frames, so with Load sends off nothing from the file is sent. Load's own message
        // counts them
        public void SetFromFile(List<Vector2Int> parameters)
        {
            for (int i = 0; i < values.Length; i++) values[i] = Unset;

            foreach (Vector2Int parameter in parameters)
            {
                int index = IndexOf(parameter.x);
                if (index >= 0) values[index] = Mathf.Clamp(parameter.y, 0, 127);
            }

            for (int i = 0; i < values.Length; i++) isSendPending[i] = isLoadSending && values[i] != Unset;

            if (!isLoadSending) isApplyPending = false;

            Publish();
            RefreshShown(force: false);

            ClearLastChange();
            RaiseSummary();
        }

        // --- undo (FrameManager) ---

        // the sequence's own values, for a step that changes just those. A loaded file's go back with the rest of what it
        // replaced (LoadedFileUndo)
        public object CaptureForUndo(UndoKind kind) => kind == UndoKind.Sound ? publishedBaseByControl : null;

        public void RestoreFromUndo(object state, UndoKind kind) => RestoreValues((int[])state, isSent: true);

        // the sequence's own values as they were (PublishedBaseByControl), sending those that change, or with isAll every one
        // that's set. One that goes back to unset isn't sent: the Tempera keeps what it has
        public void RestoreValues(int[] byControl, bool isSent, bool isAll = false)
        {
            int changedCount = 0;
            ClearLastChange();

            for (int i = 0; i < values.Length; i++)
            {
                int value = byControl[Parameters[i].ControlNumber & 127];
                bool isChanged = value != values[i];

                if (isChanged)
                {
                    values[i] = value;
                    isSendPending[i] = false;
                    ReleaseLiveValue(Parameters[i].ControlNumber);
                    changedCount++;

                    if (changedCount == 1 && value != Unset) SetLastChange(i, value);
                    else ClearLastChange();
                }

                if (isSent && value != Unset && (isChanged || isAll)) isSendPending[i] = true;
            }

            // after them, so that what the frames change is what's in effect at the frame showing
            isApplyPending = isSent && !isPlaying;

            Publish();
            RefreshShown(force: false);
            RaiseSummary();
        }

        // the set ones as (CC, value), for saving
        public List<Vector2Int> GetSetParameters()
        {
            var set = new List<Vector2Int>();

            for (int i = 0; i < values.Length; i++)
            {
                if (values[i] != Unset) set.Add(new Vector2Int(Parameters[i].ControlNumber, values[i]));
            }

            return set;
        }

        public static int IndexOf(int controlNumber)
        {
            for (int i = 0; i < Parameters.Length; i++)
            {
                if (Parameters[i].ControlNumber == controlNumber) return i;
            }

            return -1;
        }

        // --- showing ---

        // works out what each slider shows: the sequence's own values, or where changes go into frames, what's in effect at the
        // current frame and where it comes from
        private void RefreshShown(bool force)
        {
            if (isPerFrame) PrepareFrameValues();

            for (int i = 0; i < values.Length; i++)
            {
                int value = values[i];
                ValueKind kind = value == Unset ? ValueKind.Unset : ValueKind.Sequence;

                if (isPerFrame)
                {
                    int controlNumber = Parameters[i].ControlNumber;

                    int live = HeldLiveValue(controlNumber);

                    // a live value is let go when a frame sets that one, so it's what's in effect
                    if (live >= 0)
                    {
                        value = live;
                        kind = IsMovedByHand(controlNumber) ? ValueKind.Moving : ValueKind.Sequence;
                    }
                    else if (frameOwnValues[controlNumber] >= 0)
                    {
                        value = frameOwnValues[controlNumber];
                        kind = ValueKind.ThisFrame;
                    }
                    else if (frameState.FrameValue(controlNumber) >= 0)
                    {
                        value = frameState.FrameValue(controlNumber);
                        kind = ValueKind.EarlierFrame;
                    }

                    // set by this frame later in its beat
                    if (live < 0 && value != Unset && isSetInFrame[controlNumber]) kind = ValueKind.ThisFrame;
                }

                if (!force && shownValues[i] == value && shownKinds[i] == (int)kind) continue;

                ShowValue(i, value, kind);
            }
        }

        // what the current frame sets, and what those before it have; while playing, as far as its beat has got
        private void PrepareFrameValues()
        {
            FrameSnapshot[] sequence = frameManager.PublishedSequence;
            int lastTick = int.MaxValue;

            if (!isPlaying || !moves.TryGetPosition(out int frameNumber, out lastTick))
            {
                frameNumber = currentFrameNumber;
                lastTick = int.MaxValue;
            }

            int index = Mathf.Clamp(frameNumber - 1, 0, sequence.Length - 1);

            frameState.MoveTo(sequence, index, includeFrame: false);

            System.Array.Clear(isSetInFrame, 0, isSetInFrame.Length);
            for (int i = 0; i < frameOwnValues.Length; i++) frameOwnValues[i] = Unset;

            foreach (FrameEvent frameEvent in sequence[index].Events)
            {
                if (!frameEvent.IsControl) continue;

                isSetInFrame[frameEvent.ControlNumber & 127] = true;
                if (frameEvent.Tick <= lastTick) frameOwnValues[frameEvent.ControlNumber & 127] = frameEvent.Value;
            }
        }

        private void ShowValue(int index, int value, ValueKind kind)
        {
            shownValues[index] = value;
            shownKinds[index] = (int)kind;

            onParameterShown?.Invoke(index, value, (int)kind);
        }

        private void Publish()
        {
            int[] byControl = NewByControl();

            for (int i = 0; i < values.Length; i++)
            {
                if (values[i] != Unset) byControl[Parameters[i].ControlNumber] = values[i];
            }

            publishedBaseByControl = byControl;
        }

        private static int[] NewByControl()
        {
            var byControl = new int[SoundState.ControlCount];
            for (int i = 0; i < byControl.Length; i++) byControl[i] = Unset;
            return byControl;
        }

        private void RaiseSummary()
        {
            int count = 0;
            foreach (int value in values) if (value != Unset) count++;

            onSummaryChanged?.Invoke(lastName, lastValue, count, values.Length);
        }
    }
}
