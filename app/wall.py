"""Wallpapers: a character from the library, drawn together with a background, in the size of a screen. Or the library picture itself, with a scene drawn around it (around.py)."""
import io
import math
import os
import random
import re
import shutil
import time
from functools import lru_cache

from PIL import Image, ImageFilter
from PIL.PngImagePlugin import PngInfo

import around
import detail
import face
import group
import mix
import store
import style

# (shape, [(width, height, what for)])
SIZES = [("Widescreen 16:9", [(1920, 1080, "Full HD"), (2560, 1440, "QHD"), (3840, 2160, "4K")]),
         ("Laptop 16:10", [(1920, 1200, ""), (2560, 1600, ""), (3840, 2400, "")]),
         ("Ultrawide 21:9", [(2560, 1080, ""), (3440, 1440, ""), (5120, 2160, "5K")]),
         ("Super ultrawide 32:9", [(3840, 1080, ""), (5120, 1440, "")]),
         ("Laptop 3:2", [(2160, 1440, ""), (2880, 1920, "")]),
         ("Phone 9:16", [(1080, 1920, "Full HD"), (1440, 2560, "QHD"), (2160, 3840, "4K")]),
         ("Tall phone 9:19.5", [(1170, 2532, ""), (1290, 2796, ""), (1440, 3120, "")]),
         ("Tall phone 9:20", [(1080, 2400, ""), (1440, 3200, "")]),
         ("Tablet 4:3", [(2048, 1536, ""), (2732, 2048, "")]),
         ("Tablet upright 3:4", [(1536, 2048, ""), (2048, 2732, "")]),
         ("Square 1:1", [(2048, 2048, ""), (3000, 3000, "")])]
LEAST, MOST, WIDE, TALL = 640, 5120, 3.6, 2.4
PLACES = {"left": .27, "centre": .5, "right": .73}
SHOTS = {"full": "full body, wide shot", "far": "(full body, very wide shot:1.2), scenery focus", "thigh": "cowboy shot", "upper": "upper body", "face": "portrait, close-up"}
LIGHTS = {"morning": "morning light, soft sunlight, light rays", "golden": "golden hour, sunset, warm lighting, orange sky", "overcast": "overcast, soft diffused lighting",
          "rain": "rain, wet, reflections", "night": "night, dark, moonlight, starry sky", "neon": "night, neon lights, colorful lighting"}
# tags of a cut-out character, which have no place in a picture with a background
PLAIN = re.compile(r"^(?:(?:white|simple|grey|gray|plain|transparent|blank|green|two-tone|gradient) background|thick outlines?|white outline|outline|sticker|die-cut sticker|no background|isolated)$", re.I)
SCENERY = re.compile(r"^(?:scenery|bed|pillow|couch|carpet|ground|shadow|vehicle|background|detailed background|indoors|outdoors|furniture|chair|table|floor|plant|tree)$", re.I)
# what does not go with one character on a white page
COMPANY = re.compile(r"^(?:[2-6]\+?(?:girls?|boys?)|multiple (?:girls|boys)|1other|couple|hetero|yuri|yaoi|group|crowd|people|everyone|faceless male)$", re.I)
BACKDROP = re.compile(r"^(?:.*\bbackground|scenery(?: focus)?|indoors|outdoors|(?:.* )?(?:landscape|cityscape|skyline)|(?:blue|night|starry|cloudy|orange|purple|sunset|evening|gradient) sky|sky|horizon)$", re.I)
AVOID = "(simple background, white background, border, frame, split screen, multiple views, 2girls, multiple girls, outline:1.2), (green theme, yellow theme, limited palette, high contrast, neon palette, oversaturated:1.2)"  # the second part: without it dark scenes turn green or yellow all over

