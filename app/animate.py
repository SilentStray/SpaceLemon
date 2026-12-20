"""Moving characters: a picture from the library becomes a short animation with a transparent background.
The animation is a file beside the picture, with the same name and the ending .webp."""
import hashlib
import io
import json
import os
import random
import re

import numpy as np
from PIL import Image

import heads
import invent
import mix
import motion
import pose
import store
import wan
import wear

VIDEO = {"high": "Wan2_2-I2V_AniSoraV3_2_HIGH_14B_fp8_e4m3fn_scaled_KJ.safetensors", "low": "Wan2_2-I2V_AniSoraV3_2_LOW_14B_fp8_e4m3fn_scaled_KJ.safetensors",  # AniSora V3.2: Wan 2.2, trained on anime
         "text": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "vae": "wan_2.1_vae.safetensors"}
WHERE = {"high": "diffusion_models", "low": "diffusion_models", "text": "text_encoders", "vae": "vae"}
PACES = ("drawn", "few")  # the timing of hand-drawn anime, see timing.py
RATES = {12: 1, 8: 2, 16: 1}  # 16: the model's own, for PACES. drawings a second, as in anime: on twos and on threes -> every how many frames of the model one is kept
SIZES = {False: ((512, 832), (576, 736), (640, 640), (736, 576), (832, 512)), True: ((640, 1040), (720, 928), (800, 800), (928, 720), (1040, 640))}
BACKS = ((0, 200, 70), (30, 80, 255), (255, 0, 200))
STEPS, FIRST = 8, 3  # as its makers run it; the first model draws while more than 90% is noise
SHARE = (.07, .03, .2, .32, .04, .3)  # the rest is for the copies the window plays
LAST = ("Getting it ready to play", round(sum(SHARE), 3), round(1 - sum(SHARE), 3))
COPIES = (540, 200, "head")
READY = """# Animations to choose from. Name | what happens. Add your own lines; the app sees them when you open the list.
# Name [sfw, nsfw] | ... is only offered for pictures with those ratings.
# [sfw] | ... is added to every animation of a picture with that rating. A rating without such a line gets the one called [other].

[sfw] | She stays fully dressed and her clothes stay in place. Cheerful, friendly mood.
[other] | Her outfit stays exactly as it is in the picture.

Breathing and blinking | She stands still and breathes gently, blinks, and her hair sways a little.
Wave | She smiles and waves at the viewer with one hand.
Hair in the wind | Wind blows through her hair and her clothes, which flutter to the side. She blinks.
Smile and wink | She tilts her head, smiles and winks with one eye.
Nod | She nods twice and smiles.
Look around | She slowly looks to the left, then to the right, then back at the viewer.
Laugh | She laughs happily, her eyes closed and her shoulders moving.
Surprised | She opens her eyes wide and raises her eyebrows in surprise, then relaxes.
Bounce on the spot | She bounces lightly on her feet to the beat, her hair and clothes moving along.
Dance | She dances cheerfully on the spot, moving her arms and shoulders to the beat.
Walk on the spot | She walks on the spot with a steady step, arms swinging.
Talk | She talks to the viewer, her mouth moving, with small gestures.
"""
MORE = """# more movements
Blow a kiss | She raises one hand to her lips and blows a kiss towards the viewer, then smiles.
Hair flip | She flips her hair over her shoulder with one hand and lifts her chin with a confident smile.
Look over her shoulder | She turns her head, looks over her shoulder at the viewer and smiles.
Strike a pose | She shifts her weight to one hip, puts a hand on it and lifts her chin, then relaxes.
Stretch | She stretches both arms up high, arches her back a little, then relaxes with a sigh.
Sway | She sways slowly from side to side to soft music, her eyes half closed.
Twirl | She twirls once on the spot, her hair and clothes flying out, and stops facing the viewer.
Lean in | She leans in towards the viewer, tilts her head and smiles playfully.
Beckon | She beckons to the viewer with one finger and a playful smile.
Shy | She glances away shyly, tucks a strand of hair behind her ear and looks back.
"""


