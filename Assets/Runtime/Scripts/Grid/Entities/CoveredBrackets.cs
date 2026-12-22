using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.Grid
{
    // The mark of an emitter that's covered (Overlap): a smaller set of the cell's square brackets, in the emitter's
    // colour. A cell has one for each emitter covered in it, from front to back, each inside the one before. An element
    // is as large as its cell and works out its brackets when it's drawn, in whole screen pixels from the big brackets'
    // inner edges, so the lines are sharp and the gaps even on all four sides at any window size and on any screen
    public class CoveredBrackets : VisualElement
    {
        // the cell's sprite is 64 pixels a side. The space inside its brackets lies between these
        const float SpriteSize = 64f;
        const float InsideLeft = 12f;
        const float InsideTop = 13f;
        const float InsideRight = 51f;
        const float InsideBottom = 51f;

        // the width of the lines, and of the gap round each set where a cell has one, two or three: shares of the cell
        const float LineShare = 0.049f;
        static readonly float[] GapShares = { 0.132f, 0.069f, 0.0417f };

        // how much of a set's width each arm takes, as in the big brackets; the rest is open
        const float ArmShare = 20f / 51f;

        // the most emitters that can be covered in a cell: every colour but the one that shows
        public static int MaxCount => GapShares.Length;

        int place;
        int count = 1;
        float cellSize;

        public CoveredBrackets()
        {
            pickingMode = PickingMode.Ignore;
            AddToClassList("covered-mark");
            generateVisualContent += Draw;
        }

        // place: which of the emitters covered in the cell this is, from the front (0), and count: how many there are.
        // The cell's size is the grid's own, in panel units
        public void Show(int place, int count, Color colour, float cellSize)
        {
            this.place = place;
            this.count = count;
            this.cellSize = cellSize;

            style.unityBackgroundImageTintColor = colour;
            style.display = DisplayStyle.Flex;
            MarkDirtyRepaint();
        }

        public void Hide()
        {
            style.display = DisplayStyle.None;
        }

        // where a set goes in its cell, how thick its lines are and how long its arms, in screen pixels. Rounding makes
        // some cells a pixel larger than others: width and height are this one's. Size is the same for them all, and so
        // are the lines and gaps
        public static RectInt GetArea(int width, int height, float size, int place, int count, out int line, out int arm)
        {
            line = Mathf.Max(1, Mathf.FloorToInt(size * LineShare));

            int gap = GetGap(size, line, count);
            int inset = gap + place * (line + gap);

            int left = GetFirstPixel(InsideLeft, width) + inset;
            int top = GetFirstPixel(InsideTop, height) + inset;
            int right = GetFirstPixel(InsideRight, width) - inset;
            int bottom = GetFirstPixel(InsideBottom, height) - inset;

            arm = Mathf.Max(line, Mathf.RoundToInt((right - left) * ArmShare));

            return new RectInt(left, top, right - left, bottom - top);
        }

        // the gap round each set. In a small cell, rounding it up could close the innermost one: it gives way there
        private static int GetGap(float size, int line, int count)
        {
            int gap = Mathf.Max(1, Mathf.RoundToInt(size * GapShares[count - 1]));
            int inside = Mathf.FloorToInt(Mathf.Floor(size) * (InsideBottom - InsideTop) / SpriteSize);

            while (gap > 1 && inside - 2 * (count * gap + (count - 1) * line) < 2.5f * line) gap--;

            return gap;
        }

        // the sprite isn't smoothed: a screen pixel shows the sprite's pixel that its middle falls on
        private static int GetFirstPixel(float spritePixel, int size)
        {
            return Mathf.CeilToInt(spritePixel * size / SpriteSize - 0.5f);
        }

        private void Draw(MeshGenerationContext context)
        {
            float scale = scaledPixelsPerPoint;
            RectInt area = GetArea(Mathf.RoundToInt(layout.width * scale), Mathf.RoundToInt(layout.height * scale),
                cellSize * scale, place, count, out int line, out int arm);

            if (area.width <= 2 * line || area.height <= 2 * line) return;

            // the outer corners are cut, as the big ones' are, once there are pixels enough for it to show
            int cut = line / 5;

            MeshWriteData mesh = context.Allocate(8 * 4, 8 * 6);
            Color32 colour = resolvedStyle.unityBackgroundImageTintColor;
            int corners = 0;

            // the parts of a bracket, side by side so that a dimmed colour is even: its line and its two arms
            AddToBoth(0, cut, cut, area.height - 2 * cut);
            AddToBoth(cut, 0, line - cut, area.height);
            AddToBoth(line, 0, arm - line, line);
            AddToBoth(line, area.height - line, arm - line, line);

            void AddToBoth(int fromSide, int y, int width, int height)
            {
                AddRect(area.x + fromSide, area.y + y, width, height);
                AddRect(area.xMax - fromSide - width, area.y + y, width, height);
            }

            void AddRect(int x, int y, int width, int height)
            {
                AddCorner(x, y + height);
                AddCorner(x, y);
                AddCorner(x + width, y);
                AddCorner(x + width, y + height);

                foreach (int corner in RectCorners)
                    mesh.SetNextIndex((ushort)(corners - 4 + corner));
            }

            void AddCorner(int x, int y)
            {
                mesh.SetNextVertex(new Vertex { position = new Vector3(x / scale, y / scale, Vertex.nearZ), tint = colour });
                corners++;
            }
        }

        // a rectangle as two triangles, clockwise
        static readonly int[] RectCorners = { 0, 1, 2, 2, 3, 0 };
    }
}
