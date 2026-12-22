// Small building blocks for the screens: text, buttons, boxes, lists and pictures.
using System; using System.Collections; using System.Collections.Generic; using System.Globalization; using System.IO; using System.Linq; using System.Net.Http; using System.Text; using System.Threading; using System.Threading.Tasks;
using System.Web.Script.Serialization; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Input; using System.Windows.Media; using System.Windows.Media.Imaging; using System.Windows.Threading;

class Problem : Exception { public Problem(string t) : base(t) { } }

// What the app sends and receives. The names are those of the Python side.
public class Page { public string name; public double w, h; public Page Copy() => new Page { name = name, w = w, h = h }; }
public class SizeRow { public string name, note; public double w, h; }
public class Setup { public List<string> ratings; public string template, standard, theme_template, theme_standard, template_man, standard_man; public List<Scene> scenes; public List<SizeRow> sizes; }
public class PackRow { public string name; public int files, prompts, there; public bool @new; }
public class Pack { public List<PackRow> ratings; public int left; public List<string> choices; }
public class Packed { public List<string> ratings; public int files, prompts, left; }
public class AnimRow { public string name, prompt, story; public List<string> ratings; }
public class AnimList { public List<AnimRow> items; public Dictionary<string, string> adds; }
public class StripInfo { public string key; public int n, cols, w, h; public double fps; public int[] order; }
public class LibItem { public string f, name, rating, theme; public double t, anim; public bool head, face, fav, favp; public double When => Math.Max(t, anim); }
public class Slot { public string sticker; public bool logo; }
public class Sheet { public bool sticker = true; public string colour = "#ffffff"; public string id, name, rating, note; public double height, border, cell_w, changed; public int per, cols, rows; public Page page; public List<Slot> slots; }
public class Job
{
    public string face_of, id, status, stage, old, theme, rating, title, mode, sheet, error, warn, phase, batch, kind, prompt, common, negative_how, negative_own, model, shape, scene, light, shot, garment, clothing, extras, intimate, look, style; public RefPick @ref; public Duo duo; public List<Duo> group;
    public double? part; public int? w, h; public long? seed; public double[] step; public int? rev; public int frame;
    public string quality, auto; public double? seconds; public double left; public int place, redoing; public bool redo, better;
    public Pose pose; public bool own_face, held, retry, whole; public bool Live => status == "waiting" || status == "working";
    public bool Draft => status == "review";
    public bool Done => status == "done";
}
public class State { public Dictionary<string, int> tags; public bool notify = true, updates = true, paused; public double until, left; public List<KeptNow> saved; public int fetch = -1; public string engine, model; public string face; public bool clothes; public bool ready, review, preview, crop, play; public List<Job> jobs; }
public class PromptInfo { public Duo duo; public List<Duo> group; public string prompt, common, negative_how, negative_own, source, model, shape, scene, light, shot, style, extras, skin_tone, undertone, bust_size; public long? seed; public Pose pose; }
public class Person { public string name, theme, job; public bool man; }
public class Sifted { public List<string> names; public Dictionary<string, string> home; }
public class MixInfo { public bool locked; public string intimate, clothes, clothes_f, clothes_job; public string prompt, common, outfit, scene, label, skin_tone, undertone, bust_size; public bool own, lent; public List<Person> outfits; }
public class Moved { public string f, now; }
public class Rated2 { public string name; public List<Moved> moved; }
public class Rated { public List<Moved> moved; public List<string> left; }
public class Halted { public int stopped; }
public class Given { public string folder; public int pictures, people; }
public class Switched { public bool on; }
public class Saved { public string f, note, card; }
public class Painted { public string image; }
public class Kept { public string kept; }
public class Started { public List<string> jobs; }
public class LibRow { public string id, name, path; public int pictures, people; }
public class LibList { public string open; public List<LibRow> items; }
public class NegativeInfo { public string text, standard; }
public class Named { public string name, look; public List<string> ratings, names; public string template; }
public class TagRow { public string tag; public long n; }
public class FolderRow { public string name, path, about; public int files; }
public class ExportFile { public string file; public double w, h; }
public class Exported { public List<ExportFile> files; public List<string> notes; public string folder, size_note; public Page page; }
public class Det { public string id = "", name = "", model = "", prompt = "", avoid = "lowres, worst quality, bad anatomy"; public bool built_in, on = true, own = true; public double amount = .4, confidence = .4, room = 3, size = 512; public Det Copy() => (Det)MemberwiseClone(); }
public class DetList { public List<Det> items, defaults; public List<string> files; }
public class Detector { public string model; public List<string> files; }

static class Api
{
    public static readonly string Root = "http://127.0.0.1:" + (Environment.GetEnvironmentVariable("STUDIO_PORT") ?? "8170");
    static readonly HttpClient http = new HttpClient { BaseAddress = new Uri(Root), Timeout = TimeSpan.FromMinutes(10) };
    static Api() { http.DefaultRequestHeaders.Add("X-Studio", "1"); System.Net.ServicePointManager.DefaultConnectionLimit = 12; }
    public static JavaScriptSerializer Js => new JavaScriptSerializer { MaxJsonLength = int.MaxValue, RecursionLimit = 40 };
    public static string Enc(string s) => Uri.EscapeDataString(s ?? "");
    public static Task<T> Get<T>(string path) => Send<T>("GET", path, null);
    public static Task<T> Post<T>(string path, object body = null) => Send<T>("POST", path, body ?? new { });
    public static Task Do(string path, object body = null, string method = "POST") => Send<object>(method, path, body ?? new { });
    public static Task<T> Send<T>(string method, string path, object body) => Task.Run(async () =>
    {
        var m = new HttpRequestMessage(new HttpMethod(method), path);
        if (body is Stream s) m.Content = new StreamContent(s);
        else if (body != null) m.Content = new StringContent(Js.Serialize(body), Encoding.UTF8, "application/json");
        HttpResponseMessage r;
        try { r = await http.SendAsync(m); }
        catch (Exception e) when (e is HttpRequestException || e is TaskCanceledException) { throw new Problem("The app stopped answering. Close the window and start SpaceLemon Studio again."); }
        var text = await r.Content.ReadAsStringAsync();
        if (r.IsSuccessStatusCode) return Js.Deserialize<T>(text);
        object why = null;
        try { (Js.DeserializeObject(text) as Dictionary<string, object>)?.TryGetValue("problem", out why); } catch (Exception) { }
        throw new Problem(why as string ?? "Something went wrong. Look in data\\logs\\app.log.");
    });
    public static Task<byte[]> Bytes(string url) => http.GetByteArrayAsync(url);
}

