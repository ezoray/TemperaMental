using System;
using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Midi.Devices;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Settings
{
    // Clock mode (Internal, Send, Receive), whether Start/Stop are sent, and which devices clock comes from and goes to.
    // Saved in PlayerPrefs as soon as they change.
    // Clock from: "" means the In device, otherwise an input name.
    // Clock to: "" means the Out device, ClockToNoneValue means nowhere, otherwise an output name.
    public class ClockSettingsManager : MonoBehaviour
    {
        static readonly ClockMode[] Modes = { ClockMode.Internal, ClockMode.Send, ClockMode.Receive };

        [SerializeField] DeviceManager deviceManager;

        string clockModePrefsKey;
        string sendStartStopPrefsKey;
        string clockFromPrefsKey;
        string clockToPrefsKey;
        string clockToNone;

        ClockMode clockMode;
        bool isStartStopSent;
        string clockFrom;
        string clockTo;

        [SerializeField] UnityEvent<ClockMode> onClockModeChanged = new UnityEvent<ClockMode>();

        // with onClockModeChanged, for what isn't wired in the scene
        public event Action ModeChanged;

        [SerializeField] UnityEvent<bool> onSendStartStopChanged = new UnityEvent<bool>();
        [SerializeField] UnityEvent<string> onClockFromChanged = new UnityEvent<string>();
        [SerializeField] UnityEvent<string> onClockToChanged = new UnityEvent<string>();

        private void Awake()
        {
            clockModePrefsKey = ConfigRegistry.Midi.ClockModePrefsKey;
            sendStartStopPrefsKey = ConfigRegistry.Midi.SendStartStopPrefsKey;
            clockFromPrefsKey = ConfigRegistry.Midi.ClockFromPrefsKey;
            clockToPrefsKey = ConfigRegistry.Midi.ClockToPrefsKey;
            clockToNone = ConfigRegistry.Midi.ClockToNoneValue;

            clockMode = (ClockMode)PlayerPrefs.GetInt(clockModePrefsKey, (int)ClockMode.Internal);
            if (Array.IndexOf(Modes, clockMode) < 0) clockMode = ClockMode.Internal;

            isStartStopSent = PlayerPrefs.GetInt(sendStartStopPrefsKey, ConfigRegistry.Midi.DefaultSendStartStop ? 1 : 0) == 1;
            clockFrom = PlayerPrefs.GetString(clockFromPrefsKey, "");
            clockTo = PlayerPrefs.GetString(clockToPrefsKey, "");
        }

        public ClockMode ClockMode => clockMode;

        public bool IsStartStopSent => isStartStopSent;

        // Send with nowhere to send it
        public bool IsClockToNone => clockTo == clockToNone;

        // raised in Start rather than Awake so every listener has finished its own Awake. The mode comes last, as it sets the
        // clock going: by then it's known where it goes, or comes from
        private void Start()
        {
            onSendStartStopChanged?.Invoke(isStartStopSent);
            onClockFromChanged?.Invoke(clockFrom);
            onClockToChanged?.Invoke(clockTo);
            RaiseClockMode();
        }

        // steps through Internal, Send and Receive, wrapping around
        public void StepClockMode(int directionValue)
        {
            int index = Array.IndexOf(Modes, clockMode);
            SetClockMode(Modes[Wrap(index + directionValue, Modes.Length)]);
        }

        public void SetClockMode(ClockMode newMode)
        {
            if (newMode == clockMode || Array.IndexOf(Modes, newMode) < 0) return;

            clockMode = newMode;
            RaiseClockMode();
        }

        private void RaiseClockMode()
        {
            onClockModeChanged?.Invoke(clockMode);
            ModeChanged?.Invoke();
        }

        public void ToggleSendStartStop() => SetSendStartStop(!isStartStopSent);

        public void SetSendStartStop(bool isSent)
        {
            if (isStartStopSent == isSent) return;

            isStartStopSent = isSent;

            onSendStartStopChanged?.Invoke(isStartStopSent);
        }

        public string ClockFrom => clockFrom;
        public string ClockTo => clockTo;

        // a choice as the menus and messages name it: "Same as In" / "Same as Out" and "None" for "" and the none value
        public static string ClockFromText(string choice) => string.IsNullOrEmpty(choice) ? ConfigRegistry.UI.SameAsInText : choice;

        public static string ClockToText(string choice) => string.IsNullOrEmpty(choice) ? ConfigRegistry.UI.SameAsOutText
            : choice == ConfigRegistry.Midi.ClockToNoneValue ? ConfigRegistry.UI.NoneText
            : choice;

        // the menus' choices: "same as In", then each connected input (and a remembered one that isn't connected)
        public List<string> ClockFromChoices
        {
            get
            {
                var choices = new List<string> { "" };
                choices.AddRange(deviceManager.ConnectedInputs);
                if (!choices.Contains(clockFrom)) choices.Insert(1, clockFrom);
                return choices;
            }
        }

        // "same as Out", none, then each connected output (and a remembered one that isn't connected)
        public List<string> ClockToChoices
        {
            get
            {
                var choices = new List<string> { "", clockToNone };
                choices.AddRange(deviceManager.ConnectedOutputs);
                if (!choices.Contains(clockTo)) choices.Insert(2, clockTo);
                return choices;
            }
        }

        public void SetClockFrom(string choice)
        {
            if (choice == null || choice == clockFrom) return;
            clockFrom = choice;
            onClockFromChanged?.Invoke(clockFrom);
        }

        public void SetClockTo(string choice)
        {
            if (choice == null || choice == clockTo) return;
            clockTo = choice;
            onClockToChanged?.Invoke(clockTo);
        }

        // the choice so many steps on, through "same as In", then each connected input
        public string NextClockFrom(int directionValue)
        {
            var choices = new List<string> { "" };
            choices.AddRange(deviceManager.ConnectedInputs);

            return Step(choices, clockFrom, directionValue);
        }

        // the choice so many steps on, through "same as Out", none, then each connected output
        public string NextClockTo(int directionValue)
        {
            var choices = new List<string> { "", clockToNone };
            choices.AddRange(deviceManager.ConnectedOutputs);

            return Step(choices, clockTo, directionValue);
        }

        public void SaveClockSettings()
        {
            PlayerPrefs.SetInt(clockModePrefsKey, (int)clockMode);
            PlayerPrefs.SetInt(sendStartStopPrefsKey, isStartStopSent ? 1 : 0);
            PlayerPrefs.SetString(clockFromPrefsKey, clockFrom);
            PlayerPrefs.SetString(clockToPrefsKey, clockTo);
            PlayerPrefs.Save();
        }

        // a remembered device that isn't connected stays selected until stepped past
        private static string Step(List<string> choices, string current, int directionValue)
        {
            int index = choices.IndexOf(current);

            if (index < 0)
            {
                choices.Insert(1, current);
                index = 1;
            }

            return choices[Wrap(index + directionValue, choices.Count)];
        }

        private static int Wrap(int index, int count)
        {
            return (index % count + count) % count;
        }
    }
}
