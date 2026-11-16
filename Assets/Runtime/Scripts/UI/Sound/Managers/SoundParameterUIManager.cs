using TemperaMental.Midi.Core;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Sound
{
    // The Sound page: every one of the Tempera's parameters as a slider (the damper as an On / Off button), in three
    // sections. Emitters shows the four colours side by side; Effects in two columns; Tracks has the track volumes with
    // Arm, the modulator sizes, and what Hold plays. Built from SoundParameterManager.Parameters.
    // A value set in the current frame (Per frame) is highlighted; an unset one is dimmed. Right-click unsets.
    public class SoundParameterUIManager : MonoBehaviour
    {
        [SerializeField] SoundParameterManager parameterManager;

        const int Count = 101;
        const int TracksSection = 2;

        SliderInt[] sliders;
        Label[] values;
        VisualElement[] cells;
        Button[] switches;

        readonly int[] shownValues = new int[Count];
        readonly int[] shownKinds = new int[Count];
        bool isBuilt;

        int section;
        bool isPerFrame;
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
            UiRoot.Bind("LoadSends", () => sound.OnClickToggleLoadSends(), tip: "Loading a file sends its sound values");
            UiRoot.Bind("PerFrame", () => sound.OnClickTogglePerFrame(), tip: "Slider moves go into the current frame");
            ShowSubtitle();
        }

        private void Build(VisualElement root)
        {
            var parameters = SoundParameterManager.Parameters;
            int count = Mathf.Min(Count, parameters.Length);
            sliders = new SliderInt[count];
            values = new Label[count];
            cells = new VisualElement[count];
            switches = new Button[count];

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

            // Effects: two columns
            VisualElement effects = root.Q("SoundEffects");
            effects.style.flexDirection = FlexDirection.Row;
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
            effects.Add(left);
            effects.Add(right);

            // Tracks: volumes with Arm on the left, modulators on the right, what Hold plays underneath
            VisualElement tracks = root.Q("SoundTracks");
            tracks.style.flexDirection = FlexDirection.Column;
            var columns = new VisualElement { style = { flexDirection = FlexDirection.Row } };
            VisualElement volumes = Column(), modulators = Column();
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
            columns.Add(volumes);
            columns.Add(modulators);
            tracks.Add(columns);

            var hold = new VisualElement();
            hold.AddToClassList("sound-hold");
            UiRoot.AddSectionLayer(hold);
            hold.Add(Caption("HOLD PLAYS"));
            hold.Add(Stepper("HoldNote", "C4"));
            hold.Add(new VisualElement { style = { width = 16 } });
            hold.Add(Caption("VELOCITY"));
            hold.Add(Stepper("Velocity", "100"));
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

        private static VisualElement Column()
        {
            // each column of parameters is a plate of its own
            var column = new VisualElement();
            column.AddToClassList("sound-col");
            UiRoot.AddSectionLayer(column);
            return column;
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
            label.style.marginBottom = 0;
            label.style.marginRight = 10;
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
            label.style.marginLeft = 6;
            label.style.marginRight = 6;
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
                var button = new Button { text = "-" };
                button.AddToClassList("btn");
                button.AddToClassList("btn--small");
                button.style.flexGrow = 1;
                button.clicked += () => parameterManager.ToggleSwitch(index);
                switches[index] = button;
                cell.Add(button);
            }
            else
            {
                var slider = new SliderInt(0, 127) { value = 64, fill = true };
                slider.AddToClassList("slider");
                slider.RegisterValueChangedCallback(evt => parameterManager.SetValue(index, evt.newValue));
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
                parameterManager.UnsetValue(index);
                evt.StopPropagation();
            }, TrickleDown.TrickleDown);

            return cell;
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

            if (sliders[index] != null) sliders[index].SetValueWithoutNotify(isSet ? value : 64);

            string text = !isSet ? "-" : switches[index] != null ? (value >= 64 ? "On" : "Off") : value.ToString();
            values[index].text = text;
            values[index].EnableInClassList("sound-value--this", isThisFrame);
            if (switches[index] != null)
            {
                switches[index].text = text;
                switches[index].EnableInClassList("btn--on", isSet && value >= 64);
            }

            cells[index].EnableInClassList("sound-cell--unset", !isSet);
        }

        public void ActionOnLoadSendsChanged(bool isOn)
        {
            UiRoot.SetText("LoadSendsValue", isOn ? "On" : "Off");
            UiRoot.SetClass("LoadSends", "row-btn--on", isOn);
        }

        public void ActionOnPerFrameChanged(bool isOn, int currentFrame)
        {
            isPerFrame = isOn;
            frameNumber = currentFrame;
            UiRoot.SetText("PerFrameValue", isOn ? "On" : "Off");
            UiRoot.SetClass("PerFrame", "row-btn--on", isOn);
            UiRoot.SetText("UnsetAll", isOn ? "Unset frame" : "Unset all");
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
            if (isPerFrame)
            {
                text = $"Per frame: a change goes into frame {frameNumber} and lasts until a later frame changes it. " +
                       "Highlighted values are set in this frame. Right-click a slider to unset it.";
            }
            else if (section == TracksSection)
            {
                text = $"Arm gets a track ready to record audio on the Tempera: it sends notes 100 to 107 on the Control " +
                       $"channel ({controlChannel}). Lit means armed.";
            }
            else
            {
                text = "Sent as you move them. - means not set: the Tempera can't report its settings. Set values are " +
                       "saved with the sequence. Right-click a slider to unset it.";
            }
            UiRoot.SetText("SoundSubtitle", text);
        }
    }
}