/// Buttons with one of these texts show an icon. The text becomes the tooltip, and the main button of a form keeps it beside the icon.
/// The icons come with Windows, in the font Segoe MDL2 Assets
static class Glyph
{
    static readonly Dictionary<string, string> all = new Dictionary<string, string>();
    static void Add(string code, params string[] texts) { foreach (var t in texts) all[t] = ((char)Convert.ToInt32(code, 16)).ToString(); }
    /// What a button does, for buttons that do not say it themselves
    static readonly Dictionary<string, string> tells = new Dictionary<string, string>();
    static void Tell(string text, string what) => tells[text] = what;
    static Glyph()
    {
        Tell("Add detailer", "Adds a detailer of your own, with its detector file and settings");
        Tell("Add a file", "Copies a detector file (.pt) into the folder of the detailers");
        Tell("Open folder", "Opens the folder in Windows");
        Tell("Close", "Closes this");
        Tell("Cancel", "Closes this without changing anything");
        Tell("Save", "Keeps your changes");
        Tell("Back to standard", "Puts the standard settings of this detailer back");
        Tell("Remove", "Takes this detailer off the list. Its detector file stays");
        Tell("Crop to the box", "Keeps what is inside the box and cuts off the rest. Undo brings it back");
        Tell("Cancel crop", "Takes the box away without cropping");
        Tell("Undo", "Takes back your last change");
        Tell("Redo", "Does the change again that you took back");
        Tell("Use this", "Puts this version into the picture");
        Tell("Try again", "Makes it again, with another seed");
        Tell("Discard", "Throws this one away. Your characters stay as they are");
        Tell("Remove background", "Takes away the background in the marked part. Undo brings it back");
        Tell("Redraw", "Redraws only the marked part");
        Add("E8D4", "Character card"); Add("E8F4", "Change outfit"); Add("E8FA", "Add a second character"); Add("E8AB", "Choose somebody else"); Add("E711", "No second character"); Add("E70F", "Change the words"); Add("E74E", "Save card");
        Tell("Undo removal", "Brings back what Remove background or Clean the hair took away");
        Tell("Erase marked", "Makes the marked part transparent. Key: Delete"); Tell("Paint marked", "Fills the marked part with the paint colour");
        Tell("Save all", "Saves every finished picture and animation here to Characters, and clears them from this page"); Tell("Close saved", "Takes the saved pictures off this page. They stay in Characters"); Tell("Close", "Takes it off this page. It stays in Characters");
        Tell("Regenerate selected", "Draws the selected pictures again at once, with their own prompt and a new seed. The old ones stay until you replace them");
        Tell("Make wallpapers", "Opens the Wallpaper tab with the selected pictures chosen"); Add("E902", "Put together in one picture"); Tell("Put together in one picture", "All selected characters together in one scene or wallpaper. Select 2 to 12 pictures"); Tell("Other size", "Draws the scene further, for a wider or taller screen. This wallpaper stays as it is");
        Add("E70F", "Edit theme"); Add("E7B3", "Edit rating"); Add("E8C8", "Duplicate"); Add("E8D2", "Prompts"); Add("E74D", "Remove theme", "Remove rating"); Add("E777", "Start again");
        Add("E790", "Paint marked"); Add("E75C", "Erase marked"); Add("E7A7", "Undo removal"); Add("E78C", "Save all"); Add("E711", "Close", "Close saved"); Add("E72C", "Regenerate selected"); Add("E91B", "Make wallpapers"); Add("E740", "Other size"); Add("F272", "Magic wand");
        Tell("Clear marks", "Takes your marks away. The picture stays as it is");
        Tell("Save the draft", "Puts the edited picture back in its draft, ready to finish");
        Tell("Save the picture", "Puts the edited picture back with the new characters in Create");
        Tell("Save and put on the sheet", "Saves a new version in Characters and puts it on the sheet");
        Tell("Save to Characters only", "Saves a new version in Characters. The sheet stays as it is");
        Tell("Save as a new version", "Saves it beside the old picture. You keep both");
        Tell("OK", "Goes on");
        Tell("This character", "Takes the pose of the character you are working on");
        Tell("Mirror", "Swaps left and right");
        Tell("Fit to page", "Makes the pose as large as the page allows");
        Tell("Remove a saved pose", "Takes one of your own poses out of the pose library");
        Tell("Use this pose", "The new pictures stand like this");
        Tell("Put on a character sheet", "Puts the selected pictures on a new sheet or one you already have");
        Tell("Select all shown", "Selects every picture that the filters show");
        Tell("Clear selection", "Nothing is selected any more. The pictures stay");
        Tell("Delete picture", "Only this picture. It asks first, and you can get it back"); Tell("Delete character", "This character with all their pictures. It asks first, and you can get them back"); Tell("Delete selected", "The ticked pictures or characters. It asks first, and you can get them back. The Delete key does the same");
        Tell("All of these", "Ticks all characters in this list");
        Tell("None of these", "Unticks all characters in this list");
        Tell("All", "Ticks everything");
        Tell("None", "Unticks everything");
        Tell("All themes", "Ticks every theme");
        Tell("No themes", "Unticks every theme");
        Tell("Finish all", "Adds detail to every draft, enlarges it and removes the background");
        Tell("Finish ticked", "Adds detail to the ticked drafts, enlarges them and removes the background");
        Tell("Finish", "Adds detail, enlarges it and removes the background");
        Tell("Discard ticked", "Throws the ticked drafts away");
        Tell("Save to Characters", "Keeps this character. You find it in Characters");
        Tell("Save and remove old", "Saves the new one and moves the old picture to Removed pictures");
        Tell("Continue", "Puts the pictures on this sheet");
        Tell("Make sheet", "Makes the sheet and fills it with these characters");
        Tell("New sheet", "Makes a character sheet, for printing or for stickers");
        Tell("Export for Cricut", "Makes print and cut files for Cricut Design Space");
        Tell("Export", "Saves the files in a folder");
        Tell("Remove page", "Takes this page off the sheet. Your characters are kept");
        Tell("Add page", "Adds an empty page at the end");
        Tell("Delete sheet", "Deletes this sheet. Your characters are kept");
        Tell("Back", "Back to the character on this place");
        Tell("Use another character", "Puts another saved character on this place");
        Tell("Put the logo here", "Puts your shop logo on this place");
        Tell("Empty this place", "Takes the character off this place. It stays in Characters");
        Tell("Open", "Opens this library");
        Tell("Is open", "This library is open now");
        Tell("Rename", "Gives this library another name. Its folder stays the same");
        Tell("Show folder", "Opens the folder of this library in Windows");
        Tell("New library", "Makes a library with its own pictures, sheets and characters, and opens it");
        Tell("Stop", "Stops making this one");
        Tell("Retry", "Does the preview look wrong? Stops this one and starts it again at once, with a new seed");
        Tell("Animate", "Brings the character to life: a short animation");
        Tell("Engine is starting", "The engine that draws is starting. This takes about half a minute");
        Tell("Save animation", "Keeps the animation beside its picture, so it plays in Characters");
        Tell("Load my template", "Fills in the look you saved as your template");
        Tell("Load standard template", "Replaces the text with the template that came with the app");
        Tell("Create theme", "Makes the theme, ready for new characters");
        Tell("Keep only the old one", "Throws the new versions away");
        Tell("Use the new one", "The old one stays in Characters");
        Tell("Generate", "Draws the characters");
        Tell("Generate new version", "Draws this character again with this prompt");
        Tell("Show old", "Hold it down to see the old picture");
        Add("E734", "Add to favourites"); Add("E735", "Remove from favourites");
        Add("E8AC", "Rename character"); Add("E8F8", "Delete character"); Add("E70F", "Edit", "Edit this picture", "Change"); Add("E72C", "Regenerate", "Retry", "Regenerate ticked", "Try again", "\u21bb", "Redraw"); Add("E74D", "Discard", "Discard ticked", "Discard all", "Delete picture", "Delete selected", "Delete sheet", "Remove page", "Remove", "Remove a saved pose");
        Add("E711", "Take off the page", "Empty this place", "Take off the list", "No pose", "Cancel crop"); Add("E71A", "Stop", "Stop all"); Add("E77B", "Save pose", "Set a pose", "Show one per character", "Characters"); Add("EDE1", "Export", "Export character", "Export for Cricut"); Add("E76E", "New face", "Use this face", "This is the face");
        Add("E8B1", "Another", "Random", "Random names", "Pick at random"); Add("E838", "Open folder", "Show folder", "Prompts folder", "Folders"); Add("E713", "Manage libraries"); Add("E710", "Add", "New library", "New sheet", "Add page", "Add detailer", "Create new version");
        Add("E8E5", "Add a file"); Add("E8C8", "Copy"); Add("E896", "Set up models"); Add("E72C", "Check again"); Add("E894", "Clear filters", "Clear marks"); Add("E8E6", "Clear selection", "None", "None of these", "No themes"); Add("E8B3", "Select all shown", "All", "All of these", "All themes"); Add("E8B9", "Show all pictures"); Add("E72B", "All characters", "Back");
        Add("E7C3", "Put on a character sheet", "Make sheet"); Add("E7A7", "Undo"); Add("E7A6", "Redo"); Add("E749", "Print", "Test print"); Add("E7AD", "Portrait", "Landscape"); Add("E8C8", "Fill"); Add("E8AB", "Use another character", "Mirror"); Add("E734", "Put the logo here");
        Add("E74E", "Save as my template", "Save to Characters", "Save", "Save as a new version", "Save the draft", "Save the picture"); Add("E896", "Load my template", "Import prompts"); Add("E8A5", "Load standard template"); Add("E777", "Reset", "Back to standard"); Add("E8AC", "Rename"); Add("E8F4", "Add a folder..."); Add("E9A6", "Fit to page");
        Add("E8B2", "Animate", "Animate again"); Add("E768", "Play animations"); Add("E8D8", "Remove animation"); Add("E74E", "Save animation", "Save as preset"); Add("E897", "Help"); Add("E946", "About"); Add("E7A8", "Crop to the box", "Crop", "Allow cropping"); Add("E73E", "Finish", "Finish all", "Finish ticked", "Use this", "Use this pose"); Add("E893", "Finish the others"); Add("E945", "Generate"); Add("E7B3", "Review drafts"); Add("E7F4", "Live preview");
        Add("E7E6", "Mark"); Add("E75C", "Erase"); Add("E8E6", "Unmark"); Add("E81C", "Restore"); Add("E8EC", "Change tags"); Add("E9E9", "Movements and quality"); Add("E76E", "New face"); Add("E8AB", "Save and remove old"); Add("E8DA", "Show in folder"); Add("E771", "Paint", "Create"); Add("EB9F", "Scene"); Add("EF3C", "Pick colour"); Add("E7C2", "Move"); Add("F0E2", "Sheets"); Add("E8F1", "Characters", "Show in library"); Add("E719", "Outfits"); Add("E74E", "Save outfit"); Add("E8B1", "Invent an outfit", "Random look", "Random pose", "Random action", "Random special attributes", "Random intimate details"); Add("E74D", "Remove outfit"); Add("E8B7", "A picture file"); Add("E711", "No reference"); Add("E8EC", "Read the tags"); Add("E9E9", "Detailers"); Add("E91B", "Wallpaper", "Make a wallpaper"); Add("E9F5", "Advanced"); Add("E74E", "Save wallpaper"); Add("E74D", "Remove wallpaper"); Add("E838", "Show in folder", "Show file"); Add("E8A7", "Open in Create");
        Tell("Save wallpaper", "Keeps it in the wallpapers folder");
        Tell("Put back", "They go back to where they were"); Tell("Delete for good", "Deletes the ticked pictures from this computer. It asks first");
        Add("E74E", "Backup and storage"); Add("E777", "Removed pictures"); Add("E8B7", "Collections"); Add("E89A", "Compare"); Add("E768", "Go on"); Add("E769", "Pause"); Add("E74A", "Move up"); Add("E74B", "Move down"); Add("E898", "Move to the top"); Add("E71D", "Animations last"); Add("E714", "Export as video"); Add("E74D", "Delete for good", "Delete collection", "Clear space", "Clear file"); Add("E72C", "Make this movement again"); Add("E710", "New collection"); Add("E738", "Take out of the collection"); Add("E74D", "Remove variation"); Add("E896", "Update");
    }
    public static bool Has(string text) => text != null && all.ContainsKey(text.StartsWith("Fill ") ? "Fill" : text);
    /// Only the icon
    public static TextBlock Of(string text, double size = 15) { var t = Plain(text, size); TextOptions.SetTextRenderingMode(t, TextRenderingMode.Grayscale); return t; } // otherwise thin lines get coloured edges
    static TextBlock Plain(string text, double size) => new TextBlock { Text = all[text.StartsWith("Fill ") ? "Fill" : text], FontFamily = new FontFamily("Segoe MDL2 Assets"), FontSize = size, Height = 19, LineHeight = 19, LineStackingStrategy = LineStackingStrategy.BlockLineHeight, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
    /// The icon with its text
    public static StackPanel With(string text, Brush colour = null)
    {
        var i = Of(text); i.Margin = new Thickness(0, 0, 7, 0); var t = new TextBlock { Text = text, VerticalAlignment = VerticalAlignment.Center }; if (colour != null) i.Foreground = t.Foreground = colour;
        return new StackPanel { Orientation = Orientation.Horizontal, Children = { i, t } };
    }
    /// The name of the button, and under it what it does
    public static object Tip(string text, string more)
    {
        if (text == "\u21bb") return more; var p = new StackPanel { MaxWidth = 340 }; p.Children.Add(new TextBlock { Text = text, FontWeight = FontWeights.SemiBold }); if (!string.IsNullOrEmpty(more)) p.Children.Add(new TextBlock { Text = more, TextWrapping = TextWrapping.Wrap }); return p;
    }
    public static void Dress(Button b, string style, string tip)
    {
        if (!(b.Content is string s)) return; if (tip == null && tells.TryGetValue(s, out var said)) tip = said; b.ToolTip = tip; ToolTipService.SetShowOnDisabled(b, true); if (!Has(s)) return; bool words = style == "main"; AutomationProperties.SetName(b, s);
        if (words) b.Content = With(s); else { b.Content = Of(s); b.Width = 40; b.Height = 33; b.Padding = new Thickness(0); b.ToolTip = Tip(s, tip); }
        ToolTipService.SetShowOnDisabled(b, true); ToolTipService.SetInitialShowDelay(b, 250);
    }
}

static class Pics
{
    static readonly Dictionary<string, LinkedListNode<(string key, BitmapSource pic, long size)>> have = new Dictionary<string, LinkedListNode<(string, BitmapSource, long)>>();
    static readonly LinkedList<(string key, BitmapSource pic, long size)> order = new LinkedList<(string, BitmapSource, long)>();
    static readonly SemaphoreSlim gate = new SemaphoreSlim(6);
    static long total;

