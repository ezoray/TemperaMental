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

        // the frame as the Random slider's drag last left it
        FrameSnapshot draggedFrame;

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

        public void ActionOnFramesLoaded(List<Frame> frames, bool isAppend) => transformManager.ActionOnFramesLoaded();

        // transform rate slider after conversion by UI manager
        public void ActionOnTransformRateChanged(float rate) => transformManager.SetTransformRate((int)rate);

        // random slider, pressed: its next value starts a drag
        public void ActionOnRandomSliderPressed() => draggedFrame = null;

        // random slider. While transform results are recorded, a drag adds one frame: its first value does, and the others
        // change that one, unless something else has changed it or gone to another since
        public void ActionOnRandomValueChanged(float randomValue)
        {
            FrameSnapshot frame = frameManager.GetCurrentFrameSnapshot();

            frameManager.IsResultInPlace = ReferenceEquals(frame, draggedFrame);
            transformManager.RandomiseEmitters(frame, Mathf.RoundToInt(randomValue));
            frameManager.IsResultInPlace = false;

            draggedFrame = frameManager.GetCurrentFrameSnapshot();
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
