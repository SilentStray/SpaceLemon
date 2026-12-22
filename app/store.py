"""Settings, the sticker library and the prompt lists."""
import json
import os
import random
import re
import shutil
import threading
import uuid
import time
import zlib
from functools import lru_cache

from PIL import Image
from PIL.PngImagePlugin import PngInfo

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("STUDIO_DATA") or os.path.join(HOME, "data")  # another folder only for trying things out
EXPORTS = os.path.join(DATA if os.environ.get("STUDIO_DATA") else HOME, "Cricut sheets")
ENGINE = os.path.join(HOME, "engine", "ComfyUI")
RATINGS = ("sfw", "nsfw", "nsfw+", "nsfw++")
SHOWN = dict(zip(RATINGS, ("PG", "PG13", "R", "18+")))  # what people read. Folders, files and lists keep the short names
DEFAULT_MODEL = "waiIllustriousSDXL_v160.safetensors"
# the one negative prompt of everything that is drawn. Another text can be written in Advanced
NEGATIVE = ("ai-generated, worst quality, worst aesthetic, bad quality, normal quality, average quality, oldest, old, early, very displeasing, displeasing, adversarial noise, what, off-topic, text, artist name, signature, username, logo, "
            "watermark, copyright name, copyright symbol, low quality, lowres, jpeg artifacts, compression artifacts, blurry, artistic error, bad anatomy, bad hands, bad feet, disfigured, deformed, extra digits, fewer digits, missing fingers, "
            "censored, unfinished, bad proportions, bad perspective, monochrome, sketch, concept art, unclear, 2koma, 4koma, letterboxed, speech bubble, cropped, [doesnotexist], wet, sweat, futa, long legs, out of proportion, bad proportions, "
            "child like, loli")
AGE_NEGATIVE = "(child, loli, shota, teen, aged down, childlike:1.4)"
YOUNG = re.compile(r"\b(child|children|childlike|kid|kids|loli|lolicon|shota|teen|teenage|teenager|toddler|baby|"
                   r"schoolgirl|school uniform|aged[ -]down|underage|young girl|little girl|preteen|tween|toddlercon|lolidom|shotacon|"
                   r"babies|toddlers|teens|schoolboys?|young boys?|little boys?|kindergarten\w*|elementary school\w*|middle school\w*)\b", re.I)
lock = threading.RLock()
TEMPLATE = "{name}, black hair, long hair, green eyes, smile, red jacket, white shirt, belt, long trousers, boots, hand on own hip, standing, looking at viewer"


# the parts in [ ] are there to be replaced; a part that is left as it is does not go into the theme
# the look of a new character nobody described: {a|b} picks one at random for each of them
LOOK = ("adult woman, mature female, {black|blonde|brown|red|white|grey|blue|pink|purple|green|orange} hair, {long hair|medium hair|short hair}, "
        "{ponytail|twintails|twin braids|side braid|bob cut|wavy hair|straight hair|hair bun|messy hair|hime cut}, {blunt bangs|swept bangs|parted bangs|hair between eyes}, "
        "{green|blue|brown|yellow|purple|red|grey} eyes, {pale skin|fair skin|tan|dark skin}, {toned|curvy|tall female|narrow waist}, {freckles|mole under eye|glasses|long eyelashes|thick eyebrows}")
# the same for men
TEMPLATE_MAN = "{name}, adult man, male focus, brown hair, short hair, blue eyes, stubble, athletic, light smile, red jacket, white shirt, belt, long trousers, boots, crossed arms, standing, looking at viewer"
LOOK_MAN = ("adult man, male focus, {black|blonde|brown|red|white|grey|blue|green} hair, {short hair|medium hair|long hair}, {messy hair|hair slicked back|undercut|low ponytail|curly hair|swept bangs}, "
            "{green|blue|brown|yellow|grey|red} eyes, {pale skin|fair skin|tan|dark skin}, {toned male|muscular male|broad shoulders}, {stubble|beard|goatee|mustache|sideburns}, {scar on cheek|glasses|freckles|mole under eye|thick eyebrows}")
THEME_TEMPLATE = "[outfit, for example kimono], [second piece, for example obi], [headwear], [jewellery or accessories], [something to hold], [main colours], [pattern or material], [small decoration, for example petals], [mood or lighting]"
MARK = "{prompt}"  # where the character's own prompt goes in the shared prompt; the lists on disk call it {sticker}
COMMON = ("1girl, solo, adult woman, (full body, wide shot:1.2), (white background, simple background:1.2), {sticker}, "
          "thick outlines, masterpiece, best quality, amazing quality")


class Problem(Exception):
    """Something to tell the person in plain words."""


