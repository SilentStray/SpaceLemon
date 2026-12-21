"""Clothes by themselves: made from words, drawn without anybody in them, and kept to dress any character in.
And reference pictures: the clothes, or the style and colours, of any picture."""
import base64
import binascii
import hashlib
import io
import os
import re
import shutil
import time
import uuid

import numpy as np
from PIL import Image, ImageDraw

import face
import heads
import rules
import store
import wall
import wear

FOLDER = os.path.join(store.DATA, "wardrobe")   # one picture for each, and the list
LIST = os.path.join(FOLDER, "wardrobe.json")
SEEN = os.path.join(store.DATA, "references")   # the reference pictures that were used last
KEEP_SEEN = 60
QUALITY = "masterpiece, best quality, amazing quality, simple background, white background"
NOBODY = "multiple views, reference sheet, variations, face, head, hair, skin, hands"  # without weights: those give neon colours
WORN = re.compile(r"^(?:(?:[\w-]+ )+tucked in|strap slip|off shoulder|partially unbuttoned)$", re.I)  # how clothes are worn goes with the clothes
BARE = re.compile(r"^(?:completely )?(?:nude|naked)$", re.I)
USES = {"clothes": "the clothes", "style": "the style and colours", "both": "the clothes, style and colours"}
POWER = {"light": .6, "normal": .9, "strong": 1.2}   # tried: the clothes; the style needs a little more


# ---------------------------------------------------------------- clothes
def tags(text):
    """The words for clothes, cleaned. Words for children's clothes are refused like everywhere."""
    out = list(dict.fromkeys(x for x in (y.strip() for y in store.booru(str(text or "")).split(",")) if x))
    if store.YOUNG.search(", ".join(out)):
        raise store.Problem("The words have one for a child or teenager. These characters are adults only, so take it out.")
    if len(out) > 40 or sum(map(len, out)) > 1500:
        raise store.Problem("That is too long. Use at most 40 words or short phrases.")
    return out


def rows():
    return [x for x in store.read_json(LIST, []) if os.path.isfile(path(x["id"]))]


def path(i):
    return os.path.join(FOLDER, re.sub(r"\W", "", str(i)) + ".png")


def find(i):
    x = next((x for x in rows() if x["id"] == i), None)
    if not x:
        raise store.Problem("That outfit is not there any more. Choose another one.")
    return x


def _name(name, taken):
    name = " ".join(str(name or "").split())[:60] or "Outfit"
    out, n = name, 1
    while out.lower() in taken:
        n += 1
        out = f"{name} {n}"
    return out


def invent(theme, man, seed):
    """Clothes that fit a theme, with its own rules."""
    if theme not in store.themes():
        raise store.Problem("Choose a theme first.")
    for k in range(8):
        worn = wear.parts(rules.make(theme, "sfw", f"{seed}/{k}", man)[1])[0]
        worn = [x for x in worn if not wear.NO_SHIRT.match(x)]
        if len(worn) > 1:
            break
    if not worn:
        raise store.Problem("This theme has no words for outfits. Describe one yourself.")
    return ", ".join(wear.colour(worn, seed))


def prompt(words):
    """(prompt, negative) for the engine: an outfit with nobody in it."""
    return f"no humans, (invisible, headless:1.1), full outfit, {', '.join(tags(words))}, clothes, solo, standing, full body, front view, centered, {QUALITY}", f"{NOBODY}, {store.negative()}"


def jobs(r):
    """r: words, name, count, seed"""
    words = tags(r.get("words"))
    if not words:
        raise store.Problem("Describe the outfit first, or let the app invent one.")
    full, neg = prompt(", ".join(words))
    taken, name = {x["name"].lower() for x in rows()}, r.get("name") or ", ".join(words[:2]).capitalize()
    return [{"kind": "wear", "library": "", "old": "", "sheet": "", "theme": "", "rating": "", "stem": "clothes", "title": _name(name, taken), "prompt": ", ".join(words), "common": "", "negative": "",
             "full": full, "full_negative": neg, "mode": "wear"} for _ in range(max(1, min(8, int(r.get("count") or 1))))]


