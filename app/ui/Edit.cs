// The Edit screen: brush over a part and redraw it, crop, or erase, restore and paint by hand.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Threading.Tasks;
using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Input; using System.Windows.Media; using System.Windows.Media.Imaging; using System.Windows.Shapes; using System.Windows.Threading;
using static U;

/// solid: a draft that still has its white background
class Doc { public string title, src, old = "", sheet = "", job = "", prompt = "", rating, from; public bool solid; }

/// The picture as plain pixels (blue, green, red, alpha), the marking on top of it, and the brushes
class Paper
{
    public int W, H; public byte[] Px, First, Mark; public WriteableBitmap Pic, Marks; public bool Solid;
    const byte MB = 0xd4, MG = 0x3b, MR = 0xff;
    byte[] before, cover; bool onMark; Int32Rect? touched;

    public static byte[] Read(BitmapSource p) { var b = p.Format == PixelFormats.Bgra32 ? p : new FormatConvertedBitmap(p, PixelFormats.Bgra32, null, 0); var d = new byte[b.PixelWidth * b.PixelHeight * 4]; b.CopyPixels(d, b.PixelWidth * 4, 0); return d; }
    public void Load(BitmapSource p, bool solid)
    {
        int gap = solid ? 0 : (int)Math.Round(Math.Max(p.PixelWidth, p.PixelHeight) * .08), w = p.PixelWidth; var d = Read(p);  // room to draw outside the old outline
        var big = new byte[(w + 2 * gap) * (p.PixelHeight + 2 * gap) * 4];
        for (int y = 0; y < p.PixelHeight; y++) Buffer.BlockCopy(d, y * w * 4, big, ((y + gap) * (w + 2 * gap) + gap) * 4, w * 4);
        Solid = solid; Set(w + 2 * gap, p.PixelHeight + 2 * gap, big, (byte[])big.Clone(), Blank((w + 2 * gap) * (p.PixelHeight + 2 * gap)));
    }
    public static byte[] Blank(int n) { var m = new byte[n * 4]; for (int i = 0; i < m.Length; i += 4) { m[i] = MB; m[i + 1] = MG; m[i + 2] = MR; } return m; }
    public void Set(int w, int h, byte[] px, byte[] first, byte[] mark)
    {
        (W, H, Px, First, Mark) = (w, h, px, first, mark); Pic = new WriteableBitmap(w, h, 96, 96, PixelFormats.Bgra32, null); Marks = new WriteableBitmap(w, h, 96, 96, PixelFormats.Bgra32, null);
        Show(false, new Int32Rect(0, 0, w, h)); Show(true, new Int32Rect(0, 0, w, h));
    }
    public void Show(bool mark, Int32Rect r) => (mark ? Marks : Pic).WritePixels(r, mark ? Mark : Px, W * 4, r.X, r.Y);
    public static byte[] Cut(byte[] from, int width, Int32Rect r) { var d = new byte[r.Width * r.Height * 4]; for (int y = 0; y < r.Height; y++) Buffer.BlockCopy(from, ((r.Y + y) * width + r.X) * 4, d, y * r.Width * 4, r.Width * 4); return d; }
    public void Paste(bool mark, Int32Rect r, byte[] d) { var to = mark ? Mark : Px; for (int y = 0; y < r.Height; y++) Buffer.BlockCopy(d, y * r.Width * 4, to, ((r.Y + y) * W + r.X) * 4, r.Width * 4); Show(mark, r); }
    public bool Marked { get { for (int i = 3; i < Mark.Length; i += 4) if (Mark[i] > 60) return true; return false; } }

