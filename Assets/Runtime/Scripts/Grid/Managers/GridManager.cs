using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.UI.Toolkit;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.Grid
{
    // The 8×8 grid, drawn by UI Toolkit with the app's own cell sprite and colours (GridConfig): grey cells, a lane's
    // cells tinted while 2-Lane is on for its colour, a placed emitter's cell in that colour, a muted colour dimmed.
    // An emitter that's covered by another (Overlap) is a smaller set of brackets in its colour, inside the cell's.
    // It's as tall as the window lets it be, in whole pixels per cell, as long as the right column keeps its width.
    // Cells are addressed as before: (x, y) with y = 0 at the bottom row.
    public class GridManager : MonoBehaviour
    {
        [SerializeField] Sprite cellSprite;
        [Tooltip("The shaded circle the colour buttons are drawn with, tinted")]
        [SerializeField] Sprite emitterSprite;

        const float MutedAlpha = 0.3f;
        const int MinCell = 40;

        int width, height;
        int columnsPerLane;

        Color defaultColour;
        Color[] laneColours;
        Color[] emitterColours;

        // the colour placed in each cell (-1 for none), by Tempera index
        int[] cellColours;
        // the colours covered in each cell, from front to back, and how many they are
        int[][] coveredColours;
        int[] coveredCounts;
        readonly bool[] isTwoLane = new bool[4];
        readonly bool[] isMuted = new bool[4];

        VisualElement gridPanel;          // the sunk area: the colour circles, and the grid under them
        VisualElement gridElement;
        VisualElement[] cells;            // by Tempera index. A cell's children are its covered emitters' brackets
        int cellSize = MinCell;
        float pixelsPerUnit;

        private void Awake()
        {
            width = ConfigRegistry.Grid.GridWidth;
            height = ConfigRegistry.Grid.GridHeight;
            columnsPerLane = ConfigRegistry.Grid.ColumnsPerLane;

            defaultColour = ConfigRegistry.Grid.DefaultBgTileColor;
            laneColours = new[] { ConfigRegistry.Grid.BgTileBlue, ConfigRegistry.Grid.BgTileRed, ConfigRegistry.Grid.BgTileYellow, ConfigRegistry.Grid.BgTileGreen };
            emitterColours = new[] { ConfigRegistry.Grid.EmitterBlue, ConfigRegistry.Grid.EmitterRed, ConfigRegistry.Grid.EmitterYellow, ConfigRegistry.Grid.EmitterGreen };

            cellColours = new int[width * height];
            for (int i = 0; i < cellColours.Length; i++) cellColours[i] = -1;
            coveredColours = new int[width * height][];
            for (int i = 0; i < coveredColours.Length; i++) coveredColours[i] = new int[CoveredBrackets.MaxCount];
            coveredCounts = new int[width * height];
        }

        private void Start()
        {
            UiRoot.Do(Build);
        }

        private void Build(VisualElement root)
        {
            gridPanel = root.Q("GridPanel");
            gridElement = root.Q("Grid");
            cells = new VisualElement[width * height];

            // rows top to bottom, as on screen
            for (int y = height - 1; y >= 0; y--)
            {
                for (int x = 0; x < width; x++)
                {
                    var cell = new VisualElement { name = $"Cell{x}{y}", pickingMode = PickingMode.Position };
                    cell.AddToClassList("cell");
                    cell.style.backgroundImage = new StyleBackground(cellSprite);
                    cell.userData = new Vector2Int(x, y);
                    gridElement.Add(cell);
                    cells[EmitterUtils.PositionToIndex(new Vector2Int(x, y))] = cell;
                }
            }

            gridPanel.RegisterCallback<GeometryChangedEvent>(_ => Resize(root));
            root.RegisterCallback<GeometryChangedEvent>(_ => Resize(root));

            // the colour circles above the grid use the emitter sprite's shading, tinted
            string[] names = { "Blue", "Red", "Yellow", "Green" };
            for (int i = 0; i < names.Length; i++)
            {
                Color colour = emitterColours[i];
                foreach (string prefix in new[] { "Draw", "Mute", "Transform" })
                {
                    root.Query(prefix + names[i]).ForEach(e =>
                    {
                        e.style.backgroundImage = new StyleBackground(emitterSprite);
                        e.style.unityBackgroundImageTintColor = colour;
                        e.style.backgroundColor = Color.clear;
                    });
                }
            }

            RedrawAll();
        }

        // a window moved to a screen of another density, or resized to the same shape, has as many units as before, so
        // nothing is laid out again. The covered emitters' brackets are worked out in pixels, so they're redrawn here
        private void Update()
        {
            if (cells == null || gridElement.scaledPixelsPerPoint == pixelsPerUnit) return;

            pixelsPerUnit = gridElement.scaledPixelsPerPoint;
            RedrawAll();
        }

        // the grid takes the left column's height, or in a squarish window the width the right column leaves it; the left
        // column is as wide as the grid
        private void Resize(VisualElement root)
        {
            // the grid panel fills the left column's height; the grid takes what's left under the colour circles
            VisualElement colours = root.Q("DrawColours");
            if (float.IsNaN(gridPanel.contentRect.height) || gridPanel.contentRect.height <= 0) return;

            // in a wide window the room down is exactly a whole number of cells, and in a squarish one so is the room across.
            // But every spacing is rounded to whole pixels on its own, so the room is measured a little more or less than
            // that, and the grid would come out a size smaller in about half of all window sizes. So there are 4 to spare:
            // down, out of the panel's padding, and across, in the right column's least width (Studio.uss)
            const float spare = 4f;
            const float panelPadding = 16f * 2f + 2f;
            VisualElement left = root.Q("Left");
            float roomDown = gridPanel.contentRect.height - colours.layout.height - 6f + spare;
            float roomAcross = left.parent.contentRect.width - left.resolvedStyle.marginRight - panelPadding
                               - root.Q("Right").resolvedStyle.minWidth.value;
            cellSize = Mathf.Max(MinCell, Mathf.FloorToInt(Mathf.Min(roomDown / height, roomAcross / width)));
            float side = cellSize * width;

            if (Mathf.Approximately(gridElement.style.width.value.value, side)) return;

            gridElement.style.width = side;
            gridElement.style.height = cellSize * height;
            left.style.width = side + panelPadding;
            foreach (VisualElement cell in cells)
            {
                cell.style.width = cellSize;
                cell.style.height = cellSize;
            }

            // the covered emitters' brackets are sized with the cells
            RedrawAll();
        }

        public void SetBackgroundBlockColor(int blockId, bool isSet)
        {
            if (blockId < 0 || blockId >= isTwoLane.Length) return;
            isTwoLane[blockId] = isSet;
            RedrawAll();
        }

        // the cell under a screen position (Input System coordinates, origin bottom left), if the pointer is over the
        // grid and nothing is drawn over it there
        public bool TryGetCellAtScreen(Vector2 screenPosition, out Vector2Int cellPosition)
        {
            cellPosition = default;
            VisualElement picked = Pick(screenPosition);

            if (picked == null || picked.parent != gridElement || !(picked.userData is Vector2Int position)) return false;

            cellPosition = position;
            return true;
        }

        // whether a mouse press at a screen position can draw: it's on the grid or in the sunk area round it (a stroke
        // may start beside the grid and sweep in), not on a colour circle, nor on anything drawn over the grid (while a
        // menu is open, a press anywhere only closes it)
        public bool IsDrawingArea(Vector2 screenPosition)
        {
            for (VisualElement element = Pick(screenPosition); element != null; element = element.parent)
            {
                if (element is Button) return false;
                if (element == gridPanel) return true;
            }

            return false;
        }

        // the topmost element under a screen position
        private VisualElement Pick(Vector2 screenPosition)
        {
            if (gridElement == null || gridElement.panel == null) return null;

            IPanel panel = gridElement.panel;
            return panel.Pick(RuntimePanelUtils.ScreenToPanel(panel, new Vector2(screenPosition.x, Screen.height - screenPosition.y)));
        }

        public void RemoveTile(Vector2Int position)
        {
            int index = EmitterUtils.PositionToIndex(position);
            cellColours[index] = -1;
            coveredCounts[index] = 0;
            Redraw(index);
        }

        public void AddTile(EmitterDetail emitterDetail)
        {
            int index = EmitterUtils.PositionToIndex(emitterDetail.Position);
            cellColours[index] = emitterDetail.EmitterId;
            coveredCounts[index] = 0;
            Redraw(index);
        }

        // a muted colour is drawn dimmed: it's kept in the frames but not sent to the Tempera
        public void SetMuted(int emitterId, bool muted)
        {
            if (emitterId < 0 || emitterId >= isMuted.Length) return;
            isMuted[emitterId] = muted;
            RedrawAll();
        }

        public void DrawFrame(FrameDetail frameDetail)
        {
            for (int i = 0; i < cellColours.Length; i++)
            {
                cellColours[i] = -1;
                coveredCounts[i] = frameDetail.Covered.GetColours(i, coveredColours[i]);
            }

            ulong[] groups = frameDetail.EmitterGroups;
            for (int emitterId = 0; groups != null && emitterId < groups.Length; emitterId++)
            {
                ulong group = groups[emitterId];
                if (group == 0) continue;
                for (int index = 0; index < cellColours.Length; index++)
                {
                    if ((group & (1UL << index)) != 0) cellColours[index] = emitterId;
                }
            }

            RedrawAll();
        }

        private void RedrawAll()
        {
            if (cells == null) return;
            for (int index = 0; index < cells.Length; index++) Redraw(index);
        }

        private void Redraw(int index)
        {
            if (cells == null || cells[index] == null) return;

            int emitterId = cellColours[index];
            Color colour;

            if (emitterId >= 0)
            {
                colour = GetEmitterColour(emitterId);
            }
            else
            {
                Vector2Int position = EmitterUtils.IndexToPosition((byte)index);
                int lane = position.x / columnsPerLane;
                colour = lane < isTwoLane.Length && isTwoLane[lane] ? laneColours[lane] : defaultColour;
            }

            cells[index].style.unityBackgroundImageTintColor = colour;
            RedrawCovered(index);
        }

        private void RedrawCovered(int index)
        {
            VisualElement cell = cells[index];
            int count = coveredCounts[index];

            // made when the cell first needs them
            while (cell.childCount < count) cell.Add(new CoveredBrackets());

            for (int i = 0; i < cell.childCount; i++)
            {
                var brackets = (CoveredBrackets)cell[i];

                if (i < count) brackets.Show(i, count, GetEmitterColour(coveredColours[index][i]), cellSize);
                else brackets.Hide();
            }
        }

        private Color GetEmitterColour(int emitterId)
        {
            Color colour = emitterColours[emitterId];
            if (isMuted[emitterId]) colour.a *= MutedAlpha;
            return colour;
        }
    }
}
