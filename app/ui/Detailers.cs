// The Detailers screen: the list in working order, and a form for one of them.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using static U;

class Detailers
{
    readonly Studio S; DetList D; string sel; Det form; public bool Dirty { get; private set; }
    public Detailers(Studio s) { S = s; }
    static string Short(string m) => m.Split('/').Last();
    public async Task Forget() { if (!Dirty) D = null; else D.files = (await Api.Get<DetList>("/api/detailers")).files; }
    async Task Put(IEnumerable<Det> items) => D = await Api.Send<DetList>("PUT", "/api/detailers", items.ToList());
    bool Ok() => !Dirty || Dialog.Sure("The changes to this detailer are not saved. Leave them?", "Leave them");
    void Choose(Det x, bool ask = true) { if (ask && !Ok()) return; sel = x?.id; form = x?.Copy(); Dirty = false; S.Render(); }

    public async Task<Action> View()
    {
        if (D == null) D = await Api.Get<DetList>("/api/detailers");
        return () =>
        {
            var rows = D.items.Select((x, i) =>
            {
                int n = i; Func<int, Task> swap = async k => { var a = D.items.ToList(); (a[n], a[k]) = (a[k], a[n]); await Put(a); S.Render(); };
                var on = Tick("", x.on, v => Run(async () => { try { await Put(D.items.Select(y => { var z = y.Copy(); if (z.id == x.id) z.on = v; return z; })); if (form?.id == x.id) form.on = v; } finally { S.Render(); } }), "On or off"); AutomationProperties.SetName(on, "Use " + x.name);
                var name = B(Col(1, T(x.name, x.on ? "text" : "soft", 14, true), Soft($"{Short(x.model)}, change {N(x.amount)}"), D.files.Contains(x.model) ? null : T("The detector file is missing. Get it in Advanced, under Set up models", "bad", 13)), () => Choose(x), "plain", "Opens the settings of this detailer"); name.HorizontalContentAlignment = HorizontalAlignment.Left; AutomationProperties.SetName(name, x.name);
                var up = B("\u2191", () => swap(n - 1), "", "Move it up: it works earlier", n > 0); var down = B("\u2193", () => swap(n + 1), "", "Move it down: it works later", n < D.items.Count - 1); AutomationProperties.SetName(up, $"Move {x.name} up"); AutomationProperties.SetName(down, $"Move {x.name} down");
                var line = Join(name, up, down); line.Margin = new Thickness(4, 0, 0, 0); DockPanel.SetDock(on, Dock.Left);
                return new Border { Background = Brush("panel"), BorderBrush = Brush(sel == x.id ? "lemon" : "line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(9), Padding = new Thickness(12, 6, 10, 6), Child = new DockPanel { Children = { on, line } } };
            }).ToList();
            var list = Col(12, Join(H2("Detailers"), B("Add detailer", () => { if (!Ok()) return; sel = null; form = new Det(); Dirty = false; S.Render(); }, "main")), Soft("Detailers repair faces, hands and other small parts. Each one finds its part and redraws it up close, after you press Finish on a draft. They work from top to bottom."), Col(8, rows)); list.MaxWidth = 780; list.HorizontalAlignment = HorizontalAlignment.Left;
            S.ShowParts(Scroll(list), Scroll(form != null ? Form() : Col(H2("Choose a detailer"), T("Switch them on or off with the tick. Click one to change it, or add your own. The standard ones work well for most pictures."), Bar(S.HelpButton("detailers")))), 390);
        };
    }
    async Task AddFile()
    {
        var d = new Microsoft.Win32.OpenFileDialog { Filter = "YOLO detection model (*.pt)|*.pt", Title = "Choose a detector file" }; if (d.ShowDialog(S) != true) return;
        S.Toast("Adding " + Path.GetFileName(d.FileName));
        using (var f = File.OpenRead(d.FileName)) { var r = await Api.Send<Detector>("POST", "/api/detectors?name=" + Api.Enc(Path.GetFileName(d.FileName)), f); D.files = r.files; form.model = r.model; Dirty = true; }
        S.Toast("Detector added."); S.Render();
    }
    FrameworkElement Form()
    {
        var v = form; var basis = D.defaults.FirstOrDefault(b => b.id == v.id); var checks = new List<Action>();
        TextBox text(string was, Action<string> set, string hint = "", int limit = 0) => Box(was, x => { set(x); Dirty = true; }, hint, limit);
        FrameworkElement area(string was, Action<string> set) => Studio.TagArea(was, 3, x => { set(x); Dirty = true; });
        FrameworkElement num(string label, string what, double was, double min, double max, Action<double> set) { string t = N(was); checks.Add(() => set(Read(t, what, min, max))); return Field(label, text(t, x => t = x)); }
        var file = v.built_in ? null : Pick(new[] { ("", "Choose a file") }.Concat(D.files.Select(m => (m, Short(m)))), v.model, m => { v.model = m; Dirty = true; });
        return Col(10, H2(v.id != "" ? v.name : "New detailer"), v.built_in ? (object)Soft($"Built in. Finds it with {Short(v.model)}") : new object[] { Field("Name", text(v.name, x => v.name = x, "For example: Shoes", 40)), Field("Detector file (what to look for)", file), Bar(B("Add a file", AddFile), B("Open folder", () => Api.Do("/api/open-detectors"), "plain")),
                Soft("A detector is a YOLO model ending in .pt that was trained to find one thing. Only add files from a source you trust.") },
            Field(v.built_in ? "Extra prompt, added to what the character needs" : "Prompt for the close-up", area(v.prompt, x => v.prompt = x)), v.built_in ? null : Tick("Add the character's own prompt", v.own, x => { v.own = x; Dirty = true; }), Field("Avoid", area(v.avoid, x => v.avoid = x)),
            num("How much to change: 0.2 light, 0.4 normal, 0.6 strong", "How much to change", v.amount, .05, 1, x => v.amount = x), num("How sure the detector must be: lower it when the part is missed", "How sure", v.confidence, .05, .95, x => v.confidence = x),
            Row(num("Surroundings (1 to 8)", "Surroundings", v.room, 1, 8, x => v.room = x), num("Close-up size", "Close-up size", v.size, 256, 1280, x => v.size = x)),
            Bar(B(v.id != "" ? "Save" : "Add detailer", async () =>
            {
                foreach (var c in checks) c(); bool fresh = v.id == ""; await Put(fresh ? D.items.Concat(new[] { v }) : D.items.Select(x => x.id == v.id ? v : x)); string name = string.Join(" ", v.name.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries));
                Choose(fresh ? D.items.FirstOrDefault(x => string.Equals(x.name, name, StringComparison.OrdinalIgnoreCase)) : D.items.First(x => x.id == v.id), false); S.Toast("Saved. It is used for the next pictures you finish.");
            }, "main"), B("Close", () => Choose(null)), basis != null ? B("Back to standard", () => { if (!Dialog.Sure($"Put the standard settings of {v.name} back? Your own settings for it are replaced when you save.", "Back to standard")) return; bool on = v.on; form = basis.Copy(); form.on = on; Dirty = true; S.Render(); }, "plain") : null,
                v.id != "" && !v.built_in ? B("Remove", async () => { if (!Dialog.Sure($"Remove the detailer \"{v.name}\"? Its detector file stays.", "Remove")) return; await Put(D.items.Where(x => x.id != v.id)); Choose(null, false); }, "plain") : null));
    }
}