    public void Begin(string tool) { onMark = tool == "mark" || tool == "unmark"; before = (byte[])(onMark ? Mark : Px).Clone(); cover = new byte[W * H]; touched = null; }
    /// One piece of a stroke. Every pixel is worked out from the picture before the stroke, so overlaps never build up.
    public void Line(string tool, Point a, Point b, double size, Color c)
    {
        double r = size / 2, dx = b.X - a.X, dy = b.Y - a.Y, len = dx * dx + dy * dy; int x0 = Math.Max(0, (int)(Math.Min(a.X, b.X) - r - 1)), y0 = Math.Max(0, (int)(Math.Min(a.Y, b.Y) - r - 1)), x1 = Math.Min(W, (int)(Math.Max(a.X, b.X) + r + 2)), y1 = Math.Min(H, (int)(Math.Max(a.Y, b.Y) + r + 2));
        if (x1 <= x0 || y1 <= y0) return;
        var to = onMark ? Mark : Px;
        Parallel.For(y0, y1, y =>
        {
            for (int x = x0; x < x1; x++)
            {
                double px = x + .5 - a.X, py = y + .5 - a.Y, t = len > 0 ? Math.Max(0, Math.Min(1, (px * dx + py * dy) / len)) : 0, ex = px - t * dx, ey = py - t * dy, k = r + .5 - Math.Sqrt(ex * ex + ey * ey);
                if (k <= 0) continue;
                byte v = (byte)(Math.Min(1, k) * 255); int n = y * W + x; if (v <= cover[n]) continue; cover[n] = v; Dot(tool, to, n * 4, v / 255.0, c);
            }
        });
        var box = new Int32Rect(x0, y0, x1 - x0, y1 - y0); touched = touched is Int32Rect o ? Join(o, box) : box; Show(onMark, box);
    }
    static Int32Rect Join(Int32Rect a, Int32Rect b) { int x = Math.Min(a.X, b.X), y = Math.Min(a.Y, b.Y); return new Int32Rect(x, y, Math.Max(a.X + a.Width, b.X + b.Width) - x, Math.Max(a.Y + a.Height, b.Y + b.Height) - y); }
    void Dot(string tool, byte[] to, int i, double c, Color colour)
    {
        double a0 = before[i + 3] / 255.0;
        if (tool == "mark") { to[i + 3] = (byte)Math.Max(before[i + 3], c * 255); return; }
        if (tool == "unmark" || tool == "erase" && !Solid) { to[i + 3] = (byte)Math.Round(before[i + 3] * (1 - c)); return; }
        double sa = 1, sb = 255, sg = 255, sr = 255;
        if (tool == "paint") (sb, sg, sr) = (colour.B, colour.G, colour.R); else if (tool == "restore") (sa, sb, sg, sr) = (First[i + 3] / 255.0, First[i], First[i + 1], First[i + 2]);
        double top = sa * c, under = a0 * (1 - c), all = top + under;
        to[i + 3] = (byte)Math.Round(all * 255); if (all <= 0) return;
        to[i] = (byte)Math.Round((sb * top + before[i] * under) / all); to[i + 1] = (byte)Math.Round((sg * top + before[i + 1] * under) / all); to[i + 2] = (byte)Math.Round((sr * top + before[i + 2] * under) / all);
    }
    /// Marks everything around a point that has nearly the same colour; joined: only what hangs together with it. The soft rim is marked in part, so no light edge stays
    public Patch Wand(int x, int y, int near, bool joined)
    {
        int n = W * H, at = y * W + x; var d = new byte[n]; byte b0 = Px[at * 4], g0 = Px[at * 4 + 1], r0 = Px[at * 4 + 2], a0 = Px[at * 4 + 3];
        Parallel.For(0, H, j => { for (int i = j * W, e = i + W; i < e; i++) { int k = i * 4, a = Px[k + 3]; d[i] = a < 12 && a0 < 12 ? (byte)0 : (byte)Math.Max(Math.Abs(a - a0), a < 12 || a0 < 12 ? 255 : Math.Max(Math.Abs(Px[k] - b0), Math.Max(Math.Abs(Px[k + 1] - g0), Math.Abs(Px[k + 2] - r0)))); } });
        var on = new bool[n];
        if (joined)
        {
            var todo = new Stack<int>(); todo.Push(at); on[at] = true;
            while (todo.Count > 0)
            {
                int i = todo.Pop(), cx = i % W;
                if (cx > 0 && !on[i - 1] && d[i - 1] <= near) { on[i - 1] = true; todo.Push(i - 1); }
                if (cx < W - 1 && !on[i + 1] && d[i + 1] <= near) { on[i + 1] = true; todo.Push(i + 1); }
                if (i >= W && !on[i - W] && d[i - W] <= near) { on[i - W] = true; todo.Push(i - W); }
                if (i < n - W && !on[i + W] && d[i + W] <= near) { on[i + W] = true; todo.Push(i + W); }
            }
        }
        else for (int i = 0; i < n; i++) on[i] = d[i] <= near;
        var all = new Int32Rect(0, 0, W, H); var was = (byte[])Mark.Clone(); double soft = near * 2.5 + 60;
        Parallel.For(0, H, j =>
        {
            for (int i = 0; i < W; i++)
            {
                int p = j * W + i; if (on[p]) { Mark[p * 4 + 3] = 255; continue; }
                bool rim = false; for (int v = Math.Max(0, j - 2); v <= Math.Min(H - 1, j + 2) && !rim; v++) for (int u = Math.Max(0, i - 2); u <= Math.Min(W - 1, i + 2); u++) if (on[v * W + u]) { rim = true; break; }
                if (rim) Mark[p * 4 + 3] = Math.Max(Mark[p * 4 + 3], (byte)(255 * Math.Max(0, 1 - d[p] / soft)));
            }
        });
        Show(true, all); return new Patch { Mark = true, Box = all, Before = was, After = (byte[])Mark.Clone() };
    }
    /// Takes the marked part away (no colour), or gives it a colour. Where a pixel is marked in part, the old colour is taken out of it first
    public Patch Fill(Color? colour)
    {
        var was = (byte[])Px.Clone(); bool paint = colour != null || Solid; var c = colour ?? Colors.White;
        Parallel.For(0, H, y =>
        {
            for (int x = 0; x < W; x++)
            {
                int p = (y * W + x) * 4; double m = Mark[p + 3] / 255.0; if (m <= 0) continue; double a = was[p + 3] / 255.0, left = 1 - m; double b = was[p], g = was[p + 1], r = was[p + 2];
                if (m < 1 && a > 0)
                {
                    double sb = 0, sg = 0, sr = 0; int n = 0; // what it is mixed with: the fully marked pixels beside it
                    for (int v = Math.Max(0, y - 3); v <= Math.Min(H - 1, y + 3); v++) for (int u = Math.Max(0, x - 3); u <= Math.Min(W - 1, x + 3); u++) { int q = (v * W + u) * 4; if (Mark[q + 3] == 255 && was[q + 3] > 200) { sb += was[q]; sg += was[q + 1]; sr += was[q + 2]; n++; } }
                    if (n > 0 && left > .08) { double un(double v, double s) => Math.Min(255, Math.Max(0, (v - s / n * m) / left)); b = un(b, sb); g = un(g, sg); r = un(r, sr); }
                }
                double under = a * left, top = paint ? m : 0, all = under + top; Px[p + 3] = (byte)Math.Round(all * 255); if (all <= 0) continue;
                Px[p] = (byte)Math.Round((b * under + c.B * top) / all); Px[p + 1] = (byte)Math.Round((g * under + c.G * top) / all); Px[p + 2] = (byte)Math.Round((r * under + c.R * top) / all);
            }
        });
        var box = new Int32Rect(0, 0, W, H); Show(false, box); return new Patch { Box = box, Before = was, After = (byte[])Px.Clone() };
    }
    /// The change this stroke made, for undo
    public Patch End() { var b = before; before = cover = null; return touched is Int32Rect r ? new Patch { Mark = onMark, Box = r, Before = Cut(b, W, r), After = Cut(onMark ? Mark : Px, W, r) } : null; }
    public static string Png(byte[] px, int w, int h)
    {
        var e = new PngBitmapEncoder(); e.Frames.Add(BitmapFrame.Create(BitmapSource.Create(w, h, 96, 96, PixelFormats.Bgra32, null, px, w * 4)));
        using (var m = new MemoryStream()) { e.Save(m); return "data:image/png;base64," + Convert.ToBase64String(m.GetBuffer(), 0, (int)m.Length); }
    }
}
class Patch { public bool Mark; public Int32Rect Box; public byte[] Before, After; }
class Whole1 { public int W, H; public byte[] Px, First, Mark; public long Size => Px.LongLength * 3; }
/// One step back: changed parts, or the whole picture before and after a crop
class UndoStep { public List<Patch> Parts = new List<Patch>(); public Whole1 Before, After; public long Size => Parts.Sum(p => p.Before.LongLength * 2) + (Before?.Size ?? 0); public bool OnPicture => Before != null || Parts.Any(p => !p.Mark); }