def graph(g, j):
    g = {k: g[k] for k in ("3", "4", "10", "11", "13")}
    how = {k: v for k, v in g["13"]["inputs"].items() if k in ("steps", "cfg", "sampler_name", "scheduler")}
    g["10"]["inputs"]["text"], g["11"]["inputs"]["text"] = j["full"], j["full_negative"]
    g["12"] = {"class_type": "EmptyLatentImage", "inputs": {"width": 832, "height": 1216, "batch_size": 1}}
    g["13"] = {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["10", 0], "negative": ["11", 0], "latent_image": ["12", 0], **how, "seed": j["seed"], "denoise": 1.0}}
    wall.calm(g, "13")
    g["14"] = {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 2]}}
    g["70"] = {"class_type": "SaveImage", "inputs": {"images": ["14", 0], "filename_prefix": j["id"] + "/draft"}}
    return g


def keep(j, drawn):
    """Puts a drawing with the clothes that are kept."""
    all_ = store.read_json(LIST, [])
    i = uuid.uuid4().hex[:10]
    os.makedirs(FOLDER, exist_ok=True)
    shutil.copyfile(drawn, path(i))
    x = {"id": i, "name": _name(j["title"], {y["name"].lower() for y in all_}), "words": j["prompt"], "t": round(time.time())}
    store.write_json(LIST, [x, *all_])
    return x


def change(i, name, words):
    x, all_ = find(i), store.read_json(LIST, [])
    words = tags(words)
    if not words:
        raise store.Problem("Describe the outfit. The words go into the prompt.")
    if not str(name or "").strip():
        raise store.Problem("Give the outfit a name.")
    new = {**x, "name": _name(name, {y["name"].lower() for y in all_ if y["id"] != i}), "words": ", ".join(words)}
    store.write_json(LIST, [new if y["id"] == i else y for y in all_])
    return new


def remove(i):
    x, all_ = find(i), store.read_json(LIST, [])
    to = os.path.join(store.DATA, "removed", "wardrobe")
    os.makedirs(to, exist_ok=True)
    os.replace(path(i), os.path.join(to, f"{store.slug(x['name'])}_{i}.png"))
    store.write_json(LIST, [y for y in all_ if y["id"] != i])


# ---------------------------------------------------------------- wearing them
def undressed(text, bare=True):
    """A prompt without its words for clothes. {prompt} and everything else stay."""
    def gone(x):
        y = re.sub(r"^\(+|(?::[\d.]+)?\)+$", "", x.strip()).strip()
        return bool(WORN.match(y)) or wear.is_wear(y) or bool(wear.ALSO.match(y)) or bare and bool(BARE.match(y))
    def group(m):
        left = [x.strip() for x in m[1].split(",") if x.strip() and not gone(x)]
        return f"({', '.join(left)}{m[2] or ''})" if left else ""
    text = re.sub(r"(?<!\\)\(([^()]*?)(:[\d.]+)?(?<!\\)\)", group, text)
    return ", ".join(x for x in (y.strip() for y in text.split(",")) if x and not gone(x))


def put_on(text, words, was=""):
    """The same prompt in these clothes. was: the words of the outfit it had; not all of them are known as clothes."""
    gone = {x.lower() for x in tags(words) + tags(was)}
    left = [x for x in (y.strip() for y in undressed(text).split(",")) if x and x.lower() not in gone]
    return ", ".join([*left, words] if words else left)


def stress(text, words):
    """The outfit counts for more than the words of the theme, which would change its colours otherwise."""
    return text.replace(words, f"({words}:1.15)", 1) if words and not re.search(r"[()]", words) else text


def share(who, outfits, turns):
    """Who wears what in a batch. who: the name of every picture. -> [(number of the picture, outfit)]; outfit None: automatic.
    turns: the characters take turns and keep their outfit in all their pictures. Otherwise everybody is made in every outfit."""
    outfits = outfits or [None]
    if turns:
        names = list(dict.fromkeys(who))
        return [(i, outfits[names.index(x) % len(outfits)]) for i, x in enumerate(who)]
    return [(i, o) for i in range(len(who)) for o in outfits]