def _list():
    return os.path.join(store.settings()["prompts"], "animations.txt")


def _read():
    """-> (animations to choose from, {rating: what it adds})"""
    p = _list()
    if not os.path.isfile(p):
        with open(p, "w", encoding="utf8") as f:
            f.write(READY + "\n" + MORE)
    with store.lock:
        with open(p, "rb") as f:
            whole = f.read()
        if MORE.splitlines()[0].encode() not in whole:  # a list from before: the new ones go under it, once. What the person wrote stays as it is
            have = {x.partition("|")[0].split("[")[0].strip().lower() for x in whole.decode("utf-8-sig", "replace").splitlines()}
            new = [x for x in MORE.splitlines() if x.startswith("#") or x.partition("|")[0].strip().lower() not in have]
            with open(p, "ab") as f:
                f.write((b"" if whole.endswith(b"\n") else b"\n") + ("\n" + "\n".join(new) + "\n").encode())
    out, adds = {}, {}
    with open(p, encoding="utf-8-sig") as f:
        for line in f:
            name, bar, text = (x.strip() for x in line.partition("|"))
            if not bar or not name or name.startswith("#"):
                continue
            m = re.fullmatch(r"(.*?)\s*\[([^\]]*)\]", name)
            only = [x.strip().lower() for x in m[2].split(",") if x.strip()] if m else []
            if m and not m[1]:
                adds.update(dict.fromkeys(only, text))
            elif text:
                out.setdefault(m[1] if m else name, {"prompt": text, "ratings": only})
    return [{"name": k, **v} for k, v in out.items()], adds


def presets():
    return _read()[0]


def adds(rating):
    """What a rating adds to the prompt of its animations."""
    a = _read()[1]
    return a.get(rating, a.get("other", ""))


