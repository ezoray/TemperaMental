using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Transforms;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.UI.Settings.Transforms
{
    // The selected transform's mode: Simple or Individual, in the Transform page's Settings (off for Swap, which
    // has no individual mode).
    public class TransformModeSettingsUIManager : MonoBehaviour
    {
        TransformMode mode;

        private void Start()
        {
            var transforms = UiRoot.Find<TransformEventController>();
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
            UiRoot.SetSeg("TransformModeSeg", (int)mode);
        }

        public void ActionOnTransformChanged(TransformType transformType, TransformDetail transformDetail)
        {
            currentType = transformType;
            ShowMode(transformDetail.TransformMode);

            bool hasModes = transformType != TransformType.Swap;
            UiRoot.SetEnabled("TransformModeField", hasModes);
        }
    }
}
