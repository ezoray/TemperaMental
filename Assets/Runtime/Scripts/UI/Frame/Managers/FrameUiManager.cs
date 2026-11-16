using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Midi.Playbacks;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Frames
{
    // Frame stepping under the grid (Start, Prev, the frame slider, Next, End) and the colour circles above it.
    // Moving the slider goes to that frame, and seeks there while playing, as before.
    public class FrameUIManager : MonoBehaviour
    {
        static readonly string[] DrawNames = { "DrawBlue", "DrawRed", "DrawYellow", "DrawGreen" };
        static readonly string[] DrawKeys = { "Emitter/Blue", "Emitter/Red", "Emitter/Yellow", "Emitter/Green" };

        FrameEventController frames;
        FrameSequenceEventController sequence;

        int frameNumber = 1;
        int frameTotal = 1;

        private void Start()
        {
            frames = UiRoot.Find<FrameEventController>();
            sequence = UiRoot.Find<FrameSequenceEventController>();

            UiRoot.Bind("FrameStart", OnClickStartFrame, "Select/Start", tip: "First frame");
            UiRoot.Bind("FramePrev", OnClickPreviousFrame, "Select/Previous", true, "Previous frame");
            UiRoot.Bind("FrameNext", OnClickNextFrame, "Select/Next", true, "Next frame");
            UiRoot.Bind("FrameEnd", OnClickEndFrame, "Select/End", tip: "Last frame");

            for (int i = 0; i < DrawNames.Length; i++)
            {
                int emitterId = i;
                UiRoot.Bind(DrawNames[i], () => frames.OnClickChangeEmitter(emitterId), DrawKeys[i], tip: $"Draw {EmitterName(i)}");
            }

            UiRoot.ForEach("FrameSlider", element =>
            {
                if (element is SliderInt slider) slider.RegisterValueChangedCallback(evt => GoTo(evt.newValue));
            });

            // the frame manager only reports changes; it starts on the default colour
            ActionOnEmitterChanged(Applications.Config.ConfigRegistry.Grid.DefaultEmitterId);
        }

        private static string EmitterName(int id) => id switch { 0 => "Blue", 1 => "Red", 2 => "Yellow", _ => "Green" };

        // the slider's own path: the frame, and a seek while playing
        private void GoTo(int number)
        {
            if (number < 1 || number > frameTotal || number == frameNumber) return;
            frames.ActionOnSelectedFrameChanged(number);
            sequence.ActionOnSelectedFrameChanged(number);
        }

        public void OnClickNextFrame() => GoTo(System.Math.Min(frameNumber + 1, frameTotal));

        public void OnClickPreviousFrame() => GoTo(System.Math.Max(frameNumber - 1, 1));

        public void OnClickStartFrame() => GoTo(1);

        public void OnClickEndFrame() => GoTo(frameTotal);

        public void ActionOnEmitterChanged(int newEmitterId)
        {
            for (int i = 0; i < DrawNames.Length; i++) UiRoot.SetClass(DrawNames[i], "emitter--selected", i == newEmitterId);
        }

        public void ActionOnFrameChanged(FrameDetail frameDetail)
        {
            frameNumber = frameDetail.FrameNumber;
            frameTotal = System.Math.Max(1, frameDetail.FrameTotal);

            UiRoot.ForEach("FrameSlider", element =>
            {
                if (!(element is SliderInt slider)) return;
                slider.highValue = frameTotal;
                slider.SetValueWithoutNotify(frameNumber);
            });
        }
    }
}
