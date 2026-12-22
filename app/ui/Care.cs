// The queue, removed pictures, collections, comparing, video files, backup, storage and new versions of the app.
using System; using System.Collections.Generic; using System.Diagnostics; using System.IO; using System.Linq; using System.Threading.Tasks;
using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Input; using System.Windows.Media;
using static U;

public class Gone { public string f, name, theme, rating; public double t; public bool film, moves; }
public class Collection { public string name; public List<string> files; }
public class GoneRow { public string kept, f; public object[][] slots; } public class Went { public List<GoneRow> kept; public int n; public List<string> stay; }
public class Files { public List<string> files; public int n; }
public class BackupState { public bool busy; public string what, error, note, folder; public int done, total; public double at; }
public class BackupLook { public int missing; public string settings; }
public class StoreRow { public string id, name, about, clear, warn; public double size; public int files; }
public class StoreList { public List<StoreRow> rows; public double free, total; }
public class Freed { public double freed; }
public class Newest { public string now, version, notes, what; public bool @new, busy; public double size, done, total; }
public class KeptNow { public int n; public string f, old, how, title, kept; }

partial class Studio
{
    static string Size(double b) => b >= 1e9 ? $"{b / 1e9:0.0} GB" : b >= 1e6 ? $"{b / 1e6:0} MB" : b > 0 ? "less than 1 MB" : "0 MB";
    static DateTime When(double t) => new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddSeconds(t).ToLocalTime();
    public static string Span(double s) => s < 50 ? "under a minute" : s < 5400 ? $"{Math.Max(1, Math.Round(s / 60)):0} min" : $"{s / 3600:0.0} h";

