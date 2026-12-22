"""Writes the prompt for an animation the way AniSora learned them: a long, detailed description in plain sentences. First who is in the
picture and how they look, then what happens, step by step, then what moves along, and last the style, the camera and two scores.
The words come from the prompt the picture was made with, so nothing is guessed."""
import random
import re

MOST = 170  # words. The makers of AniSora: the model works better with long, detailed prompts
END = ("This is a 2D anime scene with clean line art and smooth, lively animation. The camera does not move. The background is one plain flat colour and stays the same, "
       "and the whole figure stays in view from head to toe. Only this one character is in the scene, and nothing new appears.")
NEAR = ("This is a 2D anime scene with clean line art. The camera does not move. A close-up of the face, sharply drawn, with clear and detailed eyes. The background is one plain flat colour and stays the same. Nothing new appears.")


def scores(text):
    """AniSora learned with these words; they come last. The motion score goes from 2 (calm) to 4 (wild). Above 3 things begin to appear that are not in the picture."""
    much = 3.0 if re.search(r"\b(danc|jump|run(s|ning)?\b|twirl|spin|fight|lung|bounc|kick|punch|skat|juggl)", text, re.I) else 2.5 if re.search(r"\b(sleep|breathes gently|stands still)", text, re.I) else 3.0
    return f"aesthetic score: 5.5. motion score: {much}. There is no text in the video."


HAIR = (("dreadlocks",) * 2, ("braided (?:hair )?bun|double bun|hair bun", "loose strands of hair"), ("braided ponytail", "braided ponytail"), ("braids?|braided hair|braided", "braid"), ("twintails|pigtails", "twintails"), ("ponytail",) * 2, ("hair bun|double bun", "loose strands of hair"), ("long hair", "long hair"), ("short hair|bob cut|bob", "hair"))
WEAR = (("cape|cloak", "cape"), ("trench coat|coat", "coat"), ("robe", "robe"), ("kimono", "kimono sleeves"), ("wide sleeves", "wide sleeves"), ("wedding dress|gown|dress", "dress"), ("skirt|miniskirt", "skirt"), ("scarf", "scarf"), ("veil", "veil"), ("shawl",) * 2, ("ribbons?", "ribbons"),
        ("apron",) * 2, ("feathers?|feather boa", "feathers"), ("tail",) * 2, ("wings", "wings"), ("earrings", "earrings"), ("open jacket|open shirt|jacket", "jacket"))
THINGS = ("magnifying glass|beaker|rifle|wine glass|cocktail glass|glass|lantern|mug|cup|teacup|goblet|book|notebook|clipboard|fan|umbrella|parasol|sword|katana|dagger|axe|hammer|spear|shield|staff|scepter|wand|quill|feather|flower|rose|bouquet|bottle|flask|"
          "phone|smartphone|camera|microphone|guitar|violin|flute|bag|handbag|basket|briefcase|candle|torch|sparkler|broom|wrench|shovel|watering can|paintbrush|palette|pen|map|letter|scroll|mirror|mask|skull|tray|ball|flag|rope|crossbow|crystal ball|orb|balloon|lollipop|ice cream|apple|trophy|megaphone|jar|box|newspaper")
SWING = re.compile("lantern|bag|handbag|basket|briefcase|flag|balloon|rope")
POUR = re.compile("glass|beaker|mug|cup|teacup|goblet|bottle|flask")
STANCE = (("squatting|crouching", "squatting"), ("kneeling|seiza|on one knee", "kneeling"), ("on (her )?(stomach|back|side)|lying( down| on .*)?", "lying down"), ("sitting|seated|crossed legs|stool|wariza|indian style", "sitting"), ("standing.*|contrapposto|walking|running", "standing"))

