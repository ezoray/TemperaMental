namespace TemperaMental.Applications.Core
{
    using System;
    using System.Runtime.InteropServices;
    using TemperaMental.Applications.Config;
    using UnityEngine;

    // Keeps a windowed app a usable size. Since 2.0 the window can be any shape (the UI scales to fit, the grid takes
    // the left column's height); this opens it at DefaultWidth × DefaultHeight if it's smaller than the minimum (the
    // first run, or a size saved by an earlier version) and doesn't let it be made smaller than MinWidth × MinHeight,
    // once a resize has settled.
    // The sizes are in points, what the user sees. Unity sizes a macOS window in pixels, so on a Retina screen (2
    // pixels a point) its 1440 × 900 is a window half as wide and high as meant, with the UI drawn at half size; the
    // sizes are multiplied by the window's pixels per point there. Windows sizes stay in pixels, as before 2.0.
    public class AspectCorrectionService : MonoBehaviour
    {
        int minWidth = 1280;
        int minHeight = 800;
        int defaultWidth = 1440;
        int defaultHeight = 900;

        int lastWidth;
        int lastHeight;

        const float ResizeDelay = 0.75f;
        float resizeTimer;

        float pixelsPerPoint = 1f;

        private void Awake()
        {
            lastWidth = Screen.width;
            lastHeight = Screen.height;

            minWidth = ConfigRegistry.App.MinWidth;
            minHeight = ConfigRegistry.App.MinHeight;
            defaultWidth = ConfigRegistry.App.DefaultWidth;
            defaultHeight = ConfigRegistry.App.DefaultHeight;
        }

        private void Start()
        {
            if (Application.isEditor) return;

            pixelsPerPoint = PixelsPerPoint(pixelsPerPoint);
            Debug.Log($"Window {Screen.width} × {Screen.height} pixels, {pixelsPerPoint} a point, " +
                      $"display {Screen.currentResolution.width} × {Screen.currentResolution.height}, full screen {Screen.fullScreen}");

            if (Screen.fullScreen || IsLargeEnough()) return;

            Resize(InPixels(defaultWidth), InPixels(defaultHeight));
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

            // the window may have moved to a screen with another density
            pixelsPerPoint = PixelsPerPoint(pixelsPerPoint);
            if (IsLargeEnough()) return;

            Resize(Mathf.Max(Screen.width, InPixels(minWidth)), Mathf.Max(Screen.height, InPixels(minHeight)));
        }

        bool IsLargeEnough() => Screen.width >= InPixels(minWidth) && Screen.height >= InPixels(minHeight);

        int InPixels(int points) => Mathf.RoundToInt(points * pixelsPerPoint);

        static void Resize(int width, int height)
        {
            Debug.Log($"Window resized to {width} × {height} pixels");
            Screen.SetResolution(width, height, false);
        }

        // macOS: the backing scale factor of the app's window (or of the screen with the keyboard focus); elsewhere 1.
        // Keeps the last value if macOS can't say.
        static float PixelsPerPoint(float last)
        {
            if (Application.platform != RuntimePlatform.OSXPlayer) return 1f;

            try
            {
                // every object is checked before it's messaged: messaging a bad pointer would bring the process down
                IntPtr application = SendMessage(GetClass("NSApplication"), Selector("sharedApplication"));
                IntPtr window = application == IntPtr.Zero ? IntPtr.Zero : SendMessage(application, Selector("keyWindow"));
                if (window == IntPtr.Zero && application != IntPtr.Zero) window = SendMessage(application, Selector("mainWindow"));

                IntPtr target = window;
                if (target == IntPtr.Zero)
                {
                    IntPtr screenClass = GetClass("NSScreen");
                    if (screenClass != IntPtr.Zero) target = SendMessage(screenClass, Selector("mainScreen"));
                }

                if (target == IntPtr.Zero) return last;

                double scale = SendMessageDouble(target, Selector("backingScaleFactor"));
                return scale >= 1 && scale <= 4 ? (float)scale : last;
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"Couldn't read the screen's pixels per point: {ex.Message}");
                return last;
            }
        }

        // macOS (native libraries are only loaded when first called, so these are safe to declare everywhere)

        const string ObjCLibrary = "/usr/lib/libobjc.A.dylib";

        [DllImport(ObjCLibrary, EntryPoint = "objc_getClass")]
        static extern IntPtr GetClass(string name);

        [DllImport(ObjCLibrary, EntryPoint = "sel_registerName")]
        static extern IntPtr Selector(string name);

        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend")]
        static extern IntPtr SendMessage(IntPtr receiver, IntPtr selector);

        // a CGFloat return: objc_msgSend returns a double in a register on both arm64 and x86-64
        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend")]
        static extern double SendMessageDouble(IntPtr receiver, IntPtr selector);
    }
}
