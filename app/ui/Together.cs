// Drawing styles, another outfit on a finished picture, the character card, and two characters in one scene.
using System; using System.Collections.Generic; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using static U;

public class StyleRow { public string id, name, about; }
public class Duo { public string f, name, act; }
public class CardWords { public string name, line, profile; }

partial class Studio
{
    List<StyleRow> styles = new List<StyleRow>(); List<ThemeRow> together = new List<ThemeRow>(); string mStyle = ""; Duo mDuo; string duoOwn = "";
    async Task LoadStyles() { if (styles.Count == 0) styles = await Api.Get<List<StyleRow>>("/api/styles"); if (together.Count == 0) together = await Api.Get<List<ThemeRow>>("/api/together"); }
    string StyleName(string id) => string.IsNullOrEmpty(id) ? "Standard" : styles.FirstOrDefault(x => x.id == id)?.name ?? "Standard";
    static string StyleUrl(string id) => "/img/style/" + (string.IsNullOrEmpty(id) ? "none" : id);
    /// The line under the name of a tile: theme, rating, style and who else is there
    string TileLine(Job j) => $"{j.theme}, {Rated(j.rating)}" + (string.IsNullOrEmpty(j.style) ? "" : ", " + StyleName(j.style)) + (j.duo == null ? "" : ", with " + j.duo.name) + (j.group == null ? "" : j.group.Count == 2 ? ", with " + j.group[1].name : $", with {j.group.Count - 1} others");

    // ------------------------------------------------------------ styles
    FrameworkElement StyleField()
    {
        var box = new ContentControl { Focusable = false };
        void draw()
        {
            var row = styles.FirstOrDefault(x => x.id == mStyle); var pic = Pics.Show(StyleUrl(mStyle), 120, 58, StyleName(mStyle)); pic.Width = 42; pic.Margin = new Thickness(0, 0, 10, 0); DockPanel.SetDock(pic, Dock.Left);
            var about = One(row?.about ?? "The usual clean anime look of the app", "soft", 13); var text = Col(1, T(StyleName(mStyle), "text", 15, true), about); text.VerticalAlignment = VerticalAlignment.Center;
            var b = B(new DockPanel { Children = { pic, text } }, () => { var x = AskStyle(mStyle); if (x == null || x == mStyle) return; mStyle = x; draw(); }, "card", "Shows all styles, with an example of each"); b.HorizontalContentAlignment = HorizontalAlignment.Stretch; b.Background = Brush("raise"); b.Height = 74; AutomationProperties.SetName(b, "Choose a style"); box.Content = b;
        }
        draw(); return Field("Style", box, "How the picture is drawn. The character, the outfit and the pose stay the same. The style is kept with the picture, so new versions have it too.");
    }
    /// All styles with an example. null: cancelled
    string AskStyle(string now)
    {
        string got = null; new Dialog("Choose a style", d =>
        {
            var w = new WrapPanel(); foreach (var y in new[] { new StyleRow { id = "", name = "Standard", about = "The usual clean anime look of the app" } }.Concat(styles))
            {
                var x = y; bool no = x.id == "chibi" && (mLabel == "several" || mLabel == "fresh" ? mRatings.Any(r => r != "sfw") : mRating != "sfw"); var name = T(x.name, "text", 13, true); name.TextAlignment = TextAlignment.Center; name.Margin = new Thickness(0, 5, 0, 0);
                var pic = Pics.Show(StyleUrl(x.id), 260, 168, x.name); pic.HorizontalAlignment = HorizontalAlignment.Center; var b = B(Col(0, pic, name), () => { got = x.id; d.Close(); }, "card", no ? "Chibi is only for PG pictures. Choose the rating PG first" : x.about, !no);
                ToolTipService.SetShowOnDisabled(b, true); b.Width = 138; b.Height = 212; b.Margin = new Thickness(0, 0, 8, 8); if (x.id == now) b.BorderBrush = Brush("lemon"); AutomationProperties.SetName(b, "Style " + x.name); w.Children.Add(b);
            }
            return Col(12, Soft("All examples show the same character. Your own character, outfit and pose stay as you chose them."), w, Bar(B("Cancel", () => d.Close())));
        }, 930).ShowDialog(); return got;
    }
    /// Chibi is for PG only: another rating goes back to the standard style
    void StyleFits(string rating) { if (mStyle != "chibi" || rating == "sfw") return; mStyle = ""; Toast("Chibi is only for PG pictures, so the style is Standard again."); }

