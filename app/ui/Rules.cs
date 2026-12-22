// The Prompts tab: which words a theme or rating uses and how often, and how a character looks.
using System; using System.Collections.Generic; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Controls.Primitives; using System.Windows.Input; using System.Windows.Media;
using static U;

public class RuleRow { public string name; public bool edited, own; }
public class RuleList { public List<RuleRow> themes, ratings; }
public class RuleTerm { public string text; public int level; public double force = 1; }
public class RuleGroup { public string key, name, tip; public bool on = true; public double rare; public List<RuleTerm> terms; }
public class RuleSet { public List<RuleGroup> groups; public string prompt; public bool edited, own; }
public class RuleShares { public Dictionary<string, int> shares; }

partial class Studio
{
    static readonly string[] Often = { "Never", "Rarely", "Normal", "Regularly", "Always" };
    static readonly string[] OftenTip = { "Is never used", "Now and then: in 3 of 100 pictures, or fewer", "In about 1 of 8 pictures", "In about half of the pictures", "In every picture. These are added by themselves, so they never need to go into the boxes in Create" };
    string rKind = "theme", rName = "", rGroup = "", rTheme = "", rRating = "sfw", rFind = "", rKey = ""; bool rMan; RuleSet rules; RuleShares shown; RuleList ruleList;
    readonly Dictionary<string, Stack<string>> ruleUndo = new Dictionary<string, Stack<string>>(); Task ruleSaving = Task.CompletedTask; int shareTurn;
    readonly ContentControl ruleBoard = new ContentControl { Focusable = false }, ruleHead = new ContentControl { Focusable = false };

    /// Opens the editor on a theme or rating
    internal void OpenRules(string kind, string name) { rKind = kind; rName = name; rKey = ""; Go("rules"); }

    async Task<Action> RulesView()
    {
        ruleList = await Api.Get<RuleList>("/api/rules"); var rows = rKind == "rating" ? ruleList.ratings : ruleList.themes;
        if (!Themes.ContainsKey(rTheme)) rTheme = Themes.ContainsKey(mTheme ?? "") ? mTheme : Themes.Keys.FirstOrDefault() ?? ""; if (!Ratings.Contains(rRating)) rRating = Ratings.FirstOrDefault() ?? "sfw";
        if (!rows.Any(x => x.name == rName)) rName = rKind == "rating" ? rRating : rTheme;
        string key = $"{rKind}|{rName}|{rMan}";
        if (key != rKey)
        {
            rules = null; shown = null; rFind = "";
            rules = await Api.Get<RuleSet>($"/api/rules/one?kind={rKind}&name={Api.Enc(rName)}&man={(rMan ? 1 : 0)}"); if (rules.groups.All(g => g.key != rGroup) && !(rGroup == "fixed" && rKind == "rating")) rGroup = rKind == "theme" ? "outfits" : "details"; if (rKind == "theme") rTheme = rName; else rRating = rName;
            rKey = key;
        }
        return () =>
        {
            FrameworkElement list = Col(8, Bar(B("New " + rKind, () => NewRules(null), "plain", $"Makes a {rKind} of your own, starting from one that is here"), B("Duplicate", () => NewRules(rName), "", $"Makes a new {rKind} that starts with the words of {Rated(rName)}"),
                        B("Remove " + rKind, RemoveRules, "", rules?.own == true ? $"Takes {rName} away. Its files go to the folder data\\removed" : $"This {rKind} came with prompt lists, so it can't be removed", rules?.own == true)),
                    rKind != "rating" ? null : Bar(B("Get R and 18+", GetExtra, "plain", "Downloads the optional prompt files for the ratings R and 18+. Adults only")),
                    Col(2, rows.Select(x =>
                    {
                        string n = x.name; var dot = T(x.edited ? "edited" : "", "soft", 12); dot.VerticalAlignment = VerticalAlignment.Center; DockPanel.SetDock(dot, Dock.Right);
                        var b = B(new DockPanel { Children = { dot, T(Rated(n), n == rName ? "lemon" : "text", 14, n == rName) } }, () => { if (n == rName) return; rName = n; Render(); }, "plain", $"Shows the words of {Rated(n)}" + (x.edited ? ". You changed this one" : "")); b.HorizontalContentAlignment = HorizontalAlignment.Stretch; b.Margin = new Thickness(0); AutomationProperties.SetName(b, Rated(n)); AutomationProperties.SetItemStatus(b, n == rName ? "on" : ""); return (object)b;
                    }).ToArray()));
            var side = Col(12, H2("Prompts"), Tabs(rKind, k => { if (k == rKind) return; rKind = k; rName = ""; Render(); }, ("theme", "Themes", "What characters wear and do"), ("rating", "Ratings", "How much is shown")), list);
            Put(Keep(side, "rules:" + rKind), 290, RulePage(), null, 0, true); if (shown == null) Run(Shares);
        };
    }

