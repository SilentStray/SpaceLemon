// The Wallpaper screen: a character from the library in a complete picture with a background, in the size of a screen.
using System; using System.Collections.Generic; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using static U;

public class SizeInfo { public int w, h; public string note; }
public class Shape { public string name; public List<SizeInfo> sizes; }
public class Scene { public string name, prompt; public List<string> themes; }
public class WallItem { public string f, name, theme, rating; public int w, h; public double t; }
public class WallInfo { public List<WallItem> saved; public List<Scene> scenes; public List<Shape> shapes; }
public class NewJobs { public List<string> jobs; }

partial class Studio
{
    WallInfo walls; string wTheme = "", wRating = "", wFind = "", wScene = "", wText = "", wLight = "", wShot = "auto", wPlace = "centre", wHow = "draw", wShape, wWide = "", wHigh = "", wCount = "1", wSeed = ""; int wShown = 60, wPics = 60;
    readonly List<string> wOn = new List<string>(); readonly ContentControl wallBox = new ContentControl { Focusable = false };
    const string Own = "Custom size";
    static string WallUrl(WallItem x, bool small) => $"/img/wall?f={Api.Enc(x.f)}&t={x.t}" + (small ? "&small=1" : "");

    async Task LoadWalls()
    {
        walls = await Api.Get<WallInfo>("/api/wallpapers"); var s = System.Windows.Forms.Screen.PrimaryScreen.Bounds; double k = (double)s.Width / s.Height;
        if (s.Width >= 640 && s.Height >= 640 && k <= 3.6 && k >= 1 / 2.4) walls.shapes.Insert(0, new Shape { name = "This screen", sizes = new List<SizeInfo> { new SizeInfo { w = s.Width, h = s.Height } } });
        if (wShape == null) { wShape = walls.shapes[0].name; wWide = walls.shapes[0].sizes[0].w.ToString(); wHigh = walls.shapes[0].sizes[0].h.ToString(); }
        if (wRating == "" && Ratings.Count > 0) wRating = Ratings[0];
    }
    void WallFrom(List<string> files, bool together = false) { files = files.Where(f => Item(f) != null).ToList(); if (files.Count == 0) return; wOn.Clear(); wOn.AddRange(files); wTheme = wFind = ""; wRating = files.Count == 1 ? Item(files[0]).rating ?? "" : ""; wHow = together ? "together" : "whole"; Go("wall"); }
    /// A chosen picture: from the library, or ("wall:...") a saved wallpaper that gets another size
    (string name, string theme, string pic)? Chosen(string f) { if (f.StartsWith("wall:")) { var w = walls?.saved.FirstOrDefault(y => "wall:" + y.f == f); return w == null ? ((string, string, string)?)null : (w.name, w.theme, WallUrl(w, true)); } var x = Item(f); return x == null ? ((string, string, string)?)null : (x.name, x.theme, Thumb(f)); }

