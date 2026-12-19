"""Writes the prompt for an animation the way the makers of Wan advise for pictures that start to move:
movement first, in plain sentences; no description of what the picture already shows; a fixed camera; at most 100 words.
Florence looks at the picture and says what is there. It also invents things, repeats itself and guesses ages, so only words from the lists
below are used, and only when it says them twice (as a tag and in its description) or when the prompt of the picture has them too."""
import re

MOST = 100  # words
SCORES = "aesthetic score: 5.5. motion score: 3.0. There is no text in the video."  # AniSora learned with these words; they come last
END = "2D anime cel animation, lively movement. Fixed camera, plain flat background, the whole figure stays in view."

HAIR = (("dreadlocks",) * 2, ("braided ponytail", "braided ponytail"), ("braids?|braided hair|braided", "braid"), ("twintails|pigtails", "twintails"), ("ponytail",) * 2, ("hair bun|double bun", "loose strands of hair"), ("long hair", "long hair"), ("short hair|bob cut|bob", "hair"))
WEAR = (("cape|cloak", "cape"), ("trench coat|coat", "coat"), ("robe", "robe"), ("kimono", "kimono sleeves"), ("wide sleeves", "wide sleeves"), ("wedding dress|gown|dress", "dress"), ("skirt|miniskirt", "skirt"), ("scarf", "scarf"), ("veil", "veil"), ("shawl",) * 2, ("ribbons?", "ribbons"),
        ("apron",) * 2, ("feathers?|feather boa", "feathers"), ("tail",) * 2, ("wings", "wings"), ("earrings", "earrings"), ("open jacket|open shirt|jacket", "jacket"))
THINGS = ("magnifying glass|wine glass|cocktail glass|glass|lantern|mug|cup|teacup|goblet|book|notebook|clipboard|fan|umbrella|parasol|sword|katana|dagger|axe|hammer|spear|shield|staff|scepter|wand|quill|feather|flower|rose|bouquet|bottle|flask|"
          "phone|smartphone|camera|microphone|guitar|violin|flute|bag|handbag|basket|briefcase|candle|torch|sparkler|broom|wrench|shovel|watering can|paintbrush|palette|pen|map|letter|scroll|mirror|mask|skull|tray|ball|flag|rope|crossbow|crystal ball|orb|balloon|lollipop|ice cream|apple|trophy|megaphone|jar|box|newspaper")
SWING = re.compile("lantern|bag|handbag|basket|briefcase|flag|balloon|rope")
POUR = re.compile("glass|mug|cup|teacup|goblet|bottle|flask")
STANCE = (("squatting|crouching", "squatting"), ("kneeling|seiza|on one knee", "kneeling"), ("on (her )?(stomach|back|side)|lying( down| on .*)?", "lying down"), ("sitting|seated|crossed legs|stool|wariza|indian style", "sitting"), ("standing.*|contrapposto|walking|running", "standing"))