class Editor
{
    static readonly (string key, string text, string tip)[] Tools = { ("mark", "Mark", "Brush over a part, to redraw it or to remove the background there"), ("wand", "Magic wand", "Click an area to mark everything in that colour. Then erase it, paint it or redraw it. Click again to add more"), ("unmark", "Unmark", "Take the marking away"), ("crop", "Crop", "Drag a box around the part to keep"), ("erase", "Erase", "Rub parts out"),
        ("restore", "Restore", "Brush the picture back to how it was when you opened it"), ("paint", "Paint", "Paint with the colour next to the brush"), ("pick", "Pick colour", "Click a colour in the picture"), ("move", "Move", "Drag the view. Holding the space bar does the same") };
    readonly Studio S; public readonly Paper P = new Paper(); public Doc Doc; public string Tool = "mark"; public double Size = 60, Zoom = 1; Color colour = Color.FromRgb(0x2a, 0x23, 0x40);
    readonly List<UndoStep> undo = new List<UndoStep>(), redo = new List<UndoStep>(); public bool Unsaved { get; private set; } List<string> jobs = new List<string>(); string show, prompt = "", amount = "0.35", count = "1", seed = "", rating, sig = ""; bool outline = true, space, stroke; Point last, hand; Vector scroll0; string using_; public Rect? CropBox; public double Near = 24; public bool Joined = true;
    public readonly DockPanel Centre = new DockPanel { Margin = new Thickness(14, 12, 14, 14) }; public readonly ContentControl Side = new ContentControl { Focusable = false }; readonly ContentControl bar = new ContentControl { Focusable = false, Margin = new Thickness(0, 0, 0, 10) };
    readonly ScrollViewer stage = new ScrollViewer { HorizontalScrollBarVisibility = ScrollBarVisibility.Auto, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false }; readonly Grid sheet = new Grid { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }, floor = new Grid { Background = Brushes.Transparent };
    readonly Image pic = new Image { Stretch = Stretch.Fill }, marks = new Image { Stretch = Stretch.Fill, Opacity = .5 }, trial = new Image { Stretch = Stretch.Fill, Visibility = Visibility.Collapsed }; readonly Canvas over = new Canvas { IsHitTestVisible = false }; readonly Ellipse ring = new Ellipse { Stroke = Brushes.White, StrokeThickness = 1.5, Visibility = Visibility.Collapsed }; readonly Rectangle frame = new Rectangle { Stroke = Brush("lemon"), StrokeThickness = 2, StrokeDashArray = { 4, 3 }, Visibility = Visibility.Collapsed };
    readonly Border holder; TextBlock zoomText;

