// Poses: a stick figure that new stickers follow. Read from a picture or a sticker, or put together by hand.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Threading.Tasks;
using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Input; using System.Windows.Media; using System.Windows.Media.Imaging; using System.Windows.Shapes;
using static U;

/// 18 points from 0 to 1 on a page of w x h. A point that is not seen is null.
public class Pose { public double w = 896, h = 1344, strength = .8; public List<double[]> points; }
public class PoseRead { public Pose pose; public double[] place; }
public class PoseRow { public string name; public Pose pose; }

class PoseBoard : Canvas
{
    static readonly int[][] Limbs = { new[] { 1, 2 }, new[] { 1, 5 }, new[] { 2, 3 }, new[] { 3, 4 }, new[] { 5, 6 }, new[] { 6, 7 }, new[] { 1, 8 }, new[] { 8, 9 }, new[] { 9, 10 }, new[] { 1, 11 }, new[] { 11, 12 }, new[] { 12, 13 }, new[] { 1, 0 }, new[] { 0, 14 }, new[] { 14, 16 }, new[] { 0, 15 }, new[] { 15, 17 } };
    static readonly string[] Hues = { "#ff0000", "#ff5500", "#ffaa00", "#ffff00", "#aaff00", "#55ff00", "#00ff00", "#00ff55", "#00ffaa", "#00ffff", "#00aaff", "#0055ff", "#3030ff", "#5500ff", "#aa00ff", "#ff00ff", "#ff00aa", "#ff0055" };
    public static readonly string[] Names = { "Nose", "Neck", "Right shoulder", "Right elbow", "Right hand", "Left shoulder", "Left elbow", "Left hand", "Right hip", "Right knee", "Right foot", "Left hip", "Left knee", "Left foot", "Right eye", "Left eye", "Right ear", "Left ear" };
    /// What moves along when a point is dragged
    static readonly Dictionary<int, int[]> Along = new Dictionary<int, int[]> { [0] = new[] { 14, 15, 16, 17 }, [1] = new[] { 0, 2, 3, 4, 5, 6, 7, 14, 15, 16, 17 }, [2] = new[] { 3, 4 }, [3] = new[] { 4 }, [5] = new[] { 6, 7 }, [6] = new[] { 7 }, [8] = new[] { 9, 10 }, [9] = new[] { 10 }, [11] = new[] { 12, 13 }, [12] = new[] { 13 } };
    static Brush Hue(int i) => (Brush)new BrushConverter().ConvertFromString(Hues[i]);