    public static BitmapSource Decode(byte[] data, int width)
    {
        var b = new BitmapImage();
        b.BeginInit(); b.CacheOption = BitmapCacheOption.OnLoad; b.CreateOptions = BitmapCreateOptions.IgnoreColorProfile; b.StreamSource = new MemoryStream(data);
        if (width > 0) b.DecodePixelWidth = width;
        b.EndInit(); b.Freeze();
        return b;
    }
    /// Another library can have a picture with the same address
    public static void Forget() { have.Clear(); order.Clear(); total = 0; }
    static BitmapSource Cached(string key)
    {
        if (!have.TryGetValue(key, out var n)) return null;
        order.Remove(n); order.AddFirst(n);
        return n.Value.pic;
    }
    static void Keep(string key, BitmapSource p)
    {
        if (have.ContainsKey(key)) return;
        long size = 4L * p.PixelWidth * p.PixelHeight;
        have[key] = order.AddFirst((key, p, size)); total += size;
        while (total > 260_000_000 && order.Count > 1) { var last = order.Last; order.RemoveLast(); have.Remove(last.Value.key); total -= last.Value.size; }
    }
    /// A picture that appears when it is loaded. width: the size to decode to, 0 = full size.
    public static Image Show(string url, int width = 0, double height = double.NaN, string name = "")
    {
        var im = new Image { Stretch = Stretch.Uniform, Height = height };
        RenderOptions.SetBitmapScalingMode(im, BitmapScalingMode.HighQuality);
        AutomationProperties.SetName(im, name);
        Fill(im, url, width);
        return im;
    }
    public static async void Fill(Image im, string url, int width)
    {
        string key = width + "|" + url;
        im.Tag = key;
        if (Cached(key) is BitmapSource ready) { im.Source = ready; return; }
        await Dispatcher.Yield(DispatcherPriority.Background);
        await gate.WaitAsync();
        try
        {
            if (!im.IsLoaded) { RoutedEventHandler again = null; again = (s, e) => { im.Loaded -= again; if (im.Source == null && (string)im.Tag == key) Fill(im, url, width); }; im.Loaded += again; return; }
            var p = Cached(key) ?? await Task.Run(async () => Decode(await Api.Bytes(url), width));
            Keep(key, p);
            if ((string)im.Tag == key) { bool first = im.Source == null; im.Source = p; if (first) Glide.Fade(im); }
        }
        catch (Exception e) when (e is HttpRequestException || e is TaskCanceledException || e is NotSupportedException || e is IOException || e is FileFormatException) { im.ToolTip = "The picture could not be loaded."; }
        finally { gate.Release(); }
    }
}

/// Animations: plays the drawings of a strip in an ordinary picture. All of them follow one clock
static class Film
{
    class Reel { public BitmapSource[] pics; public double fps; }
    class Player { public Image im; public Reel reel; public bool seen; public DateTime since = DateTime.Now; public double from = clock.Elapsed.TotalSeconds; }
    static readonly Dictionary<string, Reel> have = new Dictionary<string, Reel>(); static readonly List<string> order = new List<string>(); static readonly List<Player> on = new List<Player>(); static readonly SemaphoreSlim gate = new SemaphoreSlim(2);
    static readonly System.Diagnostics.Stopwatch clock = System.Diagnostics.Stopwatch.StartNew(); static readonly DispatcherTimer timer = new DispatcherTimer(DispatcherPriority.Render) { Interval = TimeSpan.FromMilliseconds(25) };
    static Film() { timer.Tick += (s, e) => Turn(); }
    public static int Playing => on.Count;
    public static void Forget() { have.Clear(); order.Clear(); }
    static void Turn()
    {
        foreach (var p in on.ToList())
        {
            if (p.im.IsLoaded) p.seen = true; else if (p.seen || (DateTime.Now - p.since).TotalSeconds > 10) { on.Remove(p); continue; }
            if (!p.im.IsVisible) continue; var now = p.reel.pics[(int)((clock.Elapsed.TotalSeconds - p.from) * p.reel.fps) % p.reel.pics.Length]; if (p.im.Source != now) p.im.Source = now;
        }
        if (on.Count == 0) timer.Stop();
    }
    public static void Stop(Image im) { on.RemoveAll(p => p.im == im); wanted.Remove(im); }
    static readonly Dictionary<Image, string> wanted = new Dictionary<Image, string>();
    /// Plays only while the mouse is over it, from the start, and shows the picture again after that
    public static void Hover(UIElement over, Image im, string which)
    {
        ImageSource still = null;
        over.MouseEnter += (s, e) => { if (im.Source == null) return; still = im.Source; Play(im, which); };
        over.MouseLeave += (s, e) => { Stop(im); if (still != null) im.Source = still; still = null; };
    }
    /// The small sign on a thumbnail that has an animation
    public static FrameworkElement Mark()
    {
        var sign = Glyph.Of("Play animations", 11); sign.Foreground = U.Brush("lemon"); sign.VerticalAlignment = VerticalAlignment.Center; sign.HorizontalAlignment = HorizontalAlignment.Center;
        var mark = new Border { Background = new SolidColorBrush(Color.FromArgb(215, 26, 22, 40)), CornerRadius = new CornerRadius(11), Width = 22, Height = 22, Child = sign, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Bottom, Margin = new Thickness(0, 0, 0, 22), IsHitTestVisible = false };
        AutomationProperties.SetName(mark, "Has an animation"); return mark;
    }
    /// which: f=... or job=..., with h= the height or head
    public static async void Play(Image im, string which)
    {
        wanted[im] = which;
        try
        {
            if (!have.TryGetValue(which, out var reel))
            {
                await Dispatcher.Yield(DispatcherPriority.Background); await gate.WaitAsync();
                try
                {
                    if (!have.TryGetValue(which, out reel))
                    {
                        if (!wanted.TryGetValue(im, out var still) || still != which) return;
                        var s = await Api.Get<StripInfo>("/api/strip?" + which); reel = await Task.Run(async () =>
                        {
                            var all = Pics.Decode(await Api.Bytes("/img/strip/" + s.key), 0); var pics = new BitmapSource[s.n];
                            for (int i = 0; i < s.n; i++) { pics[i] = new CroppedBitmap(all, new Int32Rect(i % s.cols * s.w, i / s.cols * s.h, s.w, s.h)); pics[i].Freeze(); }
                            return new Reel { pics = s.order == null ? pics : s.order.Select(i => pics[i]).ToArray(), fps = s.fps };
                        });
                        have[which] = reel; order.Add(which); if (order.Count > 40) { have.Remove(order[0]); order.RemoveAt(0); }
                    }
                }
                finally { gate.Release(); }
            }
            if (!wanted.TryGetValue(im, out var now) || now != which) return; on.RemoveAll(p => p.im == im); on.Add(new Player { im = im, reel = reel }); if (!timer.IsEnabled) timer.Start();
        }
        catch (Exception e) when (e is Problem || e is HttpRequestException || e is TaskCanceledException || e is NotSupportedException || e is IOException || e is FileFormatException) { /* the picture itself is shown */ }
        finally { if (wanted.TryGetValue(im, out var w) && w == which) wanted.Remove(im); }
    }
}

static class U
{
    public static Brush Brush(string key) => (Brush)Application.Current.Resources[key];
    public static string N(double v) => Math.Round(v, 2).ToString(CultureInfo.InvariantCulture);
    public static double Read(string text, string what, double min, double max)
    {
        if (!double.TryParse((text ?? "").Trim().Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) || v < min || v > max) throw new Problem($"{what}: give a number from {N(min)} to {N(max)}.");
        return v;
    }
    /// Runs work started by a click. A problem is shown, never swallowed.
    public static async void Run(Func<Task> work)
    {
        try { await work(); }
        catch (Problem e) { Studio.Me.Toast(e.Message); }
        catch (Exception e) { Program.Log(e); Studio.Me.Toast("Something went wrong: " + e.Message); }
    }
    public static void Run(Action work) => Run(() => { work(); return Task.CompletedTask; });

