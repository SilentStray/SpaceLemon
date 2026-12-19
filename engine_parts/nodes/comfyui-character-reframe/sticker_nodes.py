"""Sticker sheets: cut characters out, give them a white die-cut border and pack them onto a printable page.

Sticker Prompts   -> one prompt (and seed) per line, as a list, so a normal sampler chain runs once per sticker.
Sticker Cutout    -> RGB image + alpha mask (isnet-anime, or an existing transparent PNG's alpha).
Sticker Sheet     -> takes every sticker (list input), sizes them in millimetres, nests the shapes tightly on
                     A4 / A3 / Letter / custom pages, and saves print PNGs (with DPI), a PDF at exact page size,
                     SVG cut lines (mm) for cutting machines, and one transparent PNG per sticker.
"""

import json
import math
import os
import random
import re
import zlib

import cv2
import numpy as np
import torch
from PIL import Image

try:
    import folder_paths
except ImportError:  # offline tests
    folder_paths = None

MM_PER_IN = 25.4

PAGES = {
    "A4 (210 x 297 mm)": (210.0, 297.0),
    "A3 (297 x 420 mm)": (297.0, 420.0),
    "A5 (148 x 210 mm)": (148.0, 210.0),
    "A6 (105 x 148 mm)": (105.0, 148.0),
    "Letter (8.5 x 11 in)": (215.9, 279.4),
    "Legal (8.5 x 14 in)": (215.9, 355.6),
    "Photo 4 x 6 in": (101.6, 152.4),
    "Photo 5 x 7 in": (127.0, 177.8),
    "Cricut print-then-cut area (6.75 x 9.25 in)": (171.45, 234.95),
    "custom (use custom_width_mm / custom_height_mm)": None,
}

# name | prompt. Lines starting with # are skipped.
DEFAULT_STICKERS = r"""# SET 1: FANTASY
Elf archer | elf, pointy ears, blonde hair, long hair, green eyes, green cloak, leather armor, boots, holding bow \(weapon\), quiver
Fire mage | red hair, wavy hair, orange eyes, black robe, witch hat, fire
Lady knight | knight, brown hair, short hair, armor, red cape, holding sword, sword over shoulder
Dragon girl | dragon girl, dragon horns, dragon tail, purple hair, yellow eyes, black dress
Mermaid | mermaid, aqua hair, long hair, blue eyes, shell bikini, sitting
Vampire queen | vampire, white hair, long hair, red eyes, black dress, black cape, wine glass, holding cup
Forest fairy | fairy, fairy wings, green hair, short hair, green dress, barefoot, heart
Angel | angel, feathered wings, halo, blonde hair, long hair, white dress
Demon girl | demon girl, demon horns, demon tail, black hair, red dress, thigh boots
Ice queen | blue hair, long hair, crown, blue dress, snowflakes
Necromancer | green hair, long hair, hooded robe, black robe, holding staff, skull
Valkyrie | valkyrie, blonde hair, braid, winged helmet, gold armor, holding polearm, spear, shield

# SET 2: ACTION AND ADVENTURE
Ninja | ninja, black hair, ponytail, red scarf, black bodysuit, kunai
Samurai | samurai, black hair, long hair, blue kimono, hakama, katana, sheathed
Pirate captain | pirate, brown hair, curly hair, pirate hat, red coat, boots
Space pilot | grey hair, bob cut, blue eyes, spacesuit, unworn helmet, two-finger salute
Cyberpunk hacker | cyberpunk, pink hair, undercut, head-mounted display, black jacket, sitting, indian style, holographic interface
Superhero | superhero costume, blonde hair, short hair, blue bodysuit, red cape, floating cape
Treasure hunter | dark skin, dark-skinned female, brown hair, braid, hat, brown shorts, backpack, holding map
Cowgirl | cowgirl \(western\), red hair, cowboy hat, denim vest, jeans, cowboy boots
Mecha pilot | bodysuit, orange hair, short hair, white bodysuit, unworn helmet, holding, thumbs up
Boxer | brown hair, high ponytail, sports bra, shorts, boxing gloves
Kunoichi archer | grey hair, long hair, miko, red hakama, holding bow \(weapon\), quiver
Monster hunter | aqua hair, short hair, fur-trimmed armor, weapon on back

# SET 3: EVERYDAY AND JOBS
Barista | brown hair, ponytail, freckles, white shirt, green apron, jeans, holding cup, coffee
Skater | aqua hair, short hair, beanie, oversized clothes, hoodie, cargo pants, holding skateboard
Gamer | pink hair, twintails, headphones, hoodie, leggings, sitting, indian style, holding controller, game controller
Detective | brown hair, bob cut, trench coat, holding magnifying glass
Chef | chef, red hair, hair bun, chef hat, double-breasted, holding frying pan, ok sign
Florist | blonde hair, braid, sundress, apron, holding bouquet
Librarian | glasses, brown hair, long hair, sweater, long skirt, holding book
Mechanic | dark skin, dark-skinned female, curly hair, bandana, blue overalls, holding wrench
Nurse | nurse, pink hair, nurse cap, white dress, holding clipboard
Scientist | purple hair, messy hair, goggles on head, lab coat, holding flask
Artist | orange hair, short hair, beret, overalls, holding paintbrush, paint, paint splatter on face
Office lady | office lady, black hair, bob cut, grey suit, pencil skirt, high heels, holding tablet pc

# SET 4: MUSIC, DANCE AND SPORT
Rock guitarist | black hair, messy hair, leather jacket, torn jeans, playing guitar, electric guitar
Pop idol | idol, pink hair, long hair, blue dress, frills, holding microphone
DJ | grey hair, headphones, crop top, baggy pants
Ballerina | ballerina, hair bun, tutu, ballet slippers
Drummer | red hair, short hair, tank top, plaid skirt, holding drumsticks
Violinist | blue hair, long hair, black dress, playing instrument, violin
Cheerleader | cheerleader, blonde hair, ponytail, red skirt, crop top, holding pom poms
Surfer | tan, blonde hair, wetsuit, holding surfboard
Yoga teacher | brown hair, hair bun, sports bra, yoga pants
Tennis player | brown hair, visor cap, white dress, tennis racket, holding racket
Figure skater | purple hair, hair bun, blue dress, ice skates
Snowboarder | black hair, twin braids, ski goggles, winter clothes, holding snowboard, thumbs up

# SET 5: CUTE AND SEASONAL
Cat girl | cat girl, cat ears, cat tail, black hair, yellow eyes, oversized clothes, sweater
Bunny girl | rabbit girl, rabbit ears, white hair, long hair, pink dress, holding carrot
Fox shrine maiden | fox girl, fox ears, fox tail, orange hair, miko, red hakama, holding fan, folding fan
Wolf girl | wolf girl, wolf ears, wolf tail, grey hair, plaid shirt, shorts
Sleepyhead | blue hair, messy hair, pajamas, holding pillow, rubbing eyes
Santa helper | santa costume, red dress, red hair, curly hair, santa hat, boots, holding gift
Pumpkin witch | witch, orange hair, witch hat, purple dress, striped thighhighs, holding broom, jack-o'-lantern
Spring picnic | brown hair, straw hat, yellow dress, sundress, sitting, holding food, strawberry
Summer festival | black hair, hair up, yukata, floral print, candy apple, holding food
Autumn walk | red hair, long hair, scarf, long coat, boots, holding leaf, maple leaf
Snow day | white hair, earmuffs, winter clothes, mittens, snowman
Birthday girl | blonde hair, party hat, polka dot dress, holding cake, birthday cake"""

# one of these lines is picked at random for each sticker
DEFAULT_EXTRA = r"""hand on own hip, smile
waving, smile, open mouth
v, one eye closed, smile
head tilt, light smile
thumbs up, grin
hand on own cheek, light smile
looking back, smile
leaning forward, one eye closed, smile
index finger raised, smile, open mouth
hand on own chest, light smile
arm up, happy, open mouth
tongue out, one eye closed
hand up, laughing, closed eyes
leaning to the side, waving, smile
two-finger salute, grin
finger to own chin, looking up, light smile
adjusting hair, light smile
hand in pocket, head tilt, smile
pointing at viewer, one eye closed, grin
blush, light smile, head tilt"""

# no 'sticker' tag: it makes the model draw little stickers on clothes and its own white outline
DEFAULT_COMMON = ("1girl, solo, adult woman, (full body:1.2), wide shot, (white background:1.3), simple background, "
                  "masterpiece, best quality, absurdres")


# ----------------------------------------------------------------------------------------------- prompts
RATINGS = ("sfw", "nsfw", "nsfw+", "nsfw++")


def _character(label):
    """"Mara Voss, nsfw+, western, sheriff" -> "Mara Voss". Any other sticker name is not a character: ""."""
    parts = [p.strip() for p in (label or "").split(",")]
    return parts[0] if len(parts) == 4 and parts[1] in RATINGS else ""


def _theme(label, file=""):
    """Folder name of a sticker: "nsfw/04_western_nsfw.txt" -> "western". Typed stickers: the third part of the label."""
    if file:
        name = re.sub(r"\.txt$", "", file.split("/")[-1], flags=re.I)
        return re.sub(r"^\d+_", "", re.sub(r"_nsfw\+*$", "", name, flags=re.I))
    return [p.strip() for p in label.split(",")][2] if _character(label) else ""


def _slug(text, fallback="sticker"):
    """Safe file name from a sticker name, or from a file path (folder loader)."""
    text = str(text or "")
    if os.path.splitext(text)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        text = os.path.splitext(text.replace("\\", "/").rsplit("/", 1)[-1])[0]
    text = re.sub(r"[^\w+-]+", "_", text.strip()).strip("_")[:80]
    return text or fallback


NO_FILE = "(type in the boxes)"
DEFAULT_NEGATIVE = (
    "nsfw, nude, child, loli, aged down, 1boy, multiple girls, bad anatomy, bad hands, extra digits, fewer digits, "
    "missing finger, extra arms, multiple views, scenery, shadow, gradient background, text focus, signature, "
    "watermark, artist name, logo, border, cropped, out of frame, sticker, outline, worst quality, low quality, "
    "lowres, jpeg artifacts")


def _prompt_dir(folder=""):
    """The prompt folder: empty = ComfyUI/input/sticker_prompts, a short name = inside ComfyUI/input, or a full path."""
    folder = (folder or "").strip().strip('"').strip()
    if folder_paths is None:
        return folder
    return os.path.normpath(os.path.join(folder_paths.get_input_directory(), os.path.expanduser(folder or "sticker_prompts")))


def _prompt_files(folder=""):
    """Text files in the prompt folder and its subfolders, as "subfolder/name.txt"."""
    d = _prompt_dir(folder)
    files = []
    for root, dirs, names in os.walk(d):
        sub = os.path.relpath(root, d)
        if sub != "." and sub.count(os.sep) >= 1:              # two levels are enough; never scan a whole drive
            dirs.clear()
        files += [os.path.relpath(os.path.join(root, f), d).replace(os.sep, "/") for f in names if f.lower().endswith(".txt")]
        if len(files) > 1000:
            print(f"[Sticker Prompts] more than 1000 text files in {d}, the rest is ignored")
            break
    order = {"sfw": 0, "nsfw": 1, "nsfw+": 2, "nsfw++": 3, "": 5}           # other folders in between, loose files last
    return sorted(files, key=lambda f: (order.get(os.path.dirname(f), 4), f))


def _sticker_lines(text):
    """Sticker lines of a box or file: blank and # lines skipped, "3x ..." repeated."""
    lines = []
    for raw in (text or "").splitlines():
        line = raw.strip().strip(",")
        if not line or line.startswith("#"):
            continue
        n = 1
        head = line.split(" ", 1)
        if len(head) == 2 and head[0].lower().endswith("x") and head[0][:-1].isdigit():
            n, line = max(1, min(20, int(head[0][:-1]))), head[1].strip()
        lines += [line] * n
    return lines


def _ticked(lists, folder=""):
    """Ticked lists ("sfw/04_western.txt", one per line) -> full paths, only from the prompt folder."""
    names = list(dict.fromkeys(x.strip() for x in (lists or "").splitlines() if x.strip()))
    if not names or folder_paths is None:
        return []
    d = _prompt_dir(folder)
    if not os.path.isdir(d):
        raise ValueError(f"Sticker Prompts: prompt folder not found: {d}")
    have = set(_prompt_files(folder))
    for x in names:
        if x not in have:
            print(f"[Sticker Prompts] list not found, skipped: {x}")
    found = [(x, os.path.join(d, *x.split("/"))) for x in names if x in have]
    if not found:
        raise ValueError(f"Sticker Prompts: none of the ticked lists are in {d}. Press 'refresh lists' and tick again.")
    return found


def _join(text, com):
    """Sticker + common prompt; "{sticker}" in the common prompt marks the place, without it the sticker comes first."""
    if "{sticker}" not in com:
        return ", ".join(p for p in (text, com) if p)
    parts = com.replace("{sticker}", f"\n{text}\n").split("\n")
    return ", ".join(x for x in (p.strip().strip(",").strip() for p in parts) if x)


def _pair(text, com, neg):
    """A sticker with "1boy" shows a couple: the shared "solo" and the negative tags against a partner make way.
    Only for adult stickers; the rest of the negative, the age tags first of all, always stays."""
    split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
    if "1boy" not in split(text):
        return text, com, neg
    if not re.search(r"\badult woman\b", com, re.I):
        raise ValueError("Sticker Prompts: a sticker with 1boy needs 'adult woman' in the common prompt.")
    text = ", ".join(x for x in split(text) if x != "1boy")
    com = ", ".join("1boy" if x == "solo" else x for x in split(com))
    if "1boy" not in split(com):
        com = "1boy, " + com
    off = {"1boy", "sex", "penis"}
    return text, com, ", ".join(x for x in split(neg) if x not in off)


def _read_list(path):
    """Prompt file -> {"STICKERS": ..., "COMMON PROMPT": ..., "NEGATIVE": ...}. A plain list has only stickers."""
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    out, key = {}, None
    for line in text.splitlines():
        m = re.fullmatch(r"\s*-{2,}\s*(STICKERS|COMMON PROMPT|NEGATIVE|ADDITIONAL PROMPTS)\s*-{2,}\s*", line, re.I)
        if m:
            key = m[1].upper()
            out[key] = []
        elif key:
            out[key].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()} if "STICKERS" in out else {"STICKERS": text}