    public double W = 896, H = 1344, Strength = .8; public Point[] P = new Point[18]; public bool[] On = new bool[18]; public bool Together = true, ShowPicture = true; public BitmapSource Picture; public Rect Place; public readonly List<(Point[] p, bool[] on, double w, double h)> Undo = new List<(Point[], bool[], double, double)>(); public Action Changed;
    readonly bool still; double room = 520; int held = -1; bool all; Point last;
    public PoseBoard(Pose p, double room, bool still = false)
    {
        this.room = room; this.still = still; ClipToBounds = true; Background = new SolidColorBrush(Color.FromRgb(0x10, 0x0e, 0x1d)); Load(p); Undo.Clear(); if (still) { IsHitTestVisible = false; return; }
        Focusable = true; Cursor = Cursors.Hand; AutomationProperties.SetName(this, "Stick figure");
        MouseLeftButtonDown += (s, e) => { Focus(); CaptureMouse(); Grab(e.GetPosition(this)); }; MouseMove += (s, e) => { if (e.LeftButton == MouseButtonState.Pressed) Pull(e.GetPosition(this)); else Hint(e.GetPosition(this)); }; MouseLeftButtonUp += (s, e) => { ReleaseMouseCapture(); held = -1; all = false; };
        MouseRightButtonDown += (s, e) => Switch(Near(e.GetPosition(this))); MouseWheel += (s, e) => { e.Handled = true; Scale(e.Delta > 0 ? 1.05 : 1 / 1.05); };
    }
    double K => Height / H;
    public void Load(Pose p) { Remember(); W = p.w; H = p.h; Strength = p.strength; for (int i = 0; i < 18; i++) { On[i] = p.points[i] != null; P[i] = On[i] ? new Point(p.points[i][0] * W, p.points[i][1] * H) : default; } for (int i = 0; i < 18; i++) if (!On[i]) P[i] = Guess(i); Draw(); }
    /// A hidden point waits close to the one it hangs on
    Point Guess(int i) { int near = Along.Where(x => x.Value.Contains(i)).OrderBy(x => x.Value.Length).Select(x => x.Key).FirstOrDefault(); for (int n = 0; n < 4 && !On[near]; n++) near = near == 1 ? 0 : 1; return new Point(P[near].X + (i % 2 == 0 ? -20 : 20), P[near].Y + (i >= 14 ? -15 : 60)); }
    public Pose Pose() => new Pose { w = W, h = H, strength = Strength, points = Enumerable.Range(0, 18).Select(i => On[i] ? new[] { Math.Round(P[i].X / W, 4), Math.Round(P[i].Y / H, 4) } : null).ToList() };
    void Remember() { if (Undo.Count > 60) Undo.RemoveAt(0); Undo.Add(((Point[])P.Clone(), (bool[])On.Clone(), W, H)); }
    public void Back() { if (Undo.Count == 0) return; var u = Undo[Undo.Count - 1]; Undo.RemoveAt(Undo.Count - 1); (P, On, W, H) = u; Draw(); }
    int Near(Point at) { int best = -1; double d = 15; for (int i = 0; i < 18; i++) { double x = (new Point(P[i].X * K, P[i].Y * K) - at).Length; if (x < d) { d = x; best = i; } } return best; }
    void Hint(Point at) { int i = Near(at); ToolTip = i >= 0 ? Names[i] + (On[i] ? "" : " (hidden)") : null; }
    public void Grab(Point at) { Remember(); held = Near(at); all = held < 0; last = at; }
    public void Pull(Point at)
    {
        if (held < 0 && !all) return; var d = (at - last) / K; last = at; if (all) { for (int i = 0; i < 18; i++) P[i] += d; } else { P[held] += d; On[held] = true; if (Together && Along.TryGetValue(held, out var more)) foreach (int i in more) P[i] += d; } Draw();
    }
    public void Switch(int i) { if (i < 0) return; Remember(); On[i] = !On[i]; Draw(); }
    Rect Box() { var r = Rect.Empty; for (int i = 0; i < 18; i++) if (On[i]) r.Union(P[i]); return r; }
    public void Scale(double by) { Remember(); var b = Box(); var c = new Point(b.X + b.Width / 2, b.Y + b.Height / 2); for (int i = 0; i < 18; i++) P[i] = c + (P[i] - c) * by; Draw(); }
    public void Flip()
    {
        Remember(); for (int i = 0; i < 18; i++) P[i] = new Point(W - P[i].X, P[i].Y);
        foreach (var (a, b) in new[] { (2, 5), (3, 6), (4, 7), (8, 11), (9, 12), (10, 13), (14, 15), (16, 17) }) { (P[a], P[b]) = (P[b], P[a]); (On[a], On[b]) = (On[b], On[a]); }
        Draw();
    }
    /// In the middle of the page, as big as fits, with room for hair, hands and feet
    public void Fit()
    {
        var b = Box(); if (b.IsEmpty) return; Remember(); double head = b.Height * .14, foot = b.Height * .06, k = Math.Min(W / (Math.Max(b.Width, 1) * 1.35), H / ((b.Height + head + foot) * 1.14)), ox = W / 2 - (b.X + b.Width / 2) * k, oy = H / 2 - (b.Y - head + b.Bottom + foot) / 2 * k;
        for (int i = 0; i < 18; i++) P[i] = new Point(P[i].X * k + ox, P[i].Y * k + oy); Draw();
    }
    public void Shape(double w, double h) { (W, H) = (w, h); Fit(); Draw(); }
    public void Draw()
    {
        Height = still ? room : Math.Min(room, 520 * H / W); Width = Height * W / H; Children.Clear(); double thick = Math.Max(1.5, Height / 110);
        if (Picture != null && ShowPicture) { var im = new Image { Source = Picture, Width = Place.Width * Width, Height = Place.Height * Height, Stretch = Stretch.Fill, Opacity = .4 }; SetLeft(im, Place.X * Width); SetTop(im, Place.Y * Height); Children.Add(im); }
        for (int i = 0; i < Limbs.Length; i++) { int a = Limbs[i][0], b = Limbs[i][1]; if (On[a] && On[b]) Children.Add(new Line { X1 = P[a].X * K, Y1 = P[a].Y * K, X2 = P[b].X * K, Y2 = P[b].Y * K, Stroke = Hue(i), StrokeThickness = thick, Opacity = .75, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round }); }
        double r = still ? thick : 6; for (int i = 0; i < 18; i++) { if (still && !On[i]) continue; var c = new Ellipse { Width = r * 2, Height = r * 2, Fill = On[i] ? Hue(i) : Brushes.Transparent, Stroke = On[i] ? still ? null : Brushes.White : Brushes.Gray, StrokeThickness = 1.2, Opacity = On[i] ? 1 : .6 }; SetLeft(c, P[i].X * K - r); SetTop(c, P[i].Y * K - r); Children.Add(c); }
        Changed?.Invoke();
    }

