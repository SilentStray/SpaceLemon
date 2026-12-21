// The Outfits screen: outfits by themselves, to dress any character in. And the reference picture in Create.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using static U;

public class Garment { public string id, name, words; public double t; }
public class RefPick { public string id, use = "clothes", strength = "normal", words = "", f = ""; }
public class RefTags { public bool ready, man; public List<string> look, clothes, pose, actions, special; }

partial class Studio
{
    List<Garment> garments = new List<Garment>(); readonly HashSet<string> mSuits = new HashSet<string> { "" }; bool mTurns; /* Multi: the ticked outfits, "" is automatic */ string gWear = "", gWords = "", gName = "", gTheme = "", gCount = "1", gFind = ""; bool gMan; RefPick gRef; readonly ContentControl wearBox = new ContentControl { Focusable = false };
    static string GarmentUrl(string id) => "/img/wardrobe/" + id;

    async Task LoadGarments() { garments = await Api.Get<List<Garment>>("/api/wardrobe"); if (garments.All(x => x.id != gWear)) gWear = ""; mSuits.IntersectWith(garments.Select(x => x.id).Concat(new[] { "" })); }

    async Task<Action> WearView()
    {
        await LoadGarments(); if (!Themes.ContainsKey(gTheme)) gTheme = Themes.ContainsKey(mTheme ?? "") ? mTheme : Themes.Keys.FirstOrDefault() ?? "";
        return () =>
        {
            var words = Area(gWords, 5, v => gWords = v, "For example: red kimono, gold obi, black haori, sandals", false);
            var invent = B("Invent an outfit", async () => words.Text = (await Api.Get<Garment>($"/api/wardrobe/invent?theme={Api.Enc(gTheme)}&man={(gMan ? 1 : 0)}&seed={Guid.NewGuid():N}")).words, "", "Fills in an outfit that fits the theme. Press it again for another one. You can change the words");
            var many = Box(gCount, v => gCount = v); many.Width = 60; many.HorizontalAlignment = HorizontalAlignment.Left; AutomationProperties.SetName(many, "How many drawings");
            Put(Keep(Col(12, H2("Make outfits"), Soft("Make an outfit here, then dress any character in it."),
                H3("1. Describe it"), Field("Ideas from a theme", Join(Pick(Same(Themes.Keys), gTheme, v => gTheme = v, "Ideas from a theme"), invent)), Tabs(gMan ? "man" : "woman", v => { gMan = v == "man"; Render(); }, ("woman", "For women", "Invents outfits from the women's words of the theme"), ("man", "For men", "Invents outfits from the men's words of the theme")),
                Field("What it looks like", words, "Short words separated by commas, with colours: red kimono, gold obi. These words also go into the prompt of everybody who wears it."),
                H3("2. Draw it"), Field("Name", Box(gName, v => gName = v, "Empty: named after the first words", 60)), Line("Drawings", many, "How many to make in one go. Keep the one you like best."),
                Bar(Fit(B(Ready ? "Draw outfit" : "Engine is starting", async () =>
                {
                    await Api.Post<NewJobs>("/api/wardrobe/make", new { words = gWords, name = gName, count = (int)Read(gCount, "Drawings", 1, 8) }); await Poll(); DrawWear();
                }, "main", "Draws the outfit with nobody in it", Ready), "Draw outfit", "Engine is starting"), HelpButton("wear"))), "wear"), 400, wearBox, null, 0, true);
            DrawWear();
        };
    }

