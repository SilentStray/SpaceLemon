// Getting the model files: what is needed, where it comes from, and a clear yes before anything is downloaded. And the splash screen.
using System; using System.Collections.Generic; using System.Diagnostics; using System.IO; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Documents; using System.Windows.Media; using System.Windows.Media.Imaging; using static U;

public class PartFile { public string name, folder, to, url, page, licence; public double size, half; public bool here, odd; }
public class Part { public string id, name, need, about, own; public bool here; public List<PartFile> files; public double Left => files.Where(f => !f.here).Sum(f => f.size - f.half); public double Size => files.Sum(f => f.size); }
public class Card { public string name; public int gb; }
public class Going { public bool busy; public string what, file, error, note; public double done, total, speed; public List<string> parts; }
public class PartList { public List<Part> parts; public bool ready; public double free; public Card card; public string root; public Going now; }

public class EngineFile { public string url, sha256; public double size; }
public class EngineInfo { public string version, page; public double room; public List<EngineFile> files; }

/// Says in plain words what is wrong with the graphics card or its driver, before anything large is downloaded
static class Gpu
{
    public const string Drivers = "https://www.nvidia.com/drivers"; const int Driver = 580; const double Chip = 7.5; // what the PyTorch of this engine (CUDA 13.0) needs
    static string Ask(string what)
    {
        try
        {
            var p = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "nvidia-smi.exe"), $"--query-gpu={what} --format=csv,noheader,nounits") { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true });
            var t = p.StandardOutput.ReadToEndAsync(); if (!p.WaitForExit(10000)) { p.Kill(); return ""; }
            return p.ExitCode == 0 ? t.Result.Trim().Split('\n')[0].Trim() : "";
        }
        catch (Exception e) when (e is System.ComponentModel.Win32Exception || e is InvalidOperationException || e is IOException) { return ""; }
    }
    /// line: name, memory in MB, driver, generation of the chip (older drivers do not know the last one)
    public static (string text, bool driver) Say(string line)
    {
        var x = line.Split(',').Select(v => v.Trim()).ToArray(); var any = System.Globalization.CultureInfo.InvariantCulture;
        if (x.Length < 3) return ("No NVIDIA graphics card was found. The app needs one, with at least 8 GB of memory, to draw. If this computer has one, install its driver first.", true);
        if (x.Length > 3 && double.TryParse(x[3], System.Globalization.NumberStyles.Float, any, out var chip) && chip < Chip) return ($"Your graphics card, the {x[0]}, is too old for this app. It needs an NVIDIA GTX 16, RTX 20 or newer.", false);
        if (int.TryParse(x[2].Split('.')[0], out var driver) && driver < Driver) return ($"The driver of your graphics card is too old (version {x[2]}). Install version {Driver} or newer, then start the app again.", true);
        if (double.TryParse(x[1], System.Globalization.NumberStyles.Float, any, out var mb) && Math.Round(mb / 1024) < 8) return ($"Your graphics card is the {x[0]} with {Math.Round(mb / 1024)} GB. 8 GB or more is advised, so drawing can be slow or stop.", false);
        return (null, false);
    }
    public static async Task<(string text, bool driver)> Look()
    {
        var line = Environment.GetEnvironmentVariable("STUDIO_GPU") ?? await Task.Run(() => { var a = Ask("name,memory.total,driver_version,compute_cap"); return a != "" ? a : Ask("name,memory.total,driver_version"); });
        return Say(line);
    }
    public static FrameworkElement Show((string text, bool driver) x) => x.text == null ? null : U.Note(x.driver ? U.Col(6, U.T(x.text, "bad"), Studio.Link("Get the driver from nvidia.com", Drivers)) : U.T(x.text, "bad"), "bad");
}

