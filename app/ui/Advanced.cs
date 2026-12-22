// The Advanced screen: another model, and LoRAs.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using static U;

public class Lora { public string file, name, use, words, note; public bool on, missing; public double strength; }
public class AdvInfo { public string standard, own, use; public bool found; public List<string> models; public List<Lora> loras; }

public class IdeaModel { public string file, name; }
public class IdeaInfo { public string use; public List<IdeaModel> models; public Dictionary<string, string> rules, standard; }

partial class Studio
{
    AdvInfo adv; NegativeInfo negative; IdeaInfo ideas; bool aOther; string aFind = "";
    static string Plainly(string file) => file == "waiIllustriousSDXL_v160.safetensors" ? "WAI Illustrious SDXL v16.0" : Path.GetFileNameWithoutExtension(file);

    async Task LoadAdvanced() { adv = await Api.Get<AdvInfo>("/api/advanced"); negative = await Api.Get<NegativeInfo>("/api/negative"); aOther = adv.own != ""; }
    async Task<Action> AdvancedView()
    {
        if (adv == null) await LoadAdvanced();
        return () =>
        {
            async Task model(string m) { await Api.Do("/api/model", new { model = m }); await LoadAdvanced(); Render(); Toast("New pictures are drawn with " + Plainly(m == "" ? adv.standard : m) + "."); }
            var choose = Pick(new[] { ("", "Choose a model") }.Concat(adv.models.Where(x => x != adv.standard).Select(x => (x, Plainly(x)))), adv.own, v => { if (v != "" && v != adv.own) Run(() => model(v)); }, "Another model"); choose.Width = 380; choose.HorizontalAlignment = HorizontalAlignment.Left; choose.Visibility = aOther ? Visibility.Visible : Visibility.Collapsed;
            var other = Tick("Use another model", aOther, on => { aOther = on; choose.Visibility = on ? Visibility.Visible : Visibility.Collapsed; if (!on && adv.own != "") Run(() => model("")); }, "Off: the app draws with the WAI model it is designed for");
            Border box(params object[] inside) => new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(10), Padding = new Thickness(16, 14, 16, 14), Child = Col(10, inside) };

            var rows = new StackPanel(); var count = Soft(""); var films = new StackPanel(); var filmCount = Soft("");
            async Task save(Lora x, Action change)
            {
                var before = new { x.file, x.on, x.strength, x.use, x.words }; change();
                try { adv.loras = await Api.Send<List<Lora>>("PUT", "/api/loras", new[] { new { x.file, x.on, x.strength, x.use, x.words } }); }
                catch (Problem) { x.on = before.on; x.strength = before.strength; x.use = before.use; x.words = before.words; fill(); throw; }
                fill();
            }
            void fill()
            {
                rows.Children.Clear(); films.Children.Clear(); string told(List<Lora> all, string none) => all.Count == 0 ? none : $"{all.Count(x => x.on)} of {all.Count} in use"; bool film(Lora x) => x.use == "animations";
                count.Text = told(adv.loras.Where(x => !film(x)).ToList(), "No LoRAs found yet."); filmCount.Text = told(adv.loras.Where(film).ToList(), "No LoRAs for animations found yet. Put them in the LoRAs folder, and press the refresh button at the top.");
                foreach (var y in adv.loras.Where(x => x.on || x.name.IndexOf(aFind.Trim(), StringComparison.OrdinalIgnoreCase) >= 0))
                {
                    var x = y; var tick = Tick(T(x.name, x.on ? "text" : "soft", 14, x.on), x.on, v => Run(() => save(x, () => x.on = v)), x.file); AutomationProperties.SetName(tick, "Use " + x.name);
                    object more = null;
                    if (x.on)
                    {
                        var strong = Late(N(x.strength), v => Run(async () => { double k; try { k = Read(v, "Strength", -2, 2); } catch (Problem) { fill(); throw; } await save(x, () => x.strength = k); }));
                        var use = Pick(new[] { ("all", "Everything"), ("characters", "Characters"), ("wallpapers", "Wallpapers") }, x.use, v => { if (v != x.use) Run(() => save(x, () => x.use = v)); });
                        var words = Late(x.words, v => Run(() => save(x, () => x.words = v)));
                        var power = Field("Strength", strong, "0.6 to 1 is normal. A lower number has less effect, and below 0 does the opposite. Press Enter to save");
                        more = Col(8, x.missing ? T("The file is missing. Put it back, or switch this off.", "bad", 13) : null, string.IsNullOrEmpty(x.note) ? null : Soft(x.note), film(x) ? power : Row(power, Field("Use it for", use)), Field("Trigger words", words, "Words that this LoRA needs. They are put in front of every prompt. Look on the page where you downloaded it. Press Enter to save"));
                        ((FrameworkElement)more).Margin = new Thickness(28, 0, 0, 6);
                    }
                    (film(x) ? films : rows).Children.Add(new Border { BorderBrush = Brush("line"), BorderThickness = new Thickness(0, 0, 0, 1), Padding = new Thickness(0, 7, 0, 7), Child = Col(8, tick, more) });
                }
            }
            fill();
            var again = B("\u21bb", async () => { adv = null; await detailers.Forget(); Render(); Toast("The lists are up to date."); }, "", "Look for new models, LoRAs and detector files"); AutomationProperties.SetName(again, "Refresh lists");
            var setup = B("Set up models", () => Go("setup"), "", "Get missing model files, such as the ones for animations, or add your own"); var find = Box(aFind, v => { aFind = v; fill(); }, "Search LoRAs"); find.Width = 220;
            string not = negative.text; var area = TagArea(not, 5, v => not = v); AutomationProperties.SetName(area, "Negative prompt");
            async Task keepNot(string text) { negative = await Api.Post<NegativeInfo>("/api/negative", new { text }); Render(); Toast("Saved. New pictures use this negative prompt."); }
            var page = Col(14, Join(H2("Advanced"), B("Folders", ModelFolders, "", "Open the folders for models and LoRAs, to add your own"), setup, again),
                box(H3("Model"), T(adv.use == adv.standard ? $"{Plainly(adv.standard)}, the model this app is designed for" : $"{Plainly(adv.use)}, instead of {Plainly(adv.standard)}"), adv.found ? null : T("The file of this model is missing. Press Set up models to get it, or choose another one.", "bad"), other, choose,
                    Soft("This app is designed for the WAI model: the prompts and settings are tuned for it. Other Illustrious models also work, but pictures can look different. Drafts you already have keep the model they were drawn with.")),
                box(H3("Negative prompt"), Soft("What should not be in a picture. It is the same for every theme and rating. In Create you can add words to it, or use other ones, for one picture."), Fold("negative", "Read or change it", "The text of the negative prompt", false, area,
                    Bar(B("Save negative prompt", () => keepNot(not), "main", "New pictures use this text"), B("Standard negative prompt", async () => { if (Dialog.Sure("Put back the negative prompt that came with the app? Your text is replaced.", "Put back")) await keepNot(""); }, "", "Puts back the negative prompt that came with the app", negative.text != negative.standard)))),
                box(Join(H3("LoRAs"), find), Soft("Small add-ons that teach the model a style, a background or an object. Switch one on, and it is used for everything you make from then on. Start with one at 0.8: several at once can spoil the picture."), count, rows),
                box(H3("LoRAs for animations"), Soft("These teach AniSora a movement or an effect. They must be made for Wan 2.2 I2V 14B. Such a LoRA is often two files, one for high and one for low noise: put both in the LoRAs folder, and the app uses them together. Start with one at 0.8."), filmCount, films));
            page.MaxWidth = 780; page.HorizontalAlignment = HorizontalAlignment.Left;
            Put(null, 0, Keep(page, "advanced"), Scroll(Col(H2("About these settings"), T("You do not need anything here to make characters or wallpapers."), T("If new pictures look wrong after a change, switch your LoRAs off one by one, or go back to the WAI model."), Soft("Only LoRAs that fit are listed: for SDXL and Illustrious, and for animations those for Wan 14B. LoRAs that only make drawing faster are left out; AniSora is fast already."), Bar(HelpButton("advanced")))), 390);
        };
    }
}
