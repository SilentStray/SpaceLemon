// The Prompts tab: which words a theme or rating uses and how often, and how a character looks.
using System; using System.Collections.Generic; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Controls.Primitives; using System.Windows.Input; using System.Windows.Media;
using static U;

public class RuleRow { public string name; public bool edited, own; }
public class RuleList { public List<RuleRow> themes, ratings; }
public class RuleTerm { public string text; public int level; }
public class RuleGroup { public string key, name, tip; public int often, min, max; public List<RuleTerm> terms; }
public class RuleSet { public List<RuleGroup> groups; public string prompt, negative; public bool edited, own; }
public class RuleExample { public string look, scene, common, negative; public Dictionary<string, int> shares; }
public class LookInfo { public string name, theme, job, look; public bool man; public List<string> @out; }

partial class Studio
{
    static readonly string[] Often = { "Never", "Rarely", "Normal", "Regularly", "Always" };
    static readonly string[] OftenTip = { "Is never used, and goes into the negative prompt", "Now and then", "The usual amount", "About three times as often as normal", "In every picture" };
    string rKind = "theme", rName = "", rGroup = "", rTheme = "", rRating = "sfw", rWho = "", rFind = "", rKey = ""; bool rMan; int rSeed = 1; RuleSet rules; RuleExample shown; LookInfo rLook; RuleList ruleList;
    readonly Dictionary<string, Stack<string>> ruleUndo = new Dictionary<string, Stack<string>>(); Task ruleSaving = Task.CompletedTask; int exampleTurn;
    readonly ContentControl ruleBoard = new ContentControl { Focusable = false }, ruleHead = new ContentControl { Focusable = false }, ruleTalk = new ContentControl { Focusable = false };

    /// Opens the editor on a theme, rating or character
    void OpenRules(string kind, string name) { rKind = kind; if (kind == "character") rWho = name; else rName = name; rKey = ""; Go("rules"); }

    async Task<Action> RulesView()
    {
        ruleList = await Api.Get<RuleList>("/api/rules"); var rows = rKind == "rating" ? ruleList.ratings : ruleList.themes;
        if (!Themes.ContainsKey(rTheme)) rTheme = Themes.ContainsKey(mTheme ?? "") ? mTheme : Themes.Keys.FirstOrDefault() ?? ""; if (!Ratings.Contains(rRating)) rRating = Ratings.FirstOrDefault() ?? "sfw";
        if (rKind != "character" && !rows.Any(x => x.name == rName)) rName = rKind == "rating" ? rRating : rTheme;
        if (People.All(p => p.name != rWho) || rKind != "character" && People.First(p => p.name == rWho).man != rMan) rWho = (People.FirstOrDefault(p => p.man == rMan && Face(p.name) != "") ?? People.FirstOrDefault(p => p.man == rMan))?.name ?? "";
        string key = $"{rKind}|{(rKind == "character" ? rWho : rName)}|{rMan}";
        if (key != rKey)
        {
            rules = null; rLook = null; shown = null; rFind = "";
            if (rKind == "character") { if (rWho != "") rLook = await Api.Get<LookInfo>("/api/look?name=" + Api.Enc(rWho)); }
            else { rules = await Api.Get<RuleSet>($"/api/rules/one?kind={rKind}&name={Api.Enc(rName)}&man={(rMan ? 1 : 0)}"); if (rules.groups.All(g => g.key != rGroup) && !(rGroup == "fixed" && rKind == "rating")) rGroup = rKind == "theme" ? "outfits" : "details"; if (rKind == "theme") rTheme = rName; else rRating = rName; }
            rKey = key;
        }
        return () =>
        {
            FrameworkElement list = rKind == "character" ? (FrameworkElement)Col(10, Chosen(rWho, rLook?.theme ?? "", () => { var n = AskCharacter(rWho); if (n == null) return; rWho = n; rMan = People.First(p => p.name == n).man; Render(); }),
                    Soft("A character only says how somebody looks: face, hair, body. Clothes, actions and poses come from the theme. How much is shown comes from the rating."), Bar(B("New character", () => { mLabel = "new"; mOutfit = "auto"; mVer = null; mGen = null; Go("create"); }, "plain", "Opens Create, where you invent a new character")))
                : Col(8, Bar(B("New " + rKind, () => NewRules(null), "plain", $"Makes a {rKind} of your own, starting from one that is here"), B("Duplicate", () => NewRules(rName), "", $"Makes a new {rKind} that starts with the words of {Rated(rName)}"),
                        B("Remove " + rKind, RemoveRules, "", rules?.own == true ? $"Takes {rName} away. Its files go to the folder data\\removed" : $"This {rKind} came with prompt lists, so it can't be removed", rules?.own == true)),
                    Col(2, rows.Select(x =>
                    {
                        string n = x.name; var dot = T(x.edited ? "edited" : "", "soft", 12); dot.VerticalAlignment = VerticalAlignment.Center; DockPanel.SetDock(dot, Dock.Right);
                        var b = B(new DockPanel { Children = { dot, T(Rated(n), n == rName ? "lemon" : "text", 14, n == rName) } }, () => { if (n == rName) return; rName = n; Render(); }, "plain", $"Shows the words of {Rated(n)}" + (x.edited ? ". You changed this one" : "")); b.HorizontalContentAlignment = HorizontalAlignment.Stretch; b.Margin = new Thickness(0); AutomationProperties.SetName(b, Rated(n)); AutomationProperties.SetItemStatus(b, n == rName ? "on" : ""); return (object)b;
                    }).ToArray()));
            var side = Col(12, H2("Prompts"), Tabs(rKind, k => { if (k == rKind) return; rKind = k; rName = ""; Render(); }, ("theme", "Themes", "What characters wear and do"), ("rating", "Ratings", "How much is shown"), ("character", "Looks", "How a character looks")), list);
            Put(Keep(side, "rules:" + rKind), 290, rKind == "character" ? LookPage() : RulePage(), ruleSide = ruleSide ?? Scroll(ruleTalk), ActualWidth < 1420 ? 300 : 350, true); DrawTalk(); if (shown == null) Run(Example);
        };
    }

