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
import style
import wan
import wear

VIDEO = {"high": "Wan2_2-I2V_AniSoraV3_2_HIGH_14B_fp8_e4m3fn_scaled_KJ.safetensors", "low": "Wan2_2-I2V_AniSoraV3_2_LOW_14B_fp8_e4m3fn_scaled_KJ.safetensors",  # AniSora V3.2: Wan 2.2, trained on anime
         "text": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "vae": "wan_2.1_vae.safetensors"}
WHERE = {"high": "diffusion_models", "low": "diffusion_models", "text": "text_encoders", "vae": "vae"}
PACES = ("drawn", "few")  # the timing of hand-drawn anime, see timing.py
RATES = {12: 1, 8: 2, 16: 1}  # 16: the model's own, for PACES. drawings a second, as in anime: on twos and on threes -> every how many frames of the model one is kept
QUALITIES = {  # the shapes of the page, and how the close-up of the face is drawn: its side in pixels (0: none) and its steps
    "quick": (((512, 832), (576, 736), (640, 640), (736, 576), (832, 512)), 0, 0),
    "high": (((640, 1040), (720, 928), (800, 800), (928, 720), (1040, 640)), 720, 4),
    "best": (((720, 1168), (800, 1040), (912, 912), (1040, 800), (1168, 720)), 880, 5)}
CLOSE = .45  # how much of the close-up is drawn anew: the movement stays, the eyes and the mouth become clear
PARTS = 4  # movements in one animation
FOLLOW = 4  # a better version of an animation that is there begins at this step: the movement stays, all the drawing is done again
BACKS = ((0, 200, 70), (30, 80, 255), (255, 0, 200))
STEPS, FIRST = 8, 3  # as its makers run it; the first model draws while more than 90% is noise
LAST = ("Getting it ready to play", .95, .05)  # joining, saving and the copies the window plays
COPIES = (800, 200, "head")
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
FLIRTY = """# flirty and playful. || stands between movements that follow one another; each begins and ends as in the picture
Over the shoulder wink | She turns her head away, then looks back over her shoulder, winks slowly and smiles.
Catch the kiss | She kisses her fingertips, blows the kiss towards the viewer with a sweep of her hand, and follows it with her eyes, smiling.
Finger to the lips | She raises one finger to her lips as if to share a secret, winks, and breaks into a playful smile.
Come closer | She tilts her head, beckons slowly with one finger and raises an eyebrow with a confident half smile.
Play with her hair | She winds a strand of hair around her finger, looks to the side, then back at the viewer with a soft smile.
Slow look | She lowers her eyes, then slowly raises them to the viewer, and one corner of her mouth lifts into a smile.
Giggle | She covers her mouth with her fingertips, giggles with her shoulders shaking, and peeks at the viewer.
Pout and smile | She puffs out her cheeks in a playful pout, holds it for a moment, then bursts into a bright laugh.
Cheeky tongue | She closes one eye, sticks out the tip of her tongue and tilts her head with a cheeky grin.
Finger heart | She crosses her thumb and finger to a small heart, holds it towards the viewer and winks.
Heart with both hands | She shapes a heart with both hands in front of her chest, tilts her head and beams.
Hip sway | She puts a hand on her hip and sways her hips slowly from side to side to the music, smiling at the viewer.
Confident hair toss | She slides one hand through her hair, tosses it back with a turn of her head and lifts her chin with a proud smile.
Peekaboo | She hides her face behind both hands, peeks out between her fingers and laughs.
Flustered | Her cheeks turn red, she looks away and fans herself with one hand, then glances back with a shy smile.
Curtsy and wink | She bows with a graceful sweep of one arm, rises again and winks.
Little teasing act | She tilts her head, looks the viewer up and down and smirks. || She beckons with one finger, then shakes the finger playfully as if to say no. || She laughs, winks and blows a kiss.
Shy, then bold | She glances away shyly and tucks a strand of hair behind her ear. || She slowly raises her eyes to the viewer and smiles warmly. || She winks and blows a kiss with a sweep of her hand.
Hello, you | She notices the viewer, her eyes open wide and she smiles brightly. || She waves with one hand, leaning a little towards the viewer. || She forms a heart with both hands and winks.
Dance for fun | She sways her hips and shoulders to the beat, her arms moving softly. || She snaps her fingers on one side and then the other, nodding to the beat. || She raises both arms over her head, sways and laughs.
Photo shoot | She puts a hand on her hip and lifts her chin with a confident smile. || She runs a hand through her hair and looks to the side. || She winks at the viewer and makes a peace sign beside her face.
"""