    public Editor(Studio s)
    {
        S = s; foreach (UIElement e in new UIElement[] { pic, marks, trial, over }) sheet.Children.Add(e); over.Children.Add(ring); over.Children.Add(frame); floor.Children.Add(sheet); stage.Content = floor; Smooth(true);
        holder = new Border { Background = Brush("mat"), CornerRadius = new CornerRadius(8), Child = stage, ClipToBounds = true }; DockPanel.SetDock(bar, Dock.Top); Centre.Children.Add(bar); Centre.Children.Add(holder);
        stage.PreviewMouseWheel += (o, e) => { if (Doc == null || Keyboard.Modifiers == ModifierKeys.Shift) return; e.Handled = true; ZoomTo(Zoom * (e.Delta > 0 ? 1.15 : 1 / 1.15), e.GetPosition(stage)); };
        floor.MouseDown += (o, e) => { if (Doc == null || e.ChangedButton == MouseButton.Right) return; e.Handled = true; Keyboard.ClearFocus(); floor.CaptureMouse(); Down(e.GetPosition(sheet), e.GetPosition(stage), e.ChangedButton == MouseButton.Middle); };
        floor.MouseMove += (o, e) => Move(e.GetPosition(sheet), e.GetPosition(stage)); floor.MouseUp += (o, e) => { floor.ReleaseMouseCapture(); Up(); }; floor.LostMouseCapture += (o, e) => Up(); floor.MouseLeave += (o, e) => ring.Visibility = Visibility.Collapsed;
        s.PreviewKeyUp += (o, e) => { if (e.Key == Key.Space) { space = false; floor.Cursor = null; } };
    }
    void Smooth(bool on) { foreach (var i in new[] { pic, marks, trial }) RenderOptions.SetBitmapScalingMode(i, on ? BitmapScalingMode.HighQuality : BitmapScalingMode.Linear); }

    // ---------------------------------------------------------- view
    public void ZoomTo(double z, Point at)
    {
        z = Math.Min(8, Math.Max(.05, z)); var o = sheet.TranslatePoint(new Point(), stage); double px = (at.X - o.X) / Zoom, py = (at.Y - o.Y) / Zoom;
        Zoom = z; sheet.Width = P.W * z; sheet.Height = P.H * z; stage.UpdateLayout(); o = sheet.TranslatePoint(new Point(), stage);
        stage.ScrollToHorizontalOffset(stage.HorizontalOffset + o.X + px * z - at.X); stage.ScrollToVerticalOffset(stage.VerticalOffset + o.Y + py * z - at.Y); if (zoomText != null) zoomText.Text = Math.Round(z * 100) + "%"; DrawFrame();
    }
    Point Middle => new Point(stage.ViewportWidth / 2, stage.ViewportHeight / 2);
    public void Fit() { if (Doc != null && holder.ActualWidth > 40) ZoomTo(Math.Min((holder.ActualWidth - 30) / P.W, (holder.ActualHeight - 30) / P.H), Middle); }
    void DrawFrame() { frame.Visibility = CropBox == null ? Visibility.Collapsed : Visibility.Visible; if (CropBox is Rect r) { Canvas.SetLeft(frame, r.X * Zoom); Canvas.SetTop(frame, r.Y * Zoom); frame.Width = r.Width * Zoom; frame.Height = r.Height * Zoom; } }

