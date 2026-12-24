using TemperaMental.Recording;
using TemperaMental.UI.Toolkit;
using UnityEngine;
using UnityEngine.UIElements;

namespace TemperaMental.UI.Recording
{
    // The Record page's takes: every take as a row (the one showing is lit, and kept in sight); click one to show it, or
    // step with ◀ ▶ (keys − and =).
    public class TakeUIManager : MonoBehaviour
    {
        TakeManager takeManager;

        private void Start()
        {
            takeManager = UiRoot.Find<TakeManager>();
            var record = UiRoot.Find<RecordEventController>();

            UiRoot.Bind("TakesEarlier", () => record.OnClickTake(-1), "Takes/Earlier", tip: "Earlier take");
            UiRoot.Bind("TakesLater", () => record.OnClickTake(1), "Takes/Later", tip: "Later take");
        }

        public void ActionOnTakesChanged(int shown, int count, string description)
        {
            UiRoot.ForEach("TakeList", element =>
            {
                if (!(element is ScrollView list)) return;
                list.Clear();

                if (takeManager == null || count == 0)
                {
                    list.Add(new Label("No takes yet. Each recording from the Tempera becomes a take you can go back to.") { name = "NoTakes" });
                    list[0].AddToClassList("hint");
                    return;
                }

                if (takeManager.HasBefore) list.Add(TakeRow(0, shown));

                for (int number = takeManager.First; number <= takeManager.Last; number++)
                    list.Add(TakeRow(number, shown));

                KeepInSight(list, list.Q(className: "take--shown"));
            });
        }

        // the list has room for about two takes, so it scrolls to the one showing: once its row has been laid out, which for
        // one shown from another page is when this page opens
        private static void KeepInSight(ScrollView list, VisualElement row)
        {
            row?.RegisterCallback<GeometryChangedEvent>(_ => list.schedule.Execute(() =>
            {
                // unless the rows have been made again since
                if (list.Contains(row)) list.ScrollTo(row);
            }));
        }

        private VisualElement TakeRow(int number, int shown)
        {
            var row = new VisualElement { name = $"Take{number}" };
            row.AddToClassList("take");
            row.EnableInClassList("take--shown", number == shown);

            var numberLabel = new Label(number.ToString());
            numberLabel.AddToClassList("take-number");
            row.Add(numberLabel);

            var text = new Label(number == 0 ? "Before recording" : $"Take {number}");
            text.AddToClassList("take-text");
            var detail = new Label(takeManager.DescriptionOf(number) ?? "");
            detail.AddToClassList("take-detail");
            var texts = new VisualElement { style = { flexGrow = 1 } };
            texts.Add(text);
            texts.Add(detail);
            row.Add(texts);

            row.RegisterCallback<ClickEvent>(_ => takeManager.ShowTake(number));
            return row;
        }
    }
}
