SPACELEMON STUDIO
Create characters and put them on character sheets. A sheet can be made ready for sticker cutting.

Start: double-click SpaceLemon Studio. Close the window to stop it.
It is a Windows program with its own window. It does not need a browser. It needs the internet only to download model files.
You need Windows 10 or 11 and an NVIDIA graphics card (GTX 16, RTX 20 or newer) with 8 GB or more (about 16 GB for animations), with driver version 580 or newer. Nothing else has to be installed.

THE FIRST TIME
  The app draws with model files that do not come with it. The first start opens a setup screen:
  1. Tick the parts you want. Needed: the model, the finishing tools and the detailers for face, eyes and hands (7.4 GB). Recommended, and ticked for you: faces and clothes, poses,
     reading tags from pictures, better cut-outs (9.2 GB). Optional: animations with AniSora (37 GB).
  2. Press Download. You see every file, the site it comes from (civitai.com or huggingface.co) and its licence. Nothing is
     downloaded until you confirm. You can pause; it continues where it stopped.
  Or press "I will download them myself" for a list of pages, names and folders, "Use the files of a ComfyUI" if you already have
  one, or "Add a file" for a file you downloaded.
  This app is designed for the WAI Illustrious model. Other Illustrious models also work, but pictures can look different.
  Later you find this screen in Advanced, under Set up models.

Most buttons are icons: point at one to see what it does.

HOW TO START
  1. Create: choose a theme, a rating and a character, and press Generate.
  2. Check the draft. Press Finish if you like it, or Regenerate to draw it again.
  3. Press "Save to Characters". Only saved pictures are kept.
  4. Sheets: press "New sheet". The app fills the pages with characters.
  5. Print the sheet, or export it for the Cricut.
The Help button at the top explains every screen. A small i beside a label explains that setting: hold the mouse on it.

THE SCREENS

