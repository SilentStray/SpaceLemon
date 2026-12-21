// The Story screen: short anime films with one or two saved characters, shot by shot.
using System; using System.Collections.Generic; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Media; using System.Windows.Threading; using static U;

public class StoryCast { public string f, name; }
public class StoryShot { public string id, act, tags = "", motion = "", distance, camera = "in", caption = "", error = "", pic = "", state = "", job = "", stage = ""; public List<int> who; public double seconds = 4, part; public bool fade, move = true, moved, stale; public int frame; }
public class StoryInfo { public string id, title, rating, style, place, light, size, stage, error, film, preview = "", newest = "film"; public List<StoryCast> cast; public List<StoryShot> shots; public bool heading, captions, making, quick, stopped; public double left, seconds, part, made; }
public class StoryFew { public string id, title, people, shot, pic; public int shots; public double seconds; public bool making, film; }
public class StoryNow { public string id, title, stage; public double part; }
public class StoryAct { public string name, distance, tags; }
public class IdName { public string id, name; }
public class StoryReady { public string kind = "", name, about, place = ""; public int people, shots; public double seconds; }
public class StoryCan { public bool move, get; public string why, size; public int gb, ram; public List<IdName> sizes; }
public class StoryLists { public StoryCan can; public List<StoryAct> one, two; public List<IdName> distances, cameras; public List<StoryReady> ready; public List<string> kinds; public int most, longest; public List<StoryFew> stories; }

partial class Studio
{
    StoryLists tales; StoryInfo tale; string stReady = "", stRating = "", stStyle = "", stPlace = "", stKind = ""; readonly List<string> stCast = new List<string>();
    bool taleDirty, taleSaving; int taleTurn; DispatcherTimer taleTimer; readonly ContentControl taleBox = new ContentControl { Focusable = false };
    const double ShotWide = 288, ShotHigh = 165;

    async Task<Action> StoryView()
    {
        await LoadStyles(); tales = await Api.Get<StoryLists>("/api/stories");
        if (tale != null) { if (tales.stories.Any(x => x.id == tale.id)) { if (!taleDirty) tale = await Api.Get<StoryInfo>("/api/stories/" + tale.id); } else tale = null; }
        stCast.RemoveAll(f => Item(f) == null); if (stRating == "" && Ratings.Count > 0) stRating = Ratings[0];
        return () => { if (tale == null) NewStory(); else OpenStory(); };
    }

    // ------------------------------------------------------------ what this computer can do
    /// Says what is possible here. Without a large graphics card the camera moves over drawn pictures
    FrameworkElement CanNote()
    {
        var c = tales.can; if (c.move) return null;
        return Note(Col(8, T(c.why, "text", 13), Soft("Without them you can still make a film: the camera glides over the drawn pictures. That works on this computer."), c.get ? Bar(B("Set up models", () => Go("setup"))) : null));
    }

    /// Places for a story: first the ones that belong to the theme, then all others
    List<Scene> PlacesFor(string theme) { var mine = theme == null ? new List<Scene>() : ScenesOf(Scenes, new[] { theme }); return mine.Concat(Scenes.Except(mine).OrderBy(x => x.name, StringComparer.CurrentCultureIgnoreCase)).GroupBy(x => x.name).Select(x => x.First()).ToList(); }

