// SpaceLemon Studio: the window. It starts the Python side out of sight and talks to it; no browser is involved.
using System; using System.Collections.Generic; using System.Diagnostics; using System.IO; using System.Linq; using System.Reflection; using System.Runtime.InteropServices; using System.Runtime.Versioning; using System.Threading; using System.Threading.Tasks;
using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Input; using System.Windows.Interop; using System.Windows.Markup; using System.Windows.Media; using System.Windows.Media.Imaging; using System.Windows.Threading;
using static U;

[assembly: TargetFramework(".NETFramework,Version=v4.8", FrameworkDisplayName = ".NET Framework 4.8")]
[assembly: AssemblyTitle("SpaceLemon Studio")] [assembly: AssemblyProduct("SpaceLemon Studio")] [assembly: AssemblyVersion("2.0.0.0")]

static class Program
{
    public static readonly string Home = Environment.GetEnvironmentVariable("STUDIO_HOME") ?? AppDomain.CurrentDomain.BaseDirectory;
    static string Logs => Path.Combine(Environment.GetEnvironmentVariable("STUDIO_DATA") ?? Path.Combine(Home, "data"), "logs");
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int how);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int what, ref int v, int size);
    public static void DarkTitle(Window w) { int on = 1; try { DwmSetWindowAttribute(new WindowInteropHelper(w).Handle, 20, ref on, 4); } catch (Exception) { } }
    public static void Log(Exception e) { try { Directory.CreateDirectory(Logs); File.AppendAllText(Path.Combine(Logs, "window.log"), $"{DateTime.Now:s} {e}\r\n"); } catch (IOException) { } }

    public static Application MakeApp()
    {
        var app = new Application { ShutdownMode = ShutdownMode.OnMainWindowClose };
        using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("theme.xaml")) using (var r = new StreamReader(s)) { var look = r.ReadToEnd(); if (!Glide.On) look = System.Text.RegularExpressions.Regex.Replace(look, "Duration=\"[0-9:.]+\"", "Duration=\"0\"").Replace("PopupAnimation=\"Fade\"", ""); app.Resources = (ResourceDictionary)XamlReader.Parse(look); }
        app.DispatcherUnhandledException += (s, e) => { Log(e.Exception); e.Handled = true; if (Studio.Me?.IsLoaded == true) Studio.Me.Toast("Something went wrong: " + e.Exception.Message); else { MessageBox.Show(e.Exception.Message, "SpaceLemon Studio"); app.Shutdown(1); } };
        return app;
    }
#if !TEST
    [STAThread]
    static void Main(string[] args)
    {
        if (args.Length == 2 && args[0] == "--after" && int.TryParse(args[1], out int old)) // after an update: first the old window and its Python side have to be gone
        {
            try { Process.GetProcessById(old).WaitForExit(60000); } catch (ArgumentException) { }
            for (int i = 0; i < 150; i++) { try { using (var c = new System.Net.Sockets.TcpClient()) c.Connect("127.0.0.1", new Uri(Api.Root).Port); Thread.Sleep(400); } catch (System.Net.Sockets.SocketException) { break; } }
        }
        using (var one = new Mutex(true, "SpaceLemonStudio.Window", out bool first))
        {
            if (!first) { var h = FindWindow(null, "SpaceLemon Studio"); if (h != IntPtr.Zero) { if (IsIconic(h)) ShowWindow(h, 9); SetForegroundWindow(h); } return; }
            var app = MakeApp(); var splash = new Splash(); splash.Show(); var main = new Studio(); app.MainWindow = main; var began = DateTime.Now;
            splash.Closed += (s, e) => { if (!main.IsLoaded) app.Shutdown(); };
            app.Startup += async (s, e) =>
            {
                try { await main.Prepare(splash.Say); } catch (Exception x) { Log(x); main.Trouble("Something went wrong: " + x.Message); }
                var more = TimeSpan.FromSeconds(1.5) - (DateTime.Now - began); if (more > TimeSpan.Zero) await Task.Delay(more);
                if (app.Dispatcher.HasShutdownStarted) return;
                main.Show(); main.Activate(); splash.Close();
            };
            app.Run();
        }
    }
#endif
    /// Starts the Python side when it is not there yet, and waits until it answers.
    public static async Task<State> StartUp()
    {
        Process p = null;
        for (int i = 0; i < 120; i++)
        {
            try { return await Api.Get<State>("/api/state"); } catch (Problem) { }
            if (p == null)
            {
                string py = Path.Combine(Home, "engine", "python", "pythonw.exe"), main = Path.Combine(Home, "app", "main.py");
                if (!File.Exists(py) || !File.Exists(main)) throw new Problem(File.Exists(main) ? "This copy has no drawing engine, and does not know where to get it. Download the newest release of SpaceLemon Studio." : "The app's files are not complete: " + main + " is missing.");
                p = Process.Start(new ProcessStartInfo(py, $"\"{main}\" --for {Process.GetCurrentProcess().Id}") { WorkingDirectory = Home, UseShellExecute = false });
            }
            else if (p.HasExited) throw new Problem("The app could not start. Look in data\\logs\\app.log.");
            await Task.Delay(400);
        }
        throw new Problem("The app did not answer in time. Look in data\\logs\\app.log.");
    }
}

/// What was typed for one sticker, kept until it is replaced
class Form { public Cut cut; public bool touched; public Pose pose; public string prompt = "", common = "", how = "", own = "", seed = "", mode = "new", amount = "0.5", count = "1", rating = "", skin_tone = "", undertone = "", bust_size = ""; public bool open; public string first; }

partial class Studio : Window
{
    public static Studio Me;
    public string View = "create"; public List<LibItem> Lib = new List<LibItem>(); public List<Job> Jobs = new List<Job>(), Fix = new List<Job>(); public List<Sheet> Sheets = new List<Sheet>(); public Sheet Sheet;
    public List<string> Ratings = new List<string>(); public SortedDictionary<string, string> Themes = new SortedDictionary<string, string>(StringComparer.Ordinal); public bool Ready, Preview = true, Review = true, Crop, Play = true;
    string template = "", standard = "", templateMan = "", standardMan = "", themeTemplate = "", themeStandard = "", pick; List<SizeRow> sizes = new List<SizeRow>(); readonly Dictionary<string, Form> forms = new Dictionary<string, Form>(); readonly Dictionary<string, string> redo = new Dictionary<string, string>(); readonly HashSet<string> ticks = new HashSet<string>();
    readonly Dictionary<string, PromptInfo> prompts = new Dictionary<string, PromptInfo>(); readonly HashSet<Action> live = new HashSet<Action>(); readonly Dictionary<string, double> scrolls = new Dictionary<string, double>();
    readonly StackPanel nav = new StackPanel { Orientation = Orientation.Horizontal }; readonly Grid root = new Grid(); readonly ContentControl left = new ContentControl(), centre = new ContentControl(), right = new ContentControl(); readonly Border leftBox, rightBox; readonly ColumnDefinition leftCol = new ColumnDefinition(), rightCol = new ColumnDefinition();
    readonly Border toast; readonly DispatcherTimer toastTimer = new DispatcherTimer(); readonly Button engineButton, updateButton; readonly DockPanel header; readonly Dictionary<string, CheckBox> switches = new Dictionary<string, CheckBox>();
    readonly Grid whole = new Grid { Visibility = Visibility.Collapsed, Background = new SolidColorBrush(Color.FromArgb(0xf5, 0x4b, 0x5f, 0x6e)), Cursor = Cursors.Hand, Focusable = true }; readonly Image wholePic = new Image { Stretch = Stretch.Uniform }; readonly TextBlock wholeText = T("", "text"); Matrix zoom = Matrix.Identity; Point? grab; Matrix grabbed; bool moved;
    Editor editor; Detailers detailers; int turn, fetching = -1; string lastJobs = ""; bool want, engineStopped; public bool Started;