def read_json(path, default):
    try:
        with open(path, encoding="utf8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf8") as f:
        json.dump(value, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def settings():
    s = {"library": os.path.join(HOME, "library"), "prompts": os.path.join(HOME, "prompts"), "wallpapers": os.path.join(HOME, "wallpapers"),
         "model_folders": [], "own_model": "", "negative": "", "loras": [],
         "review": True, "preview": True, "crop": False, "face": "normal", "clothes": True, "play": True, "notify": True, "updates": True, "tags": {"pose": 2, "actions": 1, "special": 3, "intimate": 2}, "backup": "", "backup_at": 0, "template": TEMPLATE, "template_man": TEMPLATE_MAN, "theme_template": THEME_TEMPLATE}
    s.update(read_json(os.path.join(DATA, "settings.json"), {}))
    for k, own in (("library", os.path.join(HOME, "library")), ("prompts", os.path.join(HOME, "prompts"))):  # folder is gone: use the app's own
        if not os.path.isdir(s[k]):
            s[k] = own
            os.makedirs(s[k], exist_ok=True)
    return s


def negative(how="", own=""):
    """The negative prompt: the one for everything, with words added ('add'), or other words in its place ('replace')."""
    all_, own = settings()["negative"] or NEGATIVE, " ".join(str(own or "").split()).strip(" ,")[:6000]
    if how == "replace":
        if not own:
            raise Problem("Write the negative prompt for this picture, or choose the standard one.")
        return own
    return f"{all_}, {own}" if how == "add" and own else all_


def save_negative(text):
    """'' is the one that came with the app."""
    text = " ".join(str(text or "").split()).strip(" ,")[:6000]
    save_settings(negative="" if text == NEGATIVE else text)


def model():
    """The model that draws: the one chosen in Advanced, else the WAI model the app is designed for, else an Illustrious model that is there."""
    return settings()["own_model"] or usable() or DEFAULT_MODEL


def usable():
    """The WAI model, or else the first SDXL model in the folders. Those with Illustrious or WAI in the name go first. '' = none."""
    import face
    top = [os.path.join(ENGINE, "models", "checkpoints"), *settings()["model_folders"]]
    if any(os.path.isfile(os.path.join(d, DEFAULT_MODEL)) for d in top):
        return DEFAULT_MODEL
    for m in sorted(models(), key=lambda m: (not re.search(r"illustrious|\bwai|noob", m, re.I), m.lower())):
        p = next((q for d in top if os.path.isfile(q := os.path.join(d, m))), None)
        if p and face.fits(p):
            return m
    return ""


def same_file(a, b):
    try:
        return os.path.samefile(a, b) or (os.path.getsize(a) == os.path.getsize(b) and os.path.basename(a).lower() == os.path.basename(b).lower())
    except OSError:
        return False


def save_settings(**change):
    with lock:
        p = os.path.join(DATA, "settings.json")
        write_json(p, {**settings(), **read_json(p, {}), **change})


# ---------------------------------------------------------------- libraries
# Each library has its own folder of pictures, and its own sheets, chosen faces, chosen clothes and removed pictures.
# The first one has no id, and keeps those where they always were: in the data folder itself.
def libraries():
    s = settings()
    if s.get("libraries"):
        return s["libraries"]
    shown = os.path.join(HOME, "libraries", "Example")  # comes with the app, to have something to look at
    return [{"id": "", "name": "My library", "path": s["library"]}, *([{"id": "example", "name": "Example", "path": shown}] if os.path.isdir(shown) else [])]


def _same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def current():
    """The library that is open."""
    rows, path = libraries(), settings()["library"]
    return next((x for x in rows if _same(x["path"], path)), rows[0])


def own(*parts):
    """A file or folder that belongs to the open library."""
    i = current()["id"]
    return os.path.join(DATA, *(["libraries", i] if i else []), *parts)


# Who is in a library: the names in its characters.json, and everybody with a picture in it. Their looks and outfits are
# in the prompts folder, which all libraries share. Without names in that file it has everybody; the first library then
# leaves out those who were made in another one. A new install starts with nobody: see start_empty.
def _people_file(i):
    return os.path.join(DATA, *(["libraries", i] if i else []), "characters.json")


def _plain(name):
    return "".join(c for c in name.lower() if c.isalnum())


SKIN_TONES = ("fair", "light", "light brown", "medium brown", "olive", "tan", "deep brown", "very deep brown")
UNDERTONES = ("warm golden", "warm peach", "neutral", "cool pink", "cool red", "olive")
APPEARANCE_OPTIONS = {
    "skin_tone": SKIN_TONES,
    "undertone": UNDERTONES,
    "bust_size": ("flat chest", "small breasts", "medium breasts", "large breasts", "huge breasts", "gigantic breasts"),
}


def character_appearance(name):
    """The appearance selected for this character in the current library."""
    people = read_json(_people_file(current()["id"]), {})
    return people.get("appearance", people.get("skin", {})).get(_plain(name), {})


def save_character_appearance(name, appearance):
    with lock:
        path = _people_file(current()["id"])
        people = read_json(path, {})
        profiles = {**people.pop("skin", {}), **people.get("appearance", {})}
        profiles[_plain(name)] = appearance
        people["appearance"] = profiles
        write_json(path, people)


def appearance_options(values):
    appearance = {key: values.get(key) or "" for key in APPEARANCE_OPTIONS}
    if any(value and value not in APPEARANCE_OPTIONS[key] for key, value in appearance.items()):
        raise Problem("Choose an appearance option from the character controls.")
    return appearance


def _pictured(path):
    """The names that have a folder in a library."""
    found = set()
    if os.path.isdir(path):
        for t in os.scandir(path):
            if t.is_dir():
                found |= {_plain(x.name) for x in os.scandir(t.path) if x.is_dir()}
    return found


def _still_there(path, names):
    """Which of these have a picture in a library. Their folder stays when they are deleted, so an empty one doesn't count."""
    found = set()
    for t in os.scandir(path) if os.path.isdir(path) else []:
        for x in os.scandir(t.path) if t.is_dir() else []:
            if x.is_dir() and _plain(x.name) in names - found and any(f.lower().endswith(".png") for _, _, fs in os.walk(x.path) for f in fs):
                found.add(_plain(x.name))
    return found


def people_of(x):
    """{name: character} of one library."""
    import mix
    everybody, own_ = mix.data().people, read_json(_people_file(x["id"]), {})
    if own_.get("gone"):  # deleted from this library. Whoever has a picture again, also one that was put back, is there again
        gone = {_plain(n) for n in own_["gone"]}
        gone -= _still_there(x["path"], gone)
        everybody = {n: p for n, p in everybody.items() if _plain(n) not in gone}
    if x["id"] or own_.get("names") is not None:
        if own_.get("names") is None:
            return everybody
        keep = {_plain(n) for n in own_["names"]} | _pictured(x["path"])
        return {n: p for n, p in everybody.items() if _plain(n) in keep}
    top, away = os.path.join(DATA, "libraries"), set()
    for d in os.listdir(top) if os.path.isdir(top) else []:
        away |= {_plain(n) for n in read_json(_people_file(d), {}).get("born") or []}
    if away:
        away -= _pictured(x["path"])
    return {n: p for n, p in everybody.items() if _plain(n) not in away}


def start_empty():
    """The first start of a new install: the ready-made characters are there for their words, but nobody is in the libraries yet.
    Whoever used the app before keeps what they had."""
    if any(os.path.exists(os.path.join(DATA, x)) for x in ("settings.json", "heads", "sheets", "characters.json")) or _pictured(settings()["library"]):
        return False
    for x in libraries():
        write_json(_people_file(x["id"]), {"names": []})
    return True


def stranger(name):
    """Is this the name of a ready-made character who is not in the open library? Then a new one with that name is somebody else."""
    import mix
    return name in mix.data().people and name not in people_of(current())


def set_people(i, source):
    """source: '' = nobody, '*' = everybody, or 'of:' and the id of the library to copy the names from."""
    with lock:
        x = library_of(i)
        names = None if source == "*" else list(people_of(library_of(source[3:]))) if source.startswith("of:") else []
        f = _people_file(x["id"])
        write_json(f, {k: v for k, v in {**read_json(f, {}), "names": names}.items() if k != "gone"})


def drop_person(name, back=False):
    """A character is deleted from the open library, or comes back. Their words stay in the prompts folder, which all libraries share."""
    with lock:
        f = _people_file(current()["id"])
        s = read_json(f, {})
        gone = [n for n in s.get("gone") or [] if _plain(n) != _plain(name)] + ([] if back else [name])
        if gone != (s.get("gone") or []):
            write_json(f, {"names": None, **s, "gone": gone})


def add_person(name, born):
    """A character that was saved belongs to the open library. born: there was nobody with this name yet."""
    i = current()["id"]
    drop_person(name, back=True)
    with lock:
        f = _people_file(i)
        s = read_json(f, {})
        if not i and s.get("names") is None:  # it has everybody
            return
        if s.get("names") is not None and name not in s["names"]:
            s["names"].append(name)
        if born:
            s["born"] = [*(s.get("born") or []), name]
        write_json(f, {"names": None, **s})


def pictured(name):
    """Has this character a saved picture, in any library?"""
    return any(_plain(name) in _pictured(x["path"]) for x in libraries() if os.path.isdir(x["path"]))


def library_list():
    def many(d):
        return sum(f.lower().endswith(".png") for t in os.scandir(d) if t.is_dir() for _, _, fs in os.walk(t.path) for f in fs) if os.path.isdir(d) else -1
    return {"open": current()["id"], "items": [{**x, "pictures": many(x["path"]), "people": len(people_of(x))} for x in libraries()]}


def _library_name(name, but=None):
    name = " ".join(str(name or "").split())[:40]
    if not slug(name):
        raise Problem("Give the library a name.")
    if any(x["name"].lower() == name.lower() and x["id"] != but for x in libraries()):
        raise Problem(f"There is already a library called {name}.")
    return name


def add_library(name, path="", people=""):
    """A new, empty library, or a folder that is already there. people: see set_people. Returns its id."""
    with lock:
        name = _library_name(name)
        if people.startswith("of:"):
            library_of(people[3:])
        if path:
            path = os.path.abspath(path)
            if not os.path.isdir(path):
                raise Problem("That folder was not found.")
            mine, home = os.path.normcase(path), os.path.normcase(os.path.abspath(HOME))
            if os.path.dirname(path) == path or (home + os.sep).startswith(mine + os.sep):
                raise Problem("Choose the folder of the library itself, not a whole drive or the folder of the app.")
            for x in libraries():
                have = os.path.normcase(os.path.abspath(x["path"]))
                if have == mine:
                    raise Problem(f"That folder is already in the list, as {x['name']}.")
                if (have + os.sep).startswith(mine + os.sep) or (mine + os.sep).startswith(have + os.sep):
                    raise Problem(f"That folder is inside the library {x['name']}, or the other way round. Choose another one.")
        else:
            first = path = os.path.join(HOME if _same(DATA, os.path.join(HOME, "data")) else DATA, "libraries", slug(name))
            n = 1
            while os.path.exists(path):
                n += 1
                path = f"{first}_{n}"
            os.makedirs(path)
        new = {"id": uuid.uuid4().hex[:8], "name": name, "path": path}
        save_settings(libraries=[*libraries(), new])
        set_people(new["id"], people)
    return new["id"]


def library_of(i):
    x = next((x for x in libraries() if x["id"] == i), None)
    if not x:
        raise Problem("That library is not in the list any more.")
    return x


def open_library(i):
    x = library_of(i)
    if not os.path.isdir(x["path"]):
        raise Problem(f"The folder of {x['name']} was not found: {x['path']}. If it is on another drive, connect that first.")
    save_settings(libraries=libraries(), library=x["path"])


def rename_library(i, name):
    with lock:
        library_of(i)
        name = _library_name(name, i)
        save_settings(libraries=[{**x, "name": name} if x["id"] == i else x for x in libraries()])


def forget_library(i):
    """Takes a library off the list. Its pictures, sheets and choices stay on the disk."""
    with lock:
        if not i or current()["id"] == i:
            raise Problem("The first library and the one that is open stay in the list.")
        library_of(i)
        save_settings(libraries=[x for x in libraries() if x["id"] != i])


def ratings():
    """The rating folders: exactly the folders inside the prompts folder."""
    root = settings()["prompts"]
    found = [d.name for d in os.scandir(root) if d.is_dir() and re.fullmatch(r"[^\W_][\w+ -]{0,39}", d.name) and d.name.lower() not in ("characters", "themes", "rules") and not YOUNG.search(re.sub(r"[_-]", " ", d.name))]
    return [r for r in RATINGS if r in found] + sorted((r for r in found if r not in RATINGS), key=str.lower) or ["sfw"]


def shown(rating):
    return SHOWN.get(rating, rating)


def inner(name):
    """The folder name of a rating, also when somebody wrote the name that people read."""
    return next((k for k, v in SHOWN.items() if v.lower() == name.lower().replace("-", "")), name)


def known():
    """Every rating a picture can have: also those whose prompts folder is gone, so their pictures stay in the library."""
    return list(dict.fromkeys([*ratings(), *RATINGS, *settings().get("ratings", [])]))


@lru_cache(maxsize=8)
def _file_pattern(names):
    return re.compile(r"^(.+?)_(" + "|".join(re.escape(slug(x)) for x in sorted(names, key=len, reverse=True)) + r"|nsfw\++)_(.+?)_(\d{5,})_?(?: \(\d+\))?$")


class FILE:
    """Name_rating_theme_job_00001_ -> (name, rating, theme and job, number)"""
    @staticmethod
    def match(stem):
        return _file_pattern(tuple(known())).match(stem)


MEN = ("adrian|alaric|ambrose|anton|arthur|bastian|bennett|caleb|callum|casper|cedric|conrad|cyrus|damian|dante|desmond|dominic|edmund|elias|emil|ezra|felix|gareth|gideon|graham|hector|henrik|hugo|ivan|"
       "jasper|joel|jonas|julian|kenji|killian|lachlan|leander|leon|lucian|magnus|marcus|matteo|miles|nikolai|noel|oscar|osric|otto|percival|quentin|rafael|raymond|rhys|roland|rowan|rufus|sebastian|silas|soren|"
       "stefan|tobias|tristan|victor|vincent|wesley|xavier|yusuf").split("|")


def random_name(also=(), man=False):
    """A first and a last name from the person's own characters, in a pair that is not used yet. For a man the first name is one of MEN."""
    import mix
    used = {n.lower() for n in mix.data().people} | {x["name"].lower() for x in library()} | {x.lower() for x in also}
    pairs = [n.split() for n in used if re.fullmatch(r"[^\W\d_]+ [^\W\d_]+", n)]
    if len(pairs) < 30:
        pairs += [n.split() for n in ("vera candlewick", "nora ashdown", "imogen hartley", "celia moreau", "rosalind drake", "tessa whitlock", "juno lindqvist",
                                      "marta kowalska", "elena rossi", "freya holm", "bianca torres", "simone laurent")]
    women = [x for x in pairs if x[0] not in MEN] or pairs
    for _ in range(300):
        n = (random.choice(MEN) if man else random.choice(women)[0]) + " " + random.choice(pairs)[1]
        if n not in used:
            return n.title()
    raise Problem("No unused name was found. Type one instead.")


def models():
    found = {}
    for d in [os.path.join(ENGINE, "models", "checkpoints"), *settings()["model_folders"]]:
        for r, _, fs in os.walk(d):
            for f in fs:
                if f.lower().endswith((".safetensors", ".ckpt")):
                    found.setdefault(os.path.relpath(os.path.join(r, f), d), 1)
    return sorted(found, key=str.lower)


def within(root, rel):
    """Full path of a file, only when it really is inside root."""
    p = os.path.realpath(os.path.join(root, *str(rel).replace("\\", "/").split("/")))
    if not os.path.normcase(p).startswith(os.path.normcase(os.path.realpath(root)) + os.sep):
        raise Problem("That file is outside its folder.")
    return p


def inside(root, rel):
    """The same for a picture."""
    p = within(root, rel)
    if not p.lower().endswith((".png", ".webp", ".jpg", ".jpeg")):
        raise Problem("That picture is not in Characters.")
    return p


def sticker_path(rel):
    p = inside(settings()["library"], rel)
    if not os.path.isfile(p):
        raise Problem("That character is no longer in Characters.")
    return p


def slug(text):
    return re.sub(r"[^\w+-]+", "_", str(text or "").strip()).strip("_")[:80]


# ---------------------------------------------------------------- library
@lru_cache(maxsize=20000)
def _shared(path, stamp):
    """Are there several characters in this picture? The note is at the start of the file."""
    try:
        with open(path, "rb") as f:
            top = f.read(16384)
    except OSError:
        return False
    return b"spacelemon" in top and (b'"group": [' in top or b'"duo": {' in top)


_lib = {}  # the last reading of the library: reading it means looking into thousands of folders
LIB_FRESH = 5.0  # seconds; what the app itself changes is read again at once (library_changed)


_lib_turn = [0]


def library_changed():
    with lock:
        _lib.clear()
        _lib_turn[0] += 1


def library():
    """Every picture of the open library. The same reading serves for a few seconds; a copy, so changes to it stay with the caller."""
    key, now = (settings()["library"], tuple(known())), time.monotonic()
    with lock:
        if _lib.get("key") == key and now - _lib["at"] < LIB_FRESH:
            return [dict(x) for x in _lib["items"]]
        turn = _lib_turn[0]
    items = _read_library()
    with lock:
        if turn == _lib_turn[0]:  # nothing changed while it was read
            _lib.update(key=key, at=now, items=items)
    return [dict(x) for x in items]


def _read_library():
    root, items, names, pat = settings()["library"], [], known(), _file_pattern(tuple(known()))
    for theme in sorted(os.listdir(root), key=str.lower):
        top = os.path.join(root, theme)
        if not os.path.isdir(top):
            continue
        for d, _, fs in os.walk(top):
            moving = {f.lower() for f in fs if f.lower().endswith(".webp")}  # animations, beside their picture
            sub = [x for x in os.path.relpath(d, top).split(os.sep) if x != "."]
            for f in fs:
                if f.lower().endswith(".png"):
                    m = pat.match(os.path.splitext(f)[0])
                    rating = next((x for x in reversed(sub) if x in names), m[2] if m else "")
                    name = sub[0] if sub and sub[0] not in names else m[1] if m else os.path.splitext(f)[0]
                    items.append({"f": "/".join([theme, *sub, f]), "theme": theme, "name": name.replace("_", " "), "rating": rating,
                                  "t": int(os.path.getmtime(os.path.join(d, f)))})
                    if os.path.splitext(f)[0].lower() + ".webp" in moving:
                        items[-1]["anim"] = int(os.path.getmtime(os.path.join(d, os.path.splitext(f)[0] + ".webp")))
    chosen = read_json(own("faces.json"), {})
    best, of = {}, {}  # the picture whose head stands for the character in lists: the newest, sfw if there is one, and with nobody else in it
    for x in items:
        of.setdefault(x["name"], []).append(x)
    for name, mine in of.items():
        mine.sort(key=lambda x: (x["rating"] == "sfw", x["t"]), reverse=True)
        best[name] = mine[0] if len(mine) == 1 else next((x for x in mine if not _shared(os.path.join(root, *x["f"].split("/")), x["t"])), mine[0])
    for x in items:
        if chosen.get(x["name"].lower()) == x["f"]:  # the person chose this face
            best[x["name"]] = x
            x["face"] = True
    for x in best.values():
        x["head"] = True
    fav = read_json(own("favourites.json"), {})
    pics, who = set(fav.get("pictures", [])), set(fav.get("people", []))
    for x in items:
        if x["f"] in pics:
            x["fav"] = True
        if x["name"].lower() in who:
            x["favp"] = True
    items.sort(key=lambda x: (x["theme"], x["name"].lower(), x["rating"], x["f"]))
    return items


def set_favourite(files, person, on):
    """Pictures, or a character (person), become a favourite or stop being one."""
    with lock:
        fav = read_json(own("favourites.json"), {})
        for key, new in (("pictures", [f for f in files or [] if os.path.isfile(sticker_path(f))]), ("people", [person.lower()] if person else [])):
            have = [x for x in fav.get(key, []) if x not in new]
            fav[key] = have + new if on else have
        write_json(own("favourites.json"), fav)


def rating_of(rel):
    parts = rel.split("/")
    m = FILE.match(os.path.splitext(parts[-1])[0])
    names = known()
    return next((x for x in reversed(parts[:-1]) if x in names), m[2] if m else "")


def add_to_library(src, stem, theme, rating, meta):
    """Copies a finished picture in as the next number. Never overwrites."""
    library_changed()
    name = stem.split(f"_{slug(rating)}_")[0]
    if rating not in RATINGS and rating not in settings().get("ratings", []):  # remembered, for when its prompts folder goes
        save_settings(ratings=[*settings().get("ratings", []), rating])
    d = os.path.join(settings()["library"], theme, name, rating)
    os.makedirs(d, exist_ok=True)
    info = PngInfo()
    info.add_itxt("spacelemon", json.dumps(meta, ensure_ascii=False))
    with lock:
        used = [int(m[1]) for f in os.listdir(d) if (m := re.match(re.escape(stem) + r"_(\d{5,})_?\D*$", f, re.I))]
        n = max(used, default=0) + 1
        p = os.path.join(d, f"{stem}_{n:05}_.png")
        with Image.open(src) as im, open(p, "xb") as out:
            im.save(out, "PNG", pnginfo=info, dpi=im.info.get("dpi", (300, 300)), compress_level=6)
    library_changed()
    return f"{theme}/{name}/{rating}/{os.path.basename(p)}"


def _with_note(raw, meta):
    """The bytes of a PNG with our note in it. The picture itself is not touched."""
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise Problem("This picture is damaged.")
    out, i = [raw[:8]], 8
    while i < len(raw):
        n = int.from_bytes(raw[i:i + 4], "big") + 12
        kind, part = raw[i + 4:i + 8], raw[i:i + n]
        if not (kind in (b"iTXt", b"tEXt", b"zTXt") and part[8:].startswith(b"spacelemon\0")):
            out.append(part)
        if kind == b"IHDR":
            body = b"iTXt" + b"spacelemon\0\0\0\0\0" + json.dumps(meta, ensure_ascii=False).encode("utf8")
            out.append((len(body) - 4).to_bytes(4, "big") + body + zlib.crc32(body).to_bytes(4, "big"))
        i += n
    return b"".join(out)


def set_rating(rel, rating):
    """Gives a picture another rating: it moves to that folder, and its name follows. Its prompt goes along. Returns the new place."""
    library_changed()
    if rating not in ratings():
        raise Problem("Choose one of the rating folders.")
    src, was = sticker_path(rel), rating_of(rel)
    if rating == was:
        return rel
    import mix
    theme, file = rel.split("/")[0], os.path.splitext(os.path.basename(src))[0]
    m = _file_pattern(tuple(known())).match(file)
    name = slug(next((x["name"] for x in library() if x["f"] == rel), file))
    rest = re.sub(r"_?\d{5,}_?$", "", m[3]) if m else theme
    stem = "_".join(x for x in (m[1] if m else name, slug(rating), rest) if x)
    meta = prompt_of(rel)
    with Image.open(src) as im:
        try:
            meta = {**json.loads(im.info.get("spacelemon") or "{}"), **meta}
        except ValueError:
            pass
    source = meta.pop("source", "")
    if meta.get("prompt"):  # the shared part belongs to the rating, unless the person wrote their own
        if source != "picture" or meta.get("common") == mix.shared(theme, was)[0]:
            meta["common"] = mix.shared(theme, rating)[0]
    if rating not in RATINGS and rating not in settings().get("ratings", []):
        save_settings(ratings=[*settings().get("ratings", []), rating])
    d = os.path.join(settings()["library"], theme, name, rating)
    with open(src, "rb") as f:
        raw = f.read()
    if meta.get("prompt"):
        raw = _with_note(raw, meta)
    with lock:
        os.makedirs(d, exist_ok=True)
        used = [int(x[1]) for f in os.listdir(d) if (x := re.match(re.escape(stem) + r"_(\d{5,})_?\D*$", f, re.I))]
        p = os.path.join(d, f"{stem}_{max(used, default=0) + 1:05}_.png")
        try:
            with open(p, "xb") as f:
                f.write(raw)
            with Image.open(p) as a, Image.open(src) as b:
                same = a.size == b.size and a.mode == b.mode and a.tobytes() == b.tobytes()
            if not same:
                raise Problem("The picture could not be moved. It is still in its old place.")
        except BaseException:
            if os.path.exists(p):
                os.remove(p)
            raise
        shutil.copystat(src, p)
        os.remove(src)
        film = os.path.splitext(src)[0] + ".webp"
        if os.path.isfile(film):  # its animation goes along
            os.rename(film, os.path.splitext(p)[0] + ".webp")
        for x in (os.path.dirname(src), os.path.dirname(os.path.dirname(src))):
            if os.path.normcase(x) != os.path.normcase(os.path.join(settings()["library"], theme)) and not os.listdir(x):
                os.rmdir(x)
        new = f"{theme}/{name}/{rating}/{os.path.basename(p)}"
        moved(rel, new)
    library_changed()
    return new


def moved(rel, new):
    """A picture has another place now, or another one takes its place: chosen faces and clothes, favourites and collections follow."""
    with lock:
        for saved in (own("faces.json"), own("clothes.json")):
            rows = read_json(saved, {})
            if rel in rows.values():
                write_json(saved, {k: new if v == rel else v for k, v in rows.items()})
        fav = read_json(own("favourites.json"), {})
        if rel in fav.get("pictures", []):
            write_json(own("favourites.json"), {**fav, "pictures": [new if v == rel else v for v in fav["pictures"]]})
        rows = read_json(own("collections.json"), {})
        if any(rel in v for v in rows.values()):
            write_json(own("collections.json"), {k: [new if x == rel else x for x in v] for k, v in rows.items()})


def remove(rel):
    """Moves a sticker to data/removed, so it can be put back."""
    src = sticker_path(rel)
    dst = own("removed", *rel.split("/"))
    if os.path.exists(dst):
        a, b = os.path.splitext(dst)
        dst = f"{a} ({int(time.time())}){b}"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(src, dst)
    a, b = (os.path.splitext(x)[0] + ".webp" for x in (src, dst))
    if src.lower().endswith(".png") and os.path.isfile(a):  # its animation goes along
        if os.path.exists(b):  # that was an older animation
            os.rename(b, f"{b[:-5]} ({time.time_ns()}).webp")
        shutil.move(a, b)
    return os.path.relpath(dst, own("removed")).replace(os.sep, "/")


def restore(kept, rel):
    library_changed()
    src, dst = inside(own("removed"), kept), inside(settings()["library"], rel)
    if os.path.exists(dst) or not os.path.exists(src):
        raise Problem("It could not be put back.")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(src, dst)
    a, b = (os.path.splitext(x)[0] + ".webp" for x in (src, dst))
    if src.lower().endswith(".png") and os.path.isfile(a) and not os.path.exists(b):
        shutil.move(a, b)
    library_changed()


# ---------------------------------------------------------------- themes and prompts. The lists themselves: mix.py
def themes():
    """{theme: its own prompt}: the themes of the prompt lists and the library, and the ones the person made."""
    import mix
    d = mix.data()
    names = {t for t, _ in d.scenes} | {p["theme"] for p in d.people.values()} | {x["theme"] for x in library()} | set(d.themes)
    return {t: d.themes.get(t, "") for t in sorted(names) if t}


def filled(text):
    """A theme prompt without the parts of the template that were not filled in."""
    text = re.sub(r"\[[^\[\]]*\]", "", str(text or ""))[:4000]
    return ", ".join(x for x in (p.strip() for p in re.split(r"[,\n]", text)) if x) if re.search(r",\s*,|^\s*,|,\s*$", text) else text.strip()


def save_theme(name, prompt, new):
    """Makes a theme, or changes the prompt of one. The prompt is put into everything made in that theme."""
    have, name, prompt = themes(), slug(name).lower()[:40], filled(prompt)
    if not re.search("[a-z]", name):
        raise Problem("Give the theme a name with letters.")
    if YOUNG.search(name.replace("_", " ")) or YOUNG.search(booru(prompt)):
        raise Problem("These characters are adults only. Take the word for a child or teenager out of the theme.")
    if new and name in have:
        raise Problem(f"There is already a theme called {name}.")
    if not new and name not in have:
        raise Problem("That theme was not found.")
    if name in ratings():
        raise Problem(f"{name} is already the name of a rating folder.")
    if new and not prompt:
        raise Problem("Write a theme prompt: the tags that every character in this theme should have.")
    import mix
    mix.save_theme(name, prompt)
    return name


def prompt_of(rel):
    p = _prompt_of(rel)
    how, own = p.get("negative_how") or "", p.get("negative_own") or ""  # older pictures had a negative of their rating: they get the one for everything now
    return {**p, **character_appearance(os.path.basename(os.path.dirname(rel))), "negative": negative(how, own), "negative_how": how, "negative_own": own, "common": str(p.get("common") or "").replace("{sticker}", MARK)}


def _prompt_of(rel):
    return prompt_at(sticker_path(rel), rel)


def prompt_at(path, rel):
    """The prompt a sticker was made with: from the picture itself when this app made it, otherwise from the lists."""
    with Image.open(path) as im:
        raw = im.info.get("spacelemon")
    if raw:
        try:
            return {"source": "picture", **{k: v for k, v in json.loads(raw).items() if k in ("prompt", "common", "negative_how", "negative_own", "seed", "model", "pose", "shape", "scene", "light", "shot", "borrowed", "style", "duo", "group", "extras", *APPEARANCE_OPTIONS)}}
        except ValueError:
            pass
    m = FILE.match(os.path.splitext(os.path.basename(path))[0])
    key = f"{m[1]}_{m[2]}_{m[3]}".lower() if m else ""
    import mix
    d = mix.data()
    for (theme, rating), rows in d.scenes.items():
        if m and slug(rating).lower() == m[2].lower():
            for name in rows:
                if key.startswith(slug(name).lower()) and slug(mix.label(name, theme, rating, d)).lower() == key:
                    x = mix.mix(name, theme, rating)
                    return {"source": "list", "prompt": x["prompt"], "common": x["common"], "negative": x["negative"]}
    theme, name, rating = rel.split("/")[0], (rel.split("/")[1] if rel.count("/") > 1 else m[1] if m else "").replace("_", " ").lower(), rating_of(rel)
    who = next((n for n in d.people if n.lower() == name), None)
    if who:  # in the lists, but not this picture: how the character looks is known
        x = mix.mix(who, theme, rating)
        return {"source": "look", "prompt": x["prompt"], "common": x["common"], "negative": x["negative"]}
    return {"source": "none", "prompt": "", "common": "", "negative": ""}


def choose(text):
    """{red|blue|green} in a prompt: picks one of them at random."""
    for _ in range(50):
        text, n = re.subn(r"\{([^{}]*\|[^{}]*)\}", lambda m: random.choice(m[1].split("|")).strip(), text or "")
        if not n:
            break
    return text


def booru(text):
    """Booru tags as the models know them: long_hair -> long hair, dress_(medium) -> dress \\(medium\\).
    A list copied from a booru site, with only spaces between the tags, is split up too."""
    text = text or ""
    if not re.search(r"[,\n]", text) and re.search(r"\w_\w|_\(", text) and " " in text.strip():
        text = ", ".join(text.split())
    def one(tag):
        t = tag.strip()
        if re.fullmatch(r"[\W_oOxX0uUtTdD]_[\W_oOxX0uUtTdD]|score_\d\w*", t):  # ^_^ and score_9 are written like this
            return t
        t = re.sub(r"_\(([^()]*)\)", lambda m: " \\(" + m[1].replace("_", " ") + "\\)", t)
        return re.sub(r"(?<=[^\W_])_+(?=[\w(])", " ", t)
    return ", ".join(x for x in (one(t) for t in re.split(r"[,\n]", text)) if x)


@lru_cache(maxsize=1)
def _tags():
    rows = []
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tags.csv"), encoding="utf8") as f:
        for line in f:
            tag, count, other = line.rstrip("\n").split("\t")
            rows.append((tag, int(count), other.split(",") if other else []))
    return rows


def tags(q, limit=12):
    """Booru tags that fit what was typed, the most used first."""
    q = re.sub(r"[\s_]+", " ", q or "").strip().lower().replace("\\", "")
    if len(q) < 2:
        return []
    first, word, alias = [], [], []
    for t, n, other in _tags():
        if t.startswith(q):
            first.append({"tag": t, "n": n})
        elif " " + q in t:
            word.append({"tag": t, "n": n})
        elif any(o.startswith(q) for o in other):
            alias.append({"tag": t, "n": n})
        if len(first) >= limit:
            break
    return (first + sorted(word[:limit] + alias[:limit], key=lambda x: -x["n"]))[:limit]


def folders():
    """Where models can be put: [(name, folder, what it is for)]."""
    m = os.path.join(ENGINE, "models")
    return [("Models", os.path.join(m, "checkpoints"), "SDXL and Illustrious models (.safetensors)"),
            *[("Models in the old ComfyUI", d, "Can be chosen in Advanced") for d in settings()["model_folders"] if os.path.isdir(d)],
            ("LoRAs", os.path.join(m, "loras"), "LoRAs (.safetensors): for SDXL and Illustrious, and for animations those for Wan 2.2 I2V 14B. Switch them on in Advanced"),
            ("Detector files for detailers", os.path.join(m, "ultralytics", "bbox"), "YOLO models (.pt)"),
            ("All engine models", m, "Enlarging, cutting out and the rest")]


# with "Allow cropping" off, the whole character has to be in the picture
WHOLE = "full body, (wide shot, very wide shot:1.2)"  # measured: leaves the most room around the figure; more weight did not help
# the booru tags for a figure that is cut off. Not the word 'cropped' by itself: it also belongs to clothes, such as a cropped jacket
NOT_CUT = ("(feet out of frame, foot out of frame, head out of frame, out of frame, cropped legs, cropped torso, cropped arms, cropped shoulders, cropped head, "
           "cowboy shot, upper body, lower body, portrait, close-up:1.2)")
FRAMING = re.compile(r"^(?:(?:very )?wide shot|full[ -]body(?: shot)?|upper body|lower body|cowboy shot|close-up|portrait|(?:head|feet|hand|hands|foot|legs|arm|arms) out of frame|out of frame|cropped(?: (?:legs|head|torso|arms|shoulders))?)$", re.I)


def _without(text, gone):
    """Takes out every tag that fits gone, also out of a group with a weight such as (full body, wide shot:1.2)."""
    def group(m):
        kept = [x.strip() for x in m[1].split(",") if x.strip() and not gone.match(x.strip())]
        return f"({', '.join(kept)}{m[2] or ''})" if kept else ""
    text = re.sub(r"(?<!\\)\(([^()]*?)(:[\d.]+)?(?<!\\)\)", group, text)
    return ", ".join(x for x in (y.strip() for y in text.split(",")) if x and not gone.match(x))


# tags for a place, or for something big that stands around somebody. A picture from Create has none of it. Only whole tags: 'city walker' and 'snow boots' are about the character
PLACE = re.compile(
    r"^(?:(?:in|on|at|against|behind) (?:an? |the )?)?(?:"
    r"(?:[\w'-]+ )?(?:background|backdrop|scenery|landscape|cityscape|seascape|skyline|horizon|castle|palace|cathedral|church|temple|shrine|ruins|tavern|dungeon|village|street|alley|rooftop|bedroom|bathroom|kitchen|classroom|room|"
    r"forest|jungle|garden|meadow|mountains?|waterfall|beach|ocean|river|lake|graveyard|stadium|building|buildings|skyscrapers?|architecture|house|trees?|sky|curtains|spacecraft|spaceship|airship|planet)|"
    r"scenery focus|indoors|outdoors|city|cities|town|park|field|flower field|desert|sea|waves|poolside|pool|bar|cafe|office|gym|library|stage|arena|space|"
    r"bed|bed sheets?|couch|sofa|carpet|rug|furniture|chair|table|desk|floor|wooden floor|ground|wall|brick wall|window|windows|door|doorway|fence|stairs|columns?|pillars?|fireplace|bookshelf|venetian blinds|stained glass|"
    r"plant|potted plant|vines|jungle vines|bush|grass|cherry blossoms|torii|striped tent|tent|sand|snow|snowing|rain|fog|clouds?|stars|sunset|sunrise|night|day|vehicle|car|racing car|motor vehicle|ship|boat|"
    r"neon lights|stage lights|studio lights|city lights|string lights|christmas lights|spotlight|laser light|disco ball|shadow)$", re.I)


# poses in which somebody is longer than high. Whole tags, so 'weapon on back' and 'hand on side' are not among them
_LEVEL = re.compile(r"^(?:(?:lying|laying|reclining|lounging|sprawled|sprawling|sleeping|asleep|sunbathing|resting)(?: down)?(?:,? (?:on|in|across|over|against|face)\b.*)?|on (?:her |his |their |the )?(?:back|side|stomach|belly)|"
                    r"face ?down|prone|supine|fetal position|planking|plank|push-?ups?|doing push-?ups|on all fours|splits|doing (?:the )?splits)$", re.I)
_UP = re.compile(r"^(?:standing|sitting|kneeling|squatting|walking|running|jumping)\b", re.I)
_MAYBE = re.compile(r"^(?:sleeping|asleep|resting|lounging)$", re.I)


def level(prompt):
    """Is this a pose that needs a wide picture, such as lying or on back? Somebody can also sleep or lounge while sitting."""
    tags = [re.sub(r":[\d.]+$", "", x.strip().strip("()")).strip() for x in booru(prompt or "").split(",")]
    flat = [x for x in tags if _LEVEL.match(x)]
    return bool(flat) and not (all(_MAYBE.match(x) for x in flat) and any(_UP.match(x) for x in tags))


def _unframed(text):
    return _without(text, FRAMING)


# ---------------------------------------------------------------- men
MAN = re.compile(r"\b(?:adult man|adult male|male focus)\b", re.I)
HIS = ((r"\b1girl\b", "1boy"), (r"\b(adult |old )?woman\b", r"\1man"), (r"\bfemale\b", "male"), (r"\bhousewife\b", "house husband"), (r"\bmilf\b", "mature male"))
NOT_HIS = re.compile(r"^(?:.*\b(?:breasts?|cleavage|pussy|clitoris|labia|lingerie|bikini|bodice|corset|skirt|dress|gown|high heels|pantyhose|garters?|lace|pearls?|sarong|boa|makeup|earrings|victory rolls|gloves|showgirl style|rhinestones|choker|sequins)|"
                     r"pearl .*|revealing clothes)$", re.I)


def man(text):
    """Is this the prompt of a man? 'adult man' or 'male focus' says so, or 1boy together with solo. 1boy by itself is a couple."""
    tags = {x.strip().lower() for x in booru(text).split(",")}
    return bool(MAN.search(booru(text))) or {"1boy", "solo"} <= tags


def _his(common, negative):
    """The shared prompts are written for women: the same for a man."""
    for a, b in HIS:
        common = re.sub(a, b, common, flags=re.I)
    common = _without(common, NOT_HIS)
    if not re.search(r"\badult man\b", common, re.I):
        common = f"1boy, solo, adult man, {common}".strip(", ")
    negative = _without(negative, re.compile(r"^(?:1boy|muscular (?:fe)?male|abs|multiple girls|male)$", re.I))
    return common, ", ".join(x for x in (negative, "(1girl, female, breasts, androgynous, crossdressing:1.2), multiple boys") if x)


def whole(prompt, negative):
    """The same prompts, with the emphasis on the whole body and nothing that asks for less."""
    tags = [x.strip() for x in _unframed(prompt).split(",")]
    at = next((i + 1 for i, x in enumerate(tags) if x.lower() in ("adult woman", "adult man", "adult female", "adult male")), 0)
    kept = ["cropped"] if re.search(r"(?:^|,)\s*cropped\s*(?:,|$)", negative) else []  # this one the person asks for
    return ", ".join([*tags[:at], WHOLE, *tags[at:]]), ", ".join(x for x in (NOT_CUT, _unframed(negative), *kept) if x)


SKIN_TAG = re.compile(
    r"(?:(?:very |light |medium |deep |dark )?(?:fair|pale|porcelain|ivory|white|light|brown|dark|black|olive|tan|tanned|sun-kissed|golden|bronze|ebony|caramel|honey|colored|blue|green|gr[ae]y|red|purple|pink)(?:[ -](?:skin|skinned|complexion)(?: (?:woman|female))?)|tan|tanned)",
    re.I,
)
UNDERTONE_TAG = re.compile(r"(?:(?:(?:warm|cool|neutral|golden|yellow|peach|pink|red|olive|blue|brown) )+undertones?|undertones? (?:warm|cool|neutral|golden|olive))", re.I)
BUST_TAG = re.compile(
    r"(?:(?:(?:very|extra|extremely|moderately) )?(?:flat|tiny|small|medium(?:[- ]sized)?|moderate|average|large|big|huge|massive|enormous|giant|gigantic|oversized|ample|full|voluminous)[ -](?:breasts?|bust|chest|boobs?|tits)|flat[- ]chested|small[- ]chested|large[- ]chested|busty|well-endowed|petanko)",
    re.I,
)
BUST_AVOID = {
    "flat chest": "medium breasts, large breasts, huge breasts, gigantic breasts",
    "small breasts": "large breasts, huge breasts, gigantic breasts",
    "medium breasts": "flat chest, huge breasts, gigantic breasts",
    "large breasts": "flat chest, small breasts, gigantic breasts",
    "huge breasts": "flat chest, small breasts",
    "gigantic breasts": "flat chest, small breasts",
}


def without_appearance_tags(text, patterns):
    """Remove matching tags, including inside weighted groups, leaving other tags intact."""
    depth, start, tags = 0, 0, []
    for match in re.finditer(r"\\.|[(),]", text):
        token = match[0]
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
        elif token == "," and depth == 0:
            tags.append(text[start:match.start()].strip())
            start = match.end()
    tags.append(text[start:].strip())
    kept = []
    for tag in tags:
        group = re.fullmatch(r"\((.*?)(:-?[\d.]+)?\)", tag)
        if group:
            inner = without_appearance_tags(group[1], patterns)
            if inner:
                kept.append(f"({inner}{group[2] or ''})")
        elif tag and not any(pattern.fullmatch(tag) for pattern in patterns):
            kept.append(tag)
    return ", ".join(kept)


def appearance_prompt(text, common, negative, appearance):
    tone, undertone, bust = (appearance.get(key) for key in APPEARANCE_OPTIONS)
    patterns = [pattern for value, pattern in ((tone, SKIN_TAG), (undertone, UNDERTONE_TAG), (bust, BUST_TAG)) if value]
    if not patterns:
        return text, common, negative
    selected = [f"({tone} skin:1.25)" if tone else "", f"({undertone} undertones:1.15)" if undertone else "",
                f"({bust}:1.3)" if bust else ""]
    merged = ", ".join(tag for tag in (*selected, without_appearance_tags(text, patterns)) if tag)
    avoid = ", ".join(tag for tag in (without_appearance_tags(negative, patterns), BUST_AVOID.get(bust)) if tag)
    return merged, without_appearance_tags(common, patterns), avoid


def grown(full, him=False):
    """Every prompt of a woman says adult female and every prompt of a man adult male, whatever the prompts are set to."""
    word = "adult male" if him else "adult female"
    if re.search(rf"\b{word}\b", full, re.I):
        return full
    now, n = re.subn(r"\badult man\b" if him else r"\badult woman\b", lambda m: f"{word}, {m[0]}", full, count=1, flags=re.I)
    return now if n else f"{word}, {full}"


FIXED = ("rating.txt", "rules.txt")  # in the folder of a rating: its shared prompt and its rules. Everything else there is a list of outfits


def final_prompt(text, common, negative, appearance=None):
    """(prompt, negative) for the engine. Every character is an adult, whatever was edited."""
    tidy = booru
    text, common, negative = tidy(text), tidy(common), tidy(negative)
    if not text:
        raise Problem("The prompt is empty. Write what the character should look like first.")
    if YOUNG.search(f"{text}, {common}"):
        raise Problem("The prompt has a word for a child or teenager. These characters are adults only, so take it out.")
    if appearance:
        text, common, negative = appearance_prompt(text, common, negative, appearance)
    his = man(text)
    if his:
        common, negative = _his(common, negative)
        text = ", ".join(x for x in (y.strip() for y in text.split(",")) if x.lower() not in ("1boy", "solo"))
    elif not re.search(r"\badult woman\b", common, re.I):
        common = f"adult woman, {common}" if common else COMMON
    if "childlike" not in negative:
        negative = ", ".join(x for x in (AGE_NEGATIVE, negative) if x)
    tags = [x.strip() for x in text.split(",")]
    if "1boy" in tags:  # a couple: 'solo' and the tags against a partner make way, the age tags always stay
        text = ", ".join(x for x in tags if x != "1boy")
        common = "1boy, " + ", ".join(x for x in common.split(", ") if x not in ("solo", "1boy"))
        negative = ", ".join(x for x in negative.split(", ") if x not in ("1boy", "sex", "penis"))
    common = common.replace("{sticker}", MARK)
    if MARK in common:
        a, _, b = common.partition(MARK)
        full = ", ".join(x for x in (p.strip().strip(",").strip() for p in (a, text, b)) if x)
    else:
        full = f"{text}, {common}"
    return grown(full, his), negative
