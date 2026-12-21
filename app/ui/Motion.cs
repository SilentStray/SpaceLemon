// Small movements of the window itself: screens and messages that glide in, and the line under the open tab.
using System; using System.Collections.Generic; using System.Linq; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Media; using System.Windows.Media.Animation; using System.Windows.Threading;
using static U;

static class Glide
{
    /// Windows has a switch for this: Settings, Accessibility, Visual effects, Animation effects
    public static bool On => SystemParameters.ClientAreaAnimation;
    static DoubleAnimation To(double from, double to, int ms) => new DoubleAnimation(from, to, TimeSpan.FromMilliseconds(ms)) { EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut }, FillBehavior = FillBehavior.Stop };
    /// Appears while it moves to its place
    public static void In(FrameworkElement e, double dx = 0, double dy = 10, int ms = 200)
    {
        if (!On || e == null) return; var t = new TranslateTransform(); e.RenderTransform = t; var x = To(dx, 0, ms); x.Completed += (s, a) => { if (e.RenderTransform == t) e.RenderTransform = null; };
        t.BeginAnimation(TranslateTransform.XProperty, x); t.BeginAnimation(TranslateTransform.YProperty, To(dy, 0, ms)); e.BeginAnimation(UIElement.OpacityProperty, To(0, 1, ms));
    }
    public static void Fade(UIElement e, int ms = 170) { if (On && e != null) e.BeginAnimation(UIElement.OpacityProperty, To(0, 1, ms)); }
    /// Fades away, and then does the rest
    public static void Out(UIElement e, Action then, int ms = 130)
    {
        if (!On) { then(); return; } var a = To(1, 0, ms); a.Completed += (s, x) => then(); e.BeginAnimation(UIElement.OpacityProperty, a);
    }
    public static void Width(FrameworkElement e, double to, int ms = 450)
    {
        to = Math.Max(0, to); if (!On || double.IsNaN(e.Width)) { e.BeginAnimation(FrameworkElement.WidthProperty, null); e.Width = to; return; }
        double from = e.ActualWidth; e.Width = to; e.BeginAnimation(FrameworkElement.WidthProperty, To(from, to, ms));
    }
    public static void Place(FrameworkElement e, double left, double width, bool jump)
    {
        double from = e.Margin.Left, was = double.IsNaN(e.Width) ? 0 : e.Width; e.Margin = new Thickness(left, 0, 0, 0); e.Width = width; if (jump || !On) return;
        e.BeginAnimation(FrameworkElement.MarginProperty, new ThicknessAnimation(new Thickness(from, 0, 0, 0), e.Margin, TimeSpan.FromMilliseconds(220)) { EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut }, FillBehavior = FillBehavior.Stop });
        e.BeginAnimation(FrameworkElement.WidthProperty, To(was, width, 220));
    }
}

partial class Studio
{
    class Tab { public string key; public Button button; public StackPanel text; public Border badge; public TextBlock number; }
    readonly List<Tab> tabs = new List<Tab>(); readonly Grid navBox = new Grid { VerticalAlignment = VerticalAlignment.Center };
    readonly Border navLine = new Border { Height = 3, CornerRadius = new CornerRadius(1.5), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Bottom, Width = 0, IsHitTestVisible = false };
    void MakeNav()
    {
        navLine.Background = Brush("lemon"); navBox.Children.Add(nav); navBox.Children.Add(navLine);
        foreach (var (k, t, tip) in new[] { ("create", "Create", "Make characters, alone on a white page, and check what is ready"), ("scene", "Scene", "Draw your characters in a place, with a background"), ("edit", "Edit", "Redraw a part, crop, erase or paint"), ("library", "Characters", "Every character you saved"), ("wear", "Outfits", "Make outfits, and dress characters in them"), ("sheets", "Sheets", "Put characters on a page, to print or cut"), ("wall", "Wallpaper", "Characters with a background, in the size of a screen"), ("story", "Story", "Short anime films with your characters, up to 30 seconds"), ("rules", "Prompts", "The words of themes, ratings and characters, and how often they are used"), ("detailers", "Detailers", "What improves faces, eyes, hands and more"), ("advanced", "Advanced", "Another model, and LoRAs") })
        {
            if (k == "rules") nav.Children.Add(new Border { Width = 1, Background = Brush("line"), Margin = new Thickness(8, 8, 10, 10) }); // making on the left, settings on the right
            var text = Glyph.With(t); var number = new TextBlock { Foreground = Brush("dark"), FontSize = 11, FontWeight = FontWeights.SemiBold, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
            var badge = new Border { Background = Brush("lemon"), CornerRadius = new CornerRadius(8), MinWidth = 17, Height = 16, Padding = new Thickness(4, 0, 4, 1), Child = number, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, -7, -13, 0), Visibility = Visibility.Collapsed, IsHitTestVisible = false };
            var b = B(new Grid { Children = { text, badge } }, () => Go(k), "plain", tip); b.Padding = new Thickness(9, 7, 9, 10); b.Margin = new Thickness(0, 0, 5, 0); AutomationProperties.SetName(b, t); nav.Children.Add(b); tabs.Add(new Tab { key = k, button = b, text = text, badge = badge, number = number });
        }
        navBox.SizeChanged += (s, e) => Underline(true); SizeChanged += (s, e) => Narrow(); Narrow();
    }
    /// In a small window the tabs on the right are icons only; in the smallest one a few more
    void Narrow()
    {
        foreach (var t in tabs.Where(x => x.text.Children.Count > 1))
        {
            double from = t.key == "detailers" || t.key == "advanced" ? 1640 : t.key == "rules" || t.key == "wall" || t.key == "sheets" || t.key == "story" ? 1440 : 0; t.text.Children[1].Visibility = ActualWidth > 0 && ActualWidth < from ? Visibility.Collapsed : Visibility.Visible;
        }
    }
    string lined;
    void Underline(bool jump)
    {
        var t = tabs.FirstOrDefault(x => x.key == (View == "setup" ? "advanced" : View)); if (t == null || t.button.ActualWidth < 1) return; if (!jump && lined == t.key) return;
        var at = t.button.TranslatePoint(new Point(0, 0), navBox); Glide.Place(navLine, at.X + 9, t.button.ActualWidth - 18, jump || lined == null); lined = t.key;
    }
    void DrawNav()
    {
        if (tabs.Count == 0) MakeNav(); var wait = Jobs.Where(j => j.Done || j.Draft).ToList();
        foreach (var t in tabs)
        {
            bool on = t.key == View || t.key == "advanced" && View == "setup"; foreach (TextBlock x in t.text.Children) x.Foreground = Brush(on ? "lemon" : "text");
            int n = t.key == "scene" ? wait.Count(j => !OnSheet(j) && IsScene(j)) : t.key == "create" ? wait.Count(j => !OnSheet(j) && !IsScene(j) && j.kind != "wall" && j.kind != "wear") : t.key == "wear" ? wait.Count(j => j.kind == "wear") : t.key == "sheets" ? wait.Count(OnSheet) : t.key == "wall" ? wait.Count(j => j.kind == "wall") : 0; string text = n > 99 ? "99+" : n.ToString();
            bool news = n > 0 && t.number.Text != text; t.number.Text = text; t.badge.Visibility = n > 0 ? Visibility.Visible : Visibility.Collapsed; if (news) Glide.In(t.badge, 0, 6, 260);
        }
        Underline(false);
    }
}