    public Studio()
    {
        Me = this; Title = "SpaceLemon Studio"; Width = Math.Min(1500, SystemParameters.WorkArea.Width); Height = Math.Min(950, SystemParameters.WorkArea.Height); MinWidth = 1250; MinHeight = 600; WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Background = Brush("bg"); Foreground = Brush("text"); FontFamily = U.Face; FontSize = 14; UseLayoutRounding = true; TextOptions.SetTextFormattingMode(this, TextFormattingMode.Ideal);
        string icon = Path.Combine(Program.Home, "app", "icon.ico"); BitmapFrame pic = null; if (File.Exists(icon)) { pic = BitmapDecoder.Create(new Uri(icon), BitmapCreateOptions.None, BitmapCacheOption.OnLoad).Frames.OrderByDescending(f => f.PixelWidth).First(); Icon = pic; }
        SourceInitialized += (s, e) => Program.DarkTitle(this);
        engineButton = B("Starting", () => Run(async () => { if (engineStopped) await Api.Do("/api/engine/restart"); else if (fetching >= 0) Go("setup"); else QueueDialog(); }), "", "What the drawing engine is doing. Click to see the queue: change the order, or pause"); engineButton.Height = 33; engineButton.VerticalAlignment = VerticalAlignment.Center; Fit(engineButton, "Restart engine", "Making 99, 99 min", "Paused, 99 waiting");
        updateButton = B("Update", () => UpdateDialog(), "", "A newer version of the app is ready"); updateButton.Background = updateButton.BorderBrush = Brush("lemon"); updateButton.Foreground = Brush("dark"); updateButton.Visibility = Visibility.Collapsed;
        header = new DockPanel { LastChildFill = true };
        var end = new StackPanel { Orientation = Orientation.Horizontal }; DockPanel.SetDock(end, Dock.Right); header.Children.Add(end);
        foreach (var (k, t, tip) in new[] { ("review", "Review drafts", "On: you see a quick draft first, and decide whether to finish it or draw it again. Off: every picture is finished straight away"), ("preview", "Live preview", "Show pictures while they are being drawn. Applies to the next ones you start") })
        { var c = IconTick(t, tip, v => Run(async () => { await Api.Do("/api/option", new { key = k, value = v }); await Poll(); })); c.Margin = new Thickness(0, 0, 7, 0); switches[k] = c; end.Children.Add(c); }
        updateButton.Margin = new Thickness(0, 0, 7, 0); end.Children.Insert(0, updateButton); // the first one, so nothing moves when it appears
        foreach (var b in new[] { engineButton, B("Backup and storage", CareDialog, "", "Make a copy of everything you made, and see what takes up space"), B("Folders", ModelFolders, "", "Open the folders for prompts, models, LoRAs and detector files"), HelpButton(null), B("About", About, "", "The version, GitHub, Discord and credits") }) { b.Margin = new Thickness(0, 0, 7, 0); end.Children.Add(b); }
        var start = new StackPanel { Orientation = Orientation.Horizontal }; if (pic != null) start.Children.Add(new Image { Source = pic, Width = 34, Height = 34, Margin = new Thickness(0, 0, 14, 0) }); start.Children.Add(navBox); header.Children.Add(start);
        var body = new Grid(); body.ColumnDefinitions.Add(leftCol); body.ColumnDefinitions.Add(new ColumnDefinition()); body.ColumnDefinitions.Add(rightCol);
        leftBox = new Border { Child = left, BorderBrush = Brush("line"), BorderThickness = new Thickness(0, 0, 1, 0) }; rightBox = new Border { Child = right, BorderBrush = Brush("line"), BorderThickness = new Thickness(1, 0, 0, 0), Background = Brush("panel") };
        foreach (var c in new[] { left, centre, right }) c.Focusable = false;
        Grid.SetColumn(centre, 1); Grid.SetColumn(rightBox, 2); body.Children.Add(leftBox); body.Children.Add(centre); body.Children.Add(rightBox);
        var all = new DockPanel(); var top = new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(0, 0, 0, 1), Padding = new Thickness(14, 8, 8, 8), Child = header }; DockPanel.SetDock(top, Dock.Top); all.Children.Add(top); var usage = new UsageBar(); DockPanel.SetDock(usage, Dock.Bottom); all.Children.Add(usage); all.Children.Add(body);
        toast = new Border { Background = Brush("text"), CornerRadius = new CornerRadius(9), Padding = new Thickness(15, 9, 15, 9), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Bottom, Margin = new Thickness(0, 0, 0, 44), MaxWidth = 900, Visibility = Visibility.Collapsed };
        AutomationProperties.SetLiveSetting(toast, AutomationLiveSetting.Polite); toastTimer.Tick += (s, e) => { toastTimer.Stop(); Glide.Out(toast, () => { if (!toastTimer.IsEnabled) toast.Visibility = Visibility.Collapsed; }); };
        MakeWhole(); root.Children.Add(all); root.Children.Add(whole); root.Children.Add(toast); Content = root;
        centre.Content = new Border { Padding = new Thickness(18), Child = T("Starting SpaceLemon Studio...", "soft") };
        PreviewKeyDown += Keys; MouseDown += (s, e) => { if (Keyboard.FocusedElement is TextBox) Focus(); };
        Loaded += (s, e) => Run(async () => { if (!prepared) await Prepare(t => { }); await Watch(); }); Closing += Leave; Closed += (s, e) => bell?.Dispose(); Activated += (s, e) => { if (Started && View == "create") Run(async () => { if (await LoadFolders()) Render(); }); }; // back from the prompts folder
    }

    bool prepared; public string StatusText => engineButton.Content as string;
    public void Trouble(string t) { prepared = true; centre.Content = new Border { Padding = new Thickness(18), Child = Note(T(t), "bad") }; }
    /// Everything that has to be there before the window can show something
    public async Task Prepare(Action<string> say)
    {
        prepared = true; var get = EngineGet.Needed(); if (get != null) { waiting = get; return; }
        await Open(say);
    }
    EngineGet waiting;
    async Task Open(Action<string> say)
    {
        say("Starting the app");
        try { await Program.StartUp(); } catch (Problem e) { Trouble(e.Message); return; }
        say("Opening your characters");
        var setup = await Api.Get<Setup>("/api/setup"); Ratings = setup.ratings; template = setup.template; standard = setup.standard; templateMan = setup.template_man; standardMan = setup.standard_man; themeTemplate = setup.theme_template; themeStandard = setup.theme_standard; sizes = setup.sizes; Scenes = setup.scenes ?? new List<Scene>();
        editor = new Editor(this); detailers = new Detailers(this);
        await Task.WhenAll(LoadLibs(), LoadLib(), LoadSheets()); await LoadThemes(); say("Checking the model files"); await LoadFiles(); if (!files.ready) View = "setup"; await Poll(); Started = true; say("Ready"); Render(); if (Updates) Run(async () => { await Task.Delay(4000); await LookForUpdate(false); });
    }
    async Task Watch()
    {
        if (waiting != null) { await GetEngine(waiting); waiting = null; header.IsEnabled = nav.IsEnabled = true; centre.Content = new Border { Padding = new Thickness(18), Child = T("Starting SpaceLemon Studio...", "soft") }; await Open(t => { }); }
        if (!Started) return;
        while (true) { await Task.Delay(Preview && Jobs.Concat(Fix).Any(j => j.Live) ? 500 : 1500); await Poll(); }
    }
    void Leave(object o, System.ComponentModel.CancelEventArgs e)
    {
        string why = fetching >= 0 ? "Model files are still on their way. They stop when you close the app, and continue where they stopped when you press Download again." : Jobs.Any(j => j.Live) ? "Pictures are still being made. They stop when you close the app." : editor?.Unsaved == true ? "Your changes in the Edit screen are not saved." : detailers?.Dirty == true ? "Your changes to the detailer are not saved." : null;
        if (why != null && !Dialog.Sure(why, "Close anyway")) e.Cancel = true;
    }

    // ------------------------------------------------------------ messages and the whole picture
    public void Toast(string text, string label = null, Func<Task> act = null)
    {
        var line = new StackPanel { Orientation = Orientation.Horizontal }; var t = T(text, "dark"); t.MaxWidth = 720; line.Children.Add(t);
        if (label != null) { var b = B(T(label), act, "", label == "Undo" ? "Takes it back" : "Shows it"); AutomationProperties.SetName(b, label); b.Margin = new Thickness(12, 0, 0, 0); line.Children.Add(b); b.Click += (s, e) => toast.Visibility = Visibility.Collapsed; }
        bool there = toast.Visibility == Visibility.Visible; toast.Child = line; toast.Visibility = Visibility.Visible; if (there) toast.BeginAnimation(OpacityProperty, null); else Glide.In(toast, 0, 16); toastTimer.Stop(); toastTimer.Interval = TimeSpan.FromSeconds(label != null ? 9 : 5); toastTimer.Start();
    }
    void MakeWhole()
    {
        whole.RowDefinitions.Add(new RowDefinition()); whole.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        var box = new Grid { ClipToBounds = true, Margin = new Thickness(14, 14, 14, 0) }; box.Children.Add(wholePic); wholeText.HorizontalAlignment = HorizontalAlignment.Center; wholeText.Margin = new Thickness(0, 8, 0, 12); Grid.SetRow(wholeText, 1);
        whole.Children.Add(box); whole.Children.Add(wholeText); AutomationProperties.SetName(whole, "The whole picture"); RenderOptions.SetBitmapScalingMode(wholePic, BitmapScalingMode.HighQuality);
        whole.MouseWheel += (s, e) => { e.Handled = true; WholeZoom(e.GetPosition(box), e.Delta); };
        whole.MouseLeftButtonDown += (s, e) => { e.Handled = true; grab = e.GetPosition(whole); grabbed = zoom; moved = false; whole.CaptureMouse(); };
        whole.MouseMove += (s, e) => { if (grab is Point g) WholeDrag(e.GetPosition(whole) - g); };
        whole.MouseLeftButtonUp += (s, e) => { e.Handled = true; grab = null; whole.ReleaseMouseCapture(); if (!moved) CloseWhole(); };
    }
    public void WholeZoom(Point p, int delta)
    {
        double k = Math.Min(14, Math.Max(1, zoom.M11 * (delta > 0 ? 1.2 : 1 / 1.2))), by = k / zoom.M11;
        if (k <= 1.001) zoom = Matrix.Identity; else zoom.ScaleAt(by, by, p.X - Offset.X, p.Y - Offset.Y);
        wholePic.RenderTransform = new MatrixTransform(zoom);
    }
    Vector Offset => VisualTreeHelper.GetOffset(wholePic);
    public void WholeDrag(Vector d) { if (d.Length > 4) moved = true; if (moved && zoom.M11 > 1) { zoom = grabbed; zoom.Translate(d.X, d.Y); wholePic.RenderTransform = new MatrixTransform(zoom); } }
    public void Whole(string url, string name, string film = null) { Film.Stop(wholePic); reviewLarge = ""; zoom = Matrix.Identity; wholePic.RenderTransform = Transform.Identity; wholePic.Source = null; whole.Visibility = Visibility.Visible; Glide.Fade(whole, 150); whole.Focus(); Pics.Fill(wholePic, url, 0); if (film != null) Film.Play(wholePic, film + "&h=1600"); wholeText.Text = name + " - wheel to zoom, drag to move, click to close"; }
    void CloseWhole() { Film.Stop(wholePic); bool had = whole.Visibility == Visibility.Visible; whole.Visibility = Visibility.Collapsed; wholePic.Source = null; wholePic.Tag = ""; if (had) Focus(); }
    void Keys(object o, KeyEventArgs e)
    {
        if (ReviewKey(e)) { e.Handled = true; return; }
        if (whole.Visibility == Visibility.Visible) { if (e.Key == Key.Escape || e.Key == Key.Enter || e.Key == Key.Space) CloseWhole(); e.Handled = true; return; }
        if (View == "edit") { editor?.KeyDown(e); return; }
        if (View == "library" && e.Key == Key.Delete && Keyboard.Modifiers == ModifierKeys.None && !(Keyboard.FocusedElement is TextBox) && (picked.Count > 0 || open != null && Item(open) != null)) { e.Handled = true; Run(() => picked.Count > 0 ? DeleteDialog(picked.ToList(), fPeople && fName == "" && tagged == null) : DeleteDialog(new List<string> { open })); return; }
        if (View == "sheets" && e.Key == Key.Z && Keyboard.Modifiers == ModifierKeys.Control && !(Keyboard.FocusedElement is TextBox)) { e.Handled = true; Run(Undo); }
    }

    // ------------------------------------------------------------ the top of the window
    async Task ModelFolders()
    {
        var list = await Api.Get<List<FolderRow>>("/api/folders");
        new Dialog("Folders", d => Col(12, Join(Col(1, T("Prompts", "text", 14, true), Soft("Characters, themes and outfits, as text files")), B("Import prompts", async () => { d.Close(); await ImportPrompts(); }, "", "Adds prompt files for a rating: a zip file, a folder or text files"), B("Open", () => Api.Do("/api/open-prompts"), "", "Opens this folder in Windows")), Soft("To add a model, put its file in the right folder below. Then press the refresh button in Advanced."), list.Select((f, i) => Join(Col(1, T(f.name, "text", 14, true), Soft($"{f.about}, {Many(f.files, "file")}"), Soft(f.path)), B("Open", () => Api.Do($"/api/folders/{i}/open"), "", "Opens this folder in Windows"))), Bar(B("Close", () => d.Close(), "main"))), 620).ShowDialog();
    }
    /// Adds prompt files for ratings: first what to add, then what is in it, and only then it is done
    Task ImportPrompts()
    {
        List<string> paths = null;
        new Dialog("Import prompts", d => Col(14, T("Add outfits and poses for a rating. They come as a zip file, as a folder with a folder for each rating inside, or as text files."), Soft("You see what is in it before anything is added. Only import files from a source you trust."),
            Bar(B(T("Choose a zip or text files", "dark", 14, true), () => { var o = new Microsoft.Win32.OpenFileDialog { Filter = "Prompt files|*.zip;*.txt", Title = "Choose prompt files", Multiselect = true }; if (o.ShowDialog(d) == true) { paths = o.FileNames.ToList(); d.Close(); } }, "main", "A zip file you downloaded, or one or more text files"),
                B(T("Choose a folder"), () => { using (var f = new System.Windows.Forms.FolderBrowserDialog { Description = "Choose the folder with the prompt files.", ShowNewFolderButton = false }) if (f.ShowDialog() == System.Windows.Forms.DialogResult.OK) { paths = new List<string> { f.SelectedPath }; d.Close(); } }, "", "A folder with a folder for each rating, or the folder of one rating"), B("Cancel", () => d.Close()))), 560).ShowDialog();
        return paths == null ? Task.CompletedTask : ImportFrom(paths);
    }
    internal async Task ImportFrom(List<string> paths)
    {
        var p = await Api.Post<Pack>("/api/packs/look", new { paths }); string rating = ""; bool replace = false; var loose = p.ratings.FirstOrDefault(r => r.name == ""); int there = p.ratings.Sum(r => r.there);
        new Dialog("Import prompts", d =>
        {
            Button yes = null; yes = B("Import", async () =>
            {
                var r = await Api.Post<Packed>("/api/packs/import", new { paths, rating, replace }); d.Close(); await LoadFolders(); Render();
                Toast(r.files == 0 ? "Nothing new: you already have these prompts." : $"{Many(r.prompts, "prompt")} added for {string.Join(", ", r.ratings)}.");
            }, "main", "Adds these prompts to your prompts folder", loose == null);
            return Col(14, Col(8, p.ratings.Where(r => r.name != "").Select(r => Col(1, T(Rated(r.name), "text", 14, true), Soft($"{Many(r.prompts, "prompt")} in {Many(r.files, "file")}. " + (r.@new ? "You do not have this rating yet." : r.there > 0 ? $"{Many(r.there, "file")} of it is already here.".Replace("files of it is", "files of it are") : "New themes for this rating."))))),
                loose == null ? null : Col(6, T($"{Many(loose.files, "file")} with {Many(loose.prompts, "prompt")}"), Field("Rating these files are for", Pick(new[] { ("", "Choose a rating") }.Concat(Same(p.choices)), rating, v => { rating = v; yes.IsEnabled = v != ""; }, "Rating these files are for"))),
                there == 0 && loose == null ? null : Col(4, Tick("Replace files that are already here", false, v => replace = v, "Off: only new lines are added, and your own stay. On: your files move to the folder data\\removed"), Soft("Without this, your own lines stay and only new ones are added.")),
                p.left > 0 ? Soft($"{Many(p.left, "line")} left out: they have a word for a child or teenager. The characters of this app are adults only.") : null,
                Soft("These prompts are made by somebody else. The rating decides how revealing your pictures are."), Bar(yes, B("Cancel", () => d.Close())));
        }, 520).ShowDialog();
    }
    bool arrive; public void Go(string view) { arrive = arrive || View != view; View = view; pick = null; Render(); }
    /// A screen that was just opened glides in
    void Arrive() { if (!arrive) return; arrive = false; Glide.In(centre, 0, 12, 190); Glide.In(leftBox, -16, 0, 220); Glide.In(rightBox, 16, 0, 220); }

    // ------------------------------------------------------------ drawing and following the engine
    ScrollViewer Keep(UIElement inside, string key)
    {
        var s = Scroll(inside); scrolls.TryGetValue(key, out double y); bool on = false;
        s.Loaded += (o, e) => { if (y > 0) s.ScrollToVerticalOffset(y); Dispatcher.BeginInvoke(DispatcherPriority.Background, new Action(() => on = true)); };
        s.ScrollChanged += (o, e) => { if (on) scrolls[key] = s.VerticalOffset; };
        return s;
    }
    void Put(UIElement l, double lw, UIElement c, UIElement r, double rw, bool leftPanel = false)
    {
        foreach (var (slot, e) in new[] { (left, l), (centre, c), (right, r) }) if (slot.Content != e) slot.Content = e;
        leftBox.Visibility = l == null ? Visibility.Collapsed : Visibility.Visible; rightBox.Visibility = r == null ? Visibility.Collapsed : Visibility.Visible; leftBox.Background = leftPanel ? Brush("panel") : null;
        leftCol.Width = new GridLength(l == null ? 0 : lw); rightCol.Width = new GridLength(r == null ? 0 : rw);
    }
    public async void Render()
    {
        int mine = ++turn; want = false; DrawNav();
        try
        {
            if (View == "edit") { Put(null, 0, editor.Centre, editor.Side, 390); editor.Draw(); Arrive(); return; }
            Action show = View == "sheets" ? await SheetsView() : View == "library" ? await LibraryView() : View == "detailers" ? await detailers.View() : View == "wall" ? await WallView() : View == "wear" ? await WearView() : View == "rules" ? await RulesView() : View == "setup" ? await SetupView() : View == "advanced" ? await AdvancedView() : await CreateView();
            if (mine == turn) { show(); Arrive(); }
        }
        catch (Problem e) { if (mine == turn) Put(null, 0, new Border { Padding = new Thickness(18), Child = T(e.Message, "bad") }, null, 0); }
        catch (Exception e) { Program.Log(e); Toast("Something went wrong: " + e.Message); }
    }
    public void ShowParts(UIElement c, UIElement r, double rw) => Put(null, 0, c, r, rw);
    // do not take a box or a list away from someone who is using it
    static bool Busy => Keyboard.FocusedElement is TextBox || Keyboard.FocusedElement is ComboBoxItem || Mouse.LeftButton == MouseButtonState.Pressed;
    public async Task Poll()
    {
        State s;
        try { s = await Api.Get<State>("/api/state"); } catch (Problem) { s = new State { fetch = -1, engine = "App closed", jobs = Jobs.Concat(Fix).ToList(), preview = Preview, review = Review, crop = Crop, play = Play, face = FaceLevel, clothes = SameClothes, notify = Notify, updates = Updates, paused = Paused, until = until, left = left0 }; }
        bool changed = Ready != s.ready; Ready = s.ready; Preview = s.preview; Review = s.review; Crop = s.crop; Play = s.play; FaceLevel = s.face ?? "normal"; SameClothes = s.clothes; if (s.tags != null) RandomTags = s.tags; Jobs = s.jobs.Where(j => j.kind != "edit").ToList(); Fix = s.jobs.Where(j => j.kind == "edit").ToList();
        string sig = string.Join(",", Jobs.Select(j => j.id + (j.Live ? "live" : j.status) + j.seed + "." + j.rev)) + Preview;
        foreach (var (k, v) in new[] { ("review", Review), ("preview", Preview) }) switches[k].IsChecked = v;
        Paused = s.paused; left0 = s.left; until = s.until; fetching = s.fetch; int n = s.jobs.Count(j => j.Live); engineStopped = s.engine == "Stopped";
        engineButton.Content = engineStopped ? "Restart engine" : fetching >= 0 ? $"Files: {fetching}%" : n > 0 ? Busy1(n) : s.ready ? "Ready" : s.engine; engineButton.Foreground = Brush(Paused && n > 0 ? "lemon" : s.ready ? "good" : s.engine == "Starting" ? "text" : "bad");
        foreach (var a in live.ToList()) a();
        if (!Started) { lastJobs = sig; return; }
        if (View == "edit") editor.Update();
        if (sig != lastJobs || changed) { lastJobs = sig; DrawNav(); if ((View == "create" || View == "scene") && !changed) DrawJobs(); else if (View == "wall" && !changed) DrawWalls(); else if (View == "wear" && !changed) DrawWear(); else if (View != "edit" && View != "rules" && View != "detailers" && View != "advanced" && View != "setup") want = true; }
        await AfterPoll(s);
        if (want && !Busy) Render();
    }
    public async Task Refresh() { await Poll(); Render(); }
    /// Throws a finished picture away and draws it again, with a new seed
    async Task Again(Job j)
    {
        int films = Jobs.Count(x => x.old == "job:" + j.id);
        if (!Dialog.Sure($"Draw {j.title} again? This finished {(j.kind == "wall" ? "wallpaper" : "picture")} is thrown away, and this can't be undone." + (films > 0 ? " Its animation goes too." : "") + " To keep it, save it first.", "Draw again")) return;
        await Redraw(j); await Poll();
    }
    /// Draws pictures of the library again at once, each with its own prompt
    void RegenerateThem(List<string> files)
    {
        var items = files.Select(Item).Where(x => x != null).ToList(); if (items.Count == 0) return; if (items.Count > 50) throw new Problem("Choose at most 50 pictures to draw again in one go."); string many = "1"; bool check = false, face = FaceLevel != "off";
        new Dialog(items.Count == 1 ? "Draw this picture again" : $"Draw {items.Count} pictures again", d => Col(14, Soft("Each picture is drawn again with its own prompt, rating and theme, and a new seed. The old ones stay in Characters until you choose \"Save and remove old\"."),
            Field("New versions of each", Box(many, v => many = v)), Tick("Keep the face of the character", face, v => face = v, "The new picture follows the face of the character. Switch it off when the face is what went wrong"), Tick("Show me drafts first", check, v => check = v, "On: you see a quick draft of each and decide whether to finish it. Off: they are finished straight away"),
            Bar(B("Regenerate", async () =>
            {
                int n = (int)Read(many, "New versions of each", 1, 10); if (n * items.Count > 100) throw new Problem("That is more than 100 pictures at once. Choose fewer."); var none = new List<string>(); int sent = 0, scenic = 0; d.Close();
                try
                {
                    foreach (var x in items)
                    {
                        var p = await PromptOf(x.f); if (string.IsNullOrWhiteSpace(p.prompt)) { none.Add(x.name); continue; }
                        await Api.Post<Started>("/api/generate", new { old = x.f, sheet = "", theme = x.theme, x.rating, p.prompt, p.common, p.negative_how, p.negative_own, mode = "new", p.pose, shape = p.shape ?? "", scene = p.scene ?? "", light = p.light ?? "", shot = p.shot ?? "full", crop = Crop, face = face ? FaceLevel == "off" ? "normal" : FaceLevel : "off", clothes = SameClothes, count = n, review = check }); sent++; if (!string.IsNullOrEmpty(p.scene)) scenic++;
                    }
                }
                finally { await Poll(); }
                if (sent > 0) Toast($"{Many(sent * n, "picture")} on the way. They appear in {(scenic == 0 ? "Create" : scenic == sent ? "Scene" : "Create and Scene")}." + (none.Count > 0 ? $" Left out, because their prompt is not known: {string.Join(", ", none.Take(3))}." : ""), "Show", () => { Go(scenic == sent ? "scene" : "create"); return Task.CompletedTask; }); else throw new Problem("The prompt of " + string.Join(", ", none.Take(3)) + " is not known. Use Create new version and write one.");
            }, "main", "Starts at once"), B("Cancel", () => d.Close())))).ShowDialog();
    }
    /// Calls `update` after every look at the engine, for as long as `e` is on the screen
    public void Follow(FrameworkElement e, Action update) { e.Loaded += (s, a) => { live.Add(update); update(); }; e.Unloaded += (s, a) => live.Remove(update); }

    // ------------------------------------------------------------ shared by the screens
    public LibList Libs = new LibList { open = "", items = new List<LibRow>() }; public string LibName => Libs.items.FirstOrDefault(x => x.id == Libs.open)?.name ?? "My library";
    async Task LoadLibs() { Libs = await Api.Get<LibList>("/api/libraries"); libCentre = null; }
    /// Everything that was read from the library that was open is forgotten
    public async Task OpenLibrary(string id)
    {
        if (id == Libs.open) return;
        try
        {
            if (editor.Doc != null && editor.Unsaved) throw new Problem("Your changes in the Edit screen are not saved. Save or close that picture first.");
            await Api.Do("/api/libraries/open", new { id });
        }
        catch (Problem) { libCentre = null; Render(); throw; }  // the list shows again what is really open
        if (editor.Doc != null) editor.Close();
        toastTimer.Stop(); toast.Visibility = Visibility.Collapsed; CloseWhole(); Pics.Forget(); Film.Forget(); prompts.Clear(); picked.Clear(); undo.Clear(); anchor = -1; open = mVer = pick = null; away = null; sel = -1; swapping = false; Sheet = null; fTheme = fRating = fName = fText = fShow = ""; fPeople = true; scrolls.Clear();
        foreach (var k in forms.Keys.Where(k => !k.StartsWith("make:") || k.Contains(":picture:")).ToList()) forms.Remove(k);
        await Task.WhenAll(LoadLibs(), LoadLib(), LoadSheets()); await LoadFolders(); await Poll(); Render(); Toast(LibName + " is open.");
    }
    /// Who is in a library to begin with
    ComboBox PeoplePick(string value, Action<string> changed, string but = null, bool all = false)
    {
        var list = new List<(string, string)> { ("", "No characters") }; list.AddRange(Libs.items.Where(x => x.id != but).Select(x => ("of:" + x.id, $"Copy the names from {x.name} ({x.people})"))); if (all) list.Add(("*", "Everybody, with the ready-made characters"));
        return Pick(list, value, changed, "Characters");
    }
    const string PeopleTip = "With no characters the library starts empty, and gets the characters you make in it. Copied characters can be chosen in Create right away, with the same look and outfits. Their pictures are not copied.";
    /// The name of a new library, and its characters. null: cancelled
    (string name, string people)? AskLibrary(string title, string hint)
    {
        (string, string)? got = null; string name = "", people = "";
        new Dialog(title, d =>
        {
            var box = Box("", v => name = v, hint, 40); box.Loaded += (s, e) => box.Focus(); var ok = B("OK", () => { if (name.Trim() == "") return; got = (name.Trim(), people); d.Close(); }, "main"); ok.IsDefault = true;
            return Col(14, Field("Name", box), Field("Characters", PeoplePick("", v => people = v)), Soft(PeopleTip), Bar(ok, B("Cancel", () => d.Close())));
        }, 480).ShowDialog();
        return got;
    }
    string AskPeople(LibRow x)
    {
        string got = null, people = "";
        new Dialog("Characters of " + x.name, d => Col(14, Field("Characters", PeoplePick("", v => people = v, x.id, true)), Soft("This replaces the list of characters in this library. Characters with a picture in it always stay. Nothing is deleted, so you can change it back."), Bar(B("OK", () => { got = people; d.Close(); }, "main"), B("Cancel", () => d.Close()))), 480).ShowDialog();
        return got;
    }
    async Task NewLibrary()
    {
        await LoadLibs(); if (View == "library") Render(); if (!(AskLibrary("New library", "For example: Summer pack") is (string name, string people))) return;
        var r = await Api.Post<LibRow>("/api/libraries", new { name, people }); await LoadLibs(); await OpenLibrary(r.id);
    }
    /// The list of libraries: open, rename, add a folder, take one off the list
    async Task LibraryDialog()
    {
        await LoadLibs(); Render(); Func<Task> next = null; // what to do when the dialog is closed
        new Dialog("Libraries", d =>
        {
            void then(Func<Task> f) { next = f; d.Close(); }
            var rows = Libs.items.Select(x =>
            {
                bool now = x.id == Libs.open; string about = (x.pictures < 0 ? "Folder not found" : Many(x.pictures, "picture")) + ", " + Many(x.people, "character"); var path = Soft(x.path); path.TextWrapping = TextWrapping.NoWrap; path.TextTrimming = TextTrimming.CharacterEllipsis; path.ToolTip = x.path;
                var open = Fit(B(now ? "Is open" : "Open", () => then(() => OpenLibrary(x.id)), "main", null, !now && x.pictures >= 0), "Is open"); AutomationProperties.SetName(open, "Open " + x.name); open.VerticalAlignment = VerticalAlignment.Center;
                return (UIElement)new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Padding = new Thickness(12, 9, 12, 9), Child = Col(6, Join(Col(1, T(x.name, "text", 14, true), Soft(about), path), open), Bar(
                    B("Rename", () => { var n = Dialog.Ask("Rename " + x.name, "New name", x.name); if (n != null) then(async () => { await Api.Do("/api/libraries/rename", new { x.id, name = n }); await LoadLibs(); Render(); Toast("Renamed."); }); }, "plain"),
                    B("Characters", () => { var p = AskPeople(x); if (p != null) then(async () => { await Api.Do("/api/libraries/people", new { x.id, people = p }); await LoadLibs(); await LoadFolders(); Render(); Toast($"{x.name} now has {Many(Libs.items.First(y => y.id == x.id).people, "character")}."); }); }, "plain", "Choose who is in this library: nobody, the names from another one, or everybody with the ready-made characters"),
                    B("Show folder", () => Api.Do("/api/libraries/folder", new { x.id }), "plain", null, x.pictures >= 0),
                    B("Take off the list", () => { if (Dialog.Sure($"Take {x.name} off the list? The pictures stay in their folder, and you can add that folder again.", "Take off the list")) then(async () => { await Api.Do("/api/libraries/forget", new { x.id }); await LoadLibs(); Render(); Toast("Taken off the list. The folder is still there."); }); }, "plain", "The pictures stay in their folder", x.id != "" && !now))) };
            }).ToList();
            return Col(12, Soft("Each library has its own pictures, sheets and characters. Themes, ratings and outfits are shared by all of them."), rows, Bar(B("New library", () => then(NewLibrary), "main"), B("Add a folder...", () => then(AddFolder), "", "For a library that is already on this computer or on another drive"), B("Close", () => d.Close())));
        }, 600).ShowDialog();
        if (next != null) await next();
    }
    async Task AddFolder()
    {
        string path; using (var f = new System.Windows.Forms.FolderBrowserDialog { Description = "Choose the folder of the library. Inside are folders for themes, then names, then ratings.", ShowNewFolderButton = false }) { if (f.ShowDialog() != System.Windows.Forms.DialogResult.OK) return; path = f.SelectedPath; }
        if (!(AskLibrary("Add a library", "For example: " + Path.GetFileName(path)) is (string name, string people))) return;
        var r = await Api.Post<LibRow>("/api/libraries", new { name, path, people }); await LoadLibs(); await OpenLibrary(r.id);
    }
    public async Task LoadLib() { await LoadCollections(); Lib = (await Api.Get<List<LibItem>>("/api/library")).OrderBy(x => x.name, StringComparer.CurrentCultureIgnoreCase).ThenBy(x => x.f, StringComparer.Ordinal).ToList(); } // by name, everywhere
    public async Task LoadSheets() { Sheets = await Api.Get<List<Sheet>>("/api/sheets"); Sheet = Sheets.FirstOrDefault(s => s.id == Sheet?.id) ?? Sheets.FirstOrDefault(); }
    /// The ratings a picture can have: the prompts folders, and what is in the library
    public List<string> AllRatings => Ratings.Concat(Lib.Select(x => x.rating).Where(x => !string.IsNullOrEmpty(x)).Distinct()).Distinct().ToList();
    /// Reads the folders again. True if a rating folder or theme came or went
    async Task<bool> LoadFolders() { string seen() => string.Join("|", Ratings) + "||" + string.Join("|", Themes.Keys); var was = seen(); Ratings = (await Api.Get<Named>("/api/ratings")).ratings; await LoadThemes(); People = (await Api.Get<List<Person>>("/api/people")).OrderBy(p => p.name, StringComparer.CurrentCultureIgnoreCase).ToList(); return was != seen(); }
    public List<Person> People = new List<Person>();
    async Task LoadThemes() { Themes = new SortedDictionary<string, string>((await Api.Get<List<ThemeRow>>("/api/themes")).ToDictionary(x => x.name, x => x.prompt), StringComparer.Ordinal); }
    public LibItem Item(string f) => f != null && f.StartsWith("job:") ? Jobs.Where(j => "job:" + j.id == f).Select(j => new LibItem { f = f, name = j.title, rating = j.rating, theme = j.theme }).FirstOrDefault() : Lib.FirstOrDefault(x => x.f == f);
    /// The picture of an animation: in the library, or a new one in Create that is not saved yet
    string Still(Job j) => Jobs.FirstOrDefault(x => "job:" + x.id == j.old) is Job made ? Draft(made) : Full(j.old);
    public string NameOf(string f) => Item(f)?.name ?? f.Split('/').Last();
    public static string Full(string f) => "/img/full?f=" + Api.Enc(f);
    public static string Thumb(string f) => "/img/thumb?f=" + Api.Enc(f);
    public static string Draft(Job j) => $"/img/draft/{j.id}?v={j.seed}{j.status}{j.rev}";
    /// The address of the animation of a picture, or null when it has none or animations are switched off
    string FilmOf(LibItem x) => Play && x?.anim > 0 ? $"f={Api.Enc(x.f)}&t={x.anim}" : null;
    static string FilmOf(Job j) => $"job={j.id}&v={j.rev}";
    /// A job made for a sheet belongs to that sheet, unless its sticker was taken off it
    bool OnSheet(Job j) => !string.IsNullOrEmpty(j.sheet) && Sheets.Any(s => s.id == j.sheet && s.slots.Any(x => x?.sticker != null && x.sticker == j.old));
    public Button Look(string url, string name, double height = 270, string film = null) { var pic = Pics.Show(url, 800, height, name); if (film != null) Film.Play(pic, film + "&h=800"); var b = B(pic, () => Whole(url, name, film), "card", "Show the whole picture"); AutomationProperties.SetName(b, name); return b; }
    public static string Stage(Job j) => j.held ? "Waiting for the first picture, to copy its clothes" : j.status == "waiting" && j.stage == "Looking at the picture" ? j.stage : j.status == "waiting" ? Me.Paused ? "Paused" : "Waiting its turn" : j.kind == "anim" ? $"{j.stage}, {Math.Floor(Part(j))}% of all" : j.stage + (j.part > 0 && j.part < 1 ? $" {Math.Round(j.part.Value * 100)}%" : "");
    static double Part(Job j)
    {
        double p = j.part ?? 0; if (j.status == "waiting") return 0; if (j.kind == "anim") return j.step != null && j.step.Length > 1 ? Math.Min(99, 100 * (j.step[0] + p * j.step[1])) : 1;
        if (j.step != null && j.step.Length > 1) return 50 + 40 * (j.step[0] + p) / j.step[1];
        switch (j.stage) { case "Loading the model": return 4; case "Face first": return 4 + 4 * p; case "Drawing": return 8 + 32 * p; case "Enlarging": return 45; case "Cutting out": return 92; case "Saving": return 98; default: return 6; }
    }
    public FrameworkElement Progress(Job job, double high = TilePic)
    {
        var text = One(Stage(job)); var rest = One(" ", "soft", 13); var fill = new Border { Background = Brush("lemon"), CornerRadius = new CornerRadius(4), HorizontalAlignment = HorizontalAlignment.Left, Height = 8, Width = 0 }; var track = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(4), Height = 8, Child = fill };
        var pic = new Image(); var mat = Mat(pic); AutomationProperties.SetName(pic, "Live preview"); int shown = 0; bool loading = false;
        var retry = job.kind == "edit" ? null : B("Retry", async () =>
        {
            if (job.kind == "anim" && !Dialog.Sure($"Start the animation of {job.title} again? What is done so far is lost.", "Start again")) return;
            try { await Api.Do($"/api/jobs/{job.id}/restart"); } finally { await Poll(); }
        }); if (retry != null) retry.IsEnabled = job.retry;
        var all = Inside(mat, high, new Grid { Height = 54, Children = { Col(4, text, track, rest) } }, B(Glyph.With("Stop"), async () => { if (!Dialog.Sure($"Stop making {job.title}? What is done so far is lost.", "Stop")) return; await Api.Do($"/api/jobs/{job.id}/cancel"); await Poll(); }, "", "Stops making this one"), Icons(retry));
        Follow(all, async () =>
        {
            var j = Jobs.Concat(Fix).FirstOrDefault(x => x.id == job.id); if (j == null || !j.Live) return;
            if (retry != null) retry.IsEnabled = j.retry; if (j.frame < shown) { shown = 0; pic.Source = null; }  // it was started again
            text.Text = Stage(j); text.ToolTip = text.Text; Glide.Width(fill, track.ActualWidth * Part(j) / 100); rest.Text = (j.redoing > 0 ? $"Movement {j.redoing} again. " : "") + (j.held ? " " : (j.left < 50 ? "Under a minute" : $"About {Span(j.left)}") + (j.status == "waiting" ? " of work" : " left"));
            if (!Preview || j.frame <= shown || loading) return;
            loading = true; int n = j.frame;
            try { var p = await Task.Run(async () => Pics.Decode(await Api.Bytes($"/img/live/{j.id}?n={n}"), 0)); shown = n; pic.Source = p; } catch (Exception) { /* the sticker was just finished */ } finally { loading = false; }
        });
        return all;
    }
    public Task Act(string id, string what, object body = null) => Api.Do($"/api/jobs/{id}/{what}", body);
    async Task Redraw(Job j) { await Act(j.id, "again", new { prompt = redo.TryGetValue(j.id, out var t) ? t : j.prompt }); redo.Remove(j.id); ticks.Remove(j.id); }
    Button EditJob(Job j) => B("Edit", () => OpenEdit(new Doc { title = j.title, src = Draft(j), job = j.id, solid = j.Draft, prompt = j.prompt, rating = j.rating }), "", "Redraw part of it, crop it, or fix it by hand");
    public async Task OpenEdit(Doc d) { d.from = View; if (await editor.Open(d)) { View = "edit"; Render(); } }
    public async Task EditFile(string f, string sheet) => await OpenEdit(new Doc { title = NameOf(f), src = Full(f), old = f, sheet = sheet ?? "", rating = Item(f)?.rating, prompt = (await PromptOf(f)).prompt });
    public async Task AfterSave(Doc d, Saved r) { View = d.from == "edit" ? "library" : d.from; if (!string.IsNullOrEmpty(r.f) && View == "library") open = r.f; pick = null; await Task.WhenAll(LoadLib(), LoadSheets()); await Poll(); Render(); }
    async Task<PromptInfo> PromptOf(string f) { if (!prompts.TryGetValue(f, out var p)) prompts[f] = p = await Api.Get<PromptInfo>("/api/prompt?f=" + Api.Enc(f)); return p; }

    // ------------------------------------------------------------ animations
    string aRating = "", aRate = "drawn", aSeconds = "3", aQuality = "quick", aMove = "random"; bool aLoop, aOpen, aMouth = true;
    public async Task AnimateThem(List<string> files)
    {
        var items = files.Select(Item).Where(x => x != null).ToList(); if (items.Count == 0) return; if (items.Count > 20) throw new Problem("Choose at most 20 pictures to animate in one go.");
        await LoadFiles(); if (!this.files.parts.First(p => p.id == "video").here) { var v = this.files.parts.First(p => p.id == "video"); if (Dialog.Sure($"Animations are optional. They need AniSora V3.2, {GB(v.Left)} of model files that are not here yet. The setup screen shows where they come from, and asks before it downloads anything.", "Open setup")) { wants.Add("video"); Go("setup"); } return; }
        var all = await Api.Get<AnimList>("/api/animations"); var rates = items.Select(x => x.rating ?? "").Distinct().ToList(); bool one = items.Count == 1;
        string text = "", seed = ""; var adds = new Dictionary<string, string>(all.adds); if (!adds.ContainsKey(aRating)) aRating = "";
        List<string> ratingsNow() => aRating != "" ? new List<string> { aRating } : rates; // the movements must fit every picture
        List<AnimRow> fits() => all.items.Where(x => x.ratings == null || x.ratings.Count == 0 || ratingsNow().All(r => x.ratings.Contains(r))).ToList();
        new Dialog(one ? "Animate " + items[0].name : $"Animate {items.Count} pictures", d =>
        {
            var what = Area(text, 4, v => text = v, "For example: She waves and smiles."); AutomationProperties.SetName(what, "What happens"); var cost = Soft(" "); Expander more = null;
            var ownBox = Field("What happens", what, "One short, simple sentence works best. Every line is a movement of its own, up to four. They play one after another"); var moveSlot = new ContentControl { Focusable = false };
            void moves()
            {
                if (aMove != "random" && aMove != "own" && fits().All(x => x.name != aMove)) aMove = "random";
                moveSlot.Content = Field("Movement", Pick(new[] { ("random", "Surprise me: one that fits the rating") }.Concat(fits().Select(x => (x.name, x.name))).Concat(new[] { ("own", "Write my own") }), aMove, v => { aMove = v; var p = fits().FirstOrDefault(x => x.name == v); if (p != null) what.Text = p.prompt; else if (v == "own" && fits().Any(x => x.prompt == what.Text)) what.Text = ""; ownBox.Visibility = v == "random" ? Visibility.Collapsed : Visibility.Visible; told(); }, "Movement"), one ? "A ready-made movement for this rating, or your own" : "The same movement for every picture. Surprise me picks one for each picture");
                ownBox.Visibility = aMove == "random" ? Visibility.Collapsed : Visibility.Visible;
            }
            var added = new ContentControl(); void addedFor() => added.Content = Col(10, ratingsNow().Where(adds.ContainsKey).Select(r => Field($"Added for {Rated(r)}", Area(adds[r], 2, v => adds[r] = v), "This text goes into every animation with this rating, and your changes are kept")));
            var level = Pick(new[] { ("", one && rates[0] != "" ? $"Like the picture ({Rated(rates[0])})" : "Like the picture") }.Concat(Ratings.Where(adds.ContainsKey).Select(r => (r, Rated(r)))), aRating, v => { if (v == aRating) return; aRating = v; addedFor(); moves(); }, "Rating of the animation");
            more = new Expander { Header = "Advanced: quality, seconds, loop and more", IsExpanded = aOpen, Content = Col(10,
                Row(Field("Quality", Pick(new[] { ("quick", "Quick, to try it first"), ("high", "High"), ("best", "Best, the slowest") }, aQuality, v => { aQuality = v; told(); }), "Quick: small drawings. If you like the movement, you can have it drawn again in High or Best with one click. High: larger drawings, and the face is drawn again up close. Best: the largest drawings and the sharpest face"), Field("Seconds (1 to 5)", Box(aSeconds, v => { aSeconds = v; told(); }), "For each movement. Longer takes more time to make")),
                Tick("Loop: end where it started", aLoop, v => aLoop = v, "The last drawing leads back to the first, so it plays without a jump"),
                Tick("Keep the mouth still", aMouth, v => aMouth = v, "AniSora likes to let characters talk. This asks for lips that hardly move. Switch it off for talking, singing or laughing"),
                added,
                Row(Field("Seed (empty: random)", Box(seed, v => seed = v)), Field("Timing", Pick(new[] { ("drawn", "Hand-drawn anime"), ("few", "Limited anime, older series"), ("12", "Even, 12 a second"), ("8", "Even, 8 a second") }, aRate, v => aRate = v), "Hand-drawn: a drawing stays longer where little happens, as animators do it. Limited uses fewer drawings. Even looks smoother")),
                Bar(B("Save as preset", async () => { if (text.Trim() == "") throw new Problem("Choose a movement or write one first."); var made = AskPreset(ratingsNow().Where(r => r != "").ToList()); if (made == null) return; var r = await Api.Post<Named>("/api/animations", new { made.Value.name, text, ratings = made.Value.ratings }); all = await Api.Get<AnimList>("/api/animations"); aMove = made.Value.name; moves(); Toast("Saved. It is in the list from now on."); }, "", "Adds this movement to the list, for the ratings you tick")),
                cost) };
            more.Expanded += (s, e) => aOpen = true; more.Collapsed += (s, e) => aOpen = false;
            void told() { int m = aMove == "random" ? 1 : Math.Max(1, Math.Min(4, (text ?? "").Split('\n').Count(x => x.Trim() != ""))); double s = double.TryParse(aSeconds.Replace(',', '.'), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var v) ? Math.Max(1, Math.Min(5, v)) : 3; cost.Text = $"{(m == 1 ? "One movement" : m + " movements one after another")}, {m * s:0.#} seconds long. On an RTX 5070 Ti this takes about {Math.Max(1, Math.Ceiling(m * s * (aQuality == "quick" ? .6 : aQuality == "high" ? 1.6 : 2.1))):0} minutes{(one ? "" : " for each picture")}. Check it in Create, then save it."; }
            what.TextChanged += (s, e) => { var p = fits().FirstOrDefault(x => x.name == aMove); if (p != null && what.Text != p.prompt) { aMove = "own"; moves(); } told(); };
            moves(); addedFor(); told(); { var p = fits().FirstOrDefault(x => x.name == aMove); if (p != null) what.Text = p.prompt; }
            return Col(14, Field("Rating of the animation", level, "Decides which movements fit and what is added to the prompt. The picture keeps its own rating"), moveSlot, ownBox, more, Bar(Fit(B(Ready ? "Animate" : "Engine is starting", async () =>
            {
                if (seed.Trim() != "" && !seed.Trim().All(char.IsDigit)) throw new Problem("The seed is a whole number, or empty for a random one.");
                if (aMove != "random" && text.Trim() == "") throw new Problem("Write what happens, or choose a movement.");
                var r = await Api.Post<Started>("/api/animate", new { files = items.Select(x => x.f).ToList(), text = aMove == "random" ? "" : text, auto = aMove == "random" ? "random" : "", mouth = aMouth, adds, seconds = Read(aSeconds, "Seconds", 1, 5), rate = aRate, loop = aLoop, quality = aQuality, rating = aRating, seed = seed.Trim() });
                d.Close(); picked.Clear(); await Poll(); Render(); Toast($"{Many(r.jobs.Count, "animation")} on the way.", "Show", () => { Go("create"); return Task.CompletedTask; });
            }, "main", null, Ready), "Engine is starting"), B("Cancel", () => d.Close())));
        }, 520).ShowDialog();
    }
    (string name, List<string> ratings)? AskPreset(List<string> now)
    {
        string name = ""; var on = new HashSet<string>(now.Count > 0 ? now : Ratings); (string, List<string>)? got = null;
        new Dialog("Save as preset", d => { var ok = B("Save", () => { if (name.Trim() == "") throw new Problem("Give it a name first."); if (on.Count == 0) throw new Problem("Tick at least one rating."); got = (name.Trim(), Ratings.Where(on.Contains).ToList()); d.Close(); }, "main", "Adds it to the list");
            return Col(14, Field("Name", Box("", v => name = v, "For example: Bow", 60)), Col(6, Soft("Offer it for pictures with these ratings"), Col(4, Ratings.Select(r => Tick(Rated(r), on.Contains(r), v => { if (v) on.Add(r); else on.Remove(r); })))), Bar(ok, B("Cancel", () => d.Close()))); }, 440).ShowDialog();
        return got;
    }
    Button Better(Job j, string quality, string name)
    {
        var b = B(T(name), async () => { await Act(j.id, "better", new { quality }); await Refresh(); Toast($"The animation of {j.title} in {name} is on the way. This one stays."); }, "", quality == "high" ? "Larger drawings, and the face is drawn again up close" : "The largest drawings and the sharpest face. Takes the longest"); AutomationProperties.SetName(b, "Make it in " + name); return b;
    }
    /// What happens in it. Of a sequence, each movement can be made again
    object Movements(Job j)
    {
        var lines = (j.prompt ?? "").Split('\n'); if (lines.Length < 2) return Soft(j.prompt); if (!j.redo) return Col(4, lines.Select((x, i) => Soft($"{i + 1}. {x}")));
        return Col(6, lines.Select((x, i) => { var t = Soft($"{i + 1}. {x}"); t.MaxHeight = 54; t.TextTrimming = TextTrimming.CharacterEllipsis; t.ToolTip = x; var b = B("Make this movement again", () => RedoDialog(j, i + 1), "", "Only this one. The others stay as they are"); AutomationProperties.SetName(b, $"Make movement {i + 1} again"); return Join(t, b); }));
    }
    /// An animation that is being made, or waits to be saved
    FrameworkElement AnimCard(Job j) => j.Live ? Progress(j) : j.Done ? Inside(Look(Still(j), j.title + " (animation)", 270, FilmOf(j)), TilePic, Warned(j, $"Quality: {(j.quality == "best" ? "Best" : j.quality == "high" ? "High" : "Quick")}. " + (Item(j.old)?.anim > 0 ? "Saving it replaces the animation this picture has." : j.old.StartsWith("job:") ? "Saving it saves the picture too." : "Save it to play it in Characters.")),
            B("Save animation", async () => { if (Item(j.old)?.anim > 0 && !Dialog.Sure($"Replace the animation that this picture of {j.title} has? The old one moves to Removed pictures.", "Replace")) return; await Act(j.id, "keep", new { }); await LoadLib(); await Refresh(); Toast($"Saved. {j.title} now moves in Characters."); }, "main"),
            Icons(B("Animate again", async () => { await Act(j.id, "again", new { }); await Refresh(); }, "", "Makes another one with the same text and another movement"), B("Movements and quality", () => new Dialog("Animation of " + j.title, d => Col(14, Movements(j), !j.better ? null : Col(4, Label("Make it better", "Draws this animation again in a higher quality, with the same movement. This one stays too, so you can compare them"), Bar(j.quality == "high" ? null : Better(j, "high", "High"), Better(j, "best", "Best"))), Bar(B("Close", () => d.Close(), "main")))).ShowDialog(), "", "What happens in it. Make one movement again, or all of it in a higher quality"),
                B("Export as video", () => ClipDialog(null, j.id, j.title), "", "MP4 or GIF, with a colour or a picture as the background"), null, null, B("Discard", async () => { if (!SureDrop(j)) return; await Act(j.id, "discard"); await Refresh(); })))
        : Failed(j, TilePic, B("Try again", async () => { await Act(j.id, "again", new { }); await Refresh(); }, "main"), B("Discard", async () => { await Act(j.id, "discard"); await Refresh(); }));

    /// Pictures of one or more characters go to a folder or a zip file, with a headshot and a text about each character
    public void ExportCharacters(List<string> files)
    {
        var items = files.Select(Item).Where(x => x != null).ToList(); if (items.Count == 0) return; var names = items.Select(x => x.name).Distinct().ToList(); var groups = AllRatings.Concat(new[] { "" }).Where(r => items.Any(x => x.rating == r)).ToList();
        var on = new HashSet<string>(groups.Contains("sfw") ? new[] { "sfw" } : groups.ToArray()); bool prompts = true, zip = false; var sum = Soft(""); void count() => sum.Text = Many(items.Count(x => on.Contains(x.rating)), "picture"); count();
        new Dialog(names.Count == 1 ? "Export " + names[0] : $"Export {names.Count} characters", d => Col(14, Col(6, Soft("Ratings to export"), Col(4, groups.Select(r => Tick($"{(r == "" ? "no rating" : Rated(r))} ({items.Count(x => x.rating == r)})", on.Contains(r), v => { if (v) on.Add(r); else on.Remove(r); count(); })))),
            Tick("Include prompts, seeds and model", true, v => prompts = v, "Switch this off if you share the files and want to keep your prompts to yourself"), Tick("As one zip file", false, v => zip = v),
            Soft("You get pictures with a transparent background, sorted by rating and theme, plus a headshot and a text file for each character."), sum,
            Bar(B("Export", async () => { Toast("Exporting"); var r = await Api.Post<Given>("/api/export-characters", new { files, ratings = on.ToList(), prompts, zip }); d.Close(); Toast($"{Many(r.pictures, "picture")} exported.", "Open folder", () => Api.Do("/api/open-export", new { r.folder })); }, "main"), B("Cancel", () => d.Close())))).ShowDialog();
    }
    /// Pictures in the library get another rating: they move to that folder
    /// Another name for a character, everywhere
    void RenameWho(string old)
    {
        string v = old; new Dialog("Rename " + old, d =>
        {
            var say = T("", "bad"); say.Visibility = Visibility.Collapsed; var box = Box(old, x => v = x, "First and last name", 60);
            var ok = B("Rename", async () =>
            {
                var name = string.Join(" ", v.Split((char[])null, StringSplitOptions.RemoveEmptyEntries)); if (name == "" || name == old) return;
                try { await Renamed(old, name); d.Close(); } catch (Exception e) when (!(e is NullReferenceException)) { say.Text = e.Message; say.Visibility = Visibility.Visible; }
            }, "main", "Changes the name everywhere"); ok.IsDefault = true; box.Loaded += (s, e) => { box.Focus(); box.SelectAll(); };
            return Col(14, Field("New name", box), Soft("The name changes in every library: in the pictures and their files, the drafts, the sheets and the prompt lists. How they look stays the same."), say, Bar(ok, B("Cancel", () => d.Close())));
        }, 480).ShowDialog();
    }
    async Task Renamed(string old, string name, bool undo = false)
    {
        var r = await Api.Post<Rated2>("/api/people/rename", new { name = old, @new = name });
        var to = r.moved.ToDictionary(m => m.f, m => m.now); string at(string f) => f != null && to.TryGetValue(f, out var n) ? n : f;
        foreach (var f in to.Keys) { prompts.Remove(f); forms.Remove(f); }
        open = at(open); mVer = at(mVer); if (away != null) away.ver = at(away.ver); if (pick != null) pick = at(pick); var ticked = picked.Select(at).ToList(); picked.Clear(); foreach (var f in ticked) picked.Add(f);
        if (fName == old) fName = r.name; foreach (var a in new[] { "p:" + old }) { if (mLabel == a) mLabel = "p:" + r.name; if (mLast == a) mLast = "p:" + r.name; if (away?.label == a) away.label = "p:" + r.name; if (away?.last == a) away.last = "p:" + r.name; } if (mName == old) mName = r.name; if (mMany.Remove(old)) mMany.Add(r.name);
        await LoadFolders(); await Task.WhenAll(LoadLib(), LoadSheets(), LoadCollections()); if (Sheet != null) Sheet = Sheets.FirstOrDefault(s => s.id == Sheet.id) ?? Sheet; await Poll(); libCentre = null; Render();
        Toast($"{old} is now called {r.name}.", undo ? null : "Undo", async () => await Renamed(r.name, old, true));
    }
    async Task Rate(List<string> files, string rating, bool undo = false)
    {
        var was = files.Select(f => (f, r: Item(f)?.rating)).ToList(); var r = await Api.Post<Rated>("/api/rating", new { files, rating });
        foreach (var m in r.moved) { prompts.Remove(m.f); forms.Remove(m.f); if (open == m.f) open = m.now; } picked.Clear();
        await Task.WhenAll(LoadLib(), LoadSheets()); await Poll(); Render(); if (undo) return;
        var back = r.moved.Select(m => (m.now, was.First(x => x.f == m.f).r)).Where(x => Ratings.Contains(x.r)).GroupBy(x => x.r).ToList();
        Toast((r.moved.Count == 1 ? $"Now {Rated(rating)}." : $"{r.moved.Count} pictures are now {Rated(rating)}.") + (r.left.Count > 0 ? $" {r.left.Count} on a sheet stayed as they were." : ""), back.Count == 0 ? null : "Undo", async () => { foreach (var g in back) await Rate(g.Select(x => x.now).ToList(), g.Key, true); });
    }
    /// How closely new pictures follow the face that is already in the library. One setting for the whole app
    public string Shape = "";
    /// Which way up the page is
    FrameworkElement ShapeField() => Line("Orientation", Pick(new[] { ("", "Automatic: follows the pose"), ("portrait", "Portrait (upright)"), ("landscape", "Landscape (wide)") }, Shape, v => Shape = v, "Orientation of the picture"), "Which way up the picture is. Landscape suits lying, sitting and wide poses. A standing character has to fit the height, so they are drawn smaller. If you set a pose, it is placed on a page of this orientation.");
    // Create: a character alone on white. Scene: with a background. "auto" fits the theme, else the name of one from the list, or "own"
    public List<Scene> Scenes = new List<Scene>(); public string Back = "auto", BackText = "", Light = "", Shot = "full"; bool Scenic => mTab == "scene"; static bool IsScene(Job j) => !string.IsNullOrEmpty(j.scene) && string.IsNullOrEmpty(j.kind);
    public string SceneText() { if (Back == "auto") return Back; if (Back != "own") return Scenes.FirstOrDefault(x => x.name == Back)?.prompt ?? "auto"; if (BackText.Trim() == "") throw new Problem("Describe the background first, or choose another one."); return BackText.Trim(); }
    /// The backgrounds that belong to all of these themes
    public static List<Scene> ScenesOf(List<Scene> all, IEnumerable<string> themes) { var want = themes.ToList(); return all.Where(x => want.All(t => x.themes.Contains(t))).ToList(); }
    /// The background a picture was made with, back in the form
    public void UseScene(string text, string theme, string light, string shot) { if (string.IsNullOrEmpty(text)) return; var known = ScenesOf(Scenes, new[] { theme }).FirstOrDefault(x => x.prompt == text); Back = known?.name ?? "own"; if (known == null) BackText = text; Light = light ?? ""; Shot = string.IsNullOrEmpty(shot) ? "full" : shot; }
    static readonly (string, string)[] Lights = { ("", "As in the background"), ("morning", "Morning"), ("golden", "Golden hour"), ("overcast", "Cloudy"), ("rain", "Rain"), ("night", "Night"), ("neon", "Neon lights") }, Shots = { ("far", "Small, with a lot of background"), ("full", "Whole body"), ("thigh", "From the knees up"), ("upper", "Upper body"), ("face", "Close-up") };
    FrameworkElement BackField(params string[] themes)
    {
        bool many = mLabel == "group"; if (many && (Shot == "upper" || Shot == "face")) Shot = "full"; var fit = many ? Scenes.Where(x => x.themes.Intersect(themes).Any()).ToList() : ScenesOf(Scenes, themes); if (Back != "auto" && Back != "own" && !fit.Any(x => x.name == Back)) Back = "auto"; // another theme was chosen since
        var own = Field("Background in words", TagArea(BackText, 2, v => BackText = v, "For example: city, night, neon lights, rain"), "Short words separated by commas. {rain|snow} picks one at random"); void show() => own.Visibility = Back == "own" ? Visibility.Visible : Visibility.Collapsed;
        var pick = Pick(new[] { ("auto", "Fits the theme") }.Concat(fit.Select(x => (x.name, x.name))).Concat(new[] { ("own", "Write my own") }), Back, v => { Back = v; show(); }, "Background"); show();
        return Col(10, Field("Background", pick, "Fits the theme: the app picks one for every picture. The list has the backgrounds that belong to the theme. It is the file backgrounds.txt in the prompts folder, and you can add your own lines."), own,
            Row(Field("Light and weather", Pick(Lights, Light, v => Light = v, "Light and weather")), Field(many ? "Characters" : "Character", Pick(many ? Shots.Where(x => x.Item1 != "upper" && x.Item1 != "face") : Shots, Shot, v => Shot = v, "How much of the character"), "How much of the picture the character takes")));
    }
    FrameworkElement CropField() => Tick("Allow cropping", Crop, v => { Crop = v; Run(() => Api.Do("/api/option", new { key = "crop", value = v })); }, "On: a character that runs off the picture is kept, with a straight edge where it was cut off. Off: the prompt asks for the whole body, and a character that is still cut off is completed, or drawn again if too much is missing");
    public string FaceLevel = "normal"; public bool SameClothes = true;
    FrameworkElement ClothesField(MixInfo c, bool redraw)
    {
        var pick = Pick(new[] { ("same", "Keep the same outfit"), ("new", "New outfit every time") }, SameClothes ? "same" : "new", v => Run(async () => { SameClothes = v == "same"; await Api.Do("/api/option", new { key = "clothes", value = SameClothes }); if (redraw) Render(); }), "Automatic outfits");
        string img = string.IsNullOrEmpty(c?.clothes_f) ? Jobs.Where(j => j.id == c?.clothes_job).Select(Draft).FirstOrDefault() : Thumb(c.clothes_f); FrameworkElement thumb = null;
        if (img != null && SameClothes) { var b = B(Pics.Show(img, 120, 32, "Guide for the outfit"), () => Whole(string.IsNullOrEmpty(c.clothes_f) ? img : Full(c.clothes_f), "Guide for the outfit"), "card", "The picture whose clothes are used"); b.Padding = new Thickness(2); thumb = b; }
        return Line("Outfit", Beside(pick, thumb), "Keep the same outfit: every picture of this character in this theme wears what the first one wears. New outfit every time: each picture gets another one. This is for Outfit on Automatic; an outfit you choose yourself is always used.");
    }
    FrameworkElement FaceField(string name, string img)
    {
        var pick = Pick(new[] { ("off", "Off: the prompt decides"), ("light", "A little alike"), ("normal", "Alike (recommended)"), ("strong", "As close as possible") }, FaceLevel, v => { FaceLevel = v; Run(() => Api.Do("/api/option", new { key = "face", value = v })); }, "Keep the same face");
        FrameworkElement h = string.IsNullOrEmpty(img) ? null : Head(img, name ?? "", 38); if (h != null) h.HorizontalAlignment = HorizontalAlignment.Center;
        return Line("Face", Beside(pick, h), "New pictures follow the face of this character, so they stay the same person. A character without a picture gets a face first, and all pictures follow that one. Choose a lower setting if a new hairstyle in the prompt does not show up.");
    }
    /// A prompt stays folded until the person opens it. It then stays open until it is folded again
    readonly HashSet<string> unfolded = new HashSet<string>();
    Expander Fold(string key, string name, string tip, bool must, params object[] inside)
    {
        var head = T(name); head.ToolTip = tip; var e = new Expander { Header = head, IsExpanded = must || unfolded.Contains(key), Content = Col(10, inside) }; AutomationProperties.SetName(e, name);
        e.Expanded += (s, a) => { if (a.OriginalSource == e) unfolded.Add(key); }; e.Collapsed += (s, a) => { if (a.OriginalSource == e) unfolded.Remove(key); }; return e;
    }
    /// The negative prompt is the same for everything. Here words can be added, or others used, for this picture only
    FrameworkElement NegativeField(string how, string own, Action<string, string> changed)
    {
        var words = TagArea(own, 3, v => { own = v; changed(how, own); }, "For example: hat, glasses"); AutomationProperties.SetName(words, "Negative prompt for this picture"); words.Visibility = how == "" ? Visibility.Collapsed : Visibility.Visible;
        var pick = Pick(new[] { ("", "Standard"), ("add", "Standard, and these words"), ("replace", "Only these words") }, how, v => { how = v; changed(how, own); words.Visibility = v == "" ? Visibility.Collapsed : Visibility.Visible; if (v != "") words.Focus(); }, "Negative prompt");
        return Col(6, Line("Negative", pick, "What should not be in the picture. Standard is the one negative prompt for everything; you edit it in Advanced. Add words to it, or use only your own. Your choice is saved with the picture."), words);
    }
    /// The list of ratings
    public ComboBox RatingPick(string value, Action<string> changed)
    {
        return Pick(Same(Ratings.Contains(value) || string.IsNullOrEmpty(value) ? Ratings : Ratings.Concat(new[] { value })), value, changed);
    }
    string lastLook = ""; // the random look that was filled in last
    /// How a new character looks: empty, because that is up to the person
    FrameworkElement LookBox(Action changed)
    {
        var have = LookWords(mLook); var box = new ContentControl { Focusable = false };
        void took() { mLook = string.Join(", ", have); changed(); }
        void fill(string x) { have = LookWords(x); took(); box.Content = field(); }
        bool may() => have.Count == 0 || mLook == lastLook || Dialog.Sure("Replace the look you chose?", "Replace");
        FrameworkElement field() => TagField("look", "Look", have, took, () => ("", "", mMan), "Nothing chosen yet.", false, new object[] { B("Random look", async () => { if (!may()) return; fill((await Api.Get<Named>("/api/random-look?man=" + (mMan ? 1 : 0))).look); lastLook = mLook; }, "", "Makes up a look: hair, eyes, skin and build. Press it again for another one. You can change it after that"),
            B("Save as my template", async () => { if (have.Count == 0) throw new Problem("Choose a look first."); var x = (await Api.Post<Named>("/api/template", new { text = mLook, man = mMan })).template; if (mMan) templateMan = x; else template = x; Toast("Saved as your template."); }, "plain", "Keeps this look, so you can fill it in again later"), B("Load my template", async () => { if (may()) fill((await Api.Post<Named>("/api/look-of", new { text = mMan ? templateMan : template })).look); }, "plain") });
        box.Content = field(); return box;
    }
    /// A draft waiting for a decision: finish it, or draw it again
    StackPanel Review1(Job j) => Inside(Look(Draft(j), j.title + " (draft)"), TilePic, Warned(j, IsScene(j) ? "Quick draft. Finish adds detail and enlarges it." : "Quick draft. Finish adds detail, enlarges it and removes the background."),
        B("Finish", async () => { if (await Settle(new[] { j }, "Finishing") == null) return; await Act(j.id, "finish"); ticks.Remove(j.id); await Refresh(); }, "main"),
        Icons(B("Regenerate", async () => { await Redraw(j); await Refresh(); }, "", "Draws another draft with the same prompt and the same face"), EditJob(j), PoseButton(Draft(j), j.title), TagsButton(j),
            !j.own_face ? null : B("New face", async () => { await Act(j.id, "again", new { face = true }); ticks.Remove(j.id); await Refresh(); }, "", "Draws another face, and then every draft of this character again. Regenerate keeps this face"), B("Discard", async () => { if (!SureDrop(j)) return; await Act(j.id, "discard"); await Refresh(); })),
        !j.own_face ? null : SmallPic($"/img/face/{j.id}?v={j.seed}", j.title + " (face)", "The face that new pictures of this character follow"));

    /// The prompt form. old = an existing sticker; otherwise label() and theme of a new one
    FrameworkElement PromptForm(string key, PromptInfo p, string button, string old, string sheet, string theme, string rating, Func<string> label, bool fresh, string faceName = null, string faceImg = null, MixInfo worn = null, object[] extra = null)
    {
        bool isOld = old != null; string text = p.prompt ?? "", at = theme ?? (isOld ? old.Split('/')[0] : "");
        if (!forms.TryGetValue(key, out var v)) forms[key] = v = new Form { common = p.common ?? "", how = p.negative_how ?? "", own = p.negative_own ?? "", rating = rating ?? "", pose = p.pose, skin_tone = p.skin_tone ?? "", undertone = p.undertone ?? "", bust_size = p.bust_size ?? "" };
        if (v.cut == null || !v.touched && v.first != text) // nothing was chosen yet, and the clothes are known now
        {
            v.first = text; v.cut = cuts.TryGetValue(CutKey(text, at, rating ?? "", isOld ? "" : gWear), out var got) ? got.Copy() : new Cut(); if (fresh) v.cut.look.Clear(); // the look of a new character has its own box
            if (!isOld) foreach (var x in Words(p.extras)) foreach (var l in new[] { v.cut.look, v.cut.clothes, v.cut.pose, v.cut.actions, v.cut.special, v.cut.intimate, v.cut.always }) l.RemoveAll(y => string.Equals(Bare(x), Bare(y), StringComparison.OrdinalIgnoreCase)); // these have a box of their own
            if (!isOld && mOutfit == "auto") { v.cut.actions.Clear(); v.cut.special.Clear(); } // these are up to the person: a theme or rating only suggests the outfit and the pose
            if (!isOld && mOutfit == "auto") foreach (var x in mMine.Where(x => x.Key != "clothes" && x.Key != "extras" && x.Key != "body")) { var l = v.cut.Of(x.Key); l.Clear(); l.AddRange(x.Value); }
        }
        var suit = isOld ? null : mMine.TryGetValue("clothes", out var on) ? on : mMine["clothes"] = new List<string>(); // what the person wants worn, together with the clothes of the theme
        var extras = isOld ? null : mMine.TryGetValue("extras", out var ex) ? ex : mMine["extras"] = Words(p.extras); // any other details
        bool close = !isOld && (fresh ? Ratings.Any(Intimate) : faceName != "" && Intimate(rating)); // intimate details: only for R and 18+
        bool kept = close && !fresh && !string.IsNullOrEmpty(worn?.intimate); // they have them already, and like the look these stay
        var body = !close ? null : kept ? Words(worn.intimate) : mMine.TryGetValue("body", out var bo) ? bo : mMine["body"] = Words(mGen?.intimate);
        v.cut.intimate.Clear(); // they belong to the character: the app adds them above PG
        if (!isOld) formCut = v.cut;
        Button make = null; TextBlock missing = Soft(""); if (fresh) missing.MinHeight = 36; (string, string, bool) of() => (at, rating ?? "", fresh ? mMan : IsMan(text));
        string lacks() // what is still needed before a new character can be drawn
        {
            if (!fresh) return ""; string n = mName.Trim(), look = LookNeeds(Words(mLook)); var same = n == "" ? null : People.FirstOrDefault(x => plain(x.name) == plain(n));
            return same != null ? $"There is already a character called {same.name}. Choose them under Existing, or give the new one another name." : n == "" && look != "" ? $"Give the character a name, and choose {look}." : n == "" ? "Give the character a name first." : look != "" ? $"Choose {look} first, or press the Random look button." : "";
        }
        void hint() { string no = lacks(); make.IsEnabled = Ready && no == ""; missing.Text = no; missing.Visibility = fresh ? Visibility.Visible : Visibility.Collapsed; }
        if (!isOld) formHint = hint;
        void touched(string part) { v.touched = true; if (!isOld) mMine[part] = v.cut.Of(part).ToList(); }
        TextBox seed = Box(v.seed, x => v.seed = x);
        var amount = Field("How much to change: 0.3 a little, 0.5 clearly, 0.7 a lot", Box(v.amount, x => v.amount = x)); amount.Visibility = v.mode == "redraw" ? Visibility.Visible : Visibility.Collapsed;
        var stand = PoseField(() => v.pose, x => v.pose = x, old); stand.Visibility = v.mode == "redraw" ? Visibility.Collapsed : Visibility.Visible;
        var shape = ShapeField(); shape.Visibility = stand.Visibility; int k = !isOld && Scenic ? 1 : 0; bool two = k == 1 && mDuo != null; if (two) stand.Visibility = Visibility.Collapsed; string had = isOld ? p.scene ?? "" : "";
        var many = Box(v.count, x => v.count = x); many.Width = 60; many.HorizontalAlignment = HorizontalAlignment.Left; AutomationProperties.SetName(many, "How many pictures");
        var skinTones = new[] { ("", "From prompt"), ("fair", "Fair"), ("light", "Light"), ("light brown", "Light brown"), ("medium brown", "Medium brown"), ("olive", "Olive"), ("tan", "Tan"), ("deep brown", "Deep brown"), ("very deep brown", "Very deep brown") };
        var undertones = new[] { ("", "From prompt"), ("warm golden", "Warm golden"), ("warm peach", "Warm peach"), ("neutral", "Neutral"), ("cool pink", "Cool pink"), ("cool red", "Cool red"), ("olive", "Olive") };
        var bustSizes = new[] { ("", "From prompt"), ("flat chest", "Flat"), ("small breasts", "Small"), ("medium breasts", "Medium"), ("large breasts", "Large"), ("huge breasts", "Very large"), ("gigantic breasts", "Extra large") };
        var begin = !isOld ? null : Line("Start from", Pick(new[] { ("new", "Scratch: a new picture"), ("redraw", "This picture, with changes") }, v.mode, x => { v.mode = x; amount.Visibility = x == "redraw" ? Visibility.Visible : Visibility.Collapsed; shape.Visibility = stand.Visibility = x == "redraw" ? Visibility.Collapsed : Visibility.Visible; }, "Start from"));
        var more = new Expander { Header = isOld ? "More options" : "Advanced: seed", IsExpanded = v.open, Content = Col(isOld ? FaceField(faceName ?? "", faceImg) : null, isOld ? begin : null, isOld ? amount : null, isOld && had == "" ? CropField() : null, isOld ? shape : null, isOld ? stand : null, Field("Seed (empty: random)", seed, "The number behind the randomness. The same seed and prompt give the same picture. Leave it empty for something new."), p.seed != null ? Bar(B($"Use this picture's seed ({p.seed})", () => seed.Text = p.seed.ToString(), "plain")) : null, isOld ? NegativeField(v.how, v.own, (h, o) => { v.how = h; v.own = o; }) : null, extra) };
        more.Expanded += (s, e) => v.open = true; more.Collapsed += (s, e) => v.open = false;
        bool held = isOld || worn != null && worn.locked; var wears = !isOld || v.cut.clothes.Count == 0 ? null : Lines(2, "Wears: " + string.Join(", ", v.cut.clothes.Select(TagText))); int m = k + (isOld ? 0 : 1) + (close ? 1 : 0);
        var all = Col(10, p.source == "none" ? Note("The prompt of this picture is not known. Choose tags to make a new version.") : null, wears,
            isOld ? null : ReferenceField(), k == 0 ? null : H3("3. Choose a background"), k == 0 ? null : BackField(theme), isOld ? null : H3($"{3 + k}. How they look"), fresh ? LookBox(() => hint()) : isOld ? Field("Look", TagField("look", "Look", v.cut.look, () => { }, of, "Not known", true)) : TagField("look", "Look", v.cut.look, () => { }, of, "Not known", true),
            Field("Skin tone", Pick(skinTones, v.skin_tone, x => v.skin_tone = x, "Skin tone"), "Replaces skin-tone tags from the character and preset. Saved with the character when you keep a picture."),
            Field("Undertone", Pick(undertones, v.undertone, x => v.undertone = x, "Undertone"), "Replaces undertone tags from the character and preset."),
            Soft(fresh ? "Once you save a picture of this character, this can't be changed any more. That keeps them the same person." : held ? "How a saved character looks stays the same in every picture." : "This is how the character was made. For another look, make a new character."),
            !close ? null : H3($"{4 + k}. Intimate details"), !close ? null : kept ? TagField("intimate", "Intimate details", body, () => { }, of, "", true) : Soft(fresh ? "What the body is like, for R and 18+ only" + (Intimate(rating) ? "" : ", so not in this first picture") + ". Leave it empty for a random choice. Once you save a picture, this can't be changed any more." : "Nothing is saved for this character yet. What you choose is saved with the first R or 18+ picture you keep. After that it can't be changed any more."),
            !close ? null : kept ? Soft("Saved with the character, so it stays the same. It is used in R and 18+ only.") : IntimateField(body, () => v.touched = true, of, fresh),
            isOld ? null : H3($"{3 + m}. Clothing"), isOld ? null : Soft("What you choose here goes together with the clothes of the theme: red boots take the place of its shoes, and the rest stays."), isOld ? null : ClothingField(v.cut, suit, () => v.touched = true, of, gRef != null && gRef.use != "style"),
            two ? Soft("With two characters, what they do together takes the place of the pose and the actions.") : null, Pieces(v.cut, touched, of, isOld ? 0 : 4 + m, two), isOld ? null : H3($"{6 + m - (two ? 2 : 0)}. Extras"), isOld ? null : Soft("Everything that has no box of its own: an animal, a thing, an effect, the light. Type it or choose it."), isOld ? null : TagField("extras", "Extras", extras, () => v.touched = true, of, "Nothing extra"), isOld ? null : H3($"{7 + m - (two ? 2 : 0)}. Options"),
            Field("Bust size", Pick(bustSizes, v.bust_size, x => v.bust_size = x, "Bust size"), "Replaces conflicting size tags. Saved with the character when you keep a picture."),
            Line("Pictures", many, "How many to make in one go. Each one is different."), isOld ? null : FaceField(faceName ?? "", faceImg), isOld || gWear != "" ? null : ClothesField(worn, true),
            isOld || k == 1 ? null : CropField(), isOld ? null : shape, isOld ? null : stand, isOld ? null : NegativeField(v.how, v.own, (h, o) => { v.how = h; v.own = o; }), isOld ? null : more,
            missing, Bar(make = Fit(B(Ready ? button : "Engine is starting", async () =>
            {
                string s = v.seed.Trim(); string no = lacks(); if (no != "") throw new Problem(no); if (s != "" && !s.All(char.IsDigit)) throw new Problem("The seed is a whole number, or empty for a random one.");
                var made = await Api.Post<Started>("/api/generate", new { old = old ?? "", sheet, theme, label = label?.Invoke(), man = fresh && mMan, rating, prompt = v.cut.Text(!fresh), v.common, v.skin_tone, v.undertone, v.bust_size, look = fresh ? mLook : "-", negative_how = v.how, negative_own = v.own, garment = isOld ? "" : gWear, clothing = isOld ? "" : string.Join(", ", suit), extras = isOld ? null : string.Join(", ", extras), intimate = close && !kept ? string.Join(", ", body) : null, dressed = true, reference = isOld ? null : gRef, seed = s, v.mode, v.pose, shape = Shape, scene = isOld ? had : k == 1 ? SceneText() : "", light = isOld ? p.light ?? "" : Light, shot = isOld ? p.shot ?? "full" : Shot, crop = Crop, face = FaceLevel, clothes = SameClothes, amount = Read(v.amount, "How much to change", .1, 1), style = isOld ? null : mStyle, duo = isOld ? null : k == 1 && mDuo != null ? (object)mDuo : "", count = (int)Read(v.count, "How many", 1, 20) });
                if (!isOld && ForSheet() != null) foreach (var id in made.jobs) placed[id] = mPlace.Value;
                await Poll(); if (isOld) Render();
            }, "main", null, Ready), button, "Engine is starting"), B("Reset", () => { if (!Dialog.Sure("Put the tags and options back? What you changed here is lost.", "Reset")) return; if (fresh) mLook = ""; if (!isOld) mMine.Clear(); forms.Remove(key); Render(); }, "plain", "Puts the tags and options back")), isOld ? more : null); hint(); return all;
    }

    /// Old and new next to each other
    FrameworkElement Compare(List<Job> jobs, string f, Sheet sheet)
    {
        var j = jobs.FirstOrDefault(x => x.id == pick) ?? jobs[0];
        async Task finish(bool remove)
        {
            var r = await Api.Post<Saved>($"/api/jobs/{j.id}/keep", new { swap = sheet != null, remove_old = remove });
            if (sheet != null) foreach (var x in jobs) if (x.id != j.id) await Act(x.id, "discard");
            forms.Remove(f); pick = null; await Task.WhenAll(LoadLib(), LoadSheets()); await Poll(); Render(); Toast(string.IsNullOrEmpty(r.note) ? sheet != null ? "The new one is on the sheet." : $"Saved to {LibName}." : r.note);
        }
        return Col(H3(jobs.Count > 1 ? $"{jobs.Count} new versions are ready" : "A new version is ready"), Row(Col(4, Look(Full(f), "Old", 220), T("Old")), Col(4, Look(Draft(j), "New", 220), T("New"))), string.IsNullOrEmpty(j.warn) ? null : Note(j.warn),
            jobs.Count > 1 ? Bar(jobs.Select(x => { var b = B(Col(3, Pics.Show(Draft(x), 200, 84, "Version"), T($"Seed {x.seed}", "text", 11)), () => { pick = x.id; Render(); }, "card", "Compares this version with the old one"); b.Width = 100; if (x == j) b.BorderBrush = Brush("lemon"); return b; })) : null,
            Bar(B(sheet != null ? "Use the new one" : "Save as a new version", () => finish(false), "main", sheet != null ? "The old one stays in Characters" : "You keep both"), B("Replace the old one", async () => { if (Dialog.Sure($"Replace the old picture of {NameOf(f)}? It moves to Removed pictures.", "Replace")) await finish(true); }, "", "The old picture moves to Removed pictures"), EditJob(j), PoseButton(Draft(j), j.title), B("Keep only the old one", async () => { if (!Dialog.Sure($"Discard {(jobs.Count > 1 ? $"these {jobs.Count} new versions" : "the new version")}? This can't be undone.", "Discard")) return; foreach (var x in jobs) await Act(x.id, "discard"); await Refresh(); })));
    }

    Button RetryButton(string f) { var b = B(Glyph.With("Retry"), () => RetryDialog(f), "", "Draws this picture again at once, without going to Create. You choose whether it overwrites this one or is saved as a new one"); AutomationProperties.SetName(b, "Retry"); return b; }
    /// A new version of the picture that is open in the library
    FrameworkElement Coming(Job j) => j.kind == "card" && !j.Live && j.status != "failed" ? Note(Col(T("The character card is ready in Create."), Bar(B(T("Open Create"), () => Go("create"), "", "Save it there, or discard it")))) : j.Live ? Col(6, H3(j.kind == "card" ? "Character card" : j.mode == "dress" ? "Another outfit" : j.auto == "replace" ? "The new picture, to overwrite this one" : "A new version"), Progress(j))
        : j.status == "failed" ? Note(Col(T(j.error ?? "", "bad"), Bar(B("Try again", async () => { await Act(j.id, "again", new { }); await Refresh(); }), B("Discard", async () => { await Act(j.id, "discard"); await Refresh(); }))))
        : Note(Col(T("A new version waits for you in " + (IsScene(j) ? "Scene." : "Create.") + (string.IsNullOrEmpty(j.warn) ? "" : " " + j.warn)), Bar(B(T(IsScene(j) ? "Open Scene" : "Open Create"), () => Go(IsScene(j) ? "scene" : "create"), "", "Save it there, or discard it"))));

    /// Everything you can do with one sticker: look, compare, remake
    async Task<Func<StackPanel>> StickerPanel(string f, Sheet sheet)
    {
        var p = await PromptOf(f); var it = Item(f); if (sheet != null) await CutUp(p.prompt, f.Split('/')[0], it?.rating);
        return () =>
        {
            var mine = sheet == null ? new List<Job>() : Jobs.Where(j => j.old == f && j.sheet == sheet.id).ToList(); var done = mine.Where(j => j.Done).ToList(); var drafts = mine.Where(j => j.Draft).ToList();
            return Col(10, Col(2, sheet != null || it == null ? (FrameworkElement)H2(NameOf(f)) : Join(H2(NameOf(f)), B("Rename character", () => RenameWho(it.name), "", "Gives this character another name, in all their pictures, outfits and sheets")), One(f.Split('/')[0] + (string.IsNullOrEmpty(it?.rating) ? "" : ", " + Rated(it.rating)) + (sheet != null || Collections.All(x => !x.files.Contains(f)) ? "" : ". In: " + string.Join(", ", Collections.Where(x => x.files.Contains(f)).Select(x => x.name))), "soft", 13)), sheet != null || it == null ? null : Row(Field("Rating of this picture", Pick(Same(Ratings.Contains(it.rating) ? Ratings : Ratings.Concat(new[] { it.rating ?? "" })), it.rating ?? "", v => { if (v != it.rating) Run(() => Rate(new List<string> { f }, v)); }, "Rating of this picture")), Field("Collection", CollectPick(() => new List<string> { f }))),
                done.Count > 0 ? (object)Compare(done, f, sheet) : new object[] { Look(Full(f), NameOf(f), 270, FilmOf(it)), Bar(sheet != null || it == null ? null : B("Create new version", () => NewVersion(f), "main", "Opens Create with this character, theme, rating and prompt filled in. A picture with a background opens in Scene"), sheet != null || it == null ? null : RetryButton(f), sheet != null || it == null ? null : B("Change outfit", () => DressDialog(f), "", "Draws other clothes on this picture. The face, the hair and the pose stay"), sheet != null || it == null ? null : B("Character card", () => CardDialog(f), "", "One page about this character: front, side and back, expressions, colours and a short profile"), sheet == null || it == null ? null : B(T("Open in Create"), () => NewVersion(f, sheet), "", "Opens the Create tab with everything about this character filled in: theme, rating, outfit, face and pose. What you save there takes this place on the sheet"), B("Edit this picture", () => EditFile(f, sheet?.id), "", "Redraw part of it, crop it, or fix it by hand"), it == null ? null : B("Show file", () => Api.Do("/api/show", new { f }), "", "Opens the folder in Windows with this picture selected"), sheet != null ? null : PoseButton(Full(f), NameOf(f)), it == null || sheet != null ? null : B("Animate", () => AnimateThem(new List<string> { f }), "", "Brings this character to life: a short animation that plays in Characters"), !(it?.anim > 0) || sheet != null ? null : B("Remove animation", async () => { if (!Dialog.Sure($"Remove this animation of {it.name}? It moves to Removed pictures, and the picture stays.", "Remove animation")) return; var r = await Api.Post<Kept>("/api/animate/remove", new { f }); await LoadLib(); Render(); string film = f.Substring(0, f.LastIndexOf('.')) + ".webp"; Toast("The animation is removed. The picture stays.", "Undo", async () => { await Api.Do("/api/restore", new { r.kept, f = film }); await LoadLib(); Render(); }); }, "", "Takes the animation away. The picture stays"), !(it?.anim > 0) || sheet != null ? null : B("Export as video", () => ClipDialog(f, null, it.name), "", "The animation as MP4 or GIF, with a colour or a picture as the background"), it == null || sheet != null ? null : B("Make a wallpaper", () => WallFrom(new List<string> { f }), "", "Opens the Wallpaper tab with this character chosen"), it == null || sheet != null ? null : B(it.fav ? "Remove from favourites" : "Add to favourites", () => Love(new List<string> { f }, null, !it.fav), "", "A star for this picture. In Characters, choose Favourites to see only those"), it == null || sheet != null ? null : B("Export character", () => ExportCharacters(Lib.Where(x => x.name == it.name).Select(x => x.f).ToList()), "", "Saves all pictures of this character, a headshot and a text file in a folder or zip file")) },
                sheet != null ? null : Jobs.Where(j => j.old == f && j.kind != "anim" && j.kind != "wall" && string.IsNullOrEmpty(j.sheet)).Select(Coming),
                sheet != null ? null : Jobs.Where(j => j.kind == "anim" && j.old == f).Select(j => Col(6, H3("Animation"), AnimCard(j))),
                mine.Where(j => j.Live).Select(j => Progress(j)), drafts.Count > 0 ? H3(drafts.Count > 1 ? $"{drafts.Count} drafts to check" : "A draft to check") : null, drafts.Select(Review1),
                mine.Where(j => j.status == "failed").Select(j => Note(Col(T(j.error ?? "", "bad"), Bar(B("OK", async () => { await Act(j.id, "discard"); await Refresh(); }))))),
                sheet == null ? null : H3(done.Count > 0 ? "Try again" : "Make a new version"), sheet == null ? null : PromptForm(f, p, "Generate new version", f, sheet.id, null, it?.rating, null, false, it?.name, it == null ? null : Lib.Any(x => x.name == it.name && x.face) ? Face(it.name) : FaceOf(it), extra: new object[] { it == null ? null : Field("Guide for later pictures", Bar(sheet == null || it == null ? null : B("Use this outfit", async () => { var r = await Api.Post<Switched>("/api/clothes", new { f }); Toast(r.on ? $"New pictures of {it.name} in {it.theme} wear this outfit." : "The first picture is the guide for the outfit again."); }, "", "New pictures of this character in this theme wear this outfit. Press again to stop"), sheet == null || it == null ? null : Fit(B(it.face ? "This is the face" : "Use this face", async () => { var r = await Api.Post<Switched>("/api/face", new { f }); await LoadLib(); Render(); Toast(r.on ? $"New pictures of {it.name} follow this face." : "The newest picture is the face again."); }, it.face ? "main" : "", it.face ? "New pictures follow this face. Press again to stop" : "New pictures of this character follow this face, and it becomes the headshot"), "This is the face"), PoseButton(Full(f), NameOf(f)))) }));
        };
    }
}
public class ThemeRow { public string name, prompt; }