# word of a prompt -> what moves. b: body, f: face, s: the way she sits or stands, which the picture already shows
ACTS = [(re.compile(p, re.I), k, t) for p, k, t in (
    (r"waving|wave", "b", "raises one hand and waves"), (r"looking back|looking over shoulder", "b", "turns her head and looks back over her shoulder"), (r"profile|looking to the side", "b", "turns her face slowly towards the viewer and back"),
    (r"leaning forward", "b", "leans a little further forward and comes back"), (r"leaning (back|to the side|on .*)", "b", "leans and shifts her weight"), (r"twisted torso", "b", "turns her upper body slowly"),
    (r"standing on one leg", "b", "balances on one leg, her raised foot swaying"), (r"jumping", "b", "jumps up and lands softly"), (r"walking", "b", "walks on the spot with a steady step, arms swinging"), (r"running", "b", "runs on the spot, arms pumping"),
    (r"fighting stance", "b", "bounces lightly on her feet with her fists up"), (r"lunging", "b", "lunges forward and draws back"), (r"dancing", "b", "dances to the beat, moving her shoulders and arms"), (r"crossed arms|arms crossed", "b", "taps her fingers on her crossed arms"),
    (r"arms up|stretching.*", "b", "stretches her arms up and lets them sink"), (r"(spread|outstretched) arms|arms outstretched", "b", "moves her outstretched arms gently up and down"), (r"arms behind head", "b", "stretches and arches a little, her hands behind her head"), (r"hands? (in|through) (own )?hair", "b", "runs her fingers through her hair"),
    (r"hands? on (own )?hips?", "b", "shifts her weight from one hip to the other, her hand on her hip"), (r"hand on (own )?(cheek|chin)", "b", "tilts her head against her hand"), (r"finger to (mouth|lips)", "b", "taps a finger against her lips"), (r"salute|saluting", "b", "raises her hand in a crisp salute"),
    (r"blowing (a )?kiss", "b", "blows a kiss with one hand"), (r"v|peace sign", "b", "tilts her head and rocks her hand in a peace sign"), (r"pointing", "b", "pulls her pointing hand back and points ahead again"), (r"paw pose", "b", "makes playful paw movements with her hands"), (r"head rest", "b", "lifts her head from her hand and rests it there again"),
    (r"skating", "b", "glides from side to side"), (r"reading", "b", "reads and turns a page"), (r"singing", "b", "sings, moving with the melody"),
    (r"(light |gentle |soft |confident )?smile|smiling", "f", "her smile slowly widens"), (r"grin|happy|crazy smile|evil smile", "f", "she breaks into a broad grin"), (r"smirk|smug|seductive smile", "f", "one corner of her mouth rises in a smirk"), (r"laughing", "f", "she laughs, her shoulders shaking"),
    (r"one eye closed|wink(ing)?", "f", "she winks with one eye"), (r"closed eyes", "f", "she slowly opens and closes her eyes"), (r"curious|raised eyebrow", "f", "she tilts her head and raises an eyebrow"), (r"determined|serious|expressionless", "f", "her gaze sharpens"),
    (r"surprised", "f", "her eyes open wide in surprise"), (r"parted lips|open mouth", "f", "her lips move as if she speaks"), (r"tongue out", "f", "she sticks out her tongue playfully"), (r"pout(ing)?", "f", "she pouts"), (r"embarrassed|shy|blush(ing)?", "f", "she glances away shyly and back"), (r"sleepy|yawning", "f", "she yawns"))]
NOT_ACTS = re.compile(r"^(ring|earring|string|stocking|clothing|king|wing|evening|swing|thing|bouncing|pouring rain)s?\b", re.I)


# what suits the picture when its words do not say what happens. {t} is the thing in her hand
THING_MOVES = (("lantern|candle|torch|sparkler", ("slowly raises the {t} and follows its light with her eyes", "moves the {t} from one side to the other, its light flickering")),
               ("wine glass|cocktail glass|beaker|glass|mug|cup|teacup|goblet|flask|bottle", ("lifts the {t}, looks at it and lowers it again", "raises the {t} in a small toast to the viewer")),
               ("book|notebook|letter|scroll|map|newspaper|clipboard", ("glances down at the {t}, reads a line and looks up again", "holds the {t} closer, then lowers it")),
               ("sword|katana|dagger|axe|hammer|spear|staff|shield|crossbow|rifle", ("raises the {t} a little, turns it so the light runs along it and lowers it again", "tightens her grip on the {t} and straightens up")),
               ("fan", ("waves the {t} gently beside her face", "lifts the {t} to her chin and lowers it again")), ("umbrella|parasol", ("slowly turns the {t} in her hand", "tips the {t} back and looks up")),
               ("feather|flower|rose|bouquet", ("raises the {t} to her face and enjoys its scent", "turns the {t} between her fingers")), ("phone|smartphone|camera", ("raises the {t}, takes a picture and lowers it", "looks at the {t} and then at the viewer")),
               ("wand|scepter|crystal ball|orb|crystal", ("sweeps the {t} in a slow arc in front of her", "raises the {t} and watches it")), ("guitar|violin|flute", ("plays the {t}, her fingers moving quickly",)), ("microphone", ("sings into the {t}, swaying to the melody",)),
               (".*", ("turns the {t} in her hand and looks at it", "lifts the {t} a little and lowers it again")))
