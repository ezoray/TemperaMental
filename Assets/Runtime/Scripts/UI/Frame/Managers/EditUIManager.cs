using TemperaMental.Frames;
using TemperaMental.UI.Toolkit;
using TemperaMental.Utils;
using UnityEngine;

namespace TemperaMental.UI.Frames
{
    // Editing frames: Undo / Redo in the header, and on the Compose page the frame buttons (New, Duplicate, Clear,
    // Copy, Paste, Delete, Move, Delete all), the Draw / Erase tool and Clear colour.
    public class EditUIManager : MonoBehaviour
    {
        FrameEventController frames;
        bool isErasing;

        private void Start()
        {
            frames = UiRoot.Find<FrameEventController>();

            // with nothing to undo, or while recording, the frame manager says so
            UiRoot.Bind("Undo", () => frames.OnClickUndo(), "Edit/Undo", tip: "Undo", whenLocked: () => frames.OnClickUndo());
            UiRoot.Bind("Redo", () => frames.OnClickRedo(), "Edit/Redo", tip: "Redo", whenLocked: () => frames.OnClickRedo());

            UiRoot.Bind("New", () => frames.OnClickNewFrame(), "Create/New", tip: "New frame");
            UiRoot.Bind("Duplicate", () => frames.OnClickDuplicateFrame(), "Create/Duplicate", tip: "Duplicate frame");
            UiRoot.Bind("ClearFrame", () => frames.OnClickClearFrame(), "Create/Clear", tip: "Clear frame");
            UiRoot.Bind("Copy", () => frames.OnClickCopyFrame(), "Create/Copy", tip: "Copy frame");
            UiRoot.Bind("Paste", () => frames.OnClickPasteFrame(), "Create/Paste", tip: "Paste frame");
            UiRoot.Bind("Delete", () => frames.OnClickDeleteFrame(), "Create/Delete", tip: "Delete frame");
            UiRoot.Bind("DeleteAll", () => frames.OnClickDeleteAllFrames(), "Create/DeleteAll");
            UiRoot.Bind("MoveEarlier", () => frames.OnClickMoveFrame(-1), "Edit/MoveEarlier", tip: "Move frame earlier");
            UiRoot.Bind("MoveLater", () => frames.OnClickMoveFrame(1), "Edit/MoveLater", tip: "Move frame later");
            UiRoot.Bind("ClearColour", () => frames.OnClickClearDrawColour(), "Edit/ClearColour", tip: "Clear the draw colour from this frame");

            UiRoot.BindSeg("ToolSeg", index => { if ((index == 1) != isErasing) frames.OnClickEraseTool(); });
            UiRoot.BindKey("Edit/Erase", () => frames.OnClickEraseTool(), "ToolSeg", tip: "Draw or erase");
            UiRoot.SetSeg("ToolSeg", 0);
            if (TemperaMental.Input.ChordInteraction.IsMac)
                UiRoot.SetText("DrawHint", "Pick a colour above the grid, then click or drag on it. Cmd-drag erases; right-click removes one.");
            ActionOnEmitterTypeChanged(Applications.Config.ConfigRegistry.Grid.DefaultEmitterId);
            // nothing to undo yet; the frame manager says when there is
            ActionOnUndoAvailabilityChanged(false, false);
        }

        public void ActionOnUndoAvailabilityChanged(bool canUndo, bool canRedo)
        {
            UiRoot.SetEnabled("Undo", canUndo);
            UiRoot.SetEnabled("Redo", canRedo);
        }

        public void ActionOnEraseToolChanged(bool erasing)
        {
            isErasing = erasing;
            UiRoot.SetSeg("ToolSeg", erasing ? 1 : 0);
        }

        public void ActionOnEmitterTypeChanged(int emitterId)
        {
            UiRoot.SetText("ClearColour", $"Clear {EmitterUtils.GetColourName(emitterId)}");
        }
    }
}