def _list():
    return os.path.join(store.settings()["prompts"], "animations.txt")


def _read():
    """-> (animations to choose from, {rating: what it adds})"""
    p = _list()
    if not os.path.isfile(p):
        with open(p, "w", encoding="utf8") as f:
            f.write("\n".join((READY, MORE, FLIRTY)))
    with store.lock:
        with open(p, "rb") as f:
            whole = f.read()
        for more in (MORE, FLIRTY):  # a list from before: the new ones go under it, once. What the person wrote stays as it is
            if more.splitlines()[0].encode() in whole:
                continue
            have = {x.partition("|")[0].split("[")[0].strip().lower() for x in whole.decode("utf-8-sig", "replace").splitlines()}
            new = [x for x in more.splitlines() if x.startswith("#") or x.partition("|")[0].strip().lower() not in have]
            add = (b"" if whole.endswith(b"\n") else b"\n") + ("\n" + "\n".join(new) + "\n").encode()
            with open(p, "ab") as f:
                f.write(add)
            whole += add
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
                out.setdefault(m[1] if m else name, {"prompt": "\n".join(x.strip() for x in text.split("||") if x.strip()), "ratings": only})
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


def parts(text):
    """Every line is a movement of its own. They follow each other, and each begins and ends as in the picture."""
    out = [check(x) for x in str(text or "").replace("||", "\n").splitlines() if x.strip()]
    if len(out) > PARTS:
        raise store.Problem(f"An animation has at most {PARTS} movements, so at most {PARTS} lines.")
    return out or [check("")]


def check(text):
    text = " ".join(str(text or "").split())[:1500]
    if not text:
        raise store.Problem("Write what should happen in the animation first.")
    if store.YOUNG.search(store.booru(text)):
        raise store.Problem("The text has a word for a child or teenager. These characters are adults only, so take it out.")
    return text


def add_preset(name, text, only=()):
    """only: the ratings it is offered for; none = all"""
    name, text = " ".join(re.sub(r"[|#\[\]]", " ", str(name or "")).split())[:60], " || ".join(x.replace("|", " ") for x in parts(text))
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
    return {**out, "idea": check(r.get("text"))}  # one line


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
    return {"source": "picture", "prompt": j["prompt"], "style": j.get("style")} if j else store.prompt_of(f)


def _item(f):
    j = _job(f)
    if j:
        return {"f": f, "theme": j["theme"], "name": j["title"], "rating": j["rating"]}
    x = next((x for x in store.library() if x["f"] == f), None)
    if not x:
        raise store.Problem("That picture is no longer in Characters.")
    return x


def suggest(f, r):
    """The prompt for one picture. r: auto = "own" or "other" for a movement that suits it, or text = the words of the person; seconds, loop."""
    if not r.get("auto"):
        lines = parts(r.get("text"))
        if len(lines) > 1:
            return "\n".join(suggest(f, {**r, "text": x, "loop": True}) for x in lines)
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
        raise store.Problem("That picture is no longer in Characters.")
    p = _prompt(f)
    style.check(p.get("style"), x["rating"], p["prompt"])
    clothes = _worn(p) if p["source"] in ("picture", "list") else []
    text = suggest(f, r) if r.get("auto") or r.get("improve") else "\n".join(parts(r.get("text")))
    done = text.startswith(("An adult woman", "An adult man"))  # says what she wears already
    more = [adds(x["rating"]), "She wears: " + ", ".join(clothes) + "." if clothes and not done else ""]
    if store.man(p["prompt"]):
        text, more = "\n".join(_his(y) if re.search(r"\bman\b", _his(y), re.I) else "An adult man. " + _his(y) for y in text.split("\n")), [_his(y) for y in more]
    check(" ".join(more) or "-")
    return {"kind": "anim", "adds": " ".join(y for y in more if y), "library": store.current()["id"], "old": f, "sheet": "", "theme": x["theme"], "rating": x["rating"], "title": x["name"], "stem": _job(f)["stem"] if _job(f) else os.path.splitext(os.path.basename(path))[0],
            "prompt": text, "common": "", "negative": "", "mode": "anim", "model": VIDEO["high"],
            "seconds": seconds, "rate": rate, "pace": pace, "loop": r.get("loop") is True, "quality": r["quality"] if r.get("quality") in QUALITIES else "high"}


def _quality(j):
    return QUALITIES[j.get("quality") or ("high" if j.get("large") else "quick")]


