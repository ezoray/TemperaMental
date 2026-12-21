using System;
using Melanchall.DryWetMidi.Core;
using SFB;
using TemperaMental.Applications.Config;
using TemperaMental.Logs;
using UnityEngine;

namespace TemperaMental.Midi.IO
{
    public class MidiFileService : MonoBehaviour
    {
        string appendTitle;
        string loadTitle;
        string saveTitle;

        ExtensionFilter[] fileExtensions;

#if TM_DRIVE
        // the test driver's answer to a dialog ("open" or "save", its title): a path, or null for Cancel
        public static Func<string, string, string> StandIn;
#endif

        private void Awake()
        {
            appendTitle = ConfigRegistry.Midi.AppendTitle;
            loadTitle = ConfigRegistry.Midi.LoadTitle;
            saveTitle = ConfigRegistry.Midi.SaveTitle;

            fileExtensions = new ExtensionFilter[] { new ExtensionFilter(ConfigRegistry.Midi.FilterName, ConfigRegistry.Midi.FilterType) };
        }

        public bool TrySaveMidiFile(MidiFile midiFile)
        {
            try
            {
#if TM_DRIVE
                string savePath = StandIn != null ? StandIn("save", saveTitle) : StandaloneFileBrowser.SaveFilePanel(saveTitle, "", "", fileExtensions);
#else
                string savePath = StandaloneFileBrowser.SaveFilePanel(saveTitle, "", "", fileExtensions);
#endif

                if (string.IsNullOrEmpty(savePath))
                {
                    return false;
                }

                // a single track keeps events on the same tick in order, which the app's own format relies on;
                // the default multi-track format would move the markers into a track of their own
                midiFile.Write(savePath, true, MidiFileFormat.SingleTrack);
                return true;         

            }
            catch (Exception ex)
            {
                LogMan.LogError($"Failed to save midi file: {ex}");
                return false;
            }
        }

        public bool TryOpenMidiFile(out MidiFile midiFile, bool isAppend = false)
        {
            midiFile = null;

            string title = isAppend ? appendTitle : loadTitle;

            try
            {
#if TM_DRIVE
                string[] paths = StandIn != null ? new[] { StandIn("open", title) } : StandaloneFileBrowser.OpenFilePanel(title, "", fileExtensions, false);
#else
                string[] paths = StandaloneFileBrowser.OpenFilePanel(title, "", fileExtensions, false);
#endif

                if (paths == null || paths.Length == 0 || string.IsNullOrEmpty(paths[0]))
                {
                    return false;
                }

                midiFile = MidiFile.Read(paths[0]);
                return true;
            }
            catch (Exception ex)
            {
                LogMan.LogError($"Failed to load midi file: {ex}");
                return false;
            }
        }
    }
}
