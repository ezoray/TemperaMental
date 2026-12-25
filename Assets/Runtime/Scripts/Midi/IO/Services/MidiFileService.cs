using System;
using System.IO;
using System.Text;
using Melanchall.DryWetMidi.Common;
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
            string savePath = null;

            try
            {
#if TM_DRIVE
                savePath = StandIn != null ? StandIn("save", saveTitle) : StandaloneFileBrowser.SaveFilePanel(saveTitle, "", "", fileExtensions);
#else
                savePath = StandaloneFileBrowser.SaveFilePanel(saveTitle, "", "", fileExtensions);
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
                ReportFailure("Couldn't save the file", WithoutFolder(ex.Message, savePath), ex);
                return false;
            }
        }

        // the reason goes on the message line, and the whole exception only to Player.log
        public static void ReportFailure(string failure, string reason, Exception ex)
        {
            LogMan.LogError($"{failure}: {reason}");
            Debug.Log(ex);
        }

        // the system's own messages give the file's whole path, which would push the reason off the line
        private static string WithoutFolder(string message, string path) =>
            string.IsNullOrEmpty(path) ? message : message.Replace(path, Path.GetFileName(path));

        // the library's own messages are about streams and chunks. Every MIDI file starts with the same four letters
        private static string WhyUnreadable(string path)
        {
            var start = new char[4];
            using (var reader = new StreamReader(path, Encoding.ASCII)) reader.ReadBlock(start, 0, start.Length);

            return new string(start) == "MThd" ? "it's damaged" : "it isn't a MIDI file";
        }

        public bool TryOpenMidiFile(out MidiFile midiFile, bool isAppend = false)
        {
            midiFile = null;
            string path = null;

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

                path = paths[0];
                midiFile = MidiFile.Read(path);
                return true;
            }
            catch (Exception ex)
            {
                // an empty file is an ArgumentException
                bool isRead = path != null && (ex is MidiException || ex is ArgumentException);
                ReportFailure("Couldn't load that file", isRead ? WhyUnreadable(path) : WithoutFolder(ex.Message, path), ex);
                return false;
            }
        }
    }
}