# word of a prompt -> what moves. b: body, f: face, s: the way she sits or stands, which the picture already shows
ACTS = [(re.compile(p, re.I), k, t) for p, k, t in (
    (r"waving|wave", "b", "raises one hand and waves"), (r"looking back|looking over shoulder", "b", "turns her head and looks back over her shoulder"), (r"profile|looking to the side", "b", "turns her face slowly towards the viewer and back"),
    (r"leaning forward", "b", "leans a little further forward"), (r"leaning (back|to the side|on .*)", "b", "leans and shifts her weight"), (r"twisted torso", "b", "turns her upper body slowly"),
    (r"standing on one leg", "b", "balances on one leg, her raised foot swaying"), (r"jumping", "b", "jumps up and lands softly"), (r"walking", "b", "walks on the spot with a steady step, arms swinging"), (r"running", "b", "runs on the spot, arms pumping"),
    (r"fighting stance", "b", "bounces lightly on her feet with her fists up"), (r"lunging", "b", "lunges forward and draws back"), (r"dancing", "b", "dances to the beat, moving her shoulders and arms"), (r"crossed arms|arms crossed", "b", "taps her fingers on her crossed arms"),
    (r"arms up|stretching.*", "b", "stretches her arms up and lets them sink"), (r"(spread|outstretched) arms|arms outstretched", "b", "opens her arms wide"), (r"arms behind head", "b", "stretches with her hands behind her head"), (r"hands? (in|through) (own )?hair", "b", "runs her fingers through her hair"),
    (r"hands? on (own )?hips?", "b", "puts a hand on her hip and shifts her weight"), (r"hand on (own )?(cheek|chin)", "b", "rests her cheek in her hand"), (r"finger to (mouth|lips)", "b", "lifts a finger to her lips"), (r"salute|saluting", "b", "raises her hand in a crisp salute"),
    (r"blowing (a )?kiss", "b", "blows a kiss with one hand"), (r"v|peace sign", "b", "holds up two fingers in a peace sign"), (r"pointing", "b", "points ahead"), (r"paw pose", "b", "makes playful paw movements with her hands"), (r"head rest", "b", "rests her head on her hand"),
    (r"skating", "b", "glides from side to side"), (r"reading", "b", "reads and turns a page"), (r"singing", "b", "sings, moving with the melody"),
    (r"(light |gentle |soft |confident )?smile|smiling", "f", "her smile slowly widens"), (r"grin|happy|crazy smile|evil smile", "f", "she breaks into a broad grin"), (r"smirk|smug|seductive smile", "f", "one corner of her mouth rises in a smirk"), (r"laughing", "f", "she laughs, her shoulders shaking"),
    (r"one eye closed|wink(ing)?", "f", "she winks with one eye"), (r"closed eyes", "f", "she slowly opens and closes her eyes"), (r"curious|raised eyebrow", "f", "she tilts her head and raises an eyebrow"), (r"determined|serious|expressionless", "f", "her gaze sharpens"),
    (r"surprised", "f", "her eyes open wide in surprise"), (r"parted lips|open mouth", "f", "her lips move as if she speaks"), (r"tongue out", "f", "she sticks out her tongue playfully"), (r"pout(ing)?", "f", "she pouts"), (r"embarrassed|shy|blush(ing)?", "f", "she glances away shyly and back"), (r"sleepy|yawning", "f", "she yawns"))]
NOT_ACTS = re.compile(r"^(ring|earring|string|stocking|clothing|king|wing|evening|swing|thing|pouring rain)s?\b", re.I)


COLOURS = "black|white|grey|gray|silver|red|crimson|pink|purple|violet|lavender|blue|navy|teal|turquoise|green|yellow|gold|golden|orange|brown|beige|cream|blonde|auburn"
KINDS = "long|short|light|dark|wavy|curly|straight|flowing|lace|leather|velvet|silk|sheer|plaid|striped|floral|wide|loose|tight|fitted|open|hooded|fur|knitted|pleated"
# what the description says about how she stands at the start -> how the prompt says it
POSES = ((r"hands? (?:is )?(?:resting )?on (?:her|each) hips?|hands on her hips", "a hand on her hip"), (r"arms (?:are )?crossed|crossed arms", "arms crossed"), (r"legs (?:are )?crossed|crossed legs", "legs crossed"), (r"arms (?:are )?(?:raised|outstretched)|raised arms", "arms raised"), (r"leaning forward", "leaning forward"),
         (r"looking over her shoulder", "looking over her shoulder"), (r"looking (?:directly |straight )?at the (?:viewer|camera)|facing the (?:viewer|camera)", "looking at the viewer"), (r"looking (?:off )?to the side", "looking to the side"))
MOODS = "confident|playful|cheerful|happy|gentle|calm|serious|mischievous|shy|determined|curious|surprised|joyful|relaxed"
AGE = re.compile(r"\b(age|aged|years? old|year-old|teens?|teenage\w*|twenties|thirties|forties|fifties|young|youthful|girl|child\w*|late \d+s|mid-?\w+ties|\d0s)\b", re.I)