READY = """# The backgrounds in Scene and Wallpaper, one per line:  Name [themes] | tags
# Between the brackets stand the themes a background belongs to; only those are offered for a character. Without brackets it is for themes that have none of their own.
Beach at sunset [beach] | beach, ocean, waves, sand, palm tree, sunset, orange sky, clouds
Tropical bay [beach] | tropical beach, turquoise water, palm tree, blue sky, cumulonimbus cloud, summer
Pool terrace [beach, party] | poolside, pool water, deck chair, parasol, blue sky, hotel, summer
City street [contemporary, tv, work] | city, street, storefront, crosswalk, trees, sunlight, depth of field
Coffee shop [contemporary, work, culinary, mom_wife] | cafe, indoors, window, wooden table, potted plant, warm lighting, cozy
Rooftop at dusk [contemporary, party, milf, sexy] | rooftop, cityscape, skyline, dusk, city lights, string lights
Cosy living room [mom_wife, milf, contemporary] | living room, indoors, bookshelf, potted plant, window, curtains, warm lighting
Flower garden [mom_wife, gardeners, contemporary] | flower field, garden, flowers, petals, sunlight, trees, blue sky
Cherry blossoms [feudal_japan, beastkin] | cherry blossoms, petals, park, path, river, spring
Snowy village [winter_holiday] | snow, snowing, village, houses, winter, warm window light, evening, mountains
Enchanted forest [fantasy, beastkin, mythic, adventure] | enchanted forest, glowing mushrooms, fireflies, giant trees, light rays, mist
Castle in the mountains [fantasy, medieval] | castle, mountains, waterfall, floating islands, clouds, fantasy landscape
Throne hall [medieval, fantasy, gothic] | throne room, stone pillars, banners, torches, red carpet, stained glass
Ancient temple [ancient, mythic, adventure] | ancient ruins, marble columns, temple, overgrown, ivy, blue sky
Above the clouds [mythic, superhero] | sea of clouds, golden light, floating temple, sky, light rays, stars
Gothic cathedral [gothic] | gothic architecture, cathedral, stained glass, candles, moonlight, roses, mist
Moonlit graveyard [gothic] | graveyard, full moon, bare trees, iron fence, fog, bats, purple sky
Clockwork workshop [steampunk] | steampunk, gears, brass pipes, workshop, steam, lamps, blueprints
Airship harbour [steampunk, adventure] | airship, harbor, victorian city, clouds, sunset, smoke
Neon alley [cyberpunk] | cyberpunk city, neon signs, alley, rain, wet street, reflections, night, holograms
Skyline of the future [cyberpunk, scifi, videogame] | futuristic city, skyscrapers, flying cars, night, city lights, holograms
Starship bridge [scifi] | spaceship interior, large window, space, planet, stars, control panels, blue lights
Alien planet [scifi] | alien landscape, giant planet in sky, crystals, stars, aurora, purple sky
Desert town [western] | wild west town, desert, wooden buildings, cactus, canyon, sunset, dust
Canyon road [western, wasteland, adventure] | canyon, desert, red rocks, road, blue sky, clouds
Ruined city [wasteland, military] | ruins, overgrown buildings, rusted cars, dust, orange sky, post-apocalypse
Hangar [military] | hangar, aircraft, crates, floodlights, concrete floor, open doors, dusk
Deck of a ship [pirate] | ship deck, sails, ropes, ocean, seagulls, sunset, clouds
Treasure cave [pirate, adventure] | cave, treasure, gold coins, lanterns, water, light rays
Rainy city in the fifties [noir] | 1940s city, street lamp, rain, wet street, fog, night, vintage cars
Stadium [sports] | stadium, floodlights, grass field, blue sky, confetti
Gym [sports] | gym, exercise equipment, mirrors, large windows, sunlight
Concert stage [music, nightclub, party] | concert stage, spotlights, speakers, colorful stage lights, confetti
Dance floor [nightclub, strip_club, party] | nightclub, dance floor, disco ball, colorful lights, neon lights, smoke
Velvet lounge [strip_club, nightclub, noir, sexy] | lounge, velvet curtains, stage, spotlights, mirrors, dim lighting
Circus tent [circus] | circus tent, striped curtains, string lights, stage, balloons, confetti
Bakery kitchen [culinary] | kitchen, bakery, bread, shelves, copper pots, window, morning light
Elegant bedroom [boudoir, sexy, sexy_activities, milf] | bedroom, indoors, canopy bed, curtains, candles, large window, moonlight
Hotel suite [sexy, boudoir, sexy_activities] | hotel room, indoors, large window, city lights, night, armchair, lamp
Arcade [videogame, tv] | arcade, arcade cabinets, neon lights, glowing screens, retro
Pixel kingdom [videogame] | fantasy landscape, floating islands, bright colors, blue sky, castle, waterfall
City from above [superhero] | skyscraper rooftop, city lights, night, full moon, clouds, wind
Office with a view [work, professions] | office, desk, large window, city view, bookshelf, sunlight
Hospital hall [professions] | hospital, corridor, large windows, clean, sunlight, potted plant
Television studio [tv] | television studio, stage, studio lights, cameras, screens
Saloon [western] | saloon interior, wooden bar, swinging doors, oil lamps, wooden floor, dust, sunlight
Field camp [military] | military camp, tents, crates, watchtower, flags, dusk, dust
Harbour tavern [pirate] | tavern interior, wooden beams, barrels, lanterns, candles, window, ocean view
Clock tower [steampunk] | clock tower interior, giant clock face, gears, brass, sunset light, city view
Rooftop in the rain [cyberpunk] | rooftop, cyberpunk city, rain, neon signs, antennas, night, fog
Palace on the river [ancient] | ancient egyptian palace, stone columns, palm trees, river, golden sunlight, blue sky
Arena [ancient] | colosseum, arena, sand, stone arches, banners, blue sky, sunlight
Market square [medieval] | medieval town, market stalls, timber-framed houses, cobblestone street, banners, morning
Detective's office [noir] | 1940s office, desk, desk lamp, window blinds, filing cabinet, night, dim lighting
Running track [sports] | running track, stadium seats, blue sky, sunlight, clouds
Basketball court [sports] | basketball court, indoors, hoop, wooden floor, spotlights
Recording studio [music] | recording studio, mixing console, microphones, acoustic panels, warm lighting
Street festival [music, party] | outdoor festival, stage, string lights, food stalls, evening, confetti
Fairground at night [circus] | fairground, ferris wheel, carousel, string lights, night, balloons
Behind the curtain [circus] | backstage, red curtains, costumes, trunks, mirror, warm lighting
Restaurant kitchen [culinary] | professional kitchen, stove, steam, hanging pans, shelves, bright lighting
Farmers market [culinary] | market, vegetable stalls, fruit crates, awnings, sunlight, street
Secret base [superhero] | high-tech headquarters, large screens, hologram, metal walls, blue lights
Desert outpost [wasteland] | desert, scrap metal huts, water tank, rusted cars, dust storm, orange sky
Waterfall in the jungle [beastkin, adventure] | waterfall, jungle, mossy rocks, river, light rays, ferns
Dressing room [boudoir, strip_club] | dressing room, vanity mirror, light bulbs, velvet chair, flowers, folding screen
Building site [work] | construction site, scaffolding, crane, concrete, blue sky, sunlight
Garage [work] | car workshop, tools, workbench, garage, lamps, shelves
Cabaret stage [strip_club] | cabaret stage, red curtains, spotlights, round tables, candles
Wine terrace [milf, sexy] | terrace, vineyard, hills, sunset, wooden table, string lights
Penthouse [sexy_activities, sexy] | penthouse, indoors, large window, city lights, night, sofa, fireplace
Laboratory [professions] | laboratory, glassware, microscopes, shelves, large window, clean, bright lighting
Japanese castle [feudal_japan] | japanese castle, stone wall, cherry blossoms, petals, blue sky, mountains
Shrine path [feudal_japan] | shinto shrine, torii, stone stairs, paper lanterns, forest, light rays, mist
Bamboo garden [feudal_japan] | bamboo forest, japanese garden, pond, stone lantern, wooden bridge, morning mist
Old town by lantern light [feudal_japan] | edo period street, wooden houses, paper lanterns, night, full moon
Snowy forest cabin [winter_holiday] | log cabin, snow, pine trees, snowing, warm window light, night, starry sky
By the fireplace [winter_holiday] | living room, fireplace, christmas tree, gift boxes, garland, candles, warm lighting
Christmas market [winter_holiday] | christmas market, wooden stalls, string lights, snow, evening, town square
Ski slope [winter_holiday] | snowy mountains, ski slope, pine trees, blue sky, sunlight, snow
Art deco ballroom [roaring_twenties] | art deco ballroom, chandelier, grand staircase, gold ornaments, marble floor
Jazz club [roaring_twenties, noir] | 1920s jazz club, stage, piano, round tables, red curtains, dim lighting, smoke
Boulevard with old cars [roaring_twenties] | 1920s city street, vintage cars, art deco buildings, street lamps, evening
Villa garden party [roaring_twenties] | mansion, garden, fountain, string lights, champagne tower, night, fireworks
Pumpkin field [halloween] | pumpkin field, jack-o'-lanterns, scarecrow, full moon, fog, night, orange glow
Haunted house [halloween] | haunted mansion, bare trees, bats, full moon, fog, purple sky, iron gate
Witch's kitchen [halloween] | witch hut interior, cauldron, potion bottles, candles, spell books, green glow
Autumn street at night [halloween] | suburban street, jack-o'-lanterns, autumn leaves, street lamp, night, fog
Race track [motorsport] | race track, grandstand, checkered flags, asphalt, blue sky, sunlight
Pit lane [motorsport] | pit lane, race garage, race car, tires, tools, bright lights
Night race [motorsport] | city race track, floodlights, night, skyline, light trails
Mountain rally road [motorsport] | mountain road, hairpin turn, dust, pine trees, blue sky, clouds
Desert under the stars [desert_nights] | desert, sand dunes, starry sky, crescent moon, night, campfire
Oasis [desert_nights] | oasis, palm trees, pond, sand dunes, tents, sunset, orange sky
Palace of the sultan [desert_nights] | arabian palace, arches, mosaic tiles, fountain, hanging lamps, moonlight
Bazaar [desert_nights] | arabian bazaar, market stalls, colorful carpets, hanging lanterns, spices, warm lighting
Mountain lake | lake, mountains, reflection, pine trees, morning mist, blue sky, clouds
Sunflower field | sunflower field, blue sky, cumulonimbus cloud, sunlight, summer
Starry hill | hill, grass, starry sky, milky way, shooting star, night
Train window | train interior, window seat, countryside, sunlight, clouds
Library with tall shelves | library, bookshelf, ladder, large window, light rays, dust particles
"""


