using System;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Settings
{
    // what the Record button records and how: trigger, mode, starting state and length, its timing, and whether Hold is
    // kept. Saved in PlayerPrefs as soon as they change
    public class RecordSettingsManager : MonoBehaviour
    {
        int[] lengths;

        // read in Awake: the view can close (and save) as the app quits, after the config has gone
        string triggerKey;
        string modeKey;
        string startStateKey;
        string lengthKey;
        string countInKey;
        string quantiseKey;

        int[] countIns;
        string[] countInLabels;
        int[] quantises;
        string[] quantiseLabels;
        int countInIndex;
        int quantiseIndex;

        // Record › Voice › Keep in take (default on) and Timing › Touch starts On the beat (default on)
        const string KeepHoldKey = "RecordKeepHold";
        const string TouchOnBeatKey = "RecordTouchOnBeat";
        bool isKeepHold;
        bool isTouchOnBeat;

        RecordTrigger trigger;
        RecordMode mode;
        RecordStartState startState;
        int lengthIndex;

        // the Record page's hint goes with it
        public event Action TriggerChanged;

        [SerializeField] UnityEvent<RecordTrigger> onTriggerChanged = new UnityEvent<RecordTrigger>();
        [SerializeField] UnityEvent<RecordMode> onModeChanged = new UnityEvent<RecordMode>();
        [SerializeField] UnityEvent<RecordStartState> onStartStateChanged = new UnityEvent<RecordStartState>();

        // in frames (beats), 0 for no limit
        [SerializeField] UnityEvent<int> onLengthChanged = new UnityEvent<int>();

        // count-in in beats (0 for off) and its label
        [SerializeField] UnityEvent<int> onCountInChanged = new UnityEvent<int>();
        [SerializeField] UnityEvent<string> onCountInLabelChanged = new UnityEvent<string>();

        // quantise in ticks (0 for off) and its label
        [SerializeField] UnityEvent<int> onQuantiseChanged = new UnityEvent<int>();
        [SerializeField] UnityEvent<string> onQuantiseLabelChanged = new UnityEvent<string>();

        [SerializeField] UnityEvent<bool> onKeepHoldChanged = new UnityEvent<bool>();
        [SerializeField] UnityEvent<bool> onTouchOnBeatChanged = new UnityEvent<bool>();

        private void Awake()
        {
            MidiConfig config = ConfigRegistry.Midi;
            lengths = config.RecordLengths != null && config.RecordLengths.Length > 0 ? config.RecordLengths : new[] { 0 };

            triggerKey = config.RecordTriggerPrefsKey;
            modeKey = config.RecordModePrefsKey;
            startStateKey = config.RecordStartStatePrefsKey;
            lengthKey = config.RecordLengthPrefsKey;

            trigger = Load(triggerKey, (RecordTrigger)config.DefaultRecordTrigger);
            mode = Load(modeKey, (RecordMode)config.DefaultRecordMode);
            startState = Load(startStateKey, (RecordStartState)config.DefaultRecordStartState);
            lengthIndex = Mathf.Clamp(PlayerPrefs.GetInt(lengthKey, config.DefaultRecordLengthIndex), 0, lengths.Length - 1);

            countIns = config.RecordCountIns != null && config.RecordCountIns.Length > 0 ? config.RecordCountIns : new[] { 0 };
            countInLabels = config.RecordCountInLabels;
            quantises = config.RecordQuantises != null && config.RecordQuantises.Length > 0 ? config.RecordQuantises : new[] { 0 };
            quantiseLabels = config.RecordQuantiseLabels;
            countInKey = config.RecordCountInPrefsKey;
            quantiseKey = config.RecordQuantisePrefsKey;
            countInIndex = Mathf.Clamp(PlayerPrefs.GetInt(countInKey, 0), 0, countIns.Length - 1);
            quantiseIndex = Mathf.Clamp(PlayerPrefs.GetInt(quantiseKey, 0), 0, quantises.Length - 1);

            isKeepHold = PlayerPrefs.GetInt(KeepHoldKey, 1) == 1;
            isTouchOnBeat = PlayerPrefs.GetInt(TouchOnBeatKey, 1) == 1;
        }

        // raised in Start rather than Awake so every listener has finished its own Awake
        private void Start()
        {
            onTriggerChanged?.Invoke(trigger);
            onModeChanged?.Invoke(mode);
            onStartStateChanged?.Invoke(startState);
            onLengthChanged?.Invoke(lengths[lengthIndex]);
            RaiseCountIn();
            RaiseQuantise();
            onKeepHoldChanged?.Invoke(isKeepHold);
            onTouchOnBeatChanged?.Invoke(isTouchOnBeat);
        }

        // each of these goes straight to its option, and is false when that was already chosen

        public bool SetTrigger(RecordTrigger newTrigger)
        {
            if (newTrigger == trigger) return false;

            trigger = newTrigger;
            onTriggerChanged?.Invoke(trigger);
            TriggerChanged?.Invoke();
            return true;
        }

        public bool SetMode(RecordMode newMode)
        {
            if (newMode == mode) return false;

            mode = newMode;
            onModeChanged?.Invoke(mode);
            return true;
        }

        public bool SetStartState(RecordStartState newStartState)
        {
            if (newStartState == startState) return false;

            startState = newStartState;
            onStartStateChanged?.Invoke(startState);
            return true;
        }

        // length, count-in and quantise are picked by their place in the config's lists

        public bool SetLength(int index)
        {
            if (index == lengthIndex) return false;

            lengthIndex = index;
            onLengthChanged?.Invoke(lengths[lengthIndex]);
            return true;
        }

        public bool SetCountIn(int index)
        {
            if (index == countInIndex) return false;

            countInIndex = index;
            RaiseCountIn();
            return true;
        }

        public bool SetQuantise(int index)
        {
            if (index == quantiseIndex) return false;

            quantiseIndex = index;
            RaiseQuantise();
            return true;
        }

        public bool SetKeepHold(bool isKept)
        {
            if (isKept == isKeepHold) return false;

            isKeepHold = isKept;
            onKeepHoldChanged?.Invoke(isKeepHold);
            return true;
        }

        public bool SetTouchOnBeat(bool isOnBeat)
        {
            if (isOnBeat == isTouchOnBeat) return false;

            isTouchOnBeat = isOnBeat;
            onTouchOnBeatChanged?.Invoke(isTouchOnBeat);
            return true;
        }

        private void RaiseCountIn()
        {
            onCountInChanged?.Invoke(countIns[countInIndex]);
            onCountInLabelChanged?.Invoke(Label(countInLabels, countInIndex, countIns[countInIndex] + " beats"));
        }

        private void RaiseQuantise()
        {
            onQuantiseChanged?.Invoke(quantises[quantiseIndex]);
            onQuantiseLabelChanged?.Invoke(Label(quantiseLabels, quantiseIndex, quantises[quantiseIndex] + " ticks"));
        }

        private static string Label(string[] labels, int index, string fallback)
        {
            return labels != null && index < labels.Length ? labels[index] : fallback;
        }

        public RecordTrigger Trigger => trigger;

        // the options as the Record page names them
        public string LengthLabel => lengths[lengthIndex] == 0 ? ConfigRegistry.UI.RecordLengthOffText : lengths[lengthIndex].ToString();

        public string CountInLabel => Label(countInLabels, countInIndex, "");

        public string QuantiseLabel => Label(quantiseLabels, quantiseIndex, "");

        // on to the next option, for the harnesses
        public void StepTrigger() => SetTrigger(Next(trigger));

        public void StepMode() => SetMode(Next(mode));

        public void StepStartState() => SetStartState(Next(startState));

        public void StepLength() => SetLength((lengthIndex + 1) % lengths.Length);

        public void SaveRecordSettings()
        {
            PlayerPrefs.SetInt(triggerKey, (int)trigger);
            PlayerPrefs.SetInt(modeKey, (int)mode);
            PlayerPrefs.SetInt(startStateKey, (int)startState);
            PlayerPrefs.SetInt(lengthKey, lengthIndex);
            PlayerPrefs.SetInt(countInKey, countInIndex);
            PlayerPrefs.SetInt(quantiseKey, quantiseIndex);
            PlayerPrefs.SetInt(KeepHoldKey, isKeepHold ? 1 : 0);
            PlayerPrefs.SetInt(TouchOnBeatKey, isTouchOnBeat ? 1 : 0);
            PlayerPrefs.Save();
        }

        private static T Load<T>(string key, T fallback) where T : struct, Enum
        {
            int value = PlayerPrefs.GetInt(key, Convert.ToInt32(fallback));

            return Enum.IsDefined(typeof(T), value) ? (T)Enum.ToObject(typeof(T), value) : fallback;
        }

        private static T Next<T>(T value) where T : struct, Enum
        {
            int count = Enum.GetValues(typeof(T)).Length;

            return (T)Enum.ToObject(typeof(T), (Convert.ToInt32(value) + 1) % count);
        }
    }
}