Create   Make new characters, one or several at once. They go into Characters when you press "Save to Characters".
         Theme: choose "New theme..." to make one in the Prompts tab. Its words are only changed there.
         You build the prompt from booru tags, in four parts. How they look, Pose, Actions
         and Special attributes. Type a tag and press Enter, or press Choose and click tags. Left-click a chosen tag for
         more influence, right-click for less (1.0 is normal). A new character needs a name, a hair colour and an
         eye colour. Once a picture of them is saved, their look can't be changed any more. Finishing one
         discards their other drafts with another look, after asking.
         A picture is a mix of three things:
           Character  who it is and how they look: body, hair, eyes, marks
           Theme      the outfits, expressions and poses, and tags that everybody in the theme gets
           Rating     which outfits of the theme are used, and the shared prompt
         Start with who you want to draw, at the top:
           Existing   click the card to see all characters with their faces. Search by name, theme, or only those with a picture
           New        invent a character
           Multi      many pictures in one go
         Men: New, then Man. They have looks, outfits and poses of their own, and their own files: "02_fantasy (men).txt". What
         makes somebody a man are the words adult man in the look. Their outfits are for PG; other ratings use the same ones.
         Then choose the theme, rating and outfit. Any of them go together. When you choose a character, their own theme is chosen
         too. If you had chosen another theme, that one stays. New characters
         that you keep join the lists, so you can mix them too.
         Outfit:
           Automatic          an outfit that fits the theme and rating, from the words of the Prompts tab.
                              "Another" makes a different one
           a saved outfit     one you made on the Outfits tab. "Wears" shows what they will wear
           The app suggests a pose. Actions and Special attributes stay empty until you add something.
           The random button beside Choose fills in tags that fit the theme and rating. When you change the
           rating, what is filled in changes to tags that fit it. What is empty stays empty.
         The Prompts tab decides which tags are used, how often (never, rarely, normal, regularly or always) and with how much
         impact: click a tag for more, right-click for less.
         Theme: clothes, actions, poses. Rating: how much is shown.
         There you also make your own themes and ratings. Changes are saved at once, and Undo takes them back.
         There is one negative prompt for everything. Edit it in Advanced. Negative, in Create, adds words to it or
         uses only yours, for that picture.
         You can always change the text before you generate. A rating without outfits for a theme uses the PG ones. A theme
         without any outfits gets everyday clothes.
         The look you type stays when the outfit changes.
         The ratings are the folders inside prompts\. The app comes with PG and PG13.
         Names in the app and in folders: PG = sfw, PG13 = nsfw, R = nsfw+, 18+ = nsfw++. These are the app's own names,
         not film ratings: everything from PG13 up is for adults only.
         Import prompts (top of Create) adds prompt files for other ratings: a zip file, a folder or
         text files. You see what is in it first. Your own lines stay, unless you choose to replace them;
         then the old files go to data\removed.
         Pictures keep their rating in Characters, also when its prompts folder is gone.
         "Prompts folder" opens the folder with all of this. The app sees your changes when you come back.
         Multi, with My characters or New ones: make many pictures in one go, up to 100, in every ticked theme and
         rating. Each character looks the same in all of them. "The theme they belong to" is the one they come from.
         "Pick at random" ticks some for you. New characters can get
         random names. Their look: "Same for all" gives everybody the tags you choose. "Spread across them" shares
         them out: choose red, blonde and black hair, and each gets one. What you don't choose is random. More options: tags for every picture, variations
         (everybody is made once for each line) and poses in turn.
         Face: a new picture of a character who is already in Characters follows their face, so they stay the same
         person in another outfit, theme or rating. Choose how closely; the app remembers it. It uses the face
         of the headshot. To choose the face yourself, click a character on a sheet and press
         "Use this face". It also becomes the headshot. Needs an SDXL model, such as Illustrious. Choose Off if a new
         hairstyle or hair colour in the prompt does not come through.
         A character without a picture gets a face first, and the figure follows it. The draft shows that face: "New face" draws
         another one and the drafts with it, "Regenerate" keeps it. When you save the character, later pictures follow it too.
         Any character can go into any theme: the whole look (hair, eyes, skin, body) stays, the clothes, pose and theme prompt
         come from the theme. Clothes of an elf or a cat bring the ears and tail along, unless the character has their own.
         Clothes: the first picture of a character in a theme, also a draft, is the guide for the next ones in that
         theme: they wear the same clothes, in other poses and ratings. In a batch the others wait for the first draft. A picture
         guides its own rating and more explicit ones, never a milder one. For other clothes, change them in the prompt, choose
         "New outfit every time", or press "Use this outfit" on a character on a sheet. If you discard the first draft, the
         next one becomes the guide.
         "Retry", on the tile of a picture that is being drawn, stops it and starts it again at once with a new seed. Use it when
         the live preview does not look right. After Finish, "Stop" brings the draft back. On a finished picture "Retry" throws it
         away and draws it again; it asks first.
         "Save all" saves everything that is finished and clears it from the page. A picture you save by itself stays until you
         press "Close".
         "Stop all" stops everything that is being made or waiting. "Discard all" throws away the drafts and finished pictures
         you did not save. Your saved characters are not touched by either.
         Reference: choose a picture, and the app reads its tags and fills them in: outfit, pose, actions, and the looks of a
         new character. It needs the part "Read tags from pictures" (467 MB, Advanced, Set up models).
         Create always draws one character on a white page and cuts it out. For a background, use Scene.
         Allow cropping: keeps a character that runs off the picture, with a straight edge on that side. The draft says so.
         Switched off, the app adds "full body, wide shot, very wide shot" to every prompt, leaves out words that ask for less
         (upper body, close-up, portrait), and completes or redraws a character that is still cut off.
         Orientation: Automatic follows the pose. Portrait and Landscape make every new picture upright or wide. Landscape suits lying,
         sitting and wide poses. "Multi" has it under More options.
         A character that is cut off a little gets the missing part added, and the rest of the picture stays as it is. If more
         is missing, it is drawn again by itself, up to 5 times, on another shape or a slightly larger page (up to 3 times
         when you chose the shape or a pose). The best one is used, in the normal size. Not while cropping is allowed, and not for "This picture, with changes".
         Pose: "Set a pose" makes new drafts follow a stick figure. Start from a ready-made pose, a picture or one of your
         characters (only the pose is taken from it), then drag the points. Save a pose to use it again. Regenerate keeps the
         pose. A pose counts for new pictures, not for "This picture, with changes".
         "Save pose" on a draft, a finished picture or a picture in Characters finds its pose and keeps it for later.