    // ------------------------------------------------------------ a new story
    FrameworkElement CastSlot(string f, string name, string label, Func<string, Task> chosen, Action none)
    {
        async Task choose() { var x = await PickSticker("Choose a character. They wear what they have on in the picture"); if (x != null) await chosen(x); }
        if (f == null) return Field(label, Bar(B(T("Choose a character"), choose, "", "Any picture from Characters. Face, hair and clothes are taken from it")));
        var pic = Pics.Show(Thumb(f), 160, 84, name); pic.Width = 58; var face = B(pic, () => Whole(Full(f), name), "card", "Show the whole picture"); face.Margin = new Thickness(0, 0, 10, 0); DockPanel.SetDock(face, Dock.Left);
        var other = B("Choose somebody else", choose, "", "Another character, or another picture of this one with other clothes"); var line = none == null ? Join(One(name, "text", 15, true), other) : Join(One(name, "text", 15, true), other, B("Take out of the story", none)); line.VerticalAlignment = VerticalAlignment.Center;
        return Field(label, new DockPanel { Height = 96, Children = { face, line } });
    }
    void NewStory()
    {
        async Task put(int i, string f) { if (stCast.Where((x, k) => k != i).Any(x => plain(NameOf(x)) == plain(NameOf(f)))) throw new Problem("Choose two different characters."); if (i < stCast.Count) stCast[i] = f; else stCast.Add(f); Render(); await Task.CompletedTask; }
        FrameworkElement slot(int i, string label) => CastSlot(i < stCast.Count ? stCast[i] : null, i < stCast.Count ? NameOf(stCast[i]) : "", label, f => put(i, f), i < stCast.Count ? () => { stCast.RemoveAt(i); Render(); } : (Action)null);
        if (stReady == "") stReady = tales.ready.FirstOrDefault(x => x.people <= Math.Max(1, stCast.Count))?.name ?? "own";
        var need = tales.ready.FirstOrDefault(x => x.name == stReady)?.people ?? 1; var fit = PlacesFor(stCast.Count == 0 ? null : Item(stCast[0]).theme); if (stPlace != "" && stPlace != "theme" && !fit.Any(x => x.prompt == stPlace)) stPlace = "";
        var go = B(T("Create the story", "dark", 14, true), async () =>
        {
            tale = await Api.Post<StoryInfo>("/api/stories", new { cast = stCast.Take(2).Select(f => new { f }), rating = stRating, style = stStyle, template = stReady == "own" ? "" : stReady, place = stPlace }); Render();
        }, "main", "Opens the story, shot by shot. Nothing is drawn yet", stCast.Count >= need);
        var left = Col(12, H2("New story"), H3("1. Choose who is in it"), slot(0, "First character"), stCast.Count == 0 ? null : slot(1, "Second character (optional)"),
            H3("2. Choose the look"), Field("Place", Pick(new[] { ("", "Fits the story"), ("theme", "Fits the theme of the character") }.Concat(fit.Select(x => (x.prompt, x.name))), stPlace, v => stPlace = v), "Where the story happens. You can change it later, also in your own words"),
            Row(Field("Rating", Pick(Same(Ratings), stRating, v => stRating = v)), Field("Style", Pick(new[] { ("", "Standard") }.Concat(styles.Select(x => (x.id, x.name))), stStyle, v => stStyle = v))),
            go, Soft(stCast.Count < need ? need == 2 && stCast.Count == 1 ? "This story needs two characters." : "Choose a character first." : " "), CanNote(), Bar(HelpButton("story")));
        var ready = new WrapPanel();
        void add(string key, string name, string about, string line)
        {
            var b = B(Col(4, One(name, "text", 15, true), Lines(2, about, "text"), One(line, "soft", 13)), () => { stReady = key; Render(); }, "card", null); b.Width = 268; b.Height = 104; b.HorizontalContentAlignment = HorizontalAlignment.Stretch; b.VerticalContentAlignment = VerticalAlignment.Top; b.Padding = new Thickness(12, 10, 12, 8); b.Margin = new Thickness(0, 0, 10, 10); b.Background = Brush("panel"); b.BorderBrush = Brush(stReady == key ? "lemon" : "line"); AutomationProperties.SetName(b, name); AutomationProperties.SetItemStatus(b, stReady == key ? "on" : ""); ready.Children.Add(b);
        }
        foreach (var x in tales.ready.Where(x => stKind == "" || x.kind == stKind)) add(x.name, x.name, x.about, $"{(x.people == 2 ? "Two characters" : "One character")}, {x.shots} shots, {N(x.seconds)} seconds");
        add("own", "Start empty", "One shot. You add the others yourself.", $"Up to {tales.most} shots and {tales.longest} seconds");
        var kinds = Pick(new[] { ("", $"All {tales.ready.Count} stories") }.Concat(tales.kinds.Select(k => (k, $"{k} ({tales.ready.Count(x => x.kind == k)})"))), stKind, v => { stKind = v; if (v != "" && stReady != "own" && !tales.ready.Any(x => x.name == stReady && x.kind == v)) stReady = tales.ready.First(x => x.kind == v).name; Render(); }, "Kind of story"); kinds.Width = 220;
        var old = new WrapPanel();
        foreach (var x in tales.stories)
        {
            var pic = new Border { Height = 146, Background = Brush("raise"), CornerRadius = new CornerRadius(7), ClipToBounds = true, Child = x.pic == "" ? (UIElement)new Border { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center, Child = Soft("No finished picture yet") } : Pics.Show($"/img/story/{x.id}/{x.shot}?small=1&v={x.pic}", 480, 146, x.title) };
            var b = B(Col(5, pic, One(x.title, "text", 14, true), One(x.people, "soft", 13), One($"{Many(x.shots, "shot")}, {N(x.seconds)} seconds. " + (x.making ? "Being made" : x.film ? "Film ready" : "Not a film yet"), x.film && !x.making ? "good" : "soft", 13)), async () => { tale = await Api.Get<StoryInfo>("/api/stories/" + x.id); Render(); }, "card", "Open this story"); b.Width = 268; b.HorizontalContentAlignment = HorizontalAlignment.Stretch; b.Margin = new Thickness(0, 0, 10, 10); b.Background = Brush("panel"); AutomationProperties.SetName(b, "Open " + x.title); old.Children.Add(b);
        }
        Put(Keep(left, "story-new"), 384, Keep(tales.stories.Count == 0 ? Col(12, Join(H2("3. Choose what happens"), kinds), ready) : Col(12, H2($"Your stories ({tales.stories.Count})"), old, Join(H2("3. Choose what happens"), kinds), ready), "stories"), null, 0, true);
    }