    async Task<Action> WallView()
    {
        await LoadWalls(); wOn.RemoveAll(f => Chosen(f) == null);
        return () =>
        {
            // who
            var who = new WrapPanel(); var count = Soft(""); Button go = null; Action total = () => { };
            var chosen = new ContentControl { Focusable = false }; bool all() => wHow == "together"; bool whole() => wHow != "draw"; // all: everybody in one picture
            void show() { var rows = wOn.Select(f => (f, x: Chosen(f))).Where(y => y.x != null).ToList(); chosen.Content = rows.Count == 0 ? null : Bar(rows.Take(12).Select(y => { var b = B(Pics.Show(y.x.Value.pic, 200, 72, y.x.Value.name), () => { wOn.Remove(y.f); fill(); total(); }, "card", $"{y.x.Value.name}. Click to take it off"); return b; }), rows.Count > 12 ? Soft($"and {rows.Count - 12} more") : null); }
            TextBlock One(string t) { var b = Soft(t); b.TextWrapping = TextWrapping.NoWrap; b.TextTrimming = TextTrimming.CharacterEllipsis; return b; }
            void fill()
            {
                who.Children.Clear();
                if (whole()) // every picture by itself
                {
                    var pics = Lib.Where(x => (wTheme == "" || x.theme == wTheme) && (wRating == "" || x.rating == wRating) && x.name.IndexOf(wFind.Trim(), StringComparison.OrdinalIgnoreCase) >= 0).OrderByDescending(x => wOn.Contains(x.f)).ThenBy(x => x.name, StringComparer.CurrentCultureIgnoreCase).ToList();
                    foreach (var x in pics.Take(wPics))
                    {
                        var b = B(Col(3, Pics.Show(Thumb(x.f), 200, 104, x.name), One(x.name)), () => { if (!wOn.Remove(x.f)) wOn.Add(x.f); fill(); total(); }, "card", $"{x.name}, {x.theme}, {Rated(x.rating)}"); b.Width = 104; b.Margin = new Thickness(0, 0, 6, 6); if (wOn.Contains(x.f)) b.BorderBrush = Brush("lemon"); AutomationProperties.SetName(b, x.name); who.Children.Add(b);
                    }
                    if (pics.Count > wPics) who.Children.Add(Plain("Show more", () => { wPics += 60; fill(); }, $"There are {pics.Count} pictures")); if (pics.Count == 0) who.Children.Add(Soft(Lib.Count == 0 ? "Save a character first." : "No picture fits these filters.")); return;
                }
                var rows = Lib.Where(x => (wTheme == "" || x.theme == wTheme) && (wRating == "" || x.rating == wRating) && x.name.IndexOf(wFind.Trim(), StringComparison.OrdinalIgnoreCase) >= 0).GroupBy(x => x.name).OrderBy(g => g.Key, StringComparer.CurrentCultureIgnoreCase).ToList();
                foreach (var g in rows) // the picture that was chosen, else a favourite, else the newest
                {
                    var x = g.FirstOrDefault(y => wOn.Contains(y.f)) ?? g.FirstOrDefault(y => y.fav) ?? g.OrderByDescending(y => y.t).First();
                    var t = HeadTick(Face(x.name), x.name, wOn.Contains(x.f), on => { wOn.Remove(x.f); if (on) wOn.Add(x.f); total(); }); t.ToolTip = $"{x.theme}, {Rated(x.rating)}"; t.Width = 158; t.Margin = new Thickness(0, 3, 4, 3); who.Children.Add(t);
                }
                if (rows.Count == 0) who.Children.Add(Soft(Lib.Count == 0 ? "Save a character first." : "No character fits these filters."));
            }
            var theme = Pick(new[] { ("", "All themes") }.Concat(Same(Lib.Select(x => x.theme).Distinct().OrderBy(x => x))), wTheme, v => { wTheme = v; fill(); }, "Theme"); var rating = Pick(new[] { ("", "All ratings") }.Concat(Same(Ratings)), wRating, v => { wRating = v; fill(); }, "Rating");
            var find = Box(wFind, v => { wFind = v; fill(); }, "Search names");
            // where
            var text = Area(wText, 3, v => wText = v, "For example: city, night, neon lights, rain"); ContentControl scene = new ContentControl { Focusable = false }; string sceneFor = null; FrameworkElement own = Field("Background in words", text, "Short words separated by commas. {rain|snow} picks one at random"); own.Visibility = wScene == "" ? Visibility.Collapsed : Visibility.Visible;
            void scenes() // only the backgrounds that belong to the theme of the chosen characters
            {
                var of = wOn.Select(Chosen).Where(x => x != null).Select(x => x.Value.theme).Distinct().OrderBy(x => x).ToList(); var key = string.Join("|", of); if (key == sceneFor) return; sceneFor = key;
                var fit = of.Count == 0 ? new List<Scene>() : all() ? walls.scenes.Where(x => x.themes.Intersect(of).Any()).ToList() : ScenesOf(walls.scenes, of); if (wScene != "" && wScene != Own && !fit.Any(x => x.name == wScene)) wScene = "";
                void shown() => own.Visibility = wScene == "" ? Visibility.Collapsed : Visibility.Visible;
                scene.Content = Pick(new[] { ("", all() ? "Fits the theme" : whole() ? "Fits the picture" : "Fits the theme of the character") }.Concat(fit.Select(x => (x.name, x.name))).Concat(new[] { (Own, "Write my own") }), wScene, v => { wScene = v; shown(); var s = walls.scenes.FirstOrDefault(x => x.name == v); if (s != null) text.Text = s.prompt; }, "Background"); shown();
            }
            var light = Pick(new[] { ("", "As in the background"), ("morning", "Morning"), ("golden", "Golden hour"), ("overcast", "Cloudy"), ("rain", "Rain"), ("night", "Night"), ("neon", "Neon lights") }, wLight, v => wLight = v);
            if (all() && (wShot == "upper" || wShot == "face")) wShot = "auto";
            var shot = Pick(new[] { ("auto", "Choose for me"), ("far", "Small, with a lot of background"), ("full", "Whole body"), ("thigh", "From the knees up"), ("upper", "Upper body"), ("face", "Close-up") }.Where(x => !all() || x.Item1 != "upper" && x.Item1 != "face"), wShot, v => wShot = v);
            // how large
            TextBox wide = null, high = null; ContentControl size = new ContentControl { Focusable = false };
            wide = Box(wWide, v => wWide = v, "Width"); high = Box(wHigh, v => wHigh = v, "Height");
            void sizes()
            {
                var s = walls.shapes.FirstOrDefault(x => x.name == wShape); if (s == null) { size.Content = Row(Field("Width", wide), Field("Height", high)); return; }
                var now = s.sizes.FirstOrDefault(x => $"{x.w}x{x.h}" == $"{wWide}x{wHigh}") ?? s.sizes[0]; wWide = now.w.ToString(); wHigh = now.h.ToString();
                size.Content = Field("Size", Pick(s.sizes.Select(x => ($"{x.w}x{x.h}", $"{x.w} x {x.h}" + (string.IsNullOrEmpty(x.note) ? "" : $" ({x.note})"))), $"{now.w}x{now.h}", v => { var p = v.Split('x'); wWide = p[0]; wHigh = p[1]; }));
            }
            var shape = Pick(Same(walls.shapes.Select(x => x.name).Concat(new[] { Own })), wShape, v => { wShape = v; wide.Text = wWide; high.Text = wHigh; sizes(); }); sizes();
            go = B("Generate", async () =>
            {
                int n = (int)Read(wCount, "How many", 1, 10);
                await Api.Post<NewJobs>("/api/wallpapers", new { files = wOn, width = wWide.Trim(), height = wHigh.Trim(), scene = wScene == "" ? "" : wText, light = wLight, shot = wShot, place = wPlace, whole = whole(), together = all(), count = n, seed = wSeed }); await Poll(); DrawWalls();
            }, "main", "Draws the wallpapers: the character and the background together");
            total = () => { scenes(); show(); int.TryParse(wCount, out int n); if (all()) { bool ok = wOn.Count >= 2 && wOn.Count <= 12; count.Text = ok ? $"{Many(Math.Max(1, n), "wallpaper")} with {wOn.Count} characters." : wOn.Count < 2 ? "Choose at least two characters." : "Twelve characters is the most."; go.IsEnabled = Ready && ok; return; } count.Text = wOn.Count == 0 ? "Choose a character first." : $"{Many(wOn.Count * Math.Max(1, n), "wallpaper")}, one character in each."; go.IsEnabled = Ready && wOn.Count > 0; };
            fill(); total();
            Put(Keep(Col(12, H2("Make a wallpaper"), Tabs(wHow, v => { wHow = v; wOn.RemoveAll(f => v != "whole" && f.StartsWith("wall:")); Render(); }, ("draw", "Draw again", "A new picture of the character, drawn together with the background"), ("whole", "Keep picture", "The picture stays exactly as it is, and the scene is drawn around it. A picture that has a background is made wider or taller"), ("together", "All in one", "Two to twelve characters together in one wallpaper. Everybody stays exactly as they are")), Soft(all() ? "Everybody you choose stands together in one wallpaper, exactly as in their own picture. The app draws the scene around them." : whole() ? "The picture stays exactly as it is. The app draws the scene around it, out to the edges of the screen." : "The app draws the character again, together with the background. The pose can be different."), chosen, H3(whole() ? "1. Choose pictures" : "1. Choose characters"), Row(theme, rating), find, Framed(who, 230), Bar(B("None", () => { wOn.Clear(); fill(); total(); })),
                H3("2. Choose a background"), Field("Background", scene, "Only the backgrounds that belong to the theme of the characters you chose. The list is the file backgrounds.txt in the prompts folder. You can add your own lines"), own, Row(Field("Light and weather", light), Field(all() ? "Characters" : "Character", shot, "How much of the picture the character takes")), all() ? null : Field("Place of the character", Pick(new[] { ("left", "Left"), ("centre", "Centre"), ("right", "Right") }, wPlace, v => wPlace = v), "Left or right leaves room for the icons on your desktop. Only for wide pictures"),
                H3("3. Choose a size"), Field("Shape", shape), size, Row(Field(all() ? "How many" : "Wallpapers of each", Box(wCount, v => { wCount = v; total(); })), Field("Seed", Box(wSeed, v => wSeed = v, "Random"), "The same seed and words give the same picture")), count, Bar(go, HelpButton("wall"))), "wall"), 400, wallBox, null, 0, true);
            DrawWalls();
        };
    }