    static Pose Make(params double[] v)
    {
        // nose, neck, right shoulder, elbow, hand, left shoulder, elbow, hand, right hip, knee, foot, left hip, knee, foot; the face follows the nose
        var p = new List<double[]>(); for (int i = 0; i < v.Length; i += 2) p.Add(new[] { v[i], v[i + 1] }); double x = v[0], y = v[1]; p.Add(new[] { x - 17, y - 17 }); p.Add(new[] { x + 17, y - 17 }); p.Add(new[] { x - 43, y - 5 }); p.Add(new[] { x + 43, y - 5 });
        var b = new PoseBoard(new Pose { points = p.Select(q => new[] { q[0] / 896, q[1] / 1344 }).ToList() }, 100, true); b.Fit(); return b.Pose();
    }
    public static readonly (string name, Func<Pose> pose)[] Ready = {
        ("Standing", () => Make(448, 190, 448, 290, 373, 292, 345, 450, 340, 595, 523, 292, 551, 450, 556, 595, 400, 610, 392, 890, 388, 1170, 496, 610, 504, 890, 508, 1170)),
        ("Hands on hips", () => Make(448, 190, 448, 290, 373, 292, 285, 425, 385, 560, 523, 292, 611, 425, 511, 560, 405, 610, 380, 890, 365, 1170, 493, 610, 520, 890, 540, 1170)),
        ("Waving", () => Make(448, 190, 448, 290, 373, 292, 345, 450, 350, 595, 523, 292, 625, 360, 660, 205, 400, 610, 392, 890, 388, 1170, 496, 610, 515, 890, 535, 1165)),
        ("Arms up", () => Make(448, 190, 448, 290, 373, 285, 310, 150, 345, 10, 523, 285, 586, 150, 551, 10, 400, 610, 388, 890, 375, 1170, 496, 610, 508, 890, 521, 1170)),
        ("Walking", () => Make(455, 190, 450, 290, 378, 292, 320, 440, 375, 575, 522, 292, 585, 435, 650, 560, 405, 610, 365, 885, 270, 1125, 495, 610, 550, 885, 565, 1170)),
        ("Sitting", () => Make(440, 190, 445, 290, 370, 295, 320, 450, 335, 600, 518, 295, 570, 450, 560, 610, 400, 600, 315, 700, 320, 975, 490, 600, 575, 715, 590, 990)),
        ("Jumping", () => Make(448, 190, 448, 290, 373, 285, 275, 190, 215, 60, 523, 285, 621, 190, 681, 60, 400, 610, 290, 800, 360, 1030, 496, 610, 610, 780, 560, 1010)),
        ("Lying down", () => new Pose { w = 1280, h = 960, points = new List<double[]> { P2(230, 470), P2(330, 520), P2(330, 455), P2(250, 330), P2(160, 400), P2(335, 585), P2(440, 690), P2(570, 670), P2(660, 520), P2(850, 400), P2(1010, 560), P2(665, 590), P2(900, 600), P2(1130, 620), P2(212, 452), P2(215, 488), P2(225, 428), P2(232, 512) } }) };
    static double[] P2(double x, double y) => new[] { x / 1280, y / 960 };
}