    static IEnumerable<UIElement> Flat(object[] kids)
    {
        foreach (var k in kids)
            if (k is UIElement e) yield return e;
            else if (k is string s) yield return T(s);
            else if (k is IEnumerable list) foreach (var x in Flat(list.Cast<object>().ToArray())) yield return x;
    }
    public static TextBlock T(string text, string colour = "text", double size = 14, bool bold = false) => new TextBlock { Text = text, Foreground = Brush(colour), FontSize = size, FontWeight = bold ? FontWeights.SemiBold : FontWeights.Normal, TextWrapping = TextWrapping.Wrap, VerticalAlignment = VerticalAlignment.Center };
    /// The letters of the window: those of Windows 11, or the ones before. Titles have their own cut
    public static readonly FontFamily Face = new FontFamily("Segoe UI Variable Text, Segoe UI"), Title = new FontFamily("Segoe UI Variable Display, Segoe UI");
    /// Prompts: a little larger, with room between the lines
    public const double PromptSize = 15, PromptLine = 23;
    public static TextBlock Prompt(string t, string colour = "text") { var e = T(t, colour, PromptSize); e.LineHeight = PromptLine; return e; }
    public static TextBlock H2(string t) { var e = T(t, "text", 18, true); e.FontFamily = Title; e.MinHeight = 33; e.Padding = new Thickness(0, 4, 0, 4); e.VerticalAlignment = VerticalAlignment.Top; return e; }
    public static TextBlock H3(string t) { var e = T(t, "text", 14, true); e.Margin = new Thickness(0, 8, 0, 0); return e; }
    public static TextBlock Soft(string t) => T(t, "soft", 13);
    public static Border Note(object inside, string colour = "text") => new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Padding = new Thickness(12, 9, 12, 9), Child = inside is string s ? T(s, colour) : (UIElement)inside };