def _detail(name, caption):
    """The colour and kind of a piece of clothing or of the hair, as the description has it: "long purple dress"."""
    m = re.search(rf"\b((?:(?:{COLOURS}|{KINDS}),? (?:and )?){{1,3}})(?:hair (?:styled |tied |worn )?(?:in |up |back )*(?:a |two )?(?:[\w-]+ )?)?(?:trench |evening |winter )?{re.escape(name.split()[-1].rstrip('s'))}", caption, re.I)
    if not m:
        return name
    words = name.split()
    got = {*re.findall(rf"\b(?:{COLOURS}|{KINDS})\b", m[1].lower()), *words[:-1]}
    order = [*KINDS.split("|"), *COLOURS.split("|")]  # long wavy white hair
    return " ".join([*sorted(got, key=lambda x: order.index(x) if x in order else 999), words[-1]])


def told(caption):
    """The description for the person to read. Florence guesses ages, and these characters are adults: those parts are left out."""
    out = []
    for s in re.split(r"(?<=[.!?])\s+", " ".join(str(caption or "").split())):
        s = ", ".join(x for x in s.split(", ") if not AGE.search(x)).strip()
        if len(s.split()) > 2:
            out.append(s[0].upper() + s[1:] + ("" if s[-1] in ".!?" else "."))
    return " ".join(out)


def _has(p, text):
    return re.search(rf"(?<![\w-])(?:{p})(?![\w-])", text, re.I)


def look(words, caption, known=""):
    """What can be trusted of what Florence saw. known: the prompt of the picture."""
    sure = lambda p: _has(p, known) or (_has(p, words) and _has(p, caption))
    stance = next((n for p, n in STANCE if any(re.fullmatch(p, x.strip(), re.I) for x in known.split(","))), None) or next((n for p, n in STANCE if sure(p)), "")
    hair = next((n for p, n in HAIR if sure(p)), "")
    wear = []
    for p, n in WEAR:
        if sure(p) and n not in wear and not (n == "tail" and not _has("tail", known)):
            wear.append(n)
    m = re.search(rf"\bholding (?:an? |the |her )?(?:[\w-]+ ){{0,2}}?({THINGS})\b", known, re.I)
    if not m:
        m = next((x for x in re.finditer(rf"\bhold(?:ing|s) (?:an? |the |her )?(?:[\w-]+ ){{0,3}}?({THINGS})\b", caption, re.I) if _has(re.escape(x[1]), words)), None)
    side = re.search(rf"{re.escape(m[1])}[^.,]{{0,30}} in her (left|right) hand", caption, re.I) if m else None
    poses = [n for p, n in POSES if _has(p, caption)]
    if "looking over her shoulder" in poses:
        poses = [x for x in poses if x not in ("looking at the viewer", "looking to the side")]
    mood = re.search(rf"\b({MOODS}) (?:\w+ )?(?:expression|smile|look)\b", caption, re.I)
    return {"hair_is": _detail(hair, caption) if hair else "", "wear_is": [_detail(x, caption) for x in wear[:3]], "side": side[1].lower() if side else "", "poses": poses[:3], "mood": mood[1].lower() if mood else "", "stance": stance, "back": bool(sure("from behind|her back to the viewer|facing away")), "hair": hair, "wear": wear[:3], "thing": m[1].lower() if m else ""}


def say(saw):
    """For the person: what was found in the picture."""
    return ", ".join(x for x in (saw["stance"], "seen from behind" if saw["back"] else "", *saw["poses"], saw["mood"] + " expression" if saw["mood"] else "", saw["hair_is"], *saw["wear_is"], saw["thing"]) if x)


def _and(x):
    return x[0] if len(x) == 1 else ", ".join(x[:-1]) + " and " + x[-1]


def _a(x):
    return ("an " if x[0] in "aeiou" else "a ") + x