def scenes():
    """The backgrounds to choose from: [{name, prompt, themes}]. The list is the person's: it is only written when it is not there."""
    p = os.path.join(store.settings()["prompts"], "backgrounds.txt")
    if not os.path.isfile(p):
        with open(p, "w", encoding="utf8") as f:
            f.write(READY)
    out = {}
    with open(p, encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            name, bar, text = (x.strip() for x in line.partition("|"))
            m = re.fullmatch(r"(.*?)\s*(?:\[([^\]]*)\])?", name)
            if bar and m[1] and text and not name.startswith("#"):
                out.setdefault(m[1], {"prompt": text, "themes": [x.strip().lower() for x in (m[2] or "").split(",") if x.strip()]})
    return [{"name": k, **v} for k, v in out.items()]


def fitting(theme, rows):
    """The backgrounds that belong to a theme. A theme of the person that no line names gets those of a theme with the same word in it: pirate_queens those of pirate. Only then the ones for every theme."""
    key = re.sub(r"^\d+_", "", theme.lower())
    said = set(re.findall(r"[a-z0-9]+", f"{key} {mix.data().themes.get(theme, '')}".lower()))
    return [x for x in rows if key in x["themes"]] or [x for x in rows if any(set(t.split("_")) <= said for t in x["themes"])] or [x for x in rows if not x["themes"]] or rows


def offered():
    """The backgrounds for the screens, each with all the themes it can be chosen for."""
    rows, every = scenes(), store.themes()
    for x in rows:
        x["for"] = []
    for t in every:
        for x in fitting(t, rows):
            x["for"].append(t)
    return [{"name": x["name"], "prompt": x["prompt"], "themes": x["for"]} for x in rows]


def scene_for(theme, rows=None):
    """A background that belongs to the theme, otherwise one that fits every theme."""
    fit = fitting(theme, rows or scenes())
    if not fit:
        raise store.Problem("The list of backgrounds is empty. Write the background yourself, or add lines to backgrounds.txt in the prompts folder.")
    return random.choice(fit)["prompt"]


def check(w, h):
    try:
        w, h = int(w), int(h)
    except (TypeError, ValueError):
        raise store.Problem("Give the width and height in whole pixels.") from None
    if not (LEAST <= w <= MOST and LEAST <= h <= MOST):
        raise store.Problem(f"The width and height can be {LEAST} to {MOST} pixels.")
    if w / h > WIDE or h / w > TALL:
        raise store.Problem("This shape is too long. The width can be at most 3.6 times the height, and the height at most 2.4 times the width.")
    return w, h


def scene_size(shape):
    """The finished size of a picture from Scene with several people"""
    return {"portrait": (1792, 2688), "landscape": (2688, 1792)}.get(shape, (2432, 1792))


def base(w, h):
    """The size in which the model draws: about 1.2 million pixels in nearly the same shape."""
    sizes = [(a, b) for a in range(576, 2113, 64) for b in range(576, 2113, 64) if 1.0e6 <= a * b <= 1.42e6]
    return min(sizes, key=lambda s: (round(abs(math.log(s[0] / s[1] * h / w)) / .035), abs(s[0] * s[1] - 1.2e6)))


def drop(text, *what):
    """Takes tags out, also out of a group with a weight."""
    def gone(x):
        return not x or any(p.match(x) for p in what)

    def group(m):
        kept = [x.strip() for x in m[1].split(",") if not gone(x.strip())]
        return f"({', '.join(kept)}{m[2] or ''})" if kept else ""
    text = re.sub(r"(?<!\\)\(([^()]*?)(:[\d.]+)?(?<!\\)\)", group, text or "")
    return ", ".join(x for x in (y.strip() for y in text.split(",")) if not gone(x))


def words(p, scene, light, shot):
    """(prompt of the character, common part with the background, the background alone, negative) from the prompt of a library picture"""
    person = drop(p["prompt"], PLAIN, store.FRAMING)
    if not person:
        raise store.Problem("It is not known what this character looks like: the picture has no prompt. Make a new version of it first.")
    common = drop(p["common"].replace("{prompt}", store.MARK).replace("{sticker}", store.MARK), PLAIN, store.FRAMING)
    common = common or f"1girl, solo, adult woman, (mature female:1.2), {store.MARK}, masterpiece, best quality, amazing quality"
    back = ", ".join(x for x in (scene, LIGHTS.get(light, ""), "scenery, detailed background, beautiful lighting") if x)
    a, mark, b = common.partition(store.MARK)
    common = ", ".join(x for x in (a.strip(" ,"), SHOTS[shot], store.MARK if mark else "", back, b.strip(" ,")) if x)
    return person, common, f"(no humans:1.3), {back}, masterpiece, best quality, amazing quality", ", ".join(x for x in (drop(p["negative"], SCENERY, store.FRAMING), AVOID) if x)


def alone(prompt, common):
    """(prompt, common) for a picture from Create: one character and nothing around them, whatever the words say. behind() puts the white page in front."""
    him = store.man(prompt)
    prompt, common = (drop(x, COMPANY, BACKDROP, store.PLACE) for x in (prompt, common.replace("{sticker}", store.MARK)))
    if not him:
        prompt = drop(prompt, re.compile(r"^(?:[12]boys?|solo)$", re.I))
        common = drop(common, re.compile(r"^1boy$", re.I))
    tags = [x.strip().lower() for x in common.split(",")]
    first = [] if common else ["1girl"]
    if "solo" not in tags:
        first.append("solo")
    common = ", ".join(x for x in (*first, common) if x)
    a, mark, b = common.partition(store.MARK)
    return prompt, ", ".join(x for x in (a.strip(" ,"), mark or store.MARK, b.strip(" ,")) if x)


# what a second person, or the same one drawn twice, is called. The weights are measured: with 1.4 and 1.3 the colours go wrong and pairs still come up; more words here gave odd furniture
NOT_TWO = ("multiple girls, multiple boys, 2girls, 2boys, multiple views", 1.1)
COUNTS = re.compile(r"^(?:1girl|1boy|solo)$", re.I)


def single(full, negative, him, weight=1.5):
    """The words that ask for one character come first and weigh the most, and everything that is more than one weighs against it."""
    company = re.compile(rf"^(?:{'|'.join(NOT_TWO[0].split(', '))})$", re.I)
    return f"({'1boy' if him else '1girl'}, solo:{weight}), {drop(full, COUNTS)}", ", ".join(x for x in (f"({NOT_TWO[0]}:{NOT_TWO[1]})", drop(negative, company)) if x)


# the very first words of every picture from Create. Measured with the same seeds: 1.2 gives a white page, strong colours and clean outlines; 1.5 in this place
# washes the colours out and covers everything with fussy shading. A list of places in the negative prompt was not needed
WHITE = "(white background, simple background:1.2)"


def behind(prompt, common, negative, scene, light="", shot="full", appearance=None):
    """(prompt, negative) for the engine: from Create on a white page, from Scene with a background."""
    if not scene:
        full, never = single(*store.final_prompt(*alone(prompt, common), negative, appearance), store.man(prompt), 1.2)
        return f"{WHITE}, {full}", never
    person, common, _, negative = words({"prompt": prompt, "common": common, "negative": negative}, scene, light if light in LIGHTS else "", shot if shot in SHOTS else "full")
    return store.final_prompt(person, common, negative, appearance)


def mend(j):
    """Drafts of 22 December 2026 remember a prompt that washed the colours out. Regenerate and Finish use the good one."""
    was = "(white background, plain background, simple background:1.5), ("
    if str(j.get("full") or "").startswith(was):
        j["full"] = f"{WHITE}, (" + j["full"][len(was):].replace("solo:1.5)", "solo:1.2)", 1)
        j["full_negative"] = str(j.get("full_negative") or "").replace("(scenery, detailed background, architecture, building, landscape, indoors, outdoors:1.2), ", "")


def jobs(r):
    """r: files, width, height, scene (text) or '' for one that fits the theme, light, shot, count. Everything is checked before anything starts."""
    w, h = check(r.get("width"), r.get("height"))
    files, count = list(dict.fromkeys(r.get("files") or [])), max(1, min(10, int(r.get("count") or 1)))
    if not files:
        raise store.Problem("Choose a character first.")
    if len(files) * count > 40:
        raise store.Problem(f"That is {len(files) * count} wallpapers at once. The most is 40, so choose fewer.")
    scene, shot, rows, out = " ".join(str(r.get("scene") or "").split()).strip(" ,"), r.get("shot") or "auto", scenes(), []
    if shot not in SHOTS:
        shot = "thigh" if w >= h * 1.2 else "full"
    place = r.get("place") if r.get("place") in PLACES else "centre"
    items, home = {x["f"]: x for x in store.library()}, store.current()["id"]
    if r.get("together"):
        return _together(files, count, r, w, h, scene, r.get("shot"), rows, items, home)
    if r.get("whole"):
        return _whole(files, count, r, w, h, scene, shot, place, rows, items, home)
    for f in files:
        x = items.get(f)
        if not x:
            raise store.Problem("This picture is not in Characters any more.")
        p = store.prompt_of(f)
        for _ in range(count):
            person, common, empty, negative = words(p, store.choose(scene) if scene else scene_for(x["theme"], rows), r.get("light") or "", shot)
            full, neg = store.final_prompt(person, common, negative)
            out.append({"kind": "wall", "library": home, "old": "", "src": f, "sheet": "", "theme": x["theme"], "rating": x["rating"], "title": x["name"],
                        "stem": f"{store.slug(x['name'])}_{store.slug(x['rating'])}_{x['theme']}",
                        "prompt": person, "common": common, "negative": negative, "full": full, "full_negative": neg, "empty": empty, "place": place, "mode": "wall", "style": style.known(p.get("style")), "w": w, "h": h})
    return out


def _whole(files, count, r, w, h, scene, shot, place, rows, items, home):
    """The picture stays as it is, and the scene is drawn around it. A file can also be a saved wallpaper, "wall:..."."""
    out = []
    for f in files:
        if f.startswith("wall:"):
            x = next((y for y in saved() if "wall:" + y["f"] == f), None)
            with_ = told(x["f"]) if x else ""
        else:
            x = items.get(f)
            with_ = store.prompt_of(f).get("scene") or "" if x else ""
        if not x:
            raise store.Problem("This picture is not there any more.")
        with Image.open(source(f)) as im:
            full = im.mode != "RGBA" or im.getchannel("A").getextrema()[0] > 250
        for _ in range(count):
            # a picture that has a background keeps it: the rest has to match
            one = store.choose(scene) if scene else with_ or ("" if full else scene_for(x["theme"], rows))
            back = ", ".join(y for y in (one, LIGHTS.get(r.get("light") or "", "")) if y)
            full_, neg = words_around(back)
            out.append({"kind": "wall", "whole": True, "library": home, "old": "", "src": f, "sheet": "", "theme": x["theme"], "rating": x["rating"], "title": x["name"],
                        "stem": f"{store.slug(x['name'])}_{store.slug(x['rating'])}_{x['theme']}", "prompt": back or "scenery", "common": "", "negative": "", "full": full_, "full_negative": neg, "empty": back,
                        "shot": shot, "place": place, "mode": "wall", "w": w, "h": h})
    return out


def _together(files, count, r, w, h, scene, shot, rows, items, home):
    """Everybody in one picture, each as in their own picture. into: "scene" saves it in Characters with the first one, otherwise it is a wallpaper"""
    if not group.LEAST <= len(files) <= group.MOST:
        raise store.Problem(f"Choose {group.LEAST} to {group.MOST} pictures to put together. You chose {len(files)}.")
    who, full = [], []
    for f in files:
        x = items.get(f)
        if not x:
            raise store.Problem("One of these pictures is not in Characters any more.")
        with Image.open(source(f)) as im:
            if around.solid(im):
                full.append(x["name"])
        who.append(x)
    if full:
        raise store.Problem(f"Only pictures without a background can be put together. Take off or change the {'one' if len(full) == 1 else 'ones'} of: {', '.join(dict.fromkeys(full))}.")
    themes, order = [x["theme"] for x in who], store.known()
    theme = max(dict.fromkeys(themes), key=themes.count)  # most of them are from there
    rating = max((x["rating"] for x in who), key=lambda g: order.index(g) if g in order else len(order))  # the most revealing one counts
    first, alone = who[0], r.get("into") == "scene"
    names = list(dict.fromkeys(x["name"] for x in who))
    if alone:
        theme, title = first["theme"], first["name"]
    else:
        title = names[0] if len(names) == 1 else f"{names[0]} and {names[1]}" if len(names) == 2 else f"{names[0]} and {len(names) - 1} others"
    out = []
    for _ in range(count):
        one = store.choose(scene) if scene and scene != "auto" else scene_for(theme, rows)
        back = ", ".join(y for y in (one, LIGHTS.get(r.get("light") or "", "")) if y)
        full_, neg = words_around(back, True)  # somewhere to stand
        x = {"whole": True, "group": [{"f": y["f"], "name": y["name"]} for y in who], "library": home, "old": "", "src": files[0], "sheet": "", "theme": theme, "rating": rating, "title": title,
             "stem": f"{store.slug(title)}_{store.slug(rating)}_{theme}", "prompt": back, "common": "", "negative": "", "full": full_, "full_negative": neg, "empty": back,
             "shot": shot if shot in group.TALL else "full", "light": r.get("light") if r.get("light") in LIGHTS else "", "place": "centre", "mode": "wall", "w": w, "h": h}
        out.append({**x, "scene": one, "shape": r["shape"] if r.get("shape") in ("landscape", "portrait") else ""} if alone else {**x, "kind": "wall"})
    return out


def words_around(back, ground=False):
    """(prompt, negative) for what is drawn around a picture that stays as it is"""
    back = store.booru(back).strip(" ,")
    if back:
        store.final_prompt(back, "", "")  # the same check as for every prompt
    return (f"(no humans:1.2), {back + ', ' if back else ''}{'(ground, floor in foreground:1.2), ' if ground else ''}scenery, detailed background, beautiful lighting, masterpiece, best quality, amazing quality",
            f"{around.OTHERS}, {AVOID}, lowres, worst quality, bad quality, blurry")


def source(f):
    return path(f[5:]) if f.startswith("wall:") else store.sticker_path(f)


def told(rel):
    """The words of the background of a saved wallpaper, when they are known."""
    with Image.open(path(rel)) as im:
        return im.info.get("background") or ""


def calm(g, node):
    """Keeps the colours of a whole scene natural. Without this, snow and sky turn neon. Measured: guidance 4.5 with a correction of 0.4."""
    n = "6" + node
    g[n] = {"class_type": "RescaleCFG", "inputs": {"model": g[node]["inputs"]["model"], "multiplier": .4}}
    g[node]["inputs"].update(model=[n, 0], cfg=4.5)


def apart(g, j, folder, width, height):
    """In a wide picture the character gets an area, and the rest is told to be only background. Otherwise people are drawn twice."""
    if width / height <= 1.9 and (j.get("place", "centre") == "centre" or width <= height * 1.2):
        return
    name, part = j["id"] + "_area.png", min(.62, 1.2 * height / width)
    at = PLACES[j.get("place", "centre")] * width
    with Image.new("L", (width, height), 0) as im:
        im.paste(255, (round(at - part * width / 2), 0, round(at + part * width / 2), height))
        im.filter(ImageFilter.GaussianBlur(height * .06)).convert("RGB").save(os.path.join(folder, name))
    g["620"] = {"class_type": "LoadImageMask", "inputs": {"image": name, "channel": "red"}}
    g["621"] = {"class_type": "InvertMask", "inputs": {"mask": ["620", 0]}}
    g["622"] = {"class_type": "CLIPTextEncode", "inputs": {"text": j["empty"], "clip": ["4", 0]}}
    g["623"] = {"class_type": "ConditioningSetMask", "inputs": {"conditioning": ["10", 0], "mask": ["620", 0], "strength": 1.0, "set_cond_area": "default"}}
    g["624"] = {"class_type": "ConditioningSetMask", "inputs": {"conditioning": ["622", 0], "mask": ["621", 0], "strength": 1.0, "set_cond_area": "default"}}
    g["625"] = {"class_type": "ConditioningCombine", "inputs": {"conditioning_1": ["623", 0], "conditioning_2": ["624", 0]}}
    for n in ("13", "73"):
        if n in g:
            g[n]["inputs"]["positive"] = ["625", 0]
    for n in ("203", "221"):  # the face and clothes of the library picture also stay in that area
        if n in g:
            g[n]["inputs"]["attn_mask"] = ["620", 0]


def graph(g, j, folder, clothes):
    """g: a copy of the standard graph. The first drawing, and after the review: enlarging, more detail, face, eyes and hands, and the exact size."""
    bw, bh = base(j["w"], j["h"])
    if j.get("whole"):
        with Image.open(source(j["src"])) as im:
            out = around.graph(g, j, folder, im.convert("RGBA"), (bw, bh), PLACES[j["place"]])
        for n in ("13", "73"):
            if n in out:
                calm(out, n)
        return out, {}
    g["10"]["inputs"]["text"], g["11"]["inputs"]["text"] = j["full"], j["full_negative"]
    how = {k: v for k, v in g["13"]["inputs"].items() if k in ("steps", "cfg", "sampler_name", "scheduler")}

    def sample(latent, denoise, steps):
        return {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["10", 0], "negative": ["11", 0], "latent_image": latent, **how, "steps": steps, "seed": j["seed"], "denoise": denoise}}

    def save(image, name):
        return {"class_type": "SaveImage", "inputs": {"images": image, "filename_prefix": f"{j['id']}/{name}"}}
    out = {k: g[k] for k in ("3", "4", "10", "11")}
    if j["phase"] == "finish":
        out["71"] = {"class_type": "LoadImage", "inputs": {"image": f"{j['id']}/{j['draft']} [output]"}}
        image = ["71", 0]
    else:
        out["12"] = {"class_type": "EmptyLatentImage", "inputs": {"width": bw, "height": bh, "batch_size": 1}}
        out["13"] = sample(["12", 0], 1.0, how["steps"])
        out["14"] = {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 2]}}
        image = ["14", 0]
        if j["phase"] == "draft":
            face.put(out, j, folder)
            clothes(out, j, folder)
            calm(out, "13")
            apart(out, j, folder, bw, bh)
            out["70"] = save(image, "draft")
            return out, {}
    mw, mh = round(bw * 1.5 / 8) * 8, round(bh * 1.5 / 8) * 8  # the second drawing is larger: there the background gets its detail
    out["17"] = g["17"]
    out["18"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["17", 0], "image": image}}
    out["19"] = {"class_type": "ImageScale", "inputs": {"image": ["18", 0], "upscale_method": "lanczos", "width": mw, "height": mh, "crop": "disabled"}}
    out["72"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["19", 0], "vae": ["3", 2]}}
    out["73"] = sample(["72", 0], .38, 24)
    out["74"] = {"class_type": "VAEDecode", "inputs": {"samples": ["73", 0], "vae": ["3", 2]}}
    out.update({n: g[n] for n in ("15", "24", "25", "26", "27", "28", "29", "49", "50", "55")})
    out["25"]["inputs"]["image"] = ["74", 0]
    for n in ("49", "50", "55"):
        out[n]["inputs"].update(prompt=drop(j["full"], PLAIN), name=j["stem"], prompt_folder=store.settings()["prompts"])
    steps = detail.apply(out, j, style.details(j.get("style"), detail.load(g)))
    last = out.pop("15")["inputs"]["image"]
    face.put(out, j, folder)
    if j["phase"] == "full":
        clothes(out, j, folder)
        calm(out, "13")
    calm(out, "73")
    apart(out, j, folder, bw, bh)
    if j["w"] * j["h"] > mw * mh * 1.15:
        out["76"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["17", 0], "image": last}}
        last = ["76", 0]
    out["77"] = {"class_type": "ImageScale", "inputs": {"image": last, "upscale_method": "lanczos", "width": j["w"], "height": j["h"], "crop": "center"}}
    out["37"] = save(["77", 0], "wall")
    return out, steps


