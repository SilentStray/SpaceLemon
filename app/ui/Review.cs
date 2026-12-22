using System; using System.Collections.Generic; using System.Linq; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Controls.Primitives; using System.Windows.Input; using System.Windows.Media;
using static U;

/// Looking through the tiles of Create and Scene with the keyboard. A key presses the button of the chosen tile, so it does exactly what a click does
partial class Studio
{
    string reviewAt = "", reviewNext = "", reviewLarge = ""; WrapPanel reviewTiles; // the chosen tile, the one after it, and the one that fills the window
    static readonly string[] KeyGo = { "Finish", "Save to Characters", "Save card", "Save animation", "Show in library" }, KeyAgain = { "Regenerate", "Retry", "Try again", "Animate again" }, KeyAway = { "Discard", "Take off the page" }, KeyEdit = { "Edit", "Edit this picture", "Change the words" };
    const string ReviewTip = "Keys: arrows choose a picture, Space shows it large, F finishes or saves it, R draws it again, Delete discards it, E edits, T ticks.";
    List<Border> ReviewAll => reviewTiles?.Children.OfType<Border>().ToList() ?? new List<Border>();
    Border ReviewTile => reviewAt == "" ? null : ReviewAll.FirstOrDefault(x => x.Uid == reviewAt);
    /// Is there something to decide about it?
    bool Waits(string id) { var j = Jobs.FirstOrDefault(x => x.id == id); return j != null && (j.Draft || j.Done || j.status == "failed"); }
    static Button ReviewButton(Border tile, string[] names) => Under(tile).OfType<Button>().FirstOrDefault(b => b.IsEnabled && names.Contains(AutomationProperties.GetName(b)));
    static Button ReviewPicture(Border tile) => Under(tile).OfType<Button>().FirstOrDefault(b => b.Content is Image);
    static void Press(ButtonBase b) => b.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
    void MarkReview()
    {
        foreach (var x in ReviewAll) { bool on = x.Uid == reviewAt; if (x.Resources["edge"] == null) x.Resources["edge"] = x.BorderBrush; x.BorderBrush = on ? Brush("text") : (Brush)x.Resources["edge"]; x.BorderThickness = new Thickness(on ? 3 : 1); x.Padding = new Thickness(on ? 8 : 10); AutomationProperties.SetItemStatus(x, on ? "on" : ""); }
    }
    void ChooseReview(string id, bool show = true) { reviewAt = id; reviewNext = ""; MarkReview(); if (show) ReviewTile?.BringIntoView(); }
    /// After the tiles were drawn anew: when the chosen one is dealt with, the next one is chosen
    void KeepReview(WrapPanel tiles)
    {
        reviewTiles = tiles; if (reviewAt == "") return; string was = reviewAt;
        if (reviewNext != "" && !Waits(reviewAt)) { string next = reviewNext == "-" ? "" : reviewNext; reviewNext = ""; if (next != "") reviewAt = next; }
        if (ReviewTile == null) reviewAt = ""; MarkReview(); if (reviewAt == was) return;
        if (reviewAt != "") Dispatcher.BeginInvoke(new Action(() => ReviewTile?.BringIntoView()), System.Windows.Threading.DispatcherPriority.Loaded);
        if (whole.Visibility == Visibility.Visible && reviewLarge == was) { if (reviewAt == "" || !ShowReview()) CloseWhole(); }
    }
    bool ShowReview() { var b = ReviewTile is Border t ? ReviewPicture(t) : null; if (b == null) return false; Press(b); reviewLarge = reviewAt; wholeText.Text = NameOfTile() + " - arrows: next, F: finish or save, R: again, Delete: discard, Space: close"; return true; }
    string NameOfTile() => Jobs.FirstOrDefault(x => x.id == reviewAt)?.title ?? "";
    /// The next tile in this direction. large: only tiles with a picture to show
    void StepReview(Key key, bool large)
    {
        var all = ReviewAll; if (large) all = all.Where(x => ReviewPicture(x) != null).ToList(); if (all.Count == 0) return; int at = all.FindIndex(x => x.Uid == reviewAt), to;
        if (at < 0) to = Math.Max(0, all.FindIndex(x => Waits(x.Uid)));
        else if (key == Key.Left || key == Key.Right || large) to = at + (key == Key.Left || key == Key.Up ? -1 : 1);
        else { double top = all[0].TranslatePoint(new Point(), reviewTiles).Y; int cols = Math.Max(1, all.Count(x => Math.Abs(x.TranslatePoint(new Point(), reviewTiles).Y - top) < 2)); to = at + (key == Key.Up ? -cols : cols); if (to >= all.Count && at / cols < (all.Count - 1) / cols) to = all.Count - 1; }
        if (to >= 0 && to < all.Count) ChooseReview(all[to].Uid); if (large) ShowReview();
    }
    /// true = the key was for the tiles
    bool ReviewKey(KeyEventArgs e)
    {
        if (View != "create" && View != "scene" || Keyboard.Modifiers != ModifierKeys.None) return false; bool large = whole.Visibility == Visibility.Visible; if (large && (reviewLarge == "" || reviewLarge != reviewAt)) return false;
        var on = Keyboard.FocusedElement; if (!large && (on is TextBoxBase || on is ComboBox || on is ComboBoxItem || on is Slider || on is MenuItem || Mouse.Captured != null)) return false;
        bool arrow = e.Key == Key.Left || e.Key == Key.Right || e.Key == Key.Up || e.Key == Key.Down; if (arrow) { if (ReviewAll.Count == 0) return false; if (!large) Focus(); StepReview(e.Key, large); return true; }
        var tile = ReviewTile; if (tile == null) return false; if (e.IsRepeat) return e.Key != Key.Tab;
        if (e.Key == Key.Escape && !large) { ChooseReview(""); return true; } if (on == null) Focus();
        if (e.Key == Key.Space && !large) { if (on is ButtonBase) return false; ShowReview(); return true; } // a chosen button is pressed with Space, as everywhere
        if (e.Key == Key.T) { var tick = Under(tile).OfType<CheckBox>().FirstOrDefault(); if (tick == null) return true; tick.IsChecked = tick.IsChecked != true; Press(tick); return true; }
        var names = e.Key == Key.F ? KeyGo : e.Key == Key.R ? KeyAgain : e.Key == Key.Delete ? KeyAway : e.Key == Key.E ? KeyEdit : null; if (names == null) return false;
        if (Jobs.FirstOrDefault(x => x.id == reviewAt)?.Live == true) return true; // it is being made: nothing to decide yet
        var b = ReviewButton(tile, names); if (b == null) return true;
        if (e.Key == Key.E) { if (large) CloseWhole(); }
        else if (Waits(reviewAt)) { var all = ReviewAll.Select(x => x.Uid).ToList(); int i = all.IndexOf(reviewAt); reviewNext = all.Skip(i + 1).Concat(all.Take(i)).FirstOrDefault(Waits) ?? "-"; }
        if (large && e.Key == Key.F && AutomationProperties.GetName(b) == "Show in library") CloseWhole();
        Press(b); return true;
    }
}