    // ------------------------------------------------------------ one story
    /// Something was changed: it is saved a moment later, when the typing stops
    void Changed() { taleDirty = true; taleTurn++; if (taleTimer == null) { taleTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(700) }; taleTimer.Tick += (s, e) => { taleTimer.Stop(); Run(SaveTale); }; } taleTimer.Stop(); taleTimer.Start(); }
    async Task SaveTale()
    {
        taleTimer?.Stop(); while (taleSaving) await Task.Delay(40); if (!taleDirty || tale == null) return;
        taleSaving = true; var mine = tale; int turn = taleTurn;
        try
        {
            taleDirty = false; var r = await Api.Post<StoryInfo>("/api/stories/" + mine.id, new { mine.title, mine.rating, mine.style, mine.place, mine.light, mine.size, mine.heading, mine.captions, mine.cast, shots = mine.shots.Select(x => new { x.id, x.act, x.tags, x.motion, x.who, x.distance, x.camera, x.seconds, x.caption, x.fade, x.move }) });
            if (tale == mine) Take(r, turn == taleTurn);
        }
        catch (Problem) { taleDirty = true; throw; }
        finally { taleSaving = false; }
    }
    /// What the app says about the story. What the person is changing stays as it is on the screen
    void Take(StoryInfo r, bool ids)
    {
        tale.stage = r.stage; tale.part = r.part; tale.error = r.error; tale.film = r.film; tale.left = r.left; tale.making = r.making; tale.quick = r.quick; tale.stopped = r.stopped; tale.preview = r.preview; tale.newest = r.newest;
        for (int i = 0; i < tale.shots.Count; i++)
        {
            var x = tale.shots[i]; var y = r.shots.FirstOrDefault(z => z.id == x.id) ?? (ids && string.IsNullOrEmpty(x.id) && r.shots.Count == tale.shots.Count ? r.shots[i] : null); if (y == null) continue;
            x.id = y.id; x.pic = y.pic; x.state = y.state; x.job = y.job; x.stage = y.stage; x.part = y.part; x.frame = y.frame; x.moved = y.moved; x.stale = y.stale; x.error = y.error;
        }
    }
    async Task DoTale(string what, params string[] shots) { await SaveTale(); var mine = tale; var r = await Api.Post<StoryInfo>($"/api/stories/{mine.id}/{what}", new { shots = shots.Length == 0 ? null : shots }); if (tale == mine) Take(r, true); await Poll(); }
    void OpenStory()
    {
        bool made = tale.making; Action look = () => { };
        void change() { Changed(); look(); }
        // ---------------- left: what counts for the whole story
        async Task cast(int i, string f)
        {
            if (tale.cast.Where((x, k) => k != i).Any(x => plain(x.name) == plain(NameOf(f)))) throw new Problem("Choose two different characters."); var c = new StoryCast { f = f, name = NameOf(f) }; if (i < tale.cast.Count) tale.cast[i] = c; else tale.cast.Add(c); Changed(); await SaveTale(); Render();
        }
        var place = Area(tale.place, 3, v => { tale.place = v; change(); }, "For example: city park, autumn leaves, day"); var theme = Item(tale.cast[0].f)?.theme; var fit = PlacesFor(theme); string named = fit.FirstOrDefault(x => x.prompt == tale.place)?.name ?? "";
        var known = Pick(new[] { ("", "In my own words") }.Concat(fit.Select(x => (x.name, x.name))), named, v => { var s = fit.FirstOrDefault(x => x.name == v); if (s != null) place.Text = s.prompt; });
        var sizes = tales.can.sizes.Count == 0 ? null : Field("Size of moving drawings", Pick(tales.can.sizes.Select(x => (x.id, x.name)), tale.size, v => { tale.size = v; change(); }), "The film is always 1920 x 1080. A larger size gives clearer faces and takes longer. The sizes in this list fit your graphics card.");
        var side = Col(12, Field("Title", Box(tale.title, v => { tale.title = v; Changed(); }, "My story", 60)),
            CastSlot(tale.cast[0].f, tale.cast[0].name, "First character", f => cast(0, f), null), tale.cast.Count > 1 ? CastSlot(tale.cast[1].f, tale.cast[1].name, "Second character", f => cast(1, f), async () => { tale.cast.RemoveAt(1); foreach (var x in tale.shots) if (x.who.Contains(1)) { x.who = new List<int> { 0 }; if (tales.one.All(a => a.name != x.act) && x.act != "own") { x.act = tales.one[0].name; x.distance = tales.one[0].distance; } } Changed(); await SaveTale(); Render(); }) : CastSlot(null, "", "Second character (optional)", f => cast(1, f), null),
            Field("Place", Col(6, known, place), "The place is the same in every shot, so the film looks like one piece."),
            Row(Field("Light", Pick(new[] { ("", "As in the place"), ("morning", "Morning"), ("golden", "Golden hour"), ("overcast", "Cloudy"), ("rain", "Rain"), ("night", "Night"), ("neon", "Neon lights") }, tale.light ?? "", v => { tale.light = v; change(); })), Field("Rating", Pick(Same(Ratings), tale.rating, v => { tale.rating = v; change(); }))),
            Field("Style", Pick(new[] { ("", "Standard") }.Concat(styles.Select(x => (x.id, x.name))), tale.style ?? "", v => { tale.style = v; change(); })), sizes,
            Tick("Show the title at the start", tale.heading, v => { tale.heading = v; change(); }), Tick("Show the captions", tale.captions, v => { tale.captions = v; change(); }), CanNote());
        side.IsEnabled = !made; var panel = Col(12, Bar(B(T("All stories"), async () => { await SaveTale(); tale = null; Render(); }, "", "Back to the list. This story is kept as it is")), side, Bar(HelpButton("story")));
        // ---------------- the top: how far it is
        var sum = One(" ", "soft", 13); var stage = One(" "); var fill = new Border { Background = Brush("lemon"), CornerRadius = new CornerRadius(4), HorizontalAlignment = HorizontalAlignment.Left, Height = 8, Width = 0 }; var track = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(4), Height = 8, Child = fill };
        var make = B(T("Make the film", "dark", 14, true), async () => { await DoTale("make"); Render(); }, "main", "Draws what is missing, makes the shots move and puts the film together. You can go on working in the other tabs");
        var draw = B(T("Draw the pictures"), async () => { await DoTale("draw"); look(); }, "", "A quick picture of every shot, so you can check the story before the slow part starts. Only what is missing or was changed is drawn");
        var stop = B("Stop", async () => { await DoTale("stop"); Render(); }, "", "Stops the work on this story. What is ready stays"); var play = B("Play the film", () => Api.Do($"/api/stories/{tale.id}/open", new { play = true }), "", "Opens the finished film in your video player");
        var quick = B(T("Quick preview"), async () => { await DoTale("preview"); Render(); }, "", "A small, rough version of the whole film, much sooner than the film itself. Check what happens and how the shots follow each other, change what you like, then make the film");
        var peek = B("Play the preview", () => Api.Do($"/api/stories/{tale.id}/open", new { play = true, preview = true }), "", "Opens the quick preview in your video player"); var folder = B("Show in folder", () => Api.Do($"/api/stories/{tale.id}/open", new { play = false }), "", "Opens the folder Stories in Windows with this film selected");
        var away = B("Remove story", async () => { if (!Dialog.Sure($"Remove the story \"{tale.title}\" with its pictures? This can't be undone. Films you made stay in the folder Stories.", "Remove")) return; taleTimer?.Stop(); taleDirty = false; await Api.Do($"/api/stories/{tale.id}/remove"); tale = null; await Poll(); Render(); });
        // ---------------- the shots
        var rows = new StackPanel(); var follow = new List<Action>();
        async Task again(Action what) { what(); Changed(); await SaveTale(); Render(); }
        for (int k = 0; k < tale.shots.Count; k++) { var card = ShotCard(tale.shots[k], k, change, again, follow); rows.Children.Add(card); }
        var more = B(T("Add a shot"), () => again(() => tale.shots.Add(new StoryShot { act = tales.one[0].name, distance = tales.one[0].distance, who = new List<int> { tale.shots.Last().who.Contains(0) && tale.cast.Count > 1 ? 1 : 0 } })), "", $"Up to {tales.most} shots", !made && tale.shots.Count < tales.most);
        look = () =>
        {
            if (tale == null) return; double all = tale.shots.Sum(x => x.seconds); bool busy = tale.shots.Any(x => x.state == "waiting" || x.state == "working"), much = all > tales.longest;
            sum.Text = $"{Many(tale.shots.Count, "shot")}, {N(all)} of at most {tales.longest} seconds" + (much ? ". Too long: make shots shorter or take one out" : tale.left > 0 ? $". About {(tale.left < 50 ? "1 min" : Span(tale.left))} of work" : ""); sum.Foreground = Brush(much ? "bad" : "soft");
            stage.Text = tale.making ? $"{(tale.quick ? "Quick preview. " : "")}{tale.stage}, {Math.Floor(100 * tale.part)}% of all" : !string.IsNullOrEmpty(tale.error) ? tale.error : busy ? "Drawing" : tale.shots.All(x => string.IsNullOrEmpty(x.pic)) ? "Start with Draw the pictures or Quick preview, or make the whole film at once" : tale.newest == "preview" && tale.preview != "" ? "The quick preview is ready. Play it, then press Make the film" : !string.IsNullOrEmpty(tale.film) ? "The film is ready" : "Check the pictures, then press Quick preview or Make the film"; stage.ToolTip = stage.Text; stage.Foreground = Brush(!tale.making && !string.IsNullOrEmpty(tale.error) ? "bad" : "text");
            Glide.Width(fill, tale.making ? track.ActualWidth * tale.part : 0); make.IsEnabled = Ready && !tale.making && !much; draw.IsEnabled = Ready && !tale.making && !much && tale.shots.Any(x => x.state == "" || x.stale); quick.IsEnabled = make.IsEnabled; peek.IsEnabled = tale.preview != "" && !(tale.making && tale.quick); stop.IsEnabled = tale.making || busy; play.IsEnabled = folder.IsEnabled = !string.IsNullOrEmpty(tale.film);
            foreach (var a in follow) a();
        };
        var top = Col(8, Join(H2("Story"), draw, quick, make, stop, peek, play, folder, away), sum, stage, track); bool asking = false;
        Follow(top, async () =>
        {
            look(); if (asking || taleDirty || taleSaving || tale == null) return; asking = true; var mine = tale; int turn = taleTurn;
            try { var r = await Api.Get<StoryInfo>("/api/stories/" + mine.id); if (tale != mine || taleDirty || taleSaving || turn != taleTurn) return; Take(r, true); if (tale.making != made && View == "story" && !Busy) { Render(); return; } look(); } catch (Problem) { /* the app is closing, or the story is gone */ } finally { asking = false; }
        });
        Put(Keep(panel, "story"), 384, new DockPanel { Children = { Docked(new Border { Padding = new Thickness(14, 14, 14, 10), Child = top }), Keep(Col(0, rows, Bar(more)), "shots" + tale.id) } }, null, 0, true); look();
    }
    Task ShowTale(StoryInfo t) { tale = t; taleDirty = false; Go("story"); return Task.CompletedTask; }
    static Border Docked(Border b) { DockPanel.SetDock(b, Dock.Top); return b; }

    Border ShotCard(StoryShot x, int k, Action change, Func<Action, Task> again, List<Action> follow)
    {
        bool two = x.who.Count > 1, own = x.act == "own", on = !tale.making; var acts = two ? tales.two : tales.one;
        // the picture, always in the same place and size
        var pic = new Image { Stretch = Stretch.UniformToFill }; RenderOptions.SetBitmapScalingMode(pic, BitmapScalingMode.HighQuality); AutomationProperties.SetName(pic, $"Shot {k + 1}"); var none = Soft("Not drawn yet"); none.HorizontalAlignment = HorizontalAlignment.Center; none.VerticalAlignment = VerticalAlignment.Center;
        var see = B(new Grid { Width = ShotWide - 8, Height = ShotHigh - 8, ClipToBounds = true, Children = { none, pic } }, () => { if (!string.IsNullOrEmpty(x.pic)) Whole($"/img/story/{tale.id}/{x.id}?v={x.pic}", $"Shot {k + 1}"); }, "card", "Show the whole picture"); see.Width = ShotWide; see.Height = ShotHigh; see.Padding = new Thickness(2); AutomationProperties.SetName(see, $"Picture of shot {k + 1}");
        var say = One(" ", "soft", 13); string shown = null; int frame = 0; bool loading = false;
        var redraw = B("Draw this picture again", async () => { await DoTale("draw", x.id); }, "", "Another picture for this shot. The others stay"); var move = B("Move this shot again", async () => { if (x.state == "draft") throw new Problem("This picture is still a draft. Make the film finishes it first."); await DoTale("move", x.id); }, "", "Another movement from the same picture"); async Task shift(int by) => await again(() => { tale.shots.RemoveAt(k); tale.shots.Insert(k + by, x); });
        var icons = Icons(redraw, move, B("Move up", () => shift(-1), "", "This shot comes earlier", on && k > 0), B("Move down", () => shift(1), "", "This shot comes later", on && k < tale.shots.Count - 1), null, B("Remove shot", async () => { if (string.IsNullOrEmpty(x.pic) || Dialog.Sure($"Remove shot {k + 1} and its picture? This can't be undone.", "Remove")) await again(() => tale.shots.RemoveAt(k)); }, "", "Takes this shot out of the story", on && tale.shots.Count > 1));
        follow.Add(async () =>
        {
            bool busy = x.state == "waiting" || x.state == "working", moves = x.move && tales.can.move; redraw.IsEnabled = Ready && !tale.making; move.IsEnabled = Ready && !tale.making && !busy && moves && x.state == "ready" && !x.stale;
            say.Text = busy ? x.state == "waiting" ? "Waiting" : $"{x.stage}, {Math.Floor(100 * Math.Min(1, x.part))}%" : !string.IsNullOrEmpty(x.error) ? x.error : x.stale ? "Changed. It is drawn again" : x.state == "draft" ? "Draft, finished with the film" : x.state == "ready" ? x.moved && moves ? "Ready, and it moves" : moves ? "Picture ready" : "Ready, the camera moves" : " "; say.ToolTip = say.Text; say.Foreground = Brush(!busy && !string.IsNullOrEmpty(x.error) ? "bad" : !busy && x.stale ? "lemon" : "soft");
            if (x.state == "working" && Preview && x.frame > 0) { if (loading || x.frame == frame) return; loading = true; int n = x.frame; string j = x.job; try { var p = await Task.Run(async () => Pics.Decode(await Api.Bytes($"/img/live/{j}?n={n}"), 0)); if (x.job == j) { pic.Source = p; frame = n; shown = null; none.Visibility = Visibility.Hidden; } } catch (Exception) { /* just finished */ } finally { loading = false; } return; }
            frame = 0; string want = string.IsNullOrEmpty(x.pic) ? "" : x.pic; if (want == shown) return; shown = want; none.Visibility = want == "" ? Visibility.Visible : Visibility.Hidden; if (want == "") pic.Source = null; else Pics.Fill(pic, $"/img/story/{tale.id}/{x.id}?small=1&v={want}", 480);
        });
        // what happens
        var act = Pick(acts.Select(a => (a.name, a.name)).Concat(new[] { ("own", "Write my own") }), x.act, v => { var a = acts.FirstOrDefault(y => y.name == v); if (v == "own" && string.IsNullOrEmpty(x.tags)) x.tags = acts.FirstOrDefault(y => y.name == x.act)?.tags ?? ""; if (a != null) x.distance = a.distance; if (v == "own" || own) x.motion = ""; x.act = v; Run(() => again(() => { })); });
        var names = tale.cast.Select(c => c.name).ToList(); var who = Pick(names.Select((n, i) => (i.ToString(), n)).Concat(names.Count > 1 ? new[] { ("both", "Both") } : new (string, string)[0]), two ? "both" : x.who[0].ToString(), v => { bool both = v == "both"; x.who = both ? new List<int> { 0, 1 } : new List<int> { int.Parse(v) }; if (both != two && !own) { var a = (both ? tales.two : tales.one)[0]; x.act = a.name; x.distance = a.distance; } Run(() => again(() => { })); });
        var far = Pick(tales.distances.Select(d => (d.id, d.name)), x.distance, v => { x.distance = v; change(); }); var camera = Pick(tales.cameras.Select(d => (d.id, d.name)), x.camera, v => { x.camera = v; change(); }); var secs = Pick(new[] { 2, 2.5, 3, 3.5, 4, 4.5, 5 }.Select(v => (N(v), N(v) + " seconds")), N(x.seconds), v => { x.seconds = double.Parse(v, System.Globalization.CultureInfo.InvariantCulture); change(); });
        var words = own ? Row(Field("What the picture shows", Area(x.tags, 2, v => { x.tags = v; change(); }, "For example: holding umbrella, looking up")), Field("How it moves (optional)", Area(x.motion, 2, v => { x.motion = v; change(); }, "For example: She opens the umbrella and smiles", false), "One or two plain sentences about what changes in the picture. The app adds who it is.")) : null;
        var ticks = Bar(Tick("Moving drawing", x.move && tales.can.move, v => { x.move = v; change(); }, "On: the characters move. Off: the camera glides over the picture, which is much faster"), Tick("Fade to the next shot", x.fade, v => { x.fade = v; change(); }, "Off: a hard cut, which is usual inside one scene. A fade says that time goes by")); ((CheckBox)ticks.Children[0]).Margin = new Thickness(0, 0, 22, 8); ((UIElement)ticks.Children[0]).IsEnabled = tales.can.move; ToolTipService.SetShowOnDisabled(ticks.Children[0], true); if (k == tale.shots.Count - 1) ticks.Children[1].Visibility = Visibility.Hidden;
        var form = Col(9, Row(Field("What happens", act), Field("Who", who), Field("How close", far)), words, Row(Field("Camera", camera), Field("Length", secs), Field("Caption (optional)", Box(x.caption, v => { x.caption = v; Changed(); }, "What is said or thought", 120))), ticks); form.IsEnabled = on; form.Margin = new Thickness(14, 0, 0, 0);
        var left = Col(6, see, new Border { Height = 18, Width = ShotWide, Child = say }, icons); left.Width = ShotWide; DockPanel.SetDock(left, Dock.Left); var number = T((k + 1).ToString(), "lemon", 18, true); number.Width = 28; number.TextAlignment = TextAlignment.Center; number.Margin = new Thickness(0, 0, 8, 0); DockPanel.SetDock(number, Dock.Left);
        var card = new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(10), Padding = new Thickness(10), Margin = new Thickness(0, 0, 0, 10), Child = new DockPanel { Children = { number, left, form } } }; AutomationProperties.SetName(card, $"Shot {k + 1}"); return card;
    }
}