STANCE_MOVES = {"sitting": ("straightens her back and settles into her seat again", "leans forward a little, then sits back"), "lying down": ("lifts her head, looks around and settles again", "stretches slowly and relaxes"),
                "kneeling": ("rises a little and settles back on her knees", "straightens her back and turns her shoulders"), "squatting": ("rocks gently on her feet", "shifts her balance from one foot to the other"),
                "": ("shifts her weight from one foot to the other", "turns her upper body a little to one side and back", "rolls her shoulders back and lifts her chin", "tilts her head and leans a little towards the viewer")}
HAIR_MOVES = ("brushes a strand of hair out of her face", "shakes her hair back with a turn of her head")
WEAR_MOVES = (("cape|coat|robe", "turns her shoulders so that her {w} swings out"), ("dress|skirt|kimono sleeves", "sways her hips from side to side, her {w} swinging along"), ("jacket", "straightens her {w} with one hand"), ("scarf|shawl|veil", "adjusts her {w} with one hand"))
MOOD_FACE = {"confident": "a confident smile spreads across her face", "playful": "she winks playfully", "cheerful": "she laughs softly", "happy": "she laughs softly", "joyful": "she laughs softly", "gentle": "she smiles warmly", "calm": "she closes her eyes for a moment and opens them again", "relaxed": "she closes her eyes for a moment and opens them again",
             "serious": "her gaze sharpens", "determined": "her gaze sharpens", "mischievous": "one corner of her mouth rises in a smirk", "shy": "she glances away shyly and back", "curious": "she raises an eyebrow", "surprised": "her eyes open wide in surprise"}

COLOURS = "black|white|grey|gray|silver|red|crimson|pink|purple|violet|lavender|blue|navy|teal|turquoise|green|yellow|gold|golden|orange|brown|beige|cream|blonde|auburn"
KINDS = "long|short|light|dark|wavy|curly|straight|flowing|lace|leather|velvet|silk|sheer|plaid|striped|floral|wide|loose|tight|fitted|open|hooded|fur|knitted|pleated"
# tags for how she stands or sits at the start -> how the prompt says it
POSES = ((r"hands? on (?:own |her )?hips?", "a hand on her hip"), (r"crossed arms|arms crossed", "arms crossed"), (r"crossed legs|legs crossed", "legs crossed"), (r"arms up|raised arms|(?:spread|outstretched) arms|arms outstretched", "arms raised"), (r"leaning forward", "leaning forward"),
         (r"looking back|looking over (?:own |her )?shoulder", "looking over her shoulder"), (r"looking at viewer", "looking at the viewer"), (r"looking to the side", "looking to the side"))
MOODS = "confident|playful|cheerful|happy|gentle|calm|serious|mischievous|shy|determined|curious|surprised|joyful|relaxed"


def _kind(name, tags):
    """The colour and kind of a piece of clothing or of the hair, from the tags: "long yellow dress"."""
    if "strands" in name:
        return name
    last = name.split()[-1].rstrip("s")
    got = {x for t in tags if re.search(rf"\b{re.escape(last)}s?$", t, re.I) for x in re.findall(rf"\b(?:{COLOURS}|{KINDS})\b", t.lower())} | set(name.split()[:-1])
    order = [*KINDS.split("|"), *COLOURS.split("|")]  # long wavy white hair
    return " ".join([*sorted(got, key=lambda x: order.index(x) if x in order else 999), name.split()[-1]])


def _has(p, text):
    return re.search(rf"(?<![\w-])(?:{p})(?![\w-])", text, re.I)


def look(known=""):
    """What the tags say about the picture."""
    tags = [x.strip() for x in known.split(",") if x.strip()]
    stance = next((n for p, n in STANCE if any(re.fullmatch(p, x, re.I) for x in tags)), "")
    hair = next((n for p, n in HAIR if _has(p, known)), "")
    wear = []
    for p, n in WEAR:
        if _has(p, known) and n not in wear and not (n == "tail" and not any(re.search(r"(?<!pony)(?<!pig)\btail$", x, re.I) for x in tags)):
            wear.append(n)
    m = re.search(rf"\bholding (?:up )?(?:an? |the |her )?(?:[\w-]+ ){{0,2}}?({THINGS})\b", known, re.I)
    poses = [n for p, n in POSES if _has(p, known)]
    if "looking over her shoulder" in poses:
        poses = [x for x in poses if x not in ("looking at the viewer", "looking to the side")]
    mood = re.search(rf"\b({MOODS})\b", known, re.I)
    return {"hair_is": _kind(hair, tags) if hair else "", "wear_is": [_kind(x, tags) for x in wear[:3]], "poses": poses[:3], "mood": mood[1].lower() if mood else "", "stance": stance, "back": bool(_has("from behind|facing away", known)),
            "hair": hair, "wear": wear[:3], "thing": m[1].lower() if m else ""}