    public static StackPanel Col(double gap, params object[] kids)
    {
        var p = new StackPanel();
        foreach (var e in Flat(kids)) { if (p.Children.Count > 0 && e is FrameworkElement f) f.Margin = new Thickness(f.Margin.Left, f.Margin.Top + gap, f.Margin.Right, f.Margin.Bottom); p.Children.Add(e); }
        return p;
    }
    public static StackPanel Col(params object[] kids) => Col(8, kids);
    /// Next to each other, going to a new line when there is no room
    public static WrapPanel Bar(params object[] kids)
    {
        var p = new WrapPanel { Margin = new Thickness(0, 0, 0, -8) };
        foreach (var e in Flat(kids)) { if (e is FrameworkElement f) { f.Margin = new Thickness(f.Margin.Left, 0, 8, 8); f.VerticalAlignment = VerticalAlignment.Center; } p.Children.Add(e); }
        return p;
    }
    /// Columns of equal width
    public static Grid Row(params object[] kids)
    {
        var g = new Grid(); var all = Flat(kids).ToList(); int n = all.Count; // the gaps are shared out, so all are equally wide
        for (int i = 0; i < n; i++) { g.ColumnDefinitions.Add(new ColumnDefinition()); if (n > 1 && all[i] is FrameworkElement f) f.Margin = new Thickness(8.0 * i / n, 0, 8.0 * (n - 1 - i) / n, 0); Grid.SetColumn(all[i], i); g.Children.Add(all[i]); }
        return g;
    }
    /// The first takes the room that is left
    public static DockPanel Join(UIElement wide, params UIElement[] rest)
    {
        var d = new DockPanel();
        foreach (var e in rest.Reverse()) { DockPanel.SetDock(e, Dock.Right); ((FrameworkElement)e).Margin = new Thickness(7, 0, 0, 0); d.Children.Add(e); }
        d.Children.Add(wide);
        return d;
    }
    /// 1 picture, 2 pictures
    public static string Many(int n, string what, string more = null) => $"{n:N0} {(n == 1 ? what : more ?? what + "s")}";
    /// A label; with a tip it gets a small i, and the tip shows when the mouse is on it
    public static FrameworkElement Label(string text, string tip = null)
    {
        var t = Soft(text); if (tip == null) return t;
        t.Inlines.Add(new System.Windows.Documents.Run("  \u24d8") { Foreground = Brush("lemon") }); var p = new Border { Background = Brushes.Transparent, HorizontalAlignment = HorizontalAlignment.Left, Child = t, ToolTip = new ToolTip { Content = new TextBlock { Text = tip, TextWrapping = TextWrapping.Wrap, MaxWidth = 340 } } };
        ToolTipService.SetInitialShowDelay(p, 150); ToolTipService.SetShowDuration(p, 60000); return p;
    }
    /// Wide enough for the longest of these texts, so it stays the same size when the text changes
    public static E Fit<E>(E e, params string[] texts) where E : FrameworkElement
    {
        double w = 0; foreach (var x in texts) { var t = new TextBlock { Text = x, FontFamily = Studio.Me.FontFamily, FontSize = 14, FontWeight = FontWeights.SemiBold }; t.Measure(new Size(9999, 99)); w = Math.Max(w, t.DesiredSize.Width); }
        if (e is Button i && i.Content is TextBlock) return e;  // an icon has its own size
        e.Width = Math.Ceiling(w) + (e is Button b ? b.Content is StackPanel ? 48 : 26 : 4); return e;
    }
    /// A list with a small picture beside it. The place for the picture is always there, so the list keeps its width
    public static FrameworkElement Beside(FrameworkElement pick, FrameworkElement pic)
    {
        var box = new Border { Width = 44, Height = 40, Margin = new Thickness(8, 0, 0, 0), CornerRadius = new CornerRadius(7), Child = pic }; if (pic == null) { box.BorderBrush = Brush("line"); box.BorderThickness = new Thickness(1); }
        DockPanel.SetDock(box, Dock.Right); pick.VerticalAlignment = VerticalAlignment.Center; return new DockPanel { Children = { box, pick } };
    }
    /// A label with its control beside it, for a tidy list of options
    public static FrameworkElement Line(string label, FrameworkElement e, string tip = null)
    {
        var g = new Grid { MinHeight = 34 }; g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(98) }); g.ColumnDefinitions.Add(new ColumnDefinition());
        var t = Label(label, tip); t.VerticalAlignment = VerticalAlignment.Center; e.VerticalAlignment = VerticalAlignment.Center; Grid.SetColumn(e, 1); g.Children.Add(t); g.Children.Add(e); return g;
    }
    public static FrameworkElement Field(string label, FrameworkElement e, string tip = null) { AutomationProperties.SetName(e is DockPanel d ? d.Children[d.Children.Count - 1] : e, label); return Col(3, Label(label, tip), e); }

    public static Button B(object text, Func<Task> click, string style = "", string tip = null, bool on = true)
    {
        var b = new Button { Content = text, IsEnabled = on, ToolTip = tip };
        if (style != "") b.Style = (Style)Application.Current.Resources[style]; Glyph.Dress(b, style, tip);
        b.Click += (s, e) => Run(async () => { b.IsEnabled = false; try { await click(); } finally { b.IsEnabled = on; } });
        return b;
    }
    public static Button B(object text, Action click, string style = "", string tip = null, bool on = true)
    {
        var b = new Button { Content = text, IsEnabled = on, ToolTip = tip };
        if (style != "") b.Style = (Style)Application.Current.Resources[style]; Glyph.Dress(b, style, tip);
        b.Click += (s, e) => Run(click);
        return b;
    }
    public static TextBox Box(string value, Action<string> changed, string hint = "", int limit = 0)
    {
        var t = new TextBox { Text = value ?? "", Tag = hint, MaxLength = limit };
        t.TextChanged += (s, e) => changed(t.Text);
        return t;
    }
    /// A box that reports only when the person is done: on Enter or when leaving it
    public static TextBox Late(string value, Action<string> changed)
    {
        var t = new TextBox { Text = value ?? "" }; string was = t.Text;
        void done() { if (t.Text == was) return; was = t.Text; changed(t.Text); }
        t.LostKeyboardFocus += (s, e) => done();
        t.KeyDown += (s, e) => { if (e.Key == Key.Enter) done(); };
        return t;
    }
    public static TextBox Area(string value, int rows, Action<string> changed, string hint = "", bool tags = true)
    {
        var t = Box(value, changed, hint);
        t.AcceptsReturn = true; t.TextWrapping = TextWrapping.Wrap; t.VerticalContentAlignment = VerticalAlignment.Top; t.VerticalScrollBarVisibility = ScrollBarVisibility.Auto;
        t.FontSize = PromptSize; TextBlock.SetLineHeight(t, PromptLine); t.Padding = new Thickness(9, 7, 9, 7); t.MinHeight = rows * PromptLine + 18; t.MaxHeight = Math.Max(PromptLine * 16 + 18, t.MinHeight); // grows with the text
        if (tags) TagHelp.Attach(t); // suggests booru tags while typing
        return t;
    }
    /// The round picture for nobody yet: somebody without a face
    public static FrameworkElement Nobody(double size)
    {
        var c = new Canvas { Width = 100, Height = 100 }; void part(string shape, string colour) => c.Children.Add(new System.Windows.Shapes.Path { Data = Geometry.Parse(shape), Fill = new SolidColorBrush((Color)ColorConverter.ConvertFromString(colour)) });
        part("M50,13 C25,13 20,33 21,52 C21,66 18,74 13,81 C30,86 70,86 87,81 C82,74 79,66 79,52 C80,33 75,13 50,13 Z", "#2B2145"); // the hair at the back
        part("M8,104 C10,86 26,80 42,77 L58,77 C74,80 90,86 92,104 Z", "#8D7CC9"); // shoulders
        part("M42,60 L58,60 L58,77 C56,84 44,84 42,77 Z", "#C9C0E6"); // neck
        part("M32,42 C32,58 40,69 50,72 C60,69 68,58 68,42 C68,24 32,24 32,42 Z", "#E6E0F7"); // face
        part("M29,50 C27,28 38,17 51,17 C65,17 73,28 71,50 C67,46 64,40 63,33 C58,40 51,42 45,33 C43,41 37,46 29,50 Z", "#3B2F5F"); // fringe
        return new Grid { Width = size, Height = size, Clip = new EllipseGeometry(new Rect(0, 0, size, size)), Background = Brush("mat"), VerticalAlignment = VerticalAlignment.Center, Children = { new Viewbox { Child = c } } };
    }
    /// A round headshot. url: null = no picture yet, then the first letter of the name
    public static FrameworkElement Head(string url, string name, double size)
    {
        var g = new Grid { Width = size, Height = size, Clip = new EllipseGeometry(new Rect(0, 0, size, size)), Background = Brush("mat"), VerticalAlignment = VerticalAlignment.Center };
        if (string.IsNullOrEmpty(url)) g.Children.Add(new TextBlock { Text = name.Length > 0 ? name.Substring(0, 1) : "", FontSize = size * .45, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center }); else g.Children.Add(Pics.Show(url, 96));
        return g;
    }
    /// A tick box with a headshot and a name
    public static CheckBox HeadTick(string url, string name, bool value, Action<bool> changed)
    {
        var t = T(name); t.VerticalAlignment = VerticalAlignment.Center; var h = Head(url, name, 30); h.Margin = new Thickness(0, 0, 7, 0); var c = Tick(new DockPanel { Children = { h, t } }, value, changed); c.VerticalContentAlignment = VerticalAlignment.Center; AutomationProperties.SetName(c, name); return c;
    }
    /// An icon that is on or off: lemon with a line under it when it is on
    public static CheckBox IconTick(string text, string tip, Action<bool> changed)
    {
        var c = Tick(Glyph.Of(text, 16), false, changed); c.Style = (Style)Application.Current.Resources["switch"]; c.ToolTip = Glyph.Tip(text, tip); ToolTipService.SetInitialShowDelay(c, 250); AutomationProperties.SetName(c, text); return c;
    }
    public static CheckBox Tick(object text, bool value, Action<bool> changed, string tip = null)
    {
        var c = new CheckBox { Content = text is string s ? T(s) : text, IsChecked = value, ToolTip = tip };
        if (text is string n) AutomationProperties.SetName(c, n);
        c.Click += (s, e) => Run(() => changed(c.IsChecked == true));
        return c;
    }
    public class Choice { public string Value, Text, Head; public override string ToString() => Text; }
    public static ComboBox Pick(IEnumerable<(string value, string text)> list, string value, Action<string> changed, string name = null, Func<string, string> head = null)
    {
        var rows = list.Select(x => new Choice { Value = x.value, Text = x.text, Head = head?.Invoke(x.value) }).ToList();
        var c = new ComboBox { ItemsSource = rows, SelectedItem = rows.FirstOrDefault(x => x.Value == value) }; if (head != null) c.ItemTemplate = new DataTemplate { VisualTree = new FrameworkElementFactory(typeof(ChoiceRow)) };
        if (name != null) AutomationProperties.SetName(c, name);
        c.SelectionChanged += (s, e) => { if (c.SelectedItem is Choice x) Run(() => changed(x.Value)); };
        c.PreviewMouseWheel += (s, e) => { if (c.IsDropDownOpen) return; e.Handled = true; (VisualTreeHelper.GetParent(c) as UIElement)?.RaiseEvent(new MouseWheelEventArgs(e.MouseDevice, e.Timestamp, e.Delta) { RoutedEvent = UIElement.MouseWheelEvent }); };  // the wheel scrolls the panel, it does not change the choice
        return c;
    }
    /// The name of a rating for people. Folders and files keep the short one
    public static string Rated(string r) => r == "sfw" ? "PG" : r == "nsfw" ? "PG13" : r == "nsfw+" ? "R" : r == "nsfw++" ? "18+" : r ?? "";
    public static IEnumerable<(string, string)> Same(IEnumerable<string> list) => list.Select(x => (x, Rated(x)));
    public static ScrollViewer Scroll(UIElement inside, double pad = 14) => new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Visible, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, Focusable = false, Content = new Border { Padding = new Thickness(pad), Child = inside, Background = Brushes.Transparent } };
    public static IEnumerable<DependencyObject> Under(DependencyObject e)
    {
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(e); i++) { var c = VisualTreeHelper.GetChild(e, i); yield return c; foreach (var x in Under(c)) yield return x; }
    }
}

