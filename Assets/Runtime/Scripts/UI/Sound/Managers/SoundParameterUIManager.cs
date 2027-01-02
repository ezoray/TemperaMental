using TemperaMental.Core;
using TemperaMental.Midi.Core;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Sound
{
    // The Sound page: every one of the Tempera's parameters as a slider (the damper as an Off / On switch), in three
    // sections, each with its help at the foot. Emitters shows the four colours side by side; Effects in two columns;
    // Tracks has the track volumes with Arm and the modulator sizes as two columns, and Hold's note and velocity in a
    // section under them. Built from SoundParameterManager.Parameters. Where a change goes (the sequence, a frame, or the frames as they play) is a switch at the page's head, Load
    // sends one in Setup › Settings.
    // A value set in the current frame is highlighted, one being recorded into the frames is red; an unset one has a hollow
    // knob at 0 and "-" for its value. Right-click unsets, with Shift in every frame.
    public class SoundParameterUIManager : MonoBehaviour
    {
        [SerializeField] SoundParameterManager parameterManager;

        const int Count = 101;
        const int TracksSection = 2;

        SliderInt[] sliders;
        Label[] values;
        VisualElement[] cells;
        VisualElement[] switches;

        readonly int[] shownValues = new int[Count];
        readonly int[] shownKinds = new int[Count];
        bool isBuilt;

        int section;
        int frameNumber = 1;
        int controlChannel = 16;

        private void Awake()
        {
            for (int i = 0; i < Count; i++) shownValues[i] = SoundParameterManager.Unset;
            UiRoot.Do(Build);
        }

        private void Start()
        {
            var sound = UiRoot.Find<SoundEventController>();
            UiRoot.Bind("SendAll", () => sound.OnClickSendAllParameters(), tip: "Send every set value to the Tempera");
            UiRoot.Bind("UnsetAll", () => sound.OnClickUnsetAllParameters());
            // LoadSends has no element of its own now (UiRoot.Press can still press it by name); the control is the
            // switch, which carries the tooltip
            UiRoot.Bind("LoadSends", () => sound.OnClickToggleLoadSends());
            UiRoot.BindSeg("LoadSendsSeg", index => { if ((index == 1) != isLoadSends) sound.OnClickToggleLoadSends(); });
            UiRoot.BindSeg("SoundTargetSeg", index => sound.OnPickTarget(index));
            UiRoot.Tip("LoadSendsSeg", "Loading a file sends its canvas and Sound values");
            UiRoot.Tip("SoundTargetSeg", "Slider moves are for the whole sequence", option: 0);
            UiRoot.Tip("SoundTargetSeg", "Slider moves go into the current frame", option: 1);
            UiRoot.Tip("SoundTargetSeg", "Slider moves go into the frames as they play", option: 2);
            ShowSubtitle();
        }

        private void Build(VisualElement root)
        {
            var parameters = SoundParameterManager.Parameters;
            int count = Mathf.Min(Count, parameters.Length);
            sliders = new SliderInt[count];
            values = new Label[count];
            cells = new VisualElement[count];
            switches = new VisualElement[count];

            // Emitters: a header of colour circles, then each parameter's row with the four colours
            VisualElement emitters = root.Q("SoundEmitters");
            emitters.style.flexDirection = FlexDirection.Column;
            var head = Row();
            head.Add(Name(""));
            string[] colours = { "Blue", "Red", "Yellow", "Green" };
            for (int colour = 0; colour < 4; colour++)
            {
                var headCell = new VisualElement();
                headCell.AddToClassList("sound-head-cell");
                var circle = new VisualElement { name = "Transform" + colours[colour] + "Head" };
                circle.AddToClassList("emitter");
                circle.AddToClassList("emitter--tiny");
                circle.style.backgroundColor = colour switch { 0 => new Color(0.0f, 0.53f, 1f), 1 => Color.red, 2 => new Color(1f, 0.92f, 0.02f), _ => Color.green };
                headCell.Add(circle);
                head.Add(headCell);
            }
            emitters.Add(head);


            for (int row = 0; row < SoundParameterManager.EmitterRowNames.Length; row++)
            {
                var line = Row();
                line.Add(Name(SoundParameterManager.EmitterRowNames[row]));
                for (int colour = 0; colour < 4; colour++) line.Add(Cell(row * 4 + colour));
                emitters.Add(line);
            }
            AddHelp(emitters);

            // Effects: two columns in the section, help at its foot
            VisualElement effects = root.Q("SoundEffects");
            int firstEffect = SoundParameterManager.EmitterParameterCount;
            int effectCount = SoundParameterManager.EffectParameterCount;
            int half = (effectCount + 1) / 2;
            VisualElement left = Column(), right = Column();
            for (int i = 0; i < effectCount; i++)
            {
                int index = firstEffect + i;
                var line = Row();
                line.Add(Name(parameters[index].Name));
                line.Add(Cell(index));
                (i < half ? left : right).Add(line);
            }
            effects.Add(Columns(left, right));
            AddHelp(effects);

            // Tracks: a section with the volumes (with Arm) and the modulators as two captioned columns, then Hold's
            // note and velocity in a section of their own
            VisualElement tracks = root.Q("SoundTracks");
            var tracksSection = new VisualElement();
            UiRoot.AddSectionLayer(tracksSection);
            tracksSection.AddToClassList("section--grow");
            VisualElement volumes = Column("TRACKS"), modulators = Column("MODULATORS");
            for (int track = 0; track < 8; track++)
            {
                int index = SoundParameterManager.TrackVolumeIndex(track);
                var line = Row();
                line.Add(Name(parameters[index].Name));
                line.Add(Cell(index));
                var arm = new Button { name = $"Arm{track + 1}", text = "Arm" };
                arm.AddToClassList("btn");
                arm.AddToClassList("arm");
                line.Add(arm);
                volumes.Add(line);
            }
            for (int modulator = 0; modulator < 10; modulator++)
            {
                int index = SoundParameterManager.ModulatorIndex(modulator);
                if (index >= count) break;
                var line = Row();
                line.Add(Name(parameters[index].Name));
                line.Add(Cell(index));
                modulators.Add(line);
            }
            tracksSection.Add(Columns(volumes, modulators));
            AddHelp(tracksSection);
            tracks.Add(tracksSection);

            var hold = new VisualElement();
            UiRoot.AddSectionLayer(hold);
            hold.Add(Caption("HOLD"));
            var holdRow = new VisualElement();
            holdRow.AddToClassList("bar-row");
            holdRow.Add(Field("Note", Stepper("HoldNote", "C4")));
            holdRow.Add(new VisualElement { style = { width = 16 } });
            holdRow.Add(Field("Velocity", Stepper("Velocity", "100")));
            holdRow.Add(new VisualElement { style = { flexGrow = 1 } });
            hold.Add(holdRow);
            tracks.Add(hold);

            UiRoot.MarkEnds(root.Q("PageSound"));
            isBuilt = true;
            for (int i = 0; i < count; i++) Show(i);
        }

        private static VisualElement Row()
        {
            var row = new VisualElement();
            row.AddToClassList("sound-row");
            return row;
        }

        // a column of parameters, captioned or not; two side by side in a section
        private static VisualElement Column(string caption = null)
        {
            var column = new VisualElement();
            column.AddToClassList("sound-col");
            if (caption != null)
            {
                var label = new Label(caption);
                label.AddToClassList("cap");
                column.Add(label);
            }
            return column;
        }

        private static VisualElement Columns(VisualElement left, VisualElement right)
        {
            var columns = new VisualElement();
            columns.AddToClassList("sound-columns");
            columns.Add(left);
            columns.Add(right);
            return columns;
        }

        // the section's help at its foot (the same text in each: it says what the shown section needs)
        private static void AddHelp(VisualElement section)
        {
            var filler = new VisualElement();
            filler.AddToClassList("filler");
            section.Add(filler);
            var help = new Label { name = "SoundHelp" };
            help.AddToClassList("hint");
            help.style.marginTop = 10;
            section.Add(help);
        }

        private static VisualElement Field(string text, VisualElement control)
        {
            var field = new VisualElement();
            field.AddToClassList("field");
            field.AddToClassList("field--last");
            var label = new Label(text);
            label.AddToClassList("field-label");
            label.style.width = 72;
            field.Add(label);
            field.Add(control);
            return field;
        }

        private static Label Name(string text)
        {
            var label = new Label(text);
            label.AddToClassList("sound-name");
            return label;
        }

        private static Label Caption(string text)
        {
            var label = new Label(text);
            label.AddToClassList("cap");
            return label;
        }

        private static VisualElement Stepper(string name, string value)
        {
            var stepper = new VisualElement { style = { flexDirection = FlexDirection.Row, alignItems = Align.Center } };
            var down = new Button { name = name + "Down", text = "−" };
            down.AddToClassList("btn");
            down.AddToClassList("btn--square");
            var label = new Label(value) { name = name + "Value" };
            label.AddToClassList("valbox");
            label.style.width = 60;
            label.style.marginLeft = 8;
            label.style.marginRight = 8;
            var up = new Button { name = name + "Up", text = "+" };
            up.AddToClassList("btn");
            up.AddToClassList("btn--square");
            stepper.Add(down);
            stepper.Add(label);
            stepper.Add(up);
            return stepper;
        }

        // a parameter: its slider and value (a switch is a button instead); right-click unsets it
        private VisualElement Cell(int index)
        {
            var cell = new VisualElement { name = $"Sound{index}" };
            cell.AddToClassList("sound-cell");
            cells[index] = cell;

            if (SoundParameterManager.Parameters[index].IsSwitch)
            {
                // Off / On, neither chosen while it's unset
                var seg = new VisualElement();
                seg.AddToClassList("seg");
                seg.AddToClassList("seg--onoff");
                seg.AddToClassList("seg--mini");
                for (int option = 0; option < 2; option++)
                {
                    int optionValue = option == 1 ? 127 : 0;
                    var button = new Button { text = option == 1 ? "On" : "Off" };
                    button.AddToClassList("seg-opt");
                    if (option == 1) button.AddToClassList("seg-opt--yes");
                    button.clicked += () => parameterManager.SetValue(index, optionValue);
                    seg.Add(button);
                }
                switches[index] = seg;
                cell.Add(seg);
            }
            else
            {
                var slider = new SliderInt(0, 127) { value = 64, fill = true };
                slider.AddToClassList("slider");
                slider.RegisterValueChangedCallback(evt => parameterManager.SetValue(index, evt.newValue));
                FollowHand(slider, index);
                sliders[index] = slider;
                cell.Add(slider);
            }

            var value = new Label("-");
            value.AddToClassList("sound-value");
            values[index] = value;
            cell.Add(value);

            cell.RegisterCallback<PointerDownEvent>(evt =>
            {
                if (evt.button != 1) return;
                if (evt.shiftKey) parameterManager.UnsetInEveryFrame(index);
                else parameterManager.UnsetValue(index);
                evt.StopPropagation();
            }, TrickleDown.TrickleDown);

            return cell;
        }

        // when the slider is taken and let go, for a move that's recorded. And an unset slider's knob already sits at 0, so
        // leaving it there changes nothing the slider would report: letting go of it is what sets it to 0. The part that's
        // dragged captures the pointer, so only it hears of the release
        private void FollowHand(SliderInt slider, int index)
        {
            VisualElement track = slider.Q(className: SliderInt.dragContainerUssClassName);
            bool isPressed = false;

            track.RegisterCallback<PointerDownEvent>(evt =>
            {
                isPressed = evt.button == 0;
                if (isPressed) parameterManager.Press(index);
            }, TrickleDown.TrickleDown);
            track.RegisterCallback<PointerUpEvent>(evt =>
            {
                bool isReleased = isPressed && evt.button == 0;
                isPressed = false;

                if (isReleased && slider.value == 0 && shownValues[index] == SoundParameterManager.Unset)
                    parameterManager.SetValue(index, 0);

                if (isReleased) parameterManager.Release();
            }, TrickleDown.TrickleDown);
            // let go of without a release, e.g. as the window loses the pointer
            track.RegisterCallback<PointerCaptureOutEvent>(_ =>
            {
                if (isPressed) parameterManager.Release();
                isPressed = false;
            });
        }

        public void ActionOnParameterShown(int index, int value, int kind)
        {
            if (index < 0 || index >= Count) return;
            shownValues[index] = value;
            shownKinds[index] = kind;
            if (isBuilt) Show(index);
        }

        private void Show(int index)
        {
            if (index >= cells.Length || cells[index] == null) return;

            int value = shownValues[index];
            bool isSet = value != SoundParameterManager.Unset;
            bool isThisFrame = shownKinds[index] == (int)SoundParameterManager.ValueKind.ThisFrame;

            if (sliders[index] != null) sliders[index].SetValueWithoutNotify(isSet ? value : 0);

            string text = !isSet ? "-" : switches[index] != null ? (value >= 64 ? "On" : "Off") : value.ToString();
            values[index].text = text;
            values[index].EnableInClassList("sound-value--this", isThisFrame);
            values[index].EnableInClassList("sound-value--rec", shownKinds[index] == (int)SoundParameterManager.ValueKind.Moving);
            if (switches[index] != null)
            {
                int chosen = !isSet ? -1 : value >= 64 ? 1 : 0;
                int i = 0;
                foreach (VisualElement option in switches[index].Children()) option.EnableInClassList("seg-opt--on", i++ == chosen);
            }

            cells[index].EnableInClassList("sound-cell--unset", !isSet);
        }

        bool isLoadSends;

        public void ActionOnLoadSendsChanged(bool isOn)
        {
            isLoadSends = isOn;
            UiRoot.SetSeg("LoadSendsSeg", isOn ? 1 : 0);
        }

        // (changes go into frames, the current frame)
        public void ActionOnPerFrameChanged(bool isInFrames, int currentFrame)
        {
            frameNumber = currentFrame;
            UiRoot.SetSeg("SoundTargetSeg", (int)parameterManager.Target);
            UiRoot.SetText("UnsetAll", isInFrames ? "Unset frame" : "Unset all");
            ShowSubtitle();
        }

        public void ActionOnSectionChanged(int newSection)
        {
            section = newSection;
            ShowSubtitle();
        }

        public void ActionOnControlChannelChanged(int channel)
        {
            controlChannel = channel;
            ShowSubtitle();
        }

        private void ShowSubtitle()
        {
            string text;
            if (parameterManager.Target == SoundTarget.Frame)
            {
                text = $"Frame: a change goes into frame {frameNumber} and lasts until a later frame changes it. Right-click " +
                       "unsets a highlighted value in this frame, Shift + right-click in every frame.";
            }
            else if (parameterManager.Target == SoundTarget.Moves)
            {
                text = "Rec moves: while playing, moves go into the frames as they pass; stopped, into the current frame. " +
                       "Right-click unsets a value in this frame, Shift + right-click in every frame.";
            }
            else if (section == TracksSection)
            {
                text = $"Arm gets a track ready to record audio on the Tempera: it sends notes 100 to 107 on the Control " +
                       $"channel ({controlChannel}). Lit means armed.";
            }
            else
            {
                text = "Changed values are sent in real time and saved with the sequence. - means not set: the Tempera " +
                       "can't report its own. Right-click a slider to unset it.";
            }
            UiRoot.SetText("SoundHelp", text);
        }
    }
}
