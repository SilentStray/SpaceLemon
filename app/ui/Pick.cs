using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using static U;

public class TagGroup { public string key, name; public bool one; public List<string> tags; }
/// A prompt in pieces. Every piece is a list of booru tags, each with or without an influence: (red hair:1.2)
public class Cut
{
    public List<string> look = new List<string>(), clothes = new List<string>(), pose = new List<string>(), actions = new List<string>(), special = new List<string>(), intimate = new List<string>(), always = new List<string>(); // always: what the theme and rating put in every picture. No box shows it, and it stays in the prompt
    public List<string> Of(string part) => part == "look" ? look : part == "pose" ? pose : part == "actions" ? actions : part == "clothes" ? clothes : part == "intimate" ? intimate : part == "always" ? always : special;
    public Cut Copy() => new Cut { look = look.ToList(), clothes = clothes.ToList(), pose = pose.ToList(), actions = actions.ToList(), special = special.ToList(), intimate = intimate.ToList(), always = always.ToList() };
    public string Text(bool close = true) => string.Join(", ", always.Concat(special).Concat(close ? intimate : new List<string>()).Concat(look).Concat(actions).Concat(pose).Concat(clothes));
}

/// A prompt as clickable tags: left-click for more influence, right-click for less, the cross takes a tag out, and typing adds tags.
/// "Edit as text" shows the words as they are, for sentences or markers such as {prompt}. Text reads and sets the whole prompt
public class TagPrompt : ContentControl
{
    readonly Action<string> changed; readonly string hint; readonly int rows; readonly bool help; List<string> have; bool asText; string raw;
    readonly ContentControl slot = new ContentControl { Focusable = false }; readonly Button toggle;
    public TagPrompt(string value, int rows, Action<string> changed, string hint, bool help)
    {
        this.changed = changed; this.hint = hint; this.rows = rows; this.help = help; Focusable = false; raw = value ?? ""; have = Studio.PromptWords(raw);
        toggle = new Button { Style = (Style)Application.Current.Resources["plain"], Padding = new Thickness(2, 0, 2, 0), HorizontalAlignment = HorizontalAlignment.Left, Cursor = Cursors.Hand };
        toggle.Click += (s, e) => { asText = !asText; Show(); };
        Content = new StackPanel { Children = { slot, toggle } }; Show();
    }
    public string Text { get => asText ? raw : string.Join(", ", have); set { raw = value ?? ""; have = Studio.PromptWords(raw); Show(); changed(raw); } }
    void Tell() { raw = string.Join(", ", have); changed(raw); }
    void Show()
    {
        toggle.Content = T(asText ? "Show as tags" : "Edit as text", "soft", 12); toggle.ToolTip = asText ? "Back to clickable tags" : "The prompt as plain text, for sentences or words such as {prompt}";
        if (asText) { var a = Area(raw, rows, v => { raw = v; have = Studio.PromptWords(v); changed(v); }, hint, help); AutomationProperties.SetName(a, AutomationProperties.GetName(this)); slot.Content = a; return; }
        var wrap = new WrapPanel(); TextBox type = null;
        void draw() { wrap.Children.Clear(); foreach (var x in have.ToList()) wrap.Children.Add(Studio.Chip(x, have, () => { draw(); Tell(); })); wrap.Children.Add(type); }
        void add() { var now = Studio.PromptWords(type.Text).Where(x => !have.Any(y => string.Equals(x, y, StringComparison.OrdinalIgnoreCase))).ToList(); type.Text = ""; if (now.Count == 0) return; have.AddRange(now); draw(); Tell(); type.Focus(); }
        type = Box("", v => { if (v.Contains(",") || v.Contains("\n")) Dispatcher.BeginInvoke(new Action(add)); }, have.Count == 0 && hint != "" ? hint : "Type a tag");
        type.MinWidth = 130; type.BorderThickness = new Thickness(0); type.Background = Brushes.Transparent; type.Padding = new Thickness(4); type.MinHeight = 0; type.Margin = new Thickness(0, 0, 6, 6); type.ToolTip = "Type a tag and press Enter, or a comma";
        if (help) TagHelp.Attach(type);
        type.KeyDown += (s, e) => { if (e.Key == Key.Enter && !TagHelp.Open) { e.Handled = true; add(); } };
        type.PreviewKeyDown += (s, e) => { if (e.Key == Key.Back && type.Text == "" && have.Count > 0) { e.Handled = true; have.RemoveAt(have.Count - 1); draw(); Tell(); } };
        type.LostKeyboardFocus += (s, e) => { if (type.Text.Trim() != "") add(); };
        draw();
        var box = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Padding = new Thickness(8, 8, 0, 2), MinHeight = Math.Max(44, rows * 26), Cursor = Cursors.IBeam,
            Child = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, MaxHeight = 260, Focusable = false, Content = wrap } };
        AutomationProperties.SetName(box, AutomationProperties.GetName(this)); box.MouseLeftButtonDown += (s, e) => { type.Focus(); e.Handled = true; };
        slot.Content = box;
    }
}