    void DrawWear()
    {
        var mine = Jobs.Where(j => j.kind == "wear").Reverse().ToList(); var loose = mine.Where(j => !j.Live).ToList(); async Task after() { await Poll(); DrawWear(); }
        Border card(params object[] inside) => new Border { Width = 264, Margin = new Thickness(0, 0, 12, 12), VerticalAlignment = VerticalAlignment.Top, Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(10), Padding = new Thickness(10), Child = Col(6, inside) };
        async Task keep(Job j) { await Act(j.id, "keep", new { }); await LoadGarments(); await after(); Toast($"{j.title} is saved. You can choose it in Create, under Outfit."); }
        var now = new WrapPanel();
        foreach (var j in mine)
            now.Children.Add(card(T(j.title, "text", 14, true), j.Live ? Progress(j) : j.status == "failed" ? Col(T(j.error ?? "", "bad"), Bar(B("Try again", async () => { await Redraw(j); await after(); }), B("Discard", async () => { await Act(j.id, "discard"); await after(); })))
                : Col(Look(Draft(j), j.title), new Expander { Header = "Change the words", IsExpanded = redo.ContainsKey(j.id), Content = Area(redo.TryGetValue(j.id, out var t) ? t : j.prompt, 4, v => redo[j.id] = v, "", false) },
                    Bar(B("Save outfit", () => keep(j), "main", "Keeps it, so you can dress characters in it"), B("Regenerate", async () => { await Redraw(j); await after(); }, "", "Draws it again"), B("Discard", async () => { if (!SureDrop(j)) return; await Act(j.id, "discard"); await after(); })))));
        var old = new WrapPanel(); void fill()
        {
            old.Children.Clear(); var rows = garments.Where(x => (x.name + " " + x.words).IndexOf(gFind.Trim(), StringComparison.OrdinalIgnoreCase) >= 0).ToList(); if (rows.Count == 0) old.Children.Add(Soft(garments.Count == 0 ? "Nothing saved yet." : "No outfit fits that search."));
            foreach (var y in rows)
            {
                var x = y; var name = T(x.name, "text", 14, true); name.ToolTip = x.words;
                old.Children.Add(card(name, Look(GarmentUrl(x.id), x.name), Bar(B("Use in Create", () => { Into("create"); gWear = x.id; mSuits.Clear(); mSuits.Add(x.id); Go("create"); Toast($"Choose a character, and they wear {x.name}."); }, "main", "Opens Create with this outfit chosen"), B("Change", () => ChangeGarment(x), "", "Another name, or other words"),
                    B("Remove outfit", async () => { if (!Dialog.Sure($"Remove {x.name}? Pictures you made with them stay.", "Remove")) return; await Api.Do("/api/wardrobe/remove", new { x.id }); await LoadGarments(); DrawWear(); Toast("The outfit is removed."); }, "", "Moves it to the folder data\\removed. Nothing is deleted for good"))));
            }
        }
        fill(); var find = Box(gFind, v => { gFind = v; fill(); }, "Search outfits"); find.Width = 220;
        var all = B("Discard all", async () => { if (!Dialog.Sure($"Discard {Many(loose.Count, "drawing")}? This can't be undone. Saved outfits stay.", "Discard all")) return; foreach (var j in loose) await Act(j.id, "discard"); await after(); }, "", "Throws away every new drawing that is not saved", loose.Count > 0);
        wearBox.Content = Keep(Col(12, Join(H2("New outfits"), all), mine.Count > 0 ? (object)now : Soft("Describe an outfit on the left, or let the app invent one, and press Draw outfit."), Join(H2($"Saved outfits ({garments.Count})"), find), old), "wearlist");
    }
    void ChangeGarment(Garment x)
    {
        string name = x.name, words = x.words;
        new Dialog("Change outfit", d => Col(14, Field("Name", Box(name, v => name = v, "", 60)), Field("What it looks like", Area(words, 4, v => words = v, "", false), "These words go into the prompt of everybody who wears it. The drawing stays the same"),
            Bar(B("Save", async () => { await Api.Do("/api/wardrobe/change", new { x.id, name, words }); d.Close(); await LoadGarments(); DrawWear(); Toast("Saved."); }, "main"), B("Cancel", () => d.Close()))), 480).ShowDialog();
    }