/// The drawing engine (Python and ComfyUI) is too large to come with the app. This gets it from the page of the app, after a clear yes.
class EngineGet
{
    static string Dir => Path.Combine(Program.Home, "engine");
    public readonly EngineInfo Info; public string What = ""; public double Done, Total; readonly System.Threading.CancellationTokenSource stop = new System.Threading.CancellationTokenSource();
    EngineGet(EngineInfo i) { Info = i; Total = i.files.Sum(f => f.size); }
    static bool There => File.Exists(Path.Combine(Dir, "python", "pythonw.exe"));
    /// null when the engine is here, or when this copy of the app does not know where to get one
    public static EngineGet Needed()
    {
        string note = Path.Combine(Program.Home, "app", "engine.json"), mine = Path.Combine(Dir, "version.txt"); if (!File.Exists(note)) return null;
        var i = Api.Js.Deserialize<EngineInfo>(File.ReadAllText(note)); if (i?.files == null || i.files.Count == 0 || !i.files.All(f => Good(f.url))) return null;
        return There && (!File.Exists(mine) || File.ReadAllText(mine).Trim() == i.version) ? null : new EngineGet(i);
    }
    static bool Good(string url) { var u = new Uri(url); return u.Scheme == "https" && u.Host == "github.com" || u.Host == "127.0.0.1"; }
    public string Parts => Path.Combine(Environment.GetEnvironmentVariable("STUDIO_DATA") ?? Path.Combine(Program.Home, "data"), "engine_download");
    string Local(EngineFile f) => Path.Combine(Parts, Path.GetFileName(new Uri(f.url).LocalPath));
    public bool Fits => new DriveInfo(Path.GetPathRoot(Path.GetFullPath(Program.Home))).AvailableFreeSpace > Info.room + Info.files.Max(f => f.size) + 1e9;
    public void Stop() => stop.Cancel();
    public Task Work() => Task.Run(async () =>
    {
        System.Net.ServicePointManager.SecurityProtocol |= System.Net.SecurityProtocolType.Tls12; Directory.CreateDirectory(Parts); double before = 0;
        using (var http = new System.Net.Http.HttpClient { Timeout = System.Threading.Timeout.InfiniteTimeSpan })
        {
            http.DefaultRequestHeaders.UserAgent.ParseAdd("SpaceLemonStudio"); int n = 0;
            foreach (var f in Info.files)
            {
                string end = Local(f), half = end + ".part", mark = end + ".done"; n++;
                if (!File.Exists(mark))
                {
                    for (int fails = 0; ;)
                    {
                        long at = File.Exists(half) ? new FileInfo(half).Length : 0; if (at >= f.size) break; What = $"Downloading part {n} of {Info.files.Count}";
                        try
                        {
                            var q = new System.Net.Http.HttpRequestMessage(System.Net.Http.HttpMethod.Get, f.url); if (at > 0) q.Headers.Range = new System.Net.Http.Headers.RangeHeaderValue(at, null);
                            using (var r = await http.SendAsync(q, System.Net.Http.HttpCompletionOption.ResponseHeadersRead, stop.Token))
                            {
                                if ((int)r.StatusCode == 404) throw new Problem("The engine is no longer at that address. Get the newest version of the app."); r.EnsureSuccessStatusCode(); if ((int)r.StatusCode != 206) at = 0;
                                using (var from = await r.Content.ReadAsStreamAsync()) using (var to = new FileStream(half, at > 0 ? FileMode.Append : FileMode.Create))
                                { var b = new byte[1 << 20]; int k; while ((k = await Read(from, b)) > 0) { to.Write(b, 0, k); at += k; fails = 0; Done = before + at; } }
                            }
                        }
                        catch (Exception e) when (!(e is Problem) && !stop.IsCancellationRequested) { if (e is IOException io && (io.HResult & 0xffff) == 112) throw new Problem("The disk is full. Make room and try again."); if (++fails > 5) throw new Problem("There is no connection with github.com. Try again: the download continues where it stopped."); await Task.Delay(2000 * fails, stop.Token); }
                        stop.Token.ThrowIfCancellationRequested();
                    }
                    What = $"Checking part {n} of {Info.files.Count}"; string sum; using (var s = File.OpenRead(half)) using (var h = System.Security.Cryptography.SHA256.Create()) sum = BitConverter.ToString(h.ComputeHash(s)).Replace("-", "").ToLowerInvariant();
                    if (sum != f.sha256) { File.Delete(half); throw new Problem("A part was damaged on its way, so it was not used. Try again."); }
                    What = $"Unpacking part {n} of {Info.files.Count}"; if (There) Directory.Delete(Path.Combine(Dir, "python"), true); // an older engine that this app put there
                    string root = Path.GetFullPath(Dir) + "\\";
                    using (var z = new System.IO.Compression.ZipArchive(File.OpenRead(half)))
                        foreach (var x in z.Entries)
                        {
                            stop.Token.ThrowIfCancellationRequested(); string p = Path.GetFullPath(Path.Combine(Program.Home, x.FullName)); if (!p.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new Problem("A part has files that do not belong to the engine. It was not used."); if (x.Name == "") continue;
                            Directory.CreateDirectory(Path.GetDirectoryName(p)); using (var from = x.Open()) using (var to = File.Create(p)) from.CopyTo(to);
                        }
                    File.WriteAllText(mark, Info.version); File.Delete(half);
                }
                before += f.size; Done = before;
            }
        }
        Directory.Delete(Parts, true);
    });
    async Task<int> Read(Stream s, byte[] b)
    {
        var got = s.ReadAsync(b, 0, b.Length, stop.Token); if (await Task.WhenAny(got, Task.Delay(40000, stop.Token)) != got) { stop.Token.ThrowIfCancellationRequested(); s.Dispose(); throw new IOException("no answer"); }
        return await got;
    }
}

/// The picture while the app starts
class Splash : Window
{
    readonly TextBlock text = new TextBlock { Text = "Starting", Foreground = Brush("soft"), FontSize = 13, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 10, 0, 18) };
    public Splash()
    {
        Title = "SpaceLemon Studio"; Width = 400; Height = 452; WindowStyle = WindowStyle.None; ResizeMode = ResizeMode.NoResize; WindowStartupLocation = WindowStartupLocation.CenterScreen; ShowInTaskbar = true; Background = new SolidColorBrush(Color.FromRgb(0x1a, 0, 0x5c)); FontFamily = new FontFamily("Segoe UI"); UseLayoutRounding = true;
        var c = new StackPanel(); string logo = Path.Combine(Program.Home, "app", "logo.png"), icon = Path.Combine(Program.Home, "app", "icon.ico");
        if (File.Exists(logo)) c.Children.Add(new Image { Source = Pics.Decode(File.ReadAllBytes(logo), 800), Width = 398, Height = 398, Margin = new Thickness(0, 0, 0, -18) });
        if (File.Exists(icon)) Icon = BitmapFrame.Create(new Uri(icon), BitmapCreateOptions.None, BitmapCacheOption.OnLoad);
        var bar = new ProgressBar { IsIndeterminate = true, Height = 4, Width = 250, BorderThickness = new Thickness(0), Background = Brush("raise"), Foreground = Brush("lemon") }; AutomationProperties.SetName(bar, "Starting");
        c.Children.Add(bar); c.Children.Add(text); text.Foreground = Brushes.White; AutomationProperties.SetLiveSetting(text, AutomationLiveSetting.Polite);
        Content = new Border { BorderBrush = Brush("line"), BorderThickness = new Thickness(1), Child = c }; MouseLeftButtonDown += (s, e) => DragMove();
    }
    public void Say(string t) => text.Text = t;
}

