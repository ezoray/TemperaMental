using TemperaMental.Midi.Output;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Playbacks
{
    // Mute on the Play page: a muted colour's circle is dimmed and struck through.
    public class MuteUIManager : MonoBehaviour
    {
        static readonly string[] Names = { "MuteBlue", "MuteRed", "MuteYellow", "MuteGreen" };
        static readonly string[] Keys = { "Mute/Blue", "Mute/Red", "Mute/Yellow", "Mute/Green" };
        static readonly string[] Colours = { "Blue", "Red", "Yellow", "Green" };

        private void Start()
        {
            var output = UiRoot.Find<MidiOutputEventController>();
            for (int i = 0; i < Names.Length; i++)
            {
                int emitterId = i;
                UiRoot.Bind(Names[i], () => output.OnClickMute(emitterId), Keys[i], tip: $"Mute {Colours[i]}");
            }
        }

        public void ActionOnMuteChanged(int emitterId, bool isMuted)
        {
            if (emitterId < 0 || emitterId >= Names.Length) return;
            UiRoot.SetClass(Names[emitterId], "emitter--muted", isMuted);
        }
    }
}