    // ------------------------------------------------------------ the queue
    public bool Paused, Notify = true, Updates = true; double until, left0; int savedAt = -1; bool wasBusy;
    /// What the button at the top says
    string Busy1(int n) => Paused ? $"Paused, {n} waiting" : $"Making {n}, {(left0 < 50 ? "1 min" : Span(left0))}";
    IEnumerable<Job> InLine() => Jobs.Concat(Fix).Where(j => j.Live).OrderBy(j => j.place);
    public void QueueDialog()
    {
        new Dialog("Queue", d =>
        {
            var rows = new StackPanel(); var sum = T("", "text", 14, true); string seen = null; string hour = "";
            async Task order(IEnumerable<string> ids) { await Api.Do("/api/queue", new { order = ids.ToList() }); await Poll(); }
            async Task to(string id, int at) { var ids = InLine().Where(j => j.status == "waiting").Select(j => j.id).ToList(); int was = ids.IndexOf(id); if (was < 0) return; ids.Remove(id); ids.Insert(Math.Max(0, Math.Min(ids.Count, at)), id); await order(ids); }
            var pause = new ContentControl { Focusable = false }; var later = Box("", v => hour = v, "22:30", 5); later.Width = 66; AutomationProperties.SetName(later, "Start again at");
            void fill()
            {
                var list = InLine().ToList(); sum.Text = list.Count == 0 ? "Nothing is waiting" : $"{Many(list.Count, "picture or animation", "pictures and animations")}, about {Span(left0)} of work" + (Paused ? ". Paused" + (until > 0 ? " until " + When(until).ToString("HH:mm") : "") : "");
                string sig = string.Join(",", list.Select(j => j.id + j.status)) + Paused + until; if (sig == seen) return; seen = sig; rows.Children.Clear(); var waiting = list.Where(j => j.status == "waiting").ToList();
                pause.Content = Paused ? B("Go on", async () => { await Api.Do("/api/queue", new { paused = false }); await Poll(); }, "main", "Starts with the first one in the list") : B("Pause", async () => { await Api.Do("/api/queue", new { paused = true }); await Poll(); }, "", "What is being drawn now is finished first. Nothing is lost");
                foreach (var j in list)
                {
                    int i = waiting.IndexOf(j); bool wait = i >= 0; var pic = Head(Face(j.title), j.title ?? "", 34); pic.Margin = new Thickness(0, 0, 10, 0); DockPanel.SetDock(pic, Dock.Left); var say = Soft(""); Follow(say, () => { var n = Jobs.Concat(Fix).FirstOrDefault(x => x.id == j.id); if (n?.Live == true) say.Text = $"{(n.kind == "anim" ? "Animation" : n.kind == "wall" ? "Wallpaper" : n.kind == "edit" ? "Edit" : IsScene(n) ? "Scene" : "Picture")}, {(n.status == "waiting" ? Paused ? "waits until you go on" : "waiting" : Stage(n).ToLowerInvariant())}, {Span(n.left)}"; });
                    var buttons = Bar(B("Move to the top", () => to(j.id, 0), "", "This one is next", i > 0), B("Move up", () => to(j.id, i - 1), "", "One place up", i > 0), B("Move down", () => to(j.id, i + 1), "", "One place down", wait && i < waiting.Count - 1), B("Stop", async () => { if (Dialog.Sure($"Stop making {j.title}?" + (wait ? "" : " What is done so far is lost."), "Stop")) { await Act(j.id, "cancel"); await Poll(); } })); buttons.Margin = new Thickness(8, 0, -8, -8); buttons.VerticalAlignment = VerticalAlignment.Center; DockPanel.SetDock(buttons, Dock.Right);
                    var text = Col(1, T(j.title ?? "", "text", 14, true), say); text.VerticalAlignment = VerticalAlignment.Center;
                    var row = new Border { Background = Brush("raise"), BorderBrush = Brush(wait ? "raise" : "lemon"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(8), Padding = new Thickness(10, 7, 10, 7), Margin = new Thickness(0, 0, 0, 6), AllowDrop = wait, Cursor = wait ? Cursors.SizeNS : null, ToolTip = wait ? "Drag it to another place" : null, Child = new DockPanel { Children = { pic, buttons, text } } };
                    if (wait) Drag(row, () => "q:" + j.id); row.DragEnter += (s, e) => row.BorderBrush = Brush("lemon"); row.DragLeave += (s, e) => row.BorderBrush = Brush("raise"); row.Drop += (s, e) => { row.BorderBrush = Brush("raise"); if (e.Data.GetData(typeof(string)) is string x && x.StartsWith("q:")) { string id = x.Substring(2); Dispatcher.BeginInvoke(new Action(() => Run(() => to(id, i)))); } };
                    rows.Children.Add(row);
                }
            }
            Follow(rows, fill); var stay = new ScrollViewer { MaxHeight = 430, MinHeight = 120, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = rows };
            return Col(14, sum, stay, Bar(pause, B("Animations last", () => order(InLine().Where(j => j.status == "waiting").OrderBy(j => j.kind == "anim" ? 1 : 0).Select(j => j.id)), "", "Pictures go first, and the long animations follow"), Label("Pause until", "A time today or tomorrow, such as 22:30. The app has to stay open, and the computer on"), later, B(T("Set"), async () =>
                {
                    if (!TimeSpan.TryParse(hour.Trim().Replace('.', ':'), out var at) || at.TotalHours >= 24 || !hour.Contains(":") && !hour.Contains(".")) throw new Problem("Write a time, such as 22:30."); var day = DateTime.Today + at; if (day < DateTime.Now) day = day.AddDays(1);
                    await Api.Do("/api/queue", new { paused = true, until = (day.ToUniversalTime() - new DateTime(1970, 1, 1)).TotalSeconds }); await Poll(); later.Text = "";
                }, "", "Pauses now, and goes on by itself at that time")),
                Tick("Tell me when everything is finished", Notify, v => Run(async () => { Notify = v; await Api.Do("/api/option", new { key = "notify", value = v }); }), "A message from Windows, when this window is not in front"), Bar(B("Close", () => d.Close(), "main", "The work goes on")));
        }, 640).ShowDialog();
    }
    System.Windows.Forms.NotifyIcon bell;
    /// A message from Windows, when the person is doing something else
    void Ring(string text)
    {
        if (!Notify || IsActive && WindowState != WindowState.Minimized) return; string icon = Path.Combine(Program.Home, "app", "icon.ico"); bell?.Dispose();
        var mine = bell = new System.Windows.Forms.NotifyIcon { Text = "SpaceLemon Studio", Icon = File.Exists(icon) ? new System.Drawing.Icon(icon) : System.Drawing.SystemIcons.Information, Visible = true }; void go() { if (WindowState == WindowState.Minimized) WindowState = WindowState.Normal; Activate(); Go("create"); }
        mine.BalloonTipClicked += (s, e) => go(); mine.Click += (s, e) => go(); mine.ShowBalloonTip(8000, "SpaceLemon Studio", text, System.Windows.Forms.ToolTipIcon.None); Rang = text; Run(async () => { await Task.Delay(20000); mine.Visible = false; mine.Dispose(); });
    }
    public string Rang;
    /// After every look at the engine
    async Task AfterPoll(State s)
    {
        Paused = s.paused; until = s.until; left0 = s.left; Notify = s.notify; Updates = s.updates; bool busy = s.jobs.Any(j => j.Live);
        if (wasBusy && !busy) { int ok = s.jobs.Count(j => j.Done || j.Draft), bad = s.jobs.Count(j => j.status == "failed"); Ring("Everything is finished." + (ok > 0 ? $" {Many(ok, "picture or animation", "pictures and animations")} to look at in Create." : "") + (bad > 0 ? $" {bad} did not work." : "")); } wasBusy = busy;
        // pictures that were drawn again from the library are there by themselves
        if (s.saved == null || savedAt < 0) { savedAt = s.saved?.Select(x => x.n).DefaultIfEmpty(0).Max() ?? -1; return; }
        var news = s.saved.Where(x => x.n > savedAt).ToList(); if (news.Count == 0) return; savedAt = news.Max(x => x.n); await Task.WhenAll(LoadLib(), LoadSheets());
        foreach (var x in news) { if (x.how == "replace") { if (open == x.old) open = x.f; int i = picked.IndexOf(x.old); if (i >= 0) picked[i] = x.f; } prompts.Remove(x.old); }
        var one = news.Last(); want = true;
        Toast(news.Count > 1 ? $"{news.Count} new pictures are in Characters." : one.how == "replace" ? $"{one.title} is drawn again, and took the place of the old picture." : $"A new version of {one.title} is in Characters.", View == "library" && open == one.f ? one.how == "replace" ? "Undo" : null : "Show",
            View == "library" && open == one.f ? one.how != "replace" ? (Func<Task>)null : async () => { await Api.Do("/api/library/undo", new { one.f, one.old, one.kept }); await Task.WhenAll(LoadLib(), LoadSheets()); open = one.old; Render(); } : () => { fTheme = fRating = fText = fShow = fTags = ""; fName = one.title; tagged = null; libCentre = null; open = one.f; Go("library"); return Task.CompletedTask; });
    }
    /// Draws a picture of the library again at once. It goes into the library by itself
    bool againFace = true;
    void RetryDialog(string f)
    {
        var x = Item(f); if (x == null) return; bool sheets_ = Sheets.Any(s => s.slots.Any(y => y?.sticker == f));
        new Dialog("Draw again", d =>
        {
            async Task go(string how)
            {
                var p = await PromptOf(f); if (string.IsNullOrWhiteSpace(p.prompt)) throw new Problem("The prompt of this picture is not known. Use Create new version and write one."); d.Close();
                await Api.Post<Started>("/api/generate", new { old = f, sheet = "", theme = x.theme, x.rating, p.prompt, p.common, p.negative_how, p.negative_own, mode = "new", p.pose, shape = p.shape ?? "", scene = p.scene ?? "", light = p.light ?? "", shot = p.shot ?? "full", crop = Crop, face = againFace ? FaceLevel == "off" ? "normal" : FaceLevel : "off", clothes = SameClothes, count = 1, review = false, auto = how }); await Poll(); Render();
            }
            var pic = Pics.Show(Thumb(f), 200, 120, x.name); pic.Margin = new Thickness(0, 0, 14, 0); DockPanel.SetDock(pic, Dock.Left);
            var two = Row(Fat("Save as new", "The old picture stays. You keep both", () => go("new"), true), Fat("Overwrite", "The new one takes its place" + (sheets_ ? ", also on your sheets" : "") + (x.anim > 0 ? ". Its animation goes too" : ""), () => go("replace"), false));
            return Col(14, new DockPanel { Children = { pic, Col(8, T($"{x.name} is drawn again at once, with the same prompt and a new seed."), Soft("When it is finished it goes straight into Characters."), Tick("Keep the face of the character", againFace, v => againFace = v, "Switch it off when the face is what went wrong")) } }, two, Soft("An overwritten picture moves to Removed pictures, so you can still bring it back."), Bar(B("Cancel", () => d.Close())));
        }, 520).ShowDialog();
    }
    /// A large button with a line about what it does
    static Button Fat(string text, string about, Func<Task> click, bool main)
    {
        var b = B(Col(2, T(text, main ? "dark" : "text", 15, true), T(about, main ? "dark" : "soft", 12)), click, main ? "main" : ""); b.Padding = new Thickness(12, 9, 12, 10); b.HorizontalContentAlignment = HorizontalAlignment.Left; b.VerticalContentAlignment = VerticalAlignment.Top; b.ToolTip = about; AutomationProperties.SetName(b, text); return b;
    }

    // ------------------------------------------------------------ side by side
    void CompareDialog(List<string> files)
    {
        var items = files.Select(Item).Where(x => x != null && !x.f.StartsWith("job:")).Take(4).ToList(); if (items.Count < 2) throw new Problem("Choose two to four pictures to compare."); var look = Matrix.Identity; var pics = new List<Image>(); Point? from = null; Matrix was = look;
        new Dialog("Compare", d =>
        {
            void show() { foreach (var p in pics) p.RenderTransform = new MatrixTransform(look); }
            async Task take(List<LibItem> go, string done)
            {
                var kept = new List<(string kept, string f)>(); string why = null; foreach (var x in go) try { kept.Add(((await Api.Post<Kept>("/api/remove", new { x.f })).kept, x.f)); } catch (Problem e) { why = e.Message; }
                d.Close(); if (go.Any(x => x.f == open)) open = items.Except(go).FirstOrDefault()?.f; picked.Clear(); await LoadLib(); Render(); if (kept.Count == 0) throw new Problem(why);
                Toast(done + (why != null ? " One stays: " + why : ""), "Undo", async () => { foreach (var k in kept) await Api.Do("/api/restore", new { k.kept, k.f }); await LoadLib(); Render(); });
            }
            var row = Row(items.Select(x =>
            {
                var pic = Pics.Show(Full(x.f), 0, double.NaN, x.name); pics.Add(pic); var box = new Grid { ClipToBounds = true, Height = Math.Max(300, ActualHeight * .58), Background = Brush("mat"), Cursor = Cursors.SizeAll, Children = { pic } };
                box.MouseWheel += (s, e) => { e.Handled = true; var at = e.GetPosition(box); double k = Math.Min(12, Math.Max(1, look.M11 * (e.Delta > 0 ? 1.2 : 1 / 1.2))), by = k / look.M11; var o = VisualTreeHelper.GetOffset(pic); if (k <= 1.001) look = Matrix.Identity; else look.ScaleAt(by, by, at.X - o.X, at.Y - o.Y); show(); };
                box.MouseLeftButtonDown += (s, e) => { from = e.GetPosition(d); was = look; box.CaptureMouse(); }; box.MouseLeftButtonUp += (s, e) => { from = null; box.ReleaseMouseCapture(); };
                box.MouseMove += (s, e) => { if (from is Point p && look.M11 > 1) { var v = e.GetPosition(d) - p; look = was; look.Translate(v.X, v.Y); show(); } };
                var star = new ContentControl { Focusable = false }; void stars() { star.Content = B(x.fav ? "Remove from favourites" : "Add to favourites", async () => { await Love(new List<string> { x.f }, null, !x.fav); stars(); }, "", "A star for this picture"); } stars(); var rest = items.Where(y => y != x).ToList();
                return Col(8, box, Col(1, T(x.name, "text", 14, true), Soft($"{x.theme}, {Rated(x.rating)}, {When(x.t):d MMM HH:mm}")), Bar(B(T("Keep only this"), async () => { if (Dialog.Sure($"Keep this picture of {x.name} and remove the other {(rest.Count == 1 ? "one" : rest.Count.ToString())}? They move to Removed pictures.", "Remove the rest")) await take(rest, $"{Many(rest.Count, "picture")} moved out of Characters."); }, "", "The others move to Removed pictures"), star, B("Remove from Characters", async () => { if (Dialog.Sure($"Remove this picture of {x.name}? It moves to Removed pictures.", "Remove")) await take(new List<LibItem> { x }, "Moved out of Characters."); })));
            }));
            return Col(12, Soft("Turn the wheel to look closer, and drag to move. All pictures move together."), row, Bar(B("Close", () => d.Close(), "main")));
        }, Math.Min(ActualWidth * .95, 120 + items.Count * 420)).ShowDialog();
    }

    // ------------------------------------------------------------ deleting
    /// Deletes pictures. heads: they were ticked as characters, so the whole characters can go. who: this character, with everything
    async Task DeleteDialog(List<string> files, bool heads = false, string who = null)
    {
        var names = who != null ? new List<string> { who } : files.Select(NameOf).Distinct().ToList(); bool whole_ = who != null, good = false, off = true, go = false;
        List<LibItem> these() => whole_ ? Lib.Where(x => names.Contains(x.name)).ToList() : files.Select(Item).Where(x => x != null).ToList();
        int used(List<LibItem> l) => l.Count(x => Sheets.Any(s => s.slots.Any(y => y?.sticker == x.f)));
        string whose = names.Count == 1 ? names[0] : Many(names.Count, "character");
        new Dialog(whole_ ? "Delete character" : heads ? "Delete" : files.Count == 1 ? "Delete picture" : "Delete pictures", d =>
        {
            var say = T("", "text", 15, true); var more = Soft(""); CheckBox sheet = null; sheet = Tick("Take them off the character sheets too", off, v => { off = v; tell(); }, "Their places on the sheets become empty. If you switch this off, pictures that are on a sheet stay");
            void tell()
            {
                var l = these(); int n = l.Count, on = used(l), films = l.Count(x => x.anim > 0); sheet.Visibility = on > 0 ? Visibility.Visible : Visibility.Collapsed;
                say.Text = whole_ ? $"Delete {whose}{(n > 0 ? $" and all {(names.Count == 1 ? "their" : "of their")} pictures" : "")}?" : n == 1 ? $"Delete this picture of {l[0].name}?" : $"Delete {Many(n, "picture")} of {whose}?";
                more.Text = (n > 0 ? $"{Many(n, "picture")}{(films > 0 ? $", {films} with an animation" : "")}. " : "") + (on > 0 ? $"{(on == 1 ? "1 is" : on + " are")} on a character sheet. " : "") + (whole_ ? $"{(names.Count == 1 ? "This character is" : "They are")} no longer in the lists of {LibName}; other libraries keep them. " : "") + (n == 0 ? "" : good ? "The pictures are gone from this computer, and this can't be undone." : "You find the pictures under Removed pictures, and can put them back.");
            }
            var ways = new ContentControl { Focusable = false }; void choice() => ways.Content = Tabs(whole_ ? "all" : "one", v => { whole_ = v == "all"; choice(); tell(); }, ("one", "Only the ticked pictures", "One picture for each tick"), ("all", names.Count == 1 ? "The whole character" : "The whole characters", "Every picture of the characters you ticked")); choice();
            tell(); var yes = B("Delete", () => { go = true; d.Close(); }, "main", "Deletes what it says above"); yes.IsDefault = true;
            return Col(14, say, !heads ? null : ways, more, sheet,
                whole_ && who != null && these().Count == 0 ? null : Tick("Delete for good, not to Removed pictures", good, v => { good = v; tell(); }, "Frees the space on the disk. This can't be undone"), Bar(yes, B("Cancel", () => d.Close())));
        }, 520).ShowDialog();
        if (!go) return;
        var done = new List<(string who, Went r)>(); Problem wrong = null;
        try { if (whole_) foreach (var n in names) done.Add((n, await Api.Post<Went>("/api/delete", new { person = n, off_sheets = off, good }))); else done.Add(("", await Api.Post<Went>("/api/delete", new { files, off_sheets = off, good }))); } catch (Problem e) { wrong = e; }
        async Task fresh() { await Task.WhenAll(LoadLib(), LoadSheets(), LoadFolders()); if (open != null && Item(open) == null) open = null; if (fName != "" && Lib.All(x => x.name != fName)) { fName = ""; libCentre = null; } bool lost(string l) => l.StartsWith("p:") && People.All(p => "p:" + p.name != l); if (lost(mLast)) mLast = ""; if (lost(mLabel)) { mLabel = ""; mVer = null; mGen = null; mPlace = null; mGot = ""; mMine.Clear(); } picked.RemoveAll(f => Item(f) == null); Render(); }
        await fresh(); int gone = done.Sum(x => x.r.n); var stay = done.SelectMany(x => x.r.stay).ToList(); if (wrong != null && done.Count == 0) throw wrong;
        string text = (whole_ ? (done.Count == 1 ? done[0].who : Many(done.Count, "character")) + (stay.Count > 0 ? ": " + Many(gone, "picture") + " deleted." : " deleted.") : Many(gone, "picture") + " deleted.") + (stay.Count > 0 ? $" {stay.Count} {(stay.Count == 1 ? "stays" : "stay")}: {stay[0]}" : "") + (wrong != null ? " " + wrong.Message : "");
        if (good || gone == 0 && !whole_) Toast(text); else Toast(text, "Undo", async () => { foreach (var x in done) await Api.Do("/api/delete/undo", new { person = x.who, x.r.kept }); await fresh(); });
    }

    // ------------------------------------------------------------ removed pictures
    async Task RemovedDialog()
    {
        var all = await Api.Get<List<Gone>>("/api/removed"); var on = new HashSet<string>(); string text = ""; bool changed = false;
        new Dialog("Removed pictures", d =>
        {
            var list = all; VGrid grid = null; var count = Fit(Soft(""), "10,000 pictures, 10,000 ticked"); Button back = null, wipe = null;
            void fill(bool top) { list = all.Where(x => $"{x.name} {x.theme} {Rated(x.rating)}".IndexOf(text.Trim(), StringComparison.OrdinalIgnoreCase) >= 0).ToList(); grid.Set(list.Count, top); count.Text = Many(list.Count, "picture") + (on.Count > 0 ? $", {on.Count} ticked" : ""); back.IsEnabled = wipe.IsEnabled = on.Count > 0; }
            grid = new VGrid(120, 168, i =>
            {
                var x = list[i]; var label = T(x.name, "text", 12); label.TextWrapping = TextWrapping.NoWrap; label.TextTrimming = TextTrimming.CharacterEllipsis; label.TextAlignment = TextAlignment.Center; DockPanel.SetDock(label, Dock.Bottom); var pic = Pics.Show("/img/removed?small=1&f=" + Api.Enc(x.f)); var g = new Grid { Children = { new DockPanel { Children = { label, pic } } } };
                if (x.film || x.moves) g.Children.Add(Film.Mark()); var b = B(g, () => { if (!on.Remove(x.f)) on.Add(x.f); fill(false); }, "card", $"{x.name}, {x.theme}{(x.rating == "" ? "" : ", " + Rated(x.rating))}. {(x.film ? "Only the animation. " : "")}Removed {When(x.t):d MMM yyyy}"); AutomationProperties.SetName(b, x.name); if (on.Contains(x.f)) { b.BorderBrush = Brush("lemon"); b.Background = Brush("line"); } return b;
            }) { Height = 440 };
            async Task again() { changed = true; on.Clear(); all = await Api.Get<List<Gone>>("/api/removed"); fill(false); }
            back = B(T("Put back", "dark", 14, true), async () => { var r = await Api.Post<Files>("/api/removed/back", new { files = on.ToList() }); await again(); Toast($"{Many(r.files.Count, "picture")} back in Characters."); }, "main", "They go back to where they were, with their animation"); AutomationProperties.SetName(back, "Put back");
            wipe = B("Delete for good", async () => { if (!Dialog.Sure($"Delete {Many(on.Count, "picture")} for good? This can't be undone.", "Delete for good")) return; await Api.Do("/api/removed/wipe", new { files = on.ToList() }); await again(); });
            var find = Box("", v => { text = v; fill(true); }, "Search names and themes"); find.Width = 210; AutomationProperties.SetName(find, "Search removed pictures"); fill(true);
            return Col(12, T(all.Count == 0 ? "Nothing was removed from this library." : "Pictures you removed or replaced. Click the ones you want, then put them back."), Bar(find, B("Select all shown", () => { foreach (var x in list) on.Add(x.f); fill(false); }), B("Clear selection", () => { on.Clear(); fill(false); }), count), grid, Bar(back, wipe, B("Close", () => d.Close())));
        }, 900).ShowDialog();
        if (changed) { await LoadLib(); Render(); }
    }

    // ------------------------------------------------------------ collections
    public List<Collection> Collections = new List<Collection>();
    async Task LoadCollections() { Collections = (await Api.Get<List<Collection>>("/api/collections")).OrderBy(x => x.name, StringComparer.CurrentCultureIgnoreCase).ToList(); }
    async Task Collect(List<string> files, string name)
    {
        if (name == "") return; if (name == "+") { name = Dialog.Ask("New collection", "Name", "For example: Summer pack"); if (name == null) { libFill?.Invoke(); Render(); return; } }
        var r = await Api.Post<Named>("/api/collections", new { name, files }); await LoadCollections(); libCentre = null; Render(); Toast($"{Many(files.Count, "picture")} in {r.name}.", "Show", () => { fTheme = fRating = fName = fText = ""; fShow = "col:" + r.name; fPeople = false; libCentre = null; Go("library"); return Task.CompletedTask; });
    }
    ComboBox CollectPick(Func<List<string>> files) => Pick(new[] { ("", "Add to collection...") }.Concat(Collections.Select(x => (x.name, x.name))).Concat(new[] { ("+", "New collection...") }), "", v => Run(() => Collect(files(), v)), "Add to collection");
    void CollectionsDialog()
    {
        Func<Task> next = null;
        new Dialog("Collections", d =>
        {
            void then(Func<Task> f) { next = f; d.Close(); }
            async Task done() { await LoadCollections(); if (fShow.StartsWith("col:") && Collections.All(x => "col:" + x.name != fShow)) fShow = ""; libCentre = null; Render(); CollectionsDialog(); }
            return Col(12, Soft("Your own groups of pictures, across themes and ratings. Select pictures in Characters and choose \"Add to collection\". The pictures themselves stay where they are."),
                Collections.Count == 0 ? (object)T("There are no collections yet.") : Collections.Select(x => Join(Col(1, T(x.name, "text", 14, true), Soft(Many(x.files.Count(f => Item(f) != null), "picture"))), B(T("Show"), () => { fTheme = fRating = fName = fText = ""; fPeople = false; fShow = "col:" + x.name; then(() => { libCentre = null; Render(); return Task.CompletedTask; }); }, "", "Shows only these pictures"), B("Rename", () => { var n = Dialog.Ask("Rename " + x.name, "New name", x.name); if (n != null) then(async () => { await Api.Do("/api/collections", new { x.name, rename = n }); if (fShow == "col:" + x.name) fShow = "col:" + n; await done(); }); }, "", "Gives the collection another name"),
                    B("Delete collection", () => { if (Dialog.Sure($"Delete the collection {x.name}? The pictures stay in Characters.", "Delete collection")) then(async () => { await Api.Do("/api/collections", new { x.name, drop = true }); await done(); }); }, "", "The pictures stay in Characters"))),
                Bar(B("New collection", () => then(async () => { var n = Dialog.Ask("New collection", "Name", "For example: Summer pack"); if (n != null) await Api.Do("/api/collections", new { name = n }); await done(); }), "main", "Makes an empty collection"), B("Close", () => d.Close())));
        }, 520).ShowDialog();
        if (next != null) Run(next);
    }

    // ------------------------------------------------------------ an animation as a video file
    string cKind = "mp4", cShape = "", cHeight = "1080", cBack = "#ffffff", cOwn = "#ffc2d9", cTimes = "3", cPic = "";
    /// what: new { f } or new { job }
    void ClipDialog(string f, string job, string name)
    {
        new Dialog("Export animation", d =>
        {
            var back = new ContentControl { Focusable = false }; var own = Field("Colour", Box(cOwn, v => cOwn = v, "#ffc2d9", 7), "As a web colour, such as #ffc2d9"); var file = Soft(""); file.TextTrimming = TextTrimming.CharacterEllipsis; file.TextWrapping = TextWrapping.NoWrap;
            FrameworkElement times = Field("Play it", Pick(new[] { ("1", "Once"), ("2", "2 times"), ("3", "3 times"), ("5", "5 times"), ("10", "10 times") }, cTimes, v => cTimes = v), "One after another in the same file. Most websites do not repeat a video by themselves");
            void show() { own.Visibility = cBack == "own" ? Visibility.Visible : Visibility.Collapsed; file.Visibility = cBack == "pic" ? Visibility.Visible : Visibility.Collapsed; file.Text = cPic == "" ? "No picture chosen" : cPic; times.Visibility = cKind == "mp4" ? Visibility.Visible : Visibility.Hidden; }
            void backs()
            {
                if (cKind == "mp4" && cBack == "") cBack = "#ffffff"; var list = new List<(string, string)> { ("#ffffff", "White"), ("#000000", "Black"), ("#17142b", "Night purple"), ("#ffe14d", "Lemon"), ("#ffc2d9", "Pink"), ("#bfe6ff", "Sky blue"), ("own", "Another colour"), ("pic", "A picture") }; if (cKind == "gif") list.Insert(0, ("", "None: see-through"));
                back.Content = Field("Background", Pick(list, cBack, v => { cBack = v; if (v == "pic") { var o = new Microsoft.Win32.OpenFileDialog { Filter = "Pictures|*.png;*.jpg;*.jpeg;*.webp", Title = "Choose a background", InitialDirectory = Directory.Exists(Path.Combine(Program.Home, "wallpapers")) ? Path.Combine(Program.Home, "wallpapers") : "" }; if (o.ShowDialog(d) == true) cPic = o.FileName; } show(); }), "A wallpaper you made without a character in front works well too");
            }
            backs(); show();
            return Col(14, Row(Field("File", Pick(new[] { ("mp4", "MP4 video"), ("gif", "GIF") }, cKind, v => { cKind = v; if (v == "gif" && cHeight != "480") cHeight = "720"; backs(); show(); }), "MP4: sharp and small, for Instagram, TikTok, Etsy and Reddit. GIF: works nearly everywhere, but has only 256 colours"), back), own, file,
                Row(Field("Shape", Pick(new[] { ("", "As the character"), ("square", "Square 1:1"), ("post", "Post 4:5"), ("tall", "Tall 9:16, for stories"), ("wide", "Wide 16:9") }, cShape, v => cShape = v)), Field("Height", Pick(new[] { ("480", "480, small"), ("720", "720"), ("1080", "1080"), ("1440", "1440"), ("1920", "1920, for stories") }, cHeight, v => cHeight = v))), times,
                Bar(B("Export", async () =>
                {
                    string b = cBack == "own" ? cOwn.Trim() : cBack == "pic" ? cPic : cBack; if (cBack == "own" && !System.Text.RegularExpressions.Regex.IsMatch(b, "^#[0-9a-fA-F]{6}$")) throw new Problem("Write the colour as # and six letters or numbers, such as #ffc2d9."); if (cBack == "pic" && cPic == "") throw new Problem("Choose a picture for the background first.");
                    Toast("Making the file"); var r = await Api.Post<Given>("/api/clip", new { f, job, kind = cKind, shape = cShape, height = cHeight, back = b, times = cKind == "mp4" ? cTimes : "1" }); d.Close(); Toast($"{Path.GetFileName(r.folder)} is ready.", "Open folder", () => Api.Do("/api/open-export", new { r.folder }));
                }, "main", "Saves it in the folder Exported characters"), B("Cancel", () => d.Close())));
        }, 520).ShowDialog();
    }

    /// One movement of a sequence again
    void RedoDialog(Job j, int part)
    {
        string text = j.prompt.Split('\n')[part - 1];
        new Dialog($"Movement {part} again", d => Col(14, T("Only this movement is made again. The others stay as they are."), Field("What happens", Area(text, 6, v => text = v), "You can change the words. Write it on one line: it is one movement"), Bar(B("Make it again", async () => { await Act(j.id, "redo", new { part, text = text.Replace("\r", " ").Replace("\n", " ") }); d.Close(); await Refresh(); }, "main", "Draws it with a new seed"), B("Cancel", () => d.Close()))), 520).ShowDialog();
    }

    // ------------------------------------------------------------ backup and storage
    static string AskFolder(string title) { using (var f = new System.Windows.Forms.FolderBrowserDialog { Description = title }) return f.ShowDialog() == System.Windows.Forms.DialogResult.OK ? f.SelectedPath : null; }
    async Task CareDialog()
    {
        var state = await Api.Get<BackupState>("/api/backup"); bool back = false, alive = true;
        new Dialog("Backup and storage", d =>
        {
            var where = T(""); var last = Soft(""); var now = Soft(" "); now.MinHeight = 20; var fill = new Border { Background = Brush("lemon"), CornerRadius = new CornerRadius(4), HorizontalAlignment = HorizontalAlignment.Left, Height = 8, Width = 0 }; var track = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(4), Height = 8, Child = fill }; Button go = null, choose = null, bring = null; var rows = new StackPanel(); var free = Soft("Measuring...");
            void tell()
            {
                where.Text = string.IsNullOrEmpty(state.folder) ? "Choose a folder for the backup, best on another drive." : "To " + state.folder; last.Text = state.at > 0 ? $"Last backup: {When(state.at):d MMMM yyyy, HH:mm}" : "There is no backup yet."; go.IsEnabled = !state.busy && !string.IsNullOrEmpty(state.folder); choose.IsEnabled = bring.IsEnabled = !state.busy;
                now.Text = state.busy ? state.what + (state.total > 0 ? $": {state.done:N0} of {state.total:N0}" : "") : !string.IsNullOrEmpty(state.error) ? state.error : string.IsNullOrEmpty(state.note) ? " " : state.note; now.Foreground = Brush(string.IsNullOrEmpty(state.error) ? "soft" : "bad"); Glide.Width(fill, state.total > 0 ? track.ActualWidth * state.done / state.total : 0, 300);
            }
            async Task watch() { do { await Task.Delay(400); if (!alive) return; var was = state.folder; state = await Api.Get<BackupState>("/api/backup"); if (string.IsNullOrEmpty(state.folder)) state.folder = was; tell(); } while (state.busy); if (back) { back = false; await LoadLibs(); await LoadLib(); Render(); } }
            go = B(T("Back up now", "dark", 14, true), async () => { await Api.Do("/api/backup", new { state.folder }); await watch(); }, "main", "Copies what is new: all libraries, wallpapers, prompts, sheets, poses and settings. Nothing in the backup is deleted"); AutomationProperties.SetName(go, "Back up now");
            choose = B(T("Choose folder"), () => { var f = AskFolder("Choose the folder for the backup, best on another drive."); if (f != null) { state.folder = f; state.note = state.error = ""; tell(); } }, "", "A folder on another drive is safest"); AutomationProperties.SetName(choose, "Choose folder");
            bring = B(T("Bring back..."), async () =>
            {
                var f = AskFolder("Choose the folder with the backup."); if (f == null) return; var l = await Api.Post<BackupLook>("/api/backup", new { folder = f, what = "look" }); bool small = false, yes = false;
                new Dialog("Bring back", x => Col(14, T(l.missing == 0 ? "Every picture of this backup is here already." : $"{Many(l.missing, "file")} of this backup are missing here. They are copied back. Pictures you have are not changed."), l.settings == "" ? null : Tick("Also the prompts, sheets and settings of " + l.settings.Substring(0, 10), false, v => small = v, "They take the place of the ones you have now. Those are kept in the folder data\\before_backup"), Soft("Pictures you removed on purpose come back too."), Bar(B(T("Bring back", "dark", 14, true), () => { yes = true; x.Close(); }, "main", "Starts copying"), B("Cancel", () => x.Close()))), 480).ShowDialog();
                if (!yes) return; back = true; await Api.Do("/api/backup", new { folder = f, what = "back", small }); await watch();
            }, "", "Copies back what is missing, from a backup you made"); AutomationProperties.SetName(bring, "Bring back");
            async Task measure()
            {
                var s = await Api.Get<StoreList>("/api/storage"); if (!alive) return; rows.Children.Clear(); double most = Math.Max(1, s.rows.Max(x => x.size)); free.Text = $"{Size(s.free)} free of {Size(s.total)} on this drive";
                foreach (var x in s.rows.OrderByDescending(x => x.size))
                {
                    var size = T(x.size == 0 ? "0 MB" : Size(x.size), "text", 14, true); size.Width = 92; size.TextAlignment = TextAlignment.Right; size.TextWrapping = TextWrapping.NoWrap; var bar = new Border { Height = 4, CornerRadius = new CornerRadius(2), Background = Brush(x.clear == "" ? "line" : "lemon"), HorizontalAlignment = HorizontalAlignment.Left, Width = Math.Max(3, 330 * x.size / most) };
                    var clear = new ContentControl { Focusable = false, Width = 48, VerticalAlignment = VerticalAlignment.Center }; if (x.clear != "") clear.Content = B("Clear " + (x.id.StartsWith("model:") ? "file" : "space"), async () => { if (!Dialog.Sure($"{x.clear}: {x.name}, {Size(x.size)}? {(x.warn == "" ? x.about + "." : x.warn)}", x.clear)) return; var r = await Api.Post<Freed>("/api/storage/clear", new { x.id }); Toast($"{Size(r.freed)} freed."); await measure(); }, "", x.clear + ". It asks first"); if (clear.Content is Button b) AutomationProperties.SetName(b, x.clear + " " + x.name);
                    var name = T(x.name, "text", 14, true); name.TextWrapping = TextWrapping.NoWrap; name.TextTrimming = TextTrimming.CharacterEllipsis; name.ToolTip = x.name; var line = Join(Col(3, name, Soft(x.about), bar), size, clear); line.Margin = new Thickness(0, 0, 0, 12); rows.Children.Add(line);
                }
                Glide.In(rows);
            }
            d.Loaded += (s, e) => { Run(measure); if (state.busy) Run(watch); }; d.Closed += (s, e) => alive = false; tell();
            return Col(12, H2("Backup"), where, last, Bar(go, choose, bring), track, now, H2("What takes up space"), free, rows, Bar(B("Close", () => d.Close(), "main")));
        }, 620).ShowDialog();
    }

