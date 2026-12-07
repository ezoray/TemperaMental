using System.Collections;
using System.Linq;
using System.Reflection;
using Melanchall.DryWetMidi.Core;
using TemperaMental.Midi.IO;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;
using Object = UnityEngine.Object;

// stages the app for pictures (README, mock-up "Now" boards, before / after sheets), in play mode:
//   Stage <file.mid>   loads a file as Load does, without the dialog; a silent output readies the transport and In /
//                      Out are labelled "Tempera" (nothing is connected or opened)
//   Goto <n>           goes to frame n
// Stopping play mode undoes all of it. Take the pictures with screenshot.sh.
public static class CaptureHarness
{
    const BindingFlags Any = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

    public static string Stage(string path)
    {
        var files = Object.FindAnyObjectByType<MidiFileManager>();
        var midiFile = MidiFile.Read(path);

        object transformService = typeof(MidiFileManager).GetField("transformService", Any).GetValue(files);
        var frames = transformService.GetType().GetMethod("FromMidiFileToFrames").Invoke(transformService, new object[] { midiFile });

        var utils = files.GetType().Assembly.GetTypes().First(t => t.Name == "MidiUtils");
        var midi = TemperaMental.Applications.Config.ConfigRegistry.Midi;
        object bpm = utils.GetMethod("GetBpmFromMidiFile").Invoke(null, new object[] { midiFile });
        object canvas = utils.GetMethod("GetProgramFromMidiFile").Invoke(null, new object[] { midiFile });
        object loop = utils.GetMethod("GetLoopRangeFromMidiFile").Invoke(null, new object[] { midiFile, midi.LoopRangeMarkerPrefix });
        object parameters = utils.GetMethod("GetParametersFromMidiFile").Invoke(null,
            new object[] { midiFile, midi.ActivateCC, midi.PlaceCC, midi.RemoveCC, midi.FrameStartPrefix });

        void Raise(string name, params object[] args)
        {
            object unityEvent = typeof(MidiFileManager).GetField(name, Any).GetValue(files);
            unityEvent.GetType().GetMethod("Invoke").Invoke(unityEvent, args);
        }

        Raise("onBpmLoaded", bpm);
        Raise("onFramesLoaded", frames, false);
        Raise("onCanvasLoaded", canvas);
        Raise("onLoopRangeLoaded", loop);
        Raise("onParametersLoaded", parameters);

        // a silent output: the transport is ready, nothing is sent anywhere
        var scheduler = Object.FindAnyObjectByType<TemperaMental.Midi.Output.MidiOutputScheduler>();
        scheduler.SetOutputDevice(null);

        foreach (string name in new[] { "InDevice", "OutDevice" })
            UiRoot.Instance.Root.Query<DropdownField>(name).ForEach(field => field.SetValueWithoutNotify("Tempera"));

        return $"staged {System.IO.Path.GetFileName(path)}: {((ICollection)frames).Count} frames, {bpm} BPM";
    }

    public static string Goto(string number)
    {
        int n = int.Parse(number);
        Object.FindAnyObjectByType<TemperaMental.Frames.FrameEventController>().ActionOnSelectedFrameChanged(n);
        return "frame " + n;
    }
}
