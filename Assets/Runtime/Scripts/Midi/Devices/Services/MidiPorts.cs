using System;
using System.Collections.Generic;
using System.Linq;
using Melanchall.DryWetMidi.Multimedia;
#if UNITY_EDITOR
using UnityEditor;
using UnityEngine;
#endif

namespace TemperaMental.Midi.Devices
{
    // The MIDI ports there are for the app: all of them, except in a test run, which must never reach anyone's gear.
    //   The Editor has none while the harnesses run, as they bring an Out of their own: Tests/Harnesses/play.sh starts play
    //   mode for them. Started in any other way, it has them all.
    //   A drive build (TM_DRIVE, Tests/Drive) has only the virtual ones, such as those of the tests' MIDI helper.
    public static class MidiPorts
    {
        // never in a build
        private static bool isHarnessRun = false;

        public static IEnumerable<OutputDevice> GetOutputs() =>
            isHarnessRun ? Enumerable.Empty<OutputDevice>() : OutputDevice.GetAll().Where(port => !IsLeftAlone(port));

        public static IEnumerable<InputDevice> GetInputs() =>
            isHarnessRun ? Enumerable.Empty<InputDevice>() : InputDevice.GetAll().Where(port => !IsLeftAlone(port));

        // the library's own GetByName could give one that's left alone, where two have the same name
        public static OutputDevice GetOutput(string name) => GetOutputs().FirstOrDefault(port => port.Name == name)
            ?? throw new ArgumentException($"There is no output MIDI device '{name}'.", nameof(name));

        public static InputDevice GetInput(string name) => GetInputs().FirstOrDefault(port => port.Name == name)
            ?? throw new ArgumentException($"There is no input MIDI device '{name}'.", nameof(name));

#if TM_DRIVE && !UNITY_EDITOR
        // what the library answers for a property that a port doesn't have
        private const int UnknownProperty = 103;

        private static bool IsLeftAlone(OutputDevice port) => HasDriver(() => port.GetProperty(OutputDeviceProperty.DriverOwner));

        private static bool IsLeftAlone(InputDevice port) => HasDriver(() => port.GetProperty(InputDeviceProperty.DriverOwner));

        // macOS names the driver that a real device's ports belong to. A virtual port has none
        private static bool HasDriver(Func<object> getDriver)
        {
            try
            {
                return getDriver() != null;
            }
            catch (MidiDeviceException ex) when (ex.ErrorCode == UnknownProperty)
            {
                return false;
            }
            catch (Exception)
            {
                // it can't be told, so it may be real
                return true;
            }
        }
#else
        private static bool IsLeftAlone(MidiDevice port) => false;
#endif

#if UNITY_EDITOR
        // the Editor keeps this while the scripts reload, which is what starting play mode does
        private const string HarnessRunKey = "TemperaMental.HarnessRunExpectedAt";
        private const float HarnessRunExpectedFor = 60f;

        // play.sh calls it just before it starts play mode. It counts for that start only, and not for long, so a run that's
        // cut short can't hide the ports later on
        public static void ExpectHarnessRun() => SessionState.SetFloat(HarnessRunKey, (float)EditorApplication.timeSinceStartup);

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        private static void ReadHarnessRun()
        {
            float expectedAt = SessionState.GetFloat(HarnessRunKey, float.NegativeInfinity);
            SessionState.EraseFloat(HarnessRunKey);

            isHarnessRun = EditorApplication.timeSinceStartup - expectedAt < HarnessRunExpectedFor;
            if (isHarnessRun) Debug.Log("Harness run: no MIDI port is listed or opened");
        }
#endif
    }
}
