// The About window: the version, where to ask, and whose work the app is built on.
using System; using System.Collections.Generic; using System.Diagnostics; using System.IO; using System.Linq; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Media.Imaging;
using static U;

partial class Studio
{
    const string Project = "https://github.com/edgeofsanity76/SpaceLemon", DiscordName = "dustersevensix";
    /// The software inside the engine. The model files are read from parts.json, so that list is always the one the app downloads
    static readonly (string name, string what, string url)[] Built =
    {
        ("ComfyUI", "the engine that draws. GPL 3.0", "https://github.com/Comfy-Org/ComfyUI"),
        ("ComfyUI IPAdapter plus, by cubiq", "keeps the face and clothes the same. GPL 3.0", "https://github.com/cubiq/ComfyUI_IPAdapter_plus"),
        ("ComfyUI Impact Pack and Subpack, by ltdrdata", "the detailers. GPL 3.0 and AGPL 3.0", "https://github.com/ltdrdata/ComfyUI-Impact-Pack"),
        ("PyTorch", "does the calculations on the graphics card. BSD", "https://pytorch.org"),
        ("Python", "the language of the app's engine. PSF licence", "https://www.python.org"),
    };
    static string AppVersion() { try { return File.ReadAllText(Path.Combine(Program.Home, "VERSION")).Trim(); } catch (Exception) { return ""; } }
    public void About()
    {
        object credit(string name, string what, string url) { var l = Link(name, url); l.FontSize = 14; return Col(1, l, Soft(what)); }
        var models = new List<object>();
        try
        {
            foreach (var part in Api.Js.Deserialize<List<Credit>>(File.ReadAllText(Path.Combine(Program.Home, "app", "parts.json"))))
                foreach (var g in part.files.GroupBy(f => f.page)) { var u = new Uri(g.Key); models.Add(credit(u.Host == "huggingface.co" ? u.AbsolutePath.Trim('/').Replace("/", " / ") : part.name, $"{part.name}. Licence: {g.First().licence}", g.Key)); }
        }
        catch (Exception) { models.Add(Soft("The list could not be read. It is also on GitHub.")); }
        var icon = Icon == null ? null : new Image { Source = Icon, Width = 56, Height = 56, Margin = new Thickness(0, 0, 14, 0) }; string v = AppVersion(); var title = Col(2, T("SpaceLemon Studio", "text", 20, true), Soft(v == "" ? "Character creator" : "Version " + v)); title.VerticalAlignment = VerticalAlignment.Center;
        var head = new DockPanel(); if (icon != null) { DockPanel.SetDock(icon, Dock.Left); head.Children.Add(icon); } head.Children.Add(title);
        var git = B(T("GitHub"), () => { Process.Start(Project); }, "", "Opens in your browser: " + Project); AutomationProperties.SetName(git, "GitHub");
        var chat = B(T("Discord: " + DiscordName), () => { Clipboard.SetText(DiscordName); Toast($"Copied {DiscordName}. In Discord, choose Add Friend and paste it."); Process.Start("https://discord.com/channels/@me"); }, "", "Copies the name and opens Discord. Choose Add Friend there and paste it"); AutomationProperties.SetName(chat, "Discord: " + DiscordName);
        var bug = B(T("Report a problem"), () => { Process.Start(Project + "/issues"); }, "", "Opens in your browser: " + Project + "/issues"); AutomationProperties.SetName(bug, "Report a problem");
        var look = B(T("Look for a new version"), () => LookForUpdate(true), "", "Asks GitHub which version is the newest"); AutomationProperties.SetName(look, "Look for a new version");
        new Dialog("About", d => Col(14, head, T("Create anime characters on your own computer, and turn them into sheets, stickers, wallpapers and animations."), Bar(git, chat, bug, look), Tick("Look for a new version when the app starts", Updates, v => Run(async () => { Updates = v; await Api.Do("/api/option", new { key = "updates", value = v }); }), "It only asks GitHub for the number of the newest version. Nothing is installed without your click"),
            H2("Credits"), T("The app is built on the work of these people and projects. Thank you!"),
            new Border { Background = Brush("raise"), CornerRadius = new CornerRadius(8), Child = new ScrollViewer { MaxHeight = 330, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(14, 10, 10, 12), Focusable = false, Content = Col(10, H3("Software"), Built.Select(x => (UIElement)credit(x.name, x.what, x.url)), H3("Models"), models.Cast<UIElement>()) } },
            Soft("The models belong to their makers. Read their licence before you sell your work."), Bar(B("Close", () => d.Close(), "main"))), 620).ShowDialog();
    }
    public class Credit { public string name = ""; public List<CreditFile> files = null; }
    public class CreditFile { public string page = "", licence = ""; }
}