    public class ExtraInfo { public string page, host; public long size; public bool here, some; }
    /// The optional prompt files for R and 18+: they are not part of the app, so they are only downloaded on a yes
    internal async Task GetExtra()
    {
        var x = await Api.Get<ExtraInfo>("/api/packs/extra"); bool go = false;
        new Dialog("Get R and 18+", d => Col(14,
            T("Adults only", "text", 15, true),
            T("These prompt files are for the ratings R and 18+. They contain sexually explicit text. Only go on if you are 18 or older and this is allowed where you live."),
            Soft($"They come from {x.host}, from the SpaceLemon Studio project ({Math.Max(1, x.size / 1024):N0} KB). Page: {x.page}"),
            x.some ? Note("You have prompt files for R or 18+ already. They are replaced; the old ones go to the folder data\\removed.") : null,
            Bar(B("I am 18 or older, download", () => { go = true; d.Close(); }, "main", "Downloads the files and adds the ratings"), B("Cancel", () => d.Close()))), 480).ShowDialog();
        if (!go) return;
        Toast("Downloading the prompts for R and 18+...");
        var r = await Api.Post<Packed>("/api/packs/extra", new { agreed = true });
        cuts.Clear(); await LoadFolders(); Render();
        Toast($"R and 18+ are here: {Many(r.prompts, "prompt")} in {Many(r.files, "file")}." + (r.left > 0 ? $" {Many(r.left, "line")} about the young were left out." : ""));
    }

