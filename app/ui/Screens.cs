// The Create, Library and Sheets screens.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Printing; using System.Threading.Tasks;
using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Documents; using System.Windows.Input; using System.Windows.Markup; using System.Windows.Media; using System.Windows.Media.Imaging; using System.Windows.Shapes;
using static U;

partial class Studio
{
    // ------------------------------------------------------------ choosing from the library
    string fTheme = "", fRating = "", fName = "", fText = "", fShow = "", fTags = ""; HashSet<string> tagged; int tagTurn; bool fPeople = true; string fGroup = ""; public string open; readonly List<string> picked = new List<string>(); int anchor = -1; string plain(string name) => new string(name.Where(char.IsLetterOrDigit).ToArray()).ToLowerInvariant();
    Dictionary<string, LibItem> faces; List<LibItem> facesOf;
    /// The address of a character's headshot, or "" when there is no picture of them yet
    public string Face(string name)
    {
        if (faces == null || facesOf != Lib) { faces = new Dictionary<string, LibItem>(); facesOf = Lib; foreach (var x in Lib) if (x.head) faces[plain(x.name)] = x; }
        return faces.TryGetValue(plain(name), out var f) ? FaceOf(f) : "";
    }
    static string FaceOf(LibItem x) => $"/img/head?f={Api.Enc(x.f)}&t={x.t}";
    /// Filters and a grid of pictures. rating: only this one, for a sheet; null = the person chooses. library: also a list of characters, and selecting several
    public DockPanel Chooser(string rating, double least, double row, Action<string> click, Func<string> on, out Action refill, bool library = false)
    {
        var rates_ = AllRatings; var count = Soft(""); ContentControl themes = new ContentControl { Focusable = false }, names = new ContentControl { Focusable = false }, sort = new ContentControl { Focusable = false }, many = new ContentControl { Focusable = false }; List<LibItem> list = null; VGrid grid = null; Dictionary<string, int> sums = null; Dictionary<string, LibItem> moving = null; Action<bool> refresh = null; Action<string> only = null; ComboBox group = null; bool people() => library && fPeople && fName == "" && tagged == null;
        void mark(int i, bool range)
        {
            var f = list[i].f; if (range && anchor >= 0 && anchor < list.Count) { for (int k = Math.Min(i, anchor); k <= Math.Max(i, anchor); k++) if (!picked.Contains(list[k].f)) picked.Add(list[k].f); } else if (!picked.Remove(f)) picked.Add(f);
            anchor = i; refresh(false);
        }
        grid = new VGrid(least, row, i =>
        {
            var x = list[i]; bool who = people(), has = library && picked.Contains(x.f); var text = T(who && sums[one(x)] > 1 ? $"{x.name} ({sums[one(x)]})" : x.name, "text", 12); text.TextWrapping = TextWrapping.NoWrap; text.TextTrimming = TextTrimming.CharacterEllipsis; text.TextAlignment = TextAlignment.Center; text.Margin = new Thickness(0, 4, 0, 0); DockPanel.SetDock(text, Dock.Bottom); var pic = Pics.Show(who ? FaceOf(x) : Thumb(x.f));
            var g = new Grid { Children = { new DockPanel { Children = { text, pic } } } }; CheckBox tick = null;
            if (library) { tick = Tick("", has, v => mark(i, false), "Select. You can also use Ctrl+click, and Shift+click for a row of them"); tick.HorizontalAlignment = HorizontalAlignment.Left; tick.VerticalAlignment = VerticalAlignment.Top; AutomationProperties.SetName(tick, "Select " + x.name); tick.Click += (o, e) => e.Handled = true; g.Children.Add(tick); }
            Button star = null;
            if (library)
            {
                bool loved = who ? x.favp : x.fav; star = B(loved ? "Remove from favourites" : "Add to favourites", () => Love(who ? null : new List<string> { x.f }, who ? x.name : null, !loved), "plain", who ? "The whole character. Choose Favourites in the list above to see only those" : "Only this picture. Choose Favourites in the list above to see only those");
                star.Width = 28; star.Height = 26; star.HorizontalAlignment = HorizontalAlignment.Right; star.VerticalAlignment = VerticalAlignment.Top; star.Click += (o, e) => e.Handled = true; if (loved) star.Foreground = ((TextBlock)star.Content).Foreground = Brush("lemon"); else star.Opacity = .45; g.Children.Add(star);
            }
            var b = B(g, () => { if (library && (Keyboard.Modifiers & (ModifierKeys.Control | ModifierKeys.Shift)) != 0) mark(i, (Keyboard.Modifiers & ModifierKeys.Shift) != 0); else click(x.f); }, "card", library ? x.name + ". Double-click to see only this character" : $"{x.name}, {x.theme}, {Rated(x.rating)}"); AutomationProperties.SetName(b, x.name);
            LibItem m = who ? moving.TryGetValue(one(x), out var mv) ? mv : null : x; if (m?.anim > 0) g.Children.Add(Film.Mark()); if (FilmOf(m) is string film) Film.Hover(b, pic, film + (who ? "&h=head" : "&h=200"));
            if (has || (who ? on?.Invoke() is string o && Item(o)?.name == x.name : on?.Invoke() == x.f)) b.BorderBrush = Brush("lemon"); if (has) b.Background = Brush("line");
            if (library) b.PreviewMouseLeftButtonDown += (s, e) => { if (e.ClickCount != 2 || tick.IsMouseOver || star.IsMouseOver) return; e.Handled = true; only(x.name); };
            Drag(b, () => "f:" + x.f); return b;
        });
        double since() // pictures and animations from this moment on count as recent
        {
            if (!library || !fShow.StartsWith("new")) return 0; if (fShow == "new") return Lib.Count == 0 ? 0 : Lib.Select(x => x.When).OrderByDescending(x => x).Take(100).Last();
            return (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds - 86400 * int.Parse(fShow.Substring(3));
        }
        IEnumerable<LibItem> scope() { double from = since(); var mine_ = library && fShow.StartsWith("col:") ? new HashSet<string>(Collections.FirstOrDefault(x => "col:" + x.name == fShow)?.files ?? new List<string>()) : null; return Lib.Where(x => (tagged == null || tagged.Contains(x.f)) && (!library || fShow != "fav" || x.fav || x.favp) && (mine_ == null || mine_.Contains(x.f)) && x.When >= from && (fTheme == "" || x.theme == fTheme) && ((rating ?? fRating) == "" || x.rating == (rating ?? fRating))); }
        // the headings between the pictures: the group of a picture, and what the groups are sorted by
        (string name, string order) heading(LibItem x)
        {
            if (!library || fGroup == "") return ("", ""); if (fGroup == "theme") return (x.theme, x.theme); if (fGroup == "name") return (x.name, x.name); if (fGroup == "rating") return (Rated(x.rating), rates_.IndexOf(x.rating).ToString("000"));
            var day = new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddSeconds(x.When).ToLocalTime().Date; int ago = (DateTime.Today - day).Days;
            return ago <= 0 ? ("Today", "0") : ago == 1 ? ("Yesterday", "1") : ago < 7 ? ("Earlier in the last 7 days", "2") : (day.ToString("MMMM yyyy", System.Globalization.CultureInfo.InvariantCulture), "3" + (999999 - day.Year * 100 - day.Month));
        }
        string one(LibItem x) => heading(x).name + "|" + x.name; // a character is once in every group that has pictures of them
        void fill(bool top)
        {
            rates_ = AllRatings;
            list = scope().Where(x => (fName == "" || x.name == fName) && (x.name + " " + x.f).IndexOf(fText.Trim(), StringComparison.OrdinalIgnoreCase) >= 0).ToList();
            if (people()) { sums = list.GroupBy(one).ToDictionary(g => g.Key, g => g.Count()); moving = list.Where(x => x.anim > 0).GroupBy(one).ToDictionary(g => g.Key, g => g.FirstOrDefault(x => x.head) ?? g.OrderByDescending(x => x.anim).First()); list = list.GroupBy(one).OrderBy(g => g.First().name, StringComparer.CurrentCultureIgnoreCase).Select(g => g.FirstOrDefault(x => x.head) ?? g.OrderByDescending(x => x.t).First()).ToList(); }
            if (library && fShow.StartsWith("new")) { var last = scope().GroupBy(x => x.name).ToDictionary(g => g.Key, g => g.Max(x => x.When)); list = (people() ? list.OrderByDescending(x => last[x.name]) : list.OrderByDescending(x => x.When)).ToList(); } // newest first
            List<(string, int)> groups = null; if (library && fGroup != "" && list.Count > 0) { var by = list.GroupBy(heading).OrderBy(g => g.Key.order, StringComparer.CurrentCultureIgnoreCase).ToList(); groups = by.Select(g => (g.Key.name == "" ? "Without one" : g.Key.name, g.Count())).ToList(); list = by.SelectMany(g => g).ToList(); }
            count.Text = list.Count == 0 && library && fShow == "fav" && Lib.All(x => !x.fav && !x.favp) ? "No favourites" : people() ? Many(list.Select(x => x.name).Distinct().Count(), "character") : Many(list.Count, "picture"); if (top) anchor = -1; picked.RemoveAll(f => Item(f) == null); grid.Set(list.Count, top, groups); if (!library) return;
            sort.Content = fName != "" ? B("All characters", () => { fName = ""; lists(true); }, "", "Back to the whole list") : B(fPeople ? "Show all pictures" : "Show one per character", () => { fPeople = !fPeople; if (fPeople && fGroup == "name") group.SelectedIndex = 0; fill(true); }, "", "Switches between one headshot for each character and all their pictures"); if (tagged != null && fName == "") ((Button)sort.Content).IsEnabled = false;
            many.Content = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Padding = new Thickness(12, 8, 12, 8), Margin = new Thickness(0, 8, 8, 0), Child = Bar(Fit(T($"{picked.Count} selected", "text", 14, true), "0000 selected"), B("Put on a character sheet", () => SheetFrom(picked.ToList()), "main"), B("Export", () => ExportCharacters(picked.ToList()), "", "Put the selected pictures in a folder or zip file"), B("Regenerate selected", () => RegenerateThem(picked.ToList())), B("Animate", () => AnimateThem(picked.ToList()), "", "Brings the selected characters to life, up to 20 in one go"), B("Make wallpapers", () => WallFrom(picked.ToList())), B("Put together in one picture", () => TogetherFrom(picked.ToList()), "", null, picked.Count >= 2 && picked.Count <= 12), B("Compare", () => CompareDialog(picked.ToList()), "", "Two to four pictures side by side: keep the best, and remove the rest", picked.Count > 1 && picked.Count < 5), B("Add to favourites", () => Love(picked.ToList(), null, true), "", "Marks the selected pictures with a star"), CollectPick(() => picked.ToList()), !fShow.StartsWith("col:") ? null : B("Take out of the collection", async () => { await Api.Do("/api/collections", new { name = fShow.Substring(4), files = picked, on = false }); picked.Clear(); await LoadCollections(); fill(false); }, "", "The pictures stay in Characters"), Pick(new[] { ("", "Change rating to...") }.Concat(Same(Ratings)), "", v => { if (v != "") Run(() => Rate(picked.ToList(), v)); }, "Change rating"), B("Select all shown", () => { foreach (var x in list) if (!picked.Contains(x.f)) picked.Add(x.f); fill(false); }), B("Delete selected", () => DeleteDialog(picked.ToList(), people())), B("Clear selection", () => { picked.Clear(); fill(false); }, "plain")) };
            idle();
        }
        void idle() // the buttons stay in their place, but do nothing until something is selected
        {
            if (picked.Count == 0) foreach (UIElement e in ((Panel)((Border)many.Content).Child).Children) if (!(e is TextBlock) && AutomationProperties.GetName(e) != "Select all shown") e.IsEnabled = false;
        }
        void lists(bool top)
        {
            var people = scope().GroupBy(x => x.name).OrderBy(g => g.Key, StringComparer.CurrentCultureIgnoreCase).ToList(); if (fName != "" && people.All(g => g.Key != fName)) fName = "";
            names.Content = Pick(new[] { ("", $"All characters ({people.Count})") }.Concat(people.Select(g => (g.Key, $"{g.Key} ({g.Count()})"))), fName, v => { fName = v; fill(true); }, "Character", v => v == "" ? null : Face(v));
            fill(top);
        }
        void all(bool top)
        {
            themes.Content = Pick(new[] { ("", "All themes") }.Concat(Same(Lib.Select(x => x.theme).Distinct().OrderBy(x => x, StringComparer.Ordinal))), fTheme, v => { fTheme = v; lists(true); }, "Theme"); lists(top);
        }
        // the pictures with the tags that were typed; null = no tags. The server looks in the prompts
        async Task look(bool top)
        {
            int me = ++tagTurn; if (fTags.Trim(' ', ',', '-') == "") tagged = null; else { var got = new HashSet<string>(await Api.Get<List<string>>("/api/library/find?tags=" + Api.Enc(fTags))); if (me != tagTurn) return; tagged = got; }
            all(top);
        }
        TextBox byTag = new TextBox { Name = "Minus", Text = fTags, Tag = "Tags: red hair, glasses", Width = 210, ToolTip = "Finds pictures by the booru tags they were made with, separated by commas: all of them have to fit. Put a minus in front to leave pictures out, such as: red hair, -glasses" };
        AutomationProperties.SetName(byTag, "Search tags"); TagHelp.Attach(byTag, "/api/library/tags");
        byTag.TextChanged += async (s, e) => { fTags = byTag.Text; int me = ++tagTurn; await Task.Delay(250); if (me == tagTurn) Run(() => look(true)); };
        var find = Box(fText, v => { fText = v; fill(true); }, "Search names"); AutomationProperties.SetName(find, "Search names");
        count.Width = 110; sort.Width = 40; foreach (var x in new[] { themes, names, sort }) x.HorizontalContentAlignment = HorizontalAlignment.Stretch;
        var rates = rating != null ? null : Pick(new[] { ("", "All ratings") }.Concat(Same(AllRatings)), fRating, v => { fRating = v; lists(true); }, "Rating"); ComboBox shows = null;
        var clear = B("Clear filters", () => { fTheme = fRating = fName = fShow = ""; find.Text = ""; byTag.Text = ""; tagTurn++; tagged = null; if (shows != null) shows.SelectedIndex = 0; if (rates != null) rates.SelectedIndex = 0; all(true); }, library ? "" : "plain", "Show everything again"); FrameworkElement bar;
        if (library)
        {
            shows = Pick(new[] { ("", "Everything"), ("fav", "Favourites"), ("new", "Recent: newest 100"), ("new1", "Recent: last 24 hours"), ("new7", "Recent: last 7 days"), ("new30", "Recent: last 30 days") }.Concat(Collections.Select(x => ("col:" + x.name, x.name + " (collection)"))), fShow, v => { fShow = v; lists(true); }, "Show"); shows.ToolTip = "Favourites, what was made or animated lately, or one of your collections";
            var play = IconTick("Play animations", "On: an animation plays while the mouse is over its thumbnail. Off: only the pictures are shown", v => Run(async () => { Play = v; await Api.Do("/api/option", new { key = "play", value = v }); Render(); })); play.IsChecked = Play;
            group = Pick(new[] { ("", "No groups"), ("theme", "Group by theme"), ("rating", "Group by rating"), ("name", "Group by character"), ("date", "Group by date") }, fGroup, v => { fGroup = v; if (v == "name") fPeople = false; fill(true); }, "Group by"); group.Width = 180; group.ToolTip = "Puts headings between the pictures"; // by character needs all their pictures
            count.TextAlignment = TextAlignment.Right; libTools = Side(count, group, sort, play, B("Collections", CollectionsDialog, "", "Your own groups of pictures"), B("Removed pictures", RemovedDialog, "", "Look at what you removed or replaced, and bring it back"));
            // the filters share the whole width, so they line up with the pictures below
            var g = new Grid(); byTag.Width = double.NaN; int at = 0; foreach (var (e, w) in new (FrameworkElement, double)[] { (shows, 1.1), (themes, 1), (rates, .9), (names, 1.35), (find, 1), (byTag, 1.3), (clear, 0) }) { g.ColumnDefinitions.Add(new ColumnDefinition { Width = w == 0 ? GridLength.Auto : new GridLength(w, GridUnitType.Star) }); e.Margin = new Thickness(at == 0 ? 0 : 8, 0, 0, 0); e.VerticalAlignment = VerticalAlignment.Stretch; Grid.SetColumn(e, at++); g.Children.Add(e); } g.Height = 33; bar = g; g.Margin = new Thickness(0, 0, 18, 12);
        }
        else { themes.Width = 150; names.Width = 230; find.Width = 150; if (rates != null) rates.Width = 130; bar = Bar(themes, rates, names, find, byTag, clear, count); bar.Margin = new Thickness(0, 0, 0, 6); }
        refresh = fill; only = v => { fName = v; lists(true); }; DockPanel.SetDock(bar, Dock.Top); DockPanel.SetDock(many, Dock.Bottom); refill = () => { if (tagged == null) all(false); else Run(() => look(false)); }; all(true); if (fTags != "") Run(() => look(true));
        return new DockPanel { Children = { bar, many, grid } };
    }
    /// A star for pictures, or for a whole character
    async Task Love(List<string> files, string person, bool on)
    {
        await Api.Do("/api/favourite", new { files, person, on }); foreach (var x in Lib) if (person != null && x.name == person) x.favp = on; else if (files?.Contains(x.f) == true) x.fav = on;
        if (View == "library") Render();
    }
    /// Asks before something goes that is not in the library yet. Nothing is lost with one that failed
    bool SureDrop(Job j)
    {
        if (j.status == "failed") return true; if (j.kind == "anim") return Dialog.Sure($"Discard this animation of {j.title}? This can't be undone. The picture stays.", "Discard", true);
        if (j.kind == "wear") return Dialog.Sure($"Discard this drawing of {j.title}? It is not saved, so this can't be undone.", "Discard", true);
        if (j.kind == "card") return Dialog.Sure($"Discard this character card of {j.title}? It is not saved, so this can't be undone. The character stays.", "Discard", true);
        if (j.kind == "wall") return Dialog.Sure($"Discard this wallpaper of {j.title}? It is not saved, so this can't be undone.", "Discard", true);
        int films = Jobs.Count(x => x.old == "job:" + j.id);
        return Dialog.Sure($"Discard this {(j.Draft ? "draft" : "picture")} of {j.title}? It is not in Characters, so this can't be undone." + (films > 0 ? " Its animation goes too." : ""), "Discard", true);
    }
    /// Lets something be dragged to a place on the sheet
    static void Drag(UIElement e, Func<string> what)
    {
        Point? from = null;
        e.PreviewMouseLeftButtonDown += (s, a) => from = a.GetPosition(null);
        e.PreviewMouseMove += (s, a) =>
        {
            if (from is Point p && a.LeftButton == MouseButtonState.Pressed && (a.GetPosition(null) - p).Length > 7) { from = null; e.ReleaseMouseCapture(); DragDrop.DoDragDrop(e, what(), DragDropEffects.Move); a.Handled = true; }
        };
        e.PreviewMouseLeftButtonUp += (s, a) => from = null;
    }

