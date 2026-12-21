"""Short anime stories: what is in them, the pictures and the movement of every shot, and the work step by step. film.py puts the shots together.
Each shot begins with a drawn picture. It either moves (the video model draws it on), or it is filmed: the camera glides over the picture.
Filming needs no more than drawing a character does, so a story can be made on every computer the app runs on."""
import asyncio
import ctypes
import hashlib
import json
import os
import re
import shutil
import time
import uuid

from PIL import Image

import animate
import duo
import film
import parts
import pick
import plots
import read
import store
import style
import wall
import wan
import wardrobe
import wear

FOLDER, TO = os.path.join(store.DATA, "stories"), os.path.join(store.HOME, "Stories")
MOST, LONGEST, SHORT, LONG = 12, 30, 2, 5  # shots, seconds of a story, seconds of a shot
LIVE = ("waiting", "working")
CAMERAS = {"in": "Moves closer", "out": "Moves back", "left": "Glides to the left", "right": "Glides to the right", "up": "Glides up", "down": "Glides down", "still": "Stays still"}
# the size the video model draws in, and the graphics memory (GB) it is offered from. The name is what the window says
SIZES = {"small": (704, 400, 11, "Small: quickest"), "medium": (832, 480, 11, "Medium"), "large": (1040, 592, 15, "Large: clearer faces, slower"), "full": (1280, 720, 23, "Very large: slowest")}
QUICK = (480, 272)  # a preview: small, with fewer steps, and nothing is enlarged
FACES = {"small": 480, "medium": 560, "large": 640, "full": 720}  # the side of a close-up of a face, which is drawn once more and put back
CLOSE = .5  # how much of a face is drawn anew
RAM = 30  # GB; Windows counts a little less than what is in the computer
# what somebody does -> (tags for the picture, what the video model is told, how close it looks best). {a} is who, {h} her or his, {s} she or he
ONE = {
    "Walks along": ("walking, smile", "{a} walks along with steady steps. {H} hair and clothes sway.", "full"),
    "Looks at the view": ("from behind, standing, looking afar, wind, floating hair", "{a} stands still and looks into the distance. The wind moves {h} hair and clothes.", "full"),
    "Looks around": ("standing, looking to the side, curious", "{a} slowly turns {h} head from one side to the other and blinks.", "thigh"),
    "Waves": ("waving, smile, looking at viewer", "{a} waves with one raised hand and smiles.", "thigh"),
    "Smiles": ("smile, looking at viewer", "{a} blinks, and a warm smile appears on {h} face. {H} hair moves gently.", "face"),
    "Laughs": ("laughing, closed eyes, open mouth, happy", "{a} laughs happily, {h} shoulders moving.", "upper"),
    "Is surprised": ("surprised, wide-eyed, open mouth", "{a} opens {h} eyes wide in surprise and lifts {h} eyebrows.", "face"),
    "Thinks": ("hand on own chin, thinking, looking up", "{a} rests {h} chin on {h} hand, looks up and thinks, then nods.", "upper"),
    "Is sad": ("sad, looking down, frown", "{a} lowers {h} eyes and sighs. {H} hair moves gently.", "face"),
    "Is angry": ("angry, clenched teeth, glaring", "{a} glares and clenches {h} teeth, {h} brows pulled together.", "face"),
    "Is determined": ("determined, serious, clenched hand", "{a} raises {h} chin, clenches one hand and looks ahead with determination.", "upper"),
    "Is shy": ("blush, shy, looking away", "{a} blushes, looks away and then glances back shyly.", "face"),
    "Runs": ("running, determined", "{a} runs forward with fast steps, {h} hair and clothes flying.", "full"),
    "Sits and rests": ("sitting, relaxed, light smile", "{a} sits and breathes calmly, blinks and looks around.", "full"),
    "Drinks something": ("holding cup, light smile", "{a} lifts the cup, takes a sip and smiles.", "upper"),
    "Reads a letter": ("holding letter, reading, looking down", "{a} reads the letter, {h} eyes moving along the lines, and then looks up.", "upper"),
    "Talks": ("open mouth, smile, hand up", "{a} talks, {h} mouth moving, with small movements of one hand.", "upper"),
    "Winks": ("one eye closed, smile, looking at viewer", "{a} tilts {h} head and winks with one eye.", "face"),
    "Turns around": ("looking back, from behind, smile", "{a} looks back over {h} shoulder and smiles. {H} hair swings.", "thigh"),
}
TOGETHER = {
    "High five": "{a} and {b} clap their raised hands together, lower them and laugh.", "Best friends": "{a} and {b} laugh together, one arm around the other's shoulder.",
    "Back to back": "{a} and {b} stand back to back with crossed arms and look ahead confidently.", "Rivals": "{a} and {b} glare at each other. Their hair moves in the wind.",
    "Holding hands": "{a} and {b} hold hands and look at each other with a smile.", "Hug": "{a} and {b} hug each other gently and smile with closed eyes.", "Couple": "{a} and {b} stand close together, look at each other and smile.",
    "Dancing": "{a} and {b} sway together slowly, holding hands.", "Having a drink": "{a} and {b} sit at the table and talk. One of them lifts a cup and takes a sip.",
    "Walking together": "{a} and {b} walk side by side and talk. Their hair and clothes sway.", "Taking a selfie": "{a} and {b} lean together, smile and hold still for the picture."}
