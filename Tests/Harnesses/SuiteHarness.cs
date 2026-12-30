using System;
using System.IO;
using System.Linq;
using TemperaMental.Midi.Devices;
using UnityEditor;
using UnityEngine;

// Not a test: run-all.sh calls Watch at the start of each play session. An error logged in play mode pauses the Editor
// (the Console's Error Pause), Unity's own errors included, and whatever waits for Unity's frames then never finishes.
// It also sees that the session has no MIDI ports, as play.sh starts it: what the harnesses do must never reach real gear.
public static class SuiteHarness
{
    static string path, reason;
    static DateTime heardAt;

    // until play mode ends, resumes the Editor whenever it finds it paused and adds a line to the file saying why. A
    // paused Editor still updates, behind other apps too, so that takes about 0.1 s. An entry that logs an error on
    // purpose resumes the Editor itself before the next update, so it leaves no line
    public static string Watch(string file)
    {
        var devices = UnityEngine.Object.FindAnyObjectByType<DeviceManager>();
        if (devices == null || !EditorApplication.isPlaying) throw new InvalidOperationException("The app isn't in play mode");

        string ports = string.Join(", ", devices.ConnectedOutputs.Union(devices.ConnectedInputs));
        if (ports != "") throw new InvalidOperationException("The app has MIDI ports (" + ports + "): start play mode with play.sh");

        path = file;
        if (EditorApplication.isPaused) Heard("something before this began to watch, see the Editor's log", null, LogType.Error);
        Application.logMessageReceivedThreaded += Heard;
        EditorApplication.update += Tick;
        return "watching";
    }

    // of several errors the first is the one that paused it. One from another thread does so a little later, so it's
    // remembered for a second
    static void Heard(string text, string stack, LogType type)
    {
        if (type == LogType.Log || type == LogType.Warning || reason != null) return;
        heardAt = DateTime.UtcNow;
        reason = text;
    }

    static void Tick()
    {
        // leaving play mode doesn't unload this, and the Pause button is the user's again
        if (!EditorApplication.isPlaying)
        {
            EditorApplication.update -= Tick;
            Application.logMessageReceivedThreaded -= Heard;
            return;
        }

        if (EditorApplication.isPaused)
        {
            EditorApplication.isPaused = false;
            File.AppendAllText(path, $"~~~ {DateTime.Now:HH:mm:ss} the Editor was paused, and resumed: {(reason ?? "no error heard").Split('\n')[0]}\n");
            reason = null;
        }
        else if (reason != null && (DateTime.UtcNow - heardAt).TotalSeconds > 1) reason = null;
    }
}