/// Many cards in a grid. Only those in view exist, so a library of thousands stays quick.
class ChoiceRow : DockPanel
{
    public ChoiceRow()
    {
        Margin = new Thickness(0, -3, 0, -3);
        DataContextChanged += (s, e) => { Children.Clear(); if (!(DataContext is U.Choice c)) return; if (c.Head != null) { var h = U.Head(c.Head, c.Text, 26); h.Margin = new Thickness(0, 0, 8, 0); Children.Add(h); } Children.Add(new TextBlock { Text = c.Text, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, c.Head != null ? 0 : 3, 0, c.Head != null ? 0 : 3) }); };
    }
}

class VGrid : ScrollViewer
{
    const double Gap = 9;
    readonly Canvas canvas = new Canvas(); readonly double least, row; readonly Func<int, FrameworkElement> make; readonly Dictionary<int, FrameworkElement> live = new Dictionary<int, FrameworkElement>();
    int count, cols = 1; double cell;
    public VGrid(double least, double row, Func<int, FrameworkElement> make)
    {
        (this.least, this.row, this.make) = (least, row, make);
        VerticalScrollBarVisibility = ScrollBarVisibility.Visible; HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled; Focusable = false; Content = canvas; canvas.Background = Brushes.Transparent; canvas.VerticalAlignment = VerticalAlignment.Top;
        ScrollChanged += (s, e) => Place(e.ViewportWidthChange != 0);
    }
    const double Title = 34; List<(string name, int count)> groups; readonly List<FrameworkElement> titles = new List<FrameworkElement>();
    /// groups: a heading above so many of them, one group after the other. null = no headings
    public void Set(int n, bool top, List<(string name, int count)> groups = null)
    {
        count = n; this.groups = groups; canvas.Children.Clear(); live.Clear(); titles.Clear(); if (top) ScrollToTop();
        if (groups != null) foreach (var g in groups) { var t = new StackPanel { Orientation = Orientation.Horizontal, Children = { U.T(g.name, "text", 15, true), U.T(g.count.ToString(), "soft", 12) } }; ((FrameworkElement)t.Children[1]).Margin = new Thickness(8, 3, 0, 0); AutomationProperties.SetName(t, "Group " + g.name); titles.Add(t); canvas.Children.Add(t); }
        Place(true);
    }
    void Place(bool all)
    {
        double w = ViewportWidth; if (w < 1) return;
        cols = Math.Max(1, (int)((w + Gap - 6) / (least + Gap))); cell = (w - 6 - Gap * (cols - 1)) / cols;
        double step = row + Gap, y = 0, from = VerticalOffset - step, to = VerticalOffset + ViewportHeight + step; int start = 0; var want = new HashSet<int>(); var spot = new List<(int i, double x, double y)>();
        for (int g = 0; g < (groups?.Count ?? 1); g++)
        {
            int many = groups?[g].count ?? count, rows = (many + cols - 1) / cols; if (groups != null) { Canvas.SetTop(titles[g], y + 6); y += Title; }
            for (int r = Math.Max(0, (int)((from - y) / step)); r < rows && y + r * step < to; r++) for (int c = 0; c < cols && r * cols + c < many; c++) { int i = start + r * cols + c; want.Add(i); spot.Add((i, c * (cell + Gap), y + r * step)); }
            y += rows * step; start += many;
        }
        canvas.Height = y;
        foreach (var i in live.Keys.Where(i => !want.Contains(i)).ToList()) { canvas.Children.Remove(live[i]); live.Remove(i); }
        foreach (var (i, x, top) in spot)
        {
            bool fresh = !live.TryGetValue(i, out var e);
            if (fresh) { live[i] = e = make(i); e.Height = row; canvas.Children.Add(e); }
            if (fresh || all) { e.Width = cell; Canvas.SetLeft(e, x); Canvas.SetTop(e, top); }
        }
    }
    public int Shown => live.Count;
}

