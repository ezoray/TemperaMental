using TemperaMental.Logs;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Output
{
    // Mute per colour (the Play page): a muted colour is taken off the Tempera and kept off, and dimmed on the grid.
    // The frames keep it, nothing is saved, and unmuting sends it back. The output scheduler does the filtering.
    public class MuteManager : MonoBehaviour
    {
        [SerializeField] MidiOutputScheduler outputScheduler;

        // (colour, muted)
        [SerializeField] UnityEvent<int, bool> onMuteChanged = new UnityEvent<int, bool>();

        readonly bool[] isMuted = new bool[4];

        private void Start()
        {
            for (int i = 0; i < isMuted.Length; i++) onMuteChanged?.Invoke(i, isMuted[i]);
        }

        public void ToggleMute(int emitterId)
        {
            if (emitterId < 0 || emitterId >= isMuted.Length) return;

            isMuted[emitterId] = !isMuted[emitterId];
            outputScheduler.SetMuted(emitterId, isMuted[emitterId]);

            LogMan.LogTemp($"{EmitterUtils.GetColourName(emitterId)} {(isMuted[emitterId] ? "muted" : "unmuted")}");
            onMuteChanged?.Invoke(emitterId, isMuted[emitterId]);
        }

        public bool IsMuted(int emitterId) => emitterId >= 0 && emitterId < isMuted.Length && isMuted[emitterId];
    }
}