Edit     Brush over part of a character and redraw only that part, or crop, erase, restore and paint by hand. The old character
         stays; the edit is saved as a new version. Drafts can be edited before they are finished.
         Remove background: brush over a part where background was left, also a little over the character, and press it.
         Only the flat background there goes. The slider takes less or more; press the button again after you move it.
         The arrow beside it brings back what was removed.
         Magic wand: click an area to mark everything in that colour. Then "Erase marked" (or the Delete key), "Paint marked" or
         "Redraw". The slider decides how different a colour may be.
         Clean the hair: takes away white that was left between curls and strands. New pictures get this when they are finished.
Characters  All your characters by name, each with a headshot. Click one to see it, double-click to see only that character's
         pictures. "Show all pictures" switches to all pictures. Filter by theme, rating and character, or search a name.
         Tick pictures (or Ctrl+click, and Shift+click for a row) and press "Put on a character sheet" to make a new sheet
         with them or add them to one you have. Removed ones go to data\removed.
         "Create new version" opens the Create tab with the character, theme, rating and prompt of the picture filled in. Change
         what you like and press Generate. The picture itself stays.
         "Regenerate selected" draws the ticked pictures again at once, each with its own prompt and a new seed. The results
         appear in Create, where "Save and remove old" swaps them.
         "Show file" opens the folder in Windows with the picture selected.
         Find by tags: type booru tags in the tag box, with commas between them. You see the pictures whose prompt has all of
         them. A minus leaves pictures out: red hair, -glasses.
         Favourites and recent: the star on a character or picture makes it a favourite. The first list above the pictures
         shows only favourites, or what was made or animated lately, newest first.
         Libraries: "New library" makes one with its own pictures, sheets and characters. It starts with no characters,
         or with the names from another library (not their pictures). Choose one in the list at the top to open
         it; new pictures are saved in the library that is open. "Manage libraries" renames them, changes their
         characters, or adds one from another folder. Themes, ratings and outfits are shared by all libraries.
         A new install has no characters yet: you make them. There are also over 2,000 ready-made ones, in words only. To use
         them: Manage libraries, Characters, "Everybody, with the ready-made characters".
         Rating: open a picture and choose another rating, or tick several and use "Change rating to...". The file moves to that
         folder and gets the new name; Undo puts it back. Pictures on a character sheet stay until you take them off it.
         Export character: all pictures of a character as transparent PNG files, with a headshot and a text file, in a folder or
         one zip file. Choose which ratings go along, and whether the prompts do. For a few pictures: tick them, then Export.
         Exports go to "Exported characters" and never replace an older one.
         "Retry" on a picture draws it again at once. "Save as new" keeps both. "Overwrite" puts the new one in its place, also
         on sheets; the old one moves to "Removed pictures", the round arrow above the pictures. There you can bring
         pictures back or delete them for good.
         "Compare" shows two to four pictures side by side. "Collections" are your own groups of pictures.

Queue    Press "Making 3" at the top: change the order, pause, or let long animations start at a time you choose.

Backup   The disk button at the top copies all you made to a folder you choose, and brings back what is missing. It also shows
         what takes up space. "Update" appears beside it when a newer version is on GitHub. The old version is kept in
         data\old_versions.

