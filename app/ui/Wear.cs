// The Clothes screen: clothes by themselves, to dress any character in. And the reference picture in Create.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using static U;

public class Garment { public string id, name, words; public double t; }
public class RefPick { public string id, use = "clothes", strength = "normal", words = ""; }

partial class Studio
{
    List<Garment> garments = new List<Garment>(); string gWear = "", gWords = "", gName = "", gTheme = "", gCount = "1", gFind = ""; bool gMan; RefPick gRef; readonly ContentControl wearBox = new ContentControl { Focusable = false };
    static string GarmentUrl(string id) => "/img/wardrobe/" + id;

    async Task LoadGarments() { garments = await Api.Get<List<Garment>>("/api/wardrobe"); if (garments.All(x => x.id != gWear)) gWear = ""; }

    async Task<Action> WearView()
    {
        await LoadGarments(); if (!Themes.ContainsKey(gTheme)) gTheme = Themes.ContainsKey(mTheme ?? "") ? mTheme : Themes.Keys.FirstOrDefault() ?? "";
        return () =>
        {
            var words = Area(gWords, 5, v => gWords = v, "For example: red kimono, gold obi, black haori, sandals");
            var invent = B("Invent clothes", async () => words.Text = (await Api.Get<Garment>($"/api/wardrobe/invent?theme={Api.Enc(gTheme)}&man={(gMan ? 1 : 0)}&seed={Guid.NewGuid():N}")).words, "", "Fills in clothes that fit the theme. Press it again for other ones. You can change the words");
            var many = Box(gCount, v => gCount = v); many.Width = 60; many.HorizontalAlignment = HorizontalAlignment.Left; AutomationProperties.SetName(many, "How many drawings");
            Put(Keep(Col(12, H2("Make clothes"), Soft("Make clothes here, then dress any character in them."),
                H3("1. Describe them"), Field("Ideas from a theme", Join(Pick(Same(Themes.Keys), gTheme, v => gTheme = v, "Ideas from a theme"), invent)), Tabs(gMan ? "man" : "woman", v => { gMan = v == "man"; Render(); }, ("woman", "For women", "Invents clothes from the women's words of the theme"), ("man", "For men", "Invents clothes from the men's words of the theme")),
                Field("What they look like", words, "Short words separated by commas, with colours: red kimono, gold obi. These words also go into the prompt of everybody who wears them."),
                H3("2. Draw them"), Field("Name", Box(gName, v => gName = v, "Empty: named after the first words", 60)), Line("Drawings", many, "How many to make in one go. Keep the one you like best."),
                Bar(Fit(B(Ready ? "Draw clothes" : "Engine is starting", async () =>
                {
                    await Api.Post<NewJobs>("/api/wardrobe/make", new { words = gWords, name = gName, count = (int)Read(gCount, "Drawings", 1, 8) }); await Poll(); DrawWear();
                }, "main", "Draws the clothes with nobody in them", Ready), "Draw clothes", "Engine is starting"), HelpButton("wear"))), "wear"), 400, wearBox, null, 0, true);
            DrawWear();
        };
    }

    void DrawWear()
    {
        var mine = Jobs.Where(j => j.kind == "wear").Reverse().ToList(); var loose = mine.Where(j => !j.Live).ToList(); async Task after() { await Poll(); DrawWear(); }
        Border card(params object[] inside) => new Border { Width = 264, Margin = new Thickness(0, 0, 12, 12), VerticalAlignment = VerticalAlignment.Top, Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(10), Padding = new Thickness(10), Child = Col(6, inside) };
        async Task keep(Job j) { await Act(j.id, "keep", new { }); await LoadGarments(); await after(); Toast($"{j.title} is saved. You can choose it in Create, under Wear."); }
        var now = new WrapPanel();
        foreach (var j in mine)
            now.Children.Add(card(T(j.title, "text", 14, true), j.Live ? Progress(j) : j.status == "failed" ? Col(T(j.error ?? "", "bad"), Bar(B("Try again", async () => { await Redraw(j); await after(); }), B("Discard", async () => { await Act(j.id, "discard"); await after(); })))
                : Col(Look(Draft(j), j.title), new Expander { Header = "Change the words", IsExpanded = redo.ContainsKey(j.id), Content = Area(redo.TryGetValue(j.id, out var t) ? t : j.prompt, 4, v => redo[j.id] = v) },
                    Bar(B("Save clothes", () => keep(j), "main", "Keeps them, so you can dress characters in them"), B("Regenerate", async () => { await Redraw(j); await after(); }, "", "Draws them again"), B("Discard", async () => { if (!SureDrop(j)) return; await Act(j.id, "discard"); await after(); })))));
        var old = new WrapPanel(); void fill()
        {
            old.Children.Clear(); var rows = garments.Where(x => (x.name + " " + x.words).IndexOf(gFind.Trim(), StringComparison.OrdinalIgnoreCase) >= 0).ToList(); if (rows.Count == 0) old.Children.Add(Soft(garments.Count == 0 ? "Nothing saved yet." : "No clothes fit that search."));
            foreach (var y in rows)
            {
                var x = y; var name = T(x.name, "text", 14, true); name.ToolTip = x.words;
                old.Children.Add(card(name, Look(GarmentUrl(x.id), x.name), Bar(B("Use in Create", () => { gWear = x.id; Go("create"); Toast($"Choose a character, and they wear {x.name}."); }, "main", "Opens Create with these clothes chosen"), B("Change", () => ChangeGarment(x), "", "Another name, or other words"),
                    B("Remove clothes", async () => { if (!Dialog.Sure($"Remove {x.name}? Pictures you made with them stay.", "Remove")) return; await Api.Do("/api/wardrobe/remove", new { x.id }); await LoadGarments(); DrawWear(); Toast("The clothes are removed."); }, "", "Moves them to the folder data\\removed. Nothing is deleted for good"))));
            }
        }
        fill(); var find = Box(gFind, v => { gFind = v; fill(); }, "Search clothes"); find.Width = 220;
        var all = B("Discard all", async () => { if (!Dialog.Sure($"Discard {Many(loose.Count, "drawing")}? This can't be undone. Saved clothes stay.", "Discard all")) return; foreach (var j in loose) await Act(j.id, "discard"); await after(); }, "", "Throws away every new drawing that is not saved", loose.Count > 0);
        wearBox.Content = Keep(Col(12, Join(H2("New clothes"), all), mine.Count > 0 ? (object)now : Soft("Describe clothes on the left, or let the app invent them, and press Draw clothes."), Join(H2($"Saved clothes ({garments.Count})"), find), old), "wearlist");
    }
    void ChangeGarment(Garment x)
    {
        string name = x.name, words = x.words;
        new Dialog("Change clothes", d => Col(14, Field("Name", Box(name, v => name = v, "", 60)), Field("What they look like", Area(words, 4, v => words = v), "These words go into the prompt of everybody who wears them. The drawing stays the same"),
            Bar(B("Save", async () => { await Api.Do("/api/wardrobe/change", new { x.id, name, words }); d.Close(); await LoadGarments(); DrawWear(); Toast("Saved."); }, "main"), B("Cancel", () => d.Close()))), 480).ShowDialog();
    }