def set_adds(rating, text):
    """The person changed what a rating adds: from now on for all its animations."""
    text = check(text).replace("|", " ") if str(text or "").strip() else ""
    if rating not in store.known():
        raise store.Problem("Choose one of the ratings.")
    if text == adds(rating):
        return
    with store.lock:
        with open(_list(), encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
        row, at = f"[{rating}] | {text}", next((i for i, x in enumerate(lines) if re.match(re.escape(f"[{rating}]") + r"\s*\|", x.strip(), re.I)), None)
        if at is None:
            lines.insert(next((i for i, x in enumerate(lines) if x.strip() and not x.startswith("#")), len(lines)), row)
        else:
            lines[at] = row
        with open(_list() + ".part", "w", encoding="utf8") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(_list() + ".part", _list())


def check(text):
    text = " ".join(str(text or "").split())[:1500]
    if not text:
        raise store.Problem("Write what should happen in the animation first.")
    if store.YOUNG.search(store.booru(text)):
        raise store.Problem("The text has a word for a child or teenager. These characters are adults only, so take it out.")
    return text


def add_preset(name, text, only=()):
    """only: the ratings it is offered for; none = all"""
    name, text = " ".join(re.sub(r"[|#\[\]]", " ", str(name or "")).split())[:60], check(text).replace("|", " ")
    if not name:
        raise store.Problem("Give it a name first.")
    if any(x["name"].lower() == name.lower() for x in presets()):
        raise store.Problem(f"There is already an animation called {name}.")
    only = [x for x in only or () if x in store.known()]
    tag = f" [{', '.join(only)}]" if only and set(only) != set(store.ratings()) else ""
    with store.lock:
        with open(_list(), "rb") as f:
            whole = f.read()
        with open(_list(), "ab") as f:
            f.write((b"" if whole.endswith(b"\n") else b"\n") + f"{name}{tag} | {text}\n".encode())
    return name


def missing():
    m = os.path.join(store.ENGINE, "models")
    return [v for k, v in VIDEO.items() if not os.path.isfile(os.path.join(m, WHERE[k], v))]


HAIR = re.compile(r"\b(hair|ponytail|twintails|braids?|bun|bob cut)\b", re.I)


def ask(f, r):
    """What the writer (wan.py) needs to know."""
    x, p = _item(f), _prompt(f)
    tags, sure = mix.tags(store.booru(store.choose(p["prompt"]))), p["source"] in ("picture", "list")
    known = ", ".join(tags if sure else [t for t in tags if HAIR.search(t)] if p["source"] == "look" else [])  # look: only the character is known, not this outfit
    out = {"known": known, "loop": r.get("loop") is True, "room": max(40, wan.MOST - len((adds(x["rating"])).split())),
           "clothes": _worn(p) if sure else [], "seconds": _seconds(r), "pick": random.randrange(1, 10 ** 6) if r.get("auto") == "other" else 0}
    if r.get("auto"):
        return {**out, "acts": _words(f, r["auto"] == "other")[0]}
    return {**out, "idea": check(r.get("text"))}


def _worn(p):
    return [x for x in wear.parts(p["prompt"])[0] if not wear.NO_SHIRT.match(x)]


def _seconds(r):
    try:
        return min(5, max(1, float(r.get("seconds") or 3)))
    except (TypeError, ValueError):  # still being typed
        return 3


JOBS, DRAFTS = {}, ""  # the new characters in Create, set by the engine


def _job(f):
    """The new character that "job:..." stands for, or None for a picture of the library."""
    if not str(f).startswith("job:"):
        return None
    j = JOBS.get(f[4:])
    if not j or j["status"] != "done" or j.get("kind"):
        raise store.Problem("That new character is no longer waiting in Create.")
    return j


def picture(f):
    j = _job(f)
    return os.path.join(DRAFTS, j["id"], j["file"]) if j else store.sticker_path(f)


def _prompt(f):
    j = _job(f)
    return {"source": "picture", "prompt": j["prompt"]} if j else store.prompt_of(f)


def _item(f):
    j = _job(f)
    if j:
        return {"f": f, "theme": j["theme"], "name": j["title"], "rating": j["rating"]}
    x = next((x for x in store.library() if x["f"] == f), None)
    if not x:
        raise store.Problem("That picture is no longer in the library.")
    return x


def suggest(f, r):
    """The prompt for one picture. r: auto = "own" or "other" for a movement that suits it, or text = the words of the person; seconds, loop."""
    text = check(wan.write(**ask(f, r)))
    return _his(text) if store.man(_prompt(f)["prompt"]) else text


def _his(text):
    """The movements are written about women: the same about a man."""
    for a, b in ((r"\bshe\b", "he"), (r"\bherself\b", "himself"), (r"\bhers\b", "his"), (r"\bher(?=\s+(?!and\b|with\b|to\b|in\b|from\b|as\b|on\b|at\b|while\b)\w)", "his"), (r"\bher\b", "him"), (r"\bwoman\b", "man")):
        text = re.sub(a, lambda m: b.capitalize() if m[0][0].isupper() else b, text, flags=re.I)
    return text


def _words(f, other=False):
    """-> (words, are they of the picture itself). A movement that fits the rating of a picture, made from the words of that rating's prompts: the expression and pose of the picture itself,
    or (other) those of somebody else in the list of this theme and rating."""
    x, p = _item(f), _prompt(f)
    mine = _acts(mix.split(store.choose(p["prompt"]), x["name"])[1]) if p["source"] in ("picture", "list") else []
    words = [] if other else mine
    own = bool(words)
    if other and x["rating"] == "sfw":  # another movement that suits this picture, not the pose of somebody else
        return [], True
    if not words:
        pool = [w for w in (_acts(s) for s in mix.outfits(x["theme"], x["rating"], store.man(p["prompt"])).values()) if w and set(w) != set(mine)]
        words = random.choice(pool) if pool else mine
    return words, own


# words about the camera, the style and the place: nothing that moves. And clothes the list of clothes does not know
STILL = re.compile(r"^from (behind|side|above|below|the side)$|^(dutch angle|pov|solo|simple background|white background)$|\b(fashion|theme|style|background|windbreaker|shot)$|full body|masterpiece|quality", re.I)


def _acts(scene):
    """The expression and the pose: what is left of a scene without the clothes."""
    d = mix.data()
    themes = {t.replace("_", " ").lower() for t in {*d.themes, *(t for t, _ in d.scenes)}}
    return [w for w in wear.parts(scene)[1] if not wear.BARE.match(w) and not STILL.search(w) and w.lower().replace("_", " ") not in themes]


def job(f, r):
    """What is the same for every try of one animation."""
    path = picture(f)
    pace = r["rate"] if r.get("rate") in PACES else ""
    rate, seconds = 16 if pace else int(r.get("rate") or 12), float(r.get("seconds") or 3)
    if rate not in RATES or rate == 16 and not pace or not 1 <= seconds <= 5:
        raise store.Problem("An animation is 1 to 5 seconds long, with 12 or 8 drawings a second.")
    x = _item(f)
    if not os.path.isfile(path):
        raise store.Problem("That picture is no longer in the library.")
    p = _prompt(f)
    clothes = _worn(p) if p["source"] in ("picture", "list") else []
    copies = bool(r.get("video"))
    if copies:
        a = ask(f, {"auto": "own"})
        text = check(motion.words(a["known"], a["clothes"]))
    else:
        text = suggest(f, r) if r.get("auto") or r.get("improve") else check(r.get("text"))
    done = text.startswith(("An adult woman", "An adult man"))  # says what she wears already
    more = [adds(x["rating"]), "She wears: " + ", ".join(clothes) + "." if clothes and not done else ""]
    if store.man(p["prompt"]):
        text, more = _his(text) if re.search(r"\bman\b", _his(text), re.I) else "An adult man. " + _his(text), [_his(y) for y in more]
    check(" ".join(more) or "-")
    return {"kind": "anim", "adds": " ".join(y for y in more if y), "library": store.current()["id"], "old": f, "sheet": "", "theme": x["theme"], "rating": x["rating"], "title": x["name"], "stem": _job(f)["stem"] if _job(f) else os.path.splitext(os.path.basename(path))[0],
            "prompt": text, "common": "", "negative": "", "mode": "anim", "model": VIDEO["high"],
            "seconds": seconds, "rate": rate, "pace": pace, "loop": r.get("loop") is True and not copies, "large": bool(r.get("large")) and not copies, **({"every": RATES[rate], "model": motion.FILES["model"][1]} if copies else {})}


def page(j, folder):
    """The picture on a flat colour that the character does not have, with some room to move."""
    with Image.open(picture(j["old"])) as im:
        im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    im = im.crop(box) if box else im
    fit = lambda s: min(s[0] * .82 / im.width, s[1] * .9 / im.height)
    w, h = max(SIZES[j["large"]], key=fit)
    k = fit((w, h))
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), _key(im))
    out.alpha_composite(im, ((w - im.width) // 2, h - im.height - round(h * .03)))
    name = j["id"] + "_anim.png"
    out.convert("RGB").save(os.path.join(folder, name))
    return name, w, h


def _key(im):
    """A flat colour that the character does not have."""
    px = np.asarray(im.convert("RGBA")).reshape(-1, 4)
    px = px[px[:, 3] > 200][:, :3].astype(int)
    return max(BACKS, key=lambda c: np.percentile(np.abs(px - c).sum(1), 1) if len(px) else 0)


def graph(j, folder, upscaler):
    if j.get("video"):
        with Image.open(picture(j["old"])) as im:
            im = im.convert("RGBA")
        back, name = _key(im), j["id"] + "_anim.png"
        motion.page(im, j["video"], back).save(os.path.join(folder, name))
        j["behind"], j["most"] = list(back), motion.most(im, back)
        return motion.graph(j, name, upscaler, motion.COLOURS[back])
    name, w, h = page(j, folder)
    extra = " ".join([*(x["words"].rstrip(".") + "." for x in j.get("loras") or [] if x["words"]), j["adds"]])  # the words LoRAs need
    every = RATES[j["rate"]]
    n = max(5, int(round(j["seconds"] * j["rate"] * every / 4)) * 4 + 1)
    N = lambda c, **i: {"class_type": c, "inputs": i}
    text = j["prompt"] + " " + extra + " " + wan.END + " " + wan.scores(j["prompt"])
    if not re.search(r"\badult\b", j["prompt"], re.I):
        text = "An adult woman. " + text
    g = {"1": N("UNETLoader", unet_name=VIDEO["high"], weight_dtype="default"), "2": N("UNETLoader", unet_name=VIDEO["low"], weight_dtype="default"),
         "5": N("ModelSamplingSD3", model=["1", 0], shift=5.0), "6": N("ModelSamplingSD3", model=["2", 0], shift=5.0),
         "7": N("CLIPLoader", clip_name=VIDEO["text"], type="wan"), "8": N("VAELoader", vae_name=VIDEO["vae"]),
         "9": N("CLIPTextEncode", clip=["7", 0], text=text), "10": N("CLIPTextEncode", clip=["7", 0], text=""),
         "11": N("LoadImage", image=name),
         "12": N("WanFirstLastFrameToVideo", positive=["9", 0], negative=["10", 0], vae=["8", 0], width=w, height=h, length=n, batch_size=1, start_image=["11", 0], **({"end_image": ["11", 0]} if j["loop"] else {}))}
    sample = dict(noise_seed=j["seed"], steps=STEPS, cfg=1.0, sampler_name="euler", scheduler="simple", positive=["12", 0], negative=["12", 1])
    g["13"] = N("KSamplerAdvanced", model=["5", 0], add_noise="enable", latent_image=["12", 2], start_at_step=0, end_at_step=FIRST, return_with_leftover_noise="enable", **sample)
    g["14"] = N("KSamplerAdvanced", model=["6", 0], add_noise="disable", latent_image=["13", 0], start_at_step=FIRST, end_at_step=STEPS, return_with_leftover_noise="disable", **sample)
    g["15"] = N("VAEDecode", samples=["14", 0], vae=["8", 0])
    g["16"] = N("UpscaleModelLoader", model_name=upscaler)
    g["37"] = N("StudioAnimation", images=["15", 0], upscale_model=["16", 0], every=every, fps=j["rate"], loop=j["loop"], folder=j["id"])
    # what each step is called, its nodes, and its share of the time: one bar for the whole process
    steps = {"Loading the video model": ("1", "2", "5", "6", "7", "8", "9", "10", "11", "16", *(n for n, x in g.items() if "Lora" in x["class_type"])), "Preparing the movement": ("12",), "Drawing the movement": ("13",), "Drawing the details": ("14",),
             "Making the pictures": ("15",), "Enlarging, cutting out and saving": ("37",)}
    return g, {k: [label, round(sum(SHARE[:i]), 3), SHARE[i]] for i, (label, ids) in enumerate(steps.items()) for k in ids}


# ---------------------------------------------------------------- beside the picture in the library
def beside(path):
    return os.path.splitext(path)[0] + ".webp"


def keep(j, made):
    """The finished animation goes beside its picture. One that was there goes to the removed pictures."""
    path = store.sticker_path(j["old"])
    if not os.path.isfile(path):
        raise store.Problem("The picture of this animation is no longer in the library.")
    drop(j["old"], False)
    with open(made, "rb") as a, open(beside(path), "xb") as b:
        b.write(a.read())
    return j["old"]


def drop(rel, must=True):
    """Takes the animation of a picture away. Returns where it went."""
    if os.path.isfile(beside(store.sticker_path(rel))):
        return store.remove(os.path.splitext(rel)[0] + ".webp")
    if must:
        raise store.Problem("This picture has no animation.")


def stand(f, video, start):
    """The order for a new picture of the same character, in the pose in which a movement begins."""
    j = _job(f)
    x, p = _item(f), j or store.prompt_of(f)
    first = motion.frames(motion.where(video), start, 8, 1)
    if not first:
        raise store.Problem("The video has nothing at that moment. Choose an earlier start.")
    tags = next((m["tags"] for m in motion.moves() if m["id"] == video), "")
    stay = [t for t in (t.strip() for t in store.choose(p.get("prompt") or "").split(",")) if t and not invent.STANCE.match(re.sub(r":[\d.]+$", "", t.strip("()")))]
    return {**({"label": f"{x['name']}, , , "} if j else {"old": f}), "theme": x["theme"], "rating": x["rating"], "mode": "new", "prompt": ", ".join([*(["solo"] if "solo" not in stay else []), *stay, *([tags] if tags else [])]),
            "common": p.get("common") or "", "negative": p.get("negative") or "", "pose": pose.read(first[0])["pose"], "face": "normal", "clothes": True, "count": 1, "crop": False}


# ---------------------------------------------------------------- for the window: all drawings on one page
STRIPS = os.path.join(store.DATA, "strips")


def strip(path, size):
    """size: the height in pixels, or 'head' for the head only. -> {key, n, fps, cols, w, h}"""
    s = os.stat(path)
    key = hashlib.md5(f"{s.st_size} {s.st_mtime_ns} {size}".encode()).hexdigest()[:24]
    note = os.path.join(STRIPS, key + ".json")
    got = store.read_json(note, None)
    if got and os.path.isfile(os.path.join(STRIPS, key + ".png")):
        return got
    if path.lower().endswith(motion.KINDS):
        pics = [im.convert("RGBA") for im in motion.frames(path, 0, 12, 60)]
        if not pics:
            raise store.Problem("This video could not be read.")
        for im in pics:
            im.thumbnail((size * 2, size), Image.LANCZOS)
        return _strip(pics, [83] * len(pics), key)
    stay = []
    with Image.open(path) as im:
        n, pics, box = getattr(im, "n_frames", 1), [], None
        for i in range(n):
            im.seek(i)
            one = im.convert("RGBA")
            stay.append(im.info.get("duration") or 83)
            if size == "head":
                box = box or heads.where(one)[0]
                one = one.crop(box).resize((200, 200), Image.LANCZOS)
            else:
                one.thumbnail((size * 2, size), Image.LANCZOS)
            pics.append(one)
    return _strip(pics, stay, key)


def _strip(pics, stay, key):
    n, note = len(pics), os.path.join(STRIPS, key + ".json")
    w, h = pics[0].size
    cols = max(1, min(n, 8192 // w))
    page = Image.new("RGBA", (cols * w, -(-n // cols) * h))
    for i, one in enumerate(pics):
        page.paste(one, (i % cols * w, i // cols * h))
    out = io.BytesIO()
    page.save(out, "PNG", compress_level=2)
    os.makedirs(STRIPS, exist_ok=True)
    tmp = os.path.join(STRIPS, f"{key}_{random.randrange(10 ** 9)}.part")
    with open(tmp, "wb") as f:
        f.write(out.getvalue())
    os.replace(tmp, os.path.join(STRIPS, key + ".png"))
    got = {"key": key, "n": n, "fps": round(n * 1000 / sum(stay), 2), "cols": cols, "w": w, "h": h}
    if max(stay) > min(stay) * 1.3:  # some drawings stay longer: which one to show on every beat
        got.update(fps=16, order=[i for i, t in enumerate(stay) for _ in range(max(1, round(t * .016)))])
    store.write_json(note, got)
    return got