    // ------------------------------------------------------------ another outfit
    string dressWords = "", dressGarment = "", dressCount = "2";
    async Task DressDialog(string f)
    {
        var x = Item(f); if (x == null) return; await LoadGarments(); bool man = IsMan((await PromptOf(f)).prompt); string theme = Themes.ContainsKey(x.theme) ? x.theme : Themes.Keys.FirstOrDefault() ?? ""; if (garments.All(g => g.id != dressGarment)) { dressGarment = ""; dressWords = ""; }
        new Dialog("Change the outfit", d =>
        {
            TagPrompt words = null; var side = new ContentControl { Focusable = false }; Button go = null; var shown = new Border { Width = 96, Height = 128, CornerRadius = new CornerRadius(8), Background = Brush("raise"), Margin = new Thickness(0, 0, 12, 0) }; DockPanel.SetDock(shown, Dock.Left);
            void show() { var g = garments.FirstOrDefault(y => y.id == dressGarment); shown.Child = g == null ? null : Pics.Show(GarmentUrl(g.id), 200, 120, g.name); if (go != null) go.IsEnabled = Ready && dressWords.Trim() != ""; }
            var saved = Pick(new[] { ("", "None: use the words below") }.Concat(garments.Select(g => (g.id, g.name))), dressGarment, v => { dressGarment = v; var g = garments.FirstOrDefault(y => y.id == v); if (g != null) words.Text = g.words; show(); }, "Saved outfit");
            words = TagArea(dressWords, 4, v => { dressWords = v; show(); }, "For example: red kimono, gold obi, black haori, sandals", false); AutomationProperties.SetName(words, "The new outfit in words");
            var invent = B("Invent an outfit", async () => { var w = (await Api.Get<Garment>($"/api/wardrobe/invent?theme={Api.Enc(theme)}&man={(man ? 1 : 0)}&seed={Guid.NewGuid():N}")).words; saved.SelectedIndex = 0; words.Text = w; }, "", "Fills in an outfit that fits the theme. Press it again for another one. You can change the words");
            var many = Pick(Enumerable.Range(1, 4).Select(n => (n.ToString(), n == 1 ? "1 try" : n + " tries")), dressCount, v => dressCount = v, "How many tries"); many.Width = 110; many.HorizontalAlignment = HorizontalAlignment.Left;
            go = B(T("Change outfit", "dark", 14, true), async () => { await Api.Post<Started>("/api/dress", new { f, words = dressWords, garment = dressGarment, count = int.Parse(dressCount) }); d.Close(); await Poll(); Render(); Toast("The new outfit is being drawn. The tries come under Image Generation in Create.", "Open Create", () => { Go("create"); return Task.CompletedTask; }); }, "main", "Draws the new clothes on this picture");
            var pic = Pics.Show(Thumb(f), 240, 260, x.name); pic.Width = 190; pic.Margin = new Thickness(0, 0, 16, 0); pic.VerticalAlignment = VerticalAlignment.Top; DockPanel.SetDock(pic, Dock.Left);
            var form = Col(12, Soft("Only the clothes are drawn again. The face, the hair and the pose stay. This picture stays too: the new one is saved beside it."),
                new DockPanel { Children = { shown, Col(12, Field("Saved outfit", saved, "The outfits from the Outfits tab. The app follows their picture and their words"), Field("Ideas from a theme", Join(Pick(Same(Themes.Keys), theme, v => theme = v, "Ideas from a theme"), invent))) } },
                Field("What it looks like", words, "Short words separated by commas, with colours. Name the top, what is below and the shoes for the best result."), Line("How many", many, "Each try is a little different. Keep the one you like best."), Bar(go, B("Cancel", () => d.Close())));
            show(); return new DockPanel { Children = { pic, form } };
        }, 760).ShowDialog();
    }

