using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;

namespace TemperaMental.Ui.Settings.App
{
    // 2-Lane on the Setup page: one button per colour, lit while on.
    public class EmitterSettingsUIManager : MonoBehaviour
    {
        static readonly string[] Names = { "TwoLaneBlue", "TwoLaneRed", "TwoLaneYellow", "TwoLaneGreen" };

        private void Start()
        {
            var emitters = UiRoot.Find<EmitterSettingsEventController>();
            for (int i = 0; i < Names.Length; i++)
            {
                int emitterId = i;
                UiRoot.Bind(Names[i], () => emitters.OnClickTwoLane(emitterId), tip: "2-Lane for this colour");
            }

            bool[] twoLanes = EmitterSettingsManager.CurrentTwoLanes;
            for (int i = 0; twoLanes != null && i < twoLanes.Length; i++) ActionOnEmitterTwoLaneChanged(i, twoLanes[i]);
        }

        public void ActionOnEmitterTwoLaneChanged(int emitterId, bool isTwoLane)
        {
            if (emitterId >= 0 && emitterId < Names.Length) UiRoot.SetClass(Names[emitterId], "btn--on", isTwoLane);
        }
    }
}
