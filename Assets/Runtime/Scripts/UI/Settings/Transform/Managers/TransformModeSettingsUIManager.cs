using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Transforms;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.Transforms
{
    // The selected transform's mode: Simple or Individual, in the Transform row and on the page (off for Swap, which
    // has no individual mode).
    public class TransformModeSettingsUIManager : MonoBehaviour
    {
        string[] modeNames;
        TransformMode mode;

        private void Awake()
        {
            modeNames = new string[2];
            modeNames[(int)TransformMode.Simple] = ConfigRegistry.Transform.SimpleMode;
            modeNames[(int)TransformMode.Individual] = ConfigRegistry.Transform.IndividualMode;
        }

        private void Start()
        {
            var transforms = UiRoot.Find<TransformEventController>();
            UiRoot.Bind("TransformMode", () => transforms.OnClickChangeCurrentTransformMode(), tip: "Simple or Individual");
            UiRoot.BindSeg("TransformModeSeg", index => { if (index != (int)mode) transforms.OnClickChangeCurrentTransformMode(); });
        }

        TransformType currentType;

        public void ActionOnTransformModeChanged(TransformType transformType, TransformMode transformMode)
        {
            if (transformType != currentType) return;
            ShowMode(transformMode);
        }

        private void ShowMode(TransformMode newMode)
        {
            mode = newMode;
            UiRoot.SetText("TransformModeValue", modeNames[(int)mode]);
            UiRoot.SetSeg("TransformModeSeg", (int)mode);
        }

        public void ActionOnTransformChanged(TransformType transformType, TransformDetail transformDetail)
        {
            currentType = transformType;
            ShowMode(transformDetail.TransformMode);

            bool hasModes = transformType != TransformType.Swap;
            UiRoot.SetEnabled("TransformMode", hasModes);
            UiRoot.SetEnabled("TransformModeSeg", hasModes);
        }
    }
}