class CharacterReframeStickerPrompts:
    """One sticker per line. Each line is combined with the common prompt; seeds count up from `seed`.

    Outputs are lists, so CLIP Text Encode -> KSampler -> VAE Decode run once per line automatically.
    `Elf archer | prompt...` names the sticker's file; without a name the first words are used.
    A line can start with `3x ` to make three different takes of the same idea.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "stickers": ("STRING", {"multiline": True, "default": DEFAULT_STICKERS,
                                    "tooltip": "One sticker per line: pose, expression, outfit, or a whole "
                                               "different character. '3x ...' repeats a line with new seeds."}),
            "common_prompt": ("STRING", {"multiline": True, "default": DEFAULT_COMMON,
                                         "tooltip": "Added to every line. Put the character's look here if "
                                                    "every sticker is the same character."}),
            "seed": ("INT", {"default": 1, "min": 0, "max": 0xffffffffffffffff}),
        }, "optional": {
            "stickers_per_run": ("INT", {"default": 0, "min": 0, "max": 200,
                                         "tooltip": "Make only this many per run (12 = one set). 0 = the whole list."}),
            "set_number": ("INT", {"default": 1, "min": 1, "max": 100000, "control_after_generate": True,
                                   "tooltip": "Which set to make. On 'increment' every Run makes the next set. "
                                              "After the last set it starts again with new seeds."}),
            "prompt_file": ([NO_FILE] + _prompt_files(), {"default": NO_FILE, "tooltip":
                            "Pick a file from ComfyUI/input/sticker_prompts: it fills the stickers, common prompt "
                            "and negative boxes and sets set_number to 1. The boxes are what is used."}),
            "negative_prompt": ("STRING", {"multiline": True, "default": DEFAULT_NEGATIVE,
                                           "tooltip": "Goes to the Negative node."}),
            "additional_prompts": ("STRING", {"multiline": True, "default": "", "placeholder":
                                              "additional prompts: one per line, one is picked at random for each sticker",
                                              "tooltip": "One prompt per line (pose, expression, accessory...). For every "
                                                         "sticker one line is picked at random and added after its own "
                                                         "prompt. Blank lines and # lines are skipped. A sticker whose "
                                                         "line starts with ! gets nothing added. A line with only --- starts "
                                                         "another group: one line is picked from every group."}),
            "additional_seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff, "control_after_generate": True,
                                        "tooltip": "Decides the random picks. On 'randomize' every Run picks new lines; "
                                                   "'fixed' repeats the same picks."}),
            "lists": ("STRING", {"default": "", "tooltip":
                                 "Filled by the tick boxes. Ticked lists are used instead of the boxes, each with its "
                                 "own common prompt and negative."}),
            "prompt_folder": ("STRING", {"default": "", "tooltip":
                                         "Where the prompt files are: a full path like D:\\\\stickers\\\\prompts, or a folder "
                                         "inside ComfyUI/input. Empty = ComfyUI/input/sticker_prompts. Use subfolders sfw, "
                                         "nsfw, nsfw+ and nsfw++ to get the columns of tick boxes."}),
        }}

    @classmethod
    def IS_CHANGED(cls, lists="", prompt_folder="", **kwargs):
        try:                                                   # an edited list file counts as a change
            return "|".join(f"{x}:{os.path.getmtime(p)}" for x, p in _ticked(lists, prompt_folder))
        except (ValueError, OSError):
            return float("nan")

    @classmethod
    def VALIDATE_INPUTS(cls, prompt_file=NO_FILE):
        return True                                            # only the boxes matter, a deleted file is fine

    RETURN_TYPES = ("STRING", "INT", "INT", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("prompts", "seeds", "count", "names", "negative", "folders")
    OUTPUT_IS_LIST = (True, True, False, True, True, True)           # one negative per sticker: every list has its own
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, stickers, common_prompt, seed, stickers_per_run=0, set_number=1,
            prompt_file=NO_FILE, negative_prompt=DEFAULT_NEGATIVE, additional_prompts="", additional_seed=0, lists="",
            prompt_folder=""):
        lines = []                                             # (line, common prompt, negative, list file)
        for name, path in _ticked(lists, prompt_folder):
            p = _read_list(path)
            com = p.get("COMMON PROMPT", common_prompt or "").strip().strip(",")
            neg = p.get("NEGATIVE", negative_prompt or "").strip()
            lines += [(x, com, neg, name) for x in _sticker_lines(p["STICKERS"])]
        if not lines:
            com, neg = (common_prompt or "").strip().strip(","), (negative_prompt or "").strip()
            lines = [(x, com, neg, "") for x in _sticker_lines(stickers) or [""]]
        first, total, rnd = 0, len(lines), 0
        # every rating of a character has its own seeds, the same seed gives the same composition; others count up
        offsets, seen = [], {}
        for i, (line, _, _, _) in enumerate(lines):
            label = line.lstrip("! ").partition("|")[0].strip()
            who = _character(label)
            again = seen[label] = seen.get(label, -1) + 1
            rating = label.split(",")[1].strip() if who else ""
            offsets.append(zlib.crc32((who if rating == "sfw" else f"{who} {rating}").encode()) % 1000000 + again * 1000003 if who else i)
        if stickers_per_run > 0:
            sets = math.ceil(total / stickers_per_run)
            rnd, k = divmod(max(1, set_number) - 1, sets)
            lines = lines[k * stickers_per_run:(k + 1) * stickers_per_run]
            offsets = offsets[k * stickers_per_run:(k + 1) * stickers_per_run]
            first = k * stickers_per_run                       # every sticker keeps its own seed; new ones each round
            print(f"[Sticker Prompts] set {k + 1} of {sets}: {len(lines)} of {total} stickers")
        groups = [[]]
        for x in (additional_prompts or "").splitlines():
            x = x.strip().strip(",").strip()
            if re.fullmatch(r"-{3,}", x):
                groups.append([])
            elif x and not x.startswith("#"):
                groups[-1].append(x)
        groups, picks = [g for g in groups if g], []
        seeds = [(seed + off + rnd * total) % 0xffffffffffffffff for off in offsets]
        names, texts, folders = [], [], []
        for i, (line, _, _, file) in enumerate(lines):
            fixed = line.startswith("!")                       # this one is complete: add nothing
            line = line.lstrip("! ") if fixed else line
            name, sep, text = line.partition("|")
            text = text.strip().strip(",") if sep else line
            own = text
            label = name.strip()[:40] if sep else f"sticker {first + i + 1}"
            if groups and not fixed:
                # same two seeds = same picks, so a run can be repeated exactly
                rng = random.Random(f"{additional_seed}|{seeds[i]}")
                pick = ", ".join(rng.choice(g) for g in groups)
                text = ", ".join(p for p in (text, pick) if p)
                picks.append(f"{label}: {pick}")
            elif groups:
                picks.append(f"{label}: (nothing added, starts with !)")
            if picks:
                print(f"[Sticker Prompts]   {picks[-1]}")
            names.append(_slug(name if sep and name.strip() else " ".join(own.replace(",", " ").split()[:5])))
            texts.append(text)
            folders.append(_slug(_theme(name if sep else "", file), ""))
        # "{sticker}" in the common prompt marks where the sticker goes, without it the common prompt comes last
        ready = [_pair(text, com, neg) for text, (_, com, neg, _) in zip(texts, lines)]
        prompts = [_join(text, com) for text, com, _ in ready]
        negatives = [neg for _, _, neg in ready]
        if len(set(negatives)) == 1:
            negatives = negatives[:1]                          # same for all: encode it once
        return {"ui": {"sticker_picks": picks},
                "result": (prompts, seeds, len(prompts), names, negatives, folders)}


class CharacterReframeStickerLists:
    """The STICKERS node for prompt files only: tick lists, no text boxes. Everything else comes from the files."""

    @classmethod
    def INPUT_TYPES(cls):
        old = CharacterReframeStickerPrompts.INPUT_TYPES()
        return {"required": {
            "seed": old["required"]["seed"],
            "stickers_per_run": ("INT", {"default": 10, "min": 1, "max": 200, "tooltip": "10 is a good number for 16 GB."}),
            "set_number": old["optional"]["set_number"],
            "prompt_folder": old["optional"]["prompt_folder"],
            "lists": ("STRING", {"default": "", "tooltip": "Filled by the tick boxes."}),
        }}

    @classmethod
    def IS_CHANGED(cls, lists="", prompt_folder="", **_):
        return CharacterReframeStickerPrompts.IS_CHANGED(lists, prompt_folder)

    @classmethod
    def VALIDATE_INPUTS(cls, lists=""):
        return True if lists is None or lists.strip() else "Tick at least one list in the STICKERS node first."

    RETURN_TYPES = ("STRING", "INT", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("prompts", "seeds", "names", "negative", "folders")
    OUTPUT_IS_LIST = (True,) * 5
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, seed, stickers_per_run, set_number, prompt_folder, lists):
        if not lists.strip():
            raise ValueError("Tick at least one list in the STICKERS node first.")
        out = CharacterReframeStickerPrompts().run("", "", seed, stickers_per_run, set_number, negative_prompt="",
                                                   lists=lists, prompt_folder=prompt_folder)["result"]
        return out[0], out[1], out[3], out[4], out[5]


class CharacterReframeStickerDetailPrompt:
    """Own prompt for the vagina detailer, one per sticker.

    It only lets the detailer work on explicit stickers of adults: the sticker prompt has to say "adult woman" and
    "pussy". For every other sticker (sfw, nsfw, kids, anime) the threshold is 1.0, so nothing is found or changed.
    """

    EXPLICIT = re.compile(r"\bpussy\b", re.I)
    ADULT = re.compile(r"\badult woman\b", re.I)
    YOUNG = re.compile(r"\b(child|children|childlike|kid|kids|loli|lolicon|shota|teen|teenage|teenager|toddler|baby|"
                       r"schoolgirl|school uniform|aged down|underage|young girl|little girl)\b", re.I)
    INSERTED = re.compile(r"object insertion|\bfingering\b|\b1boy\b", re.I)          # redrawing would paint the toy, hand or partner out
    COPY = re.compile(r"pubic|shaved pussy|anal hair|^anus$|spread ass|spread pussy|pussy juice|from behind|^on (back|side|stomach)$|^all fours$|"
                      r"^(spread|m) legs$|^legs? up$|^split$|standing split|^(dark|pale|blue|red|green|grey) skin$|^tan$|"
                      r"^scales$|robot joints|thighhighs$|garter", re.I)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "prompt": ("STRING", {"forceInput": True, "tooltip": "From Sticker Prompts 'prompts'."}),
            "detail_prompt": ("STRING", {"multiline": True, "default":
                              "masterpiece, high quality, best quality, (detailed pussy:1.2), (clitoris:1.2), (clitoral hood:1.2), labia, "
                              "anatomically correct, uncensored, close-up, pussy focus, clean lineart, "
                              "smooth shading, vibrant colors", "tooltip": "Only used for the detailed area."}),
            "detail_negative": ("STRING", {"multiline": True, "default":
                                "censored, mosaic censoring, bar censor, blurry, deformed, bad anatomy, extra anus, extra legs, "
                                "penis, sex, object insertion, clothed, panties, text, watermark, worst quality, low quality, lowres"}),
            "confidence": ("FLOAT", {"default": 0.3, "min": 0.05, "max": 0.95, "step": 0.05, "tooltip":
                                     "How sure the detector must be. Lower it if the area is missed, raise it if the "
                                     "wrong spot is changed."}),
            "copy_from_sticker": ("BOOLEAN", {"default": True, "tooltip":
                                  "Add the sticker's own pubic hair, skin and pose tags, so the detail matches the character."}),
        }}

    RETURN_TYPES = ("STRING", "STRING", "FLOAT")
    RETURN_NAMES = ("detail_prompt", "detail_negative", "threshold")
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, prompt, detail_prompt, detail_negative, confidence, copy_from_sticker):
        if not self.EXPLICIT.search(prompt) or not self.ADULT.search(prompt) or self.YOUNG.search(prompt) \
                or self.INSERTED.search(prompt):
            return ("", "", 1.0)
        tags = [x.strip() for x in detail_prompt.replace("\n", ",").split(",") if x.strip()]
        extra = []
        if copy_from_sticker:
            for x in prompt.split(","):
                x = x.strip()
                if self.COPY.search(x.strip("() ").split(":")[0]) and x not in tags and x not in extra:
                    extra.append(x)
        return (", ".join(["1girl, solo, adult woman"] + extra + tags),
                "(child, loli, shota, teen, aged down, childlike:1.4), " + detail_negative.replace("\n", " ").strip(), confidence)


class _VoteDetector:
    """Detector for the Impact Pack detailers. One look at the whole picture misses most drawings and nearly every lying
    pose, so every model looks at three sizes and four turns, and the spot with the most support is used."""

    SIZES, TURNS, LOOK = (640, 960, 1280), (0, 90, 180, 270), 0.05

    def __init__(self, models):
        self.models = models

    def setAux(self, x):
        pass

    @staticmethod
    def _iou(a, b):
        w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        if w <= 0 or h <= 0:
            return 0.0
        return w * h / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h)

    def find(self, pil, threshold):
        """Best box (0..1 of width and height) and its score, or None."""
        looks = []
        turned = [pil.rotate(t, expand=True) if t else pil for t in self.TURNS]
        for k, model in enumerate(self.models):
            for size in self.SIZES:
                for t, im in zip(self.TURNS, turned):
                    b = model.predict(im, conf=self.LOOK, imgsz=size, verbose=False)[0].boxes
                    for conf, box in sorted(zip(b.conf.tolist(), b.xyxyn.tolist()), reverse=True)[:3]:
                        x0, y0, x1, y1 = box
                        for _ in range(t // 90):               # back to the upright picture
                            x0, y0, x1, y1 = 1 - y1, x0, 1 - y0, x1
                        if x1 - x0 < 0.35 and y1 - y0 < 0.35:  # larger = it took the whole body
                            looks.append((conf, (x0, y0, x1, y1), k, (k, size, t)))
        groups = []
        for look in sorted(looks, reverse=True):
            g = next((g for g in groups if self._iou(g[0][1], look[1]) > 0.15), None)
            if g is None:
                groups.append([look])
            elif look[3] not in {x[3] for x in g}:             # one vote per look
                g.append(look)
        if not groups:
            return None
        groups.sort(key=lambda g: -sum(x[0] for x in g))
        g, score = groups[0], sum(x[0] for x in groups[0])
        second = sum(x[0] for x in groups[1]) if len(groups) > 1 else 0.0
        sure = len(g) >= 2 or g[0][0] >= 0.5
        clear = score >= 1.3 * second or len({x[2] for x in g}) > 1
        if score < 2 * threshold or not sure or not clear:
            return None
        top = [x for x in g if x[0] >= 0.5 * g[0][0]]          # average of the strong looks: a steadier box
        weight = sum(x[0] for x in top)
        return tuple(sum(x[0] * x[1][i] for x in top) / weight for i in range(4)), score

    def detect(self, image, threshold, dilation, crop_factor, drop_size=1, detailer_hook=None):
        from impact import utils
        from impact.core import SEG
        h, w = image.shape[1:3]
        items = []
        if threshold < 1.0:                                    # 1.0 = this sticker is not meant to be detailed
            hit = self.find(Image.fromarray((image[0, :, :, :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)), threshold)
            print("[Vagina detector] " + (f"found, score {hit[1]:.1f}" if hit else "nothing certain enough, sticker left as it is"))
            if hit:
                x0, y0, x1, y1 = (int(round(v * s)) for v, s in zip(hit[0], (w, h, w, h)))
                if min(x1 - x0, y1 - y0) > max(1, drop_size):
                    mask = np.zeros((h, w), np.float32)
                    grow = max(0, int(dilation))
                    cv2.ellipse(mask, ((x0 + x1) // 2, (y0 + y1) // 2),
                                (int((x1 - x0) * 0.6) + grow, int((y1 - y0) * 0.6) + grow), 0, 0, 360, 1.0, -1)
                    region = utils.make_crop_region(w, h, (x0, y0, x1, y1), crop_factor)
                    if detailer_hook is not None:
                        region = detailer_hook.post_crop_region(w, h, (x0, y0, x1, y1), region)
                    items.append(SEG(utils.crop_image(image, region), utils.crop_ndarray2(mask, region),
                                     np.float32(min(1.0, hit[1])), region, np.array([x0, y0, x1, y1], np.float32), "vagina", None))
        segs = (h, w), items
        if detailer_hook is not None and hasattr(detailer_hook, "post_detection"):
            segs = detailer_hook.post_detection(segs)
        return segs


class CharacterReframeStickerVaginaDetector:
    """Both vagina models together, for the vagina detailer."""

    @classmethod
    def INPUT_TYPES(cls):
        names = ["none"]
        if folder_paths is not None:
            for kind in ("bbox", "segm"):
                try:
                    names += [f"{kind}/{x}" for x in folder_paths.get_filename_list(f"ultralytics_{kind}")]
                except Exception:                              # Impact Subpack missing or loaded later
                    pass
        return {"required": {
            "model_1": (names, {"default": "bbox/vagina-v3.2.pt"}),
            "model_2": (names, {"default": "segm/nsfw-seg-vagina-x.pt"}),
        }}

    @classmethod
    def VALIDATE_INPUTS(cls, model_1, model_2):
        return True

    RETURN_TYPES = ("BBOX_DETECTOR",)
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, model_1, model_2):
        import nodes
        provider = nodes.NODE_CLASS_MAPPINGS.get("UltralyticsDetectorProvider")
        if provider is None:
            raise ValueError("Vagina detector: install ComfyUI-Impact-Subpack first.")
        load = getattr(provider(), provider.FUNCTION)
        models = [load(m)[0].bbox_model for m in dict.fromkeys((model_1, model_2)) if m and m != "none"]
        if not models:
            raise ValueError("Vagina detector: choose at least one model.")
        return (_VoteDetector(models),)


# --- detailer parts ---
# which tags of a sticker belong to which detailer
_D_SKIN = r"^(dark|pale|blue|red|green|grey|white|purple) skin$|^tan$|^scales$|^robot joints$"
_D_HAIR = (r"(?<!pubic )(?<!anal )(?<!\bown )\b(hair|bangs|sidelocks|ponytail|bob|cut|bun|updo|braid|braids)$|^(afro|dreadlocks|cornrows|mohawk|undercut|"
           r"sidecut|pompadour|hair slicked back|hair over one eye|hair intakes)$")
_D_EYES = r"\beyes$|^heterochromia$|^one eye closed$"
_D_FACE = (r"smile|grin|smirk|blush|mouth|\blips?\b|tongue|^(happy|sad|angry|determined|serious|laughing|surprised|pout|shy|wink|seductive|confident|"
           r"embarrassed|expressionless|smug|curious|raised eyebrow|singing|hair ribbon|choker|evil|nervous|teeth|clenched teeth|naughty face|fangs|tusks|freckles|bindi|facial|dirty face|looking back|"
           r"licking own nipple)$|^(facial mark|mole under eye|nose piercing)$|scar (on|across) (cheek|nose|face|eye)|glasses$|eyewear$|monocle|eyepatch|"
           r"\b(hat|cap|crown|tiara|helmet|hood|headband|hairband|veil|mask|headphones|bandana|headscarf|beret|turban|circlet|headdress|goggles on head|"
           r"ears|horns|antlers|halo|antennae)$")
_D_TOP = (r"\b(dress|gown|shirt|top|bra|bikini|jacket|coat|robe|corset|leotard|sweater|vest|kimono|yukata|toga|bodysuit|swimsuit|armor|breastplate|"
          r"bandeau|cardigan|hoodie|blouse|blazer|lingerie|babydoll|chemise|negligee|nightgown|bustier|teddy|jumpsuit|overalls|tunic|turtleneck|uniform|costume|"
          r"apron|bodystocking|wetsuit|poncho|sarong|clothes|lift|pull|necktie|bowtie)$")
_D_LOW = r"\b(skirt|pants|shorts|panties|jeans|leotard) (lift|pull)$|^(bikini armor )$"
_D_BREAST = r"breast|nipple|areola|cleavage|underboob|sideboob|\bno bra\b|^cum on breasts$"
_D_HAND = (r"\bhands?\b|^(holding|grabbing|covering|touching|raising|lifting|waving|pointing|reaching|carrying|adjusting|pulling|playing|throwing|"
           r"blowing|eating|drinking|pouring|shaking|spinning|twirling|swinging|writing|painting|opening|putting|applying|brushing|tying)\b|"
           r"^\w+ing (a|an|the|her|own|with|up|on|out|in|into|from|to)\b|gloves$|gauntlets$|^(v|double v|salute|finger gun|thumbs up|beckoning|arms up|"
           r"crossed arms|outstretched arms|arm support|selfie|spread pussy|spread ass|breast lift|nipple tweak|breasts squeezed together|"
           r"fingering|anal fingering|ring|nail polish|mechanical arms|paw gloves|claws|contrapposto)$")
_D_VAG = (r"pubic|shaved pussy|anal hair|^anus$|spread ass|spread pussy|from behind|^on (back|side|stomach)$|^all fours$|^(spread|m) legs$|^legs? up$|"
          r"^split$|standing split|thighhighs$|garter")
_D_MAN = r"^(man wearing|mature male|muscular male|faceless\b|hetero\b)"
_D_VIEW = r"^(from behind|from side|profile|from above|from below)$"
DETAIL_PARTS = ("body", "face", "eyes", "breasts", "vagina", "hands")


def _detail_parts(tags, rating=""):
    """The tags of one sticker -> {"face": "...", ...}. A part that is missing has nothing to detail in this picture."""
    tags = [x.strip() for x in tags if x.strip()]
    hers = [x for x in tags if not re.search(_D_MAN, x.strip("() "))]
    own = set(hers)
    pick = lambda *rx: [x for x in hers if any(re.search(r, x.strip("() ").split(":")[0]) for r in rx)]
    skin, hair, view = pick(_D_SKIN), pick(_D_HAIR), pick(_D_VIEW)
    size = [x for x in hers if x in ("(breasts)", "(huge breasts:1.2)", "gigantic breasts")]
    behind = "from behind" in own
    out = {"body": tags}
    couple = "1boy" in tags or "hetero" in tags
    mouth = couple and own & {"fellatio", "licking penis", "69"}            # redrawing these would paint him out
    chest_busy = couple and own & {"paizuri", "grabbing another's breast", "breast sucking", "69"}
    if not behind or "looking back" in own:
        face = [x for x in pick(_D_EYES, _D_FACE) if x not in hair]
        if not mouth:
            out["face"] = hair + face + skin
        if "closed eyes" not in own:
            look = r"smile|blush|^happy$|^determined$|freckles|under eye|across eye|(^|sun)glasses$|^(semi-rimless|round|black-framed) eyewear$|eyepatch|^hair over one eye$"
            out["eyes"] = pick(_D_EYES) + [x for x in pick(look) if x not in pick(_D_EYES)] + skin
    if rating != "sfw" and not behind and "on stomach" not in own and not chest_busy:
        top = [x for x in pick(_D_TOP) if not re.search(_D_LOW, x) and x not in ("no bra",)]
        chest = [x for x in pick(_D_BREAST) if x not in size]
        out["breasts"] = size + skin + chest + [x for x in top if x not in chest] + [x for x in ("facial", "muscular female", "shoulder tattoo") if x in own] + view
    if own & {"pussy", "shaved pussy"} and "1boy" not in tags and not any(re.search(r"object insertion|fingering", x) for x in tags):
        out["vagina"] = pick(_D_VAG) + skin
    hands = [x for x in pick(_D_HAND, r"^(?!leaning|looking|standing|licking|biting|bouncing|sitting|walking|lying|fighting|kneeling|squatting)\w+ing \w+$")
             if "own lip" not in x]
    if "holding sex toy" in own:
        hands += pick(r"(dildo|vibrator)$")
    if couple:
        hands = [x for x in hands if "another's" not in x]
        hands += [x for x in ("handjob", "paizuri", "penis") if x in own and own & {"handjob", "paizuri"}]
    if own & {"fingering", "anal fingering"}:
        hands += [x for x in ("female masturbation", "pussy", "shaved pussy", "anus") if x in own]
    out["hands"] = (hands or ["hands"]) + pick(r"^arm tattoo$") + skin
    return {k: ", ".join(dict.fromkeys(v)) for k, v in out.items() if v}
# --- end of detailer parts ---


_DETAIL_FILES = {}


def _detail_line(name, folder=""):
    """Saved sticker name -> (label, own sticker tags, {"face": ...}) from the sticker list and its detailer file, or None.
    The detailer files are in <prompt folder>_detailers, with the same names as the lists."""
    base = _prompt_dir(folder).rstrip("\\/")
    for file in _prompt_files(folder):
        a, b = (os.path.join(d, *file.split("/")) for d in (base, base + "_detailers"))
        stamp = (os.path.getmtime(a), os.path.getmtime(b) if os.path.exists(b) else 0)
        if _DETAIL_FILES.get(a, (None,))[0] != stamp:
            lines, parts = {}, {}
            for line in _sticker_lines(_read_list(a)["STICKERS"]):
                label, sep, text = line.lstrip("! ").partition("|")
                if sep:
                    lines[_slug(label).lower()] = (label.strip(), [x.strip() for x in text.split(",") if x.strip()])
            if stamp[1]:
                with open(b, encoding="utf-8-sig") as f:
                    for line in f:
                        label, sep, text = line.partition("|")
                        if sep and not line.startswith("#"):
                            found = (re.match(r"\s*(\w+)\s*:\s*(.*?)\s*$", x) for x in text.split("|"))
                            parts[_slug(label).lower()] = {m[1].lower(): m[2].strip(" ,") for m in found if m}
            _DETAIL_FILES[a] = (stamp, lines, parts)
        _, lines, parts = _DETAIL_FILES[a]
        key = str(name).lower()
        if key in lines:
            return lines[key] + (parts.get(key),)
    return None


class CharacterReframeStickerDetailer:
    """Prompt for one detailer, made for the character on the sticker. One node per detailer.

    The text comes from the detailer file of the list ("Name, rating, theme, job | body: ... | face: ..."). Without a line
    there, or when the tags were changed in Sticker Again, it is made from the sticker's own tags. A part that does not fit
    the rating or the pose gets threshold 1.0: the detector finds nothing and the picture is passed on unchanged.
    """

    ADD = {
        "body": "",
        "face": "detailed face, beautiful face, portrait, close-up",
        "eyes": "(detailed eyes:1.2), beautiful eyes, eye focus, close-up",
        "breasts": "(detailed breasts:1.1), breast focus, close-up, smooth skin",
        "vagina": "(detailed pussy:1.2), (clitoris:1.2), (clitoral hood:1.2), labia, anatomically correct, uncensored, close-up, pussy focus",
        "hands": "(detailed hands:1.2), five fingers, perfect hands, close-up",
    }
    AVOID = {
        "body": "",
        "face": "faceless, deformed face, bad face, asymmetrical eyes, extra mouth",
        "eyes": "faceless, no eyes, bad eyes, crossed eyes, misaligned eyes, mismatched pupils, extra eyes",
        "breasts": "deformed breasts, extra breasts, extra nipples, uneven breasts, extra arms",
        "vagina": "censored, mosaic censoring, bar censor, deformed, extra anus, extra legs, penis, sex, cum in pussy, creampie, "
                  "object insertion, clothed, panties",
        "hands": "bad hands, extra digits, fewer digits, missing fingers, fused fingers, extra hands",
    }
    ADULT_ONLY = ("breasts", "vagina")

    @classmethod
    def INPUT_TYPES(cls):
        on = lambda tip: ("BOOLEAN", {"default": True, "label_on": "on", "label_off": "off", "tooltip": tip})
        return {"required": {
            "clip": ("CLIP",),
            "prompt": ("STRING", {"forceInput": True, "tooltip": "The sticker prompt."}),
            "name": ("STRING", {"forceInput": True, "tooltip": "The sticker name: finds the character's own detailer prompt."}),
            "part": (list(DETAIL_PARTS),),
            "sfw": on("Use this detailer for sfw stickers."),
            "nsfw": on("Use this detailer for nsfw stickers."),
            "nsfw_plus": on("Use this detailer for nsfw+ stickers."),
            "nsfw_plus_plus": on("Use this detailer for nsfw++ stickers."),
            "confidence": ("FLOAT", {"default": 0.4, "min": 0.05, "max": 0.95, "step": 0.05, "tooltip":
                                     "How sure the detector must be. Lower it if the area is missed."}),
            "always_add": ("STRING", {"multiline": True, "default": "", "placeholder": "tags for every sticker"}),
            "negative": ("STRING", {"multiline": True, "default": "", "placeholder": "what this detailer must avoid"}),
            "prompt_folder": ("STRING", {"default": "", "tooltip": "Same as in the STICKERS node. Empty = ComfyUI/input/sticker_prompts"}),
        }, "optional": {
            "sticker_negative": ("STRING", {"forceInput": True, "tooltip": "Only for the body: the negative of the sticker itself."}),
        }}

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING", "FLOAT", "STRING")
    RETURN_NAMES = ("positive", "negative", "threshold", "text")
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    @classmethod
    def IS_CHANGED(cls, prompt_folder="", **_):
        base = _prompt_dir(prompt_folder).rstrip("\\/")
        paths = [os.path.join(d, *x.split("/")) for x in _prompt_files(prompt_folder) for d in (base, base + "_detailers")]
        return str([(p, os.path.getmtime(p)) for p in paths if os.path.exists(p)])

    @classmethod
    def text(cls, prompt, name, part, ratings, always_add="", negative="", prompt_folder="", sticker_negative=""):
        """(positive, negative) of this part, or None when the detailer has nothing to do here."""
        plain = [x.strip() for x in prompt.split(",") if x.strip()]
        hit = _detail_line(name, prompt_folder)
        label = [x.strip() for x in hit[0].split(",")] if hit else []
        rating = label[1] if len(label) == 4 else ""
        if not rating:                                         # a sticker that is not in the lists
            rating = ("nsfw+" if re.search(r"\bpussy\b", prompt) else "nsfw" if re.search(r"(?<!covered )nipples|areola", prompt) else "sfw")
        if not ratings.get(rating, True):
            return None
        same = hit and all(x in plain or x == "1boy" for x in hit[1])
        if same:                                               # nothing added by hand either
            com = [x for x in plain if x not in hit[1]]
            same = not any(re.search(r, x) for x in com for r in (_D_HAIR, _D_EYES, _D_FACE, _D_HAND, _D_TOP) if x != "revealing clothes")
        own = (hit[1] if same else plain)
        parts = hit[2] if same and hit[2] else _detail_parts(own, rating)
        mine = parts.get(part, "")
        if mine and hit and not same and hit[2]:               # changed by hand: she keeps her own lips, nails, eye shape ...
            fixed = [x.strip() for x in hit[2].get(part, "").split(",") if x.strip() and x.strip() not in hit[1]]
            if part == "breasts" and not re.search(r"(?<!covered )nipples|areola", mine):
                fixed = [x for x in fixed if not re.search(r"nipples|areola", x)]
            if part == "hands" and ("1boy" in plain or re.search(r"glove|gauntlet", prompt)):
                fixed = [x for x in fixed if "nails" not in x]
            mine = ", ".join(dict.fromkeys([x.strip() for x in mine.split(",")] + fixed))
        if not mine:
            return None
        if part in cls.ADULT_ONLY:
            old = CharacterReframeStickerDetailPrompt
            if not old.ADULT.search(prompt) or old.YOUNG.search(prompt):
                return None
            if part == "vagina" and (not old.EXPLICIT.search(prompt) or old.INSERTED.search(prompt)):
                return None
        couple = "1boy" in plain and part == "body"
        add = [x.strip() for x in always_add.replace("\n", ",").split(",") if x.strip()]
        young = "(child, loli, shota, teen, aged down, childlike:1.4)"
        if part == "body" and not same:
            pos = [prompt] + add
        else:
            pos = ["1girl, " + ("1boy" if couple else "solo") + ", adult woman, (mature female:1.2)"] + \
                  [x.strip() for x in mine.split(",") if x.strip() != "1boy"] + add + \
                  (["(full body:1.2), white background, simple background"] if part == "body" else []) + ["masterpiece, best quality, amazing quality"]
        neg = [x for x in (sticker_negative.strip() if part == "body" else "", negative.replace("\n", " ").strip(" ,")) if x]
        if "childlike" not in " ".join(neg):
            neg.insert(0, young)
        if part == "breasts" and not re.search(r"(?<!covered )nipples|areola|nipple slip", mine):
            neg.append("nipples, areolae, topless")            # she is dressed here, keep it that way
        if part != "body":
            neg.append("text, watermark, blurry, worst quality, low quality, lowres")
        return ", ".join(dict.fromkeys(pos)), ", ".join(neg)

    def run(self, clip, prompt, name, part, sfw, nsfw, nsfw_plus, nsfw_plus_plus, confidence, always_add, negative, prompt_folder,
            sticker_negative=""):
        out = self.text(prompt, name, part, {"sfw": sfw, "nsfw": nsfw, "nsfw+": nsfw_plus, "nsfw++": nsfw_plus_plus},
                        always_add, negative, prompt_folder, sticker_negative)
        print(f"[{part} detailer] {name}: " + (out[0] if out else "not needed for this sticker"))
        import nodes
        enc = nodes.CLIPTextEncode()
        pos, neg = out or ("", "")
        return enc.encode(clip, pos)[0], enc.encode(clip, neg)[0], confidence if out else 1.0, pos


class _WholeBody:
    """Everybody on the sticker as one area, so a couple is not redrawn one by one. Finds nobody: the drawn part of the picture."""

    def __init__(self, model):
        self.model = model

    def setAux(self, x):
        pass

    def find(self, pil, threshold):
        """Box in pixels (x0, y0, x1, y1), or None for an empty picture."""
        got = self.model.predict(pil, conf=min(0.95, threshold), verbose=False)[0]
        b = got.boxes
        boxes = [x for c, x in zip(b.cls.tolist(), b.xyxy.tolist()) if str(got.names[int(c)]).lower() in ("person", "0", "people", "human")]
        a = np.asarray(pil.convert("RGB")).astype(np.int16)
        paper = np.median(np.concatenate([a[:4].reshape(-1, 3), a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)]), axis=0)
        drawn = cv2.morphologyEx((np.abs(a - paper).max(axis=2) > 24).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        ys, xs = np.nonzero(drawn)
        if len(xs):                                            # hats, wings and things in her hands belong to it
            boxes.append([int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1])
        if not boxes:
            return None
        return [int(min(x[0] for x in boxes)), int(min(x[1] for x in boxes)), int(max(x[2] for x in boxes)), int(max(x[3] for x in boxes))]

    def detect(self, image, threshold, dilation, crop_factor, drop_size=1, detailer_hook=None):
        from impact import utils
        from impact.core import SEG
        h, w = image.shape[1:3]
        items = []
        if threshold < 1.0:                                    # 1.0 = not for this sticker
            box = self.find(Image.fromarray((image[0, :, :, :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)), threshold)
            if box and min(box[2] - box[0], box[3] - box[1]) > max(1, drop_size):
                d = max(0, int(dilation))
                x0, y0, x1, y1 = max(0, box[0] - d), max(0, box[1] - d), min(w, box[2] + d), min(h, box[3] + d)
                mask = np.zeros((h, w), np.float32)
                mask[y0:y1, x0:x1] = 1.0
                region = utils.make_crop_region(w, h, (x0, y0, x1, y1), crop_factor)
                if detailer_hook is not None:
                    region = detailer_hook.post_crop_region(w, h, (x0, y0, x1, y1), region)
                items.append(SEG(utils.crop_image(image, region), utils.crop_ndarray2(mask, region), np.float32(1.0), region,
                                 np.array([x0, y0, x1, y1], np.float32), "body", None))
        segs = (h, w), items
        if detailer_hook is not None and hasattr(detailer_hook, "post_detection"):
            segs = detailer_hook.post_detection(segs)
        return segs


class _HerFace:
    """Face or eyes detector that only keeps hers. In a couple the faceless partner would get a face from the detailer."""

    def __init__(self, detector, faces, eyes, part):
        self.detector, self.faces, self.eyes, self.part = detector, faces, eyes, part

    def setAux(self, x):
        pass

    def her_face(self, pil):
        """Her face box in pixels, or None. Hers is the one with clear eyes; equal eyes: the larger face."""
        b = self.faces.predict(pil, conf=0.3, verbose=False)[0].boxes
        found = sorted(zip(b.conf.tolist(), b.xyxy.tolist()), reverse=True)[:4]
        if len(found) < 2:
            return found[0][1] if found else None
        widest, best = max(x[2] - x[0] for _, x in found), []
        for conf, x in found:
            g = 0.1 * (x[2] - x[0])
            crop = pil.crop((int(max(0, x[0] - g)), int(max(0, x[1] - g)), int(min(pil.width, x[2] + g)), int(min(pil.height, x[3] + g))))
            seen = self.eyes.predict(crop, conf=0.1, verbose=False)[0].boxes.conf.tolist()
            best.append((sum(sorted(seen, reverse=True)[:2]) + (x[2] - x[0]) / widest + conf, x))
        print(f"[{self.part} detector] {len(found)} faces, only hers is detailed")
        return max(best)[1]

    def detect(self, image, threshold, dilation, crop_factor, drop_size=1, detailer_hook=None):
        shape, items = self.detector.detect(image, threshold, dilation, crop_factor, drop_size, detailer_hook)
        if threshold < 1.0 and items:
            box = self.her_face(Image.fromarray((image[0, :, :, :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)))
            if box is not None:
                g = 0.1 * (box[2] - box[0])
                inside = lambda b: box[0] - g <= (b[0] + b[2]) / 2 <= box[2] + g and box[1] - g <= (b[1] + b[3]) / 2 <= box[3] + g
                items = [x for x in items if inside(x.bbox)]
                if self.part == "face":                        # two overlapping heads: the box that fits hers best
                    items = sorted(items, key=lambda x: sum(abs(a - b) for a, b in zip(x.bbox, box)))[:1]
        return shape, items


class CharacterReframeStickerHerFaceDetector:
    """Detector for the face and the eyes detailer: only the woman, never her faceless partner."""

    @classmethod
    def INPUT_TYPES(cls):
        names = [x for x in CharacterReframeStickerVaginaDetector.INPUT_TYPES()["required"]["model_1"][0] if x != "none"]
        return {"required": {
            "part": (["face", "eyes"],),
            "face_model": (names or ["bbox/face_yolov8m.pt"], {"default": "bbox/face_yolov8m.pt"}),
            "eyes_model": (names or ["bbox/Eyes.pt"], {"default": "bbox/Eyes.pt"}),
        }}

    @classmethod
    def VALIDATE_INPUTS(cls, face_model, eyes_model):
        return True

    RETURN_TYPES = ("BBOX_DETECTOR",)
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, part, face_model, eyes_model):
        import nodes
        provider = nodes.NODE_CLASS_MAPPINGS.get("UltralyticsDetectorProvider")
        if provider is None:
            raise ValueError("Face detector: install ComfyUI-Impact-Subpack first.")
        face, eyes = (getattr(provider(), provider.FUNCTION)(x)[0] for x in (face_model, eyes_model))
        return (_HerFace(face if part == "face" else eyes, face.bbox_model, eyes.bbox_model, part),)


class CharacterReframeStickerBodyDetector:
    """The whole character (or couple) for the body detailer."""

    @classmethod
    def INPUT_TYPES(cls):
        names = [x for x in CharacterReframeStickerVaginaDetector.INPUT_TYPES()["required"]["model_1"][0] if x != "none"]
        return {"required": {"model": (names or ["segm/person_yolov8m-seg.pt"], {"default": "segm/person_yolov8m-seg.pt"})}}

    @classmethod
    def VALIDATE_INPUTS(cls, model):
        return True

    RETURN_TYPES = ("BBOX_DETECTOR",)
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, model):
        import nodes
        provider = nodes.NODE_CLASS_MAPPINGS.get("UltralyticsDetectorProvider")
        if provider is None:
            raise ValueError("Body detector: install ComfyUI-Impact-Subpack first.")
        return (_WholeBody(getattr(provider(), provider.FUNCTION)(model)[0].bbox_model),)


class CharacterReframeStickerCanvas:
    """Empty latent for a sticker. Lying and all-fours poses get a landscape canvas, so nothing is cut off."""

    WIDE = re.compile(r"\b(lying|on back|on stomach|on side|all fours|crawling|reclining|top-down bottom-up)\b", re.I)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "prompt": ("STRING", {"forceInput": True, "tooltip": "'prompts' from the STICKERS node."}),
            "width": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
            "height": ("INT", {"default": 1280, "min": 64, "max": 8192, "step": 8}),
            "lying_poses": (["landscape", "same size"], {"tooltip":
                            "landscape = width and height are swapped for lying and all-fours poses."}),
        }}

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, prompt, width, height, lying_poses):
        if lying_poses == "landscape" and self.WIDE.search(prompt or ""):
            width, height = max(width, height), min(width, height)
        return ({"samples": torch.zeros([1, 4, height // 8, width // 8]), "downscale_ratio_spacial": 8},)


# One size per pose, so the figure fills the picture: SDXL's own sizes (about 1 megapixel), or the same shapes a step larger.
SIZE_FAST = SIZE_DETAIL = "automatic, long edge at least 1280"
SIZES = {SIZE_FAST: {"portrait tall": (896, 1344), "portrait": (960, 1280), "portrait roomy": (1152, 1280),
                     "landscape": (1280, 960), "landscape roomy": (1280, 1152)}}


def _sizes(image_size):
    """The sizes of this choice. Workflows saved with one of the earlier choices get these sizes."""
    return SIZES.get(image_size, SIZES[SIZE_FAST])


_FLAT = re.compile(r"lying|on back|on stomach|on side|reclining")
_LOW = re.compile(r"all fours|69|crawling|top-down bottom-up|jack-o' challenge|bridge")
_UPRIGHT = re.compile(r"standing|walking|contrapposto|crossed legs|legs apart|tiptoes")
# anything that reaches out to the side needs more than the tall size
_REACH = re.compile(r"\b(spread (legs|arms|wings)|outstretched|legs? (up|lift)|split|bent over|leaning|lunging|jumping|midair|running|danc|"
                    r"kick|fighting|kneeling|squatting|sitting|seiza|stool|straddling|hugging|on one knee|knees? (up|to)|standing on one leg|"
                    r"twisted|arched|carrying|congress|straddle|swinging|throwing|aiming|raising|stretching|floating|levitation|suspension|"
                    r"hula hoop|wings\b|tail\b|pole dancing|stripper pole|holding .*(sword|staff|spear|polearm|axe|bow\b|weapon|rifle|"
                    r"gun|umbrella|flag|scythe|trident|hammer|guitar|shovel|broom|rope|board|box|shield))|(?<!pony)(?<!pig)tail\b|wings\b")


def _shape(prompt):
    """Portrait or landscape for this scene, from its pose tags. Returns one of the names in SIZES."""
    tags = [re.sub(r":[\d.]+$", "", x.strip().strip("()")) for x in (prompt or "").split(",")]
    has, couple, behind = set(tags), "1boy" in tags, "from behind" in tags
    if any(_FLAT.fullmatch(x) for x in tags):
        # legs in the air or apart, or seen from the feet or from behind: lying down, but also fairly high
        high = behind or has & {"legs up", "upside-down", "spread legs", "m legs", "legs over head", "legs behind head"}
        return "landscape roomy" if high else "landscape"
    if any(_LOW.fullmatch(x) for x in tags):
        # on hands and knees seen from behind she is higher than wide; with the chest down she is about as wide as high
        return "landscape" if not behind else "portrait roomy" if "all fours" in has else "landscape roomy"
    if "split" in has:                                         # legs out to both sides; upside down the body adds height
        return "landscape roomy" if has & {"upside-down", "handstand"} else "landscape"
    if couple and "bent over" in has:
        return "portrait roomy"
    if "bent over" in has and not behind:                      # from the side: the upper body reaches out level
        return "landscape roomy"
    if not couple and any(_UPRIGHT.fullmatch(x) for x in tags) and not any(_REACH.search(x) for x in tags):
        return "portrait tall"
    return "portrait"


class CharacterReframeStickerAutoSize:
    """Empty latent in the size that suits the pose of each sticker."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "prompt": ("STRING", {"forceInput": True, "tooltip": "'prompts' from the STICKERS node."}),
            "image_size": (list(SIZES), {"tooltip": "Portrait or landscape, chosen from the pose of each scene. The long edge is never below 1280."}),
        }}

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    @classmethod
    def VALIDATE_INPUTS(cls, image_size):                      # also takes the names of earlier versions
        return True

    def run(self, prompt, image_size):
        shape = _shape(prompt)
        width, height = _sizes(image_size)[shape]
        print(f"[Sticker Size] {width} x {height} ({shape})")
        return ({"samples": torch.zeros([1, 4, height // 8, width // 8]), "downscale_ratio_spacial": 8},)


def _cropped(rgb_u8, mask=None):
    """Sides where the figure runs out of the picture: {"top": part of that side, ...}, empty = all of her is inside.

    Pixels on the very edge that are not background are the sign. `mask(rgb)` (the figure, 0..1) then confirms it, so a
    shadow or a gradient on the edge does not count."""
    h, w = rgb_u8.shape[:2]
    cut = lambda a: {"top": a[:3], "bottom": a[-3:], "left": a[:, :3].swapaxes(0, 1), "right": a[:, -3:].swapaxes(0, 1)}
    px = {k: v.astype(np.int16) for k, v in cut(rgb_u8).items()}
    border = np.concatenate([v.reshape(-1, 3) for v in px.values()])
    back = np.median(border, axis=0)
    off = {k: (np.abs(v - back).max(-1) > 36).all(0) for k, v in px.items()}        # all 3 lines: no single stray pixel
    plain = np.mean(np.abs(border - back).max(-1) <= 36) > 0.5 and back.min() > 150
    need = {k: max(8, round(len(v) * 0.012)) for k, v in off.items()}

    def longest(line):
        line = cv2.morphologyEx(line.astype(np.uint8).reshape(1, -1), cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))[0]
        edge = np.flatnonzero(np.diff(np.concatenate([[0], line, [0]])))
        return int((edge[1::2] - edge[::2]).max()) if len(edge) else 0

    runs = {k: longest(v) for k, v in off.items()}
    if plain and not any(runs[k] >= need[k] for k in runs):
        return {}
    if mask is not None:
        m = {k: (v > 0.5).any(0) for k, v in cut(mask(rgb_u8)).items()}
        runs = {k: longest(m[k] & off[k] if plain else m[k]) for k in runs}
    elif not plain:
        return {}                                              # no plain background and nothing to confirm with
    return {k: round(v / len(off[k]), 3) for k, v in runs.items() if v >= need[k]}


# more room where it was missing: the next shapes to try after a cut at the top or bottom, or at the sides
_TALLER = [(1408, 832), (1344, 896), (1280, 960), (1280, 1152), (1152, 1280), (960, 1280), (896, 1344), (832, 1408)]


def _next_size(width, height, sides):
    """A better (width, height) for a picture that was cut off at `sides`. Cut both ways: the same shape, a step larger."""
    up, across = bool({"top", "bottom"} & set(sides)), bool({"left", "right"} & set(sides))
    if up == across:
        k = min(1.12, math.sqrt(1700000 / (width * height)))
        return (max(width, round(width * k / 64) * 64), max(height, round(height * k / 64) * 64)) if k > 1.03 else (width, height)
    ratio, area = width / height, width * height
    better = [s for s in _TALLER if (s[0] / s[1] < ratio / 1.08 if up else s[0] / s[1] > ratio * 1.08)]
    if not better:
        return width, height
    w, h = better[0] if up else better[-1]
    k = math.sqrt(max(1.0, area / (w * h)))                    # 'more detail' stays more detail
    return round(w * k / 64) * 64, round(h * k / 64) * 64


class CharacterReframeStickerSampler:
    """KSampler + VAE Decode that looks at the result: a figure that runs out of the picture is drawn again on a canvas
    with more room on that side. The best try is used."""

    @classmethod
    def INPUT_TYPES(cls):
        try:
            import comfy.samplers
            samplers, schedulers = comfy.samplers.KSampler.SAMPLERS, comfy.samplers.KSampler.SCHEDULERS
        except ImportError:                                    # offline tests
            samplers, schedulers = ["euler_ancestral"], ["beta"]
        return {"required": {
            "model": ("MODEL",),
            "positive": ("CONDITIONING",),
            "negative": ("CONDITIONING",),
            "latent_image": ("LATENT",),
            "vae": ("VAE",),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff, "forceInput": True}),
            "steps": ("INT", {"default": 30, "min": 1, "max": 200}),
            "cfg": ("FLOAT", {"default": 5.0, "min": 0.0, "max": 100.0, "step": 0.1}),
            "sampler_name": (samplers, {"default": "euler_ancestral"}),
            "scheduler": (schedulers, {"default": "beta"}),
            "extra_tries": ("INT", {"default": 2, "min": 0, "max": 6, "tooltip":
                            "How often a cropped sticker may be drawn again. 0 = never. Only cropped stickers take longer."}),
        }, "optional": {
            "denoise": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01, "forceInput": True}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    @staticmethod
    def _mask():
        if not os.path.isfile(os.path.join(_rembg_dir(), "isnet-anime.onnx")):
            return None
        return lambda rgb: _isnet(rgb, "isnet-anime")

    def _draw(self, model, vae, seed, steps, cfg, sampler_name, scheduler, positive, negative, latent, denoise):
        import nodes
        out = nodes.common_ksampler(model, seed, steps, cfg, sampler_name, scheduler, positive, negative, latent, denoise=denoise)[0]
        return nodes.VAEDecode().decode(vae, out)[0]

    def run(self, model, positive, negative, latent_image, vae, seed, steps, cfg, sampler_name, scheduler, extra_tries, denoise=1.0):
        latent, best = latent_image, None
        fresh = denoise >= 1.0 and not torch.any(latent["samples"])      # a kept picture cannot get another shape
        tries = 1 + (extra_tries if fresh else 0)
        height, width = (int(x) * 8 for x in latent["samples"].shape[-2:])
        for i in range(tries):
            image = self._draw(model, vae, (seed + i * 1000003) % 0xffffffffffffffff, steps, cfg, sampler_name, scheduler,
                               positive, negative, latent, denoise)
            sides = _cropped((image[0, :, :, :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8), self._mask())
            amount = sum(sides.values())
            if best is None or amount < best[0]:
                best = (amount, image, sides, width, height)
            if not sides:
                if i:
                    print(f"[Sticker Sampler] try {i + 1}: {width} x {height}, all of her is in the picture")
                break
            text = f"[Sticker Sampler] {width} x {height}: cut off at the {' and '.join(sides)}"
            if i + 1 == tries:
                print(text + (f", no tries left, the best one ({best[3]} x {best[4]}) is used" if tries > 1 else ""))
                break
            width, height = _next_size(width, height, sides)
            print(text + f", drawing again at {width} x {height}")
            latent = {"samples": torch.zeros([1, 4, height // 8, width // 8]), "downscale_ratio_spacial": 8}
        return (best[1],)


class CharacterReframeStickerFromImage:
    """Drop a saved sticker here: its file name says which character, rating and theme it is, so the node finds the
    prompt in the lists and that one sticker can be made again."""

    NEW = "new picture, same prompt"
    KEEP = "keep this picture, redraw it"

    @classmethod
    def INPUT_TYPES(cls):
        files = []
        if folder_paths is not None:
            d = folder_paths.get_input_directory()
            files = sorted(x for x in os.listdir(d) if os.path.isfile(os.path.join(d, x))
                           and x.lower().endswith((".png", ".jpg", ".jpeg", ".webp")))
        return {"required": {
            "image": (files, {"image_upload": True, "tooltip": "Drop a sticker from output/stickers/cricut here. Keep its file name."}),
            "mode": ([cls.NEW, cls.KEEP], {"tooltip": "new picture = same character, clothes and prompt, drawn from scratch. "
                                                      "keep this picture = starts from your sticker and changes it a little."}),
            "change_amount": ("FLOAT", {"default": 0.5, "min": 0.1, "max": 1.0, "step": 0.05, "tooltip":
                              "Only for 'keep this picture': 0.3 = small repairs, 0.5 = redrawn, 0.7 = quite different."}),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff, "control_after_generate": True,
                             "tooltip": "Every seed gives another version. 'randomize' = a new one on every run."}),
            "add_tags": ("STRING", {"default": "", "multiline": True, "placeholder": "tags to add, for example: smile, holding flower"}),
            "remove_tags": ("STRING", {"default": "", "multiline": True, "placeholder": "tags to leave out, for example: from below, choker"}),
            "image_size": (list(SIZES), {"tooltip": "The size is chosen from the pose, or from the picture when it is kept."}),
            "prompt_folder": ("STRING", {"default": "", "tooltip": "Empty = ComfyUI/input/sticker_prompts, like the STICKERS node."}),
            "vae": ("VAE",),
        }}

    RETURN_TYPES = ("STRING", "INT", "FLOAT", "STRING", "STRING", "STRING", "LATENT")
    RETURN_NAMES = ("prompt", "seed", "denoise", "name", "negative", "folder", "latent")
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    @classmethod
    def VALIDATE_INPUTS(cls, image, image_size=""):            # image_size: also takes the names of earlier versions
        if not image or folder_paths is not None and not folder_paths.exists_annotated_filepath(image):
            return f"Drop a sticker on this node first (file not found: {image})"
        return True

    @classmethod
    def IS_CHANGED(cls, image, prompt_folder="", **_):
        paths = [os.path.join(_prompt_dir(prompt_folder), *x.split("/")) for x in _prompt_files(prompt_folder)]
        if folder_paths is not None:
            paths.append(folder_paths.get_annotated_filepath(image))
        return str([(p, os.path.getmtime(p)) for p in paths if os.path.exists(p)])

    @staticmethod
    def find(filename, folder=""):
        """"Mara_Voss_sfw_western_sheriff_00001_ (1).png" -> (label, prompt, common prompt, negative, list file)."""
        stem = re.sub(r"\s*\[(input|output|temp)\]$", "", str(filename)).replace("\\", "/").rsplit("/", 1)[-1]
        stem = re.sub(r"\.\w+$", "", stem)
        stem = re.sub(r"(\s*(\(\d+\)|- copy|- kopie))+$", "", stem, flags=re.I)
        key = re.sub(r"_\d{5,}_?$", "", stem).lower()
        close = None
        for file in _prompt_files(folder):
            p = _read_list(os.path.join(_prompt_dir(folder), *file.split("/")))
            for line in _sticker_lines(p["STICKERS"]):
                label, sep, text = line.lstrip("! ").partition("|")
                if not sep:
                    continue
                hit = (label.strip(), text.strip().strip(","), p.get("COMMON PROMPT", "").strip().strip(","),
                       p.get("NEGATIVE", "").strip(), file)
                if _slug(label).lower() == key:
                    return hit
                who = _character(label)                        # the job or theme was renamed since: name + rating
                if who and close is None and key.startswith(_slug(f"{who}_{label.split(',')[1].strip()}").lower() + "_"):
                    close = hit
        if close:
            return close
        raise ValueError(f"'{stem}' is not in the prompt lists. Drop a sticker with its own file name, such as "
                         "Mara_Voss_sfw_western_sheriff_00001_.png. Renamed files and removed characters cannot be found.")

    @staticmethod
    def _edit(text, add, remove):
        split = lambda s: [x.strip() for x in re.split(r"[,\n]", s or "") if x.strip()]
        bare = lambda x: re.sub(r":[\d.]+$", "", x.strip("() ")).strip().lower()
        drop = {bare(x) for x in split(remove)}
        tags = split(text)
        known = {bare(x) for x in tags}
        for x in drop - known:
            print(f"[Sticker Again] '{x}' is not in this sticker's own tags, nothing removed")
        tags = [x for x in tags if bare(x) not in drop]
        return ", ".join(tags + [x for x in split(add) if bare(x) not in {bare(y) for y in tags}])

    def run(self, image, mode, change_amount, seed, add_tags, remove_tags, image_size, prompt_folder, vae):
        label, text, com, neg, file = self.find(image, prompt_folder)
        text, com, neg = _pair(self._edit(text, add_tags, remove_tags), com, neg)
        prompt = _join(text, com)
        with Image.open(folder_paths.get_annotated_filepath(image)) as im:
            im = im.convert("RGBA")
        keep = mode == self.KEEP
        sizes = _sizes(image_size)
        shape = min(sizes, key=lambda s: abs(math.log(sizes[s][0] / sizes[s][1] * im.height / im.width))) if keep else _shape(prompt)
        width, height = sizes[shape]
        if keep:
            k = min(width / im.width, height / im.height) * 0.94     # a little space around the figure
            white = Image.new("RGBA", im.size, (255, 255, 255, 255))
            flat = Image.alpha_composite(white, im).convert("RGB").resize(
                (max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
            page = Image.new("RGB", (width, height), (255, 255, 255))
            page.paste(flat, ((width - flat.width) // 2, (height - flat.height) // 2))
            latent = {"samples": vae.encode(torch.from_numpy(np.asarray(page).astype(np.float32) / 255.0)[None])}
        else:
            latent = {"samples": torch.zeros([1, 4, height // 8, width // 8]), "downscale_ratio_spacial": 8}
        print(f"[Sticker Again] {label} ({file}), {'redraw ' + str(round(change_amount, 2)) if keep else 'new picture'}, {width} x {height}, seed {seed}")
        return (prompt, seed, float(change_amount) if keep else 1.0, _slug(label), neg, _slug(_theme(label, file), ""), latent)


# ----------------------------------------------------------------------------------------------- cutout
_SESSIONS = {}
VOTE = "best: 3 models vote (GPU)"
CUT_METHODS = [VOTE, "isnet-anime (best for anime)", "isnet-general-use", "white background key"]


def _rembg_dir():
    if folder_paths is not None:
        return os.path.join(folder_paths.models_dir, "rembg")
    return os.path.join(os.path.dirname(__file__), "..", "..", "models", "rembg")


def _isnet(rgb_u8, name):
    import onnxruntime as ort
    path = os.path.join(_rembg_dir(), name + ".onnx")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Sticker Cutout: {path} not found. Put {name}.onnx in models/rembg "
                                f"(rembg release files), or use 'white background key'.")
    sess = _SESSIONS.get(path)
    if sess is None:
        # CPU: ~0.7 s per image, keeps VRAM free and avoids onnxruntime CUDA library mismatches
        sess = _SESSIONS[path] = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    h, w = rgb_u8.shape[:2]
    x = cv2.resize(rgb_u8, (1024, 1024), interpolation=cv2.INTER_AREA if max(h, w) > 1024 else cv2.INTER_CUBIC)
    x = x.astype(np.float32) / max(float(x.max()), 1e-6)
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)).transpose(2, 0, 1)[None]
    pred = sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0]
    pred = (pred - pred.min()) / max(float(pred.max() - pred.min()), 1e-6)
    return np.clip(cv2.resize(pred, (w, h), interpolation=cv2.INTER_CUBIC), 0, 1)


def _load_big(name):
    """RMBG-2.0 or BEN2 from models/RMBG (the files the ComfyUI-RMBG nodes download). Kept in RAM between runs."""
    if name in _SESSIONS:
        return _SESSIONS[name]
    import importlib
    import sys
    import types
    root = os.path.join(os.path.dirname(_rembg_dir()), "RMBG", name)
    pack = "sticker_cut_" + re.sub(r"\W", "_", name)
    p = types.ModuleType(pack)
    p.__path__ = [root]
    sys.modules[pack] = p
    if name == "BEN2":
        net = importlib.import_module(pack + ".BEN2").BEN_Base()
        net.loadcheckpoints(os.path.join(root, "BEN2_Base.pth"))
        net = net.eval().half()
    else:
        from safetensors.torch import load_file
        cfg = importlib.import_module(pack + ".BiRefNet_config").BiRefNetConfig()
        net = importlib.import_module(pack + ".birefnet").BiRefNet(cfg)
        net.load_state_dict(load_file(os.path.join(root, "model.safetensors")))
        net = net.eval().float()
    _SESSIONS[name] = net
    return net


def _big(rgb_u8, name):
    import torch.nn.functional as F
    net = _load_big(name)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if dev.type == "cuda":
        try:
            import comfy.model_management as mm
            mm.free_memory(4 * 1024 ** 3, dev)
        except ImportError:
            pass
    elif name == "BEN2":
        net = net.float()                                      # half precision needs a graphics card
    x = torch.from_numpy(rgb_u8.astype(np.float32) / 255.0).permute(2, 0, 1)[None].to(dev)
    size = x.shape[-2:]
    x = F.interpolate(x, (1024, 1024), mode="bilinear", antialias=True)
    x = (x - x.new_tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)) / x.new_tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
    try:
        net.to(dev)
        with torch.no_grad(), torch.autocast(dev.type, enabled=False):
            a = net(x.to(next(net.parameters()).dtype))
            a = a.float() if name == "BEN2" else a[-1].float().sigmoid()
        a = F.interpolate(a.reshape(1, 1, *a.shape[-2:]), size, mode="bilinear")[0, 0].clamp(0, 1).cpu().numpy()
    finally:
        net.to("cpu")
    return a


def _vote(rgb_u8):
    """Each model has its own blind spots (floor shadows, invented white boxes): keep what two of three agree on."""
    maps = [_isnet(rgb_u8, "isnet-anime")]
    for name in ("RMBG-2.0", "BEN2"):
        try:
            maps.append(_big(rgb_u8, name))
        except Exception as e:                                 # missing files, not enough memory: go on without it
            print(f"[Sticker Cutout] {name} could not be used ({type(e).__name__}: {e})")
    if len(maps) == 1:
        print("[Sticker Cutout] only isnet-anime is used")
    return np.median(np.stack(maps), axis=0).astype(np.float32) if len(maps) != 2 else np.minimum(*maps)


def _white_key(rgb_u8, tol):
    f = rgb_u8.astype(np.float32) / 255.0
    edge = np.concatenate([f[0], f[-1], f[:, 0], f[:, -1]])
    ref = np.median(edge, axis=0)
    d = np.sqrt(((f - ref) ** 2).sum(-1))
    fg = (d > tol).astype(np.uint8)
    # background = near-ref pixels connected to the border; interior near-white (eyes, shirt) stays
    near = (1 - fg).astype(np.uint8)
    n, lab = cv2.connectedComponents(near, connectivity=4)
    border_labels = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    bgmask = np.isin(lab, list(border_labels)) & (near > 0)
    alpha = (~bgmask).astype(np.float32)
    soft = np.clip((d - tol * 0.5) / max(tol * 0.5, 1e-3), 0, 1)
    ring = cv2.dilate(bgmask.astype(np.uint8), np.ones((3, 3), np.uint8)) & (~bgmask)
    alpha = np.where(ring > 0, np.maximum(alpha * soft, 0), alpha)
    return alpha


def _clean_alpha(alpha, keep_parts):
    solid = (alpha > 0.5).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    if n <= 1:
        return alpha
    areas = stats[1:, cv2.CC_STAT_AREA]
    big = areas.max()
    keep = np.zeros(n, bool)
    keep[1:] = areas >= big * keep_parts
    km = keep[lab].astype(np.uint8)
    km = cv2.dilate(km, np.ones((5, 5), np.uint8))  # keep the soft edge around kept parts
    return alpha * km


def _refine_plain(rgb_u8, alpha, tol=0.06, voted=False):
    """The model is unsure on white hair and white clothes against a white background (holes, nibbled lines).
    On a plain background the picture itself settles it: background = background-coloured pixels reachable
    from the picture's edge. -> (rgb, alpha); edge pixels have the background colour removed (no halo)."""
    f = rgb_u8.astype(np.float32) / 255.0
    edge = np.concatenate([f[0], f[-1], f[:, 0], f[:, -1]])
    bg = np.median(edge, axis=0)
    if (np.linalg.norm(edge - bg, axis=1) < tol).mean() < 0.8:          # not a plain background
        return rgb_u8, np.clip((alpha - 0.3) / 0.4, 0, 1)
    # on a light background, pixels even lighter are sharpening halos, not character (they left white specks)
    d = np.linalg.norm((np.minimum(f, bg) if bg.mean() > 0.8 else f) - bg, axis=2)
    near = (d < tol).astype(np.uint8)
    nl, lab = cv2.connectedComponents(near, connectivity=4)
    ids = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    out_id = np.zeros(nl, bool)
    out_id[ids] = True
    # closed-in gaps (between hair strands, feathers, arm and body): background too when the model doubts them
    cnt = np.maximum(np.bincount(lab.ravel(), minlength=nl), 1)
    sure_of = np.bincount(lab.ravel(), weights=alpha.ravel(), minlength=nl) / cnt
    out_id |= sure_of < 0.8
    out_id[0] = False
    outside = out_id[lab]
    sure = alpha > 0.9
    reach = max(3, int(round(max(alpha.shape) * 0.01)))
    close = cv2.distanceTransform((~sure).astype(np.uint8), cv2.DIST_L2, 5) <= reach
    fg = sure & ~(outside & (alpha < 0.98))
    fg |= ~outside & (alpha > (0.4 if voted else 0.1))
    line = (near == 0) & close                                           # line art and hair the model missed
    if voted:                                                            # ... but not floor shadows
        grey = (f.max(axis=2) - f.min(axis=2) < 0.12) & (f.mean(axis=2) > 0.4)
        line &= ~(grey & (alpha < 0.5))
        # coloured shadows: wide areas the models reject. What they really miss is thin (strands, strings)
        low = (line & (alpha < 0.4)).astype(np.uint8)
        k = 2 * max(2, int(round(max(alpha.shape) * 0.0016))) + 1
        wide = cv2.morphologyEx(low, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        line &= ~((cv2.dilate(wide, np.ones((k, k), np.uint8)) > 0) & (low > 0))
    fg |= line
    fg = fg.astype(np.uint8)
    # faint thin bits on the rim are halo, not character; strong thin lines (hair, strings) stay
    fg &= ((d > 0.25) | (cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0)).astype(np.uint8)
    # pinholes would become tiny cuts: fill them, keep real gaps (between arm and body, legs)
    n, hl, st, _ = cv2.connectedComponentsWithStats(_fill_holes(fg) - fg, connectivity=4)
    small = st[:, cv2.CC_STAT_AREA] < max(20, fg.sum() * 0.001)
    small[0] = False
    fg[small[hl]] = 1
    # soft edge: how much of each rim pixel is background, judged against the strongest colour next to it
    rim = (fg > 0) & (cv2.erode(fg, np.ones((3, 3), np.uint8)) == 0)
    strong = cv2.dilate(d * fg, np.ones((3, 3), np.uint8))
    a = fg.astype(np.float32)
    a[rim] = np.clip(d[rim] / np.maximum(strong[rim], 1e-3), 0.0, 1.0)
    out = f.copy()
    ar = np.maximum(a[rim], 0.1)[:, None]
    out[rim] = np.clip((f[rim] - (1 - ar) * bg) / ar, 0, 1)
    return (out * 255).round().astype(np.uint8), a


def _smooth_edge(rgb, alpha, softness=1.0, trim=0.5):
    """Round off the pixel staircase and fade the rim over a few pixels. Works on the distance to the outline,
    so the shape stays put. Thin strands that smoothing would swallow are kept as they were."""
    if softness <= 0 and trim <= 0:
        return rgb, alpha
    from scipy.ndimage import distance_transform_edt
    u = max(alpha.shape) / 1216.0                                          # 1 = one pixel of the un-upscaled picture
    solid = (alpha > 0.5).astype(np.uint8)
    if not solid.any() or solid.all():
        return rgb, alpha
    sd = cv2.distanceTransform(solid, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - solid, cv2.DIST_L2, 5)
    lim = 8 * u
    s = np.clip(sd, -lim, lim)
    if softness > 0:
        s = cv2.GaussianBlur(s, (0, 0), 1.0 * u * softness)
    a = np.clip((s - trim * u) / max(1.0, 1.5 * u * softness) + 0.5, 0, 1)
    k = 2 * max(1, int(round(1.5 * u))) + 1
    core = cv2.morphologyEx(solid, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    thin = solid & (cv2.dilate(core, np.ones((3, 3), np.uint8)) == 0)
    keep = cv2.GaussianBlur(alpha * thin, (0, 0), 0.6) if thin.any() else 0
    a = np.maximum(a, keep).astype(np.float32)
    # the faded rim reaches past the old outline: give it the character's colour, never the background's
    iy, ix = distance_transform_edt(solid == 0, return_distances=False, return_indices=True)
    return rgb[iy, ix], a


class CharacterReframeStickerCutout:
    """Separate the character from a plain background. Prompt for a white background for the cleanest cut.

    If `mask` comes from a transparent PNG (Load Image / Inspire folder loader), its alpha is used and no
    model runs. Small specks are dropped; parts at least `keep_parts` of the main part's area stay
    (a held phone, a separate tail).
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "method": (CUT_METHODS, {"default": CUT_METHODS[0]}),
            "keep_parts": ("FLOAT", {"default": 0.03, "min": 0.0, "max": 1.0, "step": 0.01,
                                     "tooltip": "Keep separate pieces at least this fraction of the main "
                                                "piece's area. 1.0 = main piece only."}),
            "white_tolerance": ("FLOAT", {"default": 0.12, "min": 0.02, "max": 0.5, "step": 0.01,
                                          "tooltip": "Only for 'white background key'."}),
            "edge_softness": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 4.0, "step": 0.25,
                                        "tooltip": "Smooths and fades the cut edge. 0 = hard edge, 2 = softer."}),
            "edge_trim": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 5.0, "step": 0.25,
                                    "tooltip": "Cuts this far inside the outline. Raise it if a light fringe "
                                               "is still visible."}),
        }, "optional": {
            "mask": ("MASK", {"tooltip": "Optional alpha from a transparent PNG loader (ComfyUI mask = "
                                         "1 - alpha). Used instead of the model when it has transparency."}),
        }}

    RETURN_TYPES = ("IMAGE", "MASK")
    RETURN_NAMES = ("image", "alpha")
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, image, method, keep_parts, white_tolerance, edge_softness=1.0, edge_trim=0.5, mask=None):
        outs, rgbs = [], []
        for b in range(image.shape[0]):
            rgb = (image[b, :, :, :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
            h, w = rgb.shape[:2]
            alpha = None
            if mask is not None:
                m = mask[min(b, mask.shape[0] - 1)] if mask.dim() == 3 else mask
                m = m.float().cpu().numpy()
                if m.max() > 0.01:
                    if m.shape != (h, w):
                        m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
                    alpha = np.clip(1.0 - m, 0, 1)
            if alpha is None:
                if method.startswith("white"):
                    alpha = _white_key(rgb, white_tolerance)
                elif method == VOTE:
                    rgb, alpha = _refine_plain(rgb, _clean_alpha(_vote(rgb), keep_parts), voted=True)
                else:
                    rgb, alpha = _refine_plain(rgb, _clean_alpha(_isnet(rgb, method.split(" ")[0]), keep_parts))
                alpha = _clean_alpha(alpha.astype(np.float32), keep_parts)
                rgb, alpha = _smooth_edge(rgb, alpha, edge_softness, edge_trim)
            rgbs.append(torch.from_numpy(rgb.astype(np.float32) / 255.0))
            outs.append(torch.from_numpy(_clean_alpha(alpha.astype(np.float32), keep_parts)))
        return (torch.stack(rgbs, 0), torch.stack(outs, 0))


# ----------------------------------------------------------------------------------------------- sheet
def _hex(c):
    c = (c or "#FFFFFF").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (255, 255, 255)


def _fill_holes(m):
    h, w = m.shape
    pad = np.zeros((h + 2, w + 2), np.uint8)
    pad[1:-1, 1:-1] = m
    ff = pad.copy()
    cv2.floodFill(ff, np.zeros((h + 4, w + 4), np.uint8), (0, 0), 1)
    return ((pad | (1 - ff)) > 0)[1:-1, 1:-1].astype(np.uint8)


class _Sticker:
    """One cut-out, cropped to its art. Geometry is built in millimetres at any resolution."""

    def __init__(self, rgb, alpha, idx):
        ys, xs = np.where(alpha > 0.5)
        if len(xs) == 0:
            ys, xs = np.array([0, alpha.shape[0] - 1]), np.array([0, alpha.shape[1] - 1])
        p = 2
        y0, y1 = max(0, ys.min() - p), min(alpha.shape[0], ys.max() + 1 + p)
        x0, x1 = max(0, xs.min() - p), min(alpha.shape[1], xs.max() + 1 + p)
        self.rgb = rgb[y0:y1, x0:x1]
        self.alpha = alpha[y0:y1, x0:x1]
        self.idx = idx
        self.mm_per_px = 1.0  # set by sizing

    @property
    def long_px(self):
        return max(self.alpha.shape)

    def layers(self, rot, res, border, bleed, pad, want_art):
        """Return (cut, print_shape, art_rgb, art_alpha) on a canvas in this sticker's mm frame.

        Canvas origin is `pad` mm above/left of the art; res = px per mm."""
        a = np.rot90(self.alpha, rot)
        h_mm, w_mm = a.shape[0] * self.mm_per_px, a.shape[1] * self.mm_per_px
        aw, ah = max(1, int(round(w_mm * res))), max(1, int(round(h_mm * res)))
        P = int(round(pad * res))
        W, H = aw + 2 * P, ah + 2 * P
        interp = cv2.INTER_AREA if aw < a.shape[1] else cv2.INTER_CUBIC
        art_a = np.clip(cv2.resize(np.ascontiguousarray(a), (aw, ah), interpolation=interp), 0, 1)
        full_a = np.zeros((H, W), np.float32)
        full_a[P:P + ah, P:P + aw] = art_a
        solid = (full_a > 0.5).astype(np.uint8)
        dist = cv2.distanceTransform(1 - solid, cv2.DIST_L2, 5)

        def grow(mm):
            g = (dist <= mm * res).astype(np.float32)
            g = cv2.GaussianBlur(g, (0, 0), max(0.5, mm * res * 0.35), borderType=cv2.BORDER_CONSTANT) if mm > 0 else g
            return _fill_holes((g > 0.5).astype(np.uint8))

        cut = grow(border)
        prn = grow(border + bleed) if bleed > 0 else cut
        art = None
        if want_art:
            r = np.rot90(self.rgb, rot)
            art = np.zeros((H, W, 3), np.uint8)
            art[P:P + ah, P:P + aw] = cv2.resize(np.ascontiguousarray(r), (aw, ah), interpolation=interp)
        return cut, prn, art, full_a


def _footprints(st, rots, grid, border, bleed, gap, pad):
    """Per rotation: (footprint dilated by gap, occupied shape) at grid resolution (conservative)."""
    out = []
    for r in rots:
        cut, prn, _, _ = st.layers(r, grid, border, bleed, pad, False)
        shape = np.maximum(cut, prn)
        shape = cv2.dilate(shape, np.ones((3, 3), np.uint8))  # +1 cell safety for rasterising
        g = max(0, int(math.ceil(gap * grid)))
        if g:
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1))
            fp = cv2.dilate(np.pad(shape, g), k)
            shape = np.pad(shape, g)
        else:
            fp = shape
        out.append((r, fp.astype(np.float32), shape))
    return out


def _try_place(occ, fps):
    """Top-left-most free spot over all rotations. occ: page grid (1 = taken)."""
    from scipy.signal import fftconvolve
    best = None
    H, W = occ.shape
    for r, fp, shape in fps:
        fh, fw = fp.shape
        if fh > H or fw > W:
            continue
        hit = fftconvolve(occ, fp[::-1, ::-1], mode="valid")
        free = np.argwhere(hit < 0.5)
        if len(free) == 0:
            continue
        # top-left fill: lowest row first, then leftmost (rows bucketed so near-equal rows prefer left)
        score = free[:, 0] * 1.0 + free[:, 1] * 0.02
        y, x = free[int(np.argmin(score))]
        cand = (score.min(), int(y), int(x), r, shape, fp.shape)
        if best is None or cand[0] < best[0]:
            best = cand
    return best


def _pack(stickers, rots, grid, page_cells, border, bleed, gap, pad, copies, max_pages):
    """Return pages: list of placements (sticker, rot, x_mm, y_mm) in printable-area mm."""
    H, W = page_cells
    fps = {s.idx: _footprints(s, rots, grid, border, bleed, gap, pad) for s in stickers}
    order = sorted(stickers, key=lambda s: -float((s.alpha > 0.5).sum()) * s.mm_per_px ** 2)
    g = max(0, int(math.ceil(gap * grid)))
    pages, todo = [], list(order)
    while todo and len(pages) < max_pages:
        occ = np.zeros((H, W), np.float32)
        placed, left = [], []
        for s in todo:
            b = _try_place(occ, fps[s.idx])
            if b is None:
                left.append(s)
                continue
            _, y, x, r, shape, (fh, fw) = b
            occ[y:y + fh, x:x + fw] = np.maximum(occ[y:y + fh, x:x + fw], shape)
            placed.append((s, r, (x + g) / grid, (y + g) / grid))
        if not placed:
            break
        if copies:
            added = True
            while added:
                added = False
                for s in order:
                    b = _try_place(occ, fps[s.idx])
                    if b is None:
                        continue
                    _, y, x, r, shape, (fh, fw) = b
                    occ[y:y + fh, x:x + fw] = np.maximum(occ[y:y + fh, x:x + fw], shape)
                    placed.append((s, r, (x + g) / grid, (y + g) / grid))
                    added = True
        # centre the block on the page
        ys, xs = np.where(occ > 0)
        dx = ((W - 1 - xs.max()) - xs.min()) / 2.0 / grid
        dy = ((H - 1 - ys.max()) - ys.min()) / 2.0 / grid
        pages.append([(s, r, x + dx, y + dy) for s, r, x, y in placed])
        todo = left
    return pages, todo


def _parse_sizes(text, n):
    vals = []
    for tok in (text or "").replace(";", ",").replace("\n", ",").split(","):
        tok = tok.strip().lower().replace("mm", "")
        if not tok:
            continue
        try:
            vals.append(float(tok))
        except ValueError:
            pass
    if not vals:
        return None
    return [vals[i] if i < len(vals) else vals[-1] for i in range(n)]


def _compose(cut, prn, art, full_a, bc, res, outline, ow_mm, oc):
    """Sticker canvas -> (rgb float, coverage). outline: none / outer / around character / both."""
    cov = cv2.GaussianBlur(prn.astype(np.float32), (0, 0), 0.7)
    rgb = np.empty(cut.shape + (3,), np.float32)
    rgb[:] = bc
    w = ow_mm * res
    if outline in (OUTLINE[2], OUTLINE[3]):  # around the character, under the art's soft edge
        d = cv2.distanceTransform((full_a <= 0.5).astype(np.uint8), cv2.DIST_L2, 5)
        m = np.clip(w - d + 0.5, 0, 1)[..., None] * (cut > 0)[..., None]
        rgb = rgb * (1 - m) + oc * m
    a = full_a[..., None]
    rgb = rgb * (1 - a) + art.astype(np.float32) * a
    if outline in (OUTLINE[1], OUTLINE[3]):  # inside the cut edge, so a cut slightly off still shows it
        d = cv2.distanceTransform(cut.astype(np.uint8), cv2.DIST_L2, 5)
        m = np.clip(w - d + 0.5, 0, 1)
        m = np.where(cut > 0, m, 1.0)[..., None] * (prn > 0)[..., None]
        rgb = rgb * (1 - m) + oc * m
    return rgb, cov


OUTLINE = ["none", "outer edge", "around character", "both"]
SIZING = ["same size (longest side = sticker_size_mm)", "same scale (keep relative sizes)"]
ROTATE = ["upright only", "allow 90° turns", "any (0/90/180/270)"]
CUTLINE = ["thin grey line (for scissors)", "none (cutting machine / clean print)"]


class CharacterReframeStickerSheet:
    """Lay out every sticker on printable pages.

    Size control:
      sticker_size_mm  longest side of each sticker incl. border; 0 = biggest size that fits on one page.
      sizes_mm         optional per-sticker sizes in order, e.g. "80, 60, 60, 45" (last value repeats).
      sizing           same size, or same scale (stickers keep their relative sizes; the biggest gets
                       sticker_size_mm).
    Files saved: page PNGs (DPI set), one PDF at exact page size (print at 100% / actual size),
    SVG cut lines per page in mm, and each sticker as a transparent PNG (for Cricut / Silhouette).
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"optional": {
            "images": ("IMAGE", {"tooltip": "Stickers (list or batch) from Sticker Cutout."}),
            "alphas": ("MASK",),
            "more_images": ("IMAGE", {"tooltip": "Second source, e.g. a folder of finished images."}),
            "more_alphas": ("MASK",),
        }, "required": {
            "page": (list(PAGES.keys()), {"default": "A4 (210 x 297 mm)"}),
            "orientation": (["portrait", "landscape"], {"default": "portrait"}),
            "custom_width_mm": ("FLOAT", {"default": 210.0, "min": 30.0, "max": 2000.0, "step": 0.5}),
            "custom_height_mm": ("FLOAT", {"default": 297.0, "min": 30.0, "max": 2000.0, "step": 0.5}),
            "dpi": ("INT", {"default": 300, "min": 72, "max": 1200, "step": 1}),
            "margin_mm": ("FLOAT", {"default": 8.0, "min": 0.0, "max": 100.0, "step": 0.5,
                                    "tooltip": "Empty edge of the page (printers cannot print the last few mm)."}),
            "gap_mm": ("FLOAT", {"default": 3.0, "min": 0.0, "max": 50.0, "step": 0.5,
                                 "tooltip": "Space between stickers' cut lines."}),
            "sticker_size_mm": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1000.0, "step": 1.0,
                                          "tooltip": "Longest side of each sticker incl. border. "
                                                     "0 = auto: the biggest that fits on one page."}),
            "sizes_mm": ("STRING", {"default": "", "tooltip": "Optional per-sticker sizes in order, e.g. "
                                                              "'80, 60, 60, 45'. Overrides sticker_size_mm."}),
            "sizing": (SIZING, {"default": SIZING[0]}),
            "border_mm": ("FLOAT", {"default": 3.0, "min": 0.0, "max": 30.0, "step": 0.5,
                                    "tooltip": "White die-cut border around each character."}),
            "border_color": ("STRING", {"default": "#FFFFFF"}),
            "rotation": (ROTATE, {"default": ROTATE[0]}),
            "fill_page_with_copies": ("BOOLEAN", {"default": False,
                                                  "tooltip": "After placing every sticker once, repeat them "
                                                             "to fill the empty space."}),
            "cut_line": (CUTLINE, {"default": CUTLINE[0]}),
            "filename_prefix": ("STRING", {"default": "stickers/sheet"}),
            "save_files": ("BOOLEAN", {"default": True}),
            "outline": (OUTLINE, {"default": "none",
                                  "tooltip": "outer edge = coloured line along the sticker's cut edge; "
                                             "around character = line between the character and the white "
                                             "border; both."}),
            "outline_mm": ("FLOAT", {"default": 0.8, "min": 0.1, "max": 10.0, "step": 0.1}),
            "outline_color": ("STRING", {"default": "#000000"}),
        }}

    INPUT_IS_LIST = True
    RETURN_TYPES = ("IMAGE", "IMAGE", "STRING")
    RETURN_NAMES = ("pages", "cut_guide", "report")
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, images=None, alphas=None, more_images=None, more_alphas=None, **kw):
        o = {k: v[0] if isinstance(v, list) else v for k, v in kw.items()}
        pairs = []
        for ims, als in ((images, alphas), (more_images, more_alphas)):
            ims = [i for i in (ims or []) if i is not None]
            als = [a for a in (als or []) if a is not None]
            for j, im in enumerate(ims):
                a = als[min(j, len(als) - 1)] if als else torch.ones(im.shape[:3])
                pairs.append((im, a))
        stickers = []
        for img_b, al_b in pairs:
            for b in range(img_b.shape[0]):
                a = al_b[min(b, al_b.shape[0] - 1)] if al_b.dim() == 3 else al_b
                rgb = (img_b[b, :, :, :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
                a = a.float().cpu().numpy()
                if a.shape != rgb.shape[:2]:
                    a = cv2.resize(a, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)
                stickers.append(_Sticker(rgb, np.clip(a, 0, 1), len(stickers)))
        if not stickers:
            raise ValueError("Sticker Sheet: no images")
        pages, cut_pages, report = self.layout(stickers, o)
        return {"ui": {"images": self._ui}, "result": (pages, cut_pages, report)}

    # ---------------------------------------------------------------------------------------------
    def layout(self, stickers, o):
        pw_ph = PAGES.get(o["page"]) or (o["custom_width_mm"], o["custom_height_mm"])
        pw, ph = sorted(pw_ph)
        if o["orientation"] == "landscape":
            pw, ph = ph, pw
        dpi, margin, gap = o["dpi"], o["margin_mm"], o["gap_mm"]
        border = o["border_mm"]
        white = _hex(o["border_color"]) == (255, 255, 255)
        outline = o.get("outline", "none")
        ow, oc = float(o.get("outline_mm", 0.8)), np.array(_hex(o.get("outline_color", "#000000")), np.float32)
        # a coloured edge needs a little print past the cut line so a slightly-off cut shows no paper
        bleed = 0.0 if (white and outline in ("none", OUTLINE[2])) else 0.5
        gap = max(gap, 2 * bleed + 0.5) if bleed else gap
        rots = {ROTATE[0]: [0], ROTATE[1]: [0, 1], ROTATE[2]: [0, 1, 2, 3]}[o["rotation"]]
        aw, ah = pw - 2 * margin, ph - 2 * margin
        if aw <= 10 or ah <= 10:
            raise ValueError("Sticker Sheet: margins leave no room on the page")
        grid = 2.0 if max(aw, ah) <= 450 else 1.0  # cells per mm for nesting
        cells = (int(ah * grid), int(aw * grid))
        pad = border + bleed + 1.0
        n = len(stickers)
        same_scale = o["sizing"] == SIZING[1]
        per = _parse_sizes(o["sizes_mm"], n)
        biggest_px = max(s.long_px for s in stickers)

        def apply(size):
            for i, s in enumerate(stickers):
                sz = per[i] if per else size
                art = max(2.0, sz - 2 * border)
                s.mm_per_px = art / (biggest_px if (same_scale and not per) else s.long_px)

        notes = []
        size = o["sticker_size_mm"]
        if per:
            apply(0)
            notes.append("sizes from sizes_mm: " + ", ".join(f"{v:g}" for v in per))
        elif size <= 0:
            lo, hi = 2 * border + 10.0, max(aw, ah)
            apply(lo)
            if _pack(stickers, rots, grid, cells, border, bleed, gap, pad, False, 1)[1]:
                raise ValueError("Sticker Sheet: even the smallest size does not fit - use a bigger page or "
                                 "fewer stickers")
            for _ in range(14):
                mid = (lo + hi) / 2
                apply(mid)
                ok = not _pack(stickers, rots, grid, cells, border, bleed, gap, pad, False, 1)[1]
                lo, hi = (mid, hi) if ok else (lo, mid)
                if hi - lo < 0.5:
                    break
            size = math.floor(lo)
            apply(size)
            notes.append(f"auto size: {size:g} mm longest side")
        else:
            apply(size)
            notes.append(f"size: {size:g} mm longest side")

        pages_pl, left = _pack(stickers, rots, grid, cells, border, bleed, gap, pad,
                               o["fill_page_with_copies"], 50)
        if left:
            notes.append(f"WARNING: {len(left)} sticker(s) are bigger than the printable area and were skipped")

        res = dpi / MM_PER_IN
        PW, PH = int(round(pw * res)), int(round(ph * res))
        bc = np.array(_hex(o["border_color"]), np.float32)
        # an outer outline already shows where to cut
        line_on = o["cut_line"] == CUTLINE[0] and outline not in (OUTLINE[1], OUTLINE[3])
        lw = max(1, int(round(0.2 * res)))
        page_imgs, cut_imgs, svgs = [], [], []
        cache, comp = {}, {}
        low_res = []
        for pl in pages_pl:
            canvas = np.full((PH, PW, 3), 255, np.float32)
            guide = np.full((PH, PW), 255, np.uint8)
            paths = []
            for s, r, x_mm, y_mm in pl:
                key = (s.idx, r)
                if key not in cache:
                    cache[key] = s.layers(r, res, border, bleed, pad, True)
                    src_dpi = MM_PER_IN / s.mm_per_px
                    if src_dpi < dpi * 0.66:
                        low_res.append((s.idx + 1, int(src_dpi)))
                cut, prn, art, full_a = cache[key]
                ox = int(round((margin + x_mm) * res))
                oy = int(round((margin + y_mm) * res))
                h, w = cut.shape
                x0, y0, x1, y1 = max(0, ox), max(0, oy), min(PW, ox + w), min(PH, oy + h)
                if x1 <= x0 or y1 <= y0:
                    continue
                sl = (slice(y0 - oy, y1 - oy), slice(x0 - ox, x1 - ox))
                region = canvas[y0:y1, x0:x1]
                if key not in comp:
                    comp[key] = _compose(cut, prn, art, full_a, bc, res, outline, ow, oc)
                srgb, cov = comp[key]
                cv_ = cov[sl][..., None]
                region[:] = region * (1 - cv_) + srgb[sl] * cv_
                cnts, _ = cv2.findContours(cut, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
                for c in cnts:
                    c = cv2.approxPolyDP(c, max(0.5, 0.08 * res), True)
                    pts = (c[:, 0, :].astype(np.float32) + [ox, oy]) / res
                    paths.append("M " + " L ".join(f"{px:.2f},{py:.2f}" for px, py in pts) + " Z")
                    cv2.polylines(guide, [(c + [ox, oy]).astype(np.int32)], True, 0, lw, cv2.LINE_AA)
            if line_on:
                g = guide.astype(np.float32)[..., None] / 255.0
                canvas = canvas * g + np.array([150, 150, 150], np.float32) * (1 - g)
            page_imgs.append(np.clip(canvas, 0, 255).astype(np.uint8))
            cut_imgs.append(guide)
            svgs.append(self._svg(paths, pw, ph))

        counts = [len(p) for p in pages_pl]
        notes.append(f"page {pw:g} x {ph:g} mm at {dpi} dpi ({PW} x {PH} px); "
                     f"{len(pages_pl)} page(s), stickers per page: {counts}")
        for i, s in enumerate(stickers):
            hh, ww = (np.array(s.alpha.shape) * s.mm_per_px + 2 * border)
            notes.append(f"sticker {i + 1}: {ww:.0f} x {hh:.0f} mm")
        for idx, d in low_res:
            notes.append(f"note: sticker {idx} prints at ~{d} dpi (source is small for that size; "
                         f"upscale it or print smaller)")
        report = "\n".join(notes)
        print("[Sticker Sheet] " + report.replace("\n", "\n[Sticker Sheet] "))

        self._ui = []
        if o["save_files"]:
            self._save(page_imgs, svgs, stickers, cache, comp, o["filename_prefix"], dpi, pw, ph, report)
        t_pages = torch.from_numpy(np.stack(page_imgs).astype(np.float32) / 255.0)
        t_cut = torch.from_numpy(np.stack(cut_imgs).astype(np.float32) / 255.0)[..., None].repeat(1, 1, 1, 3)
        return t_pages, t_cut, report

    @staticmethod
    def _svg(paths, pw, ph):
        body = "\n".join(f'  <path d="{d}"/>' for d in paths)
        return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{pw:g}mm" height="{ph:g}mm" '
                f'viewBox="0 0 {pw:g} {ph:g}">\n'
                f'<g fill="none" stroke="#FF0000" stroke-width="0.1">\n{body}\n</g>\n</svg>\n')

    def _save(self, page_imgs, svgs, stickers, cache, comp, prefix, dpi, pw, ph, report):
        if folder_paths is not None:
            out_dir = folder_paths.get_output_directory()
            full, name, counter, sub, _ = folder_paths.get_save_image_path(prefix, out_dir, 10, 10)
        else:
            out_dir = os.environ.get("STICKER_OUT", ".")
            sub, name = os.path.split(prefix)
            full = os.path.join(out_dir, sub)
            os.makedirs(full, exist_ok=True)
            counter = 1
        base = f"{name}_{counter:05}"
        pil_pages = [Image.fromarray(p) for p in page_imgs]
        for i, (im, svg) in enumerate(zip(pil_pages, svgs)):
            fn = f"{base}_page{i + 1}.png"
            im.save(os.path.join(full, fn), dpi=(dpi, dpi), compress_level=4)
            self._ui.append({"filename": fn, "subfolder": sub, "type": "output"})
            with open(os.path.join(full, f"{base}_page{i + 1}_cutlines.svg"), "w", encoding="utf-8") as f:
                f.write(svg)
        pil_pages[0].save(os.path.join(full, f"{base}.pdf"), "PDF", resolution=float(dpi),
                          save_all=True, append_images=pil_pages[1:])
        sd = os.path.join(full, f"{base}_stickers")
        os.makedirs(sd, exist_ok=True)
        done = set()
        for (idx, r), (srgb, cov) in sorted(comp.items(), key=lambda kv: kv[0]):
            if idx in done:
                continue
            done.add(idx)
            rgba = np.zeros(cov.shape + (4,), np.uint8)
            rgba[..., :3] = np.clip(srgb, 0, 255).astype(np.uint8)
            rgba[..., 3] = np.clip(cov * 255, 0, 255).astype(np.uint8)
            Image.fromarray(rgba, "RGBA").save(os.path.join(sd, f"sticker_{idx + 1:02}.png"), dpi=(dpi, dpi))
        with open(os.path.join(full, f"{base}_info.txt"), "w", encoding="utf-8") as f:
            f.write(report + "\n\nPrint the PDF at 100% / 'Actual size' (not 'Fit to page') so sizes are exact.\n")


# ----------------------------------------------------------------------------------------------- separate files
class CharacterReframeStickerSave:
    """Save every sticker as its own PNG with a transparent background, cropped to the character.

    Made for Cricut Design Space: upload the files, arrange and size them there, then Print Then Cut.
    border_mm 0 = only the character. A border (measured at the printed size) also fills gaps between arms
    and body, so the machine cuts one simple outline."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "alpha": ("MASK",),
            "folder": ("STRING", {"default": "stickers/cricut", "tooltip": "Folder inside ComfyUI/output."}),
            "size_mm": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1000.0, "step": 1.0,
                                  "tooltip": "Longest side in mm, written into the file. 0 = keep every pixel "
                                             "(best if you size the stickers in Design Space)."}),
            "dpi": ("INT", {"default": 300, "min": 72, "max": 1200}),
            "border_mm": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 30.0, "step": 0.5,
                                    "tooltip": "0 = no border, character only. 2-3 mm = classic sticker border."}),
            "border_color": ("STRING", {"default": "#FFFFFF"}),
        }, "optional": {
            "name": ("STRING", {"forceInput": True, "tooltip": "File name, from Sticker Prompts 'names'."}),
            "subfolder": ("STRING", {"forceInput": True, "tooltip": "From Sticker Prompts 'folders': one folder per theme, "
                                     "inside 'folder'. Leave it unconnected to save everything in 'folder'."}),
        }}

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "character_reframe/stickers"

    def run(self, image, alpha, folder, size_mm, dpi, border_mm, border_color, name=None, subfolder=""):
        ui = []
        for b in range(image.shape[0]):
            rgb = (image[b, :, :, :3].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
            al = (alpha[min(b, alpha.shape[0] - 1)] if alpha.dim() == 3 else alpha).float().cpu().numpy()
            if al.shape != rgb.shape[:2]:
                al = cv2.resize(al, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)
            if not (al > 0.5).any():
                print(f"[Sticker Save] {name or 'sticker'}: no character found, skipped")
                continue
            ys, xs = np.where(al > 0)
            rgb, al = (v[ys.min():ys.max() + 1, xs.min():xs.max() + 1] for v in (rgb, al))
            ppm = dpi / MM_PER_IN
            if size_mm > 0:
                k = max(1.0, (size_mm - 2 * border_mm) * ppm) / max(al.shape)
                wh = (max(1, round(al.shape[1] * k)), max(1, round(al.shape[0] * k)))
                interp = cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC
                pre = cv2.resize(rgb.astype(np.float32) * al[..., None], wh, interpolation=interp)
                al = np.clip(cv2.resize(al, wh, interpolation=interp), 0, 1)
                rgb = np.clip(pre / np.maximum(al, 1e-3)[..., None], 0, 255)
            bp = int(round(border_mm * ppm))
            pad = bp + 4
            rgb = np.pad(rgb, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
            al = np.pad(al, pad)
            if bp:
                d = cv2.distanceTransform((al <= 0.5).astype(np.uint8), cv2.DIST_L2, 5)
                shape = cv2.GaussianBlur((d <= bp).astype(np.float32), (0, 0), max(0.5, bp * 0.25),
                                         borderType=cv2.BORDER_CONSTANT) > 0.5
                shape = _fill_holes(shape.astype(np.uint8)).astype(np.float32)
                out_a = np.maximum(cv2.GaussianBlur(shape, (0, 0), 0.7), al)
                rgb = rgb * al[..., None] + np.array(_hex(border_color), np.float32) * (1 - al[..., None])
            else:
                out_a = al
            rgba = np.dstack([np.clip(rgb, 0, 255), out_a * 255]).round().astype(np.uint8)
            rgba[rgba[..., 3] == 0] = 0
            prefix = "/".join(p for p in (folder.strip().strip("/\\"), _slug(subfolder, ""), _slug(name)) if p)
            if folder_paths is not None:
                full, base, counter, sub, _ = folder_paths.get_save_image_path(
                    prefix, folder_paths.get_output_directory(), rgba.shape[1], rgba.shape[0])
            else:
                sub, base = os.path.split(prefix)
                full, counter = os.path.join(os.environ.get("STICKER_OUT", "."), sub), 1
                os.makedirs(full, exist_ok=True)
                while os.path.exists(os.path.join(full, f"{base}_{counter:05}_.png")):
                    counter += 1
            fn = f"{base}_{counter:05}_.png"
            Image.fromarray(rgba, "RGBA").save(os.path.join(full, fn), dpi=(dpi, dpi), compress_level=6)
            ui.append({"filename": fn, "subfolder": sub, "type": "output"})
            print(f"[Sticker Save] {fn}: {rgba.shape[1]} x {rgba.shape[0]} px, "
                  f"{rgba.shape[1] / ppm:.0f} x {rgba.shape[0] / ppm:.0f} mm at {dpi} dpi")
        return {"ui": {"images": ui}}


def _routes():
    """The tick boxes read the lists through these, because the prompt folder can be anywhere on the disk."""
    try:
        from aiohttp import web
        from server import PromptServer
        routes = PromptServer.instance.routes
    except (ImportError, AttributeError):                      # offline tests
        return

    @routes.get("/character_reframe/sticker_lists")
    async def sticker_lists(request):
        folder = request.query.get("folder", "")
        d, files = _prompt_dir(folder), []
        for f in _prompt_files(folder):
            try:
                files.append({"name": f, "count": len(_sticker_lines(_read_list(os.path.join(d, *f.split("/")))["STICKERS"]))})
            except (OSError, UnicodeDecodeError):
                print(f"[Sticker Prompts] cannot read {f}, skipped")
        return web.json_response({"dir": d, "found": os.path.isdir(d), "files": files})

    @routes.get("/character_reframe/sticker_list")
    async def sticker_list(request):
        folder, name = request.query.get("folder", ""), request.query.get("name", "")
        if name not in _prompt_files(folder):                  # only .txt files that are in the folder
            return web.Response(status=404)
        with open(os.path.join(_prompt_dir(folder), *name.split("/")), encoding="utf-8-sig") as f:
            return web.Response(text=f.read())


_routes()

NODE_CLASS_MAPPINGS = {
    "CharacterReframeStickerLists": CharacterReframeStickerLists,
    "CharacterReframeStickerAutoSize": CharacterReframeStickerAutoSize,
    "CharacterReframeStickerSampler": CharacterReframeStickerSampler,
    "CharacterReframeStickerVaginaDetector": CharacterReframeStickerVaginaDetector,
    "CharacterReframeStickerFromImage": CharacterReframeStickerFromImage,
    "CharacterReframeStickerDetailer": CharacterReframeStickerDetailer,
    "CharacterReframeStickerBodyDetector": CharacterReframeStickerBodyDetector,
    "CharacterReframeStickerHerFaceDetector": CharacterReframeStickerHerFaceDetector,
    "CharacterReframeStickerSave": CharacterReframeStickerSave,
    "CharacterReframeStickerPrompts": CharacterReframeStickerPrompts,
    "CharacterReframeStickerCanvas": CharacterReframeStickerCanvas,
    "CharacterReframeStickerDetailPrompt": CharacterReframeStickerDetailPrompt,
    "CharacterReframeStickerCutout": CharacterReframeStickerCutout,
    "CharacterReframeStickerSheet": CharacterReframeStickerSheet,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "CharacterReframeStickerLists": "Sticker Lists (prompt files)",
    "CharacterReframeStickerAutoSize": "Sticker Size (automatic, from the pose)",
    "CharacterReframeStickerSampler": "Sticker Sampler (draws cropped stickers again)",
    "CharacterReframeStickerVaginaDetector": "Sticker Vagina Detector (2 models, all angles)",
    "CharacterReframeStickerDetailer": "Sticker Detailer Prompt (one per detailer)",
    "CharacterReframeStickerHerFaceDetector": "Sticker Face Detector (only her, never the partner)",
    "CharacterReframeStickerBodyDetector": "Sticker Body Detector (whole character)",
    "CharacterReframeStickerFromImage": "Sticker Again (drop a saved sticker)",
    "CharacterReframeStickerSave": "Save Stickers (separate transparent PNGs)",
    "CharacterReframeStickerPrompts": "Sticker Prompts (one per line)",
    "CharacterReframeStickerCanvas": "Sticker Canvas (landscape for lying poses)",
    "CharacterReframeStickerDetailPrompt": "Sticker Detail Prompt (vagina detailer, nsfw+ and nsfw++)",
    "CharacterReframeStickerCutout": "Sticker Cutout (remove background)",
    "CharacterReframeStickerSheet": "Sticker Sheet (print + cut layout)",
}