partial class Studio
{
    /// The first thing a new copy shows: what is missing, where it comes from, and a button to say yes
    Task<bool> GetEngine(EngineGet e)
    {
        var done = new TaskCompletionSource<bool>(); var what = T("", "text", 14, true); var how = Soft(""); var bar = new ProgressBar { Height = 8, Maximum = 1, BorderThickness = new Thickness(0), Background = Brush("raise"), Foreground = Brush("lemon") }; AutomationProperties.SetName(bar, "Progress of the download");
        var going = Panel(what, bar, how); going.Visibility = Visibility.Collapsed; var said = Note(""); said.Visibility = Visibility.Collapsed; Button yes = null; var timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromMilliseconds(400) };
        timer.Tick += (s, a) => { what.Text = e.What; bar.Value = e.Total > 0 ? e.Done / e.Total : 0; how.Text = $"{GB(e.Done)} of {GB(e.Total)}"; };
        async Task go()
        {
            if (Path.GetFullPath(Program.Home).Length > 85) throw new Problem("The folder of this app is too deep for Windows: " + Program.Home + " Close the app, move the folder to a short place such as D:\\SpaceLemon Studio, and start it there.");
            if (!e.Fits) throw new Problem($"There is not enough room on this drive. The engine needs {GB(e.Info.room)} when it is unpacked.");
            yes.IsEnabled = false; said.Visibility = Visibility.Collapsed; going.Visibility = Visibility.Visible; timer.Start();
            try { await e.Work(); done.TrySetResult(true); }
            catch (Exception x) { if (!(x is Problem)) Program.Log(x); said.Child = T(x is Problem ? x.Message : "Something went wrong: " + x.Message, "bad"); said.Visibility = Visibility.Visible; going.Visibility = Visibility.Collapsed; yes.IsEnabled = true; }
            finally { timer.Stop(); }
        }
        yes = B(T($"Download {GB(e.Total)} from github.com", "dark", 14, true), () => Run(go), "main", "Starts the download. You can close the app and continue later"); AutomationProperties.SetName(yes, "Download the engine"); yes.Width = double.NaN; yes.Height = 38; yes.Padding = new Thickness(18, 0, 18, 0); yes.HorizontalAlignment = HorizontalAlignment.Left;
        var card = new ContentControl { Focusable = false, Visibility = Visibility.Collapsed }; Run(async () => { var x = await Gpu.Look(); card.Content = Gpu.Show(x); if (x.text != null) card.Visibility = Visibility.Visible; });
        var page = Col(14, H2("Welcome to SpaceLemon Studio"), T("Two things are needed before you can draw. First the drawing engine: the programs that do the work (Python and ComfyUI). After that you choose the model files."), T("This happens only once."), card,
            Panel(T("Step 1 of 2: the drawing engine", "text", 14, true), T($"Download: {GB(e.Total)}. Unpacked: {GB(e.Info.room)}."), Link("From the page of this app: " + Maker(e.Info.page) + new Uri(e.Info.page).AbsolutePath, e.Info.page), Soft("It goes in " + Path.Combine(Program.Home, "engine")), Soft("The parts are free software, each with its own licence. You find the licences in that folder.")), yes, going, said);
        page.MaxWidth = 720; page.HorizontalAlignment = HorizontalAlignment.Center; page.Margin = new Thickness(0, 30, 0, 0); Put(null, 0, Scroll(page), null, 0); nav.IsEnabled = false; header.IsEnabled = false; Closing += (s, a) => e.Stop();
        return done.Task;
    }

    PartList files; readonly HashSet<string> wants = new HashSet<string>(); bool wantsSet;
    static string GB(double n) => n >= 1e8 ? (n / 1e9).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture) + " GB" : n >= 1e6 ? Math.Round(n / 1e6) + " MB" : Math.Max(1, Math.Round(n / 1e3)) + " KB";
    /// How much has to come for these parts. Two parts can share a file: it counts once
    static double Left(IEnumerable<Part> rows) => rows.SelectMany(p => p.files.Where(f => !f.here)).GroupBy(f => f.to).Sum(g => g.First().size - g.First().half);
    static string Site(string url) => new Uri(url).Host;
    static string Maker(string page) { var u = new Uri(page); return u.Host == "huggingface.co" ? u.Host + u.AbsolutePath : u.Host; }
    internal static TextBlock Link(string text, string url) { var h = new Hyperlink(new Run(text)) { Foreground = Brush("lemon") }; h.Click += (s, e) => Run(() => { if (url.StartsWith("https://")) Process.Start(url); }); h.ToolTip = "Opens in your browser: " + url; AutomationProperties.SetName(h, text); return new TextBlock(h) { FontSize = 13, TextWrapping = TextWrapping.Wrap }; }
    Border Panel(params object[] inside) => new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(10), Padding = new Thickness(16, 14, 16, 14), Child = Col(8, inside) };

    async Task LoadFiles()
    {
        files = await Api.Get<PartList>("/api/parts");
        if (!wantsSet) { wantsSet = true; foreach (var p in files.parts.Where(p => !p.here && p.need != "optional")) wants.Add(p.id); }
        wants.RemoveWhere(x => files.parts.Any(p => p.id == x && p.here));
    }

    async Task<Action> SetupView()
    {
        await LoadFiles(); var card = await Gpu.Look();
        return () =>
        {
            var sum = T("", "text", 14, true); var rest = Soft(""); var get = B(T("Download", "dark", 14, true), () => Run(Confirm), "main", "Shows every file and where it comes from, and asks you first"); AutomationProperties.SetName(get, "Download");
            List<Part> chosen() => files.parts.Where(p => !p.here && wants.Contains(p.id)).ToList();
            void total()
            {
                double left = Left(chosen()); sum.Text = left > 0 ? "Chosen: " + GB(left) : "Nothing chosen";
                bool fits = left + 3e9 < files.free; rest.Text = $"{GB(files.free)} free on this drive" + (fits ? "" : ". That is not enough for what you chose."); rest.Foreground = Brush(fits ? "soft" : "bad"); get.IsEnabled = left > 0 && fits && !files.now.busy;
            }
            var list = new StackPanel();
            foreach (var q in files.parts)
            {
                var p = q; string state = p.here ? "Installed" : p.need == "needed" ? "Needed" : p.need == "recommended" ? "Recommended" : "Optional";
                var tag = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(7), Padding = new Thickness(9, 3, 9, 3), Width = 112, VerticalAlignment = VerticalAlignment.Top, Child = new TextBlock { Text = state, FontSize = 12.5, TextAlignment = TextAlignment.Center, Foreground = Brush(p.here ? "good" : p.need == "needed" ? "lemon" : "soft") } };
                FrameworkElement name = p.here ? T(p.name, "text", 14, true) : Tick(T(p.name, "text", 14, true), wants.Contains(p.id), v => { if (v) wants.Add(p.id); else wants.Remove(p.id); total(); }, "Download this part"); if (!p.here) { AutomationProperties.SetName(name, p.name); name.IsEnabled = !files.now.busy; }
                var from = new WrapPanel(); from.Children.Add(T(GB(p.Size) + "   From: ", "soft", 13)); foreach (var f in p.files.GroupBy(f => f.page).Select(g => g.First())) { var l = Link(Maker(f.page), f.page); l.Margin = new Thickness(0, 0, 14, 0); from.Children.Add(l); }
                var odd = p.files.Where(f => f.odd).Select(f => f.name).ToList();
                list.Children.Add(new Border { BorderBrush = Brush("line"), BorderThickness = new Thickness(0, 0, 0, 1), Padding = new Thickness(0, 10, 0, 10), Child = Col(4, Join(name, tag), Soft(p.about), p.own != null && p.own != "" ? T($"You use {Path.GetFileNameWithoutExtension(p.own)} instead.", "text", 13) : null, from,
                    odd.Count > 0 ? T($"{string.Join(", ", odd)} has another size than expected. If something goes wrong, delete it and download it here.", "bad", 13) : null, p.files.Any(f => f.half > 0) ? T($"{GB(p.files.Sum(f => f.half))} of it is already here. The download continues from there.", "text", 13) : null) });
            }
            // what is on its way
            var what = T("", "text", 14, true); var how = Soft(""); var bar = new ProgressBar { Height = 8, Maximum = 1, BorderThickness = new Thickness(0), Background = Brush("raise"), Foreground = Brush("lemon") }; AutomationProperties.SetName(bar, "Progress of the download");
            var pause = B(T("Pause"), () => Api.Do("/api/parts/pause"), "", "Stops for now. What is here is kept, and the download continues there"); AutomationProperties.SetName(pause, "Pause");
            var going = Panel(what, bar, how, Bar(pause)); var said = Note(""); bool was = files.now.busy, asking = false;
            void show()
            {
                var n = files.now; going.Visibility = n.busy ? Visibility.Visible : Visibility.Collapsed; what.Text = $"{n.what} {n.file}"; bar.IsIndeterminate = n.total <= 0; bar.Value = n.total > 0 ? n.done / n.total : 0;
                double s = n.speed > 1e4 ? (n.total - n.done) / n.speed : 0; how.Text = n.total <= 0 ? "" : $"{GB(n.done)} of {GB(n.total)}" + (s > 0 ? $"   {n.speed / 1e6:0.0} MB a second   about {(s < 90 ? "a minute" : s < 5400 ? Math.Round(s / 60) + " minutes" : Math.Round(s / 3600, 1) + " hours")} left" : "");
                string t = n.error != "" ? n.error : n.note; said.Visibility = t != "" && !n.busy ? Visibility.Visible : Visibility.Collapsed; said.Child = T(t ?? "", n.error != "" ? "bad" : "text");
            }
            show(); total();
            Follow(going, async () =>
            {
                if (!was || asking) return; asking = true;
                try { files = await Api.Get<PartList>("/api/parts"); show(); if (was && !files.now.busy) { was = false; adv = null; if (View == "setup") Render(); } } catch (Problem) { } finally { asking = false; }
            });

            var mine = B(T("I will download them myself"), () => ByHand(chosen().Count > 0 ? chosen() : files.parts.Where(p => !p.here).ToList()), "", "Shows the address, name and folder of every file"); AutomationProperties.SetName(mine, "I will download them myself");
            var folder = B(T("Use the files of a ComfyUI"), () => Adopt(true), "", "Looks in the folder of a ComfyUI on this computer. Files on the same drive take no extra room"); AutomationProperties.SetName(folder, "Use the files of a ComfyUI");
            var one = B(T("Add a file"), () => Adopt(false), "", "A file you downloaded, or another Illustrious model. The app knows what it is by its content"); AutomationProperties.SetName(one, "Add a model file");
            foreach (var b in new[] { get, mine, folder, one, pause }) { b.Width = double.NaN; b.Height = 36; b.Padding = new Thickness(16, 0, 16, 0); }
            foreach (var b in new[] { folder, one }) b.IsEnabled = !files.now.busy;
            bool all = files.parts.All(p => p.here);
            var page = Col(14, H2(files.ready ? "Set up models" : "Welcome to SpaceLemon Studio"),
                files.ready ? T(all ? "Everything is installed." : "The app is ready to use. You can add the other parts whenever you like.") : T("The app draws with model files that are not part of it. They are free. Tick what you want, look where it comes from, and confirm. This is needed only once."),
                Note(T("SpaceLemon Studio is designed for the WAI Illustrious model. Other Illustrious models also work, but pictures can look different.")),
                Gpu.Show(card),
                going, said, Panel(list), all ? null : Panel(Join(sum, rest), Bar(get, mine)), all ? null : Panel(T("Already have the files, or want another Illustrious model?", "text", 14, true), Bar(folder, one)));
            page.MaxWidth = 780; page.HorizontalAlignment = HorizontalAlignment.Left;
            var start = B(T("Start creating", "dark", 14, true), () => Go("create"), "main", "Opens the Create screen"); AutomationProperties.SetName(start, "Start creating"); start.Width = double.NaN; start.Height = 38; start.Padding = new Thickness(20, 0, 20, 0);
            Put(null, 0, Keep(page, "setup"), Scroll(Col(12, H2("Good to know"), files.ready ? Bar(start) : null,
                T("Nothing is downloaded before you confirm."), T("Every file is checked when it arrives. A damaged or changed file is not used."), T("You can pause, or close the app. The download continues where it stopped."), T("The files are made by other people. Read their licence before you sell your work."),
                Soft(files.card.name != "" ? $"Your graphics card: {files.card.name}, {files.card.gb} GB" : ""), Soft("Folder: " + files.root), Bar(HelpButton("setup")))), 390);
        };
    }

    /// From another screen: opens the setup with only this part ticked, and shows its files and where they come from
    async Task Fetch(string id) { await LoadFiles(); wants.Clear(); wants.Add(id); Go("setup"); if (files.now.busy) { Toast("Other files are on their way. Wait until they are here, then press Download."); return; } await Task.Delay(300); await Confirm(); }
    /// Every file with its size, site, licence and folder. Only the button in this window starts a download
    async Task Confirm()
    {
        await LoadFiles(); var rows = files.parts.Where(p => !p.here && wants.Contains(p.id)).ToList(); var all = rows.SelectMany(p => p.files.Where(f => !f.here)).GroupBy(f => f.to).Select(g => g.First()).ToList(); if (all.Count == 0) return;
        var sites = string.Join(" and ", all.Select(f => Site(f.url)).Distinct()); bool yes = false;
        new Dialog("Download these files?", d =>
        {
            var list = new StackPanel();
            foreach (var p in rows)
            {
                list.Children.Add(H3($"{p.name}, {GB(p.Left)}"));
                foreach (var g in p.files.Where(f => !f.here).GroupBy(f => f.page)) list.Children.Add(new Border { Margin = new Thickness(0, 5, 0, 4), Child = Col(1, T(g.Count() > 3 ? $"{g.Count()} files, the largest is {g.OrderByDescending(f => f.size).First().name}" : string.Join(", ", g.Select(f => f.name)), "text", 13), Link("From " + Maker(g.Key), g.Key), Soft("Licence: " + g.First().licence)) });
            }
            var ok = B(T("Download " + GB(Left(rows)), "dark", 14, true), () => { yes = true; d.Close(); }, "main", "Starts the download from " + sites); AutomationProperties.SetName(ok, "Yes, download"); ok.Width = double.NaN; ok.Height = 36; ok.Padding = new Thickness(16, 0, 16, 0);
            return Col(14, T($"The app downloads {Many(all.Count, "file")} from {sites}, and puts them in {files.root}."), new Border { BorderBrush = Brush("line"), BorderThickness = new Thickness(0, 1, 0, 1), Padding = new Thickness(0, 4, 0, 8), Child = list }, Soft("By downloading you accept the licence of each maker."), Bar(ok, B("Cancel", () => d.Close())));
        }, 620).ShowDialog();
        if (!yes) return;
        await Api.Do("/api/parts/download", new { ids = rows.Select(p => p.id).ToList(), agreed = true }); Render();
    }

    void ByHand(List<Part> rows)
    {
        new Dialog("Download the files yourself", d =>
        {
            var list = new StackPanel();
            foreach (var p in rows) foreach (var f in p.files.Where(f => !f.here))
            {
                var x = f; var copy = B("Copy", () => { Clipboard.SetText(x.url); Toast("Address copied."); }, "", "Copies the address of the file"); AutomationProperties.SetName(copy, "Copy the address of " + x.name);
                var open = B("Open folder", () => Api.Do("/api/parts/open?to=" + Api.Enc(x.to)), "", "Opens the folder where this file goes"); AutomationProperties.SetName(open, "Open the folder for " + x.name);
                list.Children.Add(new Border { BorderBrush = Brush("line"), BorderThickness = new Thickness(0, 0, 0, 1), Padding = new Thickness(0, 9, 0, 9), Child = Join(Col(2, T(x.name, "text", 14, true), Link($"{Maker(x.page)}, {GB(x.size)}", x.page), Soft("Goes in " + x.folder), Soft("Licence: " + x.licence)), copy, open) });
            }
            return Col(12, T("Download each file in your browser. Then put it in its folder with exactly this name, or use \"Add a file\" and the app puts it in the right place."), list, Bar(B("Check again", () => { d.Close(); Render(); }, "", "Looks which files are here now"), B("Close", () => d.Close())));
        }, 680).ShowDialog();
        Render();
    }

    async Task Adopt(bool folder)
    {
        string path;
        if (folder) { using (var f = new System.Windows.Forms.FolderBrowserDialog { Description = "Choose the folder of your ComfyUI, or its models folder.", ShowNewFolderButton = false }) { if (f.ShowDialog() != System.Windows.Forms.DialogResult.OK) return; path = f.SelectedPath; } }
        else { var o = new Microsoft.Win32.OpenFileDialog { Filter = "Model files|*.safetensors;*.pth;*.pt;*.onnx;*.json;*.py;*.txt|All files|*.*", Title = "Choose a model file" }; if (o.ShowDialog(this) != true) return; path = o.FileName; }
        await Api.Do("/api/parts/adopt", new { path }); Render();
    }
}