def _and(x):
    return x[0] if len(x) == 1 else ", ".join(x[:-1]) + " and " + x[-1]


def _a(x):
    return ("an " if x[0] in "aeiou" else "a ") + x


def _invent(saw, dice):
    """Movements that suit what is in the picture: the thing she holds, how she sits or stands, her hair and clothes. The best ones first."""
    out = []
    if saw["thing"]:
        out.append(dice.choice(next(m for p, m in THING_MOVES if re.fullmatch(p, saw["thing"]))).replace("{t}", saw["thing"]))
    if saw["back"] and "looking over her shoulder" not in saw["poses"]:
        out.append("turns her head and looks back over her shoulder")
    rest = [dice.choice(STANCE_MOVES.get(saw["stance"], STANCE_MOVES[""]))]
    for w in saw["wear"]:
        m = next((m for p, m in WEAR_MOVES if re.fullmatch(p, w)), None)
        if m and not (saw["stance"] not in ("", "standing") and "hips" in m) and not (saw["thing"] and "hand" in m):
            rest.append(m.replace("{w}", w))
            break
    if saw["hair"] and not saw["thing"]:
        rest.append(dice.choice(HAIR_MOVES))
    dice.shuffle(rest)
    return out + rest


def _moves(acts, saw, beats=2, dice=None):
    """The words of a prompt as movements in order, filled up with what suits the picture, and a change of the face."""
    dice = dice or random.Random(0)
    body, face = [], []
    for w in (x.strip() for x in acts):
        if any(re.fullmatch(p, w, re.I) for p, _ in STANCE) and not re.fullmatch("walking|running|standing on one leg", w, re.I):
            continue
        k, t = next(((k, t) for p, k, t in ACTS if p.fullmatch(w)), ("", ""))
        if k:
            to = body if k == "b" else face
            if t not in to:
                to.append(t)
        elif re.match(r"holding\b", w, re.I):
            continue  # the picture shows it
        elif re.match(r"\w{2,}ing\b", w, re.I) and not NOT_ACTS.match(w):
            body.insert(0, "is " + re.sub(r"\bown\b", "her", w))  # words of the person themself that say what happens: they count most
    if saw["back"]:
        body = [x for x in body if "towards the viewer" not in x]
    going = [x[3:] for x in body if x.startswith("is ")][:3]
    body = [x for x in body if not x.startswith("is ")]
    out = []
    if going:
        out.append("She is " + _and(going) + " in smooth, steady movements.")
    for x in [] if len(body) >= beats else _invent(saw, dice):  # what is there already counts first
        if len(body) + len(going) >= beats:
            break
        if not any(x.split()[0] == y.split()[0] for y in body):
            body.append(x)
    body = body[:max(0 if going else 1, beats - len(going))]
    if body:
        order = ["She"] if len(body) == 1 else ["First, she", "Then she", "After that, she"]
        if going:
            order = ["Meanwhile, she", "Then she", "After that, she"]
        out += [f"{a} {x}." for a, x in zip(order, body)]
    face = face[:2] or [MOOD_FACE.get(saw["mood"], "a soft smile spreads across her face")]
    if not saw["back"] or any("shoulder" in x for x in body):
        out.append(("Finally, " if len(body) > 1 else "As she does, ") + _and(face) + ".")
    return out