/// Choosing tags from lists instead of writing a prompt
partial class Studio
{
    static readonly Regex Weighted = new Regex(@"^\((.+):(\d*\.?\d+)\)$");
    static string Bare(string t) { var m = Weighted.Match(t); return m.Success ? m.Groups[1].Value : t; }
    static double Force(string t) { var m = Weighted.Match(t); return m.Success && double.TryParse(m.Groups[2].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : 1; }
    static string TagText(string t) => Bare(t).Replace("\\", "");
    const string Nudge = "Left-click: more influence. Right-click: less";
    public class Rivals { public List<string> ids = new List<string>(); }
    /// Finishing or saving a new character fixes how they look. Their other drafts with another look could
    /// never be saved, so they are discarded, after asking. Returns the ids discarded; null when cancelled
    internal async Task<HashSet<string>> Settle(IEnumerable<Job> going, string verb)
    {
        var drop = new HashSet<string>(); var names = new List<string>();
        foreach (var j in going.ToList())
        {
            if (drop.Contains(j.id) || names.Any(n => string.Equals(n, j.title, StringComparison.OrdinalIgnoreCase))) continue;
            var ids = (await Api.Get<Rivals>($"/api/jobs/{j.id}/rivals")).ids; if (ids.Count == 0) continue;
            names.Add(j.title); drop.UnionWith(ids);
        }
        if (drop.Count == 0) return drop;
        bool one = names.Count == 1; string who = one ? names[0] : string.Join(", ", names);
        if (!Dialog.Sure($"{verb} fixes how {who} {(one ? "looks" : "look")}: once a picture is saved, the look can't be changed any more. "
            + $"{(one ? names[0] + " has" : "They have")} {Many(drop.Count, "other draft")} with another look. {(drop.Count == 1 ? "It" : "They")} will be discarded. This can't be undone.", verb == "Saving" ? "Save and discard" : "Finish and discard")) return null;
        foreach (var id in drop) await Act(id, "discard");
        return drop;
    }
    /// The same tag with 0.1 more or less influence, between 0.5 and 1.5
    static string Stronger(string tag, int by) { if (tag.StartsWith("{")) return tag; double v = Math.Round(Math.Max(.5, Math.Min(1.5, Force(tag) + by * .1)), 1); return Math.Abs(v - 1) < .001 ? Bare(tag) : $"({Bare(tag)}:{v.ToString("0.0", CultureInfo.InvariantCulture)})"; }
    /// The tags of a prompt. A comma inside brackets stays: (white background, simple background:1.2) is one tag
    public static List<string> PromptWords(string text)
    {
        var out_ = new List<string>(); var now = new System.Text.StringBuilder(); int deep = 0;
        foreach (var ch in text ?? "")
        {
            if (ch == '(' || ch == '[' || ch == '{') deep++; else if ((ch == ')' || ch == ']' || ch == '}') && deep > 0) deep--;
            if ((ch == ',' || ch == '\n') && deep == 0) { if (now.ToString().Trim() != "") out_.Add(now.ToString().Trim()); now.Clear(); } else if (ch != '\r') now.Append(ch);
        }
        if (now.ToString().Trim() != "") out_.Add(now.ToString().Trim()); return out_;
    }
    public static FrameworkElement Chip(string tag, List<string> have, Action changed) => TagChip(tag, have, changed, false);
    /// A box for a prompt: its tags can be clicked. Same use as Area
    public static TagPrompt TagArea(string value, int rows, Action<string> changed, string hint = "", bool tags = true) => new TagPrompt(value, rows, changed, hint, tags);
    static List<string> Words(string text) => (text ?? "").Split(',', '\n').Select(x => x.Trim()).Where(x => x != "").ToList();
    static readonly string[] Who = { "adult woman", "adult man", "adult female", "adult male", "male focus" };
    static List<string> LookWords(string text) => Words(text).Where(x => !Who.Contains(Bare(x).ToLower())).ToList();
    static readonly Regex HairTag = new Regex(@"^bald$|\b(aqua|black|blonde|blue|brown|green|gr[ea]y|orange|pink|purple|red|white|silver|multicolored|two-tone|gradient|streaked|split-color)\b.*\bhair$", RegexOptions.IgnoreCase), EyeTag = new Regex(@"\beyes$|^heterochromia$", RegexOptions.IgnoreCase);
    /// What a look still needs before it can be drawn; "" when it is complete
    static string LookNeeds(IEnumerable<string> look) { var l = look.Select(Bare).ToList(); bool hair = l.Any(HairTag.IsMatch), eyes = l.Any(x => EyeTag.IsMatch(x) && x != "hair between eyes"); return hair && eyes ? "" : !hair && !eyes ? "a hair colour and an eye colour" : hair ? "an eye colour" : "a hair colour"; }

    readonly Dictionary<string, Cut> cuts = new Dictionary<string, Cut>(); readonly Dictionary<string, List<string>> mMine = new Dictionary<string, List<string>>(); // mMine: pieces that the person chose, which stay when the theme or outfit changes
    Dictionary<string, int> RandomTags = new Dictionary<string, int>(); // how many tags the random button gives, for each box
    static int MostTags(string part) => part == "pose" ? 2 : part == "actions" ? 3 : 6; // more poses work against each other
    int HowMany(string part) => Math.Min(MostTags(part), RandomTags.TryGetValue(part, out var n) ? n : part == "actions" ? 1 : part == "intimate" ? 2 : 3);
    public static bool Intimate(string rating) => rating == "nsfw+" || rating == "nsfw++"; // ratings with intimate details: R and 18+
    readonly Dictionary<string, string> lastDraw = new Dictionary<string, string>(); // what the random button filled in last: that may be replaced without asking
    Action formHint; // the name was changed: may the button be used?
    static string CutKey(string text, string theme, string rating, string garment) => $"{theme}|{rating}|{garment}|{text}";
    async Task<Cut> CutUp(string text, string theme, string rating, string garment = "")
    {
        string k = CutKey(text ?? "", theme ?? "", rating ?? "", garment); if (cuts.TryGetValue(k, out var c)) return c; if (cuts.Count > 300) cuts.Clear();
        return cuts[k] = await Api.Post<Cut>("/api/pieces", new { text = text ?? "", theme = theme ?? "", rating = rating ?? "", garment });
    }

    static readonly System.Text.RegularExpressions.Regex Fixed = new System.Text.RegularExpressions.Regex(@"\b(hair|eyes|skin)$|^(tan|bald)$", System.Text.RegularExpressions.RegexOptions.IgnoreCase); // of the look, only these can't be an extra: two hair colours work against each other
    /// The chosen tags of one piece, with a button that opens the lists. fixed_: they can only be read
    FrameworkElement TagField(string part, string name, List<string> have, Action changed, Func<(string theme, string rating, bool man)> of, string empty, bool fixed_ = false, object[] more = null, Func<bool> many = null)
    {
        var chips = new WrapPanel(); var box = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Padding = new Thickness(8, 8, 0, 2), Height = 118, Child = TagLines(chips) }; AutomationProperties.SetName(box, name);
        TextBox type = null; // the last thing in the box, and it stays when the tags are drawn again, so typing goes on
        void draw()
        {
            int keep = type == null ? 0 : 1, at = 0; chips.Children.RemoveRange(0, chips.Children.Count - keep);
            if (have.Count == 0) { var t = Soft(empty); t.Margin = new Thickness(2, 4, 6, 8); chips.Children.Insert(at++, t); }
            foreach (var x in have.ToList()) chips.Children.Insert(at++, TagChip(x, have, () => { draw(); changed(); }, fixed_));
        }
        draw(); if (fixed_) return box; void end() => Dispatcher.BeginInvoke(new Action(() => type.BringIntoView()), System.Windows.Threading.DispatcherPriority.Background);
        async Task add() // what was typed becomes tags at once; the ones that belong in another box are taken back
        {
            var now = Words(type.Text); type.Text = ""; now = now.Where(x => !have.Any(y => string.Equals(Bare(x), Bare(y), StringComparison.OrdinalIgnoreCase))).Distinct(StringComparer.OrdinalIgnoreCase).ToList(); if (now.Count == 0) return;
            have.AddRange(now); draw(); changed(); end();
            if (part == "intimate") // only what describes a part of the body
            {
                var ok = (await Api.Post<Named>("/api/pieces/intimate", new { text = string.Join(", ", now) })).names; var no = now.Where(x => !ok.Contains(x)).ToList(); foreach (var x in no) have.Remove(x);
                draw(); changed(); if (no.Count > 0) Toast($"\"{TagText(no[0])}\" is not an intimate detail. Describe a part of the body, such as wide hips."); return;
            }
            var looks = (await Api.Post<Cut>("/api/pieces", new { text = string.Join(", ", now), theme = "", rating = "", garment = "" })).look;
            var wrong = now.Where(x => looks.Any(y => string.Equals(Bare(x), Bare(y), StringComparison.OrdinalIgnoreCase)) && (part != "extras" || Fixed.IsMatch(Bare(x))) != (part == "look")).ToList();
            foreach (var x in wrong) have.Remove(x);
            if (part == "look" && !(many != null && many())) await OneEach(have, of); // a new hair colour takes the place of the old one
            draw(); changed();
            if (wrong.Count > 0) Toast(part == "look" ? $"\"{TagText(wrong[0])}\" doesn't say how somebody looks. Type it under Clothing, Pose or Actions." : $"\"{TagText(wrong[0])}\" says how somebody looks, so it belongs under How they look.");
        }
        type = Box("", v => { if (v.Contains(",") || v.Contains("\n")) Dispatcher.BeginInvoke(new Action(() => Run(add))); }, "Type a tag");
        type.MinWidth = 130; type.BorderThickness = new Thickness(0); type.Background = Brushes.Transparent; type.Padding = new Thickness(4, 4, 4, 4); type.MinHeight = 0; type.Margin = new Thickness(0, 0, 6, 6); type.ToolTip = "Type a tag and press Enter. Suggestions appear while you type"; AutomationProperties.SetName(type, "Type " + name.ToLower()); TagHelp.Attach(type);
        type.KeyDown += (s, e) => { if (e.Key == Key.Enter && !TagHelp.Open) { e.Handled = true; Run(add); } };
        type.PreviewKeyDown += (s, e) => { if (e.Key == Key.Back && type.Text == "" && have.Count > 0) { e.Handled = true; have.RemoveAt(have.Count - 1); draw(); changed(); } };
        type.LostKeyboardFocus += (s, e) => { if (type.Text.Trim() != "") Run(add); };
        box.Cursor = Cursors.IBeam; box.MouseLeftButtonDown += (s, e) => { type.Focus(); e.Handled = true; }; chips.Children.Add(type);
        var open = B(T("Choose"), async () => { var (theme, rating, man) = of(); await ChooseTags(part, name, have, () => { draw(); changed(); }, theme, rating, man, many != null && many()); }, "", "Opens the list of tags to choose from"); AutomationProperties.SetName(open, "Choose " + name.ToLower());
        return Col(8, box, Bar(open, more));
    }
    /// One chosen tag. A click sets its influence, the cross takes it away
    static FrameworkElement TagChip(string tag, List<string> have, Action changed, bool fixed_)
    {
        double force = Force(tag); var text = new StackPanel { Orientation = Orientation.Horizontal, Children = { T(TagText(tag), force < 1 ? "soft" : "text", 13) } };
        if (force != 1 || !fixed_) { var n = T(force.ToString("0.0", CultureInfo.InvariantCulture), force == 1 ? "soft" : "lemon", 11); n.Margin = new Thickness(6, 1, 0, 0); n.Width = 18; n.TextAlignment = TextAlignment.Center; if (force == 1) n.Opacity = .55; text.Children.Add(n); } // the number is always there, so the tag stays as wide as it is
        if (fixed_) { text.Margin = new Thickness(9, 4, 9, 5); return new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(6), Margin = new Thickness(0, 0, 6, 6), Child = text }; }
        void put(string now) { int i = have.IndexOf(tag); if (i < 0) return; if (now == null) have.RemoveAt(i); else have[i] = now; changed(); }
        var say = new Button { Content = text, Style = (Style)Application.Current.Resources["plain"], Padding = new Thickness(8, 4, 4, 5), Margin = new Thickness(0), ToolTip = Nudge + ". 1.0 is normal" }; AutomationProperties.SetName(say, "Tag " + TagText(tag));
        say.Click += (s, e) => put(Stronger(tag, 1)); say.MouseRightButtonUp += (s, e) => { e.Handled = true; put(Stronger(tag, -1)); };
        var cross = new Button { Content = T("\u00d7", "soft", 15), Style = (Style)Application.Current.Resources["plain"], Padding = new Thickness(5, 1, 8, 3), Margin = new Thickness(0), ToolTip = "Take this tag out" }; AutomationProperties.SetName(cross, "Take out " + TagText(tag)); cross.Click += (s, e) => put(null);
        return new Border { Background = Brush("panel"), BorderBrush = Brush(force != 1 ? "lemon" : "line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(6), Margin = new Thickness(0, 0, 6, 6), Child = new StackPanel { Orientation = Orientation.Horizontal, Children = { say, cross } } };
    }
    /// All tags of one piece in groups, and a search through the booru tags that belong to it
    async Task ChooseTags(string part, string title, List<string> have, Action changed, string theme, string rating, bool man, bool many = false)
    {
        // many: several tags of a "one" group may be chosen, such as hair colours to share out
        var groups = (await Api.Get<Dictionary<string, List<TagGroup>>>($"/api/choices?theme={Api.Enc(theme ?? "")}&rating={Api.Enc(rating ?? "")}&man={(man ? 1 : 0)}"))[part == "extras" ? "special" : part]; int turn = 0;
        new Dialog(title, d =>
        {
            var tiles = new List<(string tag, Button b)>(); var board = new StackPanel(); var mine = new WrapPanel(); var all = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Height = Math.Max(240, Math.Min(500, ActualHeight * .5)), Content = board };
            bool same(string a, string b) => string.Equals(Bare(a), b, StringComparison.OrdinalIgnoreCase);
            void paint()
            {
                foreach (var (t, b) in tiles) { var w = have.FirstOrDefault(y => same(y, t)); bool x = w != null; double f = x ? Force(w) : 1; var tx = (TextBlock)b.Content; tx.Text = TagText(t) + (x && f != 1 ? "  " + f.ToString("0.0", CultureInfo.InvariantCulture) : ""); b.Background = Brush(x ? "lemon" : "raise"); tx.Foreground = Brush(x ? "dark" : "text"); AutomationProperties.SetItemStatus(b, x ? "on" : ""); }
                mine.Children.Clear(); if (have.Count == 0) { var none = Soft("Nothing chosen yet. Click the tags you want."); none.Margin = new Thickness(0, 4, 0, 10); mine.Children.Add(none); }
                foreach (var x in have.ToList()) mine.Children.Add(TagChip(x, have, () => { paint(); changed(); }, false));
            }
            Button tile(string t, TagGroup g)
            {
                int at() => have.FindIndex(x => same(x, t)); void after() { paint(); changed(); }
                var b = B(T(TagText(t), "text", 13), () =>
                {
                    int i = at(); if (i >= 0) have[i] = Stronger(have[i], 1); // chosen already: more influence
                    else { if (g != null && g.one && !many) have.RemoveAll(x => g.tags.Any(y => same(x, y))); have.Add(t); }
                    after();
                }, "", (g != null && g.one && !many ? "One of these at a time. " : "") + "Click to choose it. Once chosen: " + Nudge.ToLower()); b.Padding = new Thickness(9, 4, 9, 5); b.Margin = new Thickness(0, 0, 6, 6); AutomationProperties.SetName(b, TagText(t)); var wide = T(TagText(t) + "  0.8", "text", 13); wide.FontFamily = FontFamily; wide.Measure(new Size(999, 99)); b.Width = Math.Ceiling(wide.DesiredSize.Width) + 22; tiles.Add((t, b));
                b.MouseRightButtonUp += (s, e) => { int i = at(); if (i < 0) return; e.Handled = true; have[i] = Stronger(have[i], -1); after(); };
                return b;
            }
            void group(string name, IEnumerable<string> tags, TagGroup g) { var w = new WrapPanel { Margin = new Thickness(0, 6, 0, 10) }; foreach (var t in tags) w.Children.Add(tile(t, g)); board.Children.Add(T(name, "text", 14, true)); board.Children.Add(w); }
            void everything() { tiles.Clear(); board.Children.Clear(); foreach (var g in groups) group(g.name + (g.one && !many ? " (one)" : ""), g.tags, g); paint(); }
            async Task search(string q)
            {
                int me = ++turn; if (q.Length < 2) { everything(); return; } await Task.Delay(160); if (me != turn) return;
                var more = await Api.Get<List<TagRow>>($"/api/choices/find?part={part}&q={Api.Enc(q)}"); if (me != turn) return;
                tiles.Clear(); board.Children.Clear(); var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase); foreach (var g in groups) { var hit = g.tags.Where(t => TagText(t).IndexOf(q, StringComparison.OrdinalIgnoreCase) >= 0 && seen.Add(TagText(t))).ToList(); if (hit.Count > 0) group(g.name, hit, g); }
                var rest = more.Select(x => x.tag).Where(seen.Add).Select(t => t.Replace("(", "\\(").Replace(")", "\\)")).ToList(); if (rest.Count > 0) group("More booru tags, the most used first", rest, null);
                if (board.Children.Count == 0) board.Children.Add(Soft("No tag found. Try another or a shorter word.")); paint();
            }
            var find = Box("", v => Run(() => search(v.Trim())), "Search all tags"); find.Loaded += (s, e) => find.Focus(); AutomationProperties.SetName(find, "Search all tags"); everything();
            return Col(12, find, all, Col(4, T("Chosen", "text", 14, true), Soft("Left-click a chosen tag for more influence, right-click for less. The cross takes it out."), mine), Bar(B("Done", () => d.Close(), "main", "Closes the list. What you chose is already in the form")));
        }, 820).ShowDialog();
    }

    /// The prompt of a draft, in the same pieces. redo[j.id] has the new prompt
    FrameworkElement DraftPieces(Job j)
    {
        bool saved = People.Any(p => plain(p.name) == plain(j.title)) || !string.IsNullOrEmpty(j.old) || j.kind == "wall", man = IsMan(j.prompt); var inside = new ContentControl { Focusable = false, MinHeight = 420 };
        async Task fill()
        {
            if (inside.Content != null) return; var c = (await CutUp(redo.TryGetValue(j.id, out var t) ? t : j.prompt, j.theme, j.rating, j.garment ?? "")).Copy(); void put() => redo[j.id] = (man ? "adult man, male focus, " : "adult woman, ") + c.Text(); (string, string, bool) of() => (j.theme, j.rating, man);
            inside.Content = Col(8, saved ? null : Field("Look", TagField("look", "Look", c.look, put, of, "Nothing chosen")), Pieces(c, x => put(), of), Soft("Press Regenerate to draw it with these tags."));
        }
        Run(fill); return inside;
    }
    Cut formCut; int refit; // the tags that are in the form now
    /// Another rating or theme: what is filled in under Pose and Actions becomes something that fits it. What is empty stays empty
    async Task Refit(string rating)
    {
        int me = ++refit; var c = formCut; if (c == null) return; bool man = mLabel == "new" ? mMan : People.Any(p => "p:" + p.name == mLabel && p.man); var now = new Dictionary<string, List<string>>();
        foreach (var part in new[] { "actions", "pose", "intimate" }) // the pose after the action, so that they go together
        {
            var have = c.Of(part); if (part == "intimate" && !Intimate(rating)) continue; if (have.Count == 0 || part == "pose" && mOutfit == "auto" && !mMine.ContainsKey("pose")) continue; // a pose the app suggested changes along with the outfit
            try { now[part] = (await Api.Post<Named>("/api/pieces/random", new { part, theme = mTheme, rating, man, many = have.Count, now = string.Join(", ", have), others = string.Join(", ", c.Of("clothes").Concat(now.Values.SelectMany(x => x))) })).names; }
            catch (Problem) { now[part] = new List<string>(); } // this theme and rating have no words for it
        }
        if (me != refit || c != formCut) return;
        if (mOutfit != "auto") foreach (var part in new[] { "actions", "pose", "intimate" }) if (!now.ContainsKey(part)) mMine[part] = new List<string>(); // empty there, and it stays so
        foreach (var x in now) { mMine[x.Key] = x.Value; lastDraw[x.Key] = string.Join(", ", x.Value); }
    }
    /// What the person wants worn. It goes together with the clothes of the theme, and the line below says what comes out
    FrameworkElement ClothingField(Cut c, List<string> mine, Action changed, Func<(string theme, string rating, bool man)> of, bool pic)
    {
        var says = Soft(""); says.MinHeight = 36; AutomationProperties.SetName(says, "Wears"); int turn = 0;
        async Task show()
        {
            int me = ++turn; var (theme, rating, man) = of(); var all = pic ? mine.ToList() : mine.Count == 0 ? c.clothes.ToList() : (await Api.Post<Named>("/api/pieces/worn", new { text = string.Join(", ", c.clothes), mine = string.Join(", ", mine), theme, rating, man })).names;
            if (me == turn) says.Text = pic ? "Wears the outfit of the reference picture" + (all.Count == 0 ? "." : ", with: " + string.Join(", ", all.Select(TagText))) : all.Count == 0 ? "Wears: nothing chosen" : "Wears: " + string.Join(", ", all.Select(TagText));
        }
        Run(show); return Col(6, TagField("clothes", "Clothing", mine, () => { changed(); Run(show); }, of, "The theme decides"), says);
    }
    /// What the body of the character is like, for R and 18+ only. It is saved with them. A new character ("+") starts in PG, so theirs is kept for later
    FrameworkElement IntimateField(List<string> have, Action changed, Func<(string theme, string rating, bool man)> of, bool fresh)
    {
        Func<(string theme, string rating, bool man)> at = fresh ? () => { var (t, _, m) = of(); return (t, "+", m); } : of; var f = new ContentControl { Focusable = false }; string drawn = null;
        async Task roll()
        {
            if (have.Count > 0 && string.Join(", ", have) != drawn && !Dialog.Sure("Replace the intimate details?", "Replace")) return;
            var (theme, rating, man) = at(); var got = (await Api.Post<Named>("/api/pieces/random", new { part = "intimate", theme, rating, man, many = HowMany("intimate"), now = string.Join(", ", have), others = "" })).names;
            have.Clear(); have.AddRange(got); drawn = string.Join(", ", have); changed(); f.Content = field();
        }
        FrameworkElement much()
        {
            var n = Pick(Enumerable.Range(1, MostTags("intimate")).Select(x => (x.ToString(), x == 1 ? "1 tag" : x + " tags")), HowMany("intimate").ToString(), v => { RandomTags["intimate"] = int.Parse(v); Run(() => Api.Do("/api/option", new { key = "tags", part = "intimate", value = int.Parse(v) })); }, "How many random tags, intimate details");
            n.Width = 92; n.ToolTip = "How many tags the random button gives"; return n;
        }
        FrameworkElement field() => TagField("intimate", "Intimate details", have, changed, at, fresh ? "Picked at random" : "None", false, new object[] { B("Random intimate details", roll, "", "Picks intimate details that fit the theme and rating. Press it again for others"), much() });
        f.Content = field(); return f;
    }
    /// Pose and actions. Special attributes have no box: the theme and rating bring their own, and what a prompt has of them stays in it. from: the number of the first heading
    FrameworkElement Pieces(Cut c, Action<string> changed, Func<(string, string, bool)> of, int from = 0, bool two = false)
    {
        FrameworkElement one(int i, string part, string name, string tip, string empty, string random, string about)
        {
            var have = c.Of(part); var f = new ContentControl { Focusable = false }; bool own = from > 0 && mMine.TryGetValue(part, out var was) && was.Count > 0 && string.Join(", ", was) != (lastDraw.TryGetValue(part, out var l) ? l : null);
            async Task roll()
            {
                if (own && have.Count > 0 && !Dialog.Sure($"Replace what you chose under {name}?", "Replace")) return;
                var (theme, rating, man) = of(); var got = (await Api.Post<Named>("/api/pieces/random", new { part, theme, rating, man, many = HowMany(part), now = string.Join(", ", have), others = string.Join(", ", new[] { "clothes", "pose", "actions", "special", "intimate" }.Where(p => p != part).SelectMany(p => c.Of(p))) })).names;
                have.Clear(); have.AddRange(got); own = false; lastDraw[part] = string.Join(", ", have); changed(part); f.Content = field();
            }
            FrameworkElement much()
            {
                var n = Pick(Enumerable.Range(1, MostTags(part)).Select(x => (x.ToString(), x == 1 ? "1 tag" : x + " tags")), HowMany(part).ToString(), v => { RandomTags[part] = int.Parse(v); Run(() => Api.Do("/api/option", new { key = "tags", part, value = int.Parse(v) })); }, "How many random tags, " + name.ToLower());
                n.Width = 92; n.ToolTip = "How many tags the random button gives"; return n;
            }
            FrameworkElement field() => TagField(part, name, have, () => { own = true; changed(part); }, of, empty, false, new object[] { B(random, roll, "", about + " that fit the theme and rating. Press it again for others"), much() });
            f.Content = field(); return from == 0 ? Field(name, f, tip) : Col(6, H3($"{from + i - (two ? 2 : 0)}. {name}"), Soft(tip), f);
        }
        return Col(10, two ? null : one(0, "pose", "Pose", "How the body and arms are placed, where we look from, and the expression.", "The app decides", "Random pose", "Picks tags for the pose"), two ? null : one(1, "actions", "Actions", "What the character is doing. One or two work best.", "Nothing in particular", "Random action", "Picks actions"));
    }
}