/// The places of a page: equal columns, and the height that belongs to the width
class Mat : Panel
{
    const double Gap = 10; readonly int cols; readonly double ratio;
    public Mat(int cols, double ratio) { (this.cols, this.ratio) = (cols, ratio); }
    Size One(double w) { double c = (w - Gap * (cols - 1)) / cols; return new Size(c, c / ratio); }
    protected override Size MeasureOverride(Size s) { var o = One(s.Width); foreach (UIElement e in Children) e.Measure(o); int r = (Children.Count + cols - 1) / cols; return new Size(s.Width, r * o.Height + (r - 1) * Gap); }
    protected override Size ArrangeOverride(Size s) { var o = One(s.Width); int i = 0; foreach (UIElement e in Children) { e.Arrange(new Rect(i % cols * (o.Width + Gap), i / cols * (o.Height + Gap), o.Width, o.Height)); i++; } return s; }
}

class Dialog : Window
{
    public Dialog(string title, Func<Dialog, UIElement> inside, double width = 560)
    {
        Title = title; Owner = Studio.Me; Width = width; SizeToContent = SizeToContent.Height; MaxHeight = Math.Max(400, Studio.Me.ActualHeight * .92); WindowStartupLocation = WindowStartupLocation.CenterOwner;
        ResizeMode = ResizeMode.NoResize; ShowInTaskbar = false; Background = U.Brush("panel"); FontFamily = Studio.Me.FontFamily; FontSize = 14; UseLayoutRounding = true;
        var all = U.Scroll(inside(this), 18); Content = all; Loaded += (s, e) => Glide.In((FrameworkElement)all.Content, 0, 10, 180);
        SourceInitialized += (s, e) => Program.DarkTitle(this);
        PreviewKeyDown += (s, e) => { if (e.Key == Key.Escape) Close(); };
    }
    /// Enter presses this button
    static Button Easy(Button b, bool on) { b.IsDefault = on; return b; }
    public static bool Sure(string text, string yes, bool enter = false)
    {
        bool ok = false;
        new Dialog("SpaceLemon Studio", d => U.Col(16, U.T(text), U.Bar(Easy(U.B(yes, () => { ok = true; d.Close(); }, "main", "Goes ahead"), enter), U.B("Cancel", () => d.Close()))), 440).ShowDialog();
        return ok;
    }
    public static string Ask(string title, string label, string hint)
    {
        string got = null, v = "";
        new Dialog(title, d =>
        {
            var box = U.Box("", x => v = x, hint); var ok = U.B("OK", () => { if (v.Trim() == "") return; got = v.Trim(); d.Close(); }, "main"); ok.IsDefault = true;
            box.Loaded += (s, e) => box.Focus();
            return U.Col(14, U.Field(label, box), U.Bar(ok, U.B("Cancel", () => d.Close())));
        }, 440).ShowDialog();
        return got;
    }
}