def write(idea="", acts=(), known="", loop=True, room=MOST, clothes=(), seconds=3, pick=0):
    """idea: what the person wrote; acts: or the words for expression and pose of a prompt. known: the tags the picture was made with. clothes: what the prompt says she wears.
    room: how many words it may be. pick: another number gives other movements for the same picture."""
    idea = " ".join(str(idea or "").split())
    if idea.lower().startswith(("an adult woman", "an adult man")):  # already written by this
        return idea
    saw = look(known)
    if idea and not re.search(r"\b(she|her|woman|he|his|man)\b", idea, re.I) and len(re.split(r"[,.;]", idea)[0].split()) <= 4:
        acts, idea = [x for x in re.split(r"[,.;]", idea) if x.strip()], ""
    if idea:
        if saw["stance"] not in ("", "standing"):
            idea = re.sub(r"\b(She) stands?( still)?\b", rf"\1 stays where she is", idea)
        moves = [x if x[-1] in ".!?" else x + "." for x in re.split(r"(?<=[.!?])\s+", idea)]
    else:
        moves = _moves(acts, saw, 1 if seconds <= 2 else 2 if seconds < 4 else 3, random.Random(f"{pick} {known}"))
    said = " ".join(moves).lower()
    start = [x for x in saw["poses"] if not (x == "looking over her shoulder" and "over her shoulder" in said) and not (x == "looking at the viewer" and "viewer" in said)]
    if saw["mood"]:
        start.append("with " + _a(saw["mood"]) + " expression")

    colour = re.search(rf"\b((?:{COLOURS}|blonde)) hair\b", known, re.I)
    hair = saw["hair_is"] or (saw["hair"] or "hair" if colour else "")
    if colour and not re.search(rf"\b({COLOURS})\b", hair, re.I):
        m = re.match(rf"((?:(?:{KINDS}) )*)(.*)", hair)  # long orange hair
        hair = m[1] + colour[1].lower() + " " + m[2]
    if "strands" in hair:
        hair = (colour[1].lower() + " " if colour else "") + "hair in a bun"
    going = re.search(r"(?:^|, )(running|walking|jumping|dancing|skating)(?=,|$)", known, re.I)
    if hair and not re.search(r"hair|bun|braid|tails?|locks", hair):
        hair += " hair"
    worn, kinds = [], set()  # "open coat" after "lab coat" says nothing new
    for x in clothes or saw["wear_is"]:
        kind = re.sub(r"s$", "", x.lower().split()[-1])
        if kind not in kinds and not re.search(r"sleeve", x, re.I):
            kinds.add(kind)
            worn.append(x.lower())
    plural = re.compile(r"(s|jeans|trousers|clothes|lingerie|underwear|jewelry|armor)$")
    worn = [x if plural.search(x) and not x.endswith("dress") else _a(x) for x in worn[:5]]
    looks = [x for x in ("with " + (_a(hair) if re.search(r"(tail|braid)$", hair) else hair) if hair else "", "wearing " + _and(worn) if worn else "") if x]

    def who():
        more = "".join(", " + x for x in ["holding " + _a(saw["thing"]) if saw["thing"] else "", *start] if x)
        lead = "An adult woman" + (" " + ", ".join(looks) + "," if looks else "")
        if not saw["stance"] and going:
            return lead + " is " + going[1].lower() + more + "."
        if not saw["stance"]:
            return (lead.rstrip(",") + more + ", comes to life.") if more or looks else lead + " comes to life."
        return lead + " is " + (going[1].lower() if going and saw["stance"] == "standing" else saw["stance"]) + (" with her back to the viewer" if saw["back"] else "") + more + "."
    more = []
    if not re.search(r"\bblink|\bwink|closes her eyes|eyes closed", said):
        more.append("She breathes calmly and blinks naturally.")
    along = [y for x, y in zip((saw["hair"], *saw["wear"]), (saw["hair_is"], *saw["wear_is"])) if x and not re.search(rf"\b{x.split()[-1]}\b", said)]
    if along:
        one = len(along) == 1 and not re.search("(strands of|braids|locks|tails|hair|ribbons|feathers|wings|earrings|sleeves)$", along[0].replace("long hair", "").replace("hair", "").strip() or "x")
        more.append("Her " + _and(along) + (" sways and settles" if one else " sway and settle") + " a moment after each movement.")
    if saw["thing"] and not re.search(rf"\b{saw['thing']}\b", said):
        more.append(f"The {saw['thing']} " + ("swings gently with her." if SWING.search(saw["thing"]) else "tilts slightly and what is in it moves." if POUR.search(saw["thing"]) else "follows the movement of her hand."))
    if loop and "start" not in said:
        more.append("At the end she returns to her first pose.")
    size = lambda x: len(" ".join(x).split())
    while (start or worn) and size([who(), *moves, *more]) > room:  # the picture shows this already
        if start:
            start.pop()
        else:
            worn.pop()
            looks = [x for x in looks if not x.startswith("wearing")] + (["wearing " + _and(worn)] if worn else [])
    while more and size([who(), *moves, *more]) > room:  # her own movement counts most
        more.pop(-2 if len(more) > 1 else -1)
    return " ".join([who(), *moves, *more])
