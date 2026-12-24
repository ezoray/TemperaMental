using TemperaMental.Core;

namespace TemperaMental.Frames
{
    // Something besides the frames that goes back with an undo step: the loop range, the take that's outlined, what a
    // loaded file replaced, the Sound page's values. FrameManager keeps what each one hands it when a step begins, and
    // gives it back on Undo and Redo, once the frames are back (FrameManager.AddUndoCompanion).
    public interface IUndoCompanion
    {
        // what to keep with a step of this kind, never changed afterwards; null for nothing
        object CaptureForUndo(UndoKind kind);

        // puts back what CaptureForUndo returned. Says nothing: the message is Undo's own
        void RestoreFromUndo(object state, UndoKind kind);
    }
}