TWO = {n: (t, TOGETHER.get(n, "{a} and {b} stand together, blink and smile. Their hair moves gently."), "thigh") for n, t in duo.DO}
TWO.update({"Talk to each other": ("facing another, talking, open mouth, smile, looking at another", "{a} and {b} talk to each other, their mouths moving in turn, with small gestures.", "thigh"),
            "Argue": ("facing another, arguing, angry, open mouth, pointing", "{a} and {b} argue, their mouths moving, and lean towards each other.", "thigh"),
            "Shake hands": ("handshake, facing another, light smile, looking at another", "{a} and {b} shake hands and nod to each other.", "thigh")})
DISTANCES = {"far": "Small, with a lot around", "full": "Whole body", "thigh": "Down to the thighs", "upper": "Upper body", "face": "Close-up of the face"}
ONE.update(plots.ONE)
TWO.update(plots.TWO)
READY = plots.READY
# words that would draw the lower half of somebody, which turns a close-up into a whole figure
LOW = re.compile(r"\b(pants|trousers|jeans|shorts|skirt|miniskirt|boots?|shoes?|sneakers|sandals|heels|loafers|slippers|socks?|kneehighs|thighhighs|pantyhose|stockings|leggings|barefoot|greaves|pelvic|thighs?|legs?|knees?|garters?|hips?|standing|full body)\b", re.I)
HAIR = re.compile(r"^(.+?) hair$", re.I)
FEEL = re.compile(r"smile|laugh|happy|angry|sad|surprised|blush|shy|serious|determined|closed eye|eye closed|open mouth|glar|frown|grin|tears|clenched teeth|wide-eyed|confident|sleep|yawn", re.I)
COLOURS = {"black", "brown", "blonde", "red", "orange", "pink", "purple", "blue", "green", "white", "grey", "gray", "silver", "aqua", "light", "dark", "platinum"}
ALL, LOADED = {}, []