    // ---------------------------------------------------------- hand work. at: on the picture as shown, view: on the screen part
    public void Down(Point at, Point view, bool middle = false)
    {
        string t = space || middle ? "move" : Tool; if (show != null && t != "move") return; using_ = t; var p = new Point(at.X / Zoom, at.Y / Zoom); last = p; hand = view; scroll0 = new Vector(stage.HorizontalOffset, stage.VerticalOffset); stroke = true;
        if (t == "pick")
        {
            stroke = false; int x = (int)p.X, y = (int)p.Y; if (x < 0 || y < 0 || x >= P.W || y >= P.H) return; int i = (y * P.W + x) * 4;
            if (P.Px[i + 3] > 10) { colour = Color.FromRgb(P.Px[i + 2], P.Px[i + 1], P.Px[i]); Tool = "paint"; Draw(); }
        }
        else if (t == "wand")
        {
            stroke = false; int x = (int)p.X, y = (int)p.Y; if (p.X < 0 || p.Y < 0 || x >= P.W || y >= P.H) return; Mouse.OverrideCursor = Cursors.Wait;
            try { Remember(new UndoStep { Parts = { P.Wand(x, y, (int)Near, Joined) } }); } finally { Mouse.OverrideCursor = null; } DrawSide();
        }
        else if (t == "crop") CropBox = null; else if (t != "move") { Smooth(false); P.Begin(t); P.Line(t, p, p, Size, colour); }
    }
    public void Move(Point at, Point view)
    {
        var p = new Point(at.X / Zoom, at.Y / Zoom); double d = Size * Zoom; ring.Visibility = Doc != null && show == null && !space && Tool != "pick" && Tool != "wand" && Tool != "move" && Tool != "crop" ? Visibility.Visible : Visibility.Collapsed; ring.Width = ring.Height = d; Canvas.SetLeft(ring, at.X - d / 2); Canvas.SetTop(ring, at.Y - d / 2);
        if (!stroke) return;
        if (using_ == "move") { stage.ScrollToHorizontalOffset(scroll0.X + hand.X - view.X); stage.ScrollToVerticalOffset(scroll0.Y + hand.Y - view.Y); return; }
        if (using_ == "crop") { CropBox = Rect.Intersect(new Rect(last, p), new Rect(0, 0, P.W, P.H)); if (CropBox.Value.IsEmpty) CropBox = null; DrawFrame(); return; }
        P.Line(using_, last, p, Size, colour); last = p;
    }
    public void Up()
    {
        if (!stroke) return; stroke = false;
        if (using_ == "move") return;
        if (using_ == "crop") { if (CropBox is Rect r && (r.Width < 32 || r.Height < 32)) CropBox = null; DrawFrame(); DrawBar(); return; }
        Smooth(true); var patch = P.End(); if (patch == null) return; Remember(new UndoStep { Parts = { patch } }); if (patch.Mark) DrawSide();
    }
    public void Crop()
    {
        if (!(CropBox is Rect c)) return; var r = new Int32Rect((int)c.X, (int)c.Y, 0, 0); r.Width = Math.Min(P.W, (int)Math.Ceiling(c.Right)) - r.X; r.Height = Math.Min(P.H, (int)Math.Ceiling(c.Bottom)) - r.Y;
        var u = new UndoStep { Before = Now() }; P.Set(r.Width, r.Height, Paper.Cut(P.Px, P.W, r), Paper.Cut(P.First, P.W, r), Paper.Cut(P.Mark, P.W, r)); u.After = Now(); CropBox = null; Remember(u); Attach(); Draw(); Fit();
    }
    Whole1 Now() => new Whole1 { W = P.W, H = P.H, Px = P.Px, First = P.First, Mark = P.Mark };
    void Attach() { pic.Source = P.Pic; marks.Source = P.Marks; }
    void Remember(UndoStep u)
    {
        // a crop keeps the arrays themselves, so later strokes must work on copies
        if (u.Before != null) { P.Px = (byte[])P.Px.Clone(); P.Mark = (byte[])P.Mark.Clone(); }
        undo.Add(u); redo.Clear(); long size = 0; for (int i = undo.Count - 1; i >= 0; i--) { size += undo[i].Size; if (size > 700_000_000 && i < undo.Count - 1) { undo.RemoveRange(0, i + 1); break; } }
        if (u.OnPicture) Unsaved = true; DrawBar();
    }
    void Step(List<UndoStep> from, List<UndoStep> to, bool back)
    {
        if (from.Count == 0 || show != null || stroke) return; var u = from[from.Count - 1]; from.RemoveAt(from.Count - 1); to.Add(u); CropBox = null;
        if (u.Before != null) { var w = back ? u.Before : u.After; P.Set(w.W, w.H, (byte[])w.Px.Clone(), w.First, (byte[])w.Mark.Clone()); Attach(); Fit(); }
        foreach (var p in back ? Enumerable.Reverse(u.Parts) : u.Parts) P.Paste(p.Mark, p.Box, back ? p.Before : p.After);
        if (u.OnPicture) Unsaved = true; Draw();
    }
    public void Undo() => Step(undo, redo, true);
    public void Redo() => Step(redo, undo, false);
    public void KeyDown(KeyEventArgs e)
    {
        bool erase = (e.Key == Key.Delete || e.Key == Key.Back) && P.Marked && show == null; // Delete takes away what the magic wand or the brush marked
        if (Doc == null || Keyboard.FocusedElement is TextBox box && !(erase && box.Text == "")) return; bool ctrl = Keyboard.Modifiers.HasFlag(ModifierKeys.Control);
        if (ctrl && e.Key == Key.Z) { if (Keyboard.Modifiers.HasFlag(ModifierKeys.Shift)) Redo(); else Undo(); } else if (ctrl && e.Key == Key.Y) Redo();
        else if (e.Key == Key.Space && !(Keyboard.FocusedElement is Button)) { space = true; ring.Visibility = Visibility.Collapsed; floor.Cursor = Cursors.ScrollAll; }
        else if (e.Key == Key.OemOpenBrackets || e.Key == Key.OemCloseBrackets) { Size = Math.Round(Math.Min(400, Math.Max(4, Size * (e.Key == Key.OemCloseBrackets ? 1.2 : 1 / 1.2)))); DrawBar(); }
        else if (erase) { Keyboard.ClearFocus(); FillMarked(null); S.Toast("Erased. Ctrl+Z brings it back."); }
        else if (e.Key == Key.Enter && CropBox != null) Crop(); else if (e.Key == Key.Escape && CropBox != null) { CropBox = null; DrawFrame(); DrawBar(); } else return;
        e.Handled = true;
    }

