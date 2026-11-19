using UnityEngine;

namespace TemperaMental.Applications.Config
{
    [CreateAssetMenu(fileName = "AppConfig", menuName = "Scriptable Objects/AppConfig")]
    public class AppConfig : ScriptableObject
    {
        public int FrameRate = 60;

        // app aspect ratio handling
        public float TargetRatio = 3f / 4f;

        // window sizes in points (pixels on Windows): the smallest it can be made, and the size it opens at when it's
        // smaller than that (AspectCorrectionService)
        public int MinWidth = 1280;
        public int MinHeight = 800;
        public int DefaultWidth = 1440;
        public int DefaultHeight = 900;

        // mouse drag settings
        public float DragDelay = 0.1f;
        public float DragDistanceThreshold = 10f;
        public float ProcessRate = 0.025f;

        // repeatable button values
        public float InitialDelay = 0.6f;
        public float RepeatRate = 0.1f;
    }
}
