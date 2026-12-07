using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Midi.Devices;
using TemperaMental.Settings;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Settings.App
{
    // The clock, in the Play page's Clock section: Mode, Clock to (a menu, with a warning while it's None in Send),
    // Clock from (a menu, dimmed outside Receive) and Start/Stop. Setup › Ports has the same two menus.
    // ClockTo / ClockFrom (no elements) step through the choices, for the harnesses.
    public class ClockSettingsUIManager : MonoBehaviour
    {
        ClockMode mode;
        bool isStartStopSent;
        bool isClockToNone;

        ClockSettingsEventController clock;
        ClockSettingsManager settings;
        DeviceManager devices;

        private void Start()
        {
            clock = UiRoot.Find<ClockSettingsEventController>();
            settings = UiRoot.Find<ClockSettingsManager>();
            devices = UiRoot.Find<DeviceManager>();

            UiRoot.Bind("ClockTo", () => clock.OnClickClockTo(1), tip: "Where the clock goes");
            UiRoot.Bind("ClockFrom", () => clock.OnClickClockFrom(1), tip: "Where the clock comes from (Receive)");

            UiRoot.BindSeg("ClockModeSeg", index => { for (int i = 0; i < 3 && (int)mode != index; i++) clock.OnClickNextClockMode(); });
            UiRoot.BindSeg("StartStopSeg", index => { if ((index == 1) != isStartStopSent) clock.OnClickToggleSendStartStop(); });

            UiRoot.ForEach("ClockFromMenu", element =>
            {
                if (element is DropdownField field)
                    field.RegisterValueChangedCallback(evt => clock.OnPickClockFrom(FromChoice(evt.newValue)));
            });
            UiRoot.ForEach("ClockToMenu", element =>
            {
                if (element is DropdownField field)
                    field.RegisterValueChangedCallback(evt => clock.OnPickClockTo(ToChoice(evt.newValue)));
            });

            if (devices != null) devices.PortsChanged += ShowMenus;
            ShowMenus();
        }

        private void OnDestroy()
        {
            if (devices != null) devices.PortsChanged -= ShowMenus;
        }

        // the menus show "Same as In" / "Same as Out" / "None" for the settings' "" / none values
        private static string FromText(string choice) => string.IsNullOrEmpty(choice) ? ConfigRegistry.UI.SameAsInText : choice;

        private static string ToText(string choice) => string.IsNullOrEmpty(choice) ? ConfigRegistry.UI.SameAsOutText
            : choice == ConfigRegistry.Midi.ClockToNoneValue ? ConfigRegistry.UI.NoneText
            : choice;

        private static string FromChoice(string text) => text == ConfigRegistry.UI.SameAsInText ? "" : text;

        private static string ToChoice(string text) => text == ConfigRegistry.UI.SameAsOutText ? ""
            : text == ConfigRegistry.UI.NoneText ? ConfigRegistry.Midi.ClockToNoneValue
            : text;

        private void ShowMenus()
        {
            if (settings == null) return;
            Fill("ClockFromMenu", settings.ClockFromChoices.ConvertAll(FromText), FromText(settings.ClockFrom));
            Fill("ClockToMenu", settings.ClockToChoices.ConvertAll(ToText), ToText(settings.ClockTo));
        }

        private static void Fill(string name, List<string> choices, string shown) => UiRoot.ForEach(name, element =>
        {
            if (!(element is DropdownField field)) return;
            field.choices = choices;
            field.SetValueWithoutNotify(shown);
        });

        public void ActionOnClockModeChanged(ClockMode newMode)
        {
            mode = newMode;
            UiRoot.SetSeg("ClockModeSeg", (int)newMode);
            UiRoot.SetEnabled("ClockFromField", newMode == ClockMode.Receive);
            ShowWarning();
        }

        public void ActionOnSendStartStopChanged(bool isSent)
        {
            isStartStopSent = isSent;
            UiRoot.SetSeg("StartStopSeg", isSent ? 1 : 0);
        }

        public void ActionOnClockFromChanged(string choice) => ShowMenus();

        public void ActionOnClockToChanged(string choice)
        {
            isClockToNone = choice == ConfigRegistry.Midi.ClockToNoneValue;
            ShowWarning();
            ShowMenus();
        }

        // only Send sends a clock, so None only matters there
        private void ShowWarning() => UiRoot.SetClass("ClockToWarning", "warning--shown", mode == ClockMode.Send && isClockToNone);
    }
}
