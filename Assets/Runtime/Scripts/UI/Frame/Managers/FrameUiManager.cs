using System.Collections.Generic;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Midi.Playbacks;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Frames
{
    // Frame stepping under the grid (Start, Prev, the frame slider, Next, End), the colour circles above it, and the
    // Sequence strip on Compose and Play: the seven frames around the current one, drawn small from the published
    // frames, the current one ringed. Moving the slider or clicking a frame in the strip goes to that frame, and seeks
    // there while playing.
    public class FrameUIManager : MonoBehaviour
    {
        const int StripCount = 7;
        static readonly string[] DrawNames = { "DrawBlue", "DrawRed", "DrawYellow", "DrawGreen" };
        static readonly string[] DrawKeys = { "Emitter/Blue", "Emitter/Red", "Emitter/Yellow", "Emitter/Green" };

        FrameEventController frames;
        FrameSequenceEventController sequence;

        int frameNumber = 1;
        int frameTotal = 1;

        FrameManager frameManager;
        readonly List<StripCell> stripCells = new List<StripCell>();
        FrameSnapshot[] shownSequence;
        int shownIndex = -1;
        Color[] colours;
        static readonly Color EmptyCell = new Color32(0x2E, 0x31, 0x37, 0xFF);

        // one frame in a strip (the strip is on two pages, so each frame number has two of these)
        sealed class StripCell
        {
            public VisualElement Root;
            public VisualElement Thumb;
            public Label Number;
            public int Slot;
            public ulong[] Groups;
        }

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

            frameManager = UiRoot.Find<FrameManager>();
            var grid = Applications.Config.ConfigRegistry.Grid;
            colours = new[] { grid.EmitterBlue, grid.EmitterRed, grid.EmitterYellow, grid.EmitterGreen };
            UiRoot.ForEach("SequenceCells", BuildStrip);
        }

        private void BuildStrip(VisualElement cells)
        {
            for (int slot = 0; slot < StripCount; slot++)
            {
                var cell = new StripCell { Root = new VisualElement(), Thumb = new VisualElement(), Number = new Label(), Slot = slot };
                cell.Root.AddToClassList("seq-cell");
                cell.Thumb.AddToClassList("seq-thumb");
                cell.Number.AddToClassList("seq-number");
                cell.Thumb.generateVisualContent += context => DrawThumb(context, cell);
                // the thumbnail's height gives way in a short window (Studio.uss): its width follows, so it stays square
                VisualElement thumb = cell.Thumb;
                thumb.RegisterCallback<GeometryChangedEvent>(evt =>
                {
                    float side = Mathf.Round(evt.newRect.height);
                    if (Mathf.Abs(evt.newRect.width - side) > 0.5f) thumb.style.width = side;
                });
                cell.Root.Add(cell.Thumb);
                cell.Root.Add(cell.Number);
                cell.Root.RegisterCallback<ClickEvent>(_ => GoTo(FirstShown() + cell.Slot));
                cells.Add(cell.Root);
                stripCells.Add(cell);
            }
        }

        // the first frame number in the strip: the current one in the middle, but never past either end
        private int FirstShown() => Mathf.Clamp(frameNumber - StripCount / 2, 1, Mathf.Max(1, frameTotal - StripCount + 1));

        // the strip follows the published frames (republished on every change) and the current frame
        private void Update()
        {
            if (frameManager == null || stripCells.Count == 0) return;
            FrameSnapshot[] sequence = frameManager.PublishedSequence;
            int index = frameManager.CurrentFrameIndex;
            if (sequence == shownSequence && index == shownIndex) return;
            shownSequence = sequence;
            shownIndex = index;
            ShowStrip();
        }

        private void ShowStrip()
        {
            int total = shownSequence != null ? shownSequence.Length : 0;
            int first = FirstShown();
            foreach (StripCell cell in stripCells)
            {
                int number = first + cell.Slot;
                bool isShown = number <= total;
                cell.Root.EnableInClassList("seq-cell--empty", !isShown);
                cell.Root.pickingMode = isShown ? PickingMode.Position : PickingMode.Ignore;
                cell.Root.EnableInClassList("seq-cell--current", number == frameNumber);
                cell.Number.text = isShown ? number.ToString() : "";
                cell.Groups = isShown ? shownSequence[number - 1].StartGroups : null;
                cell.Thumb.MarkDirtyRepaint();
            }
            UiRoot.SetText("SequenceCaption", $"SEQUENCE  ·  {frameNumber} OF {frameTotal}");
        }

        // the frame's emitters as the grid shows them, column by column, top row first (bit = x * 8 + row)
        private void DrawThumb(MeshGenerationContext context, StripCell cell)
        {
            Rect area = cell.Thumb.contentRect;
            if (area.width < 8f || area.height < 8f) return;

            float pitchX = (area.width - 1f) / 8f, pitchY = (area.height - 1f) / 8f;
            float size = Mathf.Min(pitchX, pitchY) - 2f;
            var painter = context.painter2D;

            for (int colour = -1; colour < 4; colour++)
            {
                painter.fillColor = colour < 0 ? EmptyCell : colours[colour];
                painter.BeginPath();
                bool isAny = false;
                for (int bit = 0; bit < 64; bit++)
                {
                    int owner = -1;
                    for (int c = 0; cell.Groups != null && c < 4; c++)
                        if ((cell.Groups[c] >> bit & 1UL) != 0) owner = c;
                    if (owner != colour) continue;

                    float x = area.x + 1f + (bit / 8) * pitchX, y = area.y + 1f + (bit % 8) * pitchY;
                    painter.MoveTo(new Vector2(x, y));
                    painter.LineTo(new Vector2(x + size, y));
                    painter.LineTo(new Vector2(x + size, y + size));
                    painter.LineTo(new Vector2(x, y + size));
                    painter.ClosePath();
                    isAny = true;
                }
                if (isAny) painter.Fill();
            }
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
                // the value before the range: a range that ends below the slider's value makes it report a move to the
                // new end, which went to the last frame. And after it, for a longer range
                slider.SetValueWithoutNotify(frameNumber);
                slider.highValue = frameTotal;
                slider.SetValueWithoutNotify(frameNumber);
            });

            if (stripCells.Count > 0) ShowStrip();
        }
    }
}