def square(page, to):
    """Only what is drawn, in the middle of a white square: that is how the engine looks at it."""
    page.thumbnail((1400, 1400))
    box = page.convert("L").point(lambda v: 255 if v < 238 else 0).getbbox()
    if box:
        page = page.crop(box)
    k = max(page.size)
    out = Image.new("RGB", (k, k), "white")
    out.paste(page, ((k - page.width) // 2, (k - page.height) // 2))
    out.resize((672, 672), Image.LANCZOS).save(to)


def picture(i, to):
    with Image.open(path(i)) as im:
        square(im.convert("RGB"), to)


# ---------------------------------------------------------------- a reference picture
def seen(i):
    return os.path.join(SEEN, re.sub(r"\W", "", str(i)) + ".png")


def take(r):
    """r: image (a file, in base64) or f (a saved picture). Keeps a small copy. -> {id, words: its clothes, when the app knows them}"""
    try:
        if r.get("f"):
            im = Image.open(store.sticker_path(r["f"]))
        else:
            raw = base64.b64decode(str(r.get("image") or "").split(",")[-1], validate=True)
            im = Image.open(io.BytesIO(raw))
        if im.width * im.height > 120_000_000:
            raise store.Problem("This picture is too big.")
        im = im.convert("RGBA")
    except (OSError, binascii.Error, ValueError, Image.DecompressionBombError) as e:
        raise store.Problem("This file can't be read as a picture.") from e
    im.thumbnail((1400, 1400))
    page = Image.new("RGBA", im.size, "white")
    page.alpha_composite(im)
    out = io.BytesIO()
    page.convert("RGB").save(out, "PNG")
    i = hashlib.sha1(out.getvalue()).hexdigest()[:14]
    os.makedirs(SEEN, exist_ok=True)
    with open(seen(i), "wb") as f:
        f.write(out.getvalue())
    for old in sorted((os.path.join(SEEN, x) for x in os.listdir(SEEN)), key=os.path.getmtime, reverse=True)[KEEP_SEEN:]:
        os.remove(old)
    worn = wear.parts(store.prompt_of(r["f"])["prompt"])[0] if r.get("f") else []
    return {"id": i, "words": ", ".join(x for x in worn if not wear.NO_SHIRT.match(x))}


def check(r):
    """A reference as the window sends it, or None."""
    if not r or not r.get("id"):
        return None
    if not os.path.isfile(seen(r["id"])):
        raise store.Problem("The reference picture is not there any more. Choose it again.")
    use = r.get("use") if r.get("use") in USES else "clothes"
    return {"id": re.sub(r"\W", "", r["id"]), "use": use, "strength": r.get("strength") if r.get("strength") in POWER else "normal", "words": ", ".join(tags(r.get("words"))) if use != "style" else ""}


def headless(page):
    """Without the head: the face and hair belong to the character."""
    got, _ = heads.find(np.asarray(page))
    if got:
        x, y, side = got
        ImageDraw.Draw(page).ellipse((x - side * .42, y - side * .5, x + side * .42, y + side * .36), fill="white")
    return page


def file(j, folder):
    return os.path.join(folder, j["id"] + "_ref.png")


def show(ref, to):
    with Image.open(seen(ref["id"])) as im:
        square(headless(im.convert("RGB")), to)


def follow(g, j, folder):
    """Adds the reference picture to the first drawing, after face and clothes."""
    ref = j.get("ref")
    if "13" not in g or not ref or not os.path.isfile(file(j, folder)) or not face.ready(j["model"]):
        return
    g.setdefault("201", {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": face.MODEL}})
    g.setdefault("202", {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": face.READER}})
    g["230"] = {"class_type": "LoadImage", "inputs": {"image": j["id"] + "_ref.png"}}
    g["231"] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": g["13"]["inputs"]["model"], "ipadapter": ["201", 0], "image": ["230", 0], "clip_vision": ["202", 0],
                "weight": POWER[ref["strength"]] + (.1 if ref["use"] == "style" else 0), "weight_type": "style transfer" if ref["use"] == "style" else "linear", "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0, "embeds_scaling": "V only"}}
    g["13"]["inputs"]["model"] = ["231", 0]
