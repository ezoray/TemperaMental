using System;
using System.Collections.Generic;
using TemperaMental.Applications.Config;
using TemperaMental.Grid;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;

namespace TemperaMental.Input.Mouse
{
    // Drawing on the grid with the mouse: clicks and drags, passed on as screen positions (FrameEventController finds
    // the cell). Only presses that start on the grid's own area count. One that starts on a control (the frame slider,
    // a colour circle, an open menu) belongs to it, wherever the pointer goes before letting go.
    public class MouseManager : MonoBehaviour
    {
        [SerializeField] float dragDelay;
        [SerializeField] float dragDistanceThreshold;
        [SerializeField] float processRate;

        TemperaMentalInputActions.MouseActions mouseActions;
        GridManager grid;
        bool isInitialised;

        // set only for presses that started on the grid
        bool isLeftPressed;
        bool isRightPressed;
        bool isLeftDragging;
        bool isRightDragging;
        bool isLeftClickErasing;

        float leftHoldTimer;
        float rightHoldTimer;
        float nextLeftProcessTime;
        float nextRightProcessTime;
        Vector2 leftStartPos;
        Vector2 rightStartPos;
        Vector2 lastLeftDragPos;
        Vector2 lastRightDragPos;

        // the cell each drag last acted on, and with which button's action (Cmd pressed mid-drag changes it)
        Vector2Int lastLeftCell;
        Vector2Int lastRightCell;
        UnityEvent<Vector2> lastLeftAction;

        static readonly Vector2 NoPosition = new Vector2(float.NaN, float.NaN);
        static readonly Vector2Int NoCell = new Vector2Int(-1, -1);

        // A drag is walked in steps this many screen pixels apart, so every cell the pointer crossed between two frames
        // is drawn, however fast it moved (a cell is 60 pixels or more). MaxDragSteps bounds a jump across the screen.
        const float DragStepPixels = 4f;
        const int MaxDragSteps = 2000;

        [SerializeField] UnityEvent<Vector2> onLeftClick;
        [SerializeField] UnityEvent<Vector2> onRightClick;

        private void Awake()
        {
            dragDelay = ConfigRegistry.App.DragDelay;
            dragDistanceThreshold = ConfigRegistry.App.DragDistanceThreshold;
            processRate = ConfigRegistry.App.ProcessRate;
        }

        private void Start()
        {
            grid = UiRoot.Find<GridManager>();
        }

        public void SetMouseActions(TemperaMentalInputActions.MouseActions mouseActions)
        {
            this.mouseActions = mouseActions;

            isInitialised = true;

            if (isActiveAndEnabled)
            {
                Subscribe();
            }
        }

        private void OnEnable()
        {
            if (!isInitialised) return;
            Subscribe();
        }

        private void Update()
        {
            Vector2 currentMousePos = mouseActions.Position.ReadValue<Vector2>();

            if (isLeftPressed)
            {
                leftHoldTimer += Time.deltaTime;

                if (!isLeftDragging)
                {
                    float dist = Vector2.Distance(currentMousePos, leftStartPos);
                    if (leftHoldTimer > dragDelay || dist > dragDistanceThreshold)
                        isLeftDragging = true;
                }

                if (isLeftDragging && Time.time >= nextLeftProcessTime)
                {
                    UnityEvent<Vector2> action = IsEraseHeld() ? onRightClick : onLeftClick;
                    if (action != lastLeftAction)
                        lastLeftCell = NoCell;
                    lastLeftAction = action;
                    HandleDrag(action, leftStartPos, ref lastLeftDragPos, ref lastLeftCell);
                    nextLeftProcessTime = Time.time + processRate;
                }
            }

            if (isRightPressed)
            {
                rightHoldTimer += Time.deltaTime;

                if (!isRightDragging)
                {
                    float dist = Vector2.Distance(currentMousePos, rightStartPos);
                    if (rightHoldTimer > dragDelay || dist > dragDistanceThreshold)
                        isRightDragging = true;
                }

                if (isRightDragging && Time.time >= nextRightProcessTime)
                {
                    HandleDrag(onRightClick, rightStartPos, ref lastRightDragPos, ref lastRightCell);
                    nextRightProcessTime = Time.time + processRate;
                }
            }
        }