    // ------------------------------------------------------------ a theme or rating
    DockPanel rulePage; // this stays, only what is in it changes
    FrameworkElement RulePage() { DrawRuleHead(); DrawBoard(); if (rulePage == null) { DockPanel.SetDock(ruleHead, Dock.Top); rulePage = new DockPanel { Margin = new Thickness(16, 14, 16, 14), Children = { ruleHead, ruleBoard } }; } return rulePage; }
    RuleGroup Group => rules?.groups.FirstOrDefault(g => g.key == rGroup);
    Stack<string> Undone { get { if (!ruleUndo.TryGetValue(rKey, out var s)) ruleUndo[rKey] = s = new Stack<string>(); return s; } }
    void DrawRuleHead()
    {
        var sex = Tabs(rMan ? "man" : "woman", v => { if (rMan == (v == "man")) return; rMan = v == "man"; Render(); }, ("woman", "Women", "The words for women"), ("man", "Men", "The words for men")); sex.Width = 190;
        var tools = Bar(sex, B("Undo", UndoRules, "", "Takes back your last change", Undone.Count > 0), B("Start again", ResetRules, "", "Puts back the words and frequencies that the app worked out from the prompt lists", rules.edited), HelpButton("rules")); DockPanel.SetDock(tools, Dock.Right);
        var title = Col(1, H2(Rated(rName)), Soft(rKind == "theme" ? "What characters wear and do in this theme. Changes are saved at once." : "How much is shown, and how. Changes are saved at once."), Note("Tags in the Always column go into every picture of this " + rKind + " by themselves. You don't need to add them in Create: the boxes there leave them out, and they still stay in the prompt."));
        var groups = new WrapPanel { Margin = new Thickness(0, 8, 0, 4) };
        foreach (var (k, n, tip, count) in rules.groups.Select(g => (g.key, g.name, g.tip, g.terms.Count(t => t.level > 0))).Concat(rKind == "rating" ? new[] { ("fixed", "Shared prompt", "Words in front of and behind every prompt of this rating", -1) } : new (string, string, string, int)[0]))
        {
            bool on = k == rGroup && rFind == ""; var text = new StackPanel { Orientation = Orientation.Horizontal, Children = { T(n, on ? "dark" : "text", 13) } }; if (count >= 0) { var c = T(count.ToString(), on ? "dark" : "soft", 11); c.Margin = new Thickness(6, 2, 0, 0); c.MinWidth = 13; text.Children.Add(c); }
            var b = B(text, () => { rGroup = k; rFind = ""; DrawRuleHead(); DrawBoard(); }, "", tip); b.Padding = new Thickness(10, 5, 10, 5); b.Margin = new Thickness(0, 0, 5, 5); if (on) b.Background = Brush("lemon"); AutomationProperties.SetName(b, n); AutomationProperties.SetItemStatus(b, on ? "on" : ""); groups.Children.Add(b);
        }
        ruleHead.Content = Col(0, new DockPanel { Children = { tools, title } }, groups);
    }
    void DrawBoard()
    {
        if (rGroup == "fixed" && rFind == "") { ruleBoard.Content = SharedPage(); return; }
        var g = Group; bool dress = g.key == "dress"; var board = new ContentControl { Focusable = false };
        var find = Box(rFind, v => { rFind = v.Trim(); board.Content = Columns(); }, "Find in all groups"); find.Width = 170; AutomationProperties.SetName(find, "Find a word"); find.LostKeyboardFocus += (s, e) => DrawRuleHead();
        var off = Tick("Don't use this group", !g.on, v => { if (g.on == v) Change(() => g.on = !v, true); }, "Leaves the whole group out. The words stay here, for when you want them back"); off.VerticalAlignment = VerticalAlignment.Center;
        board.Content = Columns();
        var how = Soft(dress ? "The column says how often each one is chosen." : "The column says how often a tag is used. Click a tag for more impact, right-click for less. To add one, type it at the top of a column and press Enter." + (OneOnly.Contains(g.key) ? " A picture has one of these at a time, so many tags together take turns." : ""));
        var top = Col(8, Soft(g.tip), how, Bar(find, dress ? null : off));
        top.Margin = new Thickness(0, 0, 0, 8); DockPanel.SetDock(top, Dock.Top); board.Opacity = g.on || rFind != "" ? 1 : .4; ruleBoard.Content = new DockPanel { Children = { top, board } };
    }
    static readonly string[] OneOnly = { "roles", "outfits", "tops", "bottoms", "shoes", "actions", "poses", "arms", "views", "faces" };
    static bool Alike(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
    readonly StackPanel[] ruleChips = new StackPanel[5]; readonly TextBlock[] ruleCounts = new TextBlock[5]; readonly ScrollViewer[] ruleScroll = new ScrollViewer[5]; readonly TextBox[] ruleFind = new TextBox[5]; string ruleOn = "";
    List<(RuleGroup g, RuleTerm t)> WordsAt(int level) => (rFind == "" ? new[] { Group } : rules.groups.ToArray()).SelectMany(g => g.terms.Where(t => t.level == level && t.text.IndexOf(rFind, StringComparison.OrdinalIgnoreCase) >= 0).Select(t => (g, t))).OrderBy(x => x.g.key == "dress" ? "" : x.t.text, StringComparer.CurrentCultureIgnoreCase).ToList();
    /// New tags in the columns that are there: they stay scrolled to where they are
    void FillColumns()
    {
        if (ruleChips.Any(x => x == null)) return; // the columns are still being made
        for (int i = 0; i < 5; i++) { var words = WordsAt(i); int all = words.Count; string find = ruleFind[i]?.Text.Trim() ?? ""; if (find != "") words.RemoveAll(x => x.t.text.IndexOf(find, StringComparison.OrdinalIgnoreCase) < 0); ruleCounts[i].Text = find == "" ? all.ToString() : $"{words.Count} of {all}"; ruleChips[i].Children.Clear(); foreach (var (g, t) in words) ruleChips[i].Children.Add(Chip(g, t)); }
    }
    /// At the top of a column: what is typed there goes into that column
    TextBox AddBox(int level)
    {
        var add = Box("", v => { }, "Add a tag"); add.Margin = new Thickness(6, 0, 6, 5); add.Padding = new Thickness(7, 3, 6, 3); add.FontSize = 14; add.Background = Brushes.Transparent; add.ToolTip = "Type a tag and press Enter. Several at once: put commas between them"; AutomationProperties.SetName(add, "New words " + Often[level]); TagHelp.Attach(add);
        void put()
        {
            var words = add.Text.Split(',', '\n').Select(x => x.Trim()).Where(x => x != "").Distinct(StringComparer.OrdinalIgnoreCase).ToList(); if (words.Count == 0) return; add.Text = ""; var g = Group;
            Change(() => { foreach (var w in words) { string bare = Bare(w); g.terms.RemoveAll(t => Alike(t.text, bare)); g.terms.Add(new RuleTerm { text = bare, level = level, force = Force(w) }); } }); add.Focus();
            if (ruleFind[level]?.Text != "") ruleFind[level].Text = ""; ruleChips[level].UpdateLayout(); string first = words.Select(Bare).OrderBy(x => x, StringComparer.CurrentCultureIgnoreCase).First(); ruleChips[level].Children.OfType<FrameworkElement>().FirstOrDefault(x => Alike(AutomationProperties.GetName(x), "Word " + first))?.BringIntoView(); // it is somewhere in the alphabet: show where
        }
        add.KeyDown += (s, e) => { if (e.Key == Key.Enter && !TagHelp.Open) { e.Handled = true; Run(put); } };
        return add;
    }
    /// Only the tags of this column that have these letters
    TextBox FindBox(int level)
    {
        var find = Box("", v => FillColumns(), "Search"); find.Margin = new Thickness(6, 0, 6, 8); find.Padding = new Thickness(7, 3, 6, 3); find.FontSize = 14; find.Background = Brushes.Transparent; find.ToolTip = "Shows only the tags of this column with these letters. Esc clears it"; AutomationProperties.SetName(find, "Search " + Often[level]);
        find.KeyDown += (s, e) => { if (e.Key == Key.Escape) { e.Handled = true; find.Text = ""; } }; return find;
    }
    /// Five columns, from always to never. A word is dragged to another one, or moved with a click
    FrameworkElement Columns()
    {
        var all = new Grid(); int col = 0; string on = $"{rKey}|{rGroup}|{rFind}", was_ = ruleOn; var had = ruleFind.Select(x => x?.Text ?? "").ToArray(); Array.Clear(ruleFind, 0, 5); Array.Clear(ruleChips, 0, 5); var was = ruleScroll.Select(x => on == ruleOn && x != null ? x.VerticalOffset : 0).ToArray(); ruleOn = on; bool type = rFind == "" && Group.key != "dress";
        foreach (int i in new[] { 4, 3, 2, 1, 0 })
        {
            int at = i; var chips = ruleChips[i] = new StackPanel { Margin = new Thickness(6, 2, 2, 8) }; var find = ruleFind[i] = type ? FindBox(i) : null; if (find != null && on == was_) find.Text = had[i];
            var name = T(Often[i], i == 0 ? "soft" : "text", 13, true); var count = ruleCounts[i] = T("", "soft", 12); var scroll = ruleScroll[i] = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = chips }; DockPanel.SetDock(count, Dock.Right); var head = new DockPanel { Margin = new Thickness(10, 8, 10, 4), Children = { count, name }, ToolTip = OftenTip[i], Background = Brushes.Transparent }; DockPanel.SetDock(head, Dock.Top);
            var box = new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(8), Margin = new Thickness(col == 0 ? 0 : 4, 0, col == 4 ? 0 : 4, 0), AllowDrop = true, Child = new DockPanel { Children = { head, scroll } } };
            if (type) { var add = AddBox(i); DockPanel.SetDock(add, Dock.Top); DockPanel.SetDock(find, Dock.Top); ((DockPanel)box.Child).Children.Insert(1, add); ((DockPanel)box.Child).Children.Insert(2, find); }
            AutomationProperties.SetName(box, "Column " + Often[i]);
            box.DragEnter += (s, e) => box.BorderBrush = Brush("lemon"); box.DragLeave += (s, e) => box.BorderBrush = Brush("line");
            box.Drop += (s, e) => { box.BorderBrush = Brush("line"); if (e.Data.GetData(typeof(RuleTerm)) is RuleTerm t) { e.Handled = true; Dispatcher.BeginInvoke(new Action(() => Run(() => MoveWord(t, at)))); } };
            if (was[i] > 0) scroll.ScrollToVerticalOffset(was[i]);
            all.ColumnDefinitions.Add(new ColumnDefinition()); Grid.SetColumn(box, col++); all.Children.Add(box);
        }
        FillColumns(); return all;
    }
    /// Always is every picture and Never is none, so only the columns between them have a percentage
    static bool Counted(RuleTerm t) => t.level > 0 && t.level < 4;
    Button Chip(RuleGroup g, RuleTerm t)
    {
        int n = 0; bool known = shown?.shares != null && shown.shares.TryGetValue(t.text, out n), weigh = g.key != "dress" && t.level > 0; var share = T(known && Counted(t) ? n == 0 ? "<1%" : n + "%" : "", "soft", 11); share.VerticalAlignment = VerticalAlignment.Center; share.Margin = new Thickness(6, 0, 0, 0); share.Tag = t; DockPanel.SetDock(share, Dock.Right);
        var more = new Button { Content = T("\u22ef", "soft", 15), Style = (Style)Application.Current.Resources["plain"], Padding = new Thickness(5, 0, 5, 2), Margin = new Thickness(4, 0, -4, 0), ToolTip = "Move this tag to another column, or remove it" }; AutomationProperties.SetName(more, "More for " + t.text); DockPanel.SetDock(more, Dock.Right);
        var much = T(weigh ? t.force.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture) : "", t.force == 1 ? "soft" : "lemon", 11); much.Width = 18; much.TextAlignment = TextAlignment.Center; if (t.force == 1) much.Opacity = .55; share.Width = 27; if (!Counted(t)) share.Visibility = Visibility.Collapsed; share.TextAlignment = TextAlignment.Right; much.VerticalAlignment = VerticalAlignment.Center; much.Margin = new Thickness(6, 0, 0, 0); DockPanel.SetDock(much, Dock.Right);
        var text = T(t.text, t.level == 0 || weigh && t.force < 1 ? "soft" : "text", 14); var b = new Button { Style = (Style)Application.Current.Resources["card"], Content = new DockPanel { Children = { more, share, much, text } }, Padding = new Thickness(8, 3, 6, 3), Margin = new Thickness(0, 0, 4, 4), HorizontalContentAlignment = HorizontalAlignment.Stretch, Background = Brush("raise"), ToolTip = (rFind == "" ? "" : g.name + ". ") + (weigh ? "Click for more impact, right-click for less. 1.0 is normal. " : "") + "Drag it to another column to change how often it is used." + (Counted(t) ? " The number with %: in how many of 100 pictures it comes up" : "") }; AutomationProperties.SetName(b, "Word " + t.text);
        Point? from = null; b.PreviewMouseLeftButtonDown += (s, e) => from = e.GetPosition(null); b.PreviewMouseLeftButtonUp += (s, e) => from = null;
        b.PreviewMouseMove += (s, e) => { if (from is Point p && e.LeftButton == MouseButtonState.Pressed && (e.GetPosition(null) - p).Length > 6) { from = null; b.ReleaseMouseCapture(); b.Opacity = .5; DragDrop.DoDragDrop(b, new DataObject(typeof(RuleTerm), t), DragDropEffects.Move); b.Opacity = 1; } };
        b.KeyDown += (s, e) => { int to = e.Key == Key.Left ? t.level + 1 : e.Key == Key.Right ? t.level - 1 : -1; if (e.Key == Key.Delete && g.key != "dress") { e.Handled = true; Run(() => DropWord(g, t)); } else if (to >= 0 && to <= 4) { e.Handled = true; Run(() => MoveWord(t, to)); } };
        void force(int by) { double v = Math.Round(Math.Max(.5, Math.Min(1.5, t.force + by * .1)), 1); if (v != t.force) Change(() => t.force = v); }
        if (weigh) { b.Click += (s, e) => Run(() => force(1)); b.MouseRightButtonUp += (s, e) => { e.Handled = true; Run(() => force(-1)); }; } else b.Click += (s, e) => menu();
        more.Click += (s, e) => { e.Handled = true; menu(); };
        void menu()
        {
            var pop = new Popup { PlacementTarget = b, Placement = PlacementMode.Bottom, StaysOpen = false, AllowsTransparency = true }; var col = new StackPanel { Width = 190 };
            void item(string label, string tip, bool on, Action go) { var x = B(T(label, on ? "lemon" : "text", 13, on), () => { pop.IsOpen = false; go(); }, "plain", tip); x.HorizontalContentAlignment = HorizontalAlignment.Left; x.Margin = new Thickness(0); AutomationProperties.SetName(x, label); col.Children.Add(x); }
            for (int i = 4; i >= 0; i--) { int at = i; item(Often[i], OftenTip[i], t.level == i, () => MoveWord(t, at)); }
            if (g.key != "dress") { col.Children.Add(new Border { Height = 1, Background = Brush("line"), Margin = new Thickness(6, 4, 6, 4) }); item("Remove tag", "Takes the tag out of this group", false, () => DropWord(g, t)); }
            pop.Child = new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(8), Padding = new Thickness(4), Child = col }; pop.IsOpen = true;
        }
        return b;
    }
    void MoveWord(RuleTerm t, int level) { if (t.level != level) Change(() => t.level = level); }
    void DropWord(RuleGroup g, RuleTerm t) => Change(() => g.terms.Remove(t));
    /// Every change is saved at once. Undo has the groups as they were
    void Change(Action what, bool whole = false)
    {
        Undone.Push(Api.Js.Serialize(rules.groups)); what(); Store(whole);
    }
    void Store(bool whole)
    {
        rules.edited = true; DrawRuleHead(); if (whole) DrawBoard(); else FillColumns(); string kind = rKind, name = rName, key = rKey; bool man = rMan;
        var send = rules.groups.ToDictionary(g => g.key, g => (object)new { g.on, g.rare, terms = g.terms.GroupBy(t => t.text).ToDictionary(t => t.Key, t => t.First().level), force = g.terms.Where(t => t.force != 1).GroupBy(t => t.text).ToDictionary(t => t.Key, t => t.First().force) }); var last = ruleSaving;
        ruleSaving = after(); Run(() => ruleSaving);
        async Task after()
        {
            try { await last; } catch (Exception) { }
            try { await Api.Do("/api/rules/save", new { kind, name, man, groups = send }); }
            catch (Problem) { if (rKey == key && Undone.Count > 0) { rules.groups = Api.Js.Deserialize<List<RuleGroup>>(Undone.Pop()); DrawRuleHead(); DrawBoard(); } throw; }
            foreach (var k in forms.Keys.Where(k => k.StartsWith("make:")).ToList()) forms.Remove(k); cuts.Clear(); if (kind == "theme") await LoadThemes(); if (rKey == key) await Shares();
        }
    }
    void UndoRules() { if (Undone.Count == 0) return; rules.groups = Api.Js.Deserialize<List<RuleGroup>>(Undone.Pop()); Store(true); }
    async Task ResetRules()
    {
        if (!Dialog.Sure($"Put back the words and frequencies that came with {Rated(rName)}, for {(rMan ? "men" : "women")}? Your own version moves to the folder data\\removed.", "Put back")) return;
        await ruleSaving; await Api.Do("/api/rules/reset", new { kind = rKind, name = rName, man = rMan }); ruleUndo.Remove(rKey); rKey = ""; Render(); Toast("The words that came with it are back.");
    }
    void NewRules(string like)
    {
        string name = "", from = like ?? rName; var all = (rKind == "theme" ? ruleList.themes : ruleList.ratings).Select(x => x.name).ToList();
        new Dialog("New " + rKind, d => Col(14, Field("Name", Box("", v => name = v, rKind == "theme" ? "For example: cherry blossom" : "For example: cosy", 40)), Field("Start with the words of", Pick(Same(all), from, v => from = v, "Start with the words of")),
            Soft(rKind == "theme" ? "You get a copy of its clothes, actions, poses and frequencies, and can change all of it." : "You get a copy of its words and shared prompt, and can change all of it. The pictures get their own folder in Characters."),
            Bar(B("Create " + rKind, async () => { var r = await Api.Post<Named>("/api/rules/new", new { kind = rKind, name, like = from }); await LoadFolders(); d.Close(); rName = r.name; rKey = ""; Render(); Toast($"The {rKind} {r.name} is ready. You can use it in Create right away."); }, "main", $"Makes the {rKind} and opens it here"), B("Cancel", () => d.Close())))).ShowDialog();
    }
    async Task RemoveRules()
    {
        if (!Dialog.Sure($"Remove the {rKind} {rName}? Its files move to the folder data\\removed. Pictures you made with it stay in Characters.", "Remove")) return;
        await ruleSaving; await Api.Do("/api/rules/remove", new { kind = rKind, name = rName }); await LoadFolders(); rName = ""; rKey = ""; Render(); Toast("Removed.");
    }
    FrameworkElement SharedPage()
    {
        string prompt = rules.prompt; var page = Col(12, Field("In every picture of this rating", TagArea(prompt, 7, v => prompt = v)), Soft("{prompt} marks the place of the character, the outfit and the pose. The words of the theme follow it."), Soft("The negative prompt is the same for all ratings. You edit it in Advanced."),
            Bar(B("Save shared prompt", async () => { await Api.Do("/api/rules/shared", new { kind = "rating", name = rName, prompt }); foreach (var k in forms.Keys.Where(k => k.StartsWith("make:")).ToList()) forms.Remove(k); rKey = ""; Render(); Toast("Saved. New pictures with this rating use it."); }, "main", "New pictures with this rating use it")));
        page.MaxWidth = 900; page.HorizontalAlignment = HorizontalAlignment.Left; return new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = page };
    }

    // ------------------------------------------------------------ the small numbers: in how many of 100 pictures a word is
    async Task Shares()
    {
        if (rTheme == "" || rRating == "") return; int mine = ++shareTurn; var got = await Api.Get<RuleShares>($"/api/rules/shares?theme={Api.Enc(rTheme)}&rating={Api.Enc(rRating)}&man={(rMan ? 1 : 0)}");
        if (mine != shareTurn || View != "rules") return; shown = got;
        foreach (var x in Under(ruleBoard).OfType<TextBlock>().Where(x => x.Tag is RuleTerm)) { var t = (RuleTerm)x.Tag; x.Text = Counted(t) && got.shares.TryGetValue(t.text, out int n) ? n == 0 ? "<1%" : n + "%" : ""; }
    }
}
