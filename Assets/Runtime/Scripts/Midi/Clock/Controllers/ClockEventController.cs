using TemperaMental.Core;
using TemperaMental.Midi.Input;
using TemperaMental.Midi.Output;
using UnityEngine;

namespace TemperaMental.Midi.Clock
{
    public class ClockEventController : MonoBehaviour
    {
        [SerializeField] ClockEngine clockEngine;
        [SerializeField] MidiOutputScheduler outputScheduler;

        // listens to a separately chosen Clock from device
        [SerializeField] MidiInputRouter clockInputRouter;

        public void ActionOnBpmChanged(int newBpm) => clockEngine.SetBpm(newBpm);

        public void ActionOnClockModeChanged(ClockMode clockMode) => clockEngine.SetClockMode(clockMode);

        public void ActionOnSendStartStopChanged(bool isSent) => clockEngine.SetTransportSent(isSent);

        public void ActionOnClockRoutingChanged(ClockRouting routing)
        {
            if (routing.SeparateInput != null)
                clockInputRouter.SetInputDevice(routing.SeparateInput);
            else
                clockInputRouter.ClearInputDevice();

            // while the chosen Clock from device is missing, its closed router is still the one listened to, so the In
            // device's clock doesn't take its place
            bool isInputSeparate = routing.SeparateInput != null || routing.IsInputMissing;

            outputScheduler.SetClockDestination(routing.Destination, routing.SeparateOutput);
            clockEngine.SetClockRouting(isInputSeparate, routing.Destination, routing.IsForwardingAllowed);
        }
    }
}
