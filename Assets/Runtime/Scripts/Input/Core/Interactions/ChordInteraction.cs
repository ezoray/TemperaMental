using UnityEngine;
using UnityEngine.InputSystem;

namespace TemperaMental.Input
{
#if UNITY_EDITOR
    [UnityEditor.InitializeOnLoad]
#endif
    // A key with exactly these modifiers held, no more and no fewer, so C doesn't fire inside Cmd+C and Undo
    // (Cmd+Z) doesn't fire inside Redo (Cmd+Shift+Z). Every keyboard action is one key with this interaction
    // (KeybindManager builds them from the asset). "primary" is Cmd on the Mac and Ctrl elsewhere; the other one of
    // the two (Ctrl on the Mac, the Windows key elsewhere) held stops any key.
    public class ChordInteraction : IInputInteraction
    {
        public bool primary;
        public bool shift;
        public bool alt;

        static ChordInteraction()
        {
            InputSystem.RegisterInteraction<ChordInteraction>("Chord");
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Initialize() => InputSystem.RegisterInteraction<ChordInteraction>("Chord");

        public static bool IsMac =>
            Application.platform == RuntimePlatform.OSXPlayer || Application.platform == RuntimePlatform.OSXEditor;

        public static bool IsPrimaryHeld(Keyboard keyboard) => IsMac
            ? keyboard.leftMetaKey.isPressed || keyboard.rightMetaKey.isPressed
            : keyboard.ctrlKey.isPressed;

        public static bool IsOtherHeld(Keyboard keyboard) => IsMac
            ? keyboard.ctrlKey.isPressed
            : keyboard.leftMetaKey.isPressed || keyboard.rightMetaKey.isPressed;

        public void Process(ref InputInteractionContext context)
        {
            Keyboard keyboard = Keyboard.current;
            bool isMatch = keyboard != null && !IsOtherHeld(keyboard) && IsPrimaryHeld(keyboard) == primary &&
                           keyboard.shiftKey.isPressed == shift && keyboard.altKey.isPressed == alt;

            if (isMatch && context.ControlIsActuated()) context.PerformedAndStayPerformed();
            else context.Canceled();
        }

        public void Reset() { }
    }
}
