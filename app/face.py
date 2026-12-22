"""New pictures of a character follow the face of a picture that is already in the library."""
import json
import os
import re
import shutil
import struct
from functools import lru_cache

from PIL import Image

import heads
import mix
import store
import style

MODEL, READER = "noobIPAMARK1_mark1.safetensors", "clip-vision_vit-g.safetensors"
# how strongly: whole drawing, close-up of the face, and how much the close-up may change at least
LEVELS = {"light": (.35, .3, .38), "normal": (.6, .4, .38), "strong": (.75, .5, .42)}
OFF = "off"
MADE = os.path.join(store.DATA, "faces")  # the faces that were drawn first, for characters made from scratch
# a portrait has no use for these: they go into the whole picture only
NOT_FACE = re.compile(r"breast|chest|\bbust|curv|thigh|\bhips?\b|plump|muscul|toned|^abs$|^fit$|^lean$|slim|slender|petite|\btall\b|waist|chubby|volupt|figure|hourglass|athletic|skinny|thick(?! (?:lips|eyebrows))|\bass$|butt|shoulders|\blegs?\b|"
                      r"\btails?$|wings$|\b(?:arm|leg|shoulder|body|navel|stretch)\b|\barms?$|body|build", re.I)
PORTRAIT = ("(1girl, solo:1.5), adult woman, (mature female:1.2), (portrait, head and shoulders:1.2), looking at viewer, light smile, {prompt}, plain white shirt, "
            "(white background, plain background, simple background:1.5), masterpiece, best quality, amazing quality")
AVOID = ("nsfw, nude, bare shoulders, (close-up, cropped head, realistic, 3d:1.2), full body, hat, hands, multiple views, text, watermark, "
         "bad quality, worst quality, worst detail, sketch, worst aesthetic, normal quality, average quality, oldest, old, early, very displeasing, displeasing, lowres, deformed face, asymmetrical eyes")


def first(prompt, seed, appearance=None):
    """What is needed to draw the face of a new character, before everything else."""
    look = ", ".join(x for x in mix.tags(mix.split(store.booru(prompt))[0]) if not NOT_FACE.search(x))
    if appearance:
        complexion = {key: appearance.get(key) for key in ("skin_tone", "undertone")}
        look, _, _ = store.appearance_prompt(look, "", "", complexion)
    full, negative = store.final_prompt(look or "elegant face", PORTRAIT, AVOID)
    return {"look": look, "prompt": full, "negative": negative, "seed": seed}


def file(j, folder):
    return os.path.join(folder, j["id"] + "_face.png")


def remember(j, folder):
    """A character that is kept keeps the face it started with."""
    to = os.path.join(MADE, store.slug(j["title"]).lower() + ".png")
    if (j.get("face_new") or j.get("style") and not os.path.isfile(to)) and os.path.isfile(file(j, folder)):  # a picture in a style does not become the face
        os.makedirs(MADE, exist_ok=True)
        shutil.copyfile(file(j, folder), to + ".tmp")
        os.replace(to + ".tmp", to)


def level(x=None):
    x = x or store.settings().get("face") or "normal"
    return x if x in LEVELS else OFF


@lru_cache(maxsize=64)
def _fits(path, stamp):
    """The reference works with SDXL models, such as Illustrious."""
    try:
        with open(path, "rb") as f:
            head = json.loads(f.read(struct.unpack("<Q", f.read(8))[0]))
        return any(k.startswith("conditioner.embedders.1.") for k in head)
    except (OSError, ValueError, struct.error):
        return False


def fits(path):
    try:
        return _fits(path, os.path.getmtime(path))
    except OSError:
        return False


def ready(model):
    root = os.path.join(store.ENGINE, "models")
    if not (os.path.isfile(os.path.join(root, "ipadapter", MODEL)) and os.path.isfile(os.path.join(root, "clip_vision", READER))):
        return False
    path = next((p for d in [os.path.join(root, "checkpoints"), *store.settings()["model_folders"]] if os.path.isfile(p := os.path.join(d, model))), None)
    return bool(path) and _fits(path, os.path.getmtime(path))


def source(name, old=""):
    """The picture whose face is used: the one that was chosen, else the picture that is remade, else the one of the headshot."""
    lib, key = store.library(), name.lower().replace("_", " ")
    chosen = store.read_json(store.own("faces.json"), {}).get(key)
    mine = [x for x in lib if x["name"].lower() == key]
    if chosen and any(x["f"] == chosen for x in mine):
        return chosen
    if old:
        return old
    made = store.slug(key).lower() + ".png"
    if os.path.isfile(os.path.join(MADE, made)):
        return "made:" + made
    return next((x["f"] for x in mine if x.get("head")), "")