    // ------------------------------------------------------------ the character card
    /// The words on a card. job: one that is there already gets other words, without drawing again
    async Task CardDialog(string f, Job job = null)
    {
        var w = await Api.Get<CardWords>(job == null ? "/api/card?f=" + Api.Enc(f) : "/api/card?id=" + job.id);
        new Dialog("Character card", d => Col(12, Soft(job == null ? "One page with this character from the front, the side and the back, four expressions, their colours and a short profile. Good for showing to others: the card itself is always PG." : "Only the words change. The drawings stay."),
            Row(Field("Name", Box(w.name, v => w.name = v, "", 40)), Field("Line beside the name", Box(w.line, v => w.line = v, "For example: Knight of the northern gate", 60))),
            Field("Profile", Area(w.profile, 7, v => w.profile = v, "", false), "What stands before a colon is printed bold. Write anything you like, such as:  Likes: rainy days"),
            Bar(B(T(job == null ? "Make the card" : "Save", "dark", 14, true), async () =>
            {
                await Api.Post<Started>("/api/card", new { id = job?.id ?? "", f = f ?? "", w.name, w.line, w.profile }); d.Close(); await Poll(); if (job != null) DrawJobs(); else { Render(); Toast("The card is being made. It comes under Image Generation in Create.", "Open Create", () => { Go("create"); return Task.CompletedTask; }); }
            }, "main", job == null ? "Takes about a minute" : "Puts these words on the card", job != null || Ready), B("Cancel", () => d.Close()))), 640).ShowDialog();
    }
    async Task SaveCard(Job j) { var r = await Api.Post<Saved>($"/api/jobs/{j.id}/keep", new { }); await Poll(); DrawJobs(); Toast("Saved in the folder Character cards.", "Show file", () => Api.Do("/api/card/show", new { r.card })); }
    Border CardTile(Job j, Func<Job, Task> drop) => Tile(j.id + j.Live, One(j.title, "text", 14, true), "Character card", j.Live ? (StackPanel)Progress(j) : j.status == "failed" ? Failed(j, TilePic, B("Try again", async () => { await Redraw(j); await Poll(); DrawJobs(); }, "main"), B("Discard", () => drop(j)))
        : Inside(Look(Draft(j), "Character card of " + j.title), TilePic, Warned(j, "Finished. Save it to keep it."), B("Save card", () => SaveCard(j), "main", "Saves it as a picture in the folder Character cards"),
            Icons(B("Retry", async () => { await Again(j); DrawJobs(); }, "", "Draws all pictures of this card again, with a new seed"), B("Change the words", () => CardDialog(null, j), "", "Another name, line or profile. The drawings stay"), null, null, null, B("Discard", () => drop(j)))));

