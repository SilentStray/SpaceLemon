// The help window, and the first steps that show while there is nothing to see yet.
using System; using System.Collections.Generic; using System.Linq; using System.Windows; using System.Windows.Automation; using System.Windows.Controls;
using static U;

partial class Studio
{
    /// Opens the help. topic: null = the one about the screen that is open
    public Button HelpButton(string topic) { var b = B("Help", () => Help(topic ?? View), topic == null ? "" : "plain", topic == null ? "How to use this screen" : null); if (topic != null) { b.Content = "More help"; b.Width = b.Height = double.NaN; b.Padding = new Thickness(11, 6, 11, 6); b.ToolTip = "Opens the help about this screen"; } AutomationProperties.SetName(b, topic == null ? "Help" : "More help"); return b; }

    /// The way from nothing to a printed sheet, in place of the empty list of pictures
    FrameworkElement FirstSteps()
    {
        FrameworkElement step(int n, string what, string how)
        {
            var dot = new Border { Width = 28, Height = 28, CornerRadius = new CornerRadius(14), Background = Brush("lemon"), VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 1, 12, 0), Child = new TextBlock { Text = n.ToString(), Foreground = Brush("dark"), FontWeight = FontWeights.SemiBold, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center } };
            DockPanel.SetDock(dot, Dock.Left); return new DockPanel { Children = { dot, Col(2, T(what, "text", 14, true), Soft(how)) } };
        }
        return new Border { Background = Brush("panel"), BorderBrush = Brush("line"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(10), Padding = new Thickness(20, 18, 20, 18), MaxWidth = 620, HorizontalAlignment = HorizontalAlignment.Left, Child = Col(14, H2("How to make a character"),
            step(1, "Choose who you want to draw", "On the left. Existing: someone you already have. New: invent one. Then choose a theme, rating and outfit."),
            step(2, "Press Generate", "The app fills in an outfit, expression and pose. Change the words first if you like."),
            step(3, Review ? "Check the draft" : "Wait for the picture", Review ? "It appears here. Press Finish if you like it, or Regenerate to draw it again." : "It appears here when it is finished. Switch on \"Review drafts\" at the top to check a quick draft first."),
            step(4, "Save it to the library", "Only saved pictures are kept. They are used as the example for the next pictures of this character."),
            step(5, "Put it on a sheet", "In Sheets you arrange characters on a page, to print or to cut as stickers."), Soft("Point at an icon to see what it does."), Bar(HelpButton("create"))) };
    }