    // ------------------------------------------------------------ library
    FrameworkElement libCentre, libTools; Action libFill; string shownOpen;
    /// Side by side with equal gaps, on one line
    static StackPanel Side(params FrameworkElement[] kids) { var p = new StackPanel { Orientation = Orientation.Horizontal }; foreach (var e in kids) { if (p.Children.Count > 0) e.Margin = new Thickness(8, 0, 0, 0); e.VerticalAlignment = VerticalAlignment.Center; p.Children.Add(e); } return p; } string ratingsSeen;
    /// Opens Characters on this picture, without filters that could hide it
    Task ShowInLibrary(string f) { fTheme = fRating = fText = fShow = fTags = ""; fName = NameOf(f); tagged = null; tagTurn++; libCentre = null; open = f; Go("library"); return Task.CompletedTask; }
    async Task<Action> LibraryView()
    {
        string f = open != null && Item(open) != null ? open : null; var panel = f != null ? await StickerPanel(f, null) : null;
        return () =>
        {
            if (libCentre == null || ratingsSeen != string.Join("|", AllRatings)) { ratingsSeen = string.Join("|", AllRatings); var which = Pick(Libs.items.Select(x => (x.id, x.name)), Libs.open, v => Run(() => OpenLibrary(v)), "Library"); which.Width = 230; var c = Chooser(null, 128, 172, x => { open = x; pick = null; Render(); }, () => open, out libFill, true); c.Margin = new Thickness(18, 14, 6, 10); var top = Join(Side(which, B("New library", NewLibrary, "", "Makes a library with its own pictures, sheets and characters, and opens it"), B("Manage libraries", LibraryDialog, "", "Open, rename, choose the characters, or add a library from another folder")), libTools); top.Margin = new Thickness(0, 0, 18, 10); DockPanel.SetDock(top, Dock.Top); c.Children.Insert(0, top); libCentre = c; } else libFill();
            StackPanel side = panel?.Invoke() ?? Col(H2(LibName), T("Everything you saved in this library is here."), Soft("Click a character to see it, edit it or create a new version."), Soft("Double-click a character to see all its pictures."), Soft("Tick pictures to put them on a character sheet, export them or change their rating."), Bar(HelpButton("library")));
            if (f != null) side.Children.Add(Bar(B("Delete picture", () => DeleteDialog(new List<string> { f }), "plain"), B("Delete character", () => DeleteDialog(new List<string>(), false, NameOf(f)), "plain")));
            Put(null, 0, libCentre, Keep(side, "library:" + f), 390); if (shownOpen != f && !arrive) Glide.In(right, 14, 0, 180); shownOpen = f;
        };
    }

