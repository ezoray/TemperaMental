using System;
using TemperaMental.Applications.Config;
using TemperaMental.Core;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.Serialization;

namespace TemperaMental.UI.Pages
{
    // The page tabs in the header (F1–F6), a switch whose chosen option is the page shown: each page shows its own row (RowX) and page (PageX) on the right; the grid,
    // readouts and transport stay. The page shown is remembered. Pressing the shown page's tab again raises
    // onPageReselected (Sound and Setup step to their next section).
    public class PageUIManager : MonoBehaviour
    {
        static readonly string[] Names = { "Compose", "Play", "Transform", "Record", "Sound", "Setup" };

        [FormerlySerializedAs("onModeChanged")]
        [SerializeField] UnityEvent<AppPage> onPageChanged = new UnityEvent<AppPage>();
        [SerializeField] UnityEvent<AppPage> onPageReselected = new UnityEvent<AppPage>();

        AppPage page;
        int pageCount;
        string prefsKey;

        private void Awake()
        {
            prefsKey = ConfigRegistry.UI.AppPagePrefsKey;
            pageCount = Enum.GetValues(typeof(AppPage)).Length;
            page = (AppPage)Mathf.Clamp(PlayerPrefs.GetInt(prefsKey, 0), 0, pageCount - 1);
        }

        private void Start()
        {
            for (int i = 0; i < Names.Length; i++)
            {
                int value = i;
                UiRoot.Bind("Tab" + Names[i], () => OnClickPage(value), "Page/" + Names[i], tip: $"{Names[i]} page");
            }

            Apply();
            onPageChanged?.Invoke(page);
        }

        public void OnClickPage(int value)
        {
            if (value < 0 || value >= pageCount) return;

            if ((AppPage)value == page)
            {
                onPageReselected?.Invoke(page);
                return;
            }

            page = (AppPage)value;
            Apply();

            PlayerPrefs.SetInt(prefsKey, value);
            PlayerPrefs.Save();

            onPageChanged?.Invoke(page);
        }

        public AppPage Page => page;

        private void Apply()
        {
            for (int i = 0; i < Names.Length; i++)
            {
                bool isShown = i == (int)page;
                UiRoot.SetClass("Tab" + Names[i], "seg-opt--on", isShown);
                UiRoot.SetClass("Page" + Names[i], "page--shown", isShown);
                UiRoot.SetClass("Row" + Names[i], "row--shown", isShown);
            }

            // the row under the readouts holds actions: only Compose (files) and Sound (Send all, Unset all) have any.
            // The other pages keep their settings in their sections, so the page takes the row's room
            UiRoot.SetClass("RowPanel", "row-panel--hidden", page != AppPage.Compose && page != AppPage.Sound);

            // one lead action a page: Play, except on Record, where Record leads
            UiRoot.SetClass("PlayPause", "btn--lead", page != AppPage.Record);
            UiRoot.SetClass("RecordTransport", "btn--lead", page == AppPage.Record);
        }
    }
}