def _moves(acts, saw):
    """Words of a prompt as sentences: at most three movements, in order, and two changes of the face."""
    body, face, free = [], [], []
    for w in (x.strip() for x in acts):
        if any(re.fullmatch(p, w, re.I) for p, _ in STANCE) and not re.fullmatch("walking|running|standing on one leg", w, re.I):
            continue
        k, t = next(((k, t) for p, k, t in ACTS if p.fullmatch(w)), ("", ""))
        if k:
            to = body if k == "b" else face
            if t not in to:
                to.append(t)
        elif re.match(r"holding\b", w, re.I):
            continue  # the picture shows it; it moves along below
        elif re.match(r"\w{2,}ing\b", w, re.I) and not NOT_ACTS.match(w):
            free.append(re.sub(r"\bown\b", "her", w))  # words of the person themself that say what happens
    out = []
    body = body[:max(1, 3 - min(2, len(free)))]
    if free:
        out.append("She is " + _and(free[:4]) + ".")
    if body:
        out.append("She " + (body[0] if len(body) == 1 else body[0] + ", then " + ", then ".join(body[1:])) + ".")
    if not out:
        out.append({"sitting": "She shifts in her seat and straightens her back.", "lying down": "She stretches a little and settles again.", "kneeling": "She rises a little and settles again.", "squatting": "She rocks gently on her feet."}.get(saw["stance"], "She shifts her weight from one foot to the other."))
    if face:
        t = _and(face[:2])
        out.append(t[0].upper() + t[1:] + ".")
    return out


def write(idea="", acts=(), words="", caption="", known="", loop=True, room=MOST):
    """idea: what the person wrote; acts: or the words for expression and pose of a prompt. room: how many words it may be."""
    idea = " ".join(str(idea or "").split())
    if idea.lower().startswith("an adult woman"):  # already written by this
        return idea
    saw = look(words, caption, known)
    if idea and not re.search(r"\b(she|her|woman)\b", idea, re.I) and len(re.split(r"[,.;]", idea)[0].split()) <= 4:
        acts, idea = [x for x in re.split(r"[,.;]", idea) if x.strip()], ""
    if idea:
        if saw["stance"] not in ("", "standing"):
            idea = re.sub(r"\b(She) stands?( still)?\b", rf"\1 stays where she is", idea)
        moves = [x if x[-1] in ".!?" else x + "." for x in re.split(r"(?<=[.!?])\s+", idea)]
    else:
        moves = _moves(acts, saw)
    said = " ".join(moves).lower()
    start = [x for x in saw["poses"] if not (x == "looking over her shoulder" and "over her shoulder" in said) and not (x == "looking at the viewer" and "viewer" in said)]
    if saw["mood"]:
        start.append("with " + _a(saw["mood"]) + " expression")

    def who():
        more = "".join(", " + x for x in ["holding " + _a(saw["thing"]) + (f" in her {saw['side']} hand" if saw["side"] else "") if saw["thing"] else "", *start] if x)
        if not saw["stance"]:
            return "An adult woman" + (more + "," if more else "") + " comes to life."
        return "An adult woman is " + saw["stance"] + (" with her back to the viewer" if saw["back"] else "") + more + "."
    more = []
    if not re.search(r"\bblink|\bwink|closes her eyes|eyes closed", said):
        more.append("She breathes and blinks naturally.")
    along = [y for x, y in zip((saw["hair"], *saw["wear"]), (saw["hair_is"], *saw["wear_is"])) if x and not re.search(rf"\b{x.split()[-1]}\b", said)]
    if along:
        one = len(along) == 1 and not re.search("(braids|locks|tails|hair|ribbons|feathers|wings|earrings|sleeves)$", along[0].replace("long hair", "").replace("hair", "") or "x")
        more.append("Her " + _and(along) + (" sways and settles" if one else " sway and settle") + " a moment after each movement.")
    if saw["thing"] and not re.search(rf"\b{saw['thing']}\b", said):
        more.append(f"The {saw['thing']} " + ("swings gently with her." if SWING.search(saw["thing"]) else "tilts slightly and the drink moves." if POUR.search(saw["thing"]) else "follows the movement of her hand."))
    if loop and "start" not in said:
        more.append("At the end she returns to her first pose.")
    size = lambda x: len(" ".join(x).split())
    while start and size([who(), *moves, *more]) > room:  # the picture shows this already
        start.pop()
    while more and size([who(), *moves, *more]) > room:  # her own movement counts most
        more.pop(-2 if len(more) > 1 else -1)
    return " ".join([who(), *moves, *more])
