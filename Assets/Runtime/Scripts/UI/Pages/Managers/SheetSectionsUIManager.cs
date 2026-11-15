using TemperaMental.Core;
using TemperaMental.UI.Core;
using UnityEngine;
using UnityEngine.Events;

namespace TemperaMental.UI.Pages
{
    // The small tabs at the top of a page's sheet (Sound: Emitters, Effects, Tracks; Setup: Settings, Keys, Log): shows
    // one section, lights its tab and remembers it. Pressing the page's own tab or key again steps to the next section.
    public class SheetSectionsUIManager : MonoBehaviour
    {
        [Tooltip("The page whose tab or key steps the sections")]
        [SerializeField] AppPage page;

        [SerializeField] LightableButton[] tabs = new LightableButton[0];
        [SerializeField] GameObject[] sections = new GameObject[0];

        [SerializeField] string prefsKey;

        [SerializeField] UnityEvent<int> onSectionChanged = new UnityEvent<int>();

        int section;

        private void Awake()
        {
            section = Mathf.Clamp(string.IsNullOrEmpty(prefsKey) ? 0 : PlayerPrefs.GetInt(prefsKey, 0), 0, Mathf.Max(0, sections.Length - 1));
            ApplySections();
        }

        // LightableButton picks its colours in Awake
        private void Start()
        {
            ApplyTabs();
            onSectionChanged?.Invoke(section);
        }

        public int Section => section;

        public void OnClickSection(int value)
        {
            if (value < 0 || value >= sections.Length || value == section) return;

            section = value;

            ApplySections();
            ApplyTabs();

            if (!string.IsNullOrEmpty(prefsKey))
            {
                PlayerPrefs.SetInt(prefsKey, section);
                PlayerPrefs.Save();
            }

            onSectionChanged?.Invoke(section);
        }

        public void ActionOnPageReselected(AppPage reselected)
        {
            if (reselected != page || sections.Length == 0) return;

            OnClickSection((section + 1) % sections.Length);
        }

        private void ApplySections()
        {
            for (int i = 0; i < sections.Length; i++)
            {
                if (sections[i] != null) sections[i].SetActive(i == section);
            }
        }

        private void ApplyTabs()
        {
            for (int i = 0; i < tabs.Length; i++)
            {
                if (tabs[i] != null) tabs[i].SetLit(i == section);
            }
        }
    }
}
