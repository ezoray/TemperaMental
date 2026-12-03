using TemperaMental.Applications.Config;
using TemperaMental.Midi.Core;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Sound
{
    // The canvas (− value +, on Compose and Play), Hold (transport, and a switch in Record › Voice) with its note
    // (Sound and Record) and velocity (Sound), and Arm for the eight tracks (Sound page, Tracks section).
    public class SoundUIManager : MonoBehaviour
    {
        const int Tracks = 8;

        bool isHolding;

        private void Start()
        {
            var sound = UiRoot.Find<SoundEventController>();

            UiRoot.Bind("CanvasDown", () => sound.OnClickCanvas(-1), canRepeat: true, tip: "Canvas down");
            UiRoot.Bind("CanvasUp", () => sound.OnClickCanvas(1), canRepeat: true, tip: "Canvas up");
            UiRoot.Bind("Hold", () => sound.OnClickHold(), tip: "Hold a note on, to hear the Tempera");
            UiRoot.BindSeg("HoldSeg", index => { if ((index == 1) != isHolding) sound.OnClickHold(); });
            UiRoot.SetSeg("HoldSeg", isHolding ? 1 : 0);
            UiRoot.Bind("HoldNoteDown", () => sound.OnClickHoldNote(-1), canRepeat: true, tip: "Hold note down");
            UiRoot.Bind("HoldNoteUp", () => sound.OnClickHoldNote(1), canRepeat: true, tip: "Hold note up");
            UiRoot.Bind("VelocityDown", () => sound.OnClickHoldVelocity(-1), canRepeat: true, tip: "Velocity down");
            UiRoot.Bind("VelocityUp", () => sound.OnClickHoldVelocity(1), canRepeat: true, tip: "Velocity up");

            for (int track = 0; track < Tracks; track++)
            {
                int index = track;
                UiRoot.Bind($"Arm{track + 1}", () => sound.OnClickArm(index), tip: $"Arm track {track + 1} on the Tempera");
            }
        }

        public void ActionOnCanvasChanged(int program)
        {
            UiRoot.SetText("CanvasValue", program >= 0 ? (program + 1).ToString() : ConfigRegistry.UI.NoCanvasText);
        }

        public void ActionOnHoldNoteChanged(int note) => UiRoot.SetText("HoldNoteValue", global::TemperaMental.Frames.FrameEvent.NoteName(note));

        public void ActionOnHoldVelocityChanged(int velocity) => UiRoot.SetText("VelocityValue", velocity.ToString());

        public void ActionOnArmChanged(int track, bool isArmed)
        {
            if (track >= 0 && track < Tracks) UiRoot.SetClass($"Arm{track + 1}", "arm--on", isArmed);
        }

        public void ActionOnHoldChanged(bool holding)
        {
            isHolding = holding;
            UiRoot.SetClass("Hold", "btn--on", holding);
            UiRoot.SetSeg("HoldSeg", holding ? 1 : 0);
        }
    }
}