/// Booru tag suggestions under every prompt box. Arrow keys choose, Enter or Tab puts the tag in, Esc closes.
static class TagHelp
{
    static readonly System.Windows.Controls.Primitives.Popup pop = new System.Windows.Controls.Primitives.Popup { AllowsTransparency = true, StaysOpen = true, Focusable = false };
    static TextBox at; static List<TagRow> list; static int pick, turn; static bool mute;
    public static bool Open => at != null;
    static void Close() { turn++; at = null; pop.IsOpen = false; }
    static (int from, int end, string text) Word(TextBox t)
    {
        int end = t.CaretIndex, from = end; while (from > 0 && t.Text[from - 1] != ',' && t.Text[from - 1] != '\n') from--;
        while (from < end && (" \r({[".IndexOf(t.Text[from]) >= 0 || t.Text[from] == '-' && t.Name == "Minus")) from++;  // a minus in front of a tag stays, where it means "without"
        return (from, end, t.Text.Substring(from, end - from));
    }
    static string Short(long n) => n >= 1_000_000 ? (n / 1e6).ToString("0.0", CultureInfo.InvariantCulture) + "M" : n >= 1000 ? n / 1000 + "k" : n.ToString();
    static void Draw()
    {
        var col = new StackPanel();
        for (int i = 0; i < list.Count; i++)
        {
            int k = i; var n = U.T(Short(list[i].n), "soft", 13); DockPanel.SetDock(n, Dock.Right);
            var row = new Border { Padding = new Thickness(8, 4, 8, 4), CornerRadius = new CornerRadius(5), Cursor = Cursors.Hand, Background = i == pick ? U.Brush("line") : Brushes.Transparent, Child = new DockPanel { Children = { n, U.T(list[i].tag) } } };
            row.MouseLeftButtonDown += (s, e) => { e.Handled = true; pick = k; Put(); };
            col.Children.Add(row);
        }
        pop.Child = new Border { Background = U.Brush("raise"), BorderBrush = U.Brush("lemon"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(8), Padding = new Thickness(4), Width = Math.Max(at.ActualWidth, 230), Child = col };
    }
    static void Put()
    {
        var t = at; var w = Word(t); int stop = w.end; while (stop < t.Text.Length && t.Text[stop] != ',' && t.Text[stop] != '\r' && t.Text[stop] != '\n') stop++;
        if (t.Text.Substring(w.end, stop - w.end).Trim() != "") stop = w.end;
        string tag = list[pick].tag.Replace("(", "\\(").Replace(")", "\\)"); bool comma = t.Text.Substring(stop).TrimStart(' ').StartsWith(",");
        Close(); mute = true;
        try { t.Select(w.from, stop - w.from); t.SelectedText = tag + (comma ? "" : ", "); t.Select(w.from + tag.Length + (comma ? 0 : 2), 0); } finally { mute = false; }
    }
    public static void Attach(TextBox t, string from = "/api/tags")
    {
        t.TextChanged += async (s, e) =>
        {
            if (mute || !t.IsKeyboardFocused) return;
            int mine = ++turn; await Task.Delay(130);
            if (mine != turn) return;
            var w = Word(t); if (w.text.Trim().Length < 2 || t.SelectionLength > 0) { Close(); return; }
            List<TagRow> found; try { found = await Api.Get<List<TagRow>>(from + (from.Contains("?") ? "&q=" : "?q=") + Api.Enc(w.text)); } catch (Problem) { return; }
            if (mine != turn || !t.IsKeyboardFocused) return;
            if (found.Count == 0 || found.Count == 1 && found[0].tag == w.text.Trim()) { Close(); return; }
            at = t; list = found.Take(12).ToList(); pick = 0; Draw(); pop.PlacementTarget = t; pop.Placement = System.Windows.Controls.Primitives.PlacementMode.Bottom; pop.VerticalOffset = 3; pop.IsOpen = true;
        };
        t.PreviewKeyDown += (s, e) =>
        {
            if (at != t) return;
            if (e.Key == Key.Down || e.Key == Key.Up) { pick = (pick + (e.Key == Key.Down ? 1 : list.Count - 1)) % list.Count; Draw(); }
            else if ((e.Key == Key.Enter || e.Key == Key.Tab) && Keyboard.Modifiers == ModifierKeys.None) Put();
            else if (e.Key == Key.Escape) Close();
            else return;
            e.Handled = true;
        };
        t.LostKeyboardFocus += (s, e) => { if (at == t) Close(); };
        t.Unloaded += (s, e) => { if (at == t) Close(); };
    }
}
