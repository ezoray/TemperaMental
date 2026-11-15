using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.Utils;
using UnityEngine;
using UnityEngine.Tilemaps;

namespace TemperaMental.Grid
{
    public class EmitterTilemapManager : MonoBehaviour
    {
        [SerializeField] Tilemap emitterTilemap;
        [SerializeField] TileBase tile;

        Color[] emitterColors;
        int gridSize;

        // the colour drawn in each cell (-1 for none), so muting can redraw a colour's tiles dimmed
        int[] cellColours;
        readonly bool[] isMuted = new bool[4];
        const float MutedAlpha = 0.3f;

        private void Awake()
        {
            emitterColors = new Color[]
            {
                ConfigRegistry.Grid.EmitterBlue,
                ConfigRegistry.Grid.EmitterRed,
                ConfigRegistry.Grid.EmitterYellow,
                ConfigRegistry.Grid.EmitterGreen
            };

            gridSize = ConfigRegistry.Grid.GridWidth * ConfigRegistry.Grid.GridHeight;

            cellColours = new int[gridSize];
            for (int i = 0; i < gridSize; i++) cellColours[i] = -1;
        }

        public void ClearTiles()
        {
            emitterTilemap.ClearAllTiles();
            for (int i = 0; i < cellColours.Length; i++) cellColours[i] = -1;
        }

        public void RemoveTile(Vector2Int position)
        {
            emitterTilemap.SetTile(new Vector3Int(position.x, position.y), null);
            cellColours[EmitterUtils.PositionToIndex(position)] = -1;
        }

        // a muted colour is drawn dimmed: it's kept in the frames but not sent to the Tempera
        public void SetMuted(int emitterId, bool muted)
        {
            if (emitterId < 0 || emitterId >= isMuted.Length) return;

            isMuted[emitterId] = muted;

            for (int index = 0; index < cellColours.Length; index++)
            {
                if (cellColours[index] != emitterId) continue;

                Vector2Int position = EmitterUtils.IndexToPosition((byte)index);
                emitterTilemap.SetColor(new Vector3Int(position.x, position.y), ColourFor(emitterId));
            }
        }

        private Color ColourFor(int emitterId)
        {
            Color colour = emitterColors[emitterId];
            if (isMuted[emitterId]) colour.a *= MutedAlpha;
            return colour;
        }

        public void AddTile(EmitterDetail emitterDetail)
        {
            SetTile(emitterDetail.Position, emitterDetail.EmitterId);
        }

        // draw all emitters from ulong groups
        public void AddTiles(ulong[] emitterGroups)
        {
            for (byte emitterId = 0; emitterId < emitterGroups.Length; emitterId++)
            {
                ulong group = emitterGroups[emitterId];
                if (group == 0) continue;
                for (byte pos = 0; pos < gridSize; pos++)
                {
                    if ((group & (1UL << pos)) != 0)
                    {
                        SetTile(EmitterUtils.IndexToPosition(pos), emitterId);
                    }
                }
            }
        }

        private void SetTile(Vector2Int position, int emitterId)
        {
            Vector3Int tilePosition = new Vector3Int(position.x, position.y);
            emitterTilemap.SetTile(tilePosition, tile);
            emitterTilemap.SetTileFlags(tilePosition, TileFlags.None);
            emitterTilemap.SetColor(tilePosition, ColourFor(emitterId));
            cellColours[EmitterUtils.PositionToIndex(position)] = emitterId;
        }
    }
}