def page(j, folder):
    """The picture on a flat colour that the character does not have, with some room to move."""
    with Image.open(picture(j["old"])) as im:
        im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    im = im.crop(box) if box else im
    fit = lambda s: min(s[0] * .82 / im.width, s[1] * .9 / im.height)
    pages = _quality(j)[0]
    w, h = pages[j["follow"]["page"]] if j.get("follow") else max(pages, key=fit)  # the same shape as the version it follows
    k = fit((w, h))
    j["lay"] = {"page": pages.index((w, h)), "k": k, "x": (w - max(1, round(im.width * k))) // 2, "y": h - max(1, round(im.height * k)) - round(h * .03)}
    px = np.asarray(im).reshape(-1, 4)
    px = px[px[:, 3] > 200][:, :3].astype(int)
    back = max(BACKS, key=lambda c: np.percentile(np.abs(px - c).sum(1), 1) if len(px) else 0)  # a colour the character does not have
    def lay(n):  # n times as large: the close-up of the face begins with the sharp picture
        small = im.resize((max(1, round(im.width * k)) * n, max(1, round(im.height * k)) * n), Image.LANCZOS)
        out = Image.new("RGBA", (w * n, h * n), back)
        out.alpha_composite(small, ((w * n - small.width) // 2, h * n - small.height - round(h * .03) * n))
        name = j["id"] + ("_anim.png" if n == 1 else "_sharp.png")
        out.convert("RGB").save(os.path.join(folder, name))
        return name
    return lay(1), lay(3) if _quality(j)[1] else "", w, h


def graph(j, folder, upscaler):
    name, sharp, w, h = page(j, folder)
    side, close = _quality(j)[1:]
    extra = " ".join([*(x["words"].rstrip(".") + "." for x in j.get("loras") or [] if x["words"]), j["adds"]])  # the words LoRAs need
    every = RATES[j["rate"]]
    n = max(5, int(round(j["seconds"] * j["rate"] * every / 4)) * 4 + 1)
    N = lambda c, **i: {"class_type": c, "inputs": i}
    g = {"1": N("UNETLoader", unet_name=VIDEO["high"], weight_dtype="default"), "2": N("UNETLoader", unet_name=VIDEO["low"], weight_dtype="default"),
         "5": N("ModelSamplingSD3", model=["1", 0], shift=5.0), "6": N("ModelSamplingSD3", model=["2", 0], shift=5.0),
         "7": N("CLIPLoader", clip_name=VIDEO["text"], type="wan"), "8": N("VAELoader", vae_name=VIDEO["vae"]),
         "10": N("CLIPTextEncode", clip=["7", 0], text=""), "11": N("LoadImage", image=name), "16": N("UpscaleModelLoader", model_name=upscaler)}
    if side:
        g["17"] = N("LoadImage", image=sharp)
    lines = j["prompt"].split("\n")
    redo = j.get("redo")  # only one of the movements is made again
    names = [f"part_{k}" for k in range(1, len(lines) + 1)]
    if redo:
        lines, names = [redo["line"]], [redo["name"]]
    else:
        j["film"], j["seeds"] = names, [j["seed"] + k for k in range(len(lines))]
    seeds, old = [redo["seed"]] if redo else j["seeds"], None if redo else j.get("follow")
    if old:  # the first model draws the movement, and that is there already
        del g["1"], g["5"]
    loading, work = [*g], []  # (label, nodes, how long it takes compared with the others)
    for k, line in enumerate(lines, 1):
        text = line + " " + extra + " " + wan.END + " " + wan.scores(line)
        if not re.search(r"\badult\b", line, re.I):
            text = "An adult woman. " + text
        back = j["loop"] or k < len(lines) or bool(redo) and redo["part"] < len(j["film"])  # it ends as it began: the next movement follows without a jump, and nothing gets worse from one to the next
        at = lambda x: str(k * 1000 + x)
        start = lambda x: {"start_image": x, **({"end_image": x} if back else {})}
        sample = dict(steps=STEPS, cfg=1.0, sampler_name="euler", scheduler="simple", positive=[at(12), 0], negative=[at(12), 1], noise_seed=seeds[k - 1])
        g[at(9)] = N("CLIPTextEncode", clip=["7", 0], text=text)
        g[at(12)] = N("WanFirstLastFrameToVideo", positive=[at(9), 0], negative=["10", 0], vae=["8", 0], width=w, height=h, length=n, batch_size=1, **start(["11", 0] if k == 1 else [str(k * 1000 - 1000 + 37), 0]))
        if old:
            s = j["lay"]["k"] / old["k"]
            g[at(10)] = N("StudioFollow", folder=j["id"], name=f"follow_{k}", width=w, height=h, length=n, scale=s, x=j["lay"]["x"] - old["x"] * s, y=j["lay"]["y"] - old["y"] * s)
            g[at(13)] = N("VAEEncode", pixels=[at(10), 0], vae=["8", 0])
        else:
            g[at(13)] = N("KSamplerAdvanced", model=["5", 0], add_noise="enable", latent_image=[at(12), 2], start_at_step=0, end_at_step=FIRST, return_with_leftover_noise="enable", **sample)
        first = FOLLOW if old else FIRST
        g[at(14)] = N("KSamplerAdvanced", model=["6", 0], add_noise="enable" if old else "disable", latent_image=[at(13), 0], start_at_step=first, end_at_step=STEPS, return_with_leftover_noise="disable", **sample)
        g[at(15)] = N("VAEDecode", samples=[at(14), 0], vae=["8", 0])
        film = dict(begin=["11", 0], images=[at(15), 0], upscale_model=["16", 0], folder=j["id"], name=names[k - 1], raw=j.get("quality") != "best", skip_last=back, every=every, pace=j.get("pace") or "")
        of = f" ({k} of {len(lines)})" if len(lines) > 1 else ""
        work += [("Preparing the movement" + of, [at(12)], .4), ("Reading the movement" + of, [at(10), at(13)], .6) if old else ("Drawing the movement" + of, [at(13)], FIRST), ("Drawing the details" + of, [at(14)], STEPS - first), ("Making the pictures" + of, [at(15)], .6)]
        if side:
            g[at(20)] = N("StudioFaces", images=[at(15), 0], picture=["17", 0], side=side)
            near = text.replace(wan.END, wan.NEAR)
            g[at(21)] = N("CLIPTextEncode", clip=["7", 0], text=near)
            g[at(24)] = N("WanFirstLastFrameToVideo", positive=[at(21), 0], negative=["10", 0], vae=["8", 0], width=side, height=side, length=n, batch_size=1, **start([at(20), 1]))
            g[at(25)] = N("VAEEncode", pixels=[at(20), 0], vae=["8", 0])
            g[at(26)] = N("KSampler", model=["6", 0], seed=seeds[k - 1] + 50, steps=close, cfg=1.0, sampler_name="euler", scheduler="simple", positive=[at(24), 0], negative=[at(24), 1], latent_image=[at(25), 0], denoise=CLOSE)
            g[at(27)] = N("VAEDecode", samples=[at(26), 0], vae=["8", 0])
            film.update(box=[at(20), 2], faces=[at(27), 0])
            work.append(("Drawing the face up close" + of, [at(x) for x in (20, 24, 25, 26, 27)], close))
        g[at(37)] = N("StudioFilm", **film)
        work.append(("Enlarging and cutting out" + of, [at(37)], 2))
    # what each step is called, its nodes, and its share of the time: one bar for the whole process
    share0, steps, done = .07, {}, 0
    for x in [*loading, *(n for n, x in g.items() if x["class_type"] == "CLIPTextEncode")]:  # the texts are all read early on
        steps[x] = ["Loading the video model", 0, share0]
    whole = sum(t for _, _, t in work)
    for label, ids, t in work:
        share = t / whole * (LAST[1] - share0)
        steps.update({x: [label, round(share0 + done, 3), round(share, 3)] for x in ids})
        done += share
    return g, steps


# ---------------------------------------------------------------- beside the picture in the library
def beside(path):
    return os.path.splitext(path)[0] + ".webp"


def keep(j, made):
    """The finished animation goes beside its picture. One that was there goes to the removed pictures."""
    path = store.sticker_path(j["old"])
    if not os.path.isfile(path):
        raise store.Problem("The picture of this animation is no longer in Characters.")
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
    stay = []
    with Image.open(path) as im:
        n, time, pics, box = getattr(im, "n_frames", 1), 0, [], None
        for i in range(n):
            im.seek(i)
            one = im.convert("RGBA")
            stay.append(im.info.get("duration") or 83)
            time += stay[-1]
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
    if max(stay) > min(stay) * 1.3:  # some drawings stay longer: which one to show on every beat
        got.update(fps=16, order=[i for i, t in enumerate(stay) for _ in range(max(1, round(t * .016)))])
    store.write_json(note, got)
    return got