    // ---------------------------------------------------------- opening and saving
    public async Task<bool> Open(Doc d)
    {
        if (Doc != null && Unsaved && !Dialog.Sure("Your changes to the picture that is open are not saved. Open another one?", "Open another")) return false;
        var p = await Task.Run(async () => Pics.Decode(await Api.Bytes(d.src), 0)); await DropTrials();
        P.Load(p, d.solid); Attach(); Doc = d; undo.Clear(); redo.Clear(); Unsaved = false; CropBox = null; prompt = seed = ""; rating = d.rating; Size = Math.Round(P.H * .035); Tool = "mark"; DrawFrame();
        _ = S.Dispatcher.BeginInvoke(DispatcherPriority.Loaded, new Action(Fit)); return true;
    }
    public void Close() { if (Unsaved && !Dialog.Sure("Close without saving your changes?", "Close")) return; Run(DropTrials); Doc = null; Unsaved = false; CropBox = null; Draw(); }
    async Task DropTrials() { var ids = jobs; jobs = new List<string>(); show = null; foreach (var id in ids) try { await S.Act(id, "discard"); } catch (Problem) { } }
    public async Task Go()
    {
        double much = Read(amount, "How much to change", .1, 1); int many = (int)Read(count, "How many", 1, 6); if (seed.Trim() != "" && !seed.Trim().All(char.IsDigit)) throw new Problem("The seed is a whole number, or empty for a random one.");
        await DropTrials(); int w = P.W, h = P.H; byte[] a = (byte[])P.Px.Clone(), b = (byte[])P.Mark.Clone(); var (image, mask) = await Task.Run(() => (Paper.Png(a, w, h), Paper.Png(b, w, h)));
        jobs = (await Api.Post<Started>("/api/edit/redraw", new { image, mask, prompt, fallback = Doc.prompt, amount = much, count = many, seed = seed.Trim(), outline = outline && !Doc.solid })).jobs; await S.Poll(); Draw();
    }
    /// Erases (no colour) or fills what is marked. The marks go, as with the other buttons
    public void FillMarked(Color? c)
    {
        if (!P.Marked) throw new Problem("Mark a part first, with the magic wand or the brush."); var all = new Int32Rect(0, 0, P.W, P.H); var one = P.Fill(c); var mark = new Patch { Mark = true, Box = all, Before = (byte[])P.Mark.Clone(), After = Paper.Blank(P.W * P.H) };
        P.Paste(true, all, mark.After); Remember(new UndoStep { Parts = { one, mark } }); Draw();
    }
    /// Looks for white between the strands of hair in the whole picture
    public async Task Hair()
    {
        var of = Doc; int w = P.W, h = P.H; byte[] a = (byte[])P.Px.Clone();
        var d = await Task.Run(async () => { var r = await Api.Post<Painted>("/api/edit/clear", new { image = Paper.Png(a, w, h), hair = true }); return Paper.Read(Pics.Decode(Convert.FromBase64String(r.image.Substring(r.image.IndexOf(',') + 1)), 0)); });
        if (Doc != of || d.Length != P.Px.Length || !P.Px.SequenceEqual(a)) throw new Problem("The picture changed in the meantime. Press the button again.");
        var all = new Int32Rect(0, 0, w, h); haired = new UndoStep { Parts = { new Patch { Box = all, Before = a, After = d } } }; P.Paste(false, all, d); Remember(haired); Draw(); S.Toast("The white between the hair is gone.");
    }
    double reach = 30; UndoStep cleared, haired;
    bool Back => Again || haired != null && undo.Count > 0 && undo[undo.Count - 1] == haired;
    bool Again => cleared != null && undo.Count > 0 && undo[undo.Count - 1] == cleared;
    /// Takes the background away in the marked part. Pressed again with another setting it starts from the picture before
    public async Task Clear()
    {
        if (Again) Undo(); if (!P.Marked) throw new Problem("Brush over the part where the background should go first.");
        var of = Doc; int w = P.W, h = P.H; byte[] a = (byte[])P.Px.Clone(), b = (byte[])P.Mark.Clone();
        var d = await Task.Run(async () =>
        {
            var r = await Api.Post<Painted>("/api/edit/clear", new { image = Paper.Png(a, w, h), mask = Paper.Png(b, w, h), amount = reach, solid = of.solid });
            return Paper.Read(Pics.Decode(Convert.FromBase64String(r.image.Substring(r.image.IndexOf(',') + 1)), 0));
        });
        if (Doc != of || d.Length != P.Px.Length || !P.Px.SequenceEqual(a)) throw new Problem("The picture changed in the meantime. Press Remove background again.");
        var all = new Int32Rect(0, 0, w, h); cleared = new UndoStep { Parts = { new Patch { Box = all, Before = a, After = d }, new Patch { Mark = true, Box = all, Before = b, After = Paper.Blank(w * h) } } };
        foreach (var p in cleared.Parts) P.Paste(p.Mark, all, p.After); Remember(cleared); Draw();
    }
    List<Job> Trials => S.Fix.Where(j => jobs.Contains(j.id)).ToList();
    static string Url(Job j) => $"/img/draft/{j.id}?v=done";
    async Task Use(Job j)
    {
        var d = await Task.Run(async () => Paper.Read(Pics.Decode(await Api.Bytes(Url(j)), 0))); if (d.Length != P.Px.Length) throw new Problem("The picture was cropped in the meantime. Redraw it again.");
        var all = new Int32Rect(0, 0, P.W, P.H); var u = new UndoStep { Parts = { new Patch { Box = all, Before = (byte[])P.Px.Clone(), After = d }, new Patch { Mark = true, Box = all, Before = (byte[])P.Mark.Clone(), After = Paper.Blank(P.W * P.H) } } };
        foreach (var p in u.Parts) P.Paste(p.Mark, all, p.After); Remember(u); await DropTrials(); Draw();
    }
    public async Task Save(string sheetId = "", bool remove = false)
    {
        var d = Doc; int w = P.W, h = P.H; var px = (byte[])P.Px.Clone(); string image = await Task.Run(() => Paper.Png(px, w, h));
        var r = await Api.Post<Saved>("/api/edit/save", new { image, d.old, d.job, rating, sheet = sheetId, remove_old = remove }); Unsaved = false; await DropTrials(); Doc = null; undo.Clear(); redo.Clear();
        await S.AfterSave(d, r); S.Toast(!string.IsNullOrEmpty(r.note) ? r.note : d.job != "" ? "The draft is updated." : sheetId != "" ? "The edited character is on the sheet." : "Saved to Characters.");
    }