partial class Studio
{
    /// The pose part of a form: the figure in small, and the buttons to change it
    FrameworkElement PoseField(Func<Pose> get, Action<Pose> set, string sticker = null)
    {
        var box = new ContentControl { Focusable = false };
        void draw()
        {
            var p = get(); Action edit = () => Run(async () => { var r = await PoseDialog(p, sticker); if (r != null) { set(r); draw(); } });
            box.Content = p == null ? (object)Join(new TextBlock { Text = "From the prompt", VerticalAlignment = VerticalAlignment.Center }, B("Set a pose", edit, "", "Copy the pose of a picture, or bend a stick figure yourself"))
                : new DockPanel { Children = { new Border { Child = new PoseBoard(p, 108, true), CornerRadius = new CornerRadius(6), Margin = new Thickness(0, 0, 12, 0), HorizontalAlignment = HorizontalAlignment.Left }, Bar(B("Change", edit, "", "Change the pose"), B("No pose", () => { set(null); draw(); }, "plain", "The prompt decides again")) } };
        }
        draw(); return Line("Pose", box, "Without a set pose, the words in the prompt decide. With one, new pictures follow the stick figure: then remove words that say something else, such as standing.");
    }
    async Task<string> PickSticker(string title = "Choose a character with the right pose")
    {
        string got = null; new Dialog(title, d => { var c = Chooser(null, 96, 132, f => { got = f; d.Close(); }, null, out _); c.Height = 520; return c; }, 860).ShowDialog(); await Task.Yield(); return got;
    }
    Button PoseButton(string url, string title) => B("Save pose", () => SavePose(url, title), "", "Finds the pose in this picture and keeps it in your pose library, to use for other characters");
    /// Finds the pose in a picture, shows it over the picture to check, and keeps it under a name
    async Task SavePose(string url, string title)
    {
        Toast("Reading the pose"); var raw = await Api.Bytes(url); var r = await Api.Post<PoseRead>("/api/pose/read", new { image = Convert.ToBase64String(raw) }); var mine = (await Api.Get<List<PoseRow>>("/api/poses")).Select(x => x.name).ToList();
        string name = title + " pose"; for (int i = 2; mine.Contains(name, StringComparer.OrdinalIgnoreCase); i++) name = $"{title} pose {i}";
        var board = new PoseBoard(r.pose, 560); BitmapSource im = null; try { im = await Task.Run(() => Pics.Decode(raw, 700)); } catch (Exception e) when (e is NotSupportedException || e is FileFormatException || e is IOException) { }
        board.Picture = im; board.Place = new Rect(r.place[0], r.place[1], r.place[2], r.place[3]); board.ShowPicture = true; board.Draw();
        new Dialog("Save this pose", d =>
        {
            var side = Col(12, Soft("This is the pose the app found. Drag any point that is not right. Right-click a point to hide or show it."), Tick("Show the picture", true, v => { board.ShowPicture = v; board.Draw(); }), Field("Name of this pose", Box(name, v => name = v, "Name of this pose", 40)),
                Bar(B("Save", async () => { await Api.Do("/api/poses", new { name, pose = board.Pose() }); d.Close(); Toast($"Saved. Choose \"{name.Trim()}\" under Set a pose."); }, "main"), B("Cancel", () => d.Close()))); side.Width = 300;
            var mat = new Border { Child = board, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, BorderBrush = Brush("line"), BorderThickness = new Thickness(1) }; DockPanel.SetDock(side, Dock.Right); return new DockPanel { Children = { side, mat } };
        }, 860).ShowDialog();
    }
    public async Task<Pose> PoseDialog(Pose start, string sticker)
    {
        var mine = await Api.Get<List<PoseRow>>("/api/poses"); Pose got = null; var board = new PoseBoard(start ?? PoseBoard.Ready[0].pose(), 620); var undoButton = new Button { Content = "Undo", ToolTip = "Takes back your last change to the pose" }; undoButton.Click += (s, e) => board.Back();
        void count() => undoButton.IsEnabled = board.Undo.Count > 0; board.Changed = count; count(); ContentControl list = new ContentControl { Focusable = false }, show = new ContentControl { Focusable = false }, pages = new ContentControl { Focusable = false }; string name = "", chosen = "";
        var shapes = new[] { ("896x1344", "Tall"), ("960x1280", "Portrait"), ("1152x1280", "Portrait, roomy"), ("1280x1152", "Landscape, roomy"), ("1280x960", "Landscape") };
        void shape() => pages.Content = Pick(shapes, $"{board.W}x{board.H}", v => { var a = v.Split('x').Select(double.Parse).ToArray(); if (a[0] != board.W || a[1] != board.H) board.Shape(a[0], a[1]); }, "Page shape");
        async Task read(object body, Func<byte[]> picture)
        {
            Toast("Reading the pose"); var r = await Api.Post<PoseRead>("/api/pose/read", body); r.pose.strength = board.Strength; BitmapSource im = null;
            try { im = await Task.Run(() => Pics.Decode(picture(), 700)); } catch (Exception e) when (e is NotSupportedException || e is FileFormatException || e is IOException) { }
            board.Picture = im; chosen = ""; lists(); board.Place = new Rect(r.place[0], r.place[1], r.place[2], r.place[3]); board.ShowPicture = true; board.Load(r.pose); shape(); show.Content = im == null ? null : Tick("Show the picture", true, v => { board.ShowPicture = v; board.Draw(); }); Toast("The pose is read. Drag any point that is not right.");
        }
        Task fromSticker(string f) { byte[] b = null; return Task.Run(async () => b = await Api.Bytes(Full(f))).ContinueWith(t => read(new { f }, () => b), TaskScheduler.FromCurrentSynchronizationContext()).Unwrap(); }
        void lists() => list.Content = Pick(new[] { ("", "Choose") }.Concat(PoseBoard.Ready.Select(x => ("r:" + x.name, x.name))).Concat(mine.Select(x => ("m:" + x.name, x.name + " (mine)"))), chosen, v =>
        {
            chosen = v; if (v == "") return; var p = v[0] == 'r' ? PoseBoard.Ready.First(x => x.name == v.Substring(2)).pose() : mine.First(x => x.name == v.Substring(2)).pose; double s = board.Strength; board.Picture = null; show.Content = null; board.Load(p); if (v[0] == 'r') board.Strength = s; shape();
        }, "Ready-made pose");
        lists(); shape(); var much = new Slider { Minimum = .3, Maximum = 1.1, Value = board.Strength }; much.ValueChanged += (s, e) => board.Strength = Math.Round(e.NewValue, 2);
        new Dialog("Pose", d =>
        {
            var side = Col(12, Field("Start from", list), Bar(B("A picture file", async () =>
                {
                    var o = new Microsoft.Win32.OpenFileDialog { Filter = "Pictures|*.png;*.jpg;*.jpeg;*.webp;*.bmp", Title = "Choose a picture with one clear figure" }; if (o.ShowDialog(d) != true) return;
                    if (new FileInfo(o.FileName).Length > 60_000_000) throw new Problem("This picture is too big. Choose one under 60 MB."); var b = File.ReadAllBytes(o.FileName); await read(new { image = Convert.ToBase64String(b) }, () => b);
                }, "", "Only the pose is taken from it, not the face, clothes or style"), B("From Characters", async () => { var f = await PickSticker(); if (f != null) await fromSticker(f); }, "", "Take the pose of a saved character"), sticker != null ? B("This character", () => fromSticker(sticker)) : null), show,
                Soft("Drag a point to bend the figure. Drag beside it to move all of it, and use the wheel to make it bigger or smaller. Right-click a point to hide or show it."), Tick("Arms and legs move along", true, v => board.Together = v), Bar(B("Mirror", board.Flip), B("Fit to page", board.Fit), undoButton), Field("Page shape", pages),
                Field("How strictly to follow it: left loosely, right exactly", much), Field("Keep it for later", Join(Box("", v => name = v, "Name of this pose", 40), B("Save", async () => { await Api.Do("/api/poses", new { name, pose = board.Pose() }); mine = await Api.Get<List<PoseRow>>("/api/poses"); chosen = ""; lists(); Toast("The pose is saved."); }))),
                B("Remove a saved pose", async () => { if (chosen.Length < 3 || chosen[0] != 'm') throw new Problem("Choose one of your own poses in the list first."); string n = chosen.Substring(2); if (!Dialog.Sure($"Remove the pose \"{n}\"?", "Remove")) return; await Api.Do("/api/poses/remove", new { name = n }); mine = await Api.Get<List<PoseRow>>("/api/poses"); chosen = ""; lists(); }, "plain"),
                Bar(B("Use this pose", () => { if (board.On.Count(x => x) < 5) throw new Problem("The pose needs at least 5 points."); got = board.Pose(); d.Close(); }, "main"), B("Cancel", () => d.Close()))); side.Width = 330;
            var mat = new Border { Child = board, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, BorderBrush = Brush("line"), BorderThickness = new Thickness(1) }; DockPanel.SetDock(side, Dock.Right); return new DockPanel { Children = { side, mat } };
        }, 930).ShowDialog();
        return got;
    }
}