    // ------------------------------------------------------------ in Create
    /// Saved clothes for the next pictures
    FrameworkElement WearField()
    {
        var box = new ContentControl { Focusable = false };
        void draw()
        {
            ComboBox pick = null; pick = Pick(new[] { ("", "Clothes from the prompt") }.Concat(garments.Select(x => (x.id, x.name))).Concat(new[] { ("+new", "Make clothes...") }), gWear, v => { if (v == "+new") { pick.SelectedIndex = 0; gWear = ""; Go("wear"); } else if (v != gWear) { gWear = v; draw(); } }, "Wear");
            FrameworkElement pic = null; if (gWear != "") { var x = garments.First(y => y.id == gWear); var b = B(Pics.Show(GarmentUrl(x.id), 120, 32, x.name), () => Whole(GarmentUrl(x.id), x.name), "card", x.words); b.Padding = new Thickness(2); pic = b; }
            box.Content = Beside(pick, pic);
        }
        draw(); return Line("Wear", box, "Clothes you saved on the Clothes tab. They take the place of the clothes in the prompt, for every picture until you choose something else here.");
    }
    /// A picture whose clothes or style the next pictures follow
    FrameworkElement ReferenceField()
    {
        var box = new ContentControl { Focusable = false };
        async Task take(object body) { var got = await Api.Post<RefPick>("/api/reference", body); gRef = new RefPick { id = got.id, words = got.words ?? "", use = gRef?.use ?? "clothes", strength = gRef?.strength ?? "normal" }; draw(); }
        async Task file()
        {
            var o = new Microsoft.Win32.OpenFileDialog { Filter = "Pictures|*.png;*.jpg;*.jpeg;*.webp;*.bmp", Title = "Choose a reference picture" }; if (o.ShowDialog(this) != true) return;
            if (new FileInfo(o.FileName).Length > 60_000_000) throw new Problem("This picture is too big. Choose one under 60 MB."); await take(new { image = Convert.ToBase64String(File.ReadAllBytes(o.FileName)) });
        }
        async Task saved() { var f = await PickSticker("Choose a reference picture"); if (f != null) await take(new { f }); }
        void draw()
        {
            Button a = B("A picture file", file, "", "Choose a picture on this computer"), b = B("From Characters", saved, "", "Choose one of your saved pictures");
            if (gRef == null) { box.Content = Join(new TextBlock { Text = "None", VerticalAlignment = VerticalAlignment.Center }, a, b); return; }
            string url = "/img/reference/" + gRef.id; var pic = B(Pics.Show(url, 240, 96, "Reference picture"), () => Whole(url, "Reference picture"), "card", "Show the whole picture"); pic.Margin = new Thickness(0, 0, 10, 0); DockPanel.SetDock(pic, Dock.Left); pic.VerticalAlignment = VerticalAlignment.Top;
            var words = Field("Its clothes in words", Area(gRef.words, 2, v => gRef.words = v, "For example: striped shirt, blue shorts"), "The app copies clothes much better when it also has the words"); words.Visibility = gRef.use == "style" ? Visibility.Collapsed : Visibility.Visible;
            var use = Pick(new[] { ("clothes", "Its clothes"), ("style", "Its style and colours"), ("both", "Clothes and style") }, gRef.use, v => { gRef.use = v; words.Visibility = v == "style" ? Visibility.Collapsed : Visibility.Visible; }, "Take from the reference"); var strength = Pick(new[] { ("light", "A little"), ("normal", "Clearly"), ("strong", "As much as possible") }, gRef.strength, v => gRef.strength = v, "How strongly to follow the reference");
            box.Content = Col(8, new DockPanel { Children = { pic, Col(6, use, strength, Bar(a, b, B("No reference", () => { gRef = null; draw(); }, "", "Takes the reference picture away"))) } }, words);
        }
        draw(); return Line("Reference", box, "New pictures follow this picture. The face and hair are never taken from it: those belong to the character. To copy a pose, use Pose below. Only use pictures you are allowed to use, and no photos of real people.");
    }
}