    // ---------------------------------------------------------- panels
    void DrawBar()
    {
        if (Doc == null) { bar.Content = H2("Choose a character to edit"); return; }
        var size = new Slider { Minimum = 4, Maximum = 400, Value = Size, Width = 110, VerticalAlignment = VerticalAlignment.Center, ToolTip = "Brush size. Keys: [ and ]", Focusable = false }; size.ValueChanged += (o, e) => Size = e.NewValue; AutomationProperties.SetName(size, "Brush size");
        var near = new Slider { Minimum = 0, Maximum = 120, Value = Near, Width = 110, VerticalAlignment = VerticalAlignment.Center, ToolTip = "How different a colour may be: left only the same colour, right also colours that are close", Focusable = false }; near.ValueChanged += (o, e) => Near = e.NewValue; AutomationProperties.SetName(near, "How different the colour may be");
        var joined = Tick("Only this area", Joined, v => Joined = v, "On: marks only what hangs together with the place you click. Off: marks this colour in the whole picture");
        var paint = B("", () => { using (var c = new System.Windows.Forms.ColorDialog { FullOpen = true, Color = System.Drawing.Color.FromArgb(colour.R, colour.G, colour.B) }) if (c.ShowDialog() == System.Windows.Forms.DialogResult.OK) { colour = Color.FromRgb(c.Color.R, c.Color.G, c.Color.B); if (Tool != "wand" && !P.Marked) Tool = "paint"; DrawBar(); DrawSide(); } }, "", "Paint colour"); paint.Width = 40; paint.Height = 32; paint.Background = new SolidColorBrush(colour); AutomationProperties.SetName(paint, "Paint colour");
        zoomText = T(Math.Round(Zoom * 100) + "%"); zoomText.MinWidth = 38; zoomText.TextAlignment = TextAlignment.Center;
        bar.Content = Bar(Tools.Select(t => { var b = B(t.text, () => { Tool = t.key; if (t.key != "crop") CropBox = null; DrawFrame(); DrawBar(); }, "", t.tip, show == null || t.key == "move"); if (Tool == t.key) { b.BorderBrush = Brush("lemon"); b.Foreground = Brush("lemon"); } return b; }), paint,
            B("Undo", Undo, "", null, undo.Count > 0 && show == null), B("Redo", Redo, "", null, redo.Count > 0 && show == null), B("\u2212", () => ZoomTo(Zoom / 1.25, Middle), "", "Zoom out"), B(zoomText, Fit, "", "Show the whole picture"), B("+", () => ZoomTo(Zoom * 1.25, Middle), "", "Zoom in"),
            // what belongs to one tool comes last, so the buttons stay where they are
            Tool == "wand" ? near : Tool == "crop" ? null : size, Tool == "wand" ? joined : null, CropBox != null ? new object[] { B("Crop to the box", Crop, "main"), B("Cancel crop", () => { CropBox = null; DrawFrame(); DrawBar(); }) } : null, Tool == "crop" && CropBox == null ? Soft("Drag a box around the part to keep") : null);
    }
    void DrawSide()
    {
        var d = Doc; if (d == null) { Side.Content = Scroll(Col(H2("Edit"), T("1. Choose a character on the left."), T("2. Brush over the part that is wrong, such as a hand."), T("3. Write what should be there, and press Redraw. Or press Remove background, if some of it was left there."), T("4. Save it as a new version. The old picture stays."), Soft("You can also crop, erase and paint by hand. Every draft and picture in the app has an Edit button that brings it here."), Bar(S.HelpButton("edit")))); return; }
        var t = Trials; var busy = t.Where(j => j.Live).ToList(); var done = t.Where(j => j.Done).ToList(); var bad = t.FirstOrDefault(j => j.status == "failed"); bool some = P.Marked; object now = null, clear = null, part = null, save = null; FrameworkElement swatch() => new Border { Width = 32, Height = 32, CornerRadius = new CornerRadius(6), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), Background = new SolidColorBrush(colour), ToolTip = "The paint colour. Change it in the bar above the picture, or take one from the picture with Pick colour" };
        if (done.Count > 0)
        {
            var old = new Button { Content = "Show old", ToolTip = "Hold it down to see the old picture" }; old.PreviewMouseLeftButtonDown += (s, e) => trial.Visibility = Visibility.Collapsed; old.PreviewMouseLeftButtonUp += (s, e) => trial.Visibility = Visibility.Visible; old.MouseLeave += (s, e) => { if (show != null) trial.Visibility = Visibility.Visible; };
            now = Col(H3(done.Count > 1 ? $"{done.Count} new versions" : "The new version"), Soft("Hold down \"Show old\" to compare."), done.Count > 1 ? Bar(done.Select((j, i) => { var b = B(Col(3, Pics.Show(Url(j), 200, 84), T($"Version {i + 1}", "text", 11)), () => { show = j.id; Draw(); }, "card", "Shows this version in the picture"); b.Width = 100; if (show == j.id) b.BorderBrush = Brush("lemon"); return b; })) : null,
                Field("What should be there", Studio.TagArea(prompt, 3, v => prompt = v, "For example: hand holding a lantern. If empty, the character's own prompt is used.")),
                Field("How much to change", Box(amount, v => amount = v), "0.35 a little, 0.6 clearly, 0.9 something new. Change the tags or this and press Try again: no need to discard first"),
                Bar(B("Use this", () => Use(done.FirstOrDefault(j => j.id == show) ?? done[0]), "main"), old, B("Try again", Go, "", "New versions of the same marked part, with the tags above"), B("Discard", async () => { if (!Dialog.Sure($"Discard {(done.Count > 1 ? $"these {done.Count} new versions" : "the new version")}? The picture stays as it was.", "Discard")) return; await DropTrials(); Draw(); })));
        }
        else if (busy.Count == 0)
        {
            now = Col(10, H3("Redraw the marked part"), Studio.Lines(1, some ? "Only the marked part changes." : "Brush over the part that should change."), Field("What should be there", Studio.TagArea(prompt, 3, v => prompt = v, "For example: hand holding a lantern. If empty, the character's own prompt is used.")), Field("How much to change: 0.35 a little (the default), 0.6 clearly, 0.9 something new", Box(amount, v => amount = v)),
                Row(Field("How many versions", Box(count, v => count = v)), Field("Seed (empty: random)", Box(seed, v => seed = v))), d.solid ? null : Tick("The outline may change", outline, v => outline = v, "Switch this on when the new part should stick out, such as a hat or a raised arm"),
                Bar(B(S.Ready ? "Redraw" : "Engine is starting", Go, "main", null, S.Ready && some), B("Clear marks", () => { var all = new Int32Rect(0, 0, P.W, P.H); var p = new Patch { Mark = true, Box = all, Before = (byte[])P.Mark.Clone(), After = Paper.Blank(P.W * P.H) }; P.Paste(true, all, p.After); Remember(new UndoStep { Parts = { p } }); Draw(); }, "", null, some)));
            var much = new Slider { Minimum = 5, Maximum = 100, Value = reach, VerticalAlignment = VerticalAlignment.Center, Focusable = false }; much.ValueChanged += (s, e) => reach = e.NewValue;
            clear = Col(10, H3("Remove the background"), Studio.Lines(3, Again ? "Not right? Move the slider and press the button again." : some ? "Only the flat background in the marked part goes. The character stays." : "Brush over the part where background was left, such as between an arm and the body. It may overlap the character."),
                Field("How much to remove: left careful, right more", much, "Further right it also takes shadows and light colours. White clothes can then go too."), Bar(B("Remove background", Clear, "main", null, some || Again), B("Undo removal", Undo, "", null, Back)), d.solid ? null : Bar(B("Clean the hair", Hair, "", "Looks in the whole picture for white that was left between curls and strands of hair, and takes it away")));
            part = Col(10, H3("Erase or paint the marked part"), Studio.Lines(1, some ? "This works on the marked part. Delete on the keyboard erases it too." : "Click an area with the magic wand, or brush over it. Then press Delete to erase it, such as a piece of background."), Bar(B("Erase marked", () => FillMarked(null), "", "Erases the marked part. The Delete key does the same", some), B("Paint marked", () => FillMarked(colour), "", null, some), swatch()));
            save = Col(10, H3("Save"), d.job != "" ? null : Field("Rating", S.RatingPick(rating, v => rating = v)), Bar(d.job != "" ? (object)B(d.solid ? "Save the draft" : "Save the picture", () => Save(), "main")
                : d.sheet != "" ? new[] { B("Save and put on the sheet", () => Save(d.sheet), "main"), B("Save to Characters only", () => Save()) } : new[] { B("Save as a new version", () => Save(), "main"), B("Save and remove old", async () => { if (Dialog.Sure("Save the edited picture and move the old one to the folder data\\removed?", "Save and remove old")) await Save("", true); }, "", "The old picture moves to the folder data\\removed") }, B("Close", Close, "plain")));
        }
        Side.Content = Scroll(Col(12, Col(2, H2(d.title), Soft(d.job != "" ? d.solid ? "Draft, before the details" : "New character, not in Characters yet" : $"{d.old.Split('/')[0]}, {Rated(d.rating)}")), busy.Select(j => S.Progress(j)), bad != null ? Note(bad.error, "bad") : null, now, part, clear, save));
    }
    public void Draw()
    {
        var done = Trials.Where(j => j.Done).ToList(); if (done.Count == 0) show = null; else if (done.All(j => j.id != show)) show = done[0].id;
        trial.Visibility = show != null ? Visibility.Visible : Visibility.Collapsed; marks.Visibility = show != null ? Visibility.Collapsed : Visibility.Visible; pic.Opacity = 1; if (show != null) { string u = Url(done.First(j => j.id == show)); if ((string)trial.Tag != "0|" + u) { trial.Source = null; Pics.Fill(trial, u, 0); } } else { trial.Source = null; trial.Tag = ""; }
        if (Doc == null) { pic.Source = marks.Source = null; holder.Background = null; holder.Child = S.Chooser(null, 128, 172, f => Run(() => S.EditFile(f, null)), null, out _); } else { holder.Background = Brush("mat"); if (holder.Child != stage) holder.Child = stage; }
        DrawBar(); DrawSide(); DrawFrame();
    }
    public void Update()
    {
        string now = string.Join(",", Trials.Select(j => j.id + (j.Live ? "live" : j.status))) + S.Ready + S.Preview; if (now == sig || Doc == null) return;
        if (Keyboard.FocusedElement is TextBox || stroke) return; sig = now; Draw();
    }
}