Animate  (in Characters, and on finished characters in Create) Makes a short moving version of a picture: 1 to 5 seconds with a transparent background, with the timing
         of hand-drawn anime: a drawing stays longer where little happens. Or with fewer drawings, or evenly with 12 or 8 a second. "Suggested for" writes the prompt from the picture
         itself: the looks and clothes, what the character holds and how they stand, their expression and what their prompt says they do.
         "Another" gives another movement; for ratings other than PG it takes the expression and pose of somebody else in the list
         of that theme and rating. Or choose a ready-made movement, or write your own. The
         prompt is written the way AniSora learned them: who is in
         the picture, then the movement step by step, then the hair and clothes, with a fixed camera. Longer animations get more steps. Switch off "Complete my text" to use your text as it is. The prompt is the movement, what the
         rating adds and the clothes of the picture. The result waits in Create. "Save animation" puts it beside the picture as a
         .webp file with the same name; it moves, exports and goes away with the picture. In Characters
         a small play sign marks them, and they play while the mouse is over the thumbnail. "Play animations" switches that off. It uses AniSora V3.2 (Wan 2.2 trained on anime, by
         Bilibili) in engine\ComfyUI\models.
         Every line of the text is a movement of its own, up to four. They follow each other, and each begins and ends as in the picture.
         Quality: Quick is for trying a movement. High draws larger and draws the face again up close. Best is the sharpest and the slowest.
         prompts\animations.txt has the list. Name | what happens. Name [sfw, nsfw] | ... is only offered for those ratings.
         Name | first movement || second movement ... is a sequence.
         "Save as preset" in the Animate window adds a line for you, with the ratings you tick.
         [sfw] | ... is added to every animation of that rating, and [other] | ... to ratings without a line of their own.
Sheets   Make a character sheet from a theme, then print or export it. Click a character to draw it again, or press "Open in
         Create" for all options: what you save there takes the place on the sheet. The bin beside a sheet deletes it.
         Sticker sheet: tick this option for a border around every character. You choose its width and colour, and the export
         gives the size to set in Cricut Design Space. Without it you get the characters as they are. A new sheet starts
         with the choice of your last one.
The bar at the bottom of the window shows how busy the processor (CPU), memory (RAM), graphics card (GPU) and its memory (VRAM)
         are, for all programs together.

         "Make it better" draws a Quick animation again in High or Best with the same movement. In a sequence, one movement can
         be made again. "Export as video" makes an MP4 or GIF.

Outfits  Make outfits by themselves: describe one, or let a theme invent it. Save the ones you like. Choose one in Create,
         under Outfit, to dress any character in it. In Multi you can tick more than one: everybody in every
         outfit, or take turns.
         Reference, in Create: new pictures follow the outfit, or the style and colours, of a picture you choose. The face
         and hair are never copied. Describe the outfit in words too, that works much better.

Scene    Draws your characters in a place. Choose somebody as in Create, then a background: "Fits the theme", one from the
         list, or your own words. Light and weather, and how close we are, can be changed too. The picture is saved whole, in
         Characters. The list is backgrounds.txt in the prompts folder. For exact screen sizes, use Wallpaper.
         Add a second character: two of your characters in one picture, with something they do together.

Style    In Create and Scene: the whole look with one click, such as 90s anime, watercolour or chibi (chibi is for PG only).

On a picture in Characters
         Change outfit: other clothes on the same picture. The face, the hair and the pose stay.
         Character card: one page with front, side and back, four expressions, colours and a profile. Always PG. Saved in
         the folder Character cards.