def choose(rel):
    """From now on this picture is the face of the character. Choosing it again takes the choice back."""
    x = next((x for x in store.library() if x["f"] == rel), None)
    if not x:
        raise store.Problem("This picture is not in Characters any more.")
    saved = store.read_json(store.own("faces.json"), {})
    key = x["name"].lower()
    on = saved.get(key) != rel
    if on:
        saved[key] = rel
    else:
        del saved[key]
    store.write_json(store.own("faces.json"), saved)
    return on


def picture(rel, to):
    """The head on white, large enough to read the face. False if no face can be seen."""
    if rel.startswith("made:"):
        shutil.copyfile(os.path.join(MADE, os.path.basename(rel[5:])), to)
        return True
    with Image.open(store.sticker_path(rel)) as im:
        out, sure = heads.crop(im, 512)
    if sure < .25:
        return False
    page = Image.new("RGBA", out.size, "white")
    page.alpha_composite(out)
    page.convert("RGB").save(to)
    return True


def portrait(im, to):
    """The same from a picture in memory."""
    out, _ = heads.crop(im, 512)
    page = Image.new("RGBA", out.size, "white")
    page.alpha_composite(out)
    page.convert("RGB").save(to)


def keep_file(j, folder):
    """The face of the picture that is followed, kept with the job. False when there is none."""
    to = file(j, folder)
    if level(j.get("face")) == OFF or not j.get("face_of") or os.path.isfile(to):
        return os.path.isfile(to)
    try:
        return picture(j["face_of"], to)
    except (OSError, store.Problem):
        return False


def put(g, j, folder):
    """Adds the face to the engine's work."""
    if level(j.get("face")) == OFF or not (j.get("face_of") or j.get("face_new")) or not ready(j["model"]):
        return
    name = j["id"] + "_face.png"
    to = os.path.join(folder, name)
    draw = j.get("face_new") if not os.path.isfile(to) and "13" in g else None
    if not os.path.isfile(to) and not draw:  # kept with the job, so finishing a draft does not depend on the old picture
        try:
            if not j.get("face_of") or not picture(j["face_of"], to):
                j["face_of"] = ""
                return
        except (OSError, store.Problem):  # the picture is gone
            j["face_of"] = ""
            return
    drawing, close, change = LEVELS[j["face"]]
    drawing, close = (x * style.ease(j.get("style")) for x in (drawing, close))
    if draw:  # a new character: first the face, then everything else follows it
        g["210"] = {"class_type": "CLIPTextEncode", "inputs": {"text": draw["prompt"], "clip": ["4", 0]}}
        g["211"] = {"class_type": "CLIPTextEncode", "inputs": {"text": draw["negative"], "clip": ["4", 0]}}
        g["209"] = {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}}
        g["212"] = {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["210", 0], "negative": ["211", 0], "latent_image": ["209", 0], "seed": draw["seed"],
                    **{k: g["13"]["inputs"][k] for k in ("steps", "cfg", "sampler_name", "scheduler")}, "denoise": 1.0}}
        g["200"] = {"class_type": "VAEDecode", "inputs": {"samples": ["212", 0], "vae": ["3", 2]}}
        g["214"] = {"class_type": "SaveImage", "inputs": {"images": ["200", 0], "filename_prefix": j["id"] + "/face"}}
    else:
        g["200"] = {"class_type": "LoadImage", "inputs": {"image": name}}
    g["201"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": MODEL}}
    g["202"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": READER}}
    def follow(n, weight, users, weight_type="linear", end_at=1.0):
        users = [u for u in users if u in g]
        if users:
            g[n] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": ["3", 0], "ipadapter": ["201", 0], "image": ["200", 0], "clip_vision": ["202", 0],
                    "weight": weight, "weight_type": weight_type, "combine_embeds": "concat", "start_at": 0.0, "end_at": end_at, "embeds_scaling": "V only"}}
            for u in users:
                g[u]["inputs"]["model"] = [n, 0]
    follow("203", drawing, ["13"])
    follow("204", close, ["25", "27"], weight_type="composition", end_at=0.55)
    if "25" in g:
        g["25"]["inputs"]["denoise"] = max(g["25"]["inputs"]["denoise"], change)
    if not any(n in g for n in ("203", "204")):
        for n in ("200", "201", "202"):
            del g[n]
