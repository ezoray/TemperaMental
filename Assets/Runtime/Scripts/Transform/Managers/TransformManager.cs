using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Output;
using TemperaMental.Midi.Playbacks;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Transforms
{
    // Latched transforms run on the clock thread at each beat (while the sequencer isn't playing), so their
    // output is sent exactly on the beat. Each result is also queued for the main thread, which applies it to the
    // current frame (or records it) in Update. A frame's timed events are moved along with its emitters (Random drops
    // them when it changes the emitters), and so are the emitters covered by others (Overlap).
    // The transform services are shared between the clock thread and the main thread (button presses), so every
    // use of them is guarded by transformLock. UnityEvents are raised on the main thread only.
    public class TransformManager : MonoBehaviour
    {
        [Header("Order: Shift, Random, Flip, Rotate, Swap")]
        [SerializeField] List<TransformBaseService> transformServices;
        [SerializeField] FrameManager frameManager;
        [SerializeField] ClockEngine clockEngine;
        [SerializeField] MidiOutputScheduler outputScheduler;
        [SerializeField] FrameSequenceManager sequenceManager;

        RandomTransformService randomTransformService;
        ShiftTransformService shiftTransformService;

        readonly object transformLock = new object();

        TransformType currentTransformType;

        // for every transform, and remembered between runs. Written under transformLock
        TransformOverlap overlap;
        string overlapPrefsKey;

        // clock thread
        FrameSnapshot lastSeenPublished;
        FrameSnapshot lastBeatOutput;

        // results of latched transforms, from the clock thread to the main thread
        readonly ConcurrentQueue<FrameSnapshot> beatResults = new ConcurrentQueue<FrameSnapshot>();

        // result of an immediate (button press) transform, raised once the lock is released
        FrameSnapshot immediateResult;

        [SerializeField] UnityEvent<TransformType, TransformDetail> onTransformChanged;
        [SerializeField] UnityEvent<FrameSnapshot> onEmittersTransformed;
        [SerializeField] UnityEvent<TransformDirections, bool> onDirectionLatchStateChanged;
        [SerializeField] UnityEvent<TransformActiveEmitters> onTransformsReset;
        [SerializeField] UnityEvent<int> onTransformRateChanged;
        [SerializeField] UnityEvent<TransformType, TransformMode> onTransformModeChanged;

        public event Action<TransformOverlap> OverlapChanged;

        // Random's Up or Down has changed how many it adds or removes at a time
        public event Action RandomStepChanged;

        // another set of transforms repeats
        public event Action<int> RunningChanged;

        int running;

        private void Awake()
        {
            randomTransformService = (RandomTransformService)transformServices[(int)TransformType.Random];
            shiftTransformService = (ShiftTransformService)transformServices[(int)TransformType.Shift];
            currentTransformType = TransformType.Shift;

            overlapPrefsKey = ConfigRegistry.Transform.OverlapPrefsKey;
            overlap = (TransformOverlap)PlayerPrefs.GetInt(overlapPrefsKey, (int)ConfigRegistry.Transform.DefaultOverlap);
            if (!Enum.IsDefined(typeof(TransformOverlap), overlap)) overlap = ConfigRegistry.Transform.DefaultOverlap;
        }

        private void OnEnable()
        {
            foreach (var transformService in transformServices)
            {
                transformService.OnDirectionLatchStateChanged += ActionOnServiceDirectionLatchChanged;
                transformService.OnEmittersTransformed += ActionOnEmittersTransformed;
            }

            clockEngine.OnBeat += ActionOnClockBeat;
            frameManager.FramesRestored += DropBeatResults;
        }

        private void Start()
        {
            // fire initial state to subscribers (UI)
            TransformDetail transformDetail = GetCurrentTransformDetail();
            onTransformChanged?.Invoke(currentTransformType, transformDetail);
            onTransformRateChanged?.Invoke(transformDetail.Rate);
        }

        private void Update()
        {
            ApplyBeatResults();
        }

        // every result in order: when recording, each one becomes a new frame
        private void ApplyBeatResults()
        {
            if (beatResults.IsEmpty) return;

            frameManager.IsResultLatched = true;

            while (beatResults.TryDequeue(out FrameSnapshot result))
            {
                onEmittersTransformed?.Invoke(result);
            }

            frameManager.IsResultLatched = false;
        }

        // other frames have taken the place of those the results waiting were made from
        private void DropBeatResults()
        {
            // the lock, so that a beat being worked out is waited for, and dropped too
            lock (transformLock)
            {
                while (beatResults.TryDequeue(out _)) { }

                // nor does the next beat carry on from it
                lastBeatOutput = null;
            }
        }

        // unlatched: the results of its last beats still belong to the run, and what's latched next is another undo step
        private void EndLatchedRun()
        {
            ApplyBeatResults();
            frameManager.EndLatchedRun();
        }

        // clock thread
        private void ActionOnClockBeat(ClockBeat beat)
        {
            PlaybackState state = sequenceManager.State;

            if (state != PlaybackState.Stopped && state != PlaybackState.Reset)
            {
                lastSeenPublished = null;
                lastBeatOutput = null;
                return;
            }

            // until the result is in the queue: once the main thread has had the lock (to unlatch, or to drop the results),
            // nothing made from what was there before can still arrive
            lock (transformLock)
            {
                FrameSnapshot published = frameManager.PublishedCurrentFrame;

                if (published == null) return;

                // if the main thread hasn't published anything since the last beat (it may not have applied our last
                // result yet), carry on from that result so a slow frame doesn't repeat the same step
                FrameSnapshot input = published == lastSeenPublished && lastBeatOutput != null ? lastBeatOutput : published;
                lastSeenPublished = published;

                FrameSnapshot output = input;

                foreach (var transformService in transformServices)
                {
                    if (!transformService.IsLatched || !transformService.TickAndCheck()) continue;

                    output = transformService.TransformLatched(output, overlap);
                }

                if (output.HasSameContent(input))
                {
                    lastBeatOutput = input;
                    return;
                }

                lastBeatOutput = output;

                if (!outputScheduler.AreEditsHeld) outputScheduler.EnqueueFrame(output.StartGroups);
                beatResults.Enqueue(output);
            }
        }

        // beats until the next latched transform runs (1 = the next beat), or -1 if none will: nothing latched with a
        // rate and a direction, or the sequencer is playing (latched transforms run only while stopped)
        public int BeatsToNextTransform()
        {
            PlaybackState state = sequenceManager.State;
            if (state != PlaybackState.Stopped && state != PlaybackState.Reset) return -1;

            int soonest = -1;

            lock (transformLock)
            {
                foreach (var transformService in transformServices)
                {
                    int beats = transformService.BeatsToNextFire;
                    if (beats > 0 && (soonest < 0 || beats < soonest)) soonest = beats;
                }
            }

            return soonest;
        }

        // the transforms that repeat while stopped (latched, with a direction and a rate): a bit for each TransformType
        public int Running => running;

        // after anything that can change which do, all of it on the main thread
        private void CheckRunning()
        {
            int newRunning = 0;

            lock (transformLock)
            {
                for (int i = 0; i < transformServices.Count; i++)
                {
                    if (transformServices[i].BeatsToNextFire > 0) newRunning |= 1 << i;
                }
            }

            if (newRunning == running) return;

            running = newRunning;
            RunningChanged?.Invoke(running);
        }

        public void HandleDirectionChange(FrameSnapshot frame, int directionValue)
        {
            int step = RandomStep;

            lock (transformLock)
            {
                transformServices[(int)currentTransformType].HandleDirectionChange(frame, directionValue, overlap);
            }

            if (RandomStep != step) RandomStepChanged?.Invoke();
            CheckRunning();
            RaiseImmediateResult();
        }

        // how many emitters Random adds or removes at a time
        public int RandomStep => randomTransformService.TargetOffset;

        public void ToggleWrapping()
        {
            lock (transformLock)
            {
                shiftTransformService.ToggleWrap();
            }
        }

        public TransformOverlap Overlap => overlap;

        public void SetOverlap(TransformOverlap newOverlap)
        {
            if (newOverlap == overlap) return;

            lock (transformLock)
            {
                overlap = newOverlap;
            }

            PlayerPrefs.SetInt(overlapPrefsKey, (int)overlap);
            PlayerPrefs.Save();

            // what each does is in the options' tooltips
            LogMan.LogTemp($"Overlap: {overlap}");

            OverlapChanged?.Invoke(overlap);
        }

        public void ToggleLatching()
        {
            bool isLatched;

            lock (transformLock)
            {
                transformServices[(int)currentTransformType].ToggleLatch();
                isLatched = transformServices[(int)currentTransformType].IsLatched;
            }

            CheckRunning();
            if (!isLatched) EndLatchedRun();
        }

        public void SetTransformRate(int rate)
        {
            lock (transformLock)
            {
                transformServices[(int)currentTransformType].SetTransformRate(rate);
            }

            CheckRunning();
            onTransformRateChanged?.Invoke(rate);
        }

        // the Random slider sets a number of emitters
        public void RandomiseEmitters(FrameSnapshot frame, int targetCount)
        {
            FrameSnapshot result;

            lock (transformLock)
            {
                result = randomTransformService.SetEmitterCount(frame, targetCount, overlap);
            }

            onEmittersTransformed?.Invoke(result);
        }

        public void SelectEmitter(int emitterId)
        {
            lock (transformLock)
            {
                transformServices[(int)currentTransformType].SelectEmitter(emitterId);
            }
        }

        public void ChangeTransformMode(TransformType transformType)
        {
            TransformMode transformMode;

            lock (transformLock)
            {
                transformMode = transformServices[(int)transformType].ChangeTransformMode();
            }

            CheckRunning();
            onTransformModeChanged?.Invoke(transformType, transformMode);

            if (transformType == currentTransformType)
            {
                TransformDetail transformDetail = GetCurrentTransformDetail();
                onTransformChanged?.Invoke(transformType, transformDetail);
                onTransformRateChanged?.Invoke(transformDetail.Rate);
            }
        }

        // the Transform page's Mode button: Simple or Individual for the selected transform
        public void ChangeCurrentTransformMode() => ChangeTransformMode(currentTransformType);

        public void SetTransformType(TransformType transformType)
        {
            if (transformType != currentTransformType)
            {
                currentTransformType = transformType;

                TransformDetail transformDetail = GetCurrentTransformDetail();
                onTransformChanged?.Invoke(transformType, transformDetail);
                onTransformRateChanged?.Invoke(transformDetail.Rate);
            }
        }

        public void SetPlaybackState(PlaybackState newPlaybackState)
        {
            if (newPlaybackState == PlaybackState.Playing)
            {
                UnlatchTransforms();
            }
        }

        public void ResetTransforms()
        {
            TransformActiveEmitters activeEmitters;

            lock (transformLock)
            {
                foreach (var transformService in transformServices)
                {
                    transformService.ResetTransform();
                }

                activeEmitters = transformServices[(int)currentTransformType].GetActiveEmitters();
            }

            CheckRunning();
            EndLatchedRun();
            LogMan.Log("Transforms reset");

            onTransformsReset?.Invoke(activeEmitters);
            onTransformRateChanged?.Invoke(ConfigRegistry.Transform.DefaultRate);
        }

        public void UnlatchTransforms()
        {
            lock (transformLock)
            {
                foreach (var transformService in transformServices)
                {
                    transformService.ClearLatch();
                }
            }

            CheckRunning();
            EndLatchedRun();
        }

        // a file's frames have come in. The beats went on while its dialog was open, and what they made of the frame that
        // was showing isn't for the one that is now
        public void ActionOnFramesLoaded()
        {
            DropBeatResults();
            UnlatchTransforms();
        }

        private TransformDetail GetCurrentTransformDetail()
        {
            lock (transformLock)
            {
                return transformServices[(int)currentTransformType].GetTransformDetail();
            }
        }

        // raised by a service during HandleDirectionChange, inside the lock; kept until the lock is released
        private void ActionOnEmittersTransformed(FrameSnapshot result)
        {
            immediateResult = result;
        }

        private void RaiseImmediateResult()
        {
            FrameSnapshot result = immediateResult;
            immediateResult = null;

            if (result == null) return;

            if (!result.HasSameContent(frameManager.GetCurrentFrameSnapshot()))
            {
                onEmittersTransformed?.Invoke(result);
            }
        }

        private void ActionOnServiceDirectionLatchChanged(TransformDirections directions, bool state)
        {
            onDirectionLatchStateChanged?.Invoke(directions, state);
        }

        private void OnDisable()
        {
            foreach (var transformService in transformServices)
            {
                transformService.OnDirectionLatchStateChanged -= ActionOnServiceDirectionLatchChanged;
                transformService.OnEmittersTransformed -= ActionOnEmittersTransformed;
            }

            clockEngine.OnBeat -= ActionOnClockBeat;
            frameManager.FramesRestored -= DropBeatResults;
        }
    }
}