Wallpaper  Draws a saved character with a complete background, in the size of a screen: widescreen, laptop, ultrawide,
         phone, tablet, square, or your own width and height up to 5120 pixels (32:9 too). In wide pictures you choose where the character stands. Every wallpaper shows one character, who keeps
         the looks and clothes of the saved picture and gets a new pose. Check the draft, press Finish, then save it.
         "Use the picture itself" keeps the picture exactly as it is and draws the scene around it. A picture with a
         background is made wider or taller. "Other size" under a saved wallpaper does that too.
         prompts\backgrounds.txt has the list. Name [themes] | tags. The themes between the brackets
         decide for which characters it is offered, here and in Create.
Story      A short anime film of up to 30 seconds with one or two of your characters, without sound. Choose who is in it and
         a ready-made story, change the shots, press Draw the pictures or Quick preview, then Make the film. It is saved as an MP4 in the
         folder Stories. For characters that move you need an NVIDIA card with 12 GB or more, 32 GB of normal memory, and
         the animation files (Advanced, Set up models). Otherwise the camera glides over the drawn pictures.
         Redo one picture or one movement at any time; what did not change is used again.
Detailers  The close-up repairs done when a character is finished. Switch them on or off, change their order and strength,
         or add your own with a YOLO detection model (.pt). Only add files from a source you trust.
Advanced  Another model instead of WAI Illustrious v16.0, which the app is designed for, Set up models, and LoRAs: switch them on, set the strength, the
         trigger words, and whether they are used for characters, wallpapers or both.
         LoRAs for animations have their own list. They must be made for Wan 2.2 I2V 14B (Wan 2.1 14B often works too). Two files
         with high and low in their names are used as one. They count for new animations, at most 3 at a time.

Prompts take booru tags (long_hair, blue_eyes) and suggest them while you type. The look of a new character starts empty:
describe it, or press Random look. Generate works once there is a description.
Mouse wheel: zooms in the Edit screen and in the whole picture. Drag to move.
Folders (top): opens the folders for models, LoRAs and detector files. Press the refresh button in Advanced after adding files.

Review drafts (top): stops after the first drawing. Press Finish to enlarge, detail and cut it out, or Regenerate to draw
         it again. In a batch, tick the drafts to draw again. Switch it off to go straight to the finished character.
Live preview (top): shows the picture while it is being made.

Where things are
  library\              all your characters: theme\Name\rating
  wallpapers\           saved wallpapers: theme\Name\rating
  libraries\            the libraries you made yourself, one folder each. Example comes with the app
  Cricut sheets\        exported sheets
  data\settings.json    folders, model and LoRAs. model_folders lists other folders with models
  prompts\              characters, themes and ratings, as plain text:
    characters\         Name, job | look. The file is the theme they come from
    themes\             tags for everybody in a theme
    rules\              themes and ratings you changed in the Prompts tab: each tag with how often it is used, and its impact
    sfw\, nsfw\ ...     one folder for each rating, with rating.txt (shared prompt) and
                        for each theme: Name | outfit, expression, pose
  data\detailers.json   the detailers
  data\poses\           the poses you saved
  data\faces\           the faces that were drawn first for new characters
  data\wardrobe\        the outfits you made on the Outfits tab
  data\references\      the last reference pictures you used
  data\clothes.json     the pictures you chose with "Use this outfit"
  data\faces.json       the faces you chose with "Use this face"
  data\libraries\       characters, sheets, chosen faces and clothes, and removed pictures of the libraries you made
  data\strips\          small copies of animations for the window. They are made again if you delete them
  data\heads\           the headshots. They are made again if you delete them
  engine\ComfyUI\models\ultralytics\   the detector files
  data\removed\         characters and sheets taken out of the app
  data\logs\            look here when something goes wrong
  engine\               the included, trimmed ComfyUI
  engine\ComfyUI\models\checkpoints\   put extra models (SDXL or Illustrious) here

tools\build_window.ps1 makes SpaceLemon Studio.exe again from app\ui (needs the .NET SDK).
tools\make_copy.py makes a clean copy of the app for somebody else: without model files, library, settings or sheets.
tools\get_engine.py puts the engine together from public sources (for developers).
