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
        using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("theme.xaml")) app.Resources = (ResourceDictionary)XamlReader.Load(s);
        app.DispatcherUnhandledException += (s, e) => { Log(e.Exception); e.Handled = true; if (Studio.Me?.IsLoaded == true) Studio.Me.Toast("Something went wrong: " + e.Exception.Message); else { MessageBox.Show(e.Exception.Message, "SpaceLemon Studio"); app.Shutdown(1); } };
        return app;
    }
#if !TEST
    [STAThread]
    static void Main()
    {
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
class Form { public Pose pose; public string prompt = "", common = "", negative = "", seed = "", mode = "new", amount = "0.5", count = "1", rating = ""; public bool open; public string first; }

partial class Studio : Window
{
    public static Studio Me;
    public string View = "create"; public List<LibItem> Lib = new List<LibItem>(); public List<Job> Jobs = new List<Job>(), Fix = new List<Job>(); public List<Sheet> Sheets = new List<Sheet>(); public Sheet Sheet;
    public List<string> Ratings = new List<string>(); public SortedDictionary<string, string> Themes = new SortedDictionary<string, string>(StringComparer.Ordinal); public bool Ready, Preview = true, Review = true, Crop, Play = true;
    string template = "", standard = "", templateMan = "", standardMan = "", themeTemplate = "", themeStandard = "", pick; List<SizeRow> sizes = new List<SizeRow>(); readonly Dictionary<string, Form> forms = new Dictionary<string, Form>(); readonly Dictionary<string, string> redo = new Dictionary<string, string>(); readonly HashSet<string> ticks = new HashSet<string>();
    readonly Dictionary<string, PromptInfo> prompts = new Dictionary<string, PromptInfo>(); readonly HashSet<Action> live = new HashSet<Action>(); readonly Dictionary<string, double> scrolls = new Dictionary<string, double>();
    readonly StackPanel nav = new StackPanel { Orientation = Orientation.Horizontal }; readonly Grid root = new Grid(); readonly ContentControl left = new ContentControl(), centre = new ContentControl(), right = new ContentControl(); readonly Border leftBox, rightBox; readonly ColumnDefinition leftCol = new ColumnDefinition(), rightCol = new ColumnDefinition();
    readonly Border toast; readonly DispatcherTimer toastTimer = new DispatcherTimer(); readonly Button engineButton; readonly DockPanel header; readonly Dictionary<string, CheckBox> switches = new Dictionary<string, CheckBox>();
    readonly Grid whole = new Grid { Visibility = Visibility.Collapsed, Background = new SolidColorBrush(Color.FromArgb(0xf5, 0x4b, 0x5f, 0x6e)), Cursor = Cursors.Hand, Focusable = true }; readonly Image wholePic = new Image { Stretch = Stretch.Uniform }; readonly TextBlock wholeText = T("", "text"); Matrix zoom = Matrix.Identity; Point? grab; Matrix grabbed; bool moved;
    Editor editor; Detailers detailers; int turn, fetching = -1; string lastJobs = ""; bool want, engineStopped; public bool Started;

    public Studio()
    {
        Me = this; Title = "SpaceLemon Studio"; Width = Math.Min(1500, SystemParameters.WorkArea.Width); Height = Math.Min(950, SystemParameters.WorkArea.Height); MinWidth = 1230; MinHeight = 600; WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Background = Brush("bg"); Foreground = Brush("text"); FontFamily = new FontFamily("Segoe UI"); FontSize = 14; UseLayoutRounding = true; TextOptions.SetTextFormattingMode(this, TextFormattingMode.Display);
        string icon = Path.Combine(Program.Home, "app", "icon.ico"); BitmapFrame pic = null; if (File.Exists(icon)) { pic = BitmapDecoder.Create(new Uri(icon), BitmapCreateOptions.None, BitmapCacheOption.OnLoad).Frames.OrderByDescending(f => f.PixelWidth).First(); Icon = pic; }
        SourceInitialized += (s, e) => Program.DarkTitle(this);
        engineButton = B("Starting", () => Run(async () => { if (engineStopped) await Api.Do("/api/engine/restart"); else Go(fetching >= 0 ? "setup" : "create"); }), "", "What the drawing engine is doing. Click to go to your new pictures"); Fit(engineButton, "Restart engine", "App closed", "Files: 100%");
        header = new DockPanel { LastChildFill = true };
        var end = new StackPanel { Orientation = Orientation.Horizontal }; DockPanel.SetDock(end, Dock.Right); header.Children.Add(end);
        foreach (var (k, t, tip) in new[] { ("review", "Review drafts", "On: you see a quick draft first, and decide whether to finish it or draw it again. Off: every picture is finished straight away"), ("preview", "Live preview", "Show pictures while they are being drawn. Applies to the next ones you start") })
        { var c = IconTick(t, tip, v => Run(async () => { await Api.Do("/api/option", new { key = k, value = v }); await Poll(); })); c.Margin = new Thickness(0, 0, 14, 0); switches[k] = c; end.Children.Add(c); }
        foreach (var b in new[] { B("Folders", ModelFolders, "", "Open the folders for prompts, models, LoRAs and detector files"), engineButton, HelpButton(null), B("About", About, "", "The version, GitHub, Discord and credits") }) { b.Margin = new Thickness(0, 0, 7, 0); end.Children.Add(b); }
        var start = new StackPanel { Orientation = Orientation.Horizontal }; if (pic != null) start.Children.Add(new Image { Source = pic, Width = 34, Height = 34, Margin = new Thickness(0, 0, 14, 0) }); start.Children.Add(nav); header.Children.Add(start);
        var body = new Grid(); body.ColumnDefinitions.Add(leftCol); body.ColumnDefinitions.Add(new ColumnDefinition()); body.ColumnDefinitions.Add(rightCol);
        leftBox = new Border { Child = left, BorderBrush = Brush("line"), BorderThickness = new Thickness(0, 0, 1, 0) }; rightBox = new Border { Child = right, BorderBrush = Brush("line"), BorderThickness = new Thickness(1, 0, 0, 0), Background = Brush("panel") };
        foreach (var c in new[] { left, centre, right }) c.Focusable = false;
        Grid.SetColumn(centre, 1); Grid.SetColumn(rightBox, 2); body.Children.Add(leftBox); body.Children.Add(centre); body.Children.Add(rightBox);
        var all = new DockPanel(); var top = new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(0, 0, 0, 1), Padding = new Thickness(14, 8, 8, 8), Child = header }; DockPanel.SetDock(top, Dock.Top); all.Children.Add(top); var usage = new UsageBar(); DockPanel.SetDock(usage, Dock.Bottom); all.Children.Add(usage); all.Children.Add(body);
        toast = new Border { Background = Brush("text"), CornerRadius = new CornerRadius(9), Padding = new Thickness(15, 9, 15, 9), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Bottom, Margin = new Thickness(0, 0, 0, 44), MaxWidth = 900, Visibility = Visibility.Collapsed };
        AutomationProperties.SetLiveSetting(toast, AutomationLiveSetting.Polite); toastTimer.Tick += (s, e) => { toastTimer.Stop(); toast.Visibility = Visibility.Collapsed; };
        MakeWhole(); root.Children.Add(all); root.Children.Add(whole); root.Children.Add(toast); Content = root;
        centre.Content = new Border { Padding = new Thickness(18), Child = T("Starting SpaceLemon Studio...", "soft") };
        PreviewKeyDown += Keys; MouseDown += (s, e) => { if (Keyboard.FocusedElement is TextBox) Keyboard.ClearFocus(); };
        Loaded += (s, e) => Run(async () => { if (!prepared) await Prepare(t => { }); await Watch(); }); Closing += Leave; Activated += (s, e) => { if (Started && View == "create") Run(async () => { if (await LoadFolders()) Render(); }); }; // back from the prompts folder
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
        say("Opening your library");
        var setup = await Api.Get<Setup>("/api/setup"); Ratings = setup.ratings; template = setup.template; standard = setup.standard; templateMan = setup.template_man; standardMan = setup.standard_man; themeTemplate = setup.theme_template; themeStandard = setup.theme_standard; sizes = setup.sizes; Scenes = setup.scenes ?? new List<Scene>();
        editor = new Editor(this); detailers = new Detailers(this);
        await Task.WhenAll(LoadLibs(), LoadLib(), LoadSheets()); await LoadThemes(); say("Checking the model files"); await LoadFiles(); if (!files.ready) View = "setup"; await Poll(); Started = true; say("Ready"); Render();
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
        toast.Child = line; toast.Visibility = Visibility.Visible; toastTimer.Stop(); toastTimer.Interval = TimeSpan.FromSeconds(label != null ? 9 : 5); toastTimer.Start();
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
    public void Whole(string url, string name, string film = null) { Film.Stop(wholePic); zoom = Matrix.Identity; wholePic.RenderTransform = Transform.Identity; wholePic.Source = null; whole.Visibility = Visibility.Visible; whole.Focus(); Pics.Fill(wholePic, url, 0); if (film != null) Film.Play(wholePic, film + "&h=1000"); wholeText.Text = name + " - wheel to zoom, drag to move, click to close"; }
    void CloseWhole() { Film.Stop(wholePic); whole.Visibility = Visibility.Collapsed; wholePic.Source = null; wholePic.Tag = ""; }
    void Keys(object o, KeyEventArgs e)
    {
        if (whole.Visibility == Visibility.Visible) { if (e.Key == Key.Escape || e.Key == Key.Enter || e.Key == Key.Space) CloseWhole(); e.Handled = true; return; }
        if (View == "edit") { editor?.KeyDown(e); return; }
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
            return Col(14, Col(8, p.ratings.Where(r => r.name != "").Select(r => Col(1, T(r.name, "text", 14, true), Soft($"{Many(r.prompts, "prompt")} in {Many(r.files, "file")}. " + (r.@new ? "You do not have this rating yet." : r.there > 0 ? $"{Many(r.there, "file")} of it is already here.".Replace("files of it is", "files of it are") : "New themes for this rating."))))),
                loose == null ? null : Col(6, T($"{Many(loose.files, "file")} with {Many(loose.prompts, "prompt")}"), Field("Rating these files are for", Pick(new[] { ("", "Choose a rating") }.Concat(Same(p.choices)), rating, v => { rating = v; yes.IsEnabled = v != ""; }, "Rating these files are for"))),
                there == 0 && loose == null ? null : Col(4, Tick("Replace files that are already here", false, v => replace = v, "Off: only new lines are added, and your own stay. On: your files move to the folder data\\removed"), Soft("Without this, your own lines stay and only new ones are added.")),
                p.left > 0 ? Soft($"{Many(p.left, "line")} left out: they have a word for a child or teenager. The characters of this app are adults only.") : null,
                Soft("These prompts are made by somebody else. The rating decides how revealing your pictures are."), Bar(yes, B("Cancel", () => d.Close())));
        }, 520).ShowDialog();
    }
    void DrawNav()
    {
        var wait = Jobs.Where(j => j.Done || j.Draft).ToList(); nav.Children.Clear();
        foreach (var (k, t, n) in new[] { ("create", "Create", wait.Count(j => !OnSheet(j) && j.kind != "wall")), ("edit", "Edit", 0), ("library", "Library", 0), ("sheets", "Sheets", wait.Count(OnSheet)), ("wall", "Wallpaper", wait.Count(j => j.kind == "wall")), ("detailers", "Detailers", 0), ("advanced", "Advanced", 0) })
        {
            var text = Glyph.With(t, Brush(View == k || k == "advanced" && View == "setup" ? "lemon" : "text")); object inside = text;
            if (k == "create" || k == "sheets" || k == "wall") inside = new StackPanel { Orientation = Orientation.Horizontal, Children = { text, new Border { Background = Brush("lemon"), CornerRadius = new CornerRadius(9), Width = 28, Visibility = n > 0 ? Visibility.Visible : Visibility.Hidden, Padding = new Thickness(0, 0, 0, 1), Margin = new Thickness(6, 0, 0, 0), Child = new TextBlock { Text = n > 99 ? "99+" : n.ToString(), Foreground = Brush("dark"), FontSize = 12, FontWeight = FontWeights.SemiBold, HorizontalAlignment = HorizontalAlignment.Center } } } };
            var b = B(inside, () => Go(k), "plain", k == "create" ? "Make new characters and check what is ready" : k == "sheets" ? "Put characters on a page, to print or cut" : k == "library" ? "Every character you saved" : k == "edit" ? "Redraw a part, crop, erase or paint" : k == "wall" ? "Characters with a background, in the size of a screen" : k == "advanced" ? "Another model, and LoRAs" : "What improves faces, eyes, hands and more"); if (View == k) b.Background = Brush("raise"); AutomationProperties.SetName(b, t); nav.Children.Add(b);
        }
    }
    public void Go(string view) { View = view; pick = null; Render(); }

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
            if (View == "edit") { Put(null, 0, editor.Centre, editor.Side, 390); editor.Draw(); return; }
            Action show = View == "sheets" ? await SheetsView() : View == "library" ? await LibraryView() : View == "detailers" ? await detailers.View() : View == "wall" ? await WallView() : View == "setup" ? await SetupView() : View == "advanced" ? await AdvancedView() : await CreateView();
            if (mine == turn) show();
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
        try { s = await Api.Get<State>("/api/state"); } catch (Problem) { s = new State { fetch = -1, engine = "App closed", jobs = Jobs.Concat(Fix).ToList(), preview = Preview, review = Review, crop = Crop, play = Play, face = FaceLevel, clothes = SameClothes }; }
        bool changed = Ready != s.ready; Ready = s.ready; Preview = s.preview; Review = s.review; Crop = s.crop; Play = s.play; FaceLevel = s.face ?? "normal"; SameClothes = s.clothes; Jobs = s.jobs.Where(j => j.kind != "edit").ToList(); Fix = s.jobs.Where(j => j.kind == "edit").ToList();
        string sig = string.Join(",", Jobs.Select(j => j.id + (j.Live ? "live" : j.status) + j.seed + "." + j.rev)) + Preview;
        foreach (var (k, v) in new[] { ("review", Review), ("preview", Preview) }) switches[k].IsChecked = v;
        fetching = s.fetch; int n = s.jobs.Count(j => j.Live); engineStopped = s.engine == "Stopped";
        engineButton.Content = engineStopped ? "Restart engine" : fetching >= 0 ? $"Files: {fetching}%" : n > 0 ? $"Making {n}" : s.ready ? "Ready" : s.engine; engineButton.Foreground = Brush(s.ready ? "good" : s.engine == "Starting" ? "text" : "bad");
        foreach (var a in live.ToList()) a();
        if (!Started) { lastJobs = sig; return; }
        if (View == "edit") editor.Update();
        if (sig != lastJobs || changed) { lastJobs = sig; DrawNav(); if (View == "create" && !changed) DrawJobs(); else if (View == "wall" && !changed) DrawWalls(); else if (View != "edit" && View != "detailers" && View != "advanced" && View != "setup") want = true; }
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
        new Dialog(items.Count == 1 ? "Draw this picture again" : $"Draw {items.Count} pictures again", d => Col(14, Soft("Each picture is drawn again with its own prompt, rating and theme, and a new seed. The old ones stay in the library until you choose \"Save and remove old\"."),
            Field("New versions of each", Box(many, v => many = v)), Tick("Keep the face of the character", face, v => face = v, "The new picture follows the face of the character. Switch it off when the face is what went wrong"), Tick("Show me drafts first", check, v => check = v, "On: you see a quick draft of each and decide whether to finish it. Off: they are finished straight away"),
            Bar(B("Regenerate", async () =>
            {
                int n = (int)Read(many, "New versions of each", 1, 10); if (n * items.Count > 100) throw new Problem("That is more than 100 pictures at once. Choose fewer."); var none = new List<string>(); int sent = 0; d.Close();
                try
                {
                    foreach (var x in items)
                    {
                        var p = await PromptOf(x.f); if (string.IsNullOrWhiteSpace(p.prompt)) { none.Add(x.name); continue; }
                        await Api.Post<Started>("/api/generate", new { old = x.f, sheet = "", theme = x.theme, x.rating, p.prompt, p.common, p.negative, mode = "new", p.pose, shape = p.shape ?? "", scene = p.scene ?? "", crop = Crop, face = face ? FaceLevel == "off" ? "normal" : FaceLevel : "off", clothes = SameClothes, count = n, review = check }); sent++;
                    }
                }
                finally { await Poll(); }
                if (sent > 0) Toast($"{Many(sent * n, "picture")} on the way. They appear in Create." + (none.Count > 0 ? $" Left out, because their prompt is not known: {string.Join(", ", none.Take(3))}." : ""), "Show", () => { Go("create"); return Task.CompletedTask; }); else throw new Problem("The prompt of " + string.Join(", ", none.Take(3)) + " is not known. Use Create new version and write one.");
            }, "main", "Starts at once"), B("Cancel", () => d.Close())))).ShowDialog();
    }
    /// Calls `update` after every look at the engine, for as long as `e` is on the screen
    public void Follow(FrameworkElement e, Action update) { e.Loaded += (s, a) => { live.Add(update); update(); }; e.Unloaded += (s, a) => live.Remove(update); }

    // ------------------------------------------------------------ shared by the screens
    public LibList Libs = new LibList { open = "", items = new List<LibRow>() }; public string LibName => Libs.items.FirstOrDefault(x => x.id == Libs.open)?.name ?? "My library";
    async Task LoadLibs() { Libs = await Api.Get<LibList>("/api/libraries"); Title = "SpaceLemon Studio - " + LibName; libCentre = null; }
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
        toastTimer.Stop(); toast.Visibility = Visibility.Collapsed; CloseWhole(); Pics.Forget(); Film.Forget(); prompts.Clear(); picked.Clear(); undo.Clear(); anchor = -1; open = mVer = pick = null; sel = -1; swapping = false; Sheet = null; fTheme = fRating = fName = fText = fShow = ""; fPeople = true; scrolls.Clear();
        foreach (var k in forms.Keys.Where(k => !k.StartsWith("make:") || k.Contains(":picture:")).ToList()) forms.Remove(k);
        await Task.WhenAll(LoadLibs(), LoadLib(), LoadSheets()); await LoadFolders(); await Poll(); Render(); Toast(LibName + " is open.");
    }
    /// Who is in a library to begin with
    ComboBox PeoplePick(string value, Action<string> changed, string but = null, bool all = false)
    {
        var list = new List<(string, string)> { ("", "No characters") }; list.AddRange(Libs.items.Where(x => x.id != but).Select(x => ("of:" + x.id, $"Copy the names from {x.name} ({x.people})"))); if (all) list.Add(("*", "Everybody in the prompts folder"));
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
                    B("Characters", () => { var p = AskPeople(x); if (p != null) then(async () => { await Api.Do("/api/libraries/people", new { x.id, people = p }); await LoadLibs(); await LoadFolders(); Render(); Toast($"{x.name} now has {Many(Libs.items.First(y => y.id == x.id).people, "character")}."); }); }, "plain", "Choose who is in this library: nobody, or the names from another one", x.id != ""),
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
    public async Task LoadLib() => Lib = (await Api.Get<List<LibItem>>("/api/library")).OrderBy(x => x.name, StringComparer.CurrentCultureIgnoreCase).ThenBy(x => x.f, StringComparer.Ordinal).ToList(); // by name, everywhere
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
    public Button Look(string url, string name, double height = 270, string film = null) { var pic = Pics.Show(url, 800, height, name); if (film != null) Film.Play(pic, film + "&h=540"); var b = B(pic, () => Whole(url, name, film), "card", "Show the whole picture"); AutomationProperties.SetName(b, name); return b; }
    public static string Stage(Job j) => j.held ? "Waiting for the first picture, to copy its clothes" : j.status == "waiting" ? "Waiting its turn" : j.kind == "anim" ? $"{j.stage}, {Math.Floor(Part(j))}% of all" : j.stage + (j.part > 0 && j.part < 1 ? $" {Math.Round(j.part.Value * 100)}%" : "");
    static double Part(Job j)
    {
        double p = j.part ?? 0; if (j.status == "waiting") return 0; if (j.kind == "anim") return j.step != null && j.step.Length > 1 ? Math.Min(99, 100 * (j.step[0] + p * j.step[1])) : 1;
        if (j.step != null && j.step.Length > 1) return 50 + 40 * (j.step[0] + p) / j.step[1];
        switch (j.stage) { case "Loading the model": return 4; case "Face first": return 4 + 4 * p; case "Drawing": return 8 + 32 * p; case "Enlarging": return 45; case "Cutting out": return 92; case "Saving": return 98; default: return 6; }
    }
    public FrameworkElement Progress(Job job)
    {
        var text = T(Stage(job)); var fill = new Border { Background = Brush("lemon"), CornerRadius = new CornerRadius(4), HorizontalAlignment = HorizontalAlignment.Left, Height = 8 }; var track = new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(4), Height = 8, Child = fill };
        var pic = new Image { Height = 270 }; var mat = new Border { Background = Brush("mat"), CornerRadius = new CornerRadius(8), Padding = new Thickness(7), Child = pic }; AutomationProperties.SetName(pic, "Live preview"); int shown = 0; bool loading = false;
        var retry = job.kind == "edit" ? null : B("Retry", async () =>
        {
            if (job.kind == "anim" && !Dialog.Sure($"Start the animation of {job.title} again? What is done so far is lost.", "Start again")) return;
            try { await Api.Do($"/api/jobs/{job.id}/restart"); } finally { await Poll(); }
        }); if (retry != null) retry.IsEnabled = job.retry;
        var all = Col(6, mat, text, track, Bar(retry, B("Stop", async () => { if (!Dialog.Sure($"Stop making {job.title}? What is done so far is lost.", "Stop")) return; await Api.Do($"/api/jobs/{job.id}/cancel"); await Poll(); })));
        Follow(all, async () =>
        {
            var j = Jobs.Concat(Fix).FirstOrDefault(x => x.id == job.id); if (j == null || !j.Live) return;
            if (retry != null) retry.IsEnabled = j.retry; if (j.frame < shown) { shown = 0; pic.Source = null; }  // it was started again
            text.Text = Stage(j); fill.Width = track.ActualWidth * Part(j) / 100;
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
    bool aWrite = true; string aName = "auto", aRate = "drawn", aSeconds = "3", aHow = "words", aVideo = "", aGroup, aMove, aStart = "0"; bool aLoop, aLarge, aOpen;
    public async Task AnimateThem(List<string> files)
    {
        var items = files.Select(Item).Where(x => x != null).ToList(); if (items.Count == 0) return; if (items.Count > 20) throw new Problem("Choose at most 20 pictures to animate in one go.");
        await LoadFiles(); bool has(string part) => this.files.parts.First(p => p.id == part).here; string need() => aHow == "video" ? "motion" : "video"; if (!has("video") && has("motion")) aHow = "video"; Func<Task> then = null;
        var all = await Api.Get<AnimList>("/api/animations"); var rates = items.Select(x => x.rating ?? "").Distinct().ToList(); List<AnimRow> fits() => all.items.Where(x => x.ratings.Count == 0 || rates.All(r => x.ratings.Contains(r.ToLowerInvariant()))).ToList();
        if (aName != "auto" && fits().All(x => x.name != aName)) aName = "auto"; bool one = items.Count == 1, other = false; const string each = "Every picture gets its own movement, written from the picture itself.";
        async Task<string> written(string how, string words) => (await Api.Post<AnimRow>("/api/animations/write", new { items[0].f, text = words, auto = how, loop = aLoop, seconds = aSeconds })).prompt;
        string text = aName == "auto" ? one ? await written("own", "") : each : fits().First(x => x.name == aName).prompt, seed = "", wrote = null, basis = text; int turn = 0; var adds = rates.Where(r => r != "").ToDictionary(r => r, r => all.adds.TryGetValue(r, out var t) ? t : "");
        var moves = new MoveList { items = new List<MoveRow>(), fits = "Standing" }; if (has("motion")) moves = await Api.Get<MoveList>("/api/moves?f=" + Api.Enc(items[0].f)); aGroup = moves.fits; if (moves.items.FirstOrDefault(m => m.id == aMove) is MoveRow last && (last.group == moves.fits || last.mine || last.group == "Moving" && moves.fits == "Standing")) aGroup = last.group; if (!File.Exists(aVideo)) aVideo = "";
        new Dialog(items.Count == 1 ? "Animate " + items[0].name : $"Animate {items.Count} pictures", d =>
        {
            // copying a video
            const string file = "From a video file"; bool own() => aGroup == file; var shelf = new ContentControl { Focusable = false }; var shots = new WrapPanel { MinHeight = 84 }; var told = Soft(" "); int looks = 0;
            async Task peek()
            {
                int me = ++looks; shots.Children.Clear(); if (aVideo == "") { told.Text = "No video chosen yet."; return; }
                if (!double.TryParse(aStart.Replace(',', '.'), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double from)) from = 0; if (!double.TryParse(aSeconds.Replace(',', '.'), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double sec)) sec = 3;
                told.Text = "Looking at the video...";
                try { var r = await Api.Post<VideoLook>("/api/animate/video", new { video = aVideo, start = from, seconds = sec }); if (me != looks) return; foreach (var p in r.pics) shots.Children.Add(new Border { CornerRadius = new CornerRadius(6), Margin = new Thickness(0, 0, 6, 0), Child = new Image { Source = Pics.Decode(Convert.FromBase64String(p), 0), Height = 80, MaxWidth = 116 } }); told.Text = $"{Path.GetFileName(aVideo)}, {r.seconds:0.#} seconds long"; }
                catch (Problem e) { if (me == looks) told.Text = e.Message; }
            }
            void tiles()
            {
                var rows = moves.items.Where(m => m.group == aGroup).ToList(); if (aMove == null || rows.All(m => m.id != aMove)) aMove = rows.FirstOrDefault()?.id;
                var wall = new WrapPanel();
                foreach (var m in rows)
                {
                    var im = new Image { Height = 84, Stretch = Stretch.Uniform }; Film.Play(im, "move=" + Api.Enc(m.id) + "&h=110"); var name = T(m.name, "text", 12); name.TextTrimming = TextTrimming.CharacterEllipsis; name.TextWrapping = TextWrapping.NoWrap; name.HorizontalAlignment = HorizontalAlignment.Center;
                    var b = new Button { Style = (Style)Application.Current.Resources["card"], Width = 144, Margin = new Thickness(0, 0, 7, 7), Padding = new Thickness(4), ToolTip = m.name, Content = Col(4, im, name), BorderThickness = new Thickness(2), BorderBrush = Brush(m.id == aMove ? "lemon" : "line") }; AutomationProperties.SetName(b, m.name); b.Click += (s, e) => { aMove = m.id; foreach (Button x in wall.Children.OfType<Button>()) x.BorderBrush = Brush(x == b ? "lemon" : "line"); };
                    if (m.mine) { var menu = new ContextMenu(); var gone = new MenuItem { Header = "Remove from the collection" }; gone.Click += (s, e) => Run(() => remove(m)); menu.Items.Add(gone); b.ContextMenu = menu; b.ToolTip = m.name + ". Right-click to remove it"; }
                    wall.Children.Add(b);
                }
                shelf.Content = rows.Count == 0 ? (object)Soft("Nothing here yet. Choose From a video file, pick a part, and press Keep in the collection.") : new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = wall };
            }
            async Task remove(MoveRow m) { if (!Dialog.Sure($"Remove \"{m.name}\" from the collection? The clip is deleted. Animations you made with it stay.", "Remove")) return; await Api.Do("/api/moves/remove", new { video = m.id }); moves = await Api.Get<MoveList>("/api/moves"); if (moves.items.All(x => x.group != aGroup)) aGroup = moves.items[0].group; show(); }
            async Task keep() { if (aVideo == "") throw new Problem("Choose a video first."); var n = Dialog.Ask("Keep in the collection", "Name", "For example: My dance"); if (string.IsNullOrWhiteSpace(n)) return; aMove = (await Api.Post<Named>("/api/moves", new { video = aVideo, start = Read(aStart, "Start at second", 0, 36000), seconds = Read(aSeconds, "Seconds", 1, 5), name = n })).name; moves = await Api.Get<MoveList>("/api/moves"); aGroup = "Your own"; show(); }
            FrameworkElement copy()
            {
                var groups = moves.items.Select(m => m.group).Distinct().Select(g => (g, g == moves.fits ? g + ", like this picture" : g)).Concat(new[] { (file, file) }); if (own()) Run(peek); else tiles();
                var top = Field("Movement", Pick(groups, aGroup, v => { aGroup = v; show(); }), "The character copies what the person or mannequin does, and keeps their own looks and clothes. It works best when the movement begins in a pose like the one in the picture");
                var time = Field("Seconds (1 to 5)", Box(aSeconds, v => { aSeconds = v; if (own()) Run(peek); }), "Longer takes more time to make");
                // the legs keep much of the pose of the picture, so a lying movement needs somebody who lies down
                Button first = B(one ? "Draw this pose first" : "Draw this pose for all first", async () =>
                {
                    if (own() && aVideo == "" || !own() && aMove == null) throw new Problem("Choose a movement first."); int sent = 0;
                    foreach (var x in items) { await Api.Post<Started>("/api/moves/pose", new { x.f, video = own() ? aVideo : aMove, start = own() ? Read(aStart, "Start at second", 0, 36000) : 0 }); sent++; }
                    d.Close(); picked.Clear(); await Poll(); Render(); Toast("Drawing the starting pose. When the picture is finished, press Animate on it: this movement is still chosen.", "Show", () => { Go("create"); return Task.CompletedTask; });
                }, "", "Makes a new picture of the character, with the same face and clothes, in the pose in which this movement begins. Your picture stays as it is");
                first.IsEnabled = Ready; var why = Soft(own() ? "If the video begins in another pose than the picture, draw that pose first." : aGroup == "Your own" ? "If it begins in another pose than the picture, draw that pose first." : one && (aGroup == moves.fits || aGroup == "Moving" && moves.fits == "Standing") ? "This suits the picture: press Animate." : "The picture has another pose. Draw the starting pose first, then animate that picture."); why.VerticalAlignment = VerticalAlignment.Center; DockPanel.SetDock(first, Dock.Right); first.Margin = new Thickness(12, 0, 0, 0);
                var fit = new DockPanel { Height = 38, Children = { first, why } };
                return Col(12, top, new Grid { Height = 258, Children = { own() ? fromFile() : Loose(shelf) } }, fit, own() ? Row(Field("Start at second", Box(aStart, v => { aStart = v; Run(peek); }), "Where in the video the movement begins"), time) : Row(time, Timing()), own() ? Row(Timing(), Field("Seed (empty: random)", Box(seed, v => seed = v))) : Row(Field("Seed (empty: random)", Box(seed, v => seed = v)), new Grid()));
            }
            FrameworkElement fromFile() { return Col(12, Soft("The character does what the person in the video does, and keeps their own looks and clothes. Best is one person, in view from head to toe, with a camera that stands still."), Bar(B(T("Choose a video", "dark", 14, true), () => { var o = new Microsoft.Win32.OpenFileDialog { Filter = "Videos|*.mp4;*.mov;*.m4v;*.webm;*.mkv;*.avi;*.gif", Title = "Choose a video" }; if (o.ShowDialog(d) != true) return; aVideo = o.FileName; aStart = "0"; show(); }, "main", "Use your own video, or one you may use. It stays on this computer"), B("Keep in the collection", keep, "", "Saves the chosen part under Your own, so you can use it again")), Loose(told), Loose(shots)); }
            FrameworkElement Timing() => Field("Timing", Pick(new[] { ("drawn", "Hand-drawn anime"), ("few", "Limited anime, older series"), ("12", "Even, 12 a second"), ("8", "Even, 8 a second") }, aRate, v => aRate = v), "Hand-drawn: a drawing stays longer where little happens and they follow quickly in fast movement, as animators do it. Limited uses fewer drawings. Even looks smoother");
            var body = new ContentControl { Focusable = false }; FrameworkElement byWords = null; void show() { var p = this.files.parts.First(x => x.id == need()); body.Content = null; body.Content = !p.here ? Col(12, T(aHow == "video" ? "This needs Wan Animate 2, which is optional." : "This needs AniSora V3.2, which is optional."), Soft($"{GB(Left(new[] { p }))} has to be downloaded, once. You see every file and where it comes from before anything starts. You can keep using the app meanwhile."), Bar(B(T("Download it...", "dark", 14, true), () => { then = () => Fetch(p.id); d.Close(); }, "main", "Opens the setup and shows the files first"), B("Cancel", () => d.Close()))) : aHow == "video" ? Col(14, copy(), foot()) : Col(14, Loose(byWords), foot()); }
            var what = Area(text, 5, v => text = v, "For example: She waves and smiles."); var saw = Soft(" "); saw.MinHeight = 34; var slot = new ContentControl { Focusable = false }; Expander more = null; what.IsEnabled = one || aName != "auto"; what.VerticalAlignment = VerticalAlignment.Top;
            // the words of the person, completed with who is in the picture and what moves along
            async Task write()
            {
                int me = ++turn; wrote = null; if (!aWrite) { saw.Text = " "; return; }
                if (!one) { saw.Text = "The looks of each character are added when its animation starts."; return; }
                var r = await written("", text); if (me != turn) return;
                what.Text = r; wrote = text; saw.Text = "Added at the end: the line for the rating, anime style and a fixed camera.";
            }
            async Task auto() { int me = ++turn; wrote = null; var r = one ? await written(other ? "other" : "own", "") : each; if (me != turn) return; what.Text = basis = r; what.IsEnabled = one; saw.Text = one ? "Written from the picture's own prompt. You can change every word." : " "; }
            Button improve = B("Improve", () => { aWrite = true; return write(); }, "", "Completes your text the way AniSora likes it: who is in the picture, what they wear and how hair and clothes move along"); improve.IsEnabled = one;
            Button dice = B("Another", () => { other = true; if (aName != "auto") { aName = "auto"; lists(); } return auto(); }, "", "Another movement that suits the picture. For other ratings than sfw, the expression and pose of somebody else from the prompts of this theme and rating");
            void lists() => slot.Content = Field("Animation", Pick(new[] { ("auto", one ? "Suggested for " + (rates[0] == "" ? "this picture" : rates[0]) : "Suggested for the rating of each picture") }.Concat(fits().Select(x => (x.name, x.name))).Concat(new[] { ("", "Write my own") }), aName, v => { aName = v; if (v == "auto") { other = false; Run(auto); return; } what.IsEnabled = true; what.Text = fits().FirstOrDefault(x => x.name == v)?.prompt ?? ""; if (v != "") Run(write); else { turn++; wrote = null; saw.Text = " "; } }), "Suggested: written from the picture: looks, clothes, what the character holds, pose and prompt. Below it are ready-made movements. Change the words, or write your own");
            more = new Expander { Header = "Advanced: rating, timing, length, size, seed", IsExpanded = aOpen, Content = Col(10,
                Bar(B("Save as preset", async () => { var made = AskPreset(rates); if (made == null) return; aName = (await Api.Post<Named>("/api/animations", new { made.Value.name, text, made.Value.ratings })).name; all = await Api.Get<AnimList>("/api/animations"); lists(); }, "plain", "Adds this text to the list, for every rating or only the ones you tick")),
                adds.Keys.ToList().Select(r => Field($"Added for {r}", Area(adds[r], 2, v => adds[r] = v), "The rating is part of the prompt. This text goes into every animation of a picture with this rating, and your changes are kept. The clothes come from the prompt of the picture")),
                Row(Field("Seconds (1 to 5)", Box(aSeconds, v => aSeconds = v), "Longer takes more time to make"), Timing()),
                Tick("Loop: end where it started", aLoop, v => aLoop = v, "The last drawing leads back to the first, so it plays without a jump"), Tick("Larger drawings", aLarge, v => aLarge = v, "Sharper faces and hands, but about twice as slow"), Field("Seed (empty: random)", Box(seed, v => seed = v))) };
            more.Expanded += (s, e) => aOpen = true; more.Collapsed += (s, e) => aOpen = false; lists(); if (aName != "" && aName != "auto") d.Loaded += (s, e) => Run(write);
            byWords = Col(14, slot, Field("What happens", what, "Plain sentences work best. Say what moves: She turns her head and smiles."), saw, Bar(dice, improve), Tick("Complete my text with the character's looks", aWrite, v => { aWrite = v; if (aName != "" && aName != "auto") Run(() => { what.Text = fits().FirstOrDefault(x => x.name == aName)?.prompt ?? text; return write(); }); }, "Adds who is in the picture, what they wear and what moves along. AniSora works better with such long prompts. Switch it off to use your text as it is"), more);
            FrameworkElement foot() => Col(14, Soft((aHow == "video" ? "Each one takes about two to five minutes." : "Each one takes about two minutes.") + " Check it in Create, then save it. It plays in the library, and the picture itself stays as it is."), Bar(Fit(B(Ready ? "Animate" : "Engine is starting", async () =>
            {
                if (seed.Trim() != "" && !seed.Trim().All(char.IsDigit)) throw new Problem("The seed is a whole number, or empty for a random one.");
                if (aHow == "video" && own() && aVideo == "") throw new Problem("Choose a video first.");
                var r = await Api.Post<Started>("/api/animate", new { video = aHow != "video" ? "" : own() ? aVideo : aMove ?? throw new Problem("Choose a movement first."), start = aHow == "video" && own() ? Read(aStart, "Start at second", 0, 36000) : 0, files = items.Select(x => x.f).ToList(), text, auto = aName == "auto" && (!one || wrote == null && !other && text == basis) ? other ? "other" : "own" : "", improve = aWrite && wrote == null, adds, seconds = Read(aSeconds, "Seconds", 1, 5), rate = aRate, loop = aLoop, large = aLarge, seed = seed.Trim() });
                d.Close(); picked.Clear(); await Poll(); Render(); Toast($"{Many(r.jobs.Count, "animation")} on the way.", "Show", () => { Go("create"); return Task.CompletedTask; });
            }, "main", null, Ready), "Engine is starting"), B("Cancel", () => d.Close())));
            show(); ContentControl tabs = new ContentControl { Focusable = false }; void choose() => tabs.Content = Tabs(aHow, v => { aHow = v; choose(); show(); }, ("words", "Describe the movement", "Choose a movement, or write what happens"), ("video", "Copy a video", "The character does what a person in a video does")); choose();
            return Col(14, tabs, body);
        }, 520).ShowDialog();
        if (then != null) await then();
    }
    /// Takes a control out of the page it is on, so it can be put on another one
    static T Loose<T>(T e) where T : FrameworkElement { if (e.Parent is Panel p) p.Children.Remove(e); else if (e.Parent is ContentControl c) c.Content = null; else if (e.Parent is Decorator d) d.Child = null; return e; }
    class MoveRow { public string id, name, group; public bool mine; } class MoveList { public List<MoveRow> items; public string fits; }
    class VideoLook { public double seconds; public List<string> pics; }
    /// The name of a new animation, and the ratings it is for
    (string name, List<string> ratings)? AskPreset(List<string> now)
    {
        string name = ""; var on = new HashSet<string>(Ratings); (string, List<string>)? got = null;
        new Dialog("Save as preset", d => { var ok = B("Save", () => { if (name.Trim() == "") throw new Problem("Give it a name first."); if (on.Count == 0) throw new Problem("Tick at least one rating."); got = (name.Trim(), Ratings.Where(on.Contains).ToList()); d.Close(); }, "main", "Adds it to the list of animations"); ok.IsDefault = true;
            return Col(14, Field("Name", Box("", v => name = v, "For example: Bow", 60)), Col(6, Soft("Offer it for pictures with these ratings"), Col(4, Ratings.Select(r => Tick(r, true, v => { if (v) on.Add(r); else on.Remove(r); })))), Bar(ok, B("Cancel", () => d.Close()))); }, 440).ShowDialog();
        return got;
    }
    /// An animation that is being made, or waits to be saved
    FrameworkElement AnimCard(Job j) => j.Live ? Progress(j) : j.Done ? Col(Look(Still(j), j.title + " (animation)", 270, FilmOf(j)), Soft(j.prompt), Soft(Item(j.old)?.anim > 0 ? "Saving it replaces the animation this picture has." : j.old.StartsWith("job:") ? "The picture is not saved yet. Saving the animation saves both to the library." : "Save it to play it in the library."), Bar(B("Save animation", async () => { if (Item(j.old)?.anim > 0 && !Dialog.Sure($"Replace the animation that this picture of {j.title} has? The old one moves to the folder data\\removed.", "Replace")) return; await Act(j.id, "keep", new { }); await LoadLib(); await Refresh(); Toast($"Saved. {j.title} now moves in the library."); }, "main"),
            B("Animate again", async () => { await Act(j.id, "again", new { }); await Refresh(); }, "", "Makes another one with the same text"), B("Discard", async () => { if (!SureDrop(j)) return; await Act(j.id, "discard"); await Refresh(); })))
        : Col(T(j.error ?? "", "bad"), Bar(B("Try again", async () => { await Act(j.id, "again", new { }); await Refresh(); }), B("Discard", async () => { await Act(j.id, "discard"); await Refresh(); })));

    /// Pictures of one or more characters go to a folder or a zip file, with a headshot and a text about each character
    public void ExportCharacters(List<string> files)
    {
        var items = files.Select(Item).Where(x => x != null).ToList(); if (items.Count == 0) return; var names = items.Select(x => x.name).Distinct().ToList(); var groups = AllRatings.Concat(new[] { "" }).Where(r => items.Any(x => x.rating == r)).ToList();
        var on = new HashSet<string>(groups.Contains("sfw") ? new[] { "sfw" } : groups.ToArray()); bool prompts = true, zip = false; var sum = Soft(""); void count() => sum.Text = Many(items.Count(x => on.Contains(x.rating)), "picture"); count();
        new Dialog(names.Count == 1 ? "Export " + names[0] : $"Export {names.Count} characters", d => Col(14, Col(6, Soft("Ratings to export"), Col(4, groups.Select(r => Tick($"{(r == "" ? "no rating" : r)} ({items.Count(x => x.rating == r)})", on.Contains(r), v => { if (v) on.Add(r); else on.Remove(r); count(); })))),
            Tick("Include prompts, seeds and model", true, v => prompts = v, "Switch this off if you share the files and want to keep your prompts to yourself"), Tick("As one zip file", false, v => zip = v),
            Soft("You get pictures with a transparent background, sorted by rating and theme, plus a headshot and a text file for each character."), sum,
            Bar(B("Export", async () => { Toast("Exporting"); var r = await Api.Post<Given>("/api/export-characters", new { files, ratings = on.ToList(), prompts, zip }); d.Close(); Toast($"{Many(r.pictures, "picture")} exported.", "Open folder", () => Api.Do("/api/open-export", new { r.folder })); }, "main"), B("Cancel", () => d.Close())))).ShowDialog();
    }
    /// Pictures in the library get another rating: they move to that folder
    async Task Rate(List<string> files, string rating, bool undo = false)
    {
        var was = files.Select(f => (f, r: Item(f)?.rating)).ToList(); var r = await Api.Post<Rated>("/api/rating", new { files, rating });
        foreach (var m in r.moved) { prompts.Remove(m.f); forms.Remove(m.f); if (open == m.f) open = m.now; } picked.Clear();
        await Task.WhenAll(LoadLib(), LoadSheets()); await Poll(); Render(); if (undo) return;
        var back = r.moved.Select(m => (m.now, was.First(x => x.f == m.f).r)).Where(x => Ratings.Contains(x.r)).GroupBy(x => x.r).ToList();
        Toast((r.moved.Count == 1 ? $"Now {rating}." : $"{r.moved.Count} pictures are now {rating}.") + (r.left.Count > 0 ? $" {r.left.Count} on a sheet stayed as they were." : ""), back.Count == 0 ? null : "Undo", async () => { foreach (var g in back) await Rate(g.Select(x => x.now).ToList(), g.Key, true); });
    }
    /// How closely new pictures follow the face that is already in the library. One setting for the whole app
    public string Shape = "";
    /// Which way up the page is
    FrameworkElement ShapeField() => Line("Shape", Pick(new[] { ("", "Automatic: follows the pose"), ("portrait", "Portrait (upright)"), ("landscape", "Landscape (wide)") }, Shape, v => Shape = v, "Shape of the picture"), "Which way up the picture is. Landscape suits lying, sitting and wide poses. A standing character has to fit the height, so they are drawn smaller. If you set a pose, it is placed on this shape.");
    // the background of new pictures: "" none, "auto" one that fits the theme, the name of a background from the list, or "own"
    public List<Scene> Scenes = new List<Scene>(); public string Back = "", BackText = "";
    /// What the server gets
    public string SceneText() { if (Back != "own") return Back == "" || Back == "auto" ? Back : Scenes.FirstOrDefault(x => x.name == Back)?.prompt ?? BackText; if (BackText.Trim() == "") throw new Problem("Describe the background first, or choose another one."); return BackText.Trim(); }
    /// The background a picture was made with, back in the form
    /// The backgrounds that belong to all of these themes
    public static List<Scene> ScenesOf(List<Scene> all, IEnumerable<string> themes) { var want = themes.ToList(); return all.Where(x => want.All(t => x.themes.Contains(t))).ToList(); }
    public void UseScene(string text, string theme) { text = text ?? ""; var known = ScenesOf(Scenes, new[] { theme }).FirstOrDefault(x => x.prompt == text); Back = text == "" ? "" : known?.name ?? "own"; if (text != "" && known == null) BackText = text; }
    /// Background and cropping belong together: a picture with a background always shows the whole character
    FrameworkElement BackField(params string[] themes)
    {
        var fit = ScenesOf(Scenes, themes); if (Back != "" && Back != "auto" && Back != "own" && !fit.Any(x => x.name == Back)) Back = "auto"; // another theme was chosen since
        var crop = Tick("Allow cropping", false, v => { if (Back != "") return; Crop = v; Run(() => Api.Do("/api/option", new { key = "crop", value = v })); }, "On: a character that runs off the picture is kept, with a straight edge where it was cut off. Off: the prompt asks for the whole body, and a character that is still cut off is completed, or drawn again if too much is missing");
        var why = Soft("Off with a background: the prompt asks for the whole character."); var own = Field("Background in words", Area(BackText, 2, v => BackText = v, "For example: city, night, neon lights, rain"), "Short words separated by commas. {rain|snow} picks one at random");
        void show() { bool was = Crop; crop.IsEnabled = Back == ""; crop.IsChecked = Back == "" && was; Crop = was; why.Visibility = Back == "" ? Visibility.Collapsed : Visibility.Visible; own.Visibility = Back == "own" ? Visibility.Visible : Visibility.Collapsed; }
        var pick = Pick(new[] { ("", "None: cut out, transparent"), ("auto", "Fits the theme") }.Concat(fit.Select(x => (x.name, x.name))).Concat(new[] { ("own", "Write my own") }), Back, v => { Back = v; show(); }, "Background");
        show(); return Col(10, Line("Background", pick, "None gives a cut-out character for sheets and stickers. The list has the backgrounds that belong to the theme. With a background the character is drawn in a complete scene, and the picture is saved whole."), own, crop, why);
    }
    public string FaceLevel = "normal"; public bool SameClothes = true;
    FrameworkElement ClothesField(MixInfo c, bool redraw)
    {
        var pick = Pick(new[] { ("same", "Keep the same clothes"), ("new", "Different clothes each time") }, SameClothes ? "same" : "new", v => Run(async () => { SameClothes = v == "same"; await Api.Do("/api/option", new { key = "clothes", value = SameClothes }); if (redraw) Render(); }), "Clothes in this theme");
        string img = string.IsNullOrEmpty(c?.clothes_f) ? Jobs.Where(j => j.id == c?.clothes_job).Select(Draft).FirstOrDefault() : Thumb(c.clothes_f); FrameworkElement thumb = null;
        if (img != null && SameClothes) { var b = B(Pics.Show(img, 120, 32, "Guide for the clothes"), () => Whole(string.IsNullOrEmpty(c.clothes_f) ? img : Full(c.clothes_f), "Guide for the clothes"), "card", "The picture whose clothes are used"); b.Padding = new Thickness(2); thumb = b; }
        return Line("Clothes", Beside(pick, thumb), "The first picture of a character in a theme, even a draft, decides the clothes for the next ones in that theme. Poses and expressions still change.");
    }
    FrameworkElement FaceField(string name, string img)
    {
        var pick = Pick(new[] { ("off", "Off: the prompt decides"), ("light", "A little alike"), ("normal", "Alike (recommended)"), ("strong", "As close as possible") }, FaceLevel, v => { FaceLevel = v; Run(() => Api.Do("/api/option", new { key = "face", value = v })); }, "Keep the same face");
        FrameworkElement h = string.IsNullOrEmpty(img) ? null : Head(img, name ?? "", 38); if (h != null) h.HorizontalAlignment = HorizontalAlignment.Center;
        return Line("Face", Beside(pick, h), "New pictures follow the face of this character, so they stay the same person. A character without a picture gets a face first, and all pictures follow that one. Choose a lower setting if a new hairstyle in the prompt does not show up.");
    }
    /// The list of ratings
    public ComboBox RatingPick(string value, Action<string> changed)
    {
        return Pick(Same(Ratings.Contains(value) || string.IsNullOrEmpty(value) ? Ratings : Ratings.Concat(new[] { value })), value, changed);
    }
    /// Makes a theme, or changes the prompt of one
    void ThemeDialog(string theme, Action<string> done)
    {
        bool fresh = theme == null; string name = theme ?? "", text = fresh ? themeTemplate : Themes[theme]; TextBox area = Area(text, 5, v => text = v, "For example: cherry blossoms, petals, pink kimono, obi");
        // what is written already is not thrown away without asking
        void use(string t) { if (text.Trim() != "" && text != themeTemplate && text != themeStandard && !Themes.Values.Contains(text) && !Dialog.Sure("Replace the theme prompt you wrote?", "Replace")) return; area.Text = t; area.Focus(); }
        var others = Themes.Where(x => x.Value != "" && x.Key != theme).OrderBy(x => x.Key, StringComparer.Ordinal).ToList(); ComboBox like = null; like = others.Count == 0 ? null : Pick(new[] { ("", "Copy from a theme...") }.Concat(Same(others.Select(x => x.Key))), "", v => { if (v == "") return; like.SelectedIndex = 0; use(Themes[v]); }, "Copy from a theme");
        new Dialog(fresh ? "New theme" : "Theme " + theme, d => Col(14, fresh ? Field("Name", Box("", v => name = v, "For example: cherry blossom", 40)) : null,
            Field("Theme prompt", area), Soft("Words that fit the theme, separated by commas. Replace the parts in [ ] with your own, and leave the ones you do not need: they are skipped."),
            Bar(B("Load my template", () => use(themeTemplate), "plain"), B("Load standard template", () => use(themeStandard), "plain"), B("Save as my template", async () => { themeTemplate = (await Api.Post<Named>("/api/template", new { text, theme = true })).template; Toast("Saved. New themes start with this template from now on."); }, "plain", "New themes start with this text from now on"), like),
            Soft("These words are added to every new picture in this theme. Pictures you already have do not change."),
            Bar(B(fresh ? "Create theme" : "Save", async () => { var r = await Api.Post<Named>("/api/themes", new { name, prompt = text, @new = fresh }); foreach (var k in forms.Keys.Where(k => k.StartsWith($"make:{r.name}:")).ToList()) forms.Remove(k); await LoadThemes(); d.Close(); done(r.name); Toast(fresh ? $"The theme {r.name} is ready." : "Saved. New pictures in this theme use it."); }, "main"), B("Cancel", () => d.Close())))).ShowDialog();
    }

    /// Asks before a template replaces words the person wrote
    bool MayReplace(string t) => string.IsNullOrWhiteSpace(t) || t == template || t == standard || Dialog.Sure("Replace the prompt you wrote with the template?", "Replace");
    /// A draft waiting for a decision: finish it, or draw it again
    FrameworkElement Review1(Job j) => Col(Look(Draft(j), j.title + " (draft)"), Soft("Quick draft. Finish adds detail, enlarges it and removes the background."), string.IsNullOrEmpty(j.error) ? null : Note(j.error, "bad"), string.IsNullOrEmpty(j.warn) ? null : Note(j.warn),
        !j.own_face ? null : Bar(Look($"/img/face/{j.id}?v={j.seed}", j.title + " (face)", 64), B("New face", async () => { await Act(j.id, "again", new { face = true }); ticks.Remove(j.id); await Refresh(); }, "", "Draws another face, and then every draft of this character again. Regenerate keeps this face")),
        new Expander { Header = "Change the prompt", IsExpanded = redo.ContainsKey(j.id), Content = Area(redo.TryGetValue(j.id, out var t) ? t : j.prompt, 5, v => redo[j.id] = v) },
        Bar(B("Finish", async () => { await Act(j.id, "finish"); ticks.Remove(j.id); await Refresh(); }, "main"), B("Regenerate", async () => { await Redraw(j); await Refresh(); }, "", "Draws another draft with the same prompt and the same face"), EditJob(j), PoseButton(Draft(j), j.title), B("Discard", async () => { if (!SureDrop(j)) return; await Act(j.id, "discard"); await Refresh(); })));

    /// The prompt form. old = an existing sticker; otherwise label() and theme of a new one
    FrameworkElement PromptForm(string key, PromptInfo p, string button, string old, string sheet, string theme, string rating, Func<string> label, bool fresh, string faceName = null, string faceImg = null, MixInfo worn = null, object[] extra = null)
    {
        if (!forms.TryGetValue(key, out var v)) forms[key] = v = new Form { prompt = p.prompt ?? "", common = p.common ?? "", negative = p.negative ?? "", rating = rating ?? "", pose = p.pose, first = p.prompt ?? "" };
        if (old == null && v.prompt == v.first && v.first != (p.prompt ?? "")) v.prompt = v.first = p.prompt ?? "";  // nothing was typed yet, and the clothes are known now
        bool isOld = old != null; TextBox seed = Box(v.seed, x => v.seed = x);
        var amount = Field("How much to change: 0.3 a little, 0.5 clearly, 0.7 a lot", Box(v.amount, x => v.amount = x)); amount.Visibility = v.mode == "redraw" ? Visibility.Visible : Visibility.Collapsed;
        var stand = PoseField(() => v.pose, x => v.pose = x, old); stand.Visibility = v.mode == "redraw" ? Visibility.Collapsed : Visibility.Visible;
        var shape = ShapeField(); shape.Visibility = stand.Visibility; var back = BackField(string.IsNullOrEmpty(theme) ? new string[0] : new[] { theme }); back.Visibility = stand.Visibility;
        var many = Box(v.count, x => v.count = x); many.Width = 60; many.HorizontalAlignment = HorizontalAlignment.Left; AutomationProperties.SetName(many, "How many pictures");
        var begin = !isOld ? null : Line("Start from", Pick(new[] { ("new", "Scratch: a new picture"), ("redraw", "This picture, with changes") }, v.mode, x => { v.mode = x; amount.Visibility = x == "redraw" ? Visibility.Visible : Visibility.Collapsed; back.Visibility = shape.Visibility = stand.Visibility = x == "redraw" ? Visibility.Collapsed : Visibility.Visible; }, "Start from"));
        var more = new Expander { Header = isOld ? "More options" : "Advanced: seed, shared prompt, negative prompt", IsExpanded = v.open, Content = Col(isOld ? FaceField(faceName ?? "", faceImg) : null, isOld ? begin : null, isOld ? amount : null, isOld ? back : null, isOld ? shape : null, isOld ? stand : null, Field("Seed (empty: random)", seed, "The number behind the randomness. The same seed and prompt give the same picture. Leave it empty for something new."), p.seed != null ? Bar(B($"Use this picture's seed ({p.seed})", () => seed.Text = p.seed.ToString(), "plain")) : null, Field("Shared prompt", Area(v.common, 4, x => v.common = x), "Added to every picture with this rating: the drawing style and the background. {prompt} marks where the prompt above goes."), Field("Negative prompt", Area(v.negative, 5, x => v.negative = x), "What should not be in the picture."), extra) };
        more.Expanded += (s, e) => v.open = true; more.Collapsed += (s, e) => v.open = false;
        return Col(10, p.source == "none" ? Note("This picture has no saved prompt. Write one to make a new version.") : null, isOld ? null : H3(fresh ? "3. Describe the character" : "3. Check the prompt"), Field("Prompt", Area(v.prompt, 5, x => v.prompt = x), "Short words separated by commas: hair, eyes, clothes, expression, pose. Suggestions appear while you type."),
            fresh ? Bar(B("Save as my template", async () => { var t = (await Api.Post<Named>("/api/template", new { text = v.prompt, man = mMan })).template; if (mMan) templateMan = t; else template = t; Toast("Saved as your template."); }, "plain", "New characters start with this prompt from now on"), B("Load my template", () => { if (MayReplace(v.prompt)) { v.prompt = mMan ? templateMan : template; Render(); } }, "plain"), B("Load standard template", () => { if (MayReplace(v.prompt)) { v.prompt = mMan ? standardMan : standard; Render(); } }, "plain")) : null,
            isOld ? null : H3("4. Options"), Line("Pictures", many, "How many to make in one go. Each one is different."), isOld ? null : FaceField(faceName ?? "", faceImg), isOld ? null : ClothesField(worn, true),
            isOld ? null : back, isOld ? null : shape, isOld ? null : stand, isOld ? null : more,
            Bar(Fit(B(Ready ? button : "Engine is starting", async () =>
            {
                string s = v.seed.Trim(); if (s != "" && !s.All(char.IsDigit)) throw new Problem("The seed is a whole number, or empty for a random one.");
                var made = await Api.Post<Started>("/api/generate", new { old = old ?? "", sheet, theme, label = label?.Invoke(), man = fresh && mMan, rating, v.prompt, v.common, v.negative, seed = s, v.mode, v.pose, shape = Shape, scene = SceneText(), crop = Crop, face = FaceLevel, clothes = SameClothes, amount = Read(v.amount, "How much to change", .1, 1), count = (int)Read(v.count, "How many", 1, 20) });
                if (!isOld && ForSheet() != null) foreach (var id in made.jobs) placed[id] = mPlace.Value;
                await Poll(); if (isOld) Render();
            }, "main", null, Ready), button, "Engine is starting"), B("Reset", () => { if (!Dialog.Sure("Put the prompt and options back? What you changed here is lost.", "Reset")) return; forms.Remove(key); Render(); }, "plain", "Puts the prompt and options back")), isOld ? more : null);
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
            Bar(B(sheet != null ? "Use the new one" : "Save as a new version", () => finish(false), "main", sheet != null ? "The old one stays in the library" : "You keep both"), B("Replace the old one", async () => { if (Dialog.Sure($"Replace the old picture of {NameOf(f)}? It moves to the folder data\\removed.", "Replace")) await finish(true); }, "", "The old picture moves to the folder data\\removed"), EditJob(j), PoseButton(Draft(j), j.title), B("Keep only the old one", async () => { if (!Dialog.Sure($"Discard {(jobs.Count > 1 ? $"these {jobs.Count} new versions" : "the new version")}? This can't be undone.", "Discard")) return; foreach (var x in jobs) await Act(x.id, "discard"); await Refresh(); })));
    }

    /// Everything you can do with one sticker: look, compare, remake
    async Task<Func<StackPanel>> StickerPanel(string f, Sheet sheet)
    {
        var p = await PromptOf(f); var it = Item(f);
        return () =>
        {
            var mine = sheet == null ? new List<Job>() : Jobs.Where(j => j.old == f && j.sheet == sheet.id).ToList(); var done = mine.Where(j => j.Done).ToList(); var drafts = mine.Where(j => j.Draft).ToList();
            return Col(10, Col(2, H2(NameOf(f)), Soft(f.Split('/')[0] + (string.IsNullOrEmpty(it?.rating) ? "" : ", " + it.rating))), sheet != null || it == null ? null : Field("Rating of this picture", Pick(Same(Ratings.Contains(it.rating) ? Ratings : Ratings.Concat(new[] { it.rating ?? "" })), it.rating ?? "", v => { if (v != it.rating) Run(() => Rate(new List<string> { f }, v)); }, "Rating of this picture")),
                done.Count > 0 ? (object)Compare(done, f, sheet) : new object[] { Look(Full(f), NameOf(f), 270, FilmOf(it)), Bar(sheet != null || it == null ? null : B("Create new version", () => NewVersion(f), "main", "Opens the Create tab with this character, theme, rating and prompt filled in"), sheet == null || it == null ? null : B(T("Open in Create"), () => NewVersion(f, sheet), "", "Opens the Create tab with everything about this character filled in: theme, rating, outfit, face and pose. What you save there takes this place on the sheet"), B("Edit this picture", () => EditFile(f, sheet?.id), "", "Redraw part of it, crop it, or fix it by hand"), it == null ? null : B("Show file", () => Api.Do("/api/show", new { f }), "", "Opens the folder in Windows with this picture selected"), sheet != null ? null : PoseButton(Full(f), NameOf(f)), it == null || sheet != null ? null : B("Animate", () => AnimateThem(new List<string> { f }), "", "Brings this character to life: a short animation that plays in the library"), !(it?.anim > 0) || sheet != null ? null : B("Remove animation", async () => { if (!Dialog.Sure($"Remove this animation of {it.name}? It moves to the folder data\\removed, and the picture stays.", "Remove animation")) return; var r = await Api.Post<Kept>("/api/animate/remove", new { f }); await LoadLib(); Render(); string film = f.Substring(0, f.LastIndexOf('.')) + ".webp"; Toast("The animation is removed. The picture stays.", "Undo", async () => { await Api.Do("/api/restore", new { r.kept, f = film }); await LoadLib(); Render(); }); }, "", "Takes the animation away. The picture stays"), it == null || sheet != null ? null : B("Make a wallpaper", () => WallFrom(new List<string> { f }), "", "Opens the Wallpaper tab with this character chosen"), it == null || sheet != null ? null : B(it.fav ? "Remove from favourites" : "Add to favourites", () => Love(new List<string> { f }, null, !it.fav), "", "A star for this picture. In the library, choose Favourites to see only those"), it == null || sheet != null ? null : B("Export character", () => ExportCharacters(Lib.Where(x => x.name == it.name).Select(x => x.f).ToList()), "", "Saves all pictures of this character, a headshot and a text file in a folder or zip file")) },
                sheet != null ? null : Jobs.Where(j => j.kind == "anim" && j.old == f).Select(j => Col(6, H3("Animation"), AnimCard(j))),
                mine.Where(j => j.Live).Select(Progress), drafts.Count > 0 ? H3(drafts.Count > 1 ? $"{drafts.Count} drafts to check" : "A draft to check") : null, drafts.Select(Review1),
                mine.Where(j => j.status == "failed").Select(j => Note(Col(T(j.error ?? "", "bad"), Bar(B("OK", async () => { await Act(j.id, "discard"); await Refresh(); }))))),
                sheet == null ? null : H3(done.Count > 0 ? "Try again" : "Make a new version"), sheet == null ? null : PromptForm(f, p, "Generate new version", f, sheet.id, null, it?.rating, null, false, it?.name, it == null ? null : Lib.Any(x => x.name == it.name && x.face) ? Face(it.name) : FaceOf(it), extra: new object[] { it == null ? null : Field("Guide for later pictures", Bar(sheet == null || it == null ? null : B("Use these clothes", async () => { var r = await Api.Post<Switched>("/api/clothes", new { f }); Toast(r.on ? $"New pictures of {it.name} in {it.theme} wear these clothes." : "The first picture is the guide for the clothes again."); }, "", "New pictures of this character in this theme wear these clothes. Press again to stop"), sheet == null || it == null ? null : Fit(B(it.face ? "This is the face" : "Use this face", async () => { var r = await Api.Post<Switched>("/api/face", new { f }); await LoadLib(); Render(); Toast(r.on ? $"New pictures of {it.name} follow this face." : "The newest picture is the face again."); }, it.face ? "main" : "", it.face ? "New pictures follow this face. Press again to stop" : "New pictures of this character follow this face, and it becomes the headshot"), "This is the face"), PoseButton(Full(f), NameOf(f)))) }));
        };
    }
}
public class ThemeRow { public string name, prompt; }