    // ------------------------------------------------------------ in Create
    string Worn => gWear == "" ? "" : ":" + gWear;
    /// A prompt in the chosen outfit. was: the outfit it had
    async Task<string> Dressed(string text, string was = "") => (await Api.Post<Garment>("/api/wardrobe/wear", new { id = gWear, text, was })).words;
    /// Automatic, or one of the saved outfits with its picture. extra: one more choice, for a picture or prompt that has an outfit already
    FrameworkElement OutfitPick((string key, string text) extra, string mode, Action<string> go)
    {
        var box = new ContentControl { Focusable = false };
        void draw()
        {
            var all = (extra.key == "" ? new (string, string)[0] : new[] { extra }).Concat(new[] { ("auto", "Automatic: fits the theme") }).Concat(garments.Select(x => ("g:" + x.id, x.name))).Concat(new[] { ("+new", "Make an outfit...") }).ToList(); string now = gWear != "" ? "g:" + gWear : mode;
            ComboBox pick = null; pick = Pick(all, now, v => { if (v == "+new") { pick.SelectedIndex = all.FindIndex(x => x.Item1 == now); Go("wear"); } else if (v != now) { go(v); draw(); } }, "Outfit");
            FrameworkElement pic = null; var on = garments.FirstOrDefault(y => y.id == gWear); if (on != null) { var b = B(Pics.Show(GarmentUrl(on.id), 120, 32, on.name), () => Whole(GarmentUrl(on.id), on.name), "card", on.words); b.Padding = new Thickness(2); pic = b; }
            box.Content = Beside(pick, pic);
        }
        draw(); return box;
    }
    /// Multi: tick the outfits that are used
    FrameworkElement OutfitTicks(Action changed)
    {
        var w = new WrapPanel(); FrameworkElement how = null; void show() { how.Visibility = mSuits.Count > 1 ? Visibility.Visible : Visibility.Collapsed; changed(); }
        void add(string id, string url, string name, string tip) { var t = url == null ? Tick(name, mSuits.Contains(id), on => { if (on) mSuits.Add(id); else mSuits.Remove(id); show(); }, tip) : HeadTick(url, name, mSuits.Contains(id), on => { if (on) mSuits.Add(id); else mSuits.Remove(id); show(); }); AutomationProperties.SetName(t, "Outfit " + name); if (url != null) t.ToolTip = tip; t.Width = url == null ? 328 : 158; t.Margin = new Thickness(0, 3, 4, 3); w.Children.Add(t); }
        how = Pick(new[] { ("each", "Everybody in every ticked outfit"), ("turns", "Take turns: one outfit for each character") }, mTurns ? "turns" : "each", v => { mTurns = v == "turns"; changed(); }, "Who wears what"); how.Visibility = mSuits.Count > 1 ? Visibility.Visible : Visibility.Collapsed;
        add("", null, "Automatic: fits the theme", "Makes an outfit that fits each theme and rating"); foreach (var x in garments) add(x.id, GarmentUrl(x.id), x.name, x.words);
        return Field("Outfits", Col(8, Framed(w, 190), how, Bar(B("Make an outfit", () => Go("wear"), "", "Opens the Outfits tab"))), "Tick the outfits to use. With nothing ticked, outfits are automatic.");
    }
    /// A picture whose clothes or style the next pictures follow
    /// What the picture shows goes into the form. Without questions where nothing was chosen; what the person chose is only replaced on a yes
    async Task ReadReference(RefPick pic, Action draw, bool again)
    {
        RefTags got; reading = true; refNeeds = false; draw(); try { got = await Api.Post<RefTags>("/api/reference/tags", new { pic.id, pic.f, rating = mRating }); } finally { reading = false; draw(); }
        if (gRef != pic) return; refNeeds = !got.ready; if (!got.ready) { draw(); return; }
        if (got.clothes.Count > 0) pic.words = string.Join(", ", got.clothes);
        bool batch = mLabel == "several" || mLabel == "fresh", fresh = mLabel == "new"; var parts = new[] { ("pose", got.pose), ("actions", got.actions), ("special", got.special) }.Where(x => x.Item2.Count > 0).ToList(); int n = got.clothes.Count;
        if (!batch && formCut != null)
        {
            bool chosen(string part) => mMine.TryGetValue(part, out var was) && was.Count > 0 && string.Join(", ", was) != (lastDraw.TryGetValue(part, out var l) ? l : null);
            bool look = fresh && got.look.Count > 0, own = look && !string.IsNullOrWhiteSpace(mLook) && mLook != lastLook; bool all = !own && !parts.Any(x => chosen(x.Item1)) || Dialog.Sure("Replace the tags you chose yourself with those of the picture? With Cancel, only what you did not choose yourself is filled in.", "Replace");
            if (gRef != pic || formCut == null) return;
            if (look && (all || !own)) { if (got.man != mMan) { mLookOther = mLook; mMan = got.man; } mLook = lastLook = string.Join(", ", got.look); n += got.look.Count; }
            foreach (var (part, tags) in parts) if (all || !chosen(part)) { mMine[part] = tags.ToList(); lastDraw[part] = string.Join(", ", tags); var have = formCut.Of(part); have.Clear(); have.AddRange(tags); n += tags.Count; }
        }
        Render(); Toast(n == 0 ? "No tags were found in this picture." : $"{Many(n, "tag")} read from the picture. Change what you like." + (again || batch || fresh ? "" : " The looks of a saved character stay the same."));
    }
    bool reading, refNeeds;
    FrameworkElement ReferenceField()
    {
        var box = new ContentControl { Focusable = false };
        async Task take(object body, string from = "") { var got = await Api.Post<RefPick>("/api/reference", body); gRef = new RefPick { id = got.id, words = got.words ?? "", use = gRef?.use ?? "clothes", strength = gRef?.strength ?? "normal", f = from }; draw(); await ReadReference(gRef, () => draw(), false); }
        async Task file()
        {
            var o = new Microsoft.Win32.OpenFileDialog { Filter = "Pictures|*.png;*.jpg;*.jpeg;*.webp;*.bmp", Title = "Choose a reference picture" }; if (o.ShowDialog(this) != true) return;
            if (new FileInfo(o.FileName).Length > 60_000_000) throw new Problem("This picture is too big. Choose one under 60 MB."); await take(new { image = Convert.ToBase64String(File.ReadAllBytes(o.FileName)) });
        }
        async Task saved() { var f = await PickSticker("Choose a reference picture"); if (f != null) await take(new { f }, f); }
        void draw()
        {
            Button a = B("A picture file", file, "", "Choose a picture on this computer"), b = B("From Characters", saved, "", "Choose one of your saved pictures");
            if (gRef == null) { box.Content = Join(new TextBlock { Text = "None", VerticalAlignment = VerticalAlignment.Center }, a, b); return; }
            string url = "/img/reference/" + gRef.id; var pic = B(Pics.Show(url, 240, 96, "Reference picture"), () => Whole(url, "Reference picture"), "card", "Show the whole picture"); pic.Margin = new Thickness(0, 0, 10, 0); DockPanel.SetDock(pic, Dock.Left); pic.VerticalAlignment = VerticalAlignment.Top;
            var words = Field("Its outfit in words", Area(gRef.words, 2, v => gRef.words = v, "For example: striped shirt, blue shorts"), "The app copies an outfit much better when it also has the words"); words.Visibility = gRef.use == "style" ? Visibility.Collapsed : Visibility.Visible;
            var use = Pick(new[] { ("clothes", "Its outfit"), ("style", "Its style and colours"), ("both", "Outfit and style") }, gRef.use, v => { gRef.use = v; words.Visibility = v == "style" ? Visibility.Collapsed : Visibility.Visible; Render(); }, "Take from the reference"); var strength = Pick(new[] { ("light", "A little"), ("normal", "Clearly"), ("strong", "As much as possible") }, gRef.strength, v => gRef.strength = v, "How strongly to follow the reference");
            box.Content = Col(8, new DockPanel { Children = { pic, Col(6, use, strength, Bar(a, b, B("No reference", () => { gRef = null; refNeeds = false; draw(); Render(); }, "", "Takes the reference picture away"), Fit(B(reading ? "Reading..." : "Read the tags", () => ReadReference(gRef, () => draw(), true), "", "Looks at the picture again and fills in the tags", !reading), "Read the tags"))) } }, refNeeds ? Note(Col(6, T("To read the tags of a picture, the app needs one more free file (467 MB)."), Bar(B(T("Get it", "dark", 14, true), () => { wants.Add("tagger"); Go("setup"); }, "main", "Shows where it comes from, and downloads it when you say yes")))) : null, words);
        }
        draw(); return Field("Reference picture (optional)", box, "New pictures follow this picture, and the app reads its tags and fills them in: outfit, pose and actions, and for a new character how they look. A saved character keeps their own face and hair. To copy a pose, use Pose below. Only use pictures you are allowed to use, and no photos of real people.");
    }
}
