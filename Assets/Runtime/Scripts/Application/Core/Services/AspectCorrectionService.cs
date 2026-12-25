namespace TemperaMental.Applications.Core
{
    using System;
    using System.Runtime.InteropServices;
    using TemperaMental.Applications.Config;
    using UnityEngine;

    // Keeps a windowed app a usable size. Since 2.0 the window can be any shape (the UI scales to fit, the grid takes
    // the left column's height); this opens it at DefaultWidth × DefaultHeight on a Retina Mac's first run and if it's
    // smaller than the minimum (a size saved by an earlier version), and doesn't let it be made smaller than MinWidth ×
    // MinHeight, once a resize has settled. At start it also keeps the window inside the screen's work area (clear of
    // the menu bar and the Dock or taskbar): macOS lets a window run under the Dock, which hid the bottom of the app. An app
    // closed in full screen opens in it again: then this is done with the window it has on leaving it.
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

        // opened in full screen, so the first window is still to come, and to be fitted
        bool isFitDue;

        float pixelsPerPoint = 1f;

        // Unity remembers the window's size in pixels, so a window last used on a screen of another density comes back at
        // half or twice its size. The pixels per point it had are kept beside it, to turn the size back into points
        const string ScalePrefsKey = "WindowPixelsPerPoint";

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

            isFitDue = Screen.fullScreen;
            if (!isFitDue) FitWindow();
        }

        // the window's first size: the default one where it's too small or Unity's own first one, else what it was in points,
        // and no larger than the work area
        void FitWindow()
        {
            Vector2Int area = WorkAreaInPoints();
            Debug.Log($"Work area {area.x} × {area.y} points");

            int width = Screen.width, height = Screen.height;
            float savedScale = PlayerPrefs.GetFloat(ScalePrefsKey, 0f);
            if (!IsLargeEnough() || IsFirstRunSize())
            {
                width = InPixels(defaultWidth);
                height = InPixels(defaultHeight);
            }
            else if (savedScale >= 1f && Mathf.Abs(savedScale - pixelsPerPoint) > 0.01f)
            {
                width = Mathf.Max(InPixels(minWidth), Mathf.RoundToInt(Screen.width / savedScale * pixelsPerPoint));
                height = Mathf.Max(InPixels(minHeight), Mathf.RoundToInt(Screen.height / savedScale * pixelsPerPoint));
                Debug.Log($"Window was saved at {savedScale} pixels a point: {Screen.width} × {Screen.height} becomes {width} × {height}");
            }

            // the window's content inside the work area, leaving room for the title bar
            if (area.x > 0 && area.y > 0)
            {
                width = Mathf.Min(width, InPixels(Mathf.Max(minWidth, area.x)));
                height = Mathf.Min(height, InPixels(Mathf.Max(minHeight, area.y - TitleBarPoints)));
            }

            if (width != Screen.width || height != Screen.height) Resize(width, height);
            SaveScale();
            StartCoroutine(KeepInWorkArea());
        }

        // a window remembered low on the screen can still reach under the Dock or taskbar, and one that grew past the
        // screen's side: once the size has settled, move it so it's inside the work area
        System.Collections.IEnumerator KeepInWorkArea()
        {
            for (int i = 0; i < 10; i++) yield return null;
            if (Screen.fullScreen) yield break;

            try
            {
                if (Application.platform == RuntimePlatform.OSXPlayer) MacKeepInVisibleFrame();
                else KeepInWorkAreaElsewhere();
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"Couldn't keep the window inside the work area: {ex.Message}");
            }
        }

        // Windows: Unity's work area and window position, both in pixels from the display's top left
        static void KeepInWorkAreaElsewhere()
        {
            DisplayInfo display = Screen.mainWindowDisplayInfo;
            RectInt area = display.workArea;
            Vector2Int position = Screen.mainWindowPosition;
            int windowHeight = Screen.height + TitleBarPoints;
            if (area.height <= 0 || area.width <= 0) return;

            // up, clear of the taskbar, and sideways onto the screen (a window that grew can reach past its edges)
            int x = Mathf.Max(area.x, Mathf.Min(position.x, area.xMax - Screen.width));
            int y = position.y + windowHeight > area.yMax ? Mathf.Max(area.y, area.yMax - windowHeight) : position.y;
            if (x == position.x && y == position.y) return;

            var target = new Vector2Int(x, y);
            Debug.Log($"Window moved from {position.x}, {position.y} to {target.x}, {target.y}, inside the work area");
            Screen.MoveMainWindowTo(display, target);
        }

        // macOS: the window's frame and its screen's visible frame, both in points from the bottom left (Cocoa's
        // coordinates); a window whose bottom is below the visible frame (under the Dock) is raised to sit on it, and
        // one past its left or right edge is moved in
        static void MacKeepInVisibleFrame()
        {
            IntPtr window = MacWindow();
            IntPtr screen = window == IntPtr.Zero ? IntPtr.Zero : SendMessage(window, Selector("screen"));
            if (window == IntPtr.Zero || screen == IntPtr.Zero) return;

            NSRect frame = GetRect(window, "frame");
            NSRect visible = GetRect(screen, "visibleFrame");
            Debug.Log($"Window frame {frame.X}, {frame.Y}, {frame.Width} × {frame.Height}; visible {visible.X}, {visible.Y}, " +
                      $"{visible.Width} × {visible.Height} (points, from the bottom left)");
            if (visible.Height < 1 || visible.Width < 1) return;

            // up, clear of the Dock, and sideways onto the screen: a window that grew (opened at its size in points)
            // can reach past the screen's left or right edge
            double y = frame.Y;
            if (frame.Y < visible.Y - 0.5) y = Math.Min(visible.Y + frame.Height, visible.Y + visible.Height) - frame.Height;
            double x = Math.Max(visible.X, Math.Min(frame.X, visible.X + visible.Width - frame.Width));
            if (Math.Abs(x - frame.X) < 0.5 && Math.Abs(y - frame.Y) < 0.5) return;

            var origin = new NSPoint { X = x, Y = y };
            SendMessagePoint(window, Selector("setFrameOrigin:"), origin);
            Debug.Log($"Window moved to {origin.X}, {origin.Y}, inside the screen's visible frame");
        }

        // the app's window: the one with the keyboard focus, or its main one. It has neither while another app is in
        // front (one clicked while this was starting, say), so then the first of its windows on screen. Every object is
        // checked before it's messaged: messaging a bad pointer would bring the process down
        static IntPtr MacWindow()
        {
            IntPtr application = SendMessage(GetClass("NSApplication"), Selector("sharedApplication"));
            if (application == IntPtr.Zero) return IntPtr.Zero;
            IntPtr window = SendMessage(application, Selector("keyWindow"));
            if (window == IntPtr.Zero) window = SendMessage(application, Selector("mainWindow"));
            if (window != IntPtr.Zero) return window;

            IntPtr windows = SendMessage(application, Selector("windows"));
            long count = windows == IntPtr.Zero ? 0 : SendMessage(windows, Selector("count")).ToInt64();
            IntPtr first = IntPtr.Zero;
            for (long i = 0; i < count; i++)
            {
                window = SendMessageIndex(windows, Selector("objectAtIndex:"), new IntPtr(i));
                if (window == IntPtr.Zero) continue;
                if (SendMessageBool(window, Selector("isVisible")) != 0) return window;
                if (first == IntPtr.Zero) first = window;
            }

            return first;
        }

        // an NSRect (four doubles) comes back in registers on arm64, through a hidden pointer (_stret) on x86-64
        static NSRect GetRect(IntPtr receiver, string selector) =>
            RuntimeInformation.ProcessArchitecture == Architecture.X64
                ? SendMessageRectStret(receiver, Selector(selector))
                : SendMessageRect(receiver, Selector(selector));

        // the title bar and frame: 28 points on macOS; about 40 pixels on Windows at 100 %
        static int TitleBarPoints => Application.platform == RuntimePlatform.OSXPlayer ? 28 : 40;

        // the usable part of the window's screen (without the menu bar and the Dock, or the taskbar), in points
        Vector2Int WorkAreaInPoints()
        {
            try
            {
                if (Application.platform == RuntimePlatform.OSXPlayer)
                {
                    Vector2Int visible = MacVisibleFrame();
                    if (visible.x > 0) return visible;
                }

                RectInt workArea = Screen.mainWindowDisplayInfo.workArea;
                return new Vector2Int(Mathf.RoundToInt(workArea.width / pixelsPerPoint), Mathf.RoundToInt(workArea.height / pixelsPerPoint));
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"Couldn't read the screen's work area: {ex.Message}");
                return Vector2Int.zero;
            }
        }

        private void Update()
        {
            if (Screen.fullScreen)
            {
                // any size it has on leaving is a new one
                if (isFitDue) lastWidth = 0;
                return;
            }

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

            if (isFitDue)
            {
                isFitDue = false;
                FitWindow();
                return;
            }

            SaveScale();
            if (IsLargeEnough()) return;

            Resize(Mathf.Max(Screen.width, InPixels(minWidth)), Mathf.Max(Screen.height, InPixels(minHeight)));
        }

        void SaveScale()
        {
            if (Mathf.Abs(PlayerPrefs.GetFloat(ScalePrefsKey, 0f) - pixelsPerPoint) < 0.01f) return;

            PlayerPrefs.SetFloat(ScalePrefsKey, pixelsPerPoint);
            PlayerPrefs.Save();
        }

        bool IsLargeEnough() => Screen.width >= InPixels(minWidth) && Screen.height >= InPixels(minHeight);

        // a Retina Mac's first run: Unity opens the window at the player's default size (DefaultWidth × DefaultHeight)
        // taken as pixels, so half the size meant. That's over the minimum, so it has to be looked for
        bool IsFirstRunSize() => pixelsPerPoint > 1f && Screen.width == defaultWidth && Screen.height == defaultHeight;

        int InPixels(int points) => Mathf.RoundToInt(points * pixelsPerPoint);

        static void Resize(int width, int height)
        {
            Debug.Log($"Window resized to {width} × {height} pixels");
            Screen.SetResolution(width, height, false);
        }

        // macOS: the backing scale factor of the app's window (if it has none, of the screen with the keyboard focus,
        // which with two screens may not be the one it's on); elsewhere 1. Keeps the last value if macOS can't say.
        static float PixelsPerPoint(float last)
        {
            if (Application.platform != RuntimePlatform.OSXPlayer) return 1f;

            try
            {
                IntPtr target = MacWindow();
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

        // macOS: the visible frame of the window's screen (NSScreen visibleFrame, in points), or zero
        static Vector2Int MacVisibleFrame()
        {
            IntPtr window = MacWindow();
            IntPtr screen = window == IntPtr.Zero ? IntPtr.Zero : SendMessage(window, Selector("screen"));
            if (screen == IntPtr.Zero)
            {
                IntPtr screenClass = GetClass("NSScreen");
                if (screenClass != IntPtr.Zero) screen = SendMessage(screenClass, Selector("mainScreen"));
            }
            if (screen == IntPtr.Zero) return Vector2Int.zero;

            NSRect frame = GetRect(screen, "visibleFrame");
            if (frame.Width < 1 || frame.Height < 1 || frame.Width > 100000 || frame.Height > 100000) return Vector2Int.zero;
            return new Vector2Int((int)frame.Width, (int)frame.Height);
        }

        [StructLayout(LayoutKind.Sequential)]
        struct NSRect
        {
            public double X, Y, Width, Height;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct NSPoint
        {
            public double X, Y;
        }

        // macOS (native libraries are only loaded when first called, so these are safe to declare everywhere)

        const string ObjCLibrary = "/usr/lib/libobjc.A.dylib";

        [DllImport(ObjCLibrary, EntryPoint = "objc_getClass")]
        static extern IntPtr GetClass(string name);

        [DllImport(ObjCLibrary, EntryPoint = "sel_registerName")]
        static extern IntPtr Selector(string name);

        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend")]
        static extern IntPtr SendMessage(IntPtr receiver, IntPtr selector);

        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend")]
        static extern IntPtr SendMessageIndex(IntPtr receiver, IntPtr selector, IntPtr index);

        // a BOOL return: only the low byte counts
        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend")]
        static extern byte SendMessageBool(IntPtr receiver, IntPtr selector);

        // a CGFloat return: objc_msgSend returns a double in a register on both arm64 and x86-64
        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend")]
        static extern double SendMessageDouble(IntPtr receiver, IntPtr selector);

        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend")]
        static extern NSRect SendMessageRect(IntPtr receiver, IntPtr selector);

        // an NSPoint (two doubles) goes in floating-point registers on both arm64 and x86-64
        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend")]
        static extern void SendMessagePoint(IntPtr receiver, IntPtr selector, NSPoint point);

        [DllImport(ObjCLibrary, EntryPoint = "objc_msgSend_stret")]
        static extern NSRect SendMessageRectStret(IntPtr receiver, IntPtr selector);
    }
}
