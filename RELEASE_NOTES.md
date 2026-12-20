**⚠️ 18+.** The app is for adults and contains moderate nudity as standard, in the rating *nsfw*. The rating *sfw* has clothed characters.

## Download

Get **SpaceLemon-Studio-1.3.1.zip** below, unpack it, and double-click **SpaceLemon Studio**. The app gets the rest when it starts for the first time, and asks you first. You need Windows 10 or 11 and an NVIDIA graphics card with 8 GB or more.

Do you have an older version? See [Updating](#updating) at the end.

## Fixed in 1.3.1

- **Men keep a man's face when a picture is finished.** The Face, Eyes and Hands detailers were told to draw a woman, which gave men make-up, lipstick and softer faces. They now get a prompt for a man, with his own beard, stubble, eyebrows and scars.
- Detailers you added yourself for female body parts are skipped for men.

Did you finish pictures of men with 1.3.0? Make a new version of them to get the right face.

Everything below was new in 1.3.0, which this version replaces.

## Highlights

- **Male characters**, with their own looks, outfits and poses
- **Six new themes**, which makes 40
- **Backgrounds in Create**, and every theme has its own
- **Find pictures by tag** in the library
- **Better animations**, and LoRAs for them

## Create

- **Men.** Press *New*, then *Man*. There are also 117 ready-made men in 37 themes, each with an outfit of his own; 74 of them have a second one. The list of characters can show women, men or everybody. The outfits for men are written for *sfw*; the other ratings use the same ones.
- **New themes:** feudal Japan, winter holiday, roaring twenties, Halloween, motorsport and desert nights, with ten women and four men each.
- **Backgrounds.** Keep a character cut out, or have them drawn in a complete scene: one that fits the theme, one from the list, or your own words. There are 101 backgrounds, and you only see those that belong to the theme.
- **Portrait or landscape.** Choose the shape, or let it follow the pose.
- **Fewer characters that are cut off.** If a little is missing, the app draws the missing part onto the picture. If more is missing, it draws the character again with more room.
- **Retry.** Does the preview look wrong? Stop the drawing and start it again with one click.
- *Allow cropping* is now on the Create page.

## Library

- **Find by tags.** Type `red hair, glasses` to see the pictures made with both tags, or `red hair, -glasses` to leave glasses out. Suggestions appear while you type.
- **Animations play when you point at them,** no longer all at once. A small play sign shows which characters have one.

## Animations (optional)

- The suggested movement is written from the picture's own prompt: looks, clothes, pose, and what the character holds. It follows the way AniSora was trained.
- **LoRAs for animations** have their own list in *Advanced*. They must be made for Wan 2.2 I2V 14B. Two files with *high* and *low* in their names are used as one.
- Florence is no longer needed, which saves a download of more than 3 GB.

## Wallpapers

- Only backgrounds that belong to the theme of your characters are offered.
- Dark scenes no longer turn green or yellow all over.

## Also new

- A bar at the bottom shows how busy the processor, memory, graphics card and its memory are.
- The help in the app and the readme describe everything above.

## Changed

- **LoRAs are only read from the app's own folder,** `engine\ComfyUI\models\loras`. If you used LoRAs from another folder, copy them there.

## Updating

1. Close the app. If you changed text files in the `prompts` folder, make a copy of that folder first: files with the same name are replaced.
2. Unpack the new version over the old one.
3. Start the app. It asks to download a new drawing engine once, about 2.5 GB. Your models, library, sheets and settings stay.

If you used Florence, you can delete its folder `engine\ComfyUI\models\LLM` to free space.

**All changes:** https://github.com/edgeofsanity76/SpaceLemon/compare/v1.2.0...v1.3.1