        private void OnLeftClickStarted(InputAction.CallbackContext context)
        {
            Vector2 mousePosition = mouseActions.Position.ReadValue<Vector2>();
            if (!IsOnGrid(mousePosition)) return;

            isLeftPressed = true;
            leftHoldTimer = 0;
            isLeftDragging = false;
            leftStartPos = mousePosition;
            isLeftClickErasing = IsEraseHeld();
            // a new press acts even where the last drag ended (that position never equals NaN)
            lastLeftDragPos = NoPosition;
            lastLeftCell = NoCell;
            lastLeftAction = null;
        }

        private void OnLeftClickCanceled(InputAction.CallbackContext context)
        {
            if (isLeftPressed && !isLeftDragging)
                (isLeftClickErasing ? onRightClick : onLeftClick)?.Invoke(mouseActions.Position.ReadValue<Vector2>());

            isLeftPressed = false;
            isLeftDragging = false;
        }

        private void OnRightClickStarted(InputAction.CallbackContext context)
        {
            Vector2 mousePosition = mouseActions.Position.ReadValue<Vector2>();
            if (!IsOnGrid(mousePosition)) return;

            isRightPressed = true;
            rightHoldTimer = 0;
            isRightDragging = false;
            rightStartPos = mousePosition;
            lastRightDragPos = NoPosition;
            lastRightCell = NoCell;
        }

        private void OnRightClickCanceled(InputAction.CallbackContext context)
        {
            if (isRightPressed && !isRightDragging)
                onRightClick?.Invoke(mouseActions.Position.ReadValue<Vector2>());

            isRightPressed = false;
            isRightDragging = false;
        }

        // Acts on every cell along the pointer's path since the last call: from the press itself on the drag's first
        // call (the pointer has already left the press's cell when a drag starts by distance), else from where it was.
        // Each cell once in a row, as the pointer can stay in a cell for many steps.
        private void HandleDrag(UnityEvent<Vector2> actionEvent, Vector2 startPos, ref Vector2 lastPos, ref Vector2Int lastCell)
        {
            Vector2 mousePosition = mouseActions.Position.ReadValue<Vector2>();

            if (mousePosition == lastPos) return;
            Vector2 from = float.IsNaN(lastPos.x) ? startPos : lastPos;
            lastPos = mousePosition;

            if (grid == null)
            {
                actionEvent?.Invoke(mousePosition);
                return;
            }

            int steps = Mathf.Clamp(Mathf.CeilToInt(Vector2.Distance(from, mousePosition) / DragStepPixels), 1, MaxDragSteps);
            for (int i = 0; i <= steps; i++)
            {
                Vector2 point = Vector2.Lerp(from, mousePosition, (float)i / steps);
                if (!grid.TryGetCellAtScreen(point, out Vector2Int cell) || cell == lastCell)
                    continue;
                lastCell = cell;
                actionEvent?.Invoke(point);
            }
        }

        private bool IsOnGrid(Vector2 mousePosition) => grid != null && grid.IsDrawingArea(mousePosition);

        // Ctrl with the left button erases (Cmd on the Mac, where Ctrl works too)
        private static bool IsEraseHeld()
        {
            Keyboard keyboard = Keyboard.current;
            return keyboard != null && (keyboard.ctrlKey.isPressed || ChordInteraction.IsPrimaryHeld(keyboard));
        }

        private void Subscribe()
        {
            mouseActions.LeftClick.started += OnLeftClickStarted;
            mouseActions.LeftClick.canceled += OnLeftClickCanceled;
            mouseActions.RightClick.started += OnRightClickStarted;
            mouseActions.RightClick.canceled += OnRightClickCanceled;
            mouseActions.Enable();
        }

        private void Unsubscribe()
        {
            mouseActions.LeftClick.started -= OnLeftClickStarted;
            mouseActions.LeftClick.canceled -= OnLeftClickCanceled;
            mouseActions.RightClick.started -= OnRightClickStarted;
            mouseActions.RightClick.canceled -= OnRightClickCanceled;
            mouseActions.Disable();
        }

        private void OnDisable()
        {
            if (!isInitialised) return;
            Unsubscribe();
        }
    }
}