# ---------------------------------------------------------------- what this computer can do
def ram():
    class Mem(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [(k, ctypes.c_uint64) for k in ("total", "free", "a", "b", "c", "d", "e")]
    m = Mem(size=ctypes.sizeof(Mem))
    try:
        return round(m.total / 2 ** 30) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else 0
    except (AttributeError, OSError):
        return 0


def able(gb, memory, have):
    """What a computer can do with so much graphics memory and normal memory, in GB. have: are the files of the video model here?"""
    fits = [k for k, x in SIZES.items() if gb >= x[2]]
    if not fits:
        why = "Moving drawings need an NVIDIA graphics card with 12 GB of its own memory or more. " + (f"This one has {gb} GB." if gb else "None was found.")
    elif memory < RAM:
        fits, why = [], f"Moving drawings need 32 GB of normal memory (RAM). This computer has {memory} GB."
    else:
        why = "" if have else "Moving drawings need the animation files. Get them in Advanced, under Set up models: tick Animations."
    return {"move": bool(fits) and have, "why": why, "get": bool(fits) and not have, "gb": gb, "ram": memory, "sizes": [{"id": k, "name": SIZES[k][3]} for k in fits],
            "size": "" if not fits else "small" if gb < 15 else "medium" if gb < 23 else "large"}


CARD = []


def can():
    if not CARD:
        CARD.append((parts.card()["gb"], ram()))
    return able(*CARD[0], not animate.missing())


# ---------------------------------------------------------------- the stories
def place(s, *more):
    return os.path.join(FOLDER, s["id"], *more)


def load():
    if LOADED:
        return
    LOADED.append(True)
    for d in os.listdir(FOLDER) if os.path.isdir(FOLDER) else []:
        s = store.read_json(os.path.join(FOLDER, d, "story.json"), None)
        if s and s.get("id") == d:
            s.update(making=False, stage="", part=0)  # the app was closed meanwhile; what is ready stays
            s.pop("busy", None)
            ALL.setdefault(d, s)


def find(i):
    load()
    if i not in ALL:
        raise store.Problem("This story is not here any more.")
    return ALL[i]


def keep(s):
    if s["id"] in ALL:
        store.write_json(place(s, "story.json"), {k: v for k, v in s.items() if k != "busy"})
    return s


def _line(x, n, what):
    x = " ".join(str(x or "").split())[:n]
    if store.YOUNG.search(store.booru(x)):
        raise store.Problem(f"{what} has a word for a child or teenager. These characters are adults only, so take it out.")
    return x


def who_of(who, cast):
    """Who is in a shot: the numbers of the characters."""
    return sorted({i for i in who or [] if i in (0, 1) and i < cast}) or [0]


def _shot(x, cast, old):
    who = who_of(x.get("who"), cast)
    acts, act = TWO if len(who) > 1 else ONE, str(x.get("act") or "")
    if act not in acts and act != "own":
        act = next(iter(acts))
    own = act == "own"
    try:
        seconds = min(LONG, max(SHORT, round(float(x.get("seconds") or 4) * 2) / 2))
    except (TypeError, ValueError):
        seconds = 4
    was = old.get(x.get("id") or "")
    new = was if was is not None else {"id": uuid.uuid4().hex[:8]}  # the same one: work that is under way finds it again
    new.update(act=act, tags=_line(x.get("tags"), 300, "What happens in a shot"), motion=_line(x.get("motion"), 400, "The movement of a shot"), who=who,
               distance=x.get("distance") if x.get("distance") in DISTANCES else "thigh" if own else acts[act][2], camera=x.get("camera") if x.get("camera") in CAMERAS else "in",
               seconds=seconds, caption=_line(x.get("caption"), 120, "A caption"), fade=bool(x.get("fade")), move=bool(x.get("move", True)))
    return new


def _cast(rows):
    out, items = [], {x["f"]: x for x in store.library()}
    for r in (rows or [])[:2]:
        x = items.get((r or {}).get("f"))
        if not x:
            raise store.Problem("A character of this story is not in Characters any more. Choose somebody else.")
        if any(o["name"].lower() == x["name"].lower() for o in out):
            raise store.Problem("Choose two different characters.")
        if not store.prompt_of(x["f"]).get("prompt"):
            raise store.Problem(f"The prompt of this picture of {x['name']} is not known. Choose another picture.")
        out.append({"f": x["f"], "name": x["name"]})
    if not out:
        raise store.Problem("Choose at least one character.")
    return out


def change(r, s=None):
    """The story as the window sends it, checked. What was drawn stays with its shot. Everything is checked before anything changes."""
    if s and s["making"]:
        raise store.Problem("This story is being made. Stop it first, then change it.")
    was = s or {}
    cast = was["cast"] if s and [x.get("f") for x in r.get("cast") or []] == [x["f"] for x in s["cast"]] else _cast(r.get("cast"))
    rating = r.get("rating") if r.get("rating") in store.ratings() else store.ratings()[0]
    look, rows = style.known(str(r.get("style") or "")), (r.get("shots") or [])[:MOST]
    style.check(look, rating, "")
    if not rows:
        raise store.Problem("A story needs at least one shot.")
    scene, title = _line(r.get("place"), 300, "The place"), _line(r.get("title"), 60, "The title") or "My story"
    trial = [_shot(x, len(cast), {}) for x in rows]
    long = sum(x["seconds"] for x in trial)
    if long > LONGEST:
        raise store.Problem(f"This story would be {long:g} seconds long. The most is {LONGEST}, so make shots shorter or take one out.")
    s = s or {"id": uuid.uuid4().hex[:12], "library": store.current()["id"], "made": time.time(), "making": False, "stage": "", "part": 0, "film": "", "error": ""}
    old = {x["id"]: x for x in s.get("shots") or []}
    s.update(title=title, rating=rating, style=look, place=scene or s.get("place") or wall.scene_for(cast[0]["f"].split("/")[0]), light=r.get("light") if r.get("light") in wall.LIGHTS else "", cast=cast,
             shots=[_shot(x, len(cast), old) for x in rows], heading=bool(r.get("heading", True)), captions=bool(r.get("captions", True)), size=r.get("size") if r.get("size") in SIZES else can()["size"] or "small", changed=time.time())
    ALL[s["id"]] = s
    return keep(s)


def begin(r):
    """A new story. r: template ('' for one empty shot), cast, rating, style, title, place"""
    cast = _cast(r.get("cast"))
    t = next((x for x in READY if x[1] == r.get("template")), None)
    if t and t[2] > len(cast):
        raise store.Problem("This story needs two characters.")
    names = {"{a}": cast[0]["name"].split()[0], "{b}": cast[-1]["name"].split()[0]}
    say = lambda x: re.sub(r"\{[ab]\}", lambda m: names[m[0]], x)
    shots = [{"act": a, "who": [0, 1] if w == 2 else [w], "seconds": n, "camera": c, "caption": say(text)} for a, w, n, c, text in t[5]] if t else [{"act": "Walks along"}]
    place_ = str(r.get("place") or "")  # '' the one of the story, 'theme' one that fits the character
    place_ = t[4] if t and not place_ else "" if place_ == "theme" else place_
    return change({**r, "cast": cast, "title": r.get("title") or (t[1] if t else ""), "place": place_, "shots": shots})


async def remove(E, s):
    """The story goes, with its pictures. Films that were made stay in the Stories folder."""
    s["making"] = False
    for x in s["shots"]:
        await drop(E, x)
    ALL.pop(s["id"], None)
    if os.path.dirname(os.path.abspath(place(s))) == os.path.abspath(FOLDER):
        shutil.rmtree(place(s), ignore_errors=True)


# ---------------------------------------------------------------- what everybody wears: the same in every shot
def _suit(c, rating):
    """The outfit of a character, once for the whole story: {words, picture}. The picture guides the drawing; without one the words have to do."""
    lib = store.library()
    x = next((i for i in lib if i["f"] == c["f"]), None)
    if not x:
        raise store.Problem(f"The picture of {c['name']} is not in Characters any more. Choose another one.")
    if not wear.may(x["rating"], rating):  # too bare for this story: another picture of the same character, or a new outfit
        near = [i for i in lib if i["theme"] == x["theme"] and i["name"].lower() == x["name"].lower() and wear.may(i["rating"], rating)]
        x = next((i for i in near if wear.parts(store.prompt_of(i["f"]).get("prompt") or "")[0]), None)
    if not x:
        theme = c["f"].split("/")[0]
        return {"words": wardrobe.tags(wardrobe.invent(theme, store.man(store.prompt_of(c["f"])["prompt"]), c["name"])), "f": ""}
    words, seen = wear.parts(store.prompt_of(x["f"])["prompt"])[0], {}
    try:
        p = store.sticker_path(x["f"])
    except store.Problem:
        p = ""
    if p and read.here():
        with Image.open(p) as im:
            seen = read.scores(im, .06)  # also what it is not sure of: a faint colour is better than another one in every shot
    return {"words": [t for t in wear.complete(words, seen) if not store.YOUNG.search(t)], "f": x["f"] if p else ""}


def suit(s, i):
    c = s["cast"][i]
    all_, k = s.setdefault("suits", {}), f"{c['f']}|{s['rating']}"
    if k not in all_:
        all_[k] = _suit(c, s["rating"])
    return all_[k]


# ---------------------------------------------------------------- the picture of a shot
def _sum(*x):
    return hashlib.sha1(json.dumps(x, sort_keys=True).encode()).hexdigest()[:12]


def still_of(s, x):
    """Changes when the picture of a shot would become another one."""
    return _sum(2, s["rating"], s["style"], s["place"], s["light"], [s["cast"][i]["f"] for i in who_of(x["who"], len(s["cast"]))], x["act"], x["tags"] if x["act"] == "own" else "", x["distance"])


def clip_of(s, x):
    """The same for its movement."""
    return _sum(2, x.get("still"), x["act"], x["motion"], x["seconds"], s["size"])


def try_of(x, pic):
    """And for its quick preview, which needs no more than a draft. pic: which picture it begins with"""
    return _sum(pic, x["act"], x["motion"], x["seconds"])


def order(s, x):
    """What Engine.generate() needs for the picture of a shot."""
    first, both = s["cast"][x["who"][0]], len(x["who"]) > 1
    it = next((i for i in store.library() if i["f"] == first["f"]), None)
    if not it:
        raise store.Problem(f"The picture of {first['name']} is not in Characters any more. Choose another one.")
    p, theme = store.prompt_of(first["f"]), first["f"].split("/")[0]
    him, tags = store.man(p["prompt"]), (", ".join(pick.words(x["tags"])) if x["act"] == "own" else (TWO if both else ONE)[x["act"]][0]) or "standing"
    c = pick.cut(p["prompt"], theme, it["rating"], "", it["name"])
    suits = [suit(s, i) for i in x["who"]]
    worn = suits[0]["words"]
    look, near = c["look"], x["distance"] in ("face", "upper")
    if near:
        worn, look = ([t for t in rows if not LOW.search(t)] for rows in (worn, look))
    if s["rating"] == "sfw" and any(t.lower().endswith("shirt") for t in worn) and not any("button" in t or "open" in t for t in worn):
        worn = [*worn, "buttoned shirt"]  # a close-up opens it otherwise
    text = ", ".join(["adult man, male focus" if him else "adult woman", *look, *worn, *([] if both else [tags])])
    how, no = str(p.get("negative_how") or ""), "" if both else ", ".join(wear.without(suits[0]["words"], s["rating"]))
    guide = lambda u: store.sticker_path(u["f"]) if u["f"] else ""
    return {"old": first["f"], "sheet": "", "rating": s["rating"], "prompt": text, "common": p["common"], "scene": s["place"], "light": s["light"], "shot": x["distance"], "shape": "film", "style": s["style"],
            "review": True, "crop": True, "face": "normal", "clothes": False, "negative_how": how or ("add" if no else ""), "negative_own": ", ".join(t for t in (p.get("negative_own") if how else "", no) if t), "suits": [guide(u) for u in suits], "stress": ", ".join(worn), "count": 1, "seed": "",
            "duo": {"f": s["cast"][1]["f"], "act": tags, "worn": [t for t in suits[1]["words"] if not near or not LOW.search(t)]} if both else {}, "tale": [s["id"], x["id"]]}


# ---------------------------------------------------------------- the movement of a shot
def called(f, side=""):
    """How the video model is told who is who: by their hair. -> (words, is it a man?)"""
    p = store.prompt_of(f)["prompt"]
    him, long, colour = store.man(p), "", []
    for t in pick.cut(p)["look"]:
        m = HAIR.match(pick.bare(t))
        for w in m[1].lower().split() if m else ():
            if w in ("long", "short", "medium"):
                long = long or w
            elif w in COLOURS and w not in colour:
                colour.append(w)
    text = " ".join(x for x in (long, *colour[:2]) if x)
    return ("the adult man" if him else "the adult woman") + (f" with {text} hair" if text else "") + side, him


def told(s, x):
    """The words for the video model."""
    both = len(x["who"]) > 1
    names = [called(s["cast"][i]["f"], (" on the left", " on the right")[k] if both else "") for k, i in enumerate(x["who"])]
    own, him = x["act"] == "own", names[0][1]
    line = x["motion"] or ("{a} and {b} move gently and blink." if own and both else "{a} moves gently and blinks." if own else (TWO if both else ONE)[x["act"]][1])
    if x["motion"] and "{a}" not in line:
        line = f"{' and '.join(n for n, _ in names)}. {line}"
    for k, v in (("{a}", names[0][0]), ("{b}", names[-1][0]), ("{h}", "his" if him else "her"), ("{H}", "His" if him else "Her")):
        line = line.replace(k, v)
    line = line[:1].upper() + line[1:].rstrip(".") + "."
    return f"{line} This is a 2D anime scene with clean line art and smooth, lively animation. The background stays in place. {wan.scores(line)}"


def close(s, x):
    """The words for the close-up of each face."""
    rows = [called(s["cast"][i]["f"])[0] for i in x["who"]]
    feel = "" if x["act"] == "own" else (TWO if len(rows) > 1 else ONE)[x["act"]][0]
    feel = ", ".join(t for t in feel.split(", ") if FEEL.search(t))
    return [f"A close-up of the face of {n}{', ' + feel if feel else ''}. This is a 2D anime scene with clean line art. The face is sharply drawn, with clear, detailed eyes and an even skin colour. The background stays in place." for n in rows]


def clip_job(s, x, quick=None):
    """quick: (the picture to begin with, its mark) for a preview"""
    if quick:
        return {**clip_job(s, x), "quick": True, "size": "quick", "w": QUICK[0], "h": QUICK[1], "picture": quick[0], "clip_of": quick[1], "close": []}
    w, h = SIZES[s["size"]][:2]
    return {"kind": "film", "tale": [s["id"], x["id"]], "library": s["library"], "old": "", "sheet": "", "theme": "", "rating": s["rating"], "title": s["title"], "stem": "clip", "mode": "film", "prompt": told(s, x), "common": "", "negative": "",
            "model": animate.VIDEO["high"], "seconds": x["seconds"], "size": s["size"], "w": w, "h": h, "picture": place(s, x["id"] + ".jpg"), "clip_of": clip_of(s, x), "close": close(s, x)}


def fitted(im, w, h):
    """A picture in this shape. What does not fit goes, more of it below than above: that is where the feet are, not the face."""
    k = min(im.width / w, im.height / h)
    x, y = (im.width - w * k) / 2, (im.height - h * k) * .35
    return im.resize((w, h), Image.LANCZOS, box=(x, y, x + w * k, y + h * k))


def graph(j, folder, upscaler):
    N = lambda c, **i: {"class_type": c, "inputs": i}
    w, h, name, quick = j["w"], j["h"], j["id"] + "_anim.png", bool(j.get("quick"))
    faces, side = [] if quick else j.get("close") or [], FACES.get(j["size"], 480)
    with Image.open(j["picture"]) as im:
        im = im.convert("RGB")
        fitted(im, w, h).save(os.path.join(folder, name))
        if faces:
            fitted(im, w * 2, h * 2).save(os.path.join(folder, j["id"] + "_sharp.png"), compress_level=1)
    n, V = int(-(-j["seconds"] * 16 // 4)) * 4 + 1, animate.VIDEO
    words = " ".join(x["words"].rstrip(".") + "." for x in j.get("loras") or [] if x["words"])
    all_, first = (4, 2) if quick else (animate.STEPS, animate.FIRST)
    do = dict(steps=all_, cfg=1.0, sampler_name="euler", scheduler="simple", positive=["12", 0], negative=["12", 1], noise_seed=j["seed"])
    g = {"1": N("UNETLoader", unet_name=V["high"], weight_dtype="default"), "2": N("UNETLoader", unet_name=V["low"], weight_dtype="default"),
         "5": N("ModelSamplingSD3", model=["1", 0], shift=5.0), "6": N("ModelSamplingSD3", model=["2", 0], shift=5.0),
         "7": N("CLIPLoader", clip_name=V["text"], type="wan"), "8": N("VAELoader", vae_name=V["vae"]),
         "9": N("CLIPTextEncode", clip=["7", 0], text=" ".join(x for x in (words, j["prompt"]) if x)), "10": N("CLIPTextEncode", clip=["7", 0], text=""),
         "11": N("LoadImage", image=name), "16": N("UpscaleModelLoader", model_name=upscaler),
         "12": N("WanFirstLastFrameToVideo", positive=["9", 0], negative=["10", 0], vae=["8", 0], width=w, height=h, length=n, batch_size=1, start_image=["11", 0]),
         "13": N("KSamplerAdvanced", model=["5", 0], add_noise="enable", latent_image=["12", 2], start_at_step=0, end_at_step=first, return_with_leftover_noise="enable", **do),
         "14": N("KSamplerAdvanced", model=["6", 0], add_noise="disable", latent_image=["13", 0], start_at_step=first, end_at_step=all_, return_with_leftover_noise="disable", **do),
         "15": N("VAEDecode", samples=["14", 0], vae=["8", 0]), "37": N("StudioShot", images=["15", 0], upscale_model=["16", 0], folder=j["id"], pace="drawn")}
    if quick:
        del g["16"], g["37"]["inputs"]["upscale_model"]
    steps = {x: ["Loading the video model", 0, .05] for x in ("1", "2", "5", "6", "7", "8", "9", "10", "11", "16")}
    if quick:
        steps.pop("16")
    if faces:
        g["17"] = N("LoadImage", image=j["id"] + "_sharp.png")
        steps["17"] = steps["11"]
    for k, line in enumerate(faces, 1):  # a face that is small in the picture gets lost in the movement: it is drawn once more from close by
        a = lambda x: f"{k}{x}0"
        g[a(1)] = N("StudioHeads", images=["15", 0], picture=["17", 0], side=side, who=k, of=len(faces), large=.62)
        g[a(2)] = N("CLIPTextEncode", clip=["7", 0], text=line)
        g[a(3)] = N("WanFirstLastFrameToVideo", positive=[a(2), 0], negative=["10", 0], vae=["8", 0], width=side, height=side, length=n, batch_size=1, start_image=[a(1), 1])
        g[a(4)] = N("VAEEncode", pixels=[a(1), 0], vae=["8", 0])
        g[a(5)] = N("KSampler", model=["6", 0], seed=j["seed"] + 50 * k, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", positive=[a(3), 0], negative=[a(3), 1], latent_image=[a(4), 0], denoise=CLOSE)
        g[a(6)] = N("VAEDecode", samples=[a(5), 0], vae=["8", 0])
        g["37"]["inputs"].update({f"way{k}": [a(1), 2], f"faces{k}": [a(6), 0]})
        steps[a(2)] = steps["9"]
        steps[a(1)] = ["Looking for the faces", .61, .02]  # both are looked for before the first one is drawn
        share = .23 / len(faces)
        steps.update({a(x): ["Drawing the face up close" if len(faces) == 1 else f"Drawing the faces up close, {k} of 2", round(.63 + share * (k - 1) + share * p, 3), round(share * q, 3)] for x, p, q in ((3, 0, .1), (4, .1, .1), (5, .2, .7), (6, .9, .1))})
    rows = (("12", "Preparing the movement", .05, .05), ("13", "Drawing the movement", .1, .3), ("14", "Drawing the details", .4, .4), ("15", "Making the pictures", .8, .05))
    steps.update({x: [name_, round(.05 + (p - .05) * (.52 / .8 if faces else 1), 3), round(q * (.52 / .8 if faces else 1), 3)] for x, name_, p, q in rows})
    steps["37"] = ["Saving", .85, .15] if quick else ["Enlarging", .86, .14]
    return g, steps


# ---------------------------------------------------------------- the work, step by step
def moves(x, able_):
    """Is this shot drawn by the video model?"""
    return x["move"] and able_


def drawn(E, x):
    """The picture of a shot that is still a draft or a finished job: its job, or None."""
    j = E.jobs.get(x.get("job") or "")
    return j if j and (j["status"] in ("review", "done") or j.get("draft") and j["phase"] == "finish") else None


def _take(s, x, src):
    os.makedirs(place(s), exist_ok=True)
    with Image.open(src) as im:
        im.convert("RGB").save(place(s, x["id"] + ".jpg"), quality=95, subsampling=0)


def _take_clip(s, x, src, quick=False):
    to = place(s, x["id"] + ("_quick" if quick else ""))
    shutil.rmtree(to, ignore_errors=True)
    shutil.copytree(src, to)


def moved(old, new, name=None):
    """A picture of the library got another file name, or its character another name."""
    load()
    for s in ALL.values():
        rows = [c for c in s["cast"] if c["f"] == old]
        if rows and s["library"] == store.current()["id"]:
            fresh = [x for x in s["shots"] if not stale(s, x)]
            moving = [x for x in s["shots"] if x.get("clip") and x.get("clip_of") == clip_of(s, x)]
            for c in rows:
                c.update(f=new, name=name or c["name"])
            for x in fresh:
                x["still_of"] = still_of(s, x)
            for x in moving:
                x["clip_of"] = clip_of(s, x)
            keep(s)


async def drop(E, x, what=("job", "clip_job")):
    for k in what:
        j = E.jobs.get(x.get(k) or "")
        if j:
            await E.cancel(j)
            E.forget(j)
        x[k] = ""


def stale(s, x):
    return x.get("still_of") != still_of(s, x)


async def draw(E, s, ids=None):
    """Orders pictures: the ones that are asked for, or all that are missing or out of date."""
    for x in list(s["shots"]):
        if x["id"] not in ids if ids is not None else (x.get("ready") or x.get("job")) and not stale(s, x):
            continue
        want, mark = await asyncio.get_running_loop().run_in_executor(None, order, s, x), still_of(s, x)
        await drop(E, x)
        made = await E.generate(want)
        if x not in s["shots"] or s["id"] not in ALL or not made:  # taken out meanwhile, or everything was stopped
            for i in made:
                await drop(E, {"job": i}, ("job",))
            continue
        x.update(job=made[0], still_of=mark, ready=False, error="")
        keep(s)


async def make(E, s, quick=False):
    """The whole film: what is missing is drawn, then it moves, then it is put together. quick: a small preview of it, from drafts"""
    E.need_ready()
    if s["making"]:
        raise store.Problem("This story is being made already.")
    s.update(making=True, quick=quick, stopped=False, error="", stage="Starting", part=0, whole=0, joined=0)
    try:
        s["whole"] = work(s, E)
        await draw(E, s)
    except BaseException:
        s.update(making=False, stage="")
        raise
    keep(s)


async def move(E, s, x):
    """The movement of one shot again."""
    if not x.get("ready") or stale(s, x):
        raise store.Problem("Draw and finish the picture of this shot first.")
    if not can()["move"]:
        raise store.Problem(can()["why"])
    await drop(E, x, ("clip_job",))
    x.pop("seed", None)
    x.update({"clip": "", "try": ""}, error="")
    x["clip_job"] = (await E.shoot(s, x))["id"]
    keep(s)


async def stop(E, s):
    s.update(making=False, stage="", part=0, stopped=True)
    for x in s["shots"]:
        for k in ("job", "clip_job"):
            j = E.jobs.get(x.get(k) or "")
            if j and j["status"] in LIVE:
                await E.cancel(j)
                if j["status"] == "failed":  # nothing to look at. A draft that was being finished is a draft again
                    E.forget(j)
                    x[k] = ""
    keep(s)


async def advance(E, off):
    """Called again and again: takes what is ready and orders the next step. off: does slow work beside the app"""
    for s in list(ALL.values()):
        changed = False
        for x in list(s["shots"]):
            for k, what in (("job", "picture"), ("clip_job", "movement")):
                j = E.jobs.get(x.get(k) or "")
                if j and j["status"] == "failed":
                    x["error"] = j["error"] or "It did not work."
                    if s["making"]:
                        s.update(making=False, stage="", error=f"The {what} of shot {s['shots'].index(x) + 1} did not work: {x['error']}")
                elif j and j["status"] == "done":
                    if k == "job":
                        await off(None, _take, s, x, E.draft(j))
                        x.update(still=uuid.uuid4().hex[:6], ready=True, clip="", error="")
                        if x.get("try_of") == try_of(x, j["id"]):  # its preview was made from the draft of this very picture
                            x["try_of"] = try_of(x, x["still"])
                    else:
                        await off(None, _take_clip, s, x, os.path.dirname(E.draft(j)), bool(j.get("quick")))
                        k_ = "try" if j.get("quick") else "clip"
                        x.update({k_: uuid.uuid4().hex[:6], k_ + "_of": j["clip_of"], "error": ""})
                elif j or not x.get(k):
                    continue
                if j:
                    E.forget(j)
                if x.get(k) == (j or {"id": x.get(k)})["id"]:
                    x[k] = ""
                changed = True
        if changed:
            keep(s)
        if s["making"]:
            try:
                s["part"] = far(s, E)
                await _next(E, s, off)
            except store.Problem as e:
                s.update(making=False, stage="", error=str(e))
                keep(s)


def shown(E, x):
    """Which picture a shot has now: the mark of its draft or of the finished one, or ''."""
    d = drawn(E, x)
    return d["id"] if d and d["status"] == "review" else x.get("still") if x.get("ready") else ""


def moving(s, x, E, quick):
    """Is the movement of this shot here and up to date?"""
    return bool(x.get("clip") and x.get("clip_of") == clip_of(s, x) and x.get("ready") or quick and x.get("try") and x.get("try_of") == try_of(x, shown(E, x)))


def work(s, E):
    """About how many seconds of work the film (or its preview) still needs on this computer, by what is ready and not by the clock."""
    quick, able_, t = s.get("quick"), can()["move"], 0
    for x in s["shots"]:
        old, j, m = stale(s, x), E.jobs.get(x.get("job") or ""), E.jobs.get(x.get("clip_job") or "")
        live = lambda j, k: 1 - E.whole(j) if j and j["status"] == "working" and j["phase"] == k else 1
        if old or not x.get("ready"):
            draft = j if j and not old else None
            if not draft or draft["phase"] == "draft" and draft["status"] in LIVE:
                t += E.usual("draft") * live(draft, "draft")
            if not quick:
                t += E.usual("finish") * live(draft, "finish")
        if moves(x, able_) and (old or not moving(s, x, E, quick)):
            t += E.usual("film quick" if quick else "film " + s["size"]) * x["seconds"] * live(m, "film")
    return t + sum(x["seconds"] for x in s["shots"]) * (.4 if quick else 1.4) * (1 - s.get("joined", 0))


def far(s, E):
    """How much of the film is made, 0..1. It never goes back, also when something takes longer or is drawn again."""
    s["whole"] = max(s.get("whole") or 0, work(s, E), .1)
    return round(min(.99, max(s.get("part") or 0, 1 - work(s, E) / s["whole"])), 3)


async def _next(E, s, off):
    shots, able_, quick = s["shots"], can()["move"], bool(s.get("quick"))
    ready = sum(bool(shown(E, x) if quick else x.get("ready")) and not stale(s, x) for x in shots)
    if ready < len(shots):
        s.update(stage=f"Drawing the pictures: {ready} of {len(shots)} ready")
        going = False
        for x in shots:
            j = E.jobs.get(x.get("job") or "")
            if not quick and j and j["status"] == "review" and not j.get("sending"):
                await E.finish(j)
            going = going or bool(j) and (j["status"] != "review" or not quick)
        if not going:
            await draw(E, s)
        return
    going = [x for x in shots if moves(x, able_)]
    todo = [x for x in going if not moving(s, x, E, quick)]
    if todo:
        s.update(stage=f"Making them move: {len(going) - len(todo)} of {len(going)} ready")
        for x in todo:
            if s["making"] and not x.get("clip_job"):
                x["clip_job"] = (await E.shoot(s, x, (picture(s, x["id"], E), try_of(x, shown(E, x))) if quick else None))["id"]
                keep(s)
        return
    s.update(busy=True, stage="Putting the preview together" if quick else "Putting the film together")
    part = place(s, "film.part")
    os.makedirs(place(s), exist_ok=True)

    def say(p):
        s["joined"] = p
        s["part"] = far(s, E)
    try:
        await off(None, lambda: film.make(plan(s, able_, E, quick), part, say, lambda: not s["making"], film.SMALL if quick else film.OUT))
        to = place(s, "preview.mp4") if quick else free_name(s["title"])
        await off(None, os.replace if quick else shutil.move, part, to)
        s.update({"preview" if quick else "film": to, "error": "", "newest": "preview" if quick else "film"})
    except InterruptedError:
        pass
    except (OSError, ValueError, IndexError) as e:
        s["error"] = "The preview is still open in your video player. Close it there, then try again." if quick and isinstance(e, PermissionError) else f"The film could not be put together: {e}"
    finally:
        s.pop("busy", None)
        s.update(making=False, stage="", part=0, joined=0)
        if os.path.exists(part):
            os.remove(part)
        keep(s)


def plan(s, able_, E=None, quick=False):
    """What film.make() needs."""
    def drawings(x):
        best = x.get("clip") and x.get("clip_of") == clip_of(s, x)
        return "" if not moves(x, able_) else place(s, x["id"]) if best else place(s, x["id"] + "_quick") if quick and x.get("try") else ""
    return {"title": s["title"] if s["heading"] else "", "shots": [{"seconds": x["seconds"], "camera": x["camera"], "caption": x["caption"] if s["captions"] else "", "fade": x["fade"],
                                                                 "folder": drawings(x), "picture": quick and picture(s, x["id"], E) or place(s, x["id"] + ".jpg")} for x in s["shots"]]}


def free_name(title):
    os.makedirs(TO, exist_ok=True)
    name, n = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", title).strip(" .") or "My story", 1
    p = os.path.join(TO, name + ".mp4")
    while os.path.exists(p):
        n += 1
        p = os.path.join(TO, f"{name} ({n}).mp4")
    return p


# ---------------------------------------------------------------- for the window
def show(s, E):
    rows, left, c = [], 0, can()
    for x in s["shots"]:
        d, busy = drawn(E, x), next((j for j in (E.jobs.get(x.get(k) or "") for k in ("clip_job", "job")) if j and j["status"] in LIVE), None)
        left += E.left(busy) if busy else 0
        now = x.get("clip") and x.get("clip_of") == clip_of(s, x)
        if not busy and (not x.get("ready") or stale(s, x)):
            left += E.usual("finish") + (0 if d and not stale(s, x) else E.usual("draft"))
        if not x.get("clip_job") and moves(x, c["move"]) and not now:
            left += E.usual("film " + s["size"]) * x["seconds"]
        rows.append({**{k: x[k] for k in ("id", "act", "tags", "motion", "who", "distance", "camera", "seconds", "caption", "fade", "move")}, "error": x.get("error") or "",
                     "pic": d["id"] + str(d.get("rev") or "") if d else x.get("still") or "", "state": busy["status"] if busy else "draft" if d else "ready" if x.get("ready") else "",
                     "job": busy["id"] if busy else "", "frame": E.frames.get(busy["id"], (0,))[0] if busy else 0, "stage": (busy.get("stage") or "") if busy else "", "part": E.whole(busy) if busy else 0, "moved": bool(now),
                     "stale": bool(d or x.get("still")) and stale(s, x)})
    path, small, busy_ = s.get("film") or "", s.get("preview") or "", s["making"]
    if busy_ and s.get("quick"):
        left = work(s, E)
    elif left:
        left += sum(x["seconds"] for x in s["shots"]) * 1.4
    return {"quick": bool(busy_ and s.get("quick")), "preview": small if small and os.path.isfile(small) else "", "newest": s.get("newest") or "film", "stopped": bool(s.get("stopped")), **{k: s.get(k) for k in ("id", "title", "rating", "style", "place", "light", "cast", "heading", "captions", "size", "making", "stage", "part", "error", "made")},
            "shots": rows, "left": round(left), "film": path if path and os.path.isfile(path) else "", "seconds": sum(x["seconds"] for x in s["shots"])}


def few(s):
    """For the list of stories."""
    first = next((x for x in s["shots"] if x.get("still")), None)
    return {"id": s["id"], "title": s["title"], "people": " and ".join(x["name"] for x in s["cast"]), "shots": len(s["shots"]), "seconds": sum(x["seconds"] for x in s["shots"]), "making": s["making"], "film": bool(s.get("film") and os.path.isfile(s["film"])),
            "shot": first["id"] if first else "", "pic": first["still"] if first else "", "made": s["made"]}


def here():
    load()
    return sorted((s for s in ALL.values() if s["library"] == store.current()["id"]), key=lambda s: -s["made"])


def lists():
    row = lambda d: [{"id": k, "name": v} for k, v in d.items()]
    acts = lambda d: [{"name": k, "distance": v[2], "tags": v[0]} for k, v in d.items()]
    return {"can": can(), "one": acts(ONE), "two": acts(TWO), "distances": row(DISTANCES), "cameras": row(CAMERAS), "kinds": list(plots.KINDS), "ready": [{"kind": k, "name": n, "people": p, "about": a, "place": w, "shots": len(x), "seconds": sum(y[2] for y in x)} for k, n, p, a, w, x in READY],
            "most": MOST, "longest": LONGEST}


def picture(s, shot, E):
    """The file to show for a shot, or None."""
    x = next((x for x in s["shots"] if x["id"] == shot), None)
    if not x:
        return None
    j = drawn(E, x)
    p = E.draft(j) if j and j["status"] in ("review", "done") else os.path.join(os.path.dirname(E.draft(j)), j["draft"]) if j else place(s, shot + ".jpg")
    return p if os.path.isfile(p) else None
