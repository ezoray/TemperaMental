using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Devices
{
    // One of the header's device menus (In or Out): lists the ports, shows the one in use, and reports a choice. In's has
    // None as well, reported as "" (without an Out nothing would play, so that has none).
    public class DeviceUIManager : MonoBehaviour
    {
        [Tooltip("The DropdownField in Main.uxml: InDevice or OutDevice")]
        [SerializeField] string elementName = "OutDevice";

        [SerializeField] UnityEvent<string> onDeviceChanged;

        string noDevicesText;
        string selectDeviceText;
        string noneText;

        bool HasNone => elementName == "InDevice";

        private void Awake()
        {
            noDevicesText = ConfigRegistry.UI.NoDevicesText;
            selectDeviceText = ConfigRegistry.UI.SelectDeviceText;
            noneText = ConfigRegistry.UI.NoneText;
        }

        private void Start()
        {
            UiRoot.ForEach(elementName, element =>
            {
                if (element is DropdownField field) field.RegisterValueChangedCallback(evt => OnDropdownValueChanged(evt.newValue));
            });
        }

        private void OnDropdownValueChanged(string device)
        {
            if (string.IsNullOrEmpty(device) || device == noDevicesText || device == selectDeviceText) return;

            // every copy of the menu (the header's and Setup › Ports') shows it; the placeholder goes once a device is
            // chosen
            UiRoot.ForEach(elementName, element =>
            {
                if (!(element is DropdownField field)) return;
                field.choices.Remove(selectDeviceText);
                field.SetValueWithoutNotify(device);
            });

            onDeviceChanged?.Invoke(HasNone && device == noneText ? "" : device);
        }

        // kept for the scene's listeners: the old dropdown's index
        public void OnDropdownValueChanged(int index) { }

        // the menu has copies (header, Setup › Ports): the choice is reported once, then shown in all of them
        public void ActionOnInitialDeviceFound(string deviceName)
        {
            bool isReported = false;
            UiRoot.ForEach(elementName, element =>
            {
                if (isReported || !(element is DropdownField field) || !field.choices.Contains(deviceName)) return;
                isReported = true;
                field.value = deviceName;
            });
        }

        // currentDevice: the port in use, "" for None, null while nothing has been chosen
        public void ActionOnDevicesUpdated(List<string> newList, string currentDevice)
        {
            UiRoot.ForEach(elementName, element =>
            {
                if (!(element is DropdownField field)) return;

                if (newList == null || newList.Count == 0)
                {
                    field.choices = new List<string> { noDevicesText };
                    field.SetValueWithoutNotify(noDevicesText);
                    field.SetEnabled(false);
                    return;
                }

                string shown = HasNone && currentDevice == "" ? noneText
                    : currentDevice != null && newList.Contains(currentDevice) ? currentDevice
                    : selectDeviceText;

                field.SetEnabled(true);
                var options = new List<string>();
                if (shown == selectDeviceText) options.Add(selectDeviceText);
                if (HasNone) options.Add(noneText);
                options.AddRange(newList);
                field.choices = options;
                field.SetValueWithoutNotify(shown);
            });
        }
    }
}