    void DrawWalls()
    {
        if (walls == null) return;
        var mine = Jobs.Where(j => j.kind == "wall").Reverse().ToList(); var drafts = mine.Where(j => j.Draft).ToList(); var live = mine.Where(j => j.Live).ToList(); var loose = mine.Where(j => !j.Live).ToList();
        async Task each(List<Job> list, string what) { try { foreach (var j in list) await Act(j.id, what); } finally { await Poll(); DrawWalls(); } }
        async Task after() { await Poll(); DrawWalls(); }
        var now = new WrapPanel();
        foreach (var j in mine)
        {
            Button away(string text) => B(text, async () => { if (j.status != "failed" && !SureDrop(j)) return; await Act(j.id, "discard"); await after(); });
            var body = j.Live ? (StackPanel)Progress(j, WallPic) : j.status == "failed" ? Failed(j, WallPic, B("Try again", async () => { await Redraw(j); await after(); }, "main"), away("Discard"))
                : j.Done ? Inside(Look(Draft(j), j.title, 190), WallPic, Warned(j, "Finished. Save it to keep it."), B("Save wallpaper", async () => { await Api.Post<Saved>($"/api/jobs/{j.id}/keep", new { }); walls = null; await LoadWalls(); await after(); Toast("Saved with your wallpapers."); }, "main"),
                    Icons(B("Retry", async () => { await Again(j); DrawWalls(); }, "", "Not good enough? Throws this wallpaper away and draws it again, with a new seed"), null, null, null, null, away("Discard")))
                : Inside(Look(Draft(j), j.title + " (draft)", 190), WallPic, Warned(j, $"Quick draft. Finish adds detail and makes it {j.w} x {j.h}."), B("Finish", async () => { await Act(j.id, "finish"); await after(); }, "main", "Adds detail, improves face, eyes and hands, and makes it the size you chose"),
                    Icons(B("Regenerate", async () => { await Redraw(j); await after(); }, "", "Draws another draft with the same words"), null, null, TagsButton(j), null, away("Discard")));
            now.Children.Add(Tile(j.id, One(j.title, "text", 14, true), $"{j.theme}, {Rated(j.rating)}, {j.w} x {j.h}", body, WallWide));
        }
        var old = new WrapPanel();
        foreach (var x in walls.saved.Take(wShown))
            old.Children.Add(new Border { Width = WallWide, Margin = new Thickness(0, 0, 12, 12), Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(10), Padding = new Thickness(10), Child = Col(6, LookSmall(x), One(x.name, "text", 14, true), One($"{x.theme}, {Rated(x.rating)}, {x.w} x {x.h}", "soft", 13), Icons(B("Show in folder", () => Api.Do("/api/wallpapers/show", new { x.f }), "", "Opens the folder in Windows with this wallpaper selected"), B("Other size", () => { wOn.Clear(); wOn.Add("wall:" + x.f); wHow = "whole"; wScene = ""; Render(); Toast("Choose the new shape and size on the left, and press Generate."); }), null, null, null, B("Remove wallpaper", async () =>
            {
                if (!Dialog.Sure($"Remove this wallpaper of {x.name}? It moves to the folder data\\removed.", "Remove")) return;
                await Api.Do("/api/wallpapers/remove", new { x.f }); await LoadWalls(); DrawWalls(); Toast("The wallpaper is removed.");
            }, "", "Moves it to the folder data\\removed. Nothing is deleted for good"))) });
        async Task keepAll()
        {
            var list = mine.Where(j => j.Done).ToList(); int n = 0;
            try { foreach (var j in list) { Toast($"Saving {n + 1} of {list.Count}..."); await Api.Post<Saved>($"/api/jobs/{j.id}/keep", new { }); n++; } } finally { await LoadWalls(); await after(); }
            Toast($"{Many(n, "wallpaper")} saved.");
        }
        var all = Bar(B("Save all", keepAll, "", "Saves every finished wallpaper", mine.Any(j => j.Done)), B("Finish all", () => each(drafts, "finish"), "", null, drafts.Count > 0), B("Stop all", async () => { if (Dialog.Sure($"Stop {Many(live.Count, "wallpaper")}? Drafts and finished ones stay.", "Stop all")) await each(live, "cancel"); }, "", "Stops the wallpapers that are being made or waiting", live.Count > 0),
            B("Discard all", async () => { if (Dialog.Sure($"Discard {Many(loose.Count, "new wallpaper")}? This can't be undone. Saved wallpapers stay.", "Discard all")) await each(loose, "discard"); }, "", "Throws away every new wallpaper that is not saved", loose.Count > 0));
        wallBox.Content = Keep(Col(12, Join(H2("New wallpapers"), all), mine.Count > 0 ? (object)now : Soft("Choose a character and a background on the left, and press Generate."), Join(H2($"Saved wallpapers ({walls.saved.Count})"), B("Open folder", () => Api.Do("/api/wallpapers/show", new { }), "", "Opens the folder with your wallpapers")),
            walls.saved.Count > 0 ? (object)old : Soft("Nothing saved yet."), walls.saved.Count > wShown ? Bar(Plain("Show more", () => { wShown += 60; DrawWalls(); }, "Shows older wallpapers too")) : null), "walls");
    }
    static Button Plain(string text, Action click, string tip) => B(T(text), click, "", tip);
    Button LookSmall(WallItem x) { var b = B(Pics.Show(WallUrl(x, true), 640, 190, x.name), () => Whole(WallUrl(x, false), $"{x.name}, {x.w} x {x.h}"), "card", "Show the whole wallpaper"); AutomationProperties.SetName(b, x.name); return b; }
}
