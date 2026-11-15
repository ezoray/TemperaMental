using System.Collections.Generic;
using TemperaMental.Logs;
using TemperaMental.Midi.Output;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Core
{
    // The Sound page: some of the Tempera's own parameters, sent as CCs on the MIDI channel (CC numbers from the
    // Tempera manual's MIDI page). The Tempera can't report its settings, so a parameter is unset (-1) until it's set
    // here or by a file; only set ones are sent, saved with the sequence and sent when it's loaded, so a file never
    // overwrites sounds it doesn't mention. A slider being dragged sends at most once a frame.
    public class SoundParameterManager : MonoBehaviour
    {
        public const int Unset = -1;
        const string LoadSendsPrefsKey = "SoundLoadSends";

        public readonly struct Parameter
        {
            public readonly string Name;
            public readonly int ControlNumber;

            public Parameter(string name, int controlNumber)
            {
                Name = name;
                ControlNumber = controlNumber;
            }
        }

        // in the Sound sheet's order: per colour (Blue, Red, Yellow, Green) volume, density, pan and FX send, then
        // the effects, then the envelope
        public static readonly Parameter[] Parameters =
        {
            new Parameter("Blue volume", 40), new Parameter("Red volume", 56), new Parameter("Yellow volume", 76), new Parameter("Green volume", 92),
            new Parameter("Blue density", 43), new Parameter("Red density", 59), new Parameter("Yellow density", 79), new Parameter("Green density", 95),
            new Parameter("Blue pan", 46), new Parameter("Red pan", 62), new Parameter("Yellow pan", 82), new Parameter("Green pan", 98),
            new Parameter("Blue FX send", 55), new Parameter("Red FX send", 75), new Parameter("Yellow FX send", 91), new Parameter("Green FX send", 109),
            new Parameter("Filter cutoff", 24), new Parameter("Resonance", 25),
            new Parameter("Reverb mix", 19), new Parameter("Reverb size", 17),
            new Parameter("Delay mix", 23), new Parameter("Delay time", 21),
            new Parameter("Attack", 13), new Parameter("Decay", 14), new Parameter("Sustain", 15), new Parameter("Release", 16)
        };

        [SerializeField] MidiOutputScheduler outputScheduler;

        // (index into Parameters, value 0–127 or Unset)
        [SerializeField] UnityEvent<int, int> onParameterChanged = new UnityEvent<int, int>();

        // the last change ("Cutoff 88"), and how many are set, for the display
        [SerializeField] UnityEvent<string, int, int> onSummaryChanged = new UnityEvent<string, int, int>();

        [SerializeField] UnityEvent<bool> onLoadSendsChanged = new UnityEvent<bool>();

        readonly int[] values = new int[Parameters.Length];
        readonly bool[] isSendPending = new bool[Parameters.Length];
        bool isLoadSending;
        string lastChange = "";

        private void Awake()
        {
            for (int i = 0; i < values.Length; i++) values[i] = Unset;

            isLoadSending = PlayerPrefs.GetInt(LoadSendsPrefsKey, 1) == 1;
        }

        private void Start()
        {
            for (int i = 0; i < values.Length; i++) onParameterChanged?.Invoke(i, values[i]);

            onLoadSendsChanged?.Invoke(isLoadSending);
            RaiseSummary();
        }

        // a slider moved
        public void SetValue(int index, int value)
        {
            if (index < 0 || index >= values.Length) return;

            value = Mathf.Clamp(value, 0, 127);
            if (values[index] == value) return;

            values[index] = value;
            isSendPending[index] = true;
            lastChange = $"{ShortName(Parameters[index].Name)} {value}";

            onParameterChanged?.Invoke(index, value);
            RaiseSummary();
        }

        public int GetValue(int index) => index >= 0 && index < values.Length ? values[index] : Unset;

        private void Update()
        {
            for (int i = 0; i < values.Length; i++)
            {
                if (!isSendPending[i]) continue;

                isSendPending[i] = false;
                if (values[i] != Unset) outputScheduler.EnqueueControlChange(Parameters[i].ControlNumber, values[i]);
            }
        }

        // sends every set value again, e.g. after the Tempera was switched on or another canvas loaded
        public void SendAll()
        {
            int count = 0;

            for (int i = 0; i < values.Length; i++)
            {
                if (values[i] == Unset) continue;

                outputScheduler.EnqueueControlChange(Parameters[i].ControlNumber, values[i]);
                isSendPending[i] = false;
                count++;
            }

            LogMan.LogTemp(count > 0 ? $"Sent {count} sound settings" : "Nothing set to send");
        }

        // forgets them all without sending anything: the Tempera keeps what it has
        public void UnsetAll()
        {
            for (int i = 0; i < values.Length; i++)
            {
                values[i] = Unset;
                isSendPending[i] = false;
                onParameterChanged?.Invoke(i, Unset);
            }

            lastChange = "";
            LogMan.LogTemp("Sound settings unset");
            RaiseSummary();
        }

        public void ToggleLoadSends()
        {
            isLoadSending = !isLoadSending;

            PlayerPrefs.SetInt(LoadSendsPrefsKey, isLoadSending ? 1 : 0);
            PlayerPrefs.Save();

            LogMan.LogTemp(isLoadSending ? "Loading a file sends its sound settings" : "Loading a file doesn't send its sound settings");
            onLoadSendsChanged?.Invoke(isLoadSending);
        }

        // a loaded file's parameters as (CC, value): they replace the set ones; CCs not on the page are ignored
        public void SetFromFile(List<Vector2Int> parameters)
        {
            for (int i = 0; i < values.Length; i++) values[i] = Unset;

            foreach (Vector2Int parameter in parameters)
            {
                int index = IndexOf(parameter.x);
                if (index >= 0) values[index] = Mathf.Clamp(parameter.y, 0, 127);
            }

            int count = 0;

            for (int i = 0; i < values.Length; i++)
            {
                isSendPending[i] = isLoadSending && values[i] != Unset;
                if (values[i] != Unset) count++;

                onParameterChanged?.Invoke(i, values[i]);
            }

            lastChange = "";
            if (count > 0) LogMan.LogTemp(isLoadSending ? $"File's sound settings sent ({count})" : $"File has {count} sound settings");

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

        private static int IndexOf(int controlNumber)
        {
            for (int i = 0; i < Parameters.Length; i++)
            {
                if (Parameters[i].ControlNumber == controlNumber) return i;
            }

            return -1;
        }

        // "Filter cutoff" -> "Cutoff", "Blue volume" -> "Blue vol": short enough for the display
        private static string ShortName(string name)
        {
            return name.Replace("Filter ", "").Replace("volume", "vol").Replace("density", "dens").Replace("FX send", "send");
        }

        private void RaiseSummary()
        {
            int count = 0;
            foreach (int value in values) if (value != Unset) count++;

            onSummaryChanged?.Invoke(lastChange, count, values.Length);
        }
    }
}
