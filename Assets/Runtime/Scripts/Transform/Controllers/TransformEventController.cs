using System;
using System.Collections.Generic;
using TemperaMental.Core;
using TemperaMental.Frames;
using UnityEngine;

namespace TemperaMental.Transforms
{
    public class TransformEventController : MonoBehaviour
    {
        [SerializeField] TransformManager transformManager;
        [SerializeField] FrameManager frameManager;

        public void OnClickChangeCurrentTransformMode() => transformManager.ChangeCurrentTransformMode();

        public void OnClickChangeTransformMode(int transformType)
        {
            transformManager.ChangeTransformMode((TransformType)transformType);
        }

        public void OnReset() => transformManager.ResetTransforms();

        public void OnClickDirection(int directionValue)
        {
            transformManager.HandleDirectionChange(frameManager.GetCurrentFrameSnapshot(), directionValue);
        }

        public void OnClickToggleLatching() => transformManager.ToggleLatching();

        public void OnClickToggleWrapping() => transformManager.ToggleWrapping();

        public void OnClickOverlap(int overlap)
        {
            if (Enum.IsDefined(typeof(TransformOverlap), overlap)) transformManager.SetOverlap((TransformOverlap)overlap);
        }

        // Delete, Under, Over and round again
        public void OnClickNextOverlap()
        {
            int count = Enum.GetValues(typeof(TransformOverlap)).Length;
            OnClickOverlap(((int)transformManager.Overlap + 1) % count);
        }

        public void ActionOnFramesLoaded(List<Frame> frames, bool isAppend) => transformManager.UnlatchTransforms();

        // transform rate slider after conversion by UI manager
        public void ActionOnTransformRateChanged(float rate) => transformManager.SetTransformRate((int)rate);

        // random slider
        public void ActionOnRandomValueChanged(float randomValue)
        {
            transformManager.RandomiseEmitters(frameManager.GetCurrentFrameSnapshot(), Mathf.RoundToInt(randomValue));
        }

        public void ActionOnPlaybackStateChanged(PlaybackState playbackState) => transformManager.SetPlaybackState(playbackState);

        public void OnClickSelectEmitter(int emitterId)
        {
            transformManager.SelectEmitter(emitterId);
        }

        public void OnClickSetTransformType(int transformType)
        {
            if (Enum.IsDefined(typeof(TransformType), transformType))
            {
                transformManager.SetTransformType((TransformType)transformType);
            }
        }
    }
}