    // ------------------------------------------------------------ a group: finished pictures together in one
    readonly List<string> tOn = new List<string>(); string tMany = "1", tSeed = "";
    void GroupOn(List<Duo> who) { tOn.Clear(); tOn.AddRange(who.Select(x => x.f).Where(f => Item(f) != null)); mLabel = "group"; mDuo = null; }
    /// The selected pictures of Characters, all in one picture
    void TogetherFrom(List<string> files)
    {
        files = files.Where(f => Item(f) != null).ToList(); if (files.Count < 2) return;
        new Dialog("Put together in one picture", d => Col(14, Faces(files, null), T($"{files.Count} pictures, together in one. The app draws a scene and paints everybody into it, with their own look, clothes and pose. What should it be?"),
            Bar(B("Scene", () => { d.Close(); Into("scene"); tOn.Clear(); tOn.AddRange(files); mGen = null; mVer = null; mLabel = "group"; Go("scene"); }, "main", "Opens Scene: a picture to share or print, saved in Characters"), B(T("Wallpaper"), () => { d.Close(); WallFrom(files, true); }, "", "Opens Wallpaper: a picture in the exact size of a screen, saved with your wallpapers"), B("Cancel", () => d.Close()))), 600).ShowDialog();
    }
    /// Small pictures in a row. off: what a click does
    WrapPanel Faces(List<string> files, Action<string> off) => Bar(files.Select(f => { var b = B(Pics.Show(Thumb(f), 200, 72, NameOf(f)), () => { if (off == null) Whole(Full(f), NameOf(f)); else off(f); }, "card", off == null ? NameOf(f) : $"{NameOf(f)}. Click to take them out"); AutomationProperties.SetName(b, NameOf(f)); return (UIElement)b; }).ToArray());
    void GroupForm()
    {
        tOn.RemoveAll(f => Item(f) == null); var themes = tOn.Select(f => Item(f).theme).Distinct().ToArray(); bool right = tOn.Count >= 2 && tOn.Count <= 12;
        async Task add() { if (tOn.Count >= 12) throw new Problem("Twelve is the most."); var f = await PickSticker("Choose a character for the group"); if (f == null) return; if (tOn.Contains(f)) throw new Problem("This picture is in the group already."); tOn.Add(f); Render(); }
        var go = B("Generate", async () =>
        {
            await Api.Post<NewJobs>("/api/wallpapers", new { files = tOn, together = true, into = "scene", shape = Shape == "portrait" ? "portrait" : "landscape", scene = SceneText(), light = Light, shot = Shot, count = (int)Read(tMany, "How many", 1, 10), seed = tSeed }); await Poll(); DrawJobs();
        }, "main", "Draws the scene and paints everybody into it", Ready && right);
        var people = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Padding = new Thickness(8), MinHeight = 104, Child = tOn.Count == 0 ? (UIElement)Soft("Nobody yet. Press Add, or select pictures in Characters and press Put together in one picture.") : Faces(tOn, f => { tOn.Remove(f); Render(); }) };
        Put(Keep(Col(10, Col(4, Join(H2("Scene"), HelpButton("scene")), Soft("Your characters in a place, drawn together with a background.")), Tabs("group", v => { if (v == "group") return; mGen = null; mVer = null; mLabel = v == "one" ? mLast : v; Render(); }, ("one", "One character", "One of your characters in a scene"), ("several", "Multi", "Many scenes in one go"), ("group", "Group", "Two to twelve of your characters together in one picture")),
            H3("1. Choose who is in it"), Soft("Two to twelve pictures without a background. Everybody keeps their look, clothes and pose."), people, Bar(B(T("Add a character"), add, "", "Adds a picture from Characters"), B("Clear", () => { tOn.Clear(); Render(); }, "", "Takes everybody out of the group", tOn.Count > 0)),
            H3("2. Choose a background"), BackField(themes), H3("3. Choose the picture"), Field("Orientation", Pick(new[] { ("landscape", "Landscape (wide)"), ("portrait", "Portrait (upright)") }, Shape == "portrait" ? "portrait" : "landscape", v => Shape = v, "Orientation of the picture"), "Wide suits most groups. In an upright picture they stand in more rows."),
            Row(Field("How many", Box(tMany, v => tMany = v)), Field("Seed", Box(tSeed, v => tSeed = v, "Random"), "The same seed and words give the same picture")), Soft(right ? $"{tOn.Count} characters in one picture." : tOn.Count < 2 ? "Choose at least two characters." : "Twelve characters is the most."), Bar(go)), "scene:group"), 400, jobsBox, null, 0, true); DrawJobs();
    }

    // ------------------------------------------------------------ two characters in one scene
    FrameworkElement DuoField(string who)
    {
        async Task choose()
        {
            var f = await PickSticker("Choose the second character. They wear what they have on in the picture"); if (f == null) return; if (plain(NameOf(f)) == plain(who)) throw new Problem("Choose somebody else as the second character.");
            mDuo = new Duo { f = f, name = NameOf(f), act = mDuo?.act ?? together.FirstOrDefault()?.prompt ?? "" }; Render();
        }
        if (mDuo != null && Item(mDuo.f) == null) mDuo = null;
        if (mDuo == null) { var add = B(T("Add a second character"), choose, "", "Friends, rivals or a couple: two of your characters in one picture"); return Field("Second character (optional)", Bar(add), "The first one stands on the left, the second one on the right."); }
        var known = together.FirstOrDefault(x => x.prompt == mDuo.act); if (known == null && duoOwn == "") duoOwn = mDuo.act; var own = Box(duoOwn, v => { duoOwn = v; mDuo.act = v; }, "For example: playing chess, table, looking at another", 200); AutomationProperties.SetName(own, "What they do, in words"); own.Visibility = known == null ? Visibility.Visible : Visibility.Collapsed;
        var act = Pick(together.Select(x => (x.name, x.name)).Concat(new[] { ("own", "Write my own") }), known?.name ?? "own", v => { mDuo.act = v == "own" ? duoOwn : together.First(x => x.name == v).prompt; own.Visibility = v == "own" ? Visibility.Visible : Visibility.Collapsed; }, "What they do together");
        var pic = Pics.Show(Thumb(mDuo.f), 160, 84, mDuo.name); pic.Width = 58; var face = B(pic, () => Whole(Full(mDuo.f), mDuo.name), "card", "Show the whole picture"); face.Margin = new Thickness(0, 0, 10, 0); DockPanel.SetDock(face, Dock.Left);
        return Field("Second character", new DockPanel { Children = { face, Col(8, Join(One(mDuo.name, "text", 15, true), B("Choose somebody else", choose, "", "Another character, or another picture of this one with other clothes"), B("No second character", () => { mDuo = null; Render(); }, "", "Back to one character")), act, own) } }, "The first one stands on the left, the second one on the right. The second one wears what they have on in the picture you choose.");
    }
}
