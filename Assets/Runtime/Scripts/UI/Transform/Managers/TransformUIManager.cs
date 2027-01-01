using System;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Frames;
using TemperaMental.Logs;
using TemperaMental.Transforms;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Transforms
{
    // The Transform page: the type (a dot beside each that repeats), its active emitters, the rate, Latch, Wrap and
    // Overlap, the direction pad, Random count and Reset. A hint says what the selected transform will do, and how many
    // emitters are covered by others.
    public class TransformUIManager : MonoBehaviour
    {
        static readonly string[] EmitterNames = { "TransformBlue", "TransformRed", "TransformYellow", "TransformGreen" };
        static readonly string[] EmitterKeys = { "TransformEmitter/Blue", "TransformEmitter/Red", "TransformEmitter/Yellow", "TransformEmitter/Green" };
        static readonly string[] Colours = { "Blue", "Red", "Yellow", "Green" };
        // Up, Down, Left, Right: the order of TransformDirections' bits and of the buttons' values
        static readonly string[] DirectionNames = { "DirUp", "DirDown", "DirLeft", "DirRight" };
        static readonly string[] DirectionKeys = { "Direction/Up", "Direction/Down", "Direction/Left", "Direction/Right" };
        // the Transform switch's options from left to right, as in Main.uxml. TransformType's own order is the one in which
        // latched transforms act on a beat
        static readonly TransformType[] TypeOrder =
            { TransformType.Shift, TransformType.Swap, TransformType.Rotate, TransformType.Flip, TransformType.Random };

        // the theme's .running-dot, and how far it is from its word
        const float DotSize = 8f;
        const float DotGap = 6f;

        // the rate as a number of beats (RatePairs' values), passed on to TransformEventController
        [SerializeField] UnityEvent<float> onTransformRateChanged;

        TransformEventController transforms;
        TransformManager manager;
        FrameManager frames;

        float[] transformRates;
        string[] rateLabels;

        TransformType type;
        bool isLatched;
        bool isWrapping;
        int rate = 1;
        TransformDirections currentDirections;
        TransformMode mode;
        // the colour being edited in Individual mode
        int selectedEmitter;
        TransformOverlap overlap;
        // the current frame's emitters that don't show (Overlap)
        int coveredCount;

        // Swap has no Individual mode, so it always works as Simple
        bool IsIndividual => mode == TransformMode.Individual && type != TransformType.Swap;

        private void Awake()
        {
            int count = ConfigRegistry.Transform.RatePairs.Count;
            transformRates = new float[count];
            rateLabels = new string[count];
            for (int i = 0; i < count; i++)
            {
                transformRates[i] = ConfigRegistry.Transform.RatePairs[i].Value;
                rateLabels[i] = ConfigRegistry.Transform.RatePairs[i].Label;
            }
        }

        private void Start()
        {
            transforms = UiRoot.Find<TransformEventController>();
            manager = UiRoot.Find<TransformManager>();
            frames = UiRoot.Find<FrameManager>();

            UiRoot.BindSeg("TransformTypeSeg", option => transforms.OnClickSetTransformType((int)TypeOrder[option]));
            for (int i = 0; i < TypeOrder.Length; i++)
            {
                TransformType transformType = TypeOrder[i];
                UiRoot.BindKey(KeyOf(transformType), () => transforms.OnClickSetTransformType((int)transformType), "TransformTypeSeg",
                    tip: transformType.ToString(), option: i);
            }
            UiRoot.ForEach("TransformTypeSeg", PlaceDots);

            for (int i = 0; i < EmitterNames.Length; i++)
            {
                int emitterId = i;
                UiRoot.Bind(EmitterNames[i], () => transforms.OnClickSelectEmitter(emitterId), EmitterKeys[i]);
            }

            for (int i = 0; i < DirectionNames.Length; i++)
            {
                int direction = i;
                // Rotate is the only transform without all four
                UiRoot.Bind(DirectionNames[i], () => transforms.OnClickDirection(direction), DirectionKeys[i], true,
                    whenLocked: () => LogMan.LogTemp("Rotate has only Left and Right"));
            }

            UiRoot.BindSeg("LatchSeg", index => { if ((index == 1) != isLatched) transforms.OnClickToggleLatching(); });
            UiRoot.BindKey("Transform/Latch", () => transforms.OnClickToggleLatching(), "LatchSeg", tip: "Latch");
            UiRoot.BindSeg("WrapSeg", index => { if ((index == 1) != isWrapping) transforms.OnClickToggleWrapping(); });
            UiRoot.BindKey("Transform/Wrap", () => transforms.OnClickToggleWrapping(), "WrapSeg", tip: "Wrap",
                whenLocked: () => LogMan.LogTemp("Only Shift wraps"));
            UiRoot.BindSeg("OverlapSeg", index => transforms.OnClickOverlap(index));
            UiRoot.BindKey("Transform/Overlap", () => transforms.OnClickNextOverlap(), "OverlapSeg");
            UiRoot.Tip("OverlapSeg", "An emitter that lands on another is deleted", 0, "Transform/Overlap");
            UiRoot.Tip("OverlapSeg", "An emitter that lands on another goes under it", 1, "Transform/Overlap");
            UiRoot.Tip("OverlapSeg", "An emitter that lands on another goes over it", 2, "Transform/Overlap");
            UiRoot.Bind("TransformReset", () => transforms.OnReset(), "Transform/Reset", tip: "Reset every transform");

            UiRoot.BindSeg("RateSeg", index =>
            {
                if (index < 0 || index >= transformRates.Length) return;
                onTransformRateChanged?.Invoke(transformRates[index]);

                // nothing raises the new rate back to this page, so show it (and the hint's "every N beats") here
                ShowRate((int)transformRates[index]);
                ShowHint();
            });

            UiRoot.ForEach("RandomCount", element =>
            {
                if (!(element is SliderInt slider)) return;
                slider.highValue = ConfigRegistry.Grid.MaxEmitters;
                slider.RegisterCallback<PointerDownEvent>(_ => transforms.ActionOnRandomSliderPressed(), TrickleDown.TrickleDown);
                slider.RegisterValueChangedCallback(evt =>
                {
                    UiRoot.SetText("RandomCountValue", evt.newValue.ToString());
                    transforms.ActionOnRandomValueChanged(evt.newValue);
                });
            });

            manager.OverlapChanged += ShowOverlap;
            manager.RandomStepChanged += ShowHint;
            manager.RunningChanged += ShowRunning;
            frames.TransformRecordingChanged += ActionOnRecResultsChanged;
            ShowRate(rate);
            ShowCircles();
            ShowOverlap(manager.Overlap);
            ShowRunning(manager.Running);
        }

        private void OnDestroy()
        {
            if (manager != null)
            {
                manager.OverlapChanged -= ShowOverlap;
                manager.RandomStepChanged -= ShowHint;
                manager.RunningChanged -= ShowRunning;
            }
            if (frames != null) frames.TransformRecordingChanged -= ActionOnRecResultsChanged;
        }

        private void ActionOnRecResultsChanged(bool isOn) => ShowHint();

        private void ShowOverlap(TransformOverlap newOverlap)
        {
            overlap = newOverlap;
            UiRoot.SetSeg("OverlapSeg", (int)overlap);
            ShowHint();
        }

        private static string KeyOf(TransformType transformType) => $"Transform/{transformType}";

        // a dot beside each type that repeats, and its tooltip says so: the rest of the page is about the type chosen.
        // `running` has a bit for each TransformType
        private static void ShowRunning(int running)
        {
            UiRoot.ForEach("TransformTypeSeg", types =>
            {
                for (int i = 0; i < types.childCount; i++)
                    types[i].Q(className: "running-dot")?.EnableInClassList("running-dot--shown", IsRunning(running, TypeOrder[i]));
            });

            foreach (TransformType transformType in TypeOrder)
            {
                UiRoot.SetTip("key:" + KeyOf(transformType), IsRunning(running, transformType)
                    ? $"{transformType} is latched: it repeats while stopped"
                    : transformType.ToString());
            }
        }

        private static bool IsRunning(int running, TransformType transformType) => (running & (1 << (int)transformType)) != 0;

        // each dot just right of its word, which is centred in its option. The option's edge, which it only has while it's
        // chosen, moves what's in it, so that is taken off
        private static void PlaceDots(VisualElement types)
        {
            foreach (VisualElement type in types.Children())
            {
                VisualElement dot = type.Q(className: "running-dot");
                if (dot == null || !(type is Button option)) continue;

                void Place()
                {
                    float word = option.MeasureTextSize(option.text, 0, VisualElement.MeasureMode.Undefined, 0,
                        VisualElement.MeasureMode.Undefined).x;

                    dot.style.left = (option.layout.width + word) / 2 + DotGap - option.resolvedStyle.borderLeftWidth;
                    dot.style.top = (option.layout.height - DotSize) / 2 - option.resolvedStyle.borderTopWidth;
                }

                option.RegisterCallback<GeometryChangedEvent>(_ => Place());
                dot.RegisterCallback<GeometryChangedEvent>(_ => Place());
            }
        }

        // the old rate slider's path, kept for the scene's listener
        public void ActionOnRateSliderChanged(float sliderValue)
        {
            int index = Mathf.Clamp((int)sliderValue, 0, transformRates.Length - 1);
            onTransformRateChanged?.Invoke(transformRates[index]);
        }

        public void ActionOnTransformsReset(TransformActiveEmitters activeEmitters)
        {
            isLatched = false;
            isWrapping = false;
            ShowRow();
            SetDirectionsLit(TransformDirections.None, false);
            SetActiveEmitters(activeEmitters);
            // Reset all chooses Blue again in Individual mode (the mode itself stays): the hint names it
            if (mode == TransformMode.Individual) selectedEmitter = LowestColour(activeEmitters);
            ShowRate(1);
            ShowHint();
        }

        public void ActionOnDirectionLatchStateChanged(TransformDirections direction, bool latched)
        {
            for (int i = 0; i < DirectionNames.Length; i++)
            {
                if (direction == (TransformDirections)(1 << i)) UiRoot.SetClass(DirectionNames[i], "btn--on", latched);
            }

            currentDirections = latched ? currentDirections | direction : currentDirections & ~direction;
            ShowHint();
        }

        public void ActionOnLatchStateChanged(bool isOn)
        {
            isLatched = isOn;
            if (!isOn) currentDirections = TransformDirections.None;
            ShowRow();
            for (int i = 0; i < DirectionNames.Length; i++)
            {
                UiRoot.SetRepeatSuppressed(DirectionNames[i], isOn);
                if (!isOn) UiRoot.SetClass(DirectionNames[i], "btn--on", false);
            }
            ShowHint();
        }

        public void ActionWrapStateChanged(bool isOn)
        {
            isWrapping = isOn;
            ShowRow();
        }

        public void ActionOnRemoveEmitter(EmitterDetail emitterDetail) => ShowCounts(emitterDetail.EmitterCount, emitterDetail.CoveredCount);

        public void ActionOnAddEmitter(EmitterDetail emitterDetail) => ShowCounts(emitterDetail.EmitterCount, emitterDetail.CoveredCount);

        public void ActionOnFrameChanged(FrameDetail frameDetail) => ShowCounts(frameDetail.EmitterCount, frameDetail.Covered.Count);

        private void ShowCounts(int emitters, int covered)
        {
            ShowRandomCount(emitters);

            if (covered == coveredCount) return;

            coveredCount = covered;
            ShowHint();
        }

        public void ActionOnEmitterSelected(int emitterId, TransformDetail transformDetail)
        {
            if (transformDetail.TransformMode == TransformMode.Simple) SetActiveEmitters(transformDetail.ActiveEmitters);
            else SetSingleEmitter(emitterId);

            mode = transformDetail.TransformMode;
            selectedEmitter = emitterId;
            ShowCircles();
            ShowDirections(transformDetail);
            ShowRate(transformDetail.Rate);
            // in Individual mode each colour has its own directions and rate, so the hint changes with the colour
            ShowHint();
        }

        public void ActionOnTransformEmitterToggled(int emitterId, bool isActive)
        {
            if (emitterId >= 0 && emitterId < EmitterNames.Length) UiRoot.SetClass(EmitterNames[emitterId], "emitter--dim", !isActive);
        }

        public void ActionOnTransformChanged(TransformType transformType, TransformDetail transformDetail)
        {
            type = transformType;
            isLatched = transformDetail.IsLatched;
            mode = transformDetail.TransformMode;
            if (mode == TransformMode.Individual) selectedEmitter = LowestColour(transformDetail.ActiveEmitters);

            SetActiveEmitters(transformDetail.ActiveEmitters);
            ShowCircles();
            UiRoot.SetSeg("TransformTypeSeg", Array.IndexOf(TypeOrder, transformType));
            UiRoot.SetEnabled("WrapField", transformType == TransformType.Shift);

            for (int i = 0; i < DirectionNames.Length; i++)
            {
                UiRoot.SetEnabled(DirectionNames[i], ((int)transformDetail.AllowedDirections & (1 << i)) != 0);
            }

            ShowRow();
            ShowDirections(transformDetail);
            ShowRate(transformDetail.Rate);
            ShowHint();
        }

        private void ShowDirections(TransformDetail transformDetail)
        {
            currentDirections = TransformDirections.None;
            for (int i = 0; i < DirectionNames.Length; i++)
            {
                bool inLatchableMask = ((int)transformDetail.LatchableDirections & (1 << i)) != 0;
                bool latched = transformDetail.IsLatched && inLatchableMask;
                UiRoot.SetRepeatSuppressed(DirectionNames[i], latched);

                bool isLit = latched && ((int)transformDetail.CurrentDirections & (1 << i)) != 0;
                UiRoot.SetClass(DirectionNames[i], "btn--on", isLit);
                if (isLit) currentDirections |= (TransformDirections)(1 << i);
            }
        }

        private void SetDirectionsLit(TransformDirections directions, bool latched)
        {
            currentDirections = directions;
            for (int i = 0; i < DirectionNames.Length; i++)
            {
                UiRoot.SetRepeatSuppressed(DirectionNames[i], latched);
                UiRoot.SetClass(DirectionNames[i], "btn--on", ((int)directions & (1 << i)) != 0);
            }
        }

        private void ShowRow()
        {
            UiRoot.SetSeg("LatchSeg", isLatched ? 1 : 0);
            UiRoot.SetSeg("WrapSeg", isWrapping ? 1 : 0);
        }

        private void ShowRate(int newRate)
        {
            rate = newRate;
            UiRoot.SetSeg("RateSeg", Array.IndexOf(transformRates, (float)newRate));
        }

        private void ShowRandomCount(int count)
        {
            UiRoot.ForEach("RandomCount", element => { if (element is SliderInt slider) slider.SetValueWithoutNotify(count); });
            UiRoot.SetText("RandomCountValue", count.ToString());
        }

        // a circle's click turns its colour on or off for the transform shown (each has its own) or, in
        // Individual mode, chooses whose directions and rate are being set
        private void ShowCircles()
        {
            UiRoot.SetText("TransformColoursCaption", IsIndividual ? "COLOUR TO SET" : "ACTIVE EMITTERS");

            for (int i = 0; i < EmitterNames.Length; i++)
                UiRoot.SetTip(EmitterNames[i], IsIndividual ? $"Set {Colours[i]}'s directions and rate" : $"Turn {Colours[i]} on or off for {type}");
        }

        private void ShowHint()
        {
            string every = rate <= 1 ? "beat" : $"{rate} beats";
            string colour = IsIndividual ? Colours[selectedEmitter] + " " : "";
            string who = IsIndividual ? $"{Colours[selectedEmitter]}: " : "";
            string hint, tip = "";

            if (!isLatched)
            {
                hint = type == TransformType.Random
                    ? $"Right adds {RandomStep} {colour}{(RandomStep == 1 ? "emitter" : "emitters")} at random, Left removes {RandomStep}. Up and Down change how many."
                    : $"Press a direction to {type} {colour}once.";
                tip = "Latch makes it repeat at the rate while stopped.";
            }
            else if (currentDirections == TransformDirections.None)
            {
                hint = $"{type} is latched: press directions to choose what {colour}repeats.";
            }
            else if (rate <= 0)
            {
                hint = $"{type} is latched: {who}{DescribeLatched()}, but Rate is Off, so nothing repeats. Pick a rate.";
            }
            else
            {
                hint = $"{type} is latched: {who}{DescribeLatched()} every {every} while stopped.";
                tip = frames != null && frames.IsRecordingTransforms
                    ? "Each result becomes a new frame."
                    : "Rec results adds each result as a new frame.";
            }

            // emitters that can't be seen matter more than a tip
            if (coveredCount > 0) tip = DescribeCovered();

            UiRoot.SetText("TransformHint", tip.Length > 0 ? $"{hint} {tip}" : hint);
        }

        private string DescribeCovered()
        {
            bool isOne = coveredCount == 1;
            string emitters = isOne ? "1 covered emitter" : $"{coveredCount} covered emitters";

            return overlap == TransformOverlap.Delete
                ? $"With Overlap at Delete, the next change deletes the {emitters}."
                : $"{emitters} {(isOne ? "shows" : "show")} again when the way is clear.";
        }

        private static int LowestColour(TransformActiveEmitters emitters)
        {
            for (int i = 0; i < Colours.Length; i++)
            {
                if (((int)emitters & (1 << i)) != 0) return i;
            }

            return 0;
        }

        private int RandomStep => manager != null ? manager.RandomStep : 1;

        // what repeats: "up and left", or for Random, which latches only one of the two, "adds 2" or "removes 2"
        private string DescribeLatched()
        {
            if (type != TransformType.Random) return Describe(currentDirections);

            return $"{((currentDirections & TransformDirections.Right) != 0 ? "adds" : "removes")} {RandomStep}";
        }

        private static string Describe(TransformDirections directions)
        {
            var parts = new System.Collections.Generic.List<string>();
            if ((directions & TransformDirections.Up) != 0) parts.Add("up");
            if ((directions & TransformDirections.Down) != 0) parts.Add("down");
            if ((directions & TransformDirections.Left) != 0) parts.Add("left");
            if ((directions & TransformDirections.Right) != 0) parts.Add("right");
            return string.Join(" and ", parts);
        }

        private void SetSingleEmitter(int emitterId)
        {
            for (int i = 0; i < EmitterNames.Length; i++) UiRoot.SetClass(EmitterNames[i], "emitter--dim", i != emitterId);
        }

        private void SetActiveEmitters(TransformActiveEmitters activeEmitters)
        {
            for (int i = 0; i < EmitterNames.Length; i++)
            {
                UiRoot.SetClass(EmitterNames[i], "emitter--dim", ((int)activeEmitters & (1 << i)) == 0);
            }
        }
    }
}
