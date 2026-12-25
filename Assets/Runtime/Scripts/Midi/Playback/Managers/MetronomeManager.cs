using System;
using System.Diagnostics;
using TemperaMental.Core;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Playbacks
{
    // Click: a metronome through the computer's speakers while playing (and always while counting in), accented every 4 beats from
    // where playback started. While a recording is armed and stopped it ticks on the clock's own beats, so the tempo
    // can be found before the first touch (which starts on those beats with Touch starts On the beat). Beats arrive on the clock thread; Update schedules the next click on the audio clock at
    // the beat's predicted moment, so it's on time rather than a Unity frame late. Also raises every beat for the
    // display's beat light, whether or not Click is on.
    public class MetronomeManager : MonoBehaviour
    {
        const int BeatsPerBar = 4;
        const string PrefsKey = "MetronomeClick";

        [SerializeField] ClockEngine clockEngine;
        [SerializeField] FrameSequenceManager sequencer;

        [SerializeField] UnityEvent<bool> onClickChanged = new UnityEvent<bool>();

        // every beat while playing: true on the first of each bar (for the beat light)
        [SerializeField] UnityEvent<bool> onBeat = new UnityEvent<bool>();

        AudioSource[] sources;
        AudioClip accentClip;
        AudioClip beatClip;
        int nextSource;

        bool isClickOn;

        // a recording is armed: the clock's beats are clicked while stopped too
        volatile bool isArmed;

        // for beat lights: the number of the last beat clicked (or that would have been), and when (unscaled time)
        public long LastBeat { get; private set; } = -1;
        public float LastBeatTime { get; private set; } = -1f;

        // the latest beat, written on the clock thread; beatSerial changes last so Update reads a whole beat
        long beatTimestamp;
        long beatNumber;
        long beatInterval;
        volatile int beatSerial;

        int handledSerial;
        int scheduledSerial;
        long lastClockBeatTimestamp = long.MinValue;
        long lastClockBeatEpoch = -1;

        private void Awake()
        {
            isClickOn = PlayerPrefs.GetInt(PrefsKey, 0) == 1;

            int sampleRate = AudioSettings.outputSampleRate > 0 ? AudioSettings.outputSampleRate : 48000;
            accentClip = MakeClick("Accent", sampleRate, 2000f, 0.9f);
            beatClip = MakeClick("Beat", sampleRate, 1300f, 0.6f);

            // two sources, so a click scheduled for the next beat never cuts one still playing
            sources = new AudioSource[2];
            for (int i = 0; i < sources.Length; i++)
            {
                sources[i] = gameObject.AddComponent<AudioSource>();
                sources[i].playOnAwake = false;
                sources[i].spatialBlend = 0f;
            }
        }

        private void OnEnable() => clockEngine.OnBeat += HandleBeat;

        private void OnDisable() => clockEngine.OnBeat -= HandleBeat;

        private void Start() => onClickChanged?.Invoke(isClickOn);

        public void ToggleClick()
        {
            isClickOn = !isClickOn;

            PlayerPrefs.SetInt(PrefsKey, isClickOn ? 1 : 0);
            PlayerPrefs.Save();

            if (!isClickOn) StopScheduled();

            LogMan.LogTemp(isClickOn ? "Click: On" : "Click: Off");
            onClickChanged?.Invoke(isClickOn);
        }

        public bool IsClickOn => isClickOn;

        // the beat of the current playback the click last sounded for (0 = where play started), or -1 while not playing
        public long PlayingBeat => sequencer.State == PlaybackState.Playing ? playingBeat : -1;

        long playingBeat = -1;

        public void ActionOnRecordStateChanged(RecordState state) => isArmed = state == RecordState.Armed;

        private bool IsFree => isArmed && sequencer.State != PlaybackState.Playing;

        // clock thread: only the beats of the current playback (or count-in), or any while armed and stopped
        private void HandleBeat(ClockBeat beat)
        {
            if (!IsFree && (sequencer.State != PlaybackState.Playing || beat.Epoch != sequencer.PlayEpoch)) return;

            // a count-in hands over to playback with a restart at the same moment: that's one beat, not two
            long sameBeatTicks = Stopwatch.Frequency / 1000;
            if (beat.Epoch != lastClockBeatEpoch && Math.Abs(beat.Timestamp - lastClockBeatTimestamp) < sameBeatTicks)
            {
                lastClockBeatEpoch = beat.Epoch;
                return;
            }

            long interval = beat.Epoch == lastClockBeatEpoch ? beat.Timestamp - lastClockBeatTimestamp : 0;

            lastClockBeatEpoch = beat.Epoch;
            lastClockBeatTimestamp = beat.Timestamp;

            beatTimestamp = beat.Timestamp;
            beatNumber = beat.Beat;
            beatInterval = interval;
            beatSerial++;
        }

        private void Update()
        {
            if (sequencer.State != PlaybackState.Playing && !IsFree)
            {
                if (scheduledSerial > handledSerial) StopScheduled();
                handledSerial = beatSerial;
                scheduledSerial = handledSerial;
                playingBeat = -1;
                return;
            }

            int serial = beatSerial;
            if (serial == handledSerial) return;

            long timestamp = beatTimestamp;
            long number = beatNumber;
            long interval = beatInterval;
            handledSerial = serial;
            playingBeat = sequencer.IsCountingIn || sequencer.State != PlaybackState.Playing ? -1 : number;

            bool isAccent = number % BeatsPerBar == 0;
            onBeat?.Invoke(isAccent);
            LastBeat = number;
            LastBeatTime = Time.unscaledTime;

            // a count-in always clicks, so the beats can be heard before recording starts
            if (!isClickOn && !sequencer.IsCountingIn) return;

            // the first beat couldn't be scheduled ahead: play it now
            if (scheduledSerial < serial) Play(isAccent, AudioSettings.dspTime);

            // the next beat, from the gap between the last two (or the BPM when there's only one so far)
            if (interval <= 0) interval = (long)(Stopwatch.Frequency * 60.0 / Math.Max(1, bpm));

            double secondsAhead = (timestamp + interval - Stopwatch.GetTimestamp()) / (double)Stopwatch.Frequency;

            if (secondsAhead > 0)
            {
                Play((number + 1) % BeatsPerBar == 0, AudioSettings.dspTime + secondsAhead);
                scheduledSerial = serial + 1;
            }
        }

        int bpm = 120;

        public void ActionOnBpmChanged(int newBpm) => bpm = newBpm;

        private void Play(bool isAccent, double dspTime)
        {
            AudioSource source = sources[nextSource];
            nextSource = (nextSource + 1) % sources.Length;

            source.clip = isAccent ? accentClip : beatClip;
            source.PlayScheduled(dspTime);
        }

        private void StopScheduled()
        {
            foreach (AudioSource source in sources) source.Stop();
        }

        // a short sine burst with a fast decay
        private static AudioClip MakeClick(string name, int sampleRate, float frequency, float volume)
        {
            int length = sampleRate * 30 / 1000;
            var data = new float[length];

            for (int i = 0; i < length; i++)
            {
                float t = i / (float)sampleRate;
                data[i] = volume * Mathf.Sin(2f * Mathf.PI * frequency * t) * Mathf.Exp(-t * 180f);
            }

            AudioClip clip = AudioClip.Create("Click" + name, length, 1, sampleRate, false);
            clip.SetData(data, 0);
            return clip;
        }
    }
}