    // ------------------------------------------------------------ a theme or rating
    DockPanel rulePage; ScrollViewer ruleSide; // these stay, only what is in them changes
    FrameworkElement RulePage() { DrawRuleHead(); DrawBoard(); if (rulePage == null) { DockPanel.SetDock(ruleHead, Dock.Top); rulePage = new DockPanel { Margin = new Thickness(16, 14, 16, 14), Children = { ruleHead, ruleBoard } }; } return rulePage; }
    RuleGroup Group => rules?.groups.FirstOrDefault(g => g.key == rGroup);
    Stack<string> Undone { get { if (!ruleUndo.TryGetValue(rKey, out var s)) ruleUndo[rKey] = s = new Stack<string>(); return s; } }
    void DrawRuleHead()
    {
        var sex = Tabs(rMan ? "man" : "woman", v => { if (rMan == (v == "man")) return; rMan = v == "man"; Render(); }, ("woman", "Women", "The words for women"), ("man", "Men", "The words for men")); sex.Width = 190;
        var tools = Bar(sex, B("Undo", UndoRules, "", "Takes back your last change", Undone.Count > 0), B("Start again", ResetRules, "", "Puts back the words and frequencies that the app worked out from the prompt lists", rules.edited), HelpButton("rules")); DockPanel.SetDock(tools, Dock.Right);
        var title = Col(1, H2(Rated(rName)), Soft(rKind == "theme" ? "What characters wear and do in this theme. Changes are saved at once." : "How much is shown, and how. Changes are saved at once."));
        var groups = new WrapPanel { Margin = new Thickness(0, 8, 0, 4) };
        foreach (var (k, n, tip, count) in rules.groups.Select(g => (g.key, g.name, g.tip, g.terms.Count(t => t.level > 0))).Concat(rKind == "rating" ? new[] { ("fixed", "Shared prompt", "Words in front of and behind every prompt of this rating, and the negative prompt", -1) } : new (string, string, string, int)[0]))
        {
            bool on = k == rGroup && rFind == ""; var text = new StackPanel { Orientation = Orientation.Horizontal, Children = { T(n, on ? "dark" : "text", 13, on) } }; if (count >= 0) { var c = T(count.ToString(), on ? "dark" : "soft", 11); c.Margin = new Thickness(6, 2, 0, 0); text.Children.Add(c); }
            var b = B(text, () => { rGroup = k; rFind = ""; DrawRuleHead(); DrawBoard(); }, "", tip); b.Padding = new Thickness(10, 5, 10, 5); b.Margin = new Thickness(0, 0, 5, 5); if (on) b.Background = Brush("lemon"); AutomationProperties.SetName(b, n); AutomationProperties.SetItemStatus(b, on ? "on" : ""); groups.Children.Add(b);
        }
        ruleHead.Content = Col(0, new DockPanel { Children = { tools, title } }, groups);
    }
    void DrawBoard()
    {
        if (rGroup == "fixed" && rFind == "") { ruleBoard.Content = SharedPage(); return; }
        var g = Group; bool dress = g.key == "dress"; var board = new ContentControl { Focusable = false }; int into = 2;
        TextBox add = Box("", v => { }, dress ? "" : "Words, separated by commas"); add.MinWidth = 260; AutomationProperties.SetName(add, "New words"); TagHelp.Attach(add);
        void put() { var words = add.Text.Split(',', '\n').Select(x => x.Trim()).Where(x => x != "").Distinct(StringComparer.OrdinalIgnoreCase).ToList(); if (words.Count == 0) return; add.Text = ""; Change(() => { foreach (var w in words) { g.terms.RemoveAll(t => Alike(t.text, w)); g.terms.Insert(0, new RuleTerm { text = w, level = into }); } }); add.Focus(); }
        add.KeyDown += (s, e) => { if (e.Key == Key.Enter && !TagHelp.Open) { e.Handled = true; Run(put); } };
        var find = Box(rFind, v => { rFind = v.Trim(); board.Content = Columns(); }, "Find in all groups"); find.Width = 170; AutomationProperties.SetName(find, "Find a word"); find.LostKeyboardFocus += (s, e) => DrawRuleHead();
        var level = Pick(Often.Select((x, i) => (i.ToString(), x)), "2", v => into = int.Parse(v), "How often the new words are used"); level.Width = 120;
        var most = Math.Min(20, Math.Max(g.max, Math.Max(1, g.terms.Count(t => t.level > 0 && t.level < 4)))); var numbers = Enumerable.Range(1, most).Select(i => (i.ToString(), i.ToString())).ToList();
        ComboBox low = Pick(numbers, g.min.ToString(), v => { int n = int.Parse(v); if (n == g.min) return; Change(() => { g.min = n; g.max = Math.Max(g.max, n); }, true); }, "At least"), high = Pick(numbers, g.max.ToString(), v => { int n = int.Parse(v); if (n == g.max) return; Change(() => { g.max = n; g.min = Math.Min(g.min, n); }, true); }, "At most"); low.Width = high.Width = 58;
        var used = Tabs(g.often.ToString(), v => { int n = int.Parse(v); if (n != g.often) Change(() => g.often = n, true); }, Often.Select((x, i) => (i.ToString(), x, i == 0 ? "This group is not used at all" : i == 4 ? "This group is used in every picture" : OftenTip[i])).ToArray()); used.Width = 480;
        TextBlock say(string t) { var x = Soft(t); x.VerticalAlignment = VerticalAlignment.Center; return x; }
        board.Content = Columns();
        var top = Col(8, Soft(g.tip), dress ? null : Bar(say("Use this group"), used, new StackPanel { Orientation = Orientation.Horizontal, Children = { Space(say("with")), Space(low), Space(say("to")), Space(high), say("words at a time") } }), Bar(dress ? null : add, dress ? null : level, dress ? null : B("Add words", put, "main", "Puts these words into the group"), find));
        top.Margin = new Thickness(0, 0, 0, 8); DockPanel.SetDock(top, Dock.Top); ruleBoard.Content = new DockPanel { Children = { top, board } };
    }
    static T Space<T>(T e) where T : FrameworkElement { e.Margin = new Thickness(0, 0, 8, 0); return e; }
    static bool Alike(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
    /// Five columns, from always to never. A word is dragged to another one, or moved with a click
    FrameworkElement Columns()
    {
        var all = new Grid(); int col = 0;
        foreach (int i in new[] { 4, 3, 2, 1, 0 })
        {
            int at = i; var words = (rFind == "" ? new[] { Group } : rules.groups.ToArray()).SelectMany(g => g.terms.Where(t => t.level == at && t.text.IndexOf(rFind, StringComparison.OrdinalIgnoreCase) >= 0).Select(t => (g, t))).ToList();
            var chips = new StackPanel { Margin = new Thickness(6, 2, 2, 8) }; foreach (var (g, t) in words) chips.Children.Add(Chip(g, t));
            var name = T(Often[i], i == 0 ? "soft" : "text", 13, true); var count = T(words.Count.ToString(), "soft", 12); DockPanel.SetDock(count, Dock.Right); var head = new DockPanel { Margin = new Thickness(10, 8, 10, 4), Children = { count, name }, ToolTip = OftenTip[i], Background = Brushes.Transparent }; DockPanel.SetDock(head, Dock.Top);
            var box = new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(8), Margin = new Thickness(col == 0 ? 0 : 4, 0, col == 4 ? 0 : 4, 0), AllowDrop = true, Child = new DockPanel { Children = { head, new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = chips } } } };
            AutomationProperties.SetName(box, "Column " + Often[i]);
            box.DragEnter += (s, e) => box.BorderBrush = Brush("lemon"); box.DragLeave += (s, e) => box.BorderBrush = Brush("line");
            box.Drop += (s, e) => { box.BorderBrush = Brush("line"); if (e.Data.GetData(typeof(RuleTerm)) is RuleTerm t) { e.Handled = true; Dispatcher.BeginInvoke(new Action(() => Run(() => MoveWord(t, at)))); } };
            all.ColumnDefinitions.Add(new ColumnDefinition()); Grid.SetColumn(box, col++); all.Children.Add(box);
        }
        return all;
    }
    Button Chip(RuleGroup g, RuleTerm t)
    {
        int n = 0; bool known = shown?.shares != null && shown.shares.TryGetValue(t.text, out n); var share = T(known && t.level > 0 ? n == 0 ? "<1%" : n + "%" : "", "soft", 11); share.VerticalAlignment = VerticalAlignment.Center; share.Margin = new Thickness(6, 0, 0, 0); share.Tag = t; DockPanel.SetDock(share, Dock.Right);
        var text = T(t.text, t.level == 0 ? "soft" : "text", 14); var b = new Button { Style = (Style)Application.Current.Resources["card"], Content = new DockPanel { Children = { share, text } }, Padding = new Thickness(8, 4, 8, 4), Margin = new Thickness(0, 0, 4, 4), HorizontalContentAlignment = HorizontalAlignment.Stretch, Background = Brush("raise"), ToolTip = (rFind == "" ? "" : g.name + ". ") + "Drag it to another column, or click for more. The number: in how many of 100 pictures it comes up" }; AutomationProperties.SetName(b, "Word " + t.text);
        Point? from = null; b.PreviewMouseLeftButtonDown += (s, e) => from = e.GetPosition(null); b.PreviewMouseLeftButtonUp += (s, e) => from = null;
        b.PreviewMouseMove += (s, e) => { if (from is Point p && e.LeftButton == MouseButtonState.Pressed && (e.GetPosition(null) - p).Length > 6) { from = null; b.ReleaseMouseCapture(); b.Opacity = .5; DragDrop.DoDragDrop(b, new DataObject(typeof(RuleTerm), t), DragDropEffects.Move); b.Opacity = 1; } };
        b.KeyDown += (s, e) => { int to = e.Key == Key.Left ? t.level + 1 : e.Key == Key.Right ? t.level - 1 : -1; if (e.Key == Key.Delete && g.key != "dress") { e.Handled = true; Run(() => DropWord(g, t)); } else if (to >= 0 && to <= 4) { e.Handled = true; Run(() => MoveWord(t, to)); } };
        b.Click += (s, e) =>
        {
            var pop = new Popup { PlacementTarget = b, Placement = PlacementMode.Bottom, StaysOpen = false, AllowsTransparency = true }; var col = new StackPanel { Width = 190 };
            void item(string label, string tip, bool on, Action go) { var x = B(T(label, on ? "lemon" : "text", 13, on), () => { pop.IsOpen = false; go(); }, "plain", tip); x.HorizontalContentAlignment = HorizontalAlignment.Left; x.Margin = new Thickness(0); AutomationProperties.SetName(x, label); col.Children.Add(x); }
            for (int i = 4; i >= 0; i--) { int at = i; item(Often[i], OftenTip[i], t.level == i, () => MoveWord(t, at)); }
            if (g.key != "dress") { col.Children.Add(new Border { Height = 1, Background = Brush("line"), Margin = new Thickness(6, 4, 6, 4) }); item("Remove word", "Takes the word out of this group", false, () => DropWord(g, t)); }
            pop.Child = new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(8), Padding = new Thickness(4), Child = col }; pop.IsOpen = true;
        };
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
        rules.edited = true; DrawRuleHead(); if (whole || rFind == "") DrawBoard(); else if (ruleBoard.Content is DockPanel d && d.Children[1] is ContentControl c) c.Content = Columns(); string kind = rKind, name = rName, key = rKey; bool man = rMan;
        var send = rules.groups.ToDictionary(g => g.key, g => (object)new { g.often, g.min, g.max, terms = g.terms.GroupBy(t => t.text).ToDictionary(t => t.Key, t => t.First().level) }); var last = ruleSaving;
        ruleSaving = after(); Run(() => ruleSaving);
        async Task after()
        {
            try { await last; } catch (Exception) { }
            try { await Api.Do("/api/rules/save", new { kind, name, man, groups = send }); }
            catch (Problem) { if (rKey == key && Undone.Count > 0) { rules.groups = Api.Js.Deserialize<List<RuleGroup>>(Undone.Pop()); DrawRuleHead(); DrawBoard(); } throw; }
            foreach (var k in forms.Keys.Where(k => k.StartsWith("make:")).ToList()) forms.Remove(k); if (kind == "theme") await LoadThemes(); if (rKey == key) await Example();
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
            Soft(rKind == "theme" ? "You get a copy of its clothes, actions, poses and frequencies, and can change all of it." : "You get a copy of its words, shared prompt and negative prompt, and can change all of it. The pictures get their own folder in the library."),
            Bar(B("Create " + rKind, async () => { var r = await Api.Post<Named>("/api/rules/new", new { kind = rKind, name, like = from }); await LoadFolders(); d.Close(); rName = r.name; rKey = ""; Render(); Toast($"The {rKind} {r.name} is ready. You can use it in Create right away."); }, "main", $"Makes the {rKind} and opens it here"), B("Cancel", () => d.Close())))).ShowDialog();
    }
    async Task RemoveRules()
    {
        if (!Dialog.Sure($"Remove the {rKind} {rName}? Its files move to the folder data\\removed. Pictures you made with it stay in the library.", "Remove")) return;
        await ruleSaving; await Api.Do("/api/rules/remove", new { kind = rKind, name = rName }); await LoadFolders(); rName = ""; rKey = ""; Render(); Toast("Removed.");
    }
    FrameworkElement SharedPage()
    {
        string prompt = rules.prompt, negative = rules.negative; var page = Col(12, Field("In every picture of this rating", Area(prompt, 7, v => prompt = v)), Soft("{prompt} marks the place of the character, the outfit and the pose. The words of the theme follow it."), Field("Must not be in the picture", Area(negative, 9, v => negative = v)), Soft("Words you put under Never in a group are added to this by themselves."),
            Bar(B("Save shared prompt", async () => { await Api.Do("/api/rules/shared", new { kind = "rating", name = rName, prompt, negative }); foreach (var k in forms.Keys.Where(k => k.StartsWith("make:")).ToList()) forms.Remove(k); rKey = ""; Render(); Toast("Saved. New pictures with this rating use it."); }, "main", "New pictures with this rating use it")));
        page.MaxWidth = 900; page.HorizontalAlignment = HorizontalAlignment.Left; return new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = page };
    }

    // ------------------------------------------------------------ how a character looks
    FrameworkElement LookPage()
    {
        if (rLook == null) return new Border { Padding = new Thickness(18), Child = Soft("There are no characters in this library yet.") };
        string text = rLook.look, who = rLook.name; var page = Col(12, H2(who), Soft($"From {rLook.theme}" + (string.IsNullOrEmpty(rLook.job) ? "" : ", " + rLook.job)), Field("How they look", Area(text, 6, v => text = v)),
            Soft("Hair, eyes, skin, build and lasting marks. No clothes, poses or expressions: if you type them, they are left out, because the theme decides those."),
            Bar(B("Save look", async () => { var r = await Api.Post<LookInfo>("/api/look", new { name = who, look = text }); foreach (var k in forms.Keys.Where(k => k.StartsWith("make:")).ToList()) forms.Remove(k); rKey = ""; Render(); Toast(r.@out.Count > 0 ? "Saved. Left out, because the theme decides it: " + string.Join(", ", r.@out) : "Saved. New pictures of this character use it."); }, "main", "New pictures of this character use it"), HelpButton("rules")));
        page.MaxWidth = 900; page.HorizontalAlignment = HorizontalAlignment.Left; return Scroll(page, 18);
    }

    // ------------------------------------------------------------ what comes out of it
    async Task Example()
    {
        if (rTheme == "" || rRating == "") return; int mine = ++exampleTurn; string who = rWho; var got = await Api.Get<RuleExample>($"/api/rules/example?theme={Api.Enc(rTheme)}&rating={Api.Enc(rRating)}&man={(rMan ? 1 : 0)}&seed={rSeed}&name={Api.Enc(who)}");
        if (mine != exampleTurn || View != "rules") return; shown = got; DrawTalk();
        foreach (var x in Under(ruleBoard).OfType<TextBlock>().Where(x => x.Tag is RuleTerm)) { var t = (RuleTerm)x.Tag; x.Text = t.level > 0 && got.shares.TryGetValue(t.text, out int n) ? n == 0 ? "<1%" : n + "%" : ""; }
    }
    void DrawTalk()
    {
        FrameworkElement part(string name, string text, string colour) => string.IsNullOrWhiteSpace(text) ? null : Col(3, T(name, "soft", 13), Prompt(text, colour));
        var rating = Pick(Same(Ratings), rRating, v => { if (v == rRating) return; rRating = v; Run(Example); }, "Rating of the example"); var theme = Pick(Same(Themes.Keys), rTheme, v => { if (v == rTheme) return; rTheme = v; Run(Example); }, "Theme of the example");
        ruleTalk.Content = Col(12, H2("Example"), Soft("What a prompt looks like with these rules."), rKind == "theme" ? null : Field("Theme", theme), rKind == "rating" ? null : Field("Rating", rating),
            rKind == "character" || rWho == "" ? null : Chosen(rWho, People.FirstOrDefault(p => p.name == rWho)?.theme ?? "", () => { var n = AskCharacter(rWho); if (n == null) return; rWho = n; bool man = People.First(p => p.name == n).man; if (man != rMan) { rMan = man; Render(); } else Run(Example); }),
            Bar(B("Another", async () => { rSeed++; await Example(); }, "", "Makes another example with the same rules"), B("Open in Create", () => { mTheme = rTheme; mRating = rRating; mVer = null; mGen = null; mPlace = null; mLabel = rWho == "" ? "new" : mLast = "p:" + rWho; mMan = rMan; mOutfit = "auto"; mGot = "auto:" + rSeed; Go("create"); }, "main", "Opens Create with exactly this example, ready to draw")),
            shown == null ? Soft("One moment...") : Col(12, part("The character", shown.look, "good"), part("Theme and rating: clothes, action, pose", shown.scene, "lemon"), part("Shared by every picture", shown.common.Replace("{prompt}", "..."), "text"), new Expander { Header = "Negative prompt", Content = Soft(shown.negative) }));
    }
}
