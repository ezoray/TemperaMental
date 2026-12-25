using TemperaMental.Applications.Config;
using TemperaMental.Logs;
using UnityEngine;

namespace TemperaMental.Settings
{
    // the Control channel (Setup page) and Follow Tempera (Compose page) are saved, and named on the message line, as
    // soon as they change
    public class TemperaSettingsEventController : MonoBehaviour
    {
        [SerializeField] TemperaSettingsManager settingsManager;

        // -1 or +1 from the - and + buttons
        public void OnClickControlChannel(int directionValue)
        {
            if (settingsManager.StepControlChannel(directionValue)) Save("Control channel", settingsManager.ControlChannel.ToString());
        }

        public void OnClickToggleFollowTempera()
        {
            settingsManager.ToggleFollowTempera();
            Save("Follow Tempera", settingsManager.IsFollowing ? ConfigRegistry.UI.OnText : ConfigRegistry.UI.OffText);
        }

        private void Save(string setting, string option)
        {
            settingsManager.SaveTemperaSettings();
            LogMan.LogTemp($"{setting}: {option}");
        }
    }
}