    // ------------------------------------------------------------ create
    Pose mPose; string mTheme, mLast = "", mOutfit = "auto", mGot = "", mLook = "", mLookOther = "", mRating = "sfw", mLabel = "", mName = "", mEach = "1"; readonly HashSet<string> mMany = new HashSet<string>(); readonly ContentControl jobsBox = new ContentControl { Focusable = false };
    bool mMan; string aSex = ""; // the new character is a man; who the list of characters shows
    static bool IsMan(string prompt) => System.Text.RegularExpressions.Regex.IsMatch(prompt ?? "", @"\b(adult[ _]man|male[ _]focus)\b", System.Text.RegularExpressions.RegexOptions.IgnoreCase);
    static bool made(MixInfo c) => (c.outfit ?? "").StartsWith("auto:");
    /// Create and Scene share one form. What was chosen in the other one waits here
    class Aside { public string label = "", last = "", ver, theme, rating = "sfw", outfit = "auto", got = "", wear = "", shape = "", style = ""; public Duo duo; public Job gen; public (string, string)? place; public RefPick reference; public Dictionary<string, List<string>> mine = new Dictionary<string, List<string>>(); }
    string mTab = "create"; Aside away;
    void Into(string tab)
    {
        if (mTab == tab) return; var now = new Aside { label = mLabel, last = mLast, ver = mVer, theme = mTheme, rating = mRating, outfit = mOutfit, got = mGot, wear = gWear, shape = Shape, style = mStyle, duo = mDuo, gen = mGen, place = mPlace, reference = gRef, mine = mMine.ToDictionary(x => x.Key, x => x.Value) };
        var x_ = away ?? new Aside { label = mLabel.StartsWith("p:") ? mLabel : "", last = mLast.StartsWith("p:") ? mLast : "", theme = mTheme, rating = mRating }; away = now; mTab = tab;
        mLabel = x_.label; mLast = x_.last; mVer = x_.ver; mTheme = x_.theme; mRating = x_.rating; mOutfit = x_.outfit; mGot = x_.got; gWear = x_.wear; Shape = x_.shape; mStyle = x_.style; mDuo = x_.duo; mGen = x_.gen; mPlace = x_.place; gRef = x_.reference; mMine.Clear(); foreach (var m in x_.mine) mMine[m.Key] = m.Value; mStart++;
    }
    int mStart;
    string mVer; // the library picture that a new version is made of
    Job mGen; // the tile under Image Generation whose settings are in the form
    /// A click on a tile: everything it was made with goes into the form on the left
    async Task UseSettings(Job j)
    {
        if (j.kind != null && j.kind != "" || string.IsNullOrEmpty(j.prompt) || mGen?.id == j.id) return; Into(IsScene(j) ? "scene" : "create"); // what was chosen since then stays
        if (Themes.ContainsKey(j.theme)) mTheme = j.theme; if (Ratings.Contains(j.rating)) mRating = j.rating; var who = People.FirstOrDefault(x => plain(x.name) == plain(j.title)); mVer = null; mPlace = placed.TryGetValue(j.id, out var at) ? at : ((string, string)?)null; mGen = j; gWear = garments.Any(x => x.id == j.garment) ? j.garment : ""; gRef = j.@ref; Shape = j.shape ?? ""; mStyle = j.style ?? ""; mDuo = j.duo; UseScene(j.scene, mTheme, j.light, j.shot); mGot = ""; mLook = mLookOther = ""; mMine.Clear(); mOutfit = "picture"; scrolls.Remove("create:one"); scrolls.Remove("create:new"); if (!string.IsNullOrEmpty(j.clothing)) mMine["clothes"] = Words(j.clothing).ToList();
        if (who != null) mLabel = mLast = "p:" + who.name;
        else { mLabel = "new"; mName = j.title; mMan = IsMan(j.prompt); mLook = !string.IsNullOrWhiteSpace(j.look) ? j.look : string.Join(", ", (await CutUp(j.prompt, j.theme, j.rating, gWear)).look); }
        if (j.group != null) GroupOn(j.group);
        Render();
    }
    /// From the library to the Create tab, with everything about this picture filled in
    (string sheet, string f)? mPlace; readonly Dictionary<string, (string sheet, string f)> placed = new Dictionary<string, (string, string)>(); // Create was opened from a place on a sheet; placed: the pictures made for it
    Sheet ForSheet() { var s = mPlace == null ? null : Sheets.FirstOrDefault(x => x.id == mPlace.Value.sheet); return s != null && s.slots.Any(x => x?.sticker == mPlace.Value.f) && (string.IsNullOrEmpty(s.rating) || s.rating == mRating) ? s : null; }
    async Task NewVersion(string f, Sheet sheet = null)
    {
        var it = Item(f); if (it == null) return; await LoadFolders(); var p = await PromptOf(f); var who = People.FirstOrDefault(x => plain(x.name) == plain(it.name)); string tab = string.IsNullOrEmpty(p.scene) || who == null ? "create" : "scene";
        Into(tab); mPlace = sheet == null ? ((string, string)?)null : (sheet.id, f); Shape = p.shape ?? ""; mStyle = p.style ?? ""; mDuo = p.duo == null ? null : new Duo { f = p.duo.f, name = p.duo.name, act = p.duo.act }; UseScene(p.scene, it.theme, p.light, p.shot);
        mGen = null; gWear = ""; mMine.Clear(); mOutfit = "picture"; mVer = f; mTheme = it.theme; if (Ratings.Contains(it.rating)) mRating = it.rating; mGot = ""; mLook = mLookOther = ""; scrolls.Remove("create:one"); scrolls.Remove("create:new");
        if (who != null) { mLabel = mLast = "p:" + who.name; forms.Remove($"{(Scenic ? "scene" : "make")}:{mTheme}:{mRating}:{mLabel}:picture:{f}"); }
        else { mLabel = "new"; mName = it.name; mMan = IsMan(p.prompt); mLook = string.Join(", ", (await CutUp(p.prompt, mTheme, mRating)).look); forms.Remove($"make:{mTheme}:{mRating}:new{(mMan ? ":man" : "")}:picture:{f}"); }
        if (p.group != null) { Into("scene"); GroupOn(p.group); tab = "scene"; }
        Go(tab);
    }
    async Task<Action> CreateView()
    {
        Into(View == "scene" ? "scene" : "create"); bool scenic = Scenic; if (scenic && (mLabel == "new" || mLabel == "fresh")) mLabel = mLast.StartsWith("p:") ? mLast : ""; if (scenic && !mLast.StartsWith("p:")) mLast = "";
        await LoadFolders(); await LoadGarments(); await LoadStyles(); if (!Ratings.Contains(mRating)) mRating = Ratings.FirstOrDefault() ?? "sfw";
        if (mTheme == null || !Themes.ContainsKey(mTheme)) mTheme = Themes.Keys.FirstOrDefault() ?? "";
        if (People.Count == 0 && mLabel == "" && !scenic) mLabel = "new";
        string who = mLabel.StartsWith("p:") ? mLabel.Substring(2) : ""; if (who != "" && !People.Any(p => p.name == who)) { who = ""; mLabel = ""; }
        // an outfit that was picked at random stays until the choice changes
        if (mVer != null && (Item(mVer) == null || mLabel != "new" && plain(NameOf(mVer)) != plain(who))) mVer = null; if (mGen != null && mLabel != "new" && plain(mGen.title) != plain(who)) mGen = null; if (mVer == null && mGen == null && mOutfit == "picture") mOutfit = "auto";
        var ver = mGen != null ? new PromptInfo { prompt = mGen.prompt, common = mGen.common, negative_how = mGen.negative_how, negative_own = mGen.negative_own, seed = mGen.seed, pose = mGen.pose } : mVer == null ? null : await PromptOf(mVer);
        if (mOutfit != "picture") mOutfit = "auto"; string wish = mOutfit != "auto" ? "" : mGot != "" ? mGot : "auto"; var c = await Api.Get<MixInfo>($"/api/mix?name={Api.Enc(who)}&theme={Api.Enc(mTheme)}&rating={Api.Enc(mRating)}&outfit={Api.Enc(wish)}&garment={Api.Enc(gWear)}" + (mLabel == "new" ? $"&text={Api.Enc(string.IsNullOrWhiteSpace(mLook) ? mMan ? "adult man, male focus" : "adult woman" : mLook)}&called={Api.Enc(mName)}" : ""));
        if (mOutfit == "auto") mGot = c.outfit; string start = mLabel == "new" ? c.scene : c.prompt; // a new character: only the outfit and the pose. The look has its own box
        if (gWear != "" && mOutfit == "picture" && ver != null && mGen?.garment != gWear) ver = new PromptInfo { prompt = await Dressed(ver.prompt, mGen?.garment), common = ver.common, negative_how = ver.negative_how, negative_own = ver.negative_own, seed = ver.seed, pose = ver.pose };
        foreach (var t in new[] { start, mOutfit == "picture" ? ver?.prompt : null }) if (!string.IsNullOrEmpty(t)) await CutUp(t, mTheme, mRating, gWear);
        return () =>
        {
            if (Scenic != scenic) return; if (scenic && mLabel == "group") { GroupForm(); return; } bool fresh = mLabel == "new", batch = mLabel == "several" || mLabel == "fresh"; if (who == "" && !fresh && !batch) mLabel = "";
            // a character that was chosen stays when the theme or rating changes: that is how they are mixed
            string key = $"{(scenic ? "scene" : "make")}:{mTheme}:{mRating}:{mLabel}{(fresh && mMan ? ":man" : "")}:{(mOutfit == "picture" ? "picture:" + (mGen?.id ?? mVer) : c.outfit)}{Worn}";
            void moved() { mVer = null; mGen = null; mGot = ""; mOutfit = "auto"; Render(); }
            string home = People.FirstOrDefault(p => p.name == who)?.theme;
            // which kind of character: one that exists, a new one, or many in one go
            void kind(string v)
            {
                if (v == mLabel || v == "one" && !fresh && !batch) return; if (v == "fresh" && mThemes.Count <= 1 && mTheme != "") { mThemes.Clear(); mThemes.Add(mTheme); } if (!batch && mRatings.Count <= 1) { mRatings.Clear(); mRatings.Add(mRating); }
                mVer = null; mGen = null; mPlace = null; mGot = ""; mOutfit = "auto"; mMine.Clear(); mLabel = v == "one" ? mLast : v; Render();
            }
            void choose()
            {
                var n = AskCharacter(who); if (n == null || n == who) return; string now = People.First(p => p.name == n).theme;
                // the theme goes along with the character, unless the person had put the last one in another theme
                if ((who == "" || mTheme == home) && Themes.ContainsKey(now)) mTheme = now; mVer = null; mGen = null; mPlace = null; mGot = ""; mOutfit = "auto"; mMine.Clear(); mLabel = mLast = "p:" + n; Render();
            }
            ComboBox themes = null; themes = Pick(Themes.Keys.Select(x => (x, x)).Concat(new[] { ("+new", "New theme...") }), mTheme, v => { if (v == "+new") { themes.SelectedIndex = Themes.Keys.ToList().IndexOf(mTheme); Run(async () => { ruleList = await Api.Get<RuleList>("/api/rules"); rKind = "theme"; rName = mTheme; rKey = ""; Go("rules"); NewRules(null); }); } else if (v != mTheme) { mTheme = v; Run(async () => { if (!batch && !fresh) await Refit(mRating); moved(); }); } });
            var name = Box(mName, v => { mName = v; formHint?.Invoke(); }, "First and last name", 60);
            object form = batch ? Batch(mLabel == "fresh", kind) : mLabel == "" ? null : PromptForm(key, mOutfit == "picture" ? ver : new PromptInfo { prompt = start, common = c.common }, "Generate", null, "", mTheme, mRating,
                () => fresh ? string.Join(", ", new[] { mName, "sfw", mTheme }.Select(x => x.Replace(",", " "))) : c.label, fresh, who, who == "" ? null : Face(who), c);
            string called(Person p) => p.name + (string.IsNullOrEmpty(p.job) ? "" : ", " + p.job);
            var theme = Row(Field("Theme", themes, "The world the character is in. It decides the kind of clothes and poses. Its words are changed in the Prompts tab."), fresh ? null : Field("Rating", RatingPick(mRating, v => Run(async () => { if (v == mRating) return; mRating = v; StyleFits(v); if (!batch) await Refit(v); moved(); })), "How revealing the picture is. It decides which outfits and poses are used, and the folder the picture is saved in."));
            bool ask = who == "" && !fresh && !batch; // nothing else matters until there is a character
            var side = Col(10, scenic ? Col(4, Join(H2("Scene"), HelpButton("scene")), Soft("Your characters in a place, drawn together with a background.")) : Join(H2("Create"), B("Import prompts", ImportPrompts, "", "Adds prompt files for a rating that you downloaded: a zip file, a folder or text files"), B("Prompts folder", () => Api.Do("/api/open-prompts"), "", "Opens the text files with the characters, themes and ratings, if you want to edit them yourself. The app picks up your changes when you come back")),
                scenic ? Tabs(batch ? "several" : "one", kind, ("one", "One character", "One of your characters in a scene"), ("several", "Multi", "Many scenes in one go"), ("group", "Group", "Two to twelve of your characters together in one picture")) : Tabs(batch ? "several" : fresh ? "new" : "one", kind, ("one", "Existing", "A character you already have, in a new picture"), ("new", "New", "Invent a character"), ("several", "Multi", "Many pictures in one go")),
                fresh ? Note("The first picture you save defines the character: their look, face and intimate details stay the same in every picture after it. It is drawn in PG, in the theme you choose. Other ratings and themes come later, from the same character.") : null,
                batch ? null : H3(fresh ? "1. Name the character" : "1. Choose a character"),
                batch || fresh ? null : People.Count == 0 ? scenic ? (object)Col(8, Soft("There are no characters in this library yet. Make one in Create first."), Bar(B(T("Open Create"), () => Go("create"), "", "Opens Create, where you make characters"))) : Soft("There are no characters in this library yet. Press New to invent one.") : Chosen(who, home, choose), ask && People.Count > 0 ? Soft(gWear != "" ? $"They will wear {garments.First(x => x.id == gWear).name}." : "Then you choose the theme, rating and outfit.") : null,
                fresh ? SexTabs(man => { if (man == mMan) return; (mLook, mLookOther) = (mLookOther, mLook); mMan = man; mGot = ""; mGen = null; mVer = null; mOutfit = "auto"; mMine.Clear(); Render(); }) : null,
                fresh ? Field("Name", Join(name, B("Random", async () => name.Text = (await Api.Get<Named>("/api/name" + (mMan ? "?man=1" : ""))).name, "", "A name that is not used yet"))) : null,
                batch || ask ? null : H3(fresh ? "2. Choose a theme and outfit" : "2. Choose a theme, rating and outfit"), batch || ask ? null : theme,
                mTheme == "" || batch || ask || c.outfits.Count > 0 && !c.lent ? null : Soft(c.outfits.Count > 0 ? (c.lent ? $"This theme has no {Rated(mRating)} outfits yet, so its PG ones are used." : "") : "This theme has no outfits yet, so everyday clothes are used."),
                mGen != null ? Soft("These are the settings of the tile you clicked. Change what you like and press Generate for a new one.") : mVer == null ? null : Based(mVer), mPlace == null || batch || ask ? null : Note(ForSheet() is Sheet goal ? $"For the sheet \"{goal.name}\". The first one you save takes the place of the old picture." : "This goes to Characters only: the place on the sheet is gone, or the sheet has another rating."),
                scenic && who != "" ? DuoField(who) : null, who == "" && !fresh ? null : StyleField(),
                who == "" && !fresh ? null : Field("Outfit", Join(OutfitPick(mVer != null || mGen != null ? ("picture", "As in this picture") : ("", ""), mOutfit, v => { gWear = v.StartsWith("g:") ? v.Substring(2) : ""; if (gWear == "") mOutfit = v; Render(); }),
                    B("Another", () => { mOutfit = "auto"; mGot = ""; Render(); }, "", "Makes another automatic outfit and pose. Tags you chose yourself stay")), "Automatic makes an outfit that fits the theme and rating. Or choose one you saved on the Outfits tab. The app also suggests a pose; you can change it below."),
                form);
            Put(Keep(side, mTab + ":" + (batch || fresh ? mLabel : "one")), 400, jobsBox, null, 0, true); DrawJobs();
        };
    }
    Grid SexTabs(Action<bool> go) => Tabs(mMan ? "man" : "woman", v => go(v == "man"), ("woman", "Woman", "The new character is a woman"), ("man", "Man", "The new character is a man, with looks, clothes and poses for men"));
    /// A row of buttons of which one is on
    static Grid Tabs(string on, Action<string> go, params (string key, string text, string tip)[] all) => Row(all.Select(x =>
    {
        var b = B(T(x.text, x.key == on ? "dark" : "text", 14, x.key == on), () => go(x.key), "", x.tip); AutomationProperties.SetName(b, x.text); AutomationProperties.SetItemStatus(b, x.key == on ? "on" : ""); if (x.key == on) b.Background = Brush("lemon"); return b;
    }));
    /// The character that is chosen, with the face. A click opens the list
    FrameworkElement Chosen(string who, string home, Action click)
    {
        var face = who == "" ? Nobody(54) : Head(Face(who), who, 54); face.Margin = new Thickness(2, 2, 12, 2); DockPanel.SetDock(face, Dock.Left); var more = T(who == "" ? "" : "Change", "lemon", 13); more.VerticalAlignment = VerticalAlignment.Center; more.Margin = new Thickness(8, 0, 6, 0); DockPanel.SetDock(more, Dock.Right);
        var text = Col(1, T(who == "" ? "Choose a character" : who, "text", 15, true), Soft(who == "" ? $"{Many(People.Count, "character")} to choose from" : "From " + home)); text.VerticalAlignment = VerticalAlignment.Center;
        var b = B(new DockPanel { Children = { face, more, text } }, click, "card", "Opens the list of all characters"); b.HorizontalContentAlignment = HorizontalAlignment.Stretch; AutomationProperties.SetName(b, "Choose a character"); b.Background = Brush("raise"); if (who == "") b.BorderBrush = Brush("lemon"); return b;
    }
    string aTheme = ""; bool aFaces;
    /// All characters with their faces, to choose one. null: cancelled
    string AskCharacter(string now)
    {
        string got = null, text = ""; var homes = People.Select(p => p.theme).Distinct().OrderBy(x => x, StringComparer.Ordinal).ToList(); if (!homes.Contains(aTheme)) aTheme = ""; var all = People.OrderBy(p => p.name, StringComparer.CurrentCultureIgnoreCase).ToList();
        new Dialog("Choose a character", d =>
        {
            List<Person> list = null; var count = Soft(""); VGrid grid = null;
            grid = new VGrid(112, 128, i =>
            {
                var x = list[i]; var label = T(x.name, "text", 12); label.TextWrapping = TextWrapping.NoWrap; label.TextTrimming = TextTrimming.CharacterEllipsis; label.TextAlignment = TextAlignment.Center; label.Margin = new Thickness(0, 5, 0, 0);
                var pic = Head(Face(x.name), x.name, 78); pic.HorizontalAlignment = HorizontalAlignment.Center; var b = B(Col(0, pic, label), () => { got = x.name; d.Close(); }, "card", $"{x.name}{(string.IsNullOrEmpty(x.job) ? "" : ", " + x.job)}. From {x.theme}"); AutomationProperties.SetName(b, x.name); if (x.name == now) b.BorderBrush = Brush("lemon"); b.MouseRightButtonUp += (s, e) => { e.Handled = true; d.Close(); Run(() => DeleteDialog(new List<string>(), false, x.name)); }; return b;
            }) { Height = 470 };
            void fill() { list = all.Where(x => (aTheme == "" || x.theme == aTheme) && (aSex == "" || x.man == (aSex == "men")) && (!aFaces || Face(x.name) != "") && $"{x.name} {x.job}".IndexOf(text.Trim(), StringComparison.OrdinalIgnoreCase) >= 0).ToList(); count.Text = list.Count == 0 ? "Nobody found" : Many(list.Count, "character"); grid.Set(list.Count, true); }
            var find = Box("", v => { text = v; fill(); }, "Search names"); find.Width = 200; AutomationProperties.SetName(find, "Search characters"); find.Loaded += (s, e) => find.Focus(); find.KeyDown += (s, e) => { if (e.Key == Key.Enter && list.Count == 1) { got = list[0].name; d.Close(); } };
            var where = Pick(new[] { ("", "From all themes") }.Concat(Same(homes)), aTheme, v => { aTheme = v; fill(); }, "From theme"); where.Width = 180; var sex = Pick(new[] { ("", "Everybody"), ("women", "Women"), ("men", "Men") }, aSex, v => { aSex = v; fill(); }, "Women or men"); sex.Width = 120; fill();
            return Col(12, Bar(find, where, sex, Tick("Only with a picture", aFaces, v => { aFaces = v; fill(); }, "Leaves out the characters that have no picture in this library yet"), count), grid, Soft("A letter instead of a face: there is no picture of this character yet. Right-click a character to delete them."), Bar(B("Cancel", () => d.Close())));
        }, 860).ShowDialog();
        return got;
    }
    /// The picture a new version is made of
    FrameworkElement Based(string f)
    {
        var pic = B(Pics.Show(Thumb(f), 160, 64, NameOf(f)), () => Whole(Full(f), NameOf(f)), "card", "Show the whole picture"); pic.Margin = new Thickness(0, 0, 10, 0); DockPanel.SetDock(pic, Dock.Left);
        var text = Col(2, T("New version of this picture", "text", 14, true), Soft("The picture itself is kept.")); text.VerticalAlignment = VerticalAlignment.Center;
        return new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Padding = new Thickness(8), Child = new DockPanel { Children = { pic, text } } };
    }
    // what the batch form remembers
    /// Only the last tag of each group that takes one, such as hair colour: for when they are the same for all
    async Task OneEach(List<string> have, Func<(string theme, string rating, bool man)> of)
    {
        var (theme, rating, man) = of();
        var groups = (await Api.Get<Dictionary<string, List<TagGroup>>>($"/api/choices?theme={Api.Enc(theme ?? "")}&rating={Api.Enc(rating ?? "")}&man={(man ? 1 : 0)}"))["look"].Where(g => g.one);
        foreach (var g in groups) { var mine = have.Where(x => g.tags.Any(t => string.Equals(Bare(x), t, StringComparison.OrdinalIgnoreCase))).ToList(); foreach (var x in mine.Take(mine.Count - 1)) have.Remove(x); }
    }
    string lastShared = ""; // what the random button filled in: that may be replaced without asking
    readonly List<string> mExtra = new List<string>(), mWorn = new List<string>(), mBase = new List<string>(); readonly List<List<string>> mVary = new List<List<string>>(); string mStand = "same", mShare = "same", mIntimate = "", mNames = "", mHow = "5", mNegHow = "", mNegOwn = ""; bool mFine; List<PoseRow> mPoses = new List<PoseRow>();
    readonly HashSet<string> mOpen = new HashSet<string>(); string mPick = "5"; readonly HashSet<string> mThemes = new HashSet<string>(), mRatings = new HashSet<string>(), mInto = new HashSet<string>(); bool mOwn = true; // mMany: names; mThemes: for new characters, mInto: for those from the list
    /// Many pictures in one go: characters from the lists, or new ones, mixed with the ticked themes and rating folders. Every variation is made for every character
    FrameworkElement Batch(bool fresh, Action<string> kind)
    {
        mRatings.IntersectWith(Ratings); var count = Soft(""); count.MinHeight = 36; var who = new StackPanel(); var into = fresh ? mThemes : mInto; into.IntersectWith(Themes.Keys); var groups = new List<(string home, List<Person> rows, Expander box)>(); Button go = null; List<string> lines(string s) => s.Split('\n').Select(x => x.Trim()).Where(x => x != "").ToList();
        List<string> themes() => Themes.Keys.Where(into.Contains).ToList(); List<string> ratings() => fresh ? new List<string> { "sfw" } : Ratings.Where(mRatings.Contains).ToList(); int ticked(List<Person> g) => g.Count(r => mMany.Contains(r.name));
        List<string> varied() => mVary.Where(x => x.Count > 0).Select(x => string.Join(", ", x)).ToList(); (string, string, bool) of() => (into.FirstOrDefault() ?? "", Ratings.FirstOrDefault(mRatings.Contains) ?? "sfw", fresh && mMan);
        int people() => fresh ? lines(mNames).Distinct(StringComparer.OrdinalIgnoreCase).Count() : groups.Sum(g => ticked(g.rows)); int each() => int.TryParse(mEach, out var n) && n >= 1 ? Math.Min(20, n) : 1;
        var back = new ContentControl { Focusable = false }; string backFor = null;
        void total()
        {
            var of = into.Concat(!fresh && mOwn ? groups.Where(g => ticked(g.rows) > 0).Select(g => g.home) : new string[0]).Distinct().OrderBy(x => x).ToArray(); if (string.Join("|", of) != backFor) { backFor = string.Join("|", of); if (Scenic) back.Content = BackField(of); } // with several themes only what fits them all
            int p = people(), v = Math.Max(1, varied().Count), t = into.Count + (!fresh && mOwn ? 1 : 0), k = ratings().Count, pairs = fresh ? p * t : groups.Sum(g => ticked(g.rows) * (into.Count + (mOwn && !into.Contains(g.home) ? 1 : 0))), all = pairs * k * v * each() * (mTurns ? 1 : Math.Max(1, mSuits.Count)); foreach (var g in groups) g.box.Header = $"{g.home}: {ticked(g.rows)} of {g.rows.Count} ticked";
            count.Text = t == 0 ? "Tick at least one theme." : k == 0 ? "Tick at least one rating." : p == 0 ? fresh ? "Add names for the new characters." : "Tick the characters to make." : Many(p, "character") + (pairs == p ? "" : pairs == p * t ? $" x {t} themes" : $", {pairs} combinations with themes") + (k > 1 ? $" x {k} ratings" : "") + (v > 1 ? $" x {v} variations" : "") + (each() > 1 ? $" x {each()} of each" : "") + " = " + Many(all, "picture") + (all > 100 ? ". The most is 100." : ""); go.IsEnabled = Ready && all > 0 && all <= 100;
        }
        void fill()
        {
            who.Children.Clear(); foreach (var one in groups)
            {
                var rows = one.rows; var box = one.box; box.Content = null; who.Children.Add(box);
                void show() // the ticks are made when a list is opened: there can be thousands
                {
                    var w = new WrapPanel(); foreach (var r in rows) { var t = HeadTick(Face(r.name), r.name, mMany.Contains(r.name), on => { if (on) mMany.Add(r.name); else mMany.Remove(r.name); total(); }); t.Width = 158; t.Margin = new Thickness(0, 3, 4, 3); w.Children.Add(t); }
                    box.Content = Col(6, Bar(B("All of these", () => { foreach (var r in rows) mMany.Add(r.name); show(); total(); }), B("None of these", () => { foreach (var r in rows) mMany.Remove(r.name); show(); total(); })), w);
                }
                if (box.IsExpanded) show(); box.Tag = (Action)show;
            }
            if (groups.Count == 0) who.Children.Add(Soft("There are no characters yet. Press New ones above."));
            total();
        }
        void load()
        {
            mMany.IntersectWith(People.Select(p => p.name)); foreach (var g in People.GroupBy(p => p.theme).OrderBy(g => g.Key, StringComparer.Ordinal)) { var box = new Expander { IsExpanded = mOpen.Contains(g.Key), Margin = new Thickness(0, 2, 0, 2) }; box.Expanded += (s, e) => { mOpen.Add(g.Key); ((Action)box.Tag)(); }; box.Collapsed += (s, e) => mOpen.Remove(g.Key); groups.Add((g.Key, g.ToList(), box)); }
            fill();
        }
        void random() { int n = (int)Read(mPick, "How many at random", 1, 100); var dice = new Random(); var from = groups.Where(g => g.box.IsExpanded).ToList(); if (from.Count == 0) from = groups; mMany.Clear(); foreach (var r in from.SelectMany(g => g.rows).OrderBy(x => dice.Next()).Take(n)) mMany.Add(r.name); fill(); }
        List<Pose> poses() => mStand == "ready" ? PoseBoard.Ready.Select(x => x.pose()).ToList() : mStand == "mine" ? mPoses.Select(x => x.pose).ToList() : null;
        go = Fit(new Button { Content = Ready ? (object)Glyph.With("Generate") : "Engine is starting", Style = (Style)Application.Current.Resources["main"] }, "Engine is starting"); go.ToolTip = "Makes all these pictures. The line above shows how many"; 
        go.Click += (s, e) => Run(async () =>
        {
            go.IsEnabled = false;
            try
            {
                if (mStand == "mine") { mPoses = await Api.Get<List<PoseRow>>("/api/poses"); if (mPoses.Count == 0) throw new Problem("You have no saved poses yet. Save one with \"Save pose\" or \"Set a pose\", or choose the ready-made ones."); }
                await Api.Post<Started>("/api/generate", new { people = fresh ? null : groups.SelectMany(g => g.rows).Where(r => mMany.Contains(r.name)).Select(r => r.name).ToList(), themes = themes(), ratings = ratings(), own_theme = !fresh && mOwn, outfit = "auto", names = fresh ? lines(mNames) : null, man = fresh && mMan, intimate_random = fresh && mIntimate == "random", intimate_many = HowMany("intimate"), spread = fresh && mShare == "spread", prompt = fresh ? string.Join(", ", mBase) : "", extra = string.Join(", ", mExtra), clothing = string.Join(", ", mWorn), negative_how = mNegHow, negative_own = mNegOwn, style = mStyle, garments = mSuits.ToList(), garment_turns = mTurns, reference = gRef, variations = varied(), face = FaceLevel, clothes = SameClothes, shape = Shape, scene = Scenic ? SceneText() : "", light = Light, shot = Shot, crop = Crop, pose = mStand == "same" ? mPose : null, poses = poses(), count = (int)Read(mEach, "How many of each", 1, 20) }); await Poll();
            }
            finally { total(); }
        });
        var stand = PoseField(() => mPose, x => mPose = x); stand.Visibility = mStand == "same" ? Visibility.Visible : Visibility.Collapsed; TextBox names = null; FrameworkElement top;
        FrameworkElement shared() // the look that several new characters have in common, or share out
        {
            var box = new ContentControl { Focusable = false };
            FrameworkElement field() => TagField("look", "Look for all of them", mBase, () => { }, of, mShare == "same" ? "Empty: everybody gets a random look" : "Choose several, such as three hair colours, to share out", false, new object[] { B("Random look", async () =>
            {
                string now = string.Join(", ", mBase); if (mBase.Count > 0 && now != lastShared && !Dialog.Sure("Replace the tags you chose?", "Replace")) return;
                var got = (await Api.Get<Named>($"/api/random-look?share={mShare}&man={(mMan ? 1 : 0)}&now={Uri.EscapeDataString(now)}")).names; mBase.Clear(); mBase.AddRange(got); lastShared = string.Join(", ", mBase); box.Content = field();
            }, "", mShare == "same" ? "Picks three things that all of them have in common. Press it again for others" : "Picks a few hair colours, eye colours and builds to share out. Press it again for others") }, () => mShare == "spread");
            box.Content = field(); return box;
        }
        if (fresh)
        {
            names = Box(mNames, v => { mNames = v; total(); }, "One name per line"); names.AcceptsReturn = true; names.MinHeight = 108; names.MaxHeight = 200; names.VerticalContentAlignment = VerticalAlignment.Top; names.VerticalScrollBarVisibility = ScrollBarVisibility.Auto;
            var how = Box(mHow, v => mHow = v); how.Width = 60; AutomationProperties.SetName(how, "How many names");
            top = Col(10, SexTabs(man => { if (man != mMan) mBase.Clear(); mMan = man; Render(); }), Field("Names, one per line", names), Bar(how, B("Random names", async () => names.Text = string.Join("\n", (await Api.Get<Named>($"/api/name?n={(int)Read(mHow, "How many names", 1, 50)}{(mMan ? "&man=1" : "")}")).names), "", "Fills the box with names that are not used yet")), Field("Their look (optional)", Col(8, Tabs(mShare, v => Run(async () => { if (v == mShare) return; mShare = v; bool drawn = string.Join(", ", mBase) == lastShared; if (v == "same") await OneEach(mBase, of); if (drawn) lastShared = string.Join(", ", mBase); Render(); }),
                    ("same", "Same for all", "Every character gets all the tags you choose"), ("spread", "Spread across them", "The tags are shared out at random: choose red, blonde and black hair, and each character gets one of them. A tag that is alone in its group goes to everybody")),
                    shared()),
                    "Same for all: what they have in common, such as red hair. Spread across them: each character gets one of the tags you chose in each group. Everything you don't choose is random for each character."));
        }
        else
        {
            var some = Box(mPick, v => mPick = v); some.Width = 50; AutomationProperties.SetName(some, "How many at random");
            top = Col(10, Field("Characters", Framed(who, 300)), Bar(B("All", () => { foreach (var g in groups) foreach (var r in g.rows) mMany.Add(r.name); fill(); }), B("None", () => { mMany.Clear(); fill(); }), some, B("Pick at random", random, "", "Ticks this many, from the lists that are open, or from all of them if none is open")));
        }
        var tickT = new WrapPanel(); var tickR = new WrapPanel(); Action changed = () => total();
        void boxes() { tickT.Children.Clear(); if (!fresh) { var o = Tick("The theme they belong to", mOwn, on => { mOwn = on; changed(); }, "Makes every character in their own theme"); o.Width = 328; o.Margin = new Thickness(0, 3, 4, 3); tickT.Children.Add(o); } foreach (var n in Themes.Keys) { var t = Tick(n, into.Contains(n), on => { if (on) into.Add(n); else into.Remove(n); changed(); }); AutomationProperties.SetName(t, "Theme " + n); t.Width = 162; t.Margin = new Thickness(0, 3, 4, 3); tickT.Children.Add(t); } }
        foreach (var n in Ratings) { var t = Tick(Rated(n), mRatings.Contains(n), on => { if (on) mRatings.Add(n); else mRatings.Remove(n); changed(); }); AutomationProperties.SetName(t, "Rating " + n); t.Margin = new Thickness(0, 3, 16, 3); tickR.Children.Add(t); }
        boxes(); var sets = Col(10, Field("Themes", Framed(tickT, 150)), Bar(B("All themes", () => { into.UnionWith(Themes.Keys); boxes(); changed(); }), B("No themes", () => { into.Clear(); mOwn = false; boxes(); changed(); })), fresh ? (object)Col(6, Field("Rating", Soft("PG. The first picture of a new character defines them: other ratings come later, from Create or Multi with My characters.")), Field("Intimate details", Pick(new[] { ("", "None"), ("random", "Random for each character") }, mIntimate, v => mIntimate = v, "Intimate details of new characters"), "Kept with each character and added by themselves to their pictures above PG. Not in this first PG picture.")) : Field("Ratings", tickR));
        var vary = new StackPanel();
        void varieties()
        {
            vary.Children.Clear(); for (int i = 0; i < mVary.Count; i++) { var l = mVary[i]; int n = i + 1; vary.Children.Add(Field($"Variation {n}", TagField("special", "Variation " + n, l, total, of, "Choose what is different", false, new object[] { B("Remove variation", () => { mVary.Remove(l); varieties(); total(); }, "", "Takes this variation away") }))); }
            var add = B(T("Add a variation"), () => { mVary.Add(new List<string>()); varieties(); }, "", "Every character is made once for each variation"); add.HorizontalAlignment = HorizontalAlignment.Left; add.Margin = new Thickness(0, mVary.Count > 0 ? 8 : 0, 0, 0); vary.Children.Add(add);
        }
        varieties();
        var fine = new Expander { Header = "More options: face, outfit, orientation, poses, variations", IsExpanded = mFine, Content = Col(10, FaceField(fresh ? "" : null, null), ClothesField(null, false), ShapeField(), Field("In every picture", TagField("special", "In every picture", mExtra, () => { }, of, "Nothing extra"), "Tags that all these pictures get, such as an effect or an animal."), Field("Variations", vary, "Every character is made once for each variation. Choose what should differ."),
            Field("Poses", Pick(new[] { ("same", "The same for every picture"), ("ready", "Take turns with the ready-made poses"), ("mine", "Take turns with my saved poses") }, mStand, v => { mStand = v; stand.Visibility = v == "same" ? Visibility.Visible : Visibility.Collapsed; })), stand) }; fine.Expanded += (s, e) => mFine = true; fine.Collapsed += (s, e) => mFine = false;
        var view = Col(10, H3("1. Choose who"), Scenic ? null : Tabs(fresh ? "fresh" : "several", kind, ("several", "My characters", "Tick characters you already have"), ("fresh", "New ones", "Invent several characters at once")), top, H3(fresh ? "2. Choose themes and outfits" : "2. Choose themes, ratings and outfits"), sets, Soft(fresh ? "Each character is made in every theme you tick." : "Each character is made in every theme and rating you tick."), OutfitTicks(total), Field("Clothing for all", TagField("clothes", "Clothing", mWorn, () => { }, of, "Each outfit stays as it is"), "Goes together with each outfit: a piece you choose takes the place of what is worn there, and the rest stays."), StyleField(), Scenic ? H3("3. Choose a background") : null, Scenic ? back : null, H3(Scenic ? "4. Options" : "3. Options"), Field("Pictures of each", Box(mEach, v => { mEach = v; total(); })), Scenic ? null : CropField(), ReferenceField(), NegativeField(mNegHow, mNegOwn, (h, o) => { mNegHow = h; mNegOwn = o; }), fine, count, Bar(go)); if (fresh) total(); else load(); return view;
    }
    static Border Framed(FrameworkElement inside, double high) => new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Child = new ScrollViewer { MaxHeight = high, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = inside, Padding = new Thickness(10, 6, 4, 6) } };
    /// Pictures that were saved stay on the page until they are closed. job -> where it is now
    readonly Dictionary<string, (Job job, string f)> kept = new Dictionary<string, (Job, string)>(); readonly List<string> cameIn = new List<string>(); readonly HashSet<string> seen = new HashSet<string>();
    readonly HashSet<string> shownCards = new HashSet<string>();
    void DrawJobs()
    {
        foreach (var x in kept.ToList()) if (Item(x.Value.f) != null) seen.Add(x.Key); else if (seen.Contains(x.Key)) kept.Remove(x.Key); // just saved: the list may not have it yet

        var mine = Jobs.Where(j => !OnSheet(j) && IsScene(j) == Scenic && j.kind != "wall" && j.kind != "wear").Reverse().ToList(); cameIn.AddRange(Enumerable.Reverse(mine).Select(j => j.id).Where(id => !cameIn.Contains(id)).ToList()); var drafts = mine.Where(j => j.Draft).ToList(); ticks.IntersectWith(drafts.Select(j => j.id)); var ticked = drafts.Where(j => ticks.Contains(j.id)).ToList();
        async Task each(IEnumerable<Job> list, Func<Job, Task> fn) { try { foreach (var j in list) await fn(j); ticks.Clear(); } finally { await Poll(); DrawJobs(); } }
        async Task finish(List<Job> list) { var gone = await Settle(list, "Finishing"); if (gone == null) return; await each(list.Where(j => !gone.Contains(j.id)).ToList(), j => Act(j.id, "finish")); }
        async Task drop(Job j) { if (!SureDrop(j)) return; await Act(j.id, "discard"); await Poll(); DrawJobs(); }
        Sheet target(Job j) => placed.TryGetValue(j.id, out var g) ? Sheets.FirstOrDefault(x => x.id == g.sheet && x.slots.Any(y => y?.sticker == g.f)) : null;
        async Task keep(Job j, bool remove)
        {
            if (await Settle(new[] { j }, "Saving") == null) return;
            var to = target(j); placed.TryGetValue(j.id, out var goal); var r = await Api.Post<Saved>($"/api/jobs/{j.id}/keep", new { remove_old = remove, sheet = to?.id ?? "", replaces = to == null ? "" : goal.f }); placed.Remove(j.id); await Task.WhenAll(LoadLib(), LoadSheets()); await Poll();
            if (to != null && string.IsNullOrEmpty(r.note)) { if (mPlace?.f == goal.f) mPlace = null; Render(); Toast($"Saved, and put on the sheet \"{to.name}\".", "Open sheet", () => { PickSheet(Sheets.FirstOrDefault(x => x.id == to.id) ?? Sheet); Go("sheets"); return Task.CompletedTask; }); return; }
            kept[j.id] = (j, r.f); if (View == "create" && mLabel == "new" && plain(mName) == plain(j.title)) { await LoadFolders(); mLabel = mLast = "p:" + j.title; mName = mLook = ""; mGen = null; mVer = null; mGot = ""; mOutfit = "auto"; mMine.Clear(); Render(); } // the next picture is of somebody who exists now
            DrawJobs(); if (string.IsNullOrEmpty(r.note)) Toast($"Saved to {LibName}.", "Show in library", () => ShowInLibrary(r.f)); else Toast(r.note);
        }
        async Task keepAll()
        {
            foreach (var j in mine.Where(j => j.kind == "card" && j.Done).ToList()) await SaveCard(j); var ready_ = mine.Where(j => j.Done && j.kind != "card").ToList(); if (ready_.Count == 0) return; bool swap = false; var again = ready_.Where(j => j.kind != "anim" && !string.IsNullOrEmpty(j.old)).ToList(); int n = 0, left = 0; var notes = new List<string>();
            { var gone = await Settle(ready_.Where(j => j.kind != "anim"), "Saving"); if (gone == null) return; ready_.RemoveAll(j => gone.Contains(j.id)); again.RemoveAll(j => gone.Contains(j.id)); }
            if (again.Count > 0) { bool go = false; new Dialog("Save all", d => Col(14, T($"{Many(again.Count, "picture")} here {(again.Count == 1 ? "is a new version of one" : "are new versions of pictures")} in Characters. What should happen to the old {(again.Count == 1 ? "one" : "ones")}?"), Bar(B("Keep both", () => { go = true; d.Close(); }, "main", "The new ones are saved beside the old ones"), B("Replace the old", () => { go = swap = true; d.Close(); }, "", "The old pictures move to Removed pictures"), B("Cancel", () => d.Close())))).ShowDialog(); if (!go) return; }
            try
            {
                foreach (var j in ready_.Where(j => j.kind != "anim"))
                {
                    Toast($"Saving {n + 1} of {ready_.Count}..."); var to = target(j); placed.TryGetValue(j.id, out var goal); var r = await Api.Post<Saved>($"/api/jobs/{j.id}/keep", new { remove_old = swap && !string.IsNullOrEmpty(j.old), sheet = to?.id ?? "", replaces = to == null ? "" : goal.f });
                    placed.Remove(j.id); kept[j.id] = (j, r.f); n++; if (!string.IsNullOrEmpty(r.note)) notes.Add(r.note);
                }
                await Task.WhenAll(LoadLib(), LoadSheets()); await Poll();
                foreach (var j in Jobs.Where(j => j.kind == "anim" && j.Done).ToList()) if (Item(j.old)?.anim > 0) left++; else { await Act(j.id, "keep", new { }); n++; foreach (var x in Lib.Where(x => x.f == j.old)) x.anim = 1; } // one that would replace another is for the person to decide
                kept.Clear(); // all of it is in the library now, so the page is empty again
            }
            finally { await Task.WhenAll(LoadLib(), LoadSheets()); await Poll(); DrawJobs(); }
            Toast($"{n} saved to {LibName}." + (left > 0 ? $" {Many(left, "animation")} would replace another one, so decide about {(left == 1 ? "it" : "them")} yourself." : "") + (notes.Count > 0 ? " " + notes[0] : ""), "Open Characters", () => { Go("library"); return Task.CompletedTask; });
        }
        object bulk = mine.Count + kept.Count == 0 ? null : Bar(Fit(T(ticked.Count == 0 ? Many(drafts.Count, "draft") + " to check" : $"{ticked.Count} of {Many(drafts.Count, "draft")} ticked", "text", 14, true), "100 of 100 drafts ticked"),
            Fit(ticked.Count == 0 ? B("Finish all", () => finish(drafts), "main", null, drafts.Count > 0) : B("Finish ticked", () => finish(ticked), "main"), "Finish ticked"), B("Regenerate ticked", () => each(ticked, Redraw), "", "Tick drafts to draw only those again", ticked.Count > 0),
            B("Finish the others", () => finish(drafts.Where(j => !ticks.Contains(j.id)).ToList()), "", "Finishes the drafts that are not ticked", ticked.Count > 0 && ticked.Count < drafts.Count), B("Discard ticked", async () => { if (Dialog.Sure($"Discard {Many(ticked.Count, "draft")}? This can't be undone.", "Discard")) await each(ticked, j => Act(j.id, "discard")); }, "", null, ticked.Count > 0));
        var loose = mine.Where(j => !j.Live).ToList(); int ready = loose.Count(j => j.Done), live = Jobs.Concat(Fix).Count(j => j.Live);
        var all = Bar(B("Save all", keepAll, "", null, ready > 0), B("Close saved", () => { kept.Clear(); DrawJobs(); }, "", null, kept.Count > 0), B("Stop all", async () => { if (!Dialog.Sure($"Stop {live} {(live == 1 ? "picture or animation that is" : "pictures and animations that are")} being made or waiting? Drafts and finished pictures stay.", "Stop all")) return; int n = (await Api.Post<Halted>("/api/stop", new { })).stopped; await Poll(); DrawJobs(); Toast($"{n} stopped."); }, "", "Stops everything that is being made or waiting. Drafts and finished pictures stay", live > 0),
            B("Discard all", async () =>
            {
                string what = string.Join(", ", new[] { (drafts.Count, drafts.Count == 1 ? "draft" : "drafts"), (ready, (ready == 1 ? "finished one" : "finished ones") + " you did not save"), (loose.Count - drafts.Count - ready, "that failed or stopped") }.Where(x => x.Item1 > 0).Select(x => $"{x.Item1} {x.Item2}"));
                if (!Dialog.Sure($"Discard {what}? This can't be undone. Your characters stay as they are.", "Discard all")) return; await each(loose, j => Act(j.id, "discard")); Toast($"{loose.Count} discarded.");
            }, "", "Throws away everything here that is not in Characters yet", loose.Count > 0));
        var cards = new WrapPanel();
        foreach (var j in mine.Concat(kept.Values.Select(x => x.job).Where(j => IsScene(j) == Scenic).Where(j => mine.All(m => m.id != j.id))).OrderByDescending(j => cameIn.IndexOf(j.id)).ToList())
        {
            if (kept.TryGetValue(j.id, out var now) && mine.All(m => m.id != j.id))
            {
                var f = now.f; cards.Children.Add(Tile(j.id + j.Live, One(j.title, "text", 14, true), TileLine(j), Inside(Look(Full(f), j.title), TilePic, Lines(3, $"Saved to {LibName}.", "good"), B("Show in library", () => ShowInLibrary(f), "main", "Opens Characters with this picture"),
                    Icons(B("Take off the page", () => { kept.Remove(j.id); DrawJobs(); }, "", "The picture stays in Characters"), B("Show file", () => Api.Do("/api/show", new { f }), "", "Opens the folder in Windows with this picture selected"), B("Edit this picture", () => EditFile(f, null), "", "Redraw part of it, crop it, or fix it by hand"), B("Make a wallpaper", () => WallFrom(new List<string> { f }), "", "Opens the Wallpaper tab with this picture chosen"), B("Animate", () => AnimateThem(new List<string> { f }), "", "Brings this character to life"))), edge: "good")); continue;
            }
            if (j.kind == "card") { cards.Children.Add(CardTile(j, drop)); continue; }
            if (j.kind == "anim") { cards.Children.Add(Tile(j.id + j.Live, One(j.title, "text", 14, true), $"{j.theme}, {Rated(j.rating)}, animation", (StackPanel)AnimCard(j))); continue; }
            FrameworkElement title = j.Draft ? Tick(One(j.title, "text", 14, true), ticks.Contains(j.id), on => { if (on) ticks.Add(j.id); else ticks.Remove(j.id); DrawJobs(); }) : (FrameworkElement)One(j.title, "text", 14, true); if (title is CheckBox) AutomationProperties.SetName(title, j.title);
            var inside = j.Done ? Inside(Look(Draft(j), j.title), TilePic, Warned(j, target(j) is Sheet on_ ? $"Finished. Save it to put it on the sheet \"{on_.name}\"." : "Finished. Save it to keep it."), B("Save to Characters", () => keep(j, false), "main"),
                    Icons(B("Retry", async () => { await Again(j); DrawJobs(); }, "", "Not good enough? Throws this finished picture away and draws it again, with a new seed"), EditJob(j), PoseButton(Draft(j), j.title), B("Animate", () => AnimateThem(new List<string> { "job:" + j.id }), "", "Brings this new character to life. You do not have to save it first"),
                        string.IsNullOrEmpty(j.old) ? null : B("Save and remove old", async () => { if (Dialog.Sure($"Save the new picture of {j.title} and move the old one to Removed pictures?", "Save and remove old")) await keep(j, true); }), B("Discard", () => drop(j))),
                    string.IsNullOrEmpty(j.old) || Item(j.old) == null ? null : SmallPic(Full(j.old), j.title + " (old)", "The old picture. Click to see it large"))
                : j.Draft ? Review1(j) : j.status == "failed" ? Failed(j, TilePic, B("Try again", async () => { await Redraw(j); await Poll(); DrawJobs(); }, "main"), B("Discard", () => drop(j))) : (StackPanel)Progress(j);
            var card = Tile(j.id + j.Live, title, TileLine(j), inside, edge: ticks.Contains(j.id) ? "lemon" : "line", back: mGen?.id == j.id ? "raise" : "panel"); card.ToolTip = mGen?.id == j.id ? null : "Click to load its settings on the left";
            // the picture still opens large; the other buttons, the tick and the prompt box only do their own work
            card.AddHandler(UIElement.MouseUpEvent, new MouseButtonEventHandler((o, e) =>
            {
                if (e.ChangedButton != MouseButton.Left) return; ChooseReview(j.id, false); if (!(Keyboard.FocusedElement is TextBox) && whole.Visibility != Visibility.Visible) Focus(); if (whole.Visibility == Visibility.Visible && ReviewPicture(card)?.IsMouseOver == true) ShowReview(); for (var at = e.OriginalSource as DependencyObject; at != null && at != card; at = at is Visual ? VisualTreeHelper.GetParent(at) : LogicalTreeHelper.GetParent(at))
                    if (at is System.Windows.Controls.Primitives.ToggleButton || at is TextBox || at is Expander || at is Button b && AutomationProperties.GetName(b) != j.title) return;
                Run(() => UseSettings(j));
            }), true);
            cards.Children.Add(card);
        }
        KeepReview(cards); int nth = 0; foreach (FrameworkElement x in cards.Children) if (x.Tag is string key && shownCards.Add(key) && nth < 8) Glide.In(x, 0, 16, 220 + 40 * nth++); // new tiles, one after another
        jobsBox.Content = Keep(Col(12, Join(H2("Image Generation"), all), cards.Children.Count > 0 ? null : FirstSteps(), bulk, cards.Children.Count > 0 ? Soft(ReviewTip) : null, cards), "jobs");
    }

    // ------------------------------------------------------------ sheets
    int sel = -1; bool swapping; readonly List<string> undo = new List<string>(); int lastClick = -1; DateTime lastTime;
    public async Task SaveSheet(Action<Sheet> change)
    {
        string before = Api.Js.Serialize(Sheet); var next = Api.Js.Deserialize<Sheet>(before); change(next);
        Sheet r; try { r = await Api.Send<Sheet>("PUT", "/api/sheets/" + next.id, next); } catch (Problem) { Render(); throw; }  // shows what is really saved
        undo.Add(before); if (undo.Count > 50) undo.RemoveAt(0); Place(r);
    }
    void Place(Sheet r) { int i = Sheets.FindIndex(x => x.id == r.id); if (i >= 0) Sheets[i] = r; Sheet = r; if (sel >= r.slots.Count) sel = -1; Render(); }
    async Task Undo()
    {
        while (undo.Count > 0)
        {
            var s = Api.Js.Deserialize<Sheet>(undo[undo.Count - 1]); undo.RemoveAt(undo.Count - 1); if (s.id != Sheet?.id) continue;
            Place(await Api.Send<Sheet>("PUT", "/api/sheets/" + s.id, s)); return;
        }
    }
    void PickSheet(Sheet s) { Sheet = s; sel = -1; swapping = false; undo.Clear(); Render(); }
    async Task DropSheet(Sheet s)
    {
        if (!Dialog.Sure($"Delete the sheet \"{s.name}\"? Your characters are kept.", "Delete sheet")) return; bool shown = Sheet?.id == s.id;
        await Api.Do("/api/sheets/" + s.id, null, "DELETE"); if (shown) Sheet = null; await LoadSheets(); if (shown) PickSheet(Sheet); else Render(); Toast($"The sheet \"{s.name}\" is deleted.");
    }
    Button Cell(Slot x, int i)
    {
        var s = Sheet; var jobs = x?.sticker != null ? Jobs.Where(j => j.sheet == s.id && j.old == x.sticker).ToList() : new List<Job>(); bool gone = x?.sticker != null && Item(x.sticker) == null; var busy = jobs.FirstOrDefault(j => j.Live);
        string q = $"&h={N(s.height)}&b={N(s.sticker ? s.border : 0)}&c={s.colour.TrimStart('#')}&w={s.cell_w.ToString(System.Globalization.CultureInfo.InvariantCulture)}", name = x?.sticker != null ? NameOf(x.sticker) : x != null ? "Logo" : "Empty place";
        var g = new Grid { Background = Brushes.Transparent };
        if (x == null || gone) g.Children.Add(new Rectangle { Stroke = gone ? Brush("bad") : new SolidColorBrush(Color.FromArgb(0x50, 255, 255, 255)), StrokeThickness = 2, StrokeDashArray = { 3, 2 }, RadiusX = 7, RadiusY = 7 });
        if (gone) g.Children.Add(T("Missing from Characters", "text", 12)); else if (x == null) g.Children.Add(new TextBlock { Text = "+", HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }); else g.Children.Add(Pics.Show(x.logo ? "/img/cell?logo=1" + q : "/img/cell?f=" + Api.Enc(x.sticker) + q, 0, double.NaN, name));
        string tag = jobs.Any(j => j.Done) ? "New version" : jobs.Any(j => j.Draft) ? "Check draft" : busy != null ? Stage(busy) : jobs.Count > 0 ? "Failed" : null;
        if (tag != null)
        {
            bool news = busy == null && jobs.Any(j => j.Done || j.Draft); var t = T(tag, news ? "dark" : tag == "Failed" ? "bad" : "text", 12, news); if (busy != null) Follow(t, () => { var j = Jobs.FirstOrDefault(y => y.id == busy.id); if (j?.Live == true) t.Text = Stage(j); });
            g.Children.Add(new Border { Background = news ? Brush("lemon") : new SolidColorBrush(Color.FromArgb(0xe0, 0x1d, 0x19, 0x33)), CornerRadius = new CornerRadius(6), Padding = new Thickness(7, 1, 7, 2), Margin = new Thickness(4), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Bottom, Child = t });
        }
        var b = B(g, () =>
        {
            bool twice = lastClick == i && (DateTime.Now - lastTime).TotalMilliseconds < 500; lastClick = i; lastTime = DateTime.Now;
            if (twice && x?.sticker != null && !gone) { Whole(Full(x.sticker), name); return; }
            sel = i; pick = null; swapping = false; Render();
        }, "card", name);
        b.Padding = new Thickness(0); b.Background = sel == i ? new SolidColorBrush(Color.FromArgb(0x1c, 255, 255, 255)) : Brushes.Transparent; if (sel == i) b.BorderBrush = Brush("lemon"); b.AllowDrop = true; AutomationProperties.SetName(b, name);
        if (x != null) Drag(b, () => "i:" + i);
        b.DragEnter += (o, e) => b.Background = new SolidColorBrush(Color.FromArgb(0x40, 0xff, 0xe1, 0x4d)); b.DragLeave += (o, e) => b.Background = Brushes.Transparent;
        b.Drop += (o, e) => { if (e.Data.GetData(typeof(string)) is string d) Dispatcher.BeginInvoke(new Action(() => Run(() => Dropped(d, i)))); };
        return b;
    }
    public Task Dropped(string d, int i)
    {
        if (d.StartsWith("f:")) { sel = i; return SaveSheet(t => t.slots[i] = new Slot { sticker = d.Substring(2) }); }
        if (d.StartsWith("i:") && int.TryParse(d.Substring(2), out int k) && k != i && k < Sheet.slots.Count) { sel = i; return SaveSheet(t => { var x = t.slots[i]; t.slots[i] = t.slots[k]; t.slots[k] = x; }); }
        return Task.CompletedTask;
    }
    /// Page size: a popular one, turned if wanted, or an own width and height
    object[] PageSize(Page page, Action<Page> changed)
    {
        FrameworkElement num(string label, double v, Action<Page, double> set) { var t = Late(N(v), x => { try { var p = page.Copy(); set(p, Read(x, label, 8, 72)); changed(p); } catch (Problem e) { Toast(e.Message); } }); t.Width = 66; AutomationProperties.SetName(t, label); return new StackPanel { Orientation = Orientation.Horizontal, Children = { new TextBlock { Text = label + " ", Foreground = Brush("soft"), VerticalAlignment = VerticalAlignment.Center }, t } }; }
        var list = Pick(sizes.Select(x => (x.name, $"{x.name} ({Math.Round(x.w, 1)} x {Math.Round(x.h, 1)} cm)")).Concat(new[] { ("Custom", "Custom size") }), page.name, v => { var x = sizes.FirstOrDefault(y => y.name == v); changed(x != null ? new Page { name = x.name, w = x.w, h = x.h } : new Page { name = "Custom", w = page.w, h = page.h }); }, "Page size"); list.Width = 225;
        return page.name == "Custom" ? new object[] { list, num("Width cm", page.w, (p, v) => p.w = v), num("Height cm", page.h, (p, v) => p.h = v) } : new object[] { list, Fit(B(page.w > page.h ? "Landscape" : "Portrait", () => changed(new Page { name = page.name, w = page.h, h = page.w }), "", "Turn the page"), "Landscape") };
    }
    const string StickerTip = "Puts a border around every character to cut along, and prepares the pages for a Cricut";
    static ComboBox Colours(string value, Action<string> changed) => Pick(new[] { ("#ffffff", "White border"), ("#000000", "Black border"), ("#fff4d6", "Cream border"), ("#ffe14d", "Lemon border"), ("#ffc2d9", "Pink border"), ("#cbb8ff", "Lilac border"), ("#bfe6ff", "Sky blue border") }, value, changed, "Border colour");
    /// The selected pictures on a new sheet, or added to one that is there
    void SheetFrom(List<string> list)
    {
        var rates = list.Select(f => Item(f)?.rating ?? "").Distinct().ToList(); if (rates.Count > 1) throw new Problem("Ratings can't share a sheet, and you selected " + string.Join(" and ", rates.Select(x => x == "" ? "no rating" : Rated(x))) + ". Choose one rating at the top, then select again.");
        var fit = Sheets.Where(s => string.IsNullOrEmpty(s.rating) || s.rating == rates[0]).ToList(); if (fit.Count == 0) { NewSheet(list); return; } string to = "";
        new Dialog("Put on a character sheet", d => Col(14, Field("Which sheet", Pick(new[] { ("", "A new sheet") }.Concat(fit.Select(s => (s.id, s.name))), to, v => to = v)), Soft($"{Many(list.Count, "picture")}. On a sheet you already have, they go in the empty places first, then on new pages."), Bar(B("Continue", async () =>
        {
            d.Close(); if (to == "") { _ = Dispatcher.BeginInvoke(new Action(() => NewSheet(list))); return; }
            var s = Api.Js.Deserialize<Sheet>(Api.Js.Serialize(Sheets.First(x => x.id == to))); foreach (var f in list) { int k = s.slots.FindIndex(x => x == null); if (k < 0) { k = s.slots.Count; s.slots.AddRange(new Slot[s.per]); } s.slots[k] = new Slot { sticker = f }; }
            var was = Api.Js.Serialize(Sheets.First(x => x.id == to)); await Api.Send<Sheet>("PUT", "/api/sheets/" + to, s); await LoadSheets(); picked.Clear(); View = "sheets"; PickSheet(Sheets.First(x => x.id == to)); undo.Add(was); Render(); Toast($"{Many(list.Count, "picture")} added.");
        }, "main"), B("Cancel", () => d.Close())))).ShowDialog();
    }
    void NewSheet() => NewSheet(null);
    void NewSheet(List<string> list)
    {
        var themes = Lib.Select(x => x.theme).Distinct().OrderBy(x => x, StringComparer.Ordinal).ToList(); string theme = themes.FirstOrDefault() ?? "", rating = "sfw", name = ""; var off = new HashSet<string>(); var page = new Page { name = "A4", w = 21, h = 29.7 }; var like = Sheets.OrderByDescending(x => x.changed).FirstOrDefault(); bool logos = true, sticker = like?.sticker ?? false; string border = N(like?.border ?? 3), colour = like?.colour ?? "#ffffff"; List<string> names = null; var edge = Row(Field("Border mm (0 to 8)", Box(border, v => border = v)), Field("Border colour", Colours(colour, v => colour = v))); edge.Visibility = sticker ? Visibility.Visible : Visibility.Collapsed;
        var who = new WrapPanel(); var count = Soft(""); var size = new ContentControl { Focusable = false };
        void total() { int n = names.Count(x => !off.Contains(x)); count.Text = n > 0 ? Many(n, "character") + ". The newest picture of each is used." : "No characters with this theme and rating. You get an empty page."; }
        void fill() { names = Lib.Where(x => x.theme == theme && x.rating == rating).Select(x => x.name).Distinct().ToList(); who.Children.Clear(); foreach (var n in names) { var t = HeadTick(Face(n), n, !off.Contains(n), on => { if (on) off.Remove(n); else off.Add(n); total(); }); t.Width = 235; t.Margin = new Thickness(0, 3, 4, 3); who.Children.Add(t); } total(); }
        void drawSize() => size.Content = Bar(PageSize(page, p => { page = p; drawSize(); }));
        fill(); drawSize();
        new Dialog("New character sheet", d => Col(12, list != null ? null : Row(Field("Theme", Pick(Same(themes), theme, v => { theme = v; off.Clear(); fill(); })), Field("Rating", Pick(Same(AllRatings), rating, v => { rating = v; off.Clear(); fill(); }))), Field("Sheet name", Box("", v => name = v, list != null ? "Character sheet" : "Empty: named after the theme", 80)), Field("Page", size),
            list != null ? null : Row(B("All", () => { off.Clear(); fill(); }), B("None", () => { off.UnionWith(names); fill(); })), list != null ? null : new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Child = new ScrollViewer { MaxHeight = 220, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(10, 6, 4, 6), Content = who } }, Tick("Sticker sheet", sticker, v => { sticker = v; edge.Visibility = v ? Visibility.Visible : Visibility.Collapsed; }, StickerTip), edge, Tick("Put 2 logos on every page", true, v => logos = v), list != null ? Soft(Many(list.Count, "selected picture") + ".") : count,
            Bar(B("Make sheet", async () =>
            {
                var c = names.Where(n => !off.Contains(n)).ToList(); if (list == null && names.Count > 0 && c.Count == 0) throw new Problem("Choose at least one character.");
                var s = await Api.Post<Sheet>("/api/sheets", new { name, theme, rating, characters = c, pictures = list, logos, page, sticker, colour, border = sticker ? Read(border, "Border mm", 0, 8) : 3 }); d.Close(); await LoadSheets(); if (list != null) { picked.Clear(); View = "sheets"; } PickSheet(Sheets.First(x => x.id == s.id));
            }, "main"), B("Cancel", () => d.Close())))).ShowDialog();
    }
    async Task Export()
    {
        var r = await Api.Post<Exported>($"/api/sheets/{Sheet.id}/export");
        new Dialog(Sheet.sticker ? "Ready for Design Space" : "The sheet is saved", d => Col(12, T(!Sheet.sticker ? $"{Many(r.files.Count, "page")} saved as pictures with a transparent background." : $"In Cricut Design Space, upload each page as Print Then Cut, choose {(r.page.name == "Custom" ? "your page size" : r.page.name)}, and set this width:"), r.files.Select(f => T($"{System.IO.Path.GetFileNameWithoutExtension(f.file).Split(new[] { " - SET" }, StringSplitOptions.None)[0]}: {N(f.w)} cm  ({N(f.h)} cm high)", "lemon", 15, true)), string.IsNullOrEmpty(r.size_note) ? null : Note(r.size_note),
            r.notes.Count > 0 ? (object)Note(Col(4, T("Check before printing", "text", 14, true), r.notes)) : T(Sheet.sticker ? "No problems found: nothing is low resolution or in loose pieces." : "No problems found: nothing is low resolution."), Bar(B("Open folder", () => Api.Do("/api/open-folder"), "main"), B("Close", () => d.Close())))).ShowDialog();
    }
    /// The pages at real size, for a normal printer
    public static FixedDocument PrintPages(Exported r)
    {
        const double cm = 96 / 2.54; var doc = new FixedDocument(); doc.DocumentPaginator.PageSize = new Size(r.page.w * cm, r.page.h * cm);
        foreach (var f in r.files)
        {
            var p = new FixedPage { Width = r.page.w * cm, Height = r.page.h * cm, Background = Brushes.White }; var im = new Image { Source = Pics.Decode(File.ReadAllBytes(System.IO.Path.Combine(r.folder, f.file)), 0), Width = f.w * cm, Height = f.h * cm, Stretch = Stretch.Fill };
            FixedPage.SetLeft(im, (p.Width - im.Width) / 2); FixedPage.SetTop(im, .8 * cm); p.Children.Add(im); var c = new PageContent(); ((IAddChild)c).AddChild(p); doc.Pages.Add(c);
        }
        return doc;
    }
    async Task TestPrint()
    {
        var r = await Api.Post<Exported>($"/api/sheets/{Sheet.id}/export"); var d = new PrintDialog(); const double cm = 96 / 2.54; bool wide = r.page.w > r.page.h;
        try { d.PrintTicket.PageOrientation = wide ? PageOrientation.Landscape : PageOrientation.Portrait; d.PrintTicket.PageMediaSize = r.page.name == "A4" ? new PageMediaSize(PageMediaSizeName.ISOA4) : new PageMediaSize(Math.Min(r.page.w, r.page.h) * cm, Math.Max(r.page.w, r.page.h) * cm); } catch (Exception e) { Program.Log(e); }
        if (d.ShowDialog() != true) return;
        d.PrintDocument(PrintPages(r).DocumentPaginator, "SpaceLemon Studio - " + Sheet.name); Toast("Sent to the printer at real size, without cutting marks.");
    }
    async Task<Action> SheetsView()
    {
        var s = Sheet; var x = s != null && sel >= 0 && sel < s.slots.Count ? s.slots[sel] : null; bool onPlace = s != null && sel >= 0 && sel < s.slots.Count;
        Func<StackPanel> panel = x?.sticker != null && !swapping && Item(x.sticker) != null ? await StickerPanel(x.sticker, s) : null;
        return () =>
        {
            var side = Col(6, B("New sheet", NewSheet, "main"), Sheets.Select(y => { var b = B(Col(1, T(y.name), T($"{Many(y.slots.Count / y.per, "page")}, {y.page.name}{(string.IsNullOrEmpty(y.rating) ? "" : ", " + Rated(y.rating))}", "soft", 12)), () => PickSheet(y), "", "Opens this sheet"); b.HorizontalContentAlignment = HorizontalAlignment.Left; AutomationProperties.SetName(b, y.name); if (y.id == s?.id) b.BorderBrush = Brush("lemon"); var bin = B("Delete sheet", () => DropSheet(y), "plain"); AutomationProperties.SetName(bin, "Delete sheet " + y.name); bin.VerticalAlignment = VerticalAlignment.Center; var line = Join(b, bin); bin.Margin = new Thickness(2, 0, 0, 0); return line; }));
            if (s == null) { Put(Keep(side, "sheets"), 230, Scroll(Col(12, H2("Make your first character sheet"), T("Choose a theme and a rating, and the app fills the pages for you."), Soft("You can also tick pictures in Characters and press \"Put on a character sheet\"."), Bar(B("New sheet", NewSheet, "main"), HelpButton("sheets")))), null, 0); return; }
            FrameworkElement num(string label, double v, double min, double max, Action<Sheet, double> set) { var t = Late(N(v), y => Run(() => { double n = Read(y, label, min, max); return SaveSheet(z => set(z, n)); })); t.Width = 58; AutomationProperties.SetName(t, label); return new StackPanel { Orientation = Orientation.Horizontal, Children = { new TextBlock { Text = label + " ", Foreground = Brush("soft"), VerticalAlignment = VerticalAlignment.Center }, t } }; }
            var title = Late(s.name, v => Run(() => SaveSheet(t => t.name = v))); title.Width = 190; AutomationProperties.SetName(title, "Sheet name");
            var edge = num("Border mm", s.border, 0, 8, (t, v) => t.border = v); var tint = Colours(s.colour, v => Run(() => SaveSheet(t => t.colour = v))); tint.Width = 160; edge.IsEnabled = tint.IsEnabled = s.sticker; if (!s.sticker) edge.Opacity = .45;
            var bar = Bar(title, num("Height cm", s.height, 1, 30, (t, v) => t.height = v), Tick("Sticker sheet", s.sticker, v => Run(() => SaveSheet(t => t.sticker = v)), StickerTip), edge, tint, PageSize(s.page, p => { sel = -1; Run(() => SaveSheet(t => t.page = p)); }), B("Undo", Undo, "", null, undo.Count > 0),
                Fit(B(s.sticker ? "Test print" : "Print", TestPrint, "", s.sticker ? "Prints at real size on your normal printer, without cutting marks" : "Prints at real size on your printer"), "Test print"), Fit(B(s.sticker ? "Export for Cricut" : "Export", Export, "main"), "Export for Cricut"));
            var pages = new List<UIElement>(); int per = s.per, many = s.slots.Count / per;
            for (int p = 0; p < many; p++)
            {
                int at = p * per; var mat = new Mat(s.cols, s.cell_w / s.height); for (int i = at; i < at + per; i++) mat.Children.Add(Cell(s.slots[i], i));
                UIElement head = Soft($"Page {p + 1}, {s.cols} x {s.rows} {(s.sticker ? "stickers" : "characters")}"); if (many > 1) head = Join(head, B("Remove page", () => { int on = s.slots.Skip(at).Take(per).Count(x => x != null); if (on > 0 && !Dialog.Sure($"Remove this page with {Many(on, "character")}? They stay in Characters.", "Remove page")) return Task.CompletedTask; sel = -1; return SaveSheet(t => t.slots.RemoveRange(at, per)); }, "plain"));
                pages.Add(new StackPanel { MaxWidth = 640, Margin = new Thickness(0, 0, 0, 8), Children = { head, new Border { Background = Brush("mat"), CornerRadius = new CornerRadius(8), Padding = new Thickness(14), Margin = new Thickness(0, 5, 0, 0), Child = mat } } });
            }
            int gaps = s.slots.Count(y => y == null); var filled = s.slots.Where(y => y?.sticker != null).ToList();
            var end = Bar(B("Add page", () => SaveSheet(t => t.slots.AddRange(new Slot[per]))), Fit(B($"Fill {Many(gaps, "empty place")}", () => SaveSheet(t => { int k = 0; for (int i = 0; i < t.slots.Count; i++) if (t.slots[i] == null) t.slots[i] = new Slot { sticker = filled[k++ % filled.Count].sticker }; }), "", "Repeats the characters that are already on this sheet", gaps > 0 && filled.Count > 0), "Fill 000 empty places"),
                B("Delete sheet", () => DropSheet(s), "plain")); end.HorizontalAlignment = HorizontalAlignment.Center;
            Func<Slot, Task> put = v => SaveSheet(t => t.slots[sel] = v);
            var tools = Bar(Fit(swapping && x != null ? B("Back", () => { swapping = false; Render(); }) : B("Use another character", () => { swapping = true; Render(); }, "", null, x != null), "Use another character"), B("Put the logo here", () => put(new Slot { logo = true }), "", null, onPlace && x?.logo != true), B("Empty this place", () => put(null), "", null, x != null));
            UIElement info;
            if (!onPlace) info = Scroll(Col(H2("Check the sheet"), T("1. Click a character that looks wrong. Draw it again there, or open it in Create for all options. The rest of the sheet stays as it is."), T("2. Click an empty place to add a character. Drag characters to swap places."), T("3. Print the sheet, or export the pages as pictures."), Soft("Double-click a character to see it at full size."), Bar(HelpButton("sheets"))));
            else if (panel != null) { var p = panel(); p.Children.Add(H3("This place on the sheet")); tools.Margin = new Thickness(0, 8, 0, 0); p.Children.Add(tools); info = Keep(p, "slot:" + s.id + x.sticker); }
            else if (x?.logo == true && !swapping) info = Scroll(Col(10, H2("Logo"), tools));
            else { var top = Col(10, H2("Choose a character"), tools); top.Margin = new Thickness(0, 0, 0, 10); DockPanel.SetDock(top, Dock.Top); info = new DockPanel { Margin = new Thickness(14, 14, 6, 10), Children = { top, Chooser(s.rating ?? "", 96, 132, f => Run(() => { swapping = false; return put(new Slot { sticker = f }); }), null, out _) } }; }
            Put(Keep(side, "sheets"), 230, Keep(Col(12, bar, string.IsNullOrEmpty(s.note) ? null : Note(s.note), pages, end), "sheet:" + s.id), info, 390);
        };
    }
}
