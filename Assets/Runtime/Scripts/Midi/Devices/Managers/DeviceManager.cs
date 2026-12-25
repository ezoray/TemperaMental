using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Multimedia;
using TemperaMental.Applications.Config;
using TemperaMental.Logs;
using TemperaMental.Midi.Clock;
using TemperaMental.Midi.Output;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.Midi.Devices
{
    // Finds MIDI devices and opens the chosen output (emitter CCs, clock out) and input (Tempera notes, clock in).
    // Device changes are polled under Windows, which has no callbacks, and reported by DevicesWatcher elsewhere.
    // The last chosen devices are remembered, selected at start-up and selected again when they reconnect. Without them, a
    // Tempera is, at start-up or when it's switched on later. In can be left at None, which is remembered too.
    // Initial and reconnect selection go through the dropdowns (onInitial...Found), the same path as a user's choice.
    public class DeviceManager : MonoBehaviour
    {
        string primaryDevice;
        float pollingInterval;
        string outputPrefsKey;
        string inputPrefsKey;
        string standInPrefsKey;

        List<string> connectedOutputs = new List<string>();
        List<string> connectedInputs = new List<string>();

        OutputDevice currentOutput;
        string currentOutputName;

        // the port Out fell back on, at a start-up with neither the last used one nor a Tempera connected; "" once any other
        // has been chosen. It's remembered apart from the last used one, and gives way when that or a Tempera turns up
        string standIn;
        string standInToOpen;

        InputDevice currentInput;
        string currentInputName;

        // None was chosen for In, so none is chosen for it by itself. It's saved in the last used one's place, as Clock to's
        // None is
        bool isInputNone;

        // Clock from / Clock to: "" means the same device as In / Out, ClockToNone means no clock out
        string clockInputChoice = "";
        string clockOutputChoice = "";
        string clockToNone;

        // the saved choices come first, at start; every one after that is a pick, which the menus' controller names
        bool isClockInputChosen;
        bool isClockOutputChosen;

        InputDevice clockInput;
        string clockInputName;
        OutputDevice clockOutput;
        string clockOutputName;

        // Keys from (Record › Voice): a keyboard or sequencer whose notes are passed on to the Tempera and recorded. ""
        // for none. Never the In device, which is the Tempera's own
        const string KeysPrefsKey = "KeysFromDevice";
        string keysChoice = "";
        InputDevice keysInput;
        string keysInputName;

        // the Keys from device was opened (or closed: null); listeners stop using it before it's disposed
        public event Action<InputDevice, string> KeysInputChanged;

        // the choices or the choice changed
        public event Action KeysChoicesChanged;

        // after every change of the ports (lists, In, Out, Clock from, Clock to, Keys from): the menus that list ports refresh
        public event Action PortsChanged;

        bool isInitialSync = true;
        volatile bool isDeviceChange;

        bool isWatcherSubscribed;

        // releases the notes still on the Out device before it's closed
        MidiOutputScheduler outputScheduler;

        [Header("Output")]
        [SerializeField] UnityEvent<string> onInitialDeviceFound;
        [SerializeField] UnityEvent<List<string>, string> onDevicesUpdated;
        [SerializeField] UnityEvent<OutputDevice> onDeviceSelected;
        [SerializeField] UnityEvent onCurrentDeviceRemoved;

        [Header("Input")]
        [SerializeField] UnityEvent<string> onInitialInputDeviceFound;
        [SerializeField] UnityEvent<List<string>, string> onInputDevicesUpdated;
        [SerializeField] UnityEvent<InputDevice> onInputDeviceSelected;
        [SerializeField] UnityEvent onInputDeviceClosed;

        [Header("Clock")]
        [SerializeField] UnityEvent<ClockRouting> onClockRoutingChanged = new UnityEvent<ClockRouting>();

        private void Awake()
        {
            primaryDevice = ConfigRegistry.Midi.PrimaryDevice;
            pollingInterval = ConfigRegistry.Midi.PollingInterval;
            outputPrefsKey = ConfigRegistry.Midi.OutputDevicePrefsKey;
            inputPrefsKey = ConfigRegistry.Midi.InputDevicePrefsKey;
            standInPrefsKey = ConfigRegistry.Midi.OutputStandInPrefsKey;
            standIn = PlayerPrefs.GetString(standInPrefsKey, "");
            clockToNone = ConfigRegistry.Midi.ClockToNoneValue;
            isInputNone = PlayerPrefs.GetString(inputPrefsKey, "") == clockToNone;
            keysChoice = PlayerPrefs.GetString(KeysPrefsKey, "");
            outputScheduler = FindAnyObjectByType<MidiOutputScheduler>();
        }

        // In's port, null while it has none
        public string InputName => currentInputName;

        // what In's menu shows: the port, "" for None, or null while nothing has been chosen
        private string ShownInput => currentInputName ?? (isInputNone ? "" : null);

        // "" for none, else an input's name
        public string KeysChoice => keysChoice;

        // the inputs Keys from can be: every one but In
        public List<string> KeysChoices => connectedInputs.Where(name => name != currentInputName).ToList();

        public bool IsKeysInputOpen => keysInput != null;

        // Keys from and Clock from are the same port, so Clock from's router passes on every message from it too
        public bool IsKeysInputShared => keysInput != null && keysInput == clockInput;

        public void SetKeysInput(string choice)
        {
            choice = choice ?? "";
            if (choice == currentInputName && choice != "") return;

            keysChoice = choice;
            PlayerPrefs.SetString(KeysPrefsKey, keysChoice);
            PlayerPrefs.Save();

            LogMan.LogTemp($"Keys from: {(keysChoice == "" ? ConfigRegistry.UI.NoneText : keysChoice)}");
            ApplyKeysRouting(isPicked: true);
        }

        // opens or closes the Keys from device to match the choice (it may have come back, or gone). One just picked has
        // been named already
        private void ApplyKeysRouting(bool isPicked = false)
        {
            string wanted = keysChoice == "" || keysChoice == currentInputName || !connectedInputs.Contains(keysChoice) ? null : keysChoice;

            if (wanted != keysInputName)
            {
                CloseKeysInput();

                if (wanted != null)
                {
                    try
                    {
                        keysInput = OpenInput(wanted);
                        keysInputName = wanted;
                        if (!isPicked) LogMan.Log($"Keys from: {wanted}");
                        KeysInputChanged?.Invoke(keysInput, keysInputName);
                    }
                    catch (Exception ex)
                    {
                        keysInput = null;
                        keysInputName = null;
                        LogMan.LogError($"Failed to open {wanted} for Keys from: {ex.Message}");
                    }
                }
            }

            KeysChoicesChanged?.Invoke();
            PortsChanged?.Invoke();
        }

        private void CloseKeysInput()
        {
            if (keysInput == null) return;

            InputDevice device = keysInput;
            keysInput = null;
            keysInputName = null;

            KeysInputChanged?.Invoke(null, null);

            DisposeInput(device, "Keys from");
        }

        // Clock from and Keys from can be the same port (a sequencer sending both). Windows lets a port be opened only
        // once, so they share one handle.
        // It's listening when it's handed over: that is what takes the port, so only then is it known whether another app
        // has it
        private InputDevice OpenInput(string name)
        {
            if (clockInput != null && clockInputName == name) return clockInput;
            if (keysInput != null && keysInputName == name) return keysInput;

            InputDevice device = InputDevice.GetByName(name);

            try
            {
                device.SilentNoteOnPolicy = SilentNoteOnPolicy.NoteOff;
                device.StartEventsListening();
                return device;
            }
            catch
            {
                DisposeInput(device, name);
                throw;
            }
        }

        // closes an input no longer used by In, Clock from or Keys from. Listeners only unsubscribe (a shared handle
        // keeps listening for the other), so listening stops here
        private void DisposeInput(InputDevice device, string label)
        {
            if (device == null || device == currentInput || device == clockInput || device == keysInput) return;

            try
            {
                if (device.IsListeningForEvents) device.StopEventsListening();
            }
            catch (Exception ex)
            {
                // expected when the device has been unplugged
                Debug.Log($"{label} stopped with: {ex.Message}");
            }

            try
            {
                device.Dispose();
            }
            catch (Exception ex)
            {
                LogMan.LogWarning($"Error closing {label}: {ex.Message}");
            }
        }

        public IReadOnlyList<string> ConnectedInputs => connectedInputs;
        public IReadOnlyList<string> ConnectedOutputs => connectedOutputs;

        private void OnEnable()
        {
#if !UNITY_STANDALONE_WIN
            SubscribeWatcher();
#endif
        }

        private void Start()
        {
#if UNITY_STANDALONE_WIN
            StartCoroutine(PollDevices());
#else
            SubscribeWatcher();
#endif
            SyncDeviceList();
        }

        private void Update()
        {
            if (!isDeviceChange) return;

            isDeviceChange = false;
            SyncDeviceList();
        }

        private void SyncDeviceList()
        {
            List<string> outputs = GetOutputNames();
            List<string> inputs = GetInputNames();

            List<string> removedOutputs = connectedOutputs.Except(outputs).ToList();
            List<string> addedOutputs = outputs.Except(connectedOutputs).ToList();
            List<string> removedInputs = connectedInputs.Except(inputs).ToList();
            List<string> addedInputs = inputs.Except(connectedInputs).ToList();

            // most devices have an input and an output with the same name, so report each name once
            foreach (string name in removedOutputs.Union(removedInputs))
                LogMan.Log($"Device disconnected: {name}");

            List<string> added = addedOutputs.Union(addedInputs).ToList();

            // those there at start are one line; "connected" is for one that turns up later
            if (!isInitialSync)
            {
                foreach (string name in added) LogMan.Log($"Device connected: {name}");
            }
            else if (added.Count > 0)
            {
                LogMan.Log($"MIDI ports: {string.Join(", ", added)}");
            }

            if (currentOutputName != null && removedOutputs.Contains(currentOutputName))
            {
                CloseOutput();
                onCurrentDeviceRemoved?.Invoke();
            }

            if (currentInputName != null && removedInputs.Contains(currentInputName))
            {
                CloseInput();
            }

            if (clockInputName != null && removedInputs.Contains(clockInputName))
            {
                CloseClockInput();
            }

            if (clockOutputName != null && removedOutputs.Contains(clockOutputName))
            {
                CloseClockOutput();
            }

            if (keysInputName != null && removedInputs.Contains(keysInputName))
            {
                CloseKeysInput();
            }

            connectedOutputs = outputs;
            connectedInputs = inputs;

            onDevicesUpdated?.Invoke(connectedOutputs, currentOutputName);
            onInputDevicesUpdated?.Invoke(connectedInputs, ShownInput);

            if (isInitialSync)
            {
                isInitialSync = false;
                HandleInitialSelection();
            }
            else
            {
                ReselectReconnected(addedOutputs, addedInputs);
            }

            // reopens chosen clock devices that have (re)appeared
            ApplyClockRouting();
            ApplyKeysRouting();
        }

        // the port Clock from needs opened for itself: null when the clock comes from In (as chosen, or because In is that
        // port)
        private string WantedClockInput =>
            clockInputChoice == "" || clockInputChoice == currentInputName ? null : clockInputChoice;

        // Clock from names a port that isn't there (or wouldn't open), so no clock comes in until it's back
        public bool IsClockInputMissing => WantedClockInput != null && clockInput == null;

        // the port Clock to needs opened for itself: null when the clock goes to Out (as chosen, or because Out is that
        // port) or nowhere
        private string WantedClockOutput =>
            clockOutputChoice == "" || clockOutputChoice == clockToNone || clockOutputChoice == currentOutputName ? null : clockOutputChoice;

        // Clock to names a port that isn't there (or wouldn't open), so the clock goes nowhere until it's back
        public bool IsClockOutputMissing => WantedClockOutput != null && clockOutput == null;

        // "" for the same device as In, otherwise an input name
        public void SetClockInput(string choice)
        {
            bool isPicked = isClockInputChosen;
            isClockInputChosen = true;

            clockInputChoice = choice ?? "";
            ApplyClockRouting(isInputPicked: isPicked);
        }

        // "" for the same device as Out, ClockToNoneValue for none, otherwise an output name
        public void SetClockOutput(string choice)
        {
            bool isPicked = isClockOutputChosen;
            isClockOutputChosen = true;

            clockOutputChoice = choice ?? "";
            ApplyClockRouting(isOutputPicked: isPicked);
        }

        // opens or closes the separate clock devices to match the choices, then tells listeners where clock goes. One
        // opened at start, or because it's back, is named; one just picked has been already
        private void ApplyClockRouting(bool isInputPicked = false, bool isOutputPicked = false)
        {
            // a separate device only when one is chosen and it isn't already the In / Out device
            string wantedInput = WantedClockInput;
            string wantedOutput = WantedClockOutput;

            if (wantedInput != clockInputName)
            {
                CloseClockInput();

                if (wantedInput != null && connectedInputs.Contains(wantedInput))
                {
                    try
                    {
                        clockInput = OpenInput(wantedInput);
                        clockInputName = wantedInput;
                        if (!isInputPicked) LogMan.Log($"Clock from: {wantedInput}");
                    }
                    catch (Exception ex)
                    {
                        clockInput = null;
                        clockInputName = null;
                        LogMan.LogError($"Failed to open clock input {wantedInput}: {ex.Message}");
                    }
                }
            }

            if (wantedOutput != clockOutputName)
            {
                CloseClockOutput();

                if (wantedOutput != null && connectedOutputs.Contains(wantedOutput))
                {
                    try
                    {
                        clockOutput = OutputDevice.GetByName(wantedOutput);
                        clockOutput.PrepareForEventsSending();
                        clockOutputName = wantedOutput;
                        if (!isOutputPicked) LogMan.Log($"Clock to: {wantedOutput}");
                    }
                    catch (Exception ex)
                    {
                        clockOutput = null;
                        clockOutputName = null;
                        LogMan.LogError($"Failed to open clock output {wantedOutput}: {ex.Message}");
                    }
                }
            }

            RaiseClockRouting();
            PortsChanged?.Invoke();
        }

        private void RaiseClockRouting()
        {
            // a missing port's clock never falls back to Out: it was meant for that port alone
            ClockDestination destination = clockOutputChoice == clockToNone || IsClockOutputMissing ? ClockDestination.None
                : clockOutput != null ? ClockDestination.Separate
                : ClockDestination.SameAsOut;

            string sourceName = clockInput != null ? clockInputName : currentInputName;
            string destinationName = destination == ClockDestination.Separate ? clockOutputName
                : destination == ClockDestination.SameAsOut ? currentOutputName
                : null;

            // never forward clock back to the device it comes from
            bool isForwardingAllowed = destinationName != null && destinationName != sourceName;

            onClockRoutingChanged?.Invoke(new ClockRouting(clockInput, destination, clockOutput, isForwardingAllowed,
                IsClockInputMissing));
        }

        // listeners stop using the clock input before it is disposed
        private void CloseClockInput()
        {
            if (clockInput == null) return;

            InputDevice device = clockInput;
            clockInput = null;
            clockInputName = null;

            RaiseClockRouting();

            DisposeInput(device, "clock input");
        }

        private void CloseClockOutput()
        {
            if (clockOutput == null) return;

            OutputDevice device = clockOutput;
            clockOutput = null;
            clockOutputName = null;

            RaiseClockRouting();

            try
            {
                device.Dispose();
            }
            catch (Exception ex)
            {
                LogMan.LogWarning($"Error closing clock output: {ex.Message}");
            }
        }

        // the port the app chooses by itself from those given: the one last used, else a Tempera; null for neither
        private string Preferred(List<string> names, string lastUsed) =>
            names.Contains(lastUsed) ? lastUsed : names.Contains(primaryDevice) ? primaryDevice : null;

        private string PreferredOutput(List<string> names) => Preferred(names, PlayerPrefs.GetString(outputPrefsKey, ""));

        // none if None was chosen, and never the port Keys from is using: In would take it over and turn Keys from off
        private string PreferredInput(List<string> names)
        {
            if (isInputNone) return null;

            string preferred = Preferred(names, PlayerPrefs.GetString(inputPrefsKey, ""));
            return preferred == keysChoice ? null : preferred;
        }

        private void ChooseOutput(string name, bool isStandIn)
        {
            standInToOpen = isStandIn ? name : null;
            onInitialDeviceFound?.Invoke(name);
        }

        private void HandleInitialSelection()
        {
            if (connectedOutputs.Count > 0)
            {
                string output = PreferredOutput(connectedOutputs);

                if (output != null) ChooseOutput(output, isStandIn: false);
                else ChooseOutput(connectedOutputs.Contains(standIn) ? standIn : connectedOutputs[0], isStandIn: true);
            }

            // In has no stand-in: only the last used one or a Tempera is opened without being asked for
            string input = PreferredInput(connectedInputs);
            if (input != null) onInitialInputDeviceFound?.Invoke(input);

            // after In's message, and a warning, so the first page's hint leaves it on the message line
            if (connectedOutputs.Count == 0)
                LogMan.LogWarning(connectedInputs.Count == 0 ? "No MIDI devices detected" : "No MIDI outputs detected");
        }

        // a port chosen by hand is never replaced
        private void ReselectReconnected(List<string> addedOutputs, List<string> addedInputs)
        {
            string output = currentOutput == null || currentOutputName == standIn ? PreferredOutput(addedOutputs) : null;

            if (output != null) ChooseOutput(output, isStandIn: false);
            else if (currentOutput == null && addedOutputs.Contains(standIn)) ChooseOutput(standIn, isStandIn: true);

            string input = currentInput == null ? PreferredInput(addedInputs) : null;
            if (input != null) onInitialInputDeviceFound?.Invoke(input);
        }

        public void SetOutputDevice(string deviceName)
        {
            bool isStandIn = deviceName == standInToOpen;
            standInToOpen = null;

            try
            {
                CloseOutput();

                // the port is about to become the Out device, so it no longer needs its own clock handle
                // (Windows only lets a port be opened once)
                if (clockOutputName == deviceName) CloseClockOutput();

                currentOutput = OutputDevice.GetByName(deviceName);
                currentOutput.PrepareForEventsSending();
                currentOutputName = deviceName;

                standIn = isStandIn ? deviceName : "";
                PlayerPrefs.SetString(standInPrefsKey, standIn);
                if (!isStandIn) PlayerPrefs.SetString(outputPrefsKey, deviceName);
                PlayerPrefs.Save();

                onDeviceSelected?.Invoke(currentOutput);
                LogMan.Log($"Out: {deviceName}");
            }
            catch (Exception ex)
            {
                LogMan.LogError($"Failed to open output {deviceName}: {ex.Message}");

                currentOutput = null;
                currentOutputName = null;

                // the old Out is closed, so nothing can be played until another is chosen. The port stays in the menu,
                // to try again (another app may be holding it)
                onCurrentDeviceRemoved?.Invoke();
                onDevicesUpdated?.Invoke(connectedOutputs, currentOutputName);
            }

            ApplyClockRouting();
        }

        // "" for None
        public void SetInputDevice(string deviceName)
        {
            if (string.IsNullOrEmpty(deviceName)) CloseInputForNone();
            else if (deviceName != currentInputName) OpenInputDevice(deviceName);

            ApplyClockRouting();
            ApplyKeysRouting();
        }

        private void CloseInputForNone()
        {
            CloseInput();

            isInputNone = true;
            PlayerPrefs.SetString(inputPrefsKey, clockToNone);
            PlayerPrefs.Save();

            LogMan.Log($"In: {ConfigRegistry.UI.NoneText}");
        }

        // the old In is let go only once the new one is open: where another app has that port, In stays as it was
        private void OpenInputDevice(string deviceName)
        {
            // Windows only lets a port be opened once, so the clock lets go of it, and so does Keys from, which can't be the
            // In device: its notes would go back to it. Both get it back if it doesn't open
            if (clockInputName == deviceName) CloseClockInput();
            if (keysInputName == deviceName) CloseKeysInput();

            InputDevice device;

            try
            {
                device = OpenInput(deviceName);
            }
            catch (Exception ex)
            {
                LogMan.LogError($"Failed to open input {deviceName}: {ex.Message}");

                // the menu goes back to what In still is, with the port kept in it, to try again
                onInputDevicesUpdated?.Invoke(connectedInputs, ShownInput);
                return;
            }

            CloseInput();

            currentInput = device;
            currentInputName = deviceName;
            isInputNone = false;

            if (keysChoice == deviceName)
            {
                keysChoice = "";
                PlayerPrefs.SetString(KeysPrefsKey, "");
                LogMan.Log($"Keys from: {ConfigRegistry.UI.NoneText}, as {deviceName} is In");
            }

            PlayerPrefs.SetString(inputPrefsKey, deviceName);
            PlayerPrefs.Save();

            onInputDeviceSelected?.Invoke(currentInput);
            LogMan.Log($"In: {deviceName}");
        }

        private List<string> GetOutputNames()
        {
            var names = new List<string>();
            IEnumerable<OutputDevice> devices;

            try
            {
                devices = OutputDevice.GetAll();
            }
            catch (Exception ex)
            {
                LogMan.LogWarning($"Failed to enumerate MIDI outputs: {ex.Message}");
                return names;
            }

            foreach (var device in devices)
            {
                try
                {
                    names.Add(device.Name);
                }
                catch (Exception ex)
                {
                    LogMan.LogWarning($"Skipped unreadable output during enumeration: {ex.Message}");
                }
                finally
                {
                    device.Dispose();
                }
            }

            return names;
        }

        private List<string> GetInputNames()
        {
            var names = new List<string>();
            IEnumerable<InputDevice> devices;

            try
            {
                devices = InputDevice.GetAll();
            }
            catch (Exception ex)
            {
                LogMan.LogWarning($"Failed to enumerate MIDI inputs: {ex.Message}");
                return names;
            }

            foreach (var device in devices)
            {
                try
                {
                    names.Add(device.Name);
                }
                catch (Exception ex)
                {
                    LogMan.LogWarning($"Skipped unreadable input during enumeration: {ex.Message}");
                }
                finally
                {
                    device.Dispose();
                }
            }

            return names;
        }

        private void CloseOutput()
        {
            if (currentOutput == null) return;

            // notes still on get their Note Offs first (Hold's, Keys from's, the frames')
            if (outputScheduler != null) outputScheduler.ReleaseNotes(currentOutput);

            try
            {
                currentOutput.Dispose();
            }
            catch (Exception ex)
            {
                LogMan.LogWarning($"Error closing output {currentOutputName}: {ex.Message}");
            }
            finally
            {
                currentOutput = null;
                currentOutputName = null;
            }
        }

        // listeners stop using the input before it is disposed
        private void CloseInput()
        {
            if (currentInput == null) return;

            onInputDeviceClosed?.Invoke();

            try
            {
                if (currentInput.IsListeningForEvents) currentInput.StopEventsListening();
            }
            catch (Exception ex)
            {
                Debug.Log($"Input stopped with: {ex.Message}");
            }

            try
            {
                currentInput.Dispose();
            }
            catch (Exception ex)
            {
                LogMan.LogWarning($"Error closing input {currentInputName}: {ex.Message}");
            }
            finally
            {
                currentInput = null;
                currentInputName = null;
            }
        }

        private void SubscribeWatcher()
        {
#if !UNITY_STANDALONE_WIN
            if (DevicesWatcher.Instance != null && !isWatcherSubscribed)
            {
                DevicesWatcher.Instance.DeviceAdded += OnDeviceChange;
                DevicesWatcher.Instance.DeviceRemoved += OnDeviceChange;
                isWatcherSubscribed = true;
            }
#endif
        }

#if UNITY_STANDALONE_WIN
        private IEnumerator PollDevices()
        {
            var wait = new WaitForSeconds(pollingInterval);
            List<string> previousOutputs = new List<string>();
            List<string> previousInputs = new List<string>();

            while (true)
            {
                yield return wait;

                List<string> outputs = GetOutputNames();
                List<string> inputs = GetInputNames();

                if (!outputs.SequenceEqual(previousOutputs) || !inputs.SequenceEqual(previousInputs))
                {
                    previousOutputs = outputs;
                    previousInputs = inputs;
                    isDeviceChange = true;
                }
            }
        }
#else
        private void OnDeviceChange(object sender, DeviceAddedRemovedEventArgs eventArgs)
        {
            isDeviceChange = true;
        }
#endif

        private void OnDisable()
        {
#if !UNITY_STANDALONE_WIN
            if (DevicesWatcher.Instance != null && isWatcherSubscribed)
            {
                DevicesWatcher.Instance.DeviceAdded -= OnDeviceChange;
                DevicesWatcher.Instance.DeviceRemoved -= OnDeviceChange;
                isWatcherSubscribed = false;
            }
#endif
            CloseKeysInput();
            CloseClockInput();
            CloseClockOutput();
            CloseInput();
            CloseOutput();
        }

        private void OnDestroy()
        {
            CloseKeysInput();
            CloseClockInput();
            CloseClockOutput();
            CloseInput();
            CloseOutput();
        }
    }
}
