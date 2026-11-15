using System;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using UnityEngine;

namespace TemperaMental.Grid
{
    public class GridManager : MonoBehaviour
    {
        [SerializeField] BaseTilemapManager baseTilemapManager;
        [SerializeField] EmitterTilemapManager emitterTilemapManager;

        BoundsInt gridBounds;


        private void Awake()
        {
             gridBounds = new BoundsInt(0, 0, 0, ConfigRegistry.Grid.GridWidth, ConfigRegistry.Grid.GridHeight, 1);
        }

        public void SetBackgroundBlockColor(int blockId, bool isSet)
        {
            baseTilemapManager.SetTileBlockColor(blockId, isSet);
        }

        public bool TryGetCellPositionInGrid(Vector3 worldPoint, out Vector3Int cellPosition)
        {
            cellPosition = baseTilemapManager.BaseTilemap.WorldToCell(worldPoint);

            return gridBounds.Contains(cellPosition);
        }

        public void RemoveTile(Vector2Int position)
        {
            emitterTilemapManager.RemoveTile(position);
        }

        public void AddTile(EmitterDetail emitterDetail)
        {
            emitterTilemapManager.AddTile(emitterDetail);
        }

        public void SetMuted(int emitterId, bool isMuted) => emitterTilemapManager.SetMuted(emitterId, isMuted);

        public void DrawFrame(FrameDetail frameDetail)
        {
            emitterTilemapManager.ClearTiles();
            emitterTilemapManager.AddTiles(frameDetail.EmitterGroups);
        }
    }
}
