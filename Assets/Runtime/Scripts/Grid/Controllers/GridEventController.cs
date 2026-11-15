using TemperaMental.Core;
using UnityEngine;

namespace TemperaMental.Grid
{
    public class GridEventController : MonoBehaviour
    {
        [SerializeField] GridManager gridManager;

        public void ActionOnEmitterTwoLaneChanged(int emitterId, bool isSet)
        {
            gridManager.SetBackgroundBlockColor(emitterId, isSet);
        }

        public void ActionOnMuteChanged(int emitterId, bool isMuted) => gridManager.SetMuted(emitterId, isMuted);

        public void ActionOnAddEmitter(EmitterDetail emitterDetail)
        {
            gridManager.AddTile(emitterDetail);
        }

        public void ActionOnRemoveEmitter(EmitterDetail emitterDetail)
        {
            gridManager.RemoveTile(emitterDetail.Position);
        }

        public void ActionOnFrameChanged(FrameDetail frameDetail)
        {
            gridManager.DrawFrame(frameDetail);
        }
    }
}