    static readonly (string key, string name, (string head, string text)[] parts)[] Topics =
    {
        ("start", "Getting started", new[] {
            ("What the app does", "You create characters, keep them in a library, and arrange them on sheets to print or to cut as stickers. Everything runs on this computer."),
            ("From idea to sheet", "1. Create: choose a character, then a theme, rating and outfit, and press Generate.\n2. Check the draft. Press Finish, or Regenerate to draw it again.\n3. Press Save to library.\n4. Sheets: press New sheet, and the app fills the pages.\n5. Print the sheet or export it."),
            ("Switches at the top", "Review drafts: shows a quick draft before the slow part starts.\nLive preview: shows the picture while it is being drawn.\nThe app draws with WAI Illustrious v16.0. You can choose another model in Advanced."),
            ("The button beside Help", "Ready: you can generate. Making 3: three pictures are on their way. Restart engine: drawing stopped, press it to start again. Press it at any other time to see the queue."),
            ("The queue", "Press Making 3 at the top. You see what is waiting and how long it takes. Drag a line to another place, or use the arrows. Animations last puts the short work first. Pause finishes what is being drawn now and holds back the rest. With Pause until, long animations can start at night: the app has to stay open and the computer on. Windows can tell you when everything is finished."),
            ("Backup and storage", "The disk button at the top. Choose a folder, best on another drive, and press Back up now. It copies libraries, wallpapers, prompts, sheets, poses and settings. The next time only what is new. Bring back copies what is missing here and changes nothing else. Below it you see what takes up space."),
            ("New versions", "When a newer version is ready, a yellow button appears at the top. It shows what is new. Update now downloads it and starts the app again. Your pictures, prompts and settings stay. The app only asks GitHub for the newest version number; you can switch that off in About.") }),
        ("create", "Create", new[] {
            ("Existing, New or Several", "Start with who you want to draw. Existing: click the card to see all characters with their faces, and search by name or theme. New: invent a character, a woman or a man. Several: many pictures in one go."),
            ("Character, theme, rating", "A picture is a mix of these three. The theme gives the kind of clothes and poses. The rating says how revealing it is. The character decides the face, hair and body. Any character can go into any theme. When you choose a character, their own theme is chosen too; it says \"their own\" in the list. If you had chosen another theme, it stays."),
            ("More ratings", "The app comes with sfw and nsfw. In the Prompts tab you make your own. Or press Import prompts at the top of Create to add prompt files for others, such as a zip file you downloaded. The app shows what is in it first. Your own lines stay, unless you choose to replace them."),
            ("Men", "Press New, then Man. Men have their own looks, outfits and poses, and can go into any theme. Most themes also have some ready-made men: Existing, click the card and choose Men at the top. Their outfits are written for sfw; other ratings use the same ones. In a prompt, the words adult man tell the app that it is a man."),
            ("Outfit and pose", "Generate automatically: puts together new clothes, an action, an expression and a pose, with the words and frequencies of the Prompts tab. Press Another for a different one.\nBorrow from a random character, or from one you choose: uses their outfit as it is.\nTheir own outfit and pose: what was written for this character.\nWrite it myself: for new characters, starts from your template."),
            ("Clothes", "The first picture of a character in a theme, even a draft, decides the clothes. The next ones copy them in other poses and ratings. A picture is never the example for a milder rating. Choose \"Different clothes each time\" to switch this off."),
            ("Face", "New pictures follow the face of the character. For a new character a face is drawn first. If you do not like it, press New face on the draft."),
            ("Shape", "Automatic picks upright or wide from the pose in the prompt. Choose Landscape for a wide picture. It works best with lying, sitting or stretched out poses; a standing character is drawn smaller, so that all of them fits."),
            ("Background", "None cuts the character out, for sheets and stickers. Choose Fits the theme, one from the list, or write your own. The list has only the backgrounds that belong to the theme you chose. The character is then drawn in a complete scene. The picture is then saved whole, with its background. For exact screen sizes, use the Wallpaper tab."),
            ("Allow cropping", "Accepts a character that runs off the edge of the picture. Leave it off for stickers: the app then asks for the whole body and leaves out words such as upper body or close-up. With a background it is always off."),
            ("Cut off at the edge", "If only a little is cut off, the app draws the missing part onto the picture and leaves the rest as it is. If more is missing, or that does not work, it draws the character again by itself, up to 5 times, on another shape or a slightly larger page. The best one is used and brought back to the normal size. This does not happen while cropping is allowed, or with a background."),
            ("Pose", "Press Set a pose to copy the pose of a picture or bend a stick figure. Without it, the words in the prompt decide."),
            ("Many at once", "Press Several, then My characters or New ones. New ones only need a name: leave the prompt empty, and everybody gets a random look and a new outfit. Tick themes and ratings; each character is made in all of them, up to 100 pictures. The line above Generate shows the total."),
            ("How busy the computer is", "The bar at the bottom shows the processor (CPU), the memory (RAM), the graphics card (GPU) and its memory (VRAM), for all programs together. The graphics card does the drawing. If drawing is very slow and VRAM is full, close games, browsers and other programs that use it."),
            ("Image Generation", "Everything you make appears here. Click a tile to load its settings on the left: character, theme, rating, prompt, shape and pose. Change what you like and press Generate. Its seed is under Advanced, if you want the same picture again."),
            ("Retry", "While a picture is being drawn, its tile shows a live preview. If it does not look right, press Retry: it stops and starts again at once, with a new seed. After Finish, press Stop instead: you get the draft back, and can regenerate it. On a finished picture, Retry asks first, because the finished picture is thrown away."),
            ("Drafts", "Finish adds detail, enlarges the picture and removes the background. Regenerate draws another draft. Edit lets you repair a part first. Save pose keeps the pose for other characters. Stop all ends everything that is being made. Discard all clears what you did not save."),
            ("Saving", "Save all keeps everything that is finished. A saved picture stays on the page, so you can look at it or animate it. Press Close when you are done with it.") }),
        ("rules", "Prompts", new[] {
            ("Who decides what", "Every prompt has three parts. The character: how somebody looks, so face, hair and body. The theme: what they wear and do. The rating: how much is shown, and how. That is why every character can go into every theme and rating."),
            ("How often", "Always: in every picture. Regularly: about three times as often as normal. Normal. Rarely: about a third of normal. Never: not used, and added to the negative prompt. Drag a word to another column, or click it and choose. With the keyboard: the left and right arrows move it, Delete removes it. The small number is how many of 100 pictures have the word. It is measured, so you see the effect at once."),
            ("Groups", "Words are sorted into groups, such as tops, shoes, actions and poses. For each group you choose how often it is used, and how many of its words at a time. Words under Always come on top of that. If a whole outfit is picked, such as a dress, there is no top and bottom."),
            ("Theme and rating together", "When the rating picks a pose, action, view or expression of its own, it takes the place of the one from the theme. A word under Never in one of them is never used, also when the other one has it. How dressed, in a rating, decides how much of the theme's clothing is worn."),
            ("Words that fit together", "The app knows from the prompt lists which words go together and which do not, and prefers combinations that fit. Words you add yourself fit everywhere."),
            ("Make your own", "New theme or New rating starts with a copy of one you have. Women and men have their own words. Changes are saved at once; Undo takes them back, and Start again puts back what came with the app."),
            ("Looks", "Here you change how a character looks. Clothes and poses are left out, because the theme decides those."),
            ("Clothes stay the same", "With \"Same clothes\" in Create, the first picture of a character in a theme decides the clothes for the next ones. To see new clothes every time, choose \"Different clothes each time\"."),
            ("The files", "Your changes are text files in the folder prompts\\rules. You can edit them yourself too.") }),
        ("sheets", "Sheets", new[] {
            ("Make a sheet", "Press New sheet, choose a theme and a rating, and tick the characters. A sheet has one rating, so packs never get mixed. The bin beside a sheet in the list deletes it. Your characters stay in the library."),
            ("Change it", "Click a character to draw it again with the same prompt, or change a few words first. Open in Create gives you all options: what you save there takes the place on the sheet. Click an empty place to fill it. Drag characters to swap places. Undo takes back the last change."),
            ("Stickers", "Tick Sticker sheet for a border around every character. Export for Cricut then tells you which width to set in Design Space. Use that width, so the size on paper is right."),
            ("Print", "Test print uses your normal printer at real size, without cutting marks. Use it to check colours and size before you use sticker paper.") }),
        ("library", "Library", new[] {
            ("Find pictures", "Characters are in alphabetical order. Filter by theme, rating or character, or search a name. Double-click a character for all its pictures. Show all pictures switches from one per character to everything."),
            ("Find by tags", "Type booru tags in the tag box, separated by commas, such as: red hair, glasses. You see the pictures whose prompt has all of them. A minus leaves pictures out: red hair, -glasses. The suggestions are tags from your library, with the number of pictures. Tags come from the prompt, not from looking at the picture, so a picture that was edited later keeps its old tags."),
            ("Select several", "Use the tick in the corner, Ctrl+click, or Shift+click for a whole row. Then put them on a sheet, export them, animate them, make wallpapers or change their rating."),
            ("Replace pictures that went wrong", "Select them and press Regenerate selected. Each is drawn again at once, with its own prompt and a new seed. The results appear in Create, with the old picture beside them. Press Save and remove old to swap it, or Save all and choose Replace the old."),
            ("Retry", "Open a picture and press Retry. It is drawn again at once, with the same prompt and a new seed, without going to Create. Save as new keeps both. Overwrite puts the new one in the place of the old one, also on your sheets, in collections and favourites. The old one moves to Removed pictures, and Undo takes it back. If something looks wrong with the new one, such as a character that is cut off, it waits in Create for you to decide."),
            ("Compare", "Tick two to four pictures and press Compare. The wheel zooms all of them together. Keep only this moves the others to Removed pictures."),
            ("Collections", "Your own groups, across themes and ratings, such as everything for one pack. Select pictures and choose Add to collection. The first list above the pictures shows a collection. The pictures themselves stay where they are."),
            ("One picture", "Create new version: opens the Create tab with this character, theme, rating and prompt filled in. The old picture stays.\nExport character: all pictures of the character in a folder or zip file."),
            ("Animations", "Open a picture and press Animate, or select several. The suggested movement is written from the picture itself: looks, clothes, what the character holds, how they stand and what their prompt says. Press Another for a different one. You can also choose a ready-made movement or write your own. The app writes the prompt the way AniSora likes it: who is in the picture, what happens step by step, and how hair and clothes move along. You can change the text before you start. Check the result in Create and save it. In the library, a small play sign marks the thumbnails that have an animation. Hold the mouse over one to play it. The background is transparent.\nTiming: Hand-drawn anime lets a drawing stay longer where little happens, the way animators do it. Limited uses fewer drawings. The two even ones look smoother.\nThe list is the file animations.txt in the prompts folder."),
            ("Sequences and quality", "Every line in the text box is a movement of its own, up to four. They play one after another, and each begins and ends as in the picture, so a longer animation stays as sharp as a short one. The list has ready-made flirty and playful sequences. Quality: Quick is for trying a movement. High draws larger, and draws the face again up close, so eyes and mouth stay clear. Best is the sharpest and the slowest."),
            ("Try first, then make it better", "Start with Quick. If you like the movement, press High or Best under Make it better: the same movement is drawn again with more detail. The Quick one stays, so you can compare. Is one movement of a sequence wrong? Press the arrow beside it: only that one is made again. This works until you save or discard the animation."),
            ("Export as video", "The camera button on an animation makes an MP4 or GIF, for Instagram, TikTok, Etsy or Reddit. Choose the shape, a colour or a picture as the background, and how often it plays. Only a GIF can be see-through."),
            ("Several libraries", "New library makes one with its own pictures, sheets and characters. Start with no characters, or copy the names from another library. Choose a library in the list at the top to open it; new pictures are saved in the one that is open. Manage libraries renames them, changes their characters, or adds one from another folder. Themes, ratings and outfits are shared."),
            ("The file itself", "Open a picture and press Show file. The folder opens in Windows with that picture selected."),
            ("Favourites and recent", "The star on a character or picture makes it a favourite. The first list above the pictures shows only favourites, or what was made or animated lately, newest first."),
            ("Remove", "Remove from library asks first, and then moves the picture to Removed pictures. The round arrow above the pictures opens that list: tick what you want and press Put back. Delete for good really deletes.") }),
        ("wall", "Wallpaper", new[] {
            ("What it does", "It takes a character from the library and draws a complete picture with a background. The character keeps the looks, face and clothes of the picture in the library, but gets a new pose."),
            ("Use the picture itself", "Choose this at the top and the picture from the library stays exactly as it is. The app draws the scene around it, out to the edges. A picture that already has a background is made wider or taller, so it fits a wide screen. Other size, under a saved wallpaper, does the same with that wallpaper."),
            ("Make one", "Tick one or more characters. Every wallpaper shows one of them. Choose a background or describe your own, then a shape and size. Press Generate, check the draft, press Finish, and save it."),
            ("Backgrounds", "\"Fits the theme\" picks a background that belongs to the theme, such as a beach or a castle, and the list only has those of the characters you ticked. The list is the file backgrounds.txt in the prompts folder: Name [themes] | tags. Add a line to add your own."),
            ("Sizes", "Widescreen, laptop, ultrawide, super ultrawide, phone, tablet and square, up to 5K, or your own width and height. The width can be at most 3.6 times the height, and the height 2.4 times the width. In wide pictures you choose whether the character stands left, right or in the centre."),
            ("Two people in the picture", "That happens now and then in wide pictures. Press Regenerate, or choose a closer view of the character."),
            ("Where they are", "In the folder wallpapers, sorted by theme, name and rating. All libraries share it.") }),
        ("edit", "Edit", new[] {
            ("Repair a part", "Brush over the part, write what should be there, and press Redraw. Mark a little more than the mistake itself, so the new part blends in."),
            ("How much to change", "0.4 tidies up what is there. 0.6 redraws it. 0.9 makes something new."),
            ("Remove the background", "Sometimes a bit of background stays, for example between an arm and the body. Brush over it, also a little over the character, and press Remove background. Only the flat background goes. Not enough, or too much? Move the slider and press it again. In a draft the part turns white, so Finish cuts it out well."),
            ("Undo", "The arrow beside Remove background brings back what it took away. Undo at the top takes back every other change, step by step."),
            ("Magic wand", "Click an area and everything in that colour is marked. Click again to add more. The slider decides how different a colour may be, and Only this area keeps it to the place you clicked. Then press Erase marked (or the Delete key) to make it transparent, Paint marked to give it the paint colour, or Redraw."),
            ("White in the hair", "White between curls and strands is removed when a picture is finished. For older pictures, press Clean the hair. White hair is left alone, so use the magic wand there."),
            ("By hand", "Crop, erase, restore or paint with the tools at the top. The mouse wheel zooms, and holding the space bar lets you drag the view."),
            ("Save", "Saving makes a new version. The old picture stays, unless you choose Save and remove old.") }),
        ("detailers", "Detailers", new[] {
            ("What they do", "When you press Finish, each detailer finds one part, such as the face or the hands, and redraws it up close. That makes small parts sharp."),
            ("Change them", "Use the tick to switch one on or off. If a part looks different from the draft, lower How much to change. If a part is missed, lower How sure."),
            ("Add one", "You need a detector file: a YOLO model that ends in .pt. Only add files from a source you trust.") }),
        ("setup", "Set up models", new[] {
            ("What it is for", "The app draws with model files made by others. They are large, so they do not come with the app. This screen gets them for you. You find it in Advanced, under Set up models."),
            ("Download", "Tick the parts you want and press Download. You then see every file, the site it comes from and its licence. Nothing happens until you confirm. Each file is checked when it arrives."),
            ("Do it yourself", "\"I will download them myself\" lists the page, name and folder of every file. Put the files there, or use Add a file: the app knows a file by its content and puts it in the right place."),
            ("You already have ComfyUI", "\"Use the files of a ComfyUI\" looks in its folder for what is missing. Files on the same drive are shared, so they take no extra room."),
            ("Another model", "The app is designed for the WAI Illustrious model. Other Illustrious models also work, but pictures can look different. Use Add a file to choose yours."),
            ("What you can leave out", "Animations need AniSora, which is very large. Same face and clothes, Poses and Better cut-outs are recommended, but the app also draws without them.") }),
        ("advanced", "Advanced", new[] {
            ("Model", "The app is designed for WAI Illustrious v16.0 and uses it when it is there. Tick \"Use another model\" to choose one of your own, and untick it to go back. Other Illustrious models also work, but pictures can look different."),
            ("LoRAs", "Small add-ons for the model, such as a style or a kind of background. Put the file in the LoRAs folder, press the refresh button and tick it. 0.6 to 1 is a normal strength. Many LoRAs need trigger words: you find them where you downloaded the file."),
            ("LoRAs for animations", "These teach AniSora a movement or an effect, such as a spin or wind. Look for LoRAs for Wan 2.2 I2V 14B. Most are two files, one with high and one with low in the name. Put both in the LoRAs folder, press the refresh button and tick the LoRA: the app recognises the pair. LoRAs for pictures do not work for animations, and the other way round."),
            ("Characters or wallpapers", "\"Use it for\" limits a LoRA. One that draws backgrounds is best used for wallpapers only.") }),
        ("words", "Prompts and words", new[] {
            ("Writing a prompt", "Use short words separated by commas, such as: red hair, green eyes, blue coat, smile, sitting. Suggestions appear while you type. (blue coat:1.2) makes something stronger. {red|blue} picks one at random."),
            ("Words in this app", "Draft: a quick first drawing, not finished yet.\nShared prompt: words that every picture with a rating gets, such as the drawing style.\nNegative prompt: what should not be in the picture.\nSeed: the number behind the randomness. The same seed and prompt give the same picture.\nTemplate: the text a new prompt starts with."),
            ("If something looks wrong", "Hands or face: use Edit on that part.\nThe pose is ignored: remove words that say something else, or use Set a pose.\nThe wrong clothes: check the prompt, or choose \"Different clothes each time\".\nMore help: README.txt in the app's folder.") }),
    };
    public void Help(string topic)
    {
        string at = Topics.Any(t => t.key == topic) ? topic : "start"; var list = new StackPanel { Width = 170, Margin = new Thickness(0, 0, 18, 0) }; var text = new ScrollViewer { Height = 470, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(0, 0, 8, 0), Focusable = false };
        void show()
        {
            list.Children.Clear(); foreach (var t in Topics.OrderBy(t => Array.IndexOf(new[] { "start", "create", "rules", "words", "edit", "library", "sheets", "wall", "detailers", "advanced", "setup" }, t.key))) { var k = t.key; var b = B(T(t.name, k == at ? "lemon" : "text"), () => { at = k; show(); }, "plain", "Shows the help about " + t.name); b.HorizontalContentAlignment = HorizontalAlignment.Left; b.Margin = new Thickness(0, 0, 0, 3); if (k == at) b.Background = Brush("raise"); AutomationProperties.SetName(b, "Help: " + t.name); list.Children.Add(b); }
            var now = Topics.First(t => t.key == at); text.Content = Col(16, H2(now.name), now.parts.Select(p => Col(4, T(p.head, "text", 14, true), T(p.text)))); text.ScrollToTop();
        }
        show(); DockPanel.SetDock(list, Dock.Left);
        new Dialog("Help", d => Col(14, new DockPanel { Children = { list, text } }, Bar(B("Close", () => d.Close(), "main"))), 800).ShowDialog();
    }
}
