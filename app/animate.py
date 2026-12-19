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
import mix
import store
import wan
import wear

VIDEO = {"high": "Wan2_2-I2V_AniSoraV3_2_HIGH_14B_fp8_e4m3fn_scaled_KJ.safetensors", "low": "Wan2_2-I2V_AniSoraV3_2_LOW_14B_fp8_e4m3fn_scaled_KJ.safetensors",  # AniSora V3.2: Wan 2.2, trained on anime
         "text": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "vae": "wan_2.1_vae.safetensors"}
WHERE = {"high": "diffusion_models", "low": "diffusion_models", "text": "text_encoders", "vae": "vae"}
RATES = {12: 1, 8: 2}  # drawings a second, as in anime: on twos and on threes -> every how many frames of the model one is kept
SIZES = {False: ((512, 832), (576, 736), (640, 640), (736, 576), (832, 512)), True: ((640, 1040), (720, 928), (800, 800), (928, 720), (1040, 640))}
BACKS = ((0, 200, 70), (30, 80, 255), (255, 0, 200))
STEPS, FIRST = 8, 3  # as its makers run it; the first model draws while more than 90% is noise
SHARE = (.07, .03, .2, .32, .04, .3)  # the rest is for the copies the window plays
LAST = ("Getting it ready to play", round(sum(SHARE), 3), round(1 - sum(SHARE), 3))
COPIES = (540, 200, "head")
READY = """# Animations to choose from. Name | what happens. Add your own lines; the app sees them when you open the list.
# Name [nsfw, nsfw+] | ... is only offered for pictures with those ratings.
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


READERS = ("Florence-2-large-PromptGen-v2.0", "Florence-2-base-PromptGen-v2.0")
SAW = {}  # what Florence saw: {picture and its time: (words, caption)}


def reader():
    """The Florence model that looks at the pictures, if it is there."""
    e = store.ENGINE
    if os.path.isfile(os.path.join(e, "custom_nodes", "comfyui-florence2", "nodes.py")):
        return next((m for m in READERS if os.path.isfile(os.path.join(e, "models", "LLM", m, "model.safetensors"))), "")
    return ""


def _key(f):
    return f, os.stat(picture(f)).st_mtime_ns


def ask(f, r):
    """What the writer (wan.py) needs to know, besides what Florence sees."""
    x, p = _item(f), _prompt(f)
    known = ", ".join(mix.tags(store.booru(store.choose(p["prompt"])))) if p["source"] in ("picture", "list") else ""
    out = {"known": known, "loop": r.get("loop") is not False, "room": max(40, wan.MOST - len((_end(x["rating"])).split()))}
    if r.get("auto"):
        return {**out, "acts": _words(f, r["auto"] == "other")[0]}
    return {**out, "idea": check(r.get("text"))}


def _end(rating):
    """What comes after every written prompt."""
    return " ".join(x for x in (adds(rating), wan.END) if x)


def looking(g, f, page, asked, end):
    """Adds Florence and the writer to a graph. Node 43 gives the prompt."""
    N = lambda c, **i: {"class_type": c, "inputs": i}
    g["40"] = N("Florence2ModelLoader", model=reader(), precision="fp16")
    for k, task, most in (("41", "prompt_gen_tags", 130), ("42", "more_detailed_caption", 600)):
        g[k] = N("Florence2Run", image=page, florence2_model=["40", 0], text_input="", task=task, fill_mask=False, keep_model_loaded=True, do_sample=False, num_beams=3, max_new_tokens=most)
    g["43"] = N("StudioPrompt", words=["41", 2], caption=["42", 2], ask=json.dumps(asked), end=end)
    return g


def white(f, name, folder):
    """The picture on white, for Florence."""
    with Image.open(picture(f)) as im:
        im = im.convert("RGBA")
    im.thumbnail((1024, 1024), Image.LANCZOS)
    out = Image.new("RGBA", im.size, "white")
    out.alpha_composite(im)
    out.convert("RGB").save(os.path.join(folder, name))
    return name


def seen(f, got=None):
    """Keeps or gives what Florence saw in a picture: (words, caption) or None."""
    if got:
        SAW[_key(f)] = (got["words"][0], got["caption"][0])
    return SAW.get(_key(f))


def written(f, r):
    """The prompt as text, once Florence has looked: {prompt, saw, end}"""
    a, (words, caption) = ask(f, r), seen(f)
    return {"prompt": check(wan.write(words=words, caption=caption, **a)), "saw": wan.say(wan.look(words, caption, a["known"])), "caption": wan.told(caption), "end": wan.END}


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


def suggest(f, other=False):
    """The same as plain text, without Florence."""
    words, own = _words(f, other)
    if not words:
        return "She stands and breathes gently, blinks and smiles. Her hair and clothes sway."
    return ("She moves gently and naturally: " if own else "She changes to this, then goes back to how she started: ") + ", ".join(words) + ". She blinks, and her hair and clothes move along."


def _words(f, other=False):
    """-> (words, are they of the picture itself). A movement that fits the rating of a picture, made from the words of that rating's prompts: the expression and pose of the picture itself,
    or (other) those of somebody else in the list of this theme and rating."""
    x, p = _item(f), _prompt(f)
    mine = _acts(mix.split(store.choose(p["prompt"]), x["name"])[1]) if p["source"] in ("picture", "list") else []
    words = [] if other else mine
    own = bool(words)
    if not words:
        pool = [w for w in (_acts(s) for s in mix.outfits(x["theme"], x["rating"]).values()) if w and set(w) != set(mine)]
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
    rate, seconds = int(r.get("rate") or 12), float(r.get("seconds") or 3)
    if rate not in RATES or not 1 <= seconds <= 5:
        raise store.Problem("An animation is 1 to 5 seconds long, with 12 or 8 drawings a second.")
    x = _item(f)
    if not os.path.isfile(path):
        raise store.Problem("That picture is no longer in the library.")
    p = _prompt(f)
    clothes = wear.parts(p["prompt"])[0] if p["source"] in ("picture", "list") else []
    improve = bool(r.get("improve") and reader())
    text = "" if improve else check(suggest(f, r["auto"] == "other") if r.get("auto") else r.get("text"))
    asked = ask(f, r) if improve else None
    if improve and seen(f):
        text, improve = written(f, r)["prompt"], False
    done = improve or text.startswith("An adult woman")  # Wan's advice: do not describe what the picture shows, such as the clothes
    more = [adds(x["rating"]), "She wears: " + ", ".join(clothes) + "." if clothes and not done else ""]
    check(" ".join(more) or "-")
    return {"kind": "anim", "adds": " ".join(y for y in more if y), "library": store.current()["id"], "old": f, "sheet": "", "theme": x["theme"], "rating": x["rating"], "title": x["name"], "stem": _job(f)["stem"] if _job(f) else os.path.splitext(os.path.basename(path))[0],
            "prompt": text, "ask": asked if improve else None, "common": "", "negative": "", "mode": "anim", "model": VIDEO["high"],
            "seconds": seconds, "rate": rate, "loop": r.get("loop") is not False, "large": bool(r.get("large"))}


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
    px = np.asarray(im).reshape(-1, 4)
    px = px[px[:, 3] > 200][:, :3].astype(int)
    back = max(BACKS, key=lambda c: np.percentile(np.abs(px - c).sum(1), 1) if len(px) else 0)
    out = Image.new("RGBA", (w, h), back)
    out.alpha_composite(im, ((w - im.width) // 2, h - im.height - round(h * .03)))
    name = j["id"] + "_anim.png"
    out.convert("RGB").save(os.path.join(folder, name))
    return name, w, h


def graph(j, folder, upscaler):
    name, w, h = page(j, folder)
    every = RATES[j["rate"]]
    n = max(5, int(round(j["seconds"] * j["rate"] * every / 4)) * 4 + 1)
    N = lambda c, **i: {"class_type": c, "inputs": i}
    text = j["prompt"] + " " + j["adds"] + " " + wan.END + " " + wan.SCORES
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
    look = bool(j.get("ask"))
    if look:
        g["44"] = N("LoadImage", image=white(j["old"], j["id"] + "_look.png", folder))
        looking(g, j["old"], ["44", 0], j["ask"], (j["adds"] + " " + wan.END + " " + wan.SCORES).strip())
        g["9"]["inputs"]["text"] = ["43", 0]
    # what each step is called, its nodes, and its share of the time: one bar for the whole process
    steps = {"Looking at the picture and loading" if look else "Loading the video model": ("1", "2", "5", "6", "7", "8", "9", "10", "11", "16", "40", "41", "42", "43", "44"), "Preparing the movement": ("12",), "Drawing the movement": ("13",), "Drawing the details": ("14",),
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
    with Image.open(path) as im:
        n, time, pics, box = getattr(im, "n_frames", 1), 0, [], None
        for i in range(n):
            im.seek(i)
            one = im.convert("RGBA")
            time += im.info.get("duration") or 83
            if size == "head":
                box = box or heads.where(one)[0]
                one = one.crop(box).resize((200, 200), Image.LANCZOS)
            else:
                one.thumbnail((size * 2, size), Image.LANCZOS)
            pics.append(one)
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
    got = {"key": key, "n": n, "fps": round(n * 1000 / time, 2), "cols": cols, "w": w, "h": h}
    store.write_json(note, got)
    return got