# ---------------------------------------------------------------- saved wallpapers: theme\Name\rating, like the library
SIZE = re.compile(r"_(\d{3,4})x(\d{3,4})_\d{5}$")


def root():
    return store.settings()["wallpapers"]


def path(rel):
    return store.inside(root(), rel)


def saved():
    out = []
    for d, _, fs in os.walk(root()):
        part = os.path.relpath(d, root()).replace(os.sep, "/").split("/")
        for f in fs if len(part) == 3 else []:
            m = SIZE.search(os.path.splitext(f)[0])
            if f.lower().endswith(".png") and m:
                out.append({"f": "/".join([*part, f]), "theme": part[0], "name": part[1].replace("_", " "), "rating": part[2], "w": int(m[1]), "h": int(m[2]), "t": os.path.getmtime(os.path.join(d, f))})
    return sorted(out, key=lambda x: -x["t"])


def keep(j, src):
    d = os.path.join(root(), j["theme"], store.slug(j["title"]), j["rating"])
    os.makedirs(d, exist_ok=True)
    with store.lock:
        used = [int(m[1]) for f in os.listdir(d) if (m := re.search(r"_(\d{5})\.png$", f))]
        name = f"{j['stem']}_{j['w']}x{j['h']}_{max(used, default=0) + 1:05}.png"
        with Image.open(src) as im:  # the words go along, so it can be made wider later
            note = PngInfo()
            note.add_text("background", str(j.get("scene") or j.get("empty") or "").replace("(no humans:1.3), ", ""))
            im.save(os.path.join(d, name), "PNG", pnginfo=note, compress_level=4)
    return "/".join([j["theme"], store.slug(j["title"]), j["rating"], name])


def remove(rel):
    src = path(rel)
    if not os.path.isfile(src):
        raise store.Problem("This wallpaper is not there any more.")
    dst = os.path.join(store.DATA, "removed", "wallpapers", *rel.split("/"))
    if os.path.exists(dst):
        dst = f"{dst[:-4]} ({time.time_ns()}).png"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(src, dst)


@lru_cache(maxsize=400)
def thumb(p, stamp):
    with Image.open(p) as im:
        im = im.convert("RGB")
        im.thumbnail((640, 640), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    return b.getvalue()