    // ------------------------------------------------------------ new versions
    Newest newest;
    async Task LookForUpdate(bool asked)
    {
        Newest n; try { n = await Api.Get<Newest>("/api/update"); } catch (Problem) { if (asked) throw; return; } newest = n; updateButton.Visibility = n.@new ? Visibility.Visible : Visibility.Collapsed; if (n.@new) Glide.In(updateButton);
        if (asked) { if (n.@new) UpdateDialog(); else Toast($"You have the newest version, {n.now}."); }
    }
    void UpdateDialog()
    {
        var n = newest; bool busy = false;
        new Dialog("Update", d =>
        {
            var say = Soft(" "); var notes = new TextBox { Text = System.Text.RegularExpressions.Regex.Replace(n.notes.Replace("\r", ""), @"(\*\*|^#+ ?|`)", "", System.Text.RegularExpressions.RegexOptions.Multiline), IsReadOnly = true, TextWrapping = TextWrapping.Wrap, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, MaxHeight = 300, VerticalContentAlignment = VerticalAlignment.Top }; AutomationProperties.SetName(notes, "What is new"); d.Closing += (s, e) => { if (busy) e.Cancel = true; };
            return Col(14, T($"Version {n.version} is ready", "text", 18, true), Soft($"You have {n.now}. The download is {Size(n.size)} from GitHub. Your pictures, prompts and settings stay as they are, and the old version is kept."), notes, say, Bar(B(T("Update now", "dark", 14, true), async () =>
            {
                if (Jobs.Concat(Fix).Any(j => j.Live)) throw new Problem("Pictures are still being made. Wait until they are finished, then update."); if (editor?.Unsaved == true) throw new Problem("Save or close the picture in the Edit screen first."); busy = true;
                try { var work = Api.Post<Newest>("/api/update"); while (!work.IsCompleted) { await Task.WhenAny(work, Task.Delay(300)); if (work.IsCompleted) break; try { var p = await Api.Get<Newest>("/api/update?now=1"); say.Text = p.what + (p.total > 0 && p.what == "Downloading" ? $": {100 * p.done / p.total:0}%" : ""); } catch (Problem) { } } await work; }
                catch (Problem e) { say.Text = e.Message; say.Foreground = Brush("bad"); throw; } finally { busy = false; }
                d.Close(); Restart();
            }, "main", "Downloads it, puts it in place and starts the app again"), B("Not now", () => d.Close(), "", "The button stays at the top, so you can do it later")));
        }, 580).ShowDialog();
    }
    /// The new program waits until this one is gone
    public Action Restart = () => { Process.Start(new ProcessStartInfo(Path.Combine(Program.Home, "SpaceLemon Studio.exe"), "--after " + Process.GetCurrentProcess().Id) { WorkingDirectory = Program.Home, UseShellExecute = false }); Me.Close(); };
}
