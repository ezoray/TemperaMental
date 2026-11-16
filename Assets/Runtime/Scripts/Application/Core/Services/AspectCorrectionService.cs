namespace TemperaMental.Applications.Core
{
    using TemperaMental.Applications.Config;
    using UnityEngine;

    // Since 2.0 the window can be any shape (the UI scales to fit, the grid takes the left column's height); this
    // only keeps a windowed app from being made smaller than MinWidth × MinHeight, once a resize has settled.
    public class AspectCorrectionService : MonoBehaviour
    {
        int minWidth = 1280;
        int minHeight = 800;

        int lastWidth;
        int lastHeight;

        const float ResizeDelay = 0.75f;
        float resizeTimer;

        private void Awake()
        {
            lastWidth = Screen.width;
            lastHeight = Screen.height;

            minWidth = ConfigRegistry.App.MinWidth;
            minHeight = ConfigRegistry.App.MinHeight;
        }

        private void Update()
        {
            if (Screen.fullScreen) return;

            if (Screen.width != lastWidth || Screen.height != lastHeight)
            {
                lastWidth = Screen.width;
                lastHeight = Screen.height;
                resizeTimer = ResizeDelay;
            }

            if (resizeTimer <= 0f) return;

            resizeTimer -= Time.unscaledDeltaTime;
            if (resizeTimer > 0f) return;

            if (Application.isEditor) return;
            if (Screen.width >= minWidth && Screen.height >= minHeight) return;

            Screen.SetResolution(Mathf.Max(Screen.width, minWidth), Mathf.Max(Screen.height, minHeight), false);
        }
    }
}
