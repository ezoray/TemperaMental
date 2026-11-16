using TemperaMental.Core;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.UI.Pages
{
    // A page's sections (Sound: Emitters, Effects, Tracks; Setup: Settings, Keys, Log): a segmented control at the
    // page's top right, remembered in prefs. Pressing the page's tab or key again steps to the next section.
    public class SheetSectionsUIManager : MonoBehaviour
    {
        [Tooltip("The page whose tab or key steps the sections")]
        [SerializeField] AppPage page;

        [Tooltip("The segmented control's name in Main.uxml")]
        [SerializeField] string segName;

        [Tooltip("The sections' element names, in order")]
        [SerializeField] string[] sectionNames = new string[0];

        [SerializeField] string prefsKey;

        [SerializeField] UnityEvent<int> onSectionChanged = new UnityEvent<int>();

        int section;

        private void Awake()
        {
            section = Mathf.Clamp(string.IsNullOrEmpty(prefsKey) ? 0 : PlayerPrefs.GetInt(prefsKey, 0), 0, Mathf.Max(0, sectionNames.Length - 1));
        }

        private void Start()
        {
            UiRoot.BindSeg(segName, OnClickSection);
            Apply();
            onSectionChanged?.Invoke(section);
        }

        public int Section => section;

        public void OnClickSection(int value)
        {
            if (value < 0 || value >= sectionNames.Length || value == section) return;

            section = value;
            Apply();

            if (!string.IsNullOrEmpty(prefsKey))
            {
                PlayerPrefs.SetInt(prefsKey, section);
                PlayerPrefs.Save();
            }

            onSectionChanged?.Invoke(section);
        }

        public void ActionOnPageReselected(AppPage reselected)
        {
            if (reselected != page || sectionNames.Length == 0) return;
            OnClickSection((section + 1) % sectionNames.Length);
        }

        private void Apply()
        {
            UiRoot.SetSeg(segName, section);
            for (int i = 0; i < sectionNames.Length; i++) UiRoot.SetClass(sectionNames[i], "sound-section--shown", i == section);
        }
    }
}
