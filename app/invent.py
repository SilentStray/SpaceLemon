"""New outfits: clothes, expression and pose put together for a theme and rating, instead of taken whole from one character.

The words come from the theme's own lists, so the result fits the theme. A theme without lists gets everyday clothes."""
import random
import re

import mix
import wear

FACE = re.compile(r"^(?:(?:[\w-]+ )?(?:smile|grin|smirk)|happy|smug|serious|determined|curious|parted lips|one eye closed|closed eyes|licking lips|biting own lip|raised eyebrow|tongue out|expressionless|laughing|surprised|blush|wink|pout|"
                  r"open mouth|closed mouth|frown|angry|sad|shy|embarrassed|excited|confident|:3|:d|;\))$", re.I)
STANCE = re.compile(r"^(?:from (?:behind|side|above|below)|looking (?:back|at viewer|to the side|up|down|away)|profile|three-quarter view|(?:leaning|sitting|standing|kneeling|walking|squatting|jumping|running|lunging|crouching|dancing|stretching|reclining|lying)(?: .*)?|"
                    r"(?:crossed|legs|knees|feet|arms|outstretched|spread|hands?|hugging own) ?.*|contrapposto|seiza|on (?:side|back|stomach|one knee)|indian style|twisted torso|fighting stance|finger to mouth|head rest|stool|salute|waving|doing a .*|kicking high|diving|paw pose)$", re.I)
ARMS = re.compile(r"\b(?:arms?|hands?|finger|head rest|waving|salute|hugging)\b", re.I)
BUSY = re.compile(r"^(?:doing a|diving|kicking high|jumping|dancing)", re.I)  # takes the whole body: no room for something in the hands
DOES = re.compile(r"^(?:\w+ing\b(?! (?:breasts|clothes))|salute|parasol|stripper pole)", re.I)
SLOTS = {"feet": re.compile(r"\b(?:boots|heels|sandals|sneakers|shoes|footwear|loafers|slippers|stilettos|geta|flip-flops|high tops)$", re.I),
         "neck": re.compile(r"\b(?:choker|necklace|pendant|amulet|scarf|earrings?|bracelets?|bangles?)$", re.I),
         "under": re.compile(r"\b(?:bra|panties|lingerie|thong|underwear|negligee|babydoll|chemise|bikini|swimsuit)$", re.I),
         "full": re.compile(r"\b(?:dress|gown|sundress|leotard|bodysuit|jumpsuit|catsuit|robes?|kimono|yukata|toga|uniform|costume|suit|spacesuit|pantsuit|overalls|tunic|wetsuit)$", re.I),
         "top": re.compile(r"\b(?:shirt|t-shirt|blouse|top|sweater|hoodie|cardigan|turtleneck|corset|bustier|vest|jacket|coat|blazer|breastplate|armor)$", re.I),
         "bottom": re.compile(r"\b(?:skirt|miniskirt|pants|trousers|jeans|shorts|leggings|hakama|loincloth|sarong)$", re.I)}
COLOURS = ("black", "white", "brown", "grey", "red", "blue", "green", "purple", "orange", "pink", "yellow")
DYED = re.compile(rf"^({'|'.join(COLOURS)}) (?!jeans\b)(?!.*\b(?:uniform|suit|costume|apron|cross)\b)", re.I)
EVERYDAY = [mix.tags(x) for x in (
    "smile, hand on own hip, standing, white shirt, blue jeans, sneakers, brown belt",
    "light smile, walking, looking back, grey sweater, black pants, brown boots, red scarf",
    "grin, leaning forward, hands on own hips, yellow sundress, sandals, sun hat",
    "happy, arms up, standing on one leg, green hoodie, grey shorts, white sneakers",
    "confident smile, crossed arms, standing, black leather jacket, white t-shirt, blue jeans, black boots",
    "gentle smile, sitting, crossed legs, blue cardigan, white blouse, brown long skirt, brown shoes",
    "curious, leaning to the side, finger to mouth, purple turtleneck, black pencil skirt, black pantyhose, high heels",
    "one eye closed, contrapposto, waving, orange t-shirt, denim overalls, white sneakers",
    "smirk, from side, looking at viewer, hand on own hip, red dress, black high heels, gold necklace",
    "serious, on one knee, arms on own knee, brown coat, grey sweater, black trousers, brown boots",
    "laughing, jumping, outstretched arms, pink sweater, white skirt, white sneakers",
    "parted lips, sitting, hugging own legs, striped shirt, blue shorts, socks, sneakers")]

EVERYDAY_MEN = [mix.tags(x) for x in (
    "smile, hands in pockets, standing, white shirt, blue jeans, brown belt, sneakers",
    "light smile, walking, looking to the side, grey sweater, black pants, brown boots, red scarf",
    "grin, crossed arms, standing, black leather jacket, white t-shirt, blue jeans, black boots",
    "confident smile, adjusting sleeves, standing, navy suit, white shirt, red necktie, black shoes",
    "happy, waving, standing, green hoodie, grey shorts, white sneakers",
    "serious, hand on own chin, standing, brown coat, black turtleneck, grey trousers, brown shoes",
    "laughing, hand on own head, sitting, crossed legs, plaid shirt, rolled up sleeves, khaki pants, brown boots",
    "smirk, leaning to the side, hand on own hip, black shirt, black vest, black trousers, silver necklace",
    "determined, fighting stance, clenched hand, red track jacket, black pants, white sneakers",
    "one eye closed, thumbs up, standing, orange t-shirt, denim overalls, work boots",
    "light smile, on one knee, arms on own knee, blue denim jacket, white t-shirt, black pants, sneakers",
    "curious, looking back, from side, beige trench coat, blue sweater, black trousers, brown shoes")]


def _slot(x):
    return next((k for k, r in SLOTS.items() if r.search(re.sub(r"[()]|:[\d.]+", "", x))), "")


class Row:
    """One outfit of the lists, taken apart."""
    def __init__(self, who, words):
        self.who, self.worn, self.face, self.stance, self.does, self.role, self.rest = who, [], [], [], [], [], []
        for i, x in enumerate(words):
            (self.worn if wear.is_wear(x) or wear.ALSO.match(x) else self.face if FACE.match(x) else self.stance if STANCE.match(x) else self.does if DOES.match(x) else self.role if not i else self.rest).append(x)
        self.pose = [x for x in words if x not in self.worn and x not in self.face and x not in self.role]  # everything that is neither clothes nor face
        self.covers = frozenset(_slot(x) for x in self.worn) & {"full", "top", "bottom", "under"}


def make(theme, rating, seed, man=False):
    """(whose role it is, the outfit). The same seed gives the same outfit, as long as the lists stay the same."""
    r, everyday = random.Random(f"{theme}|{rating}|{seed}"), EVERYDAY_MEN if man else EVERYDAY
    plain = rating == "sfw" or not mix.own_outfits(theme, rating, man)
    pool = [Row(n, mix.tags(x)) for n, x in mix.outfits(theme, rating, man).items()]
    more = [Row("", x) for x in everyday] if plain and len(pool) < 10 else []
    pool = pool or more or [Row("", x) for x in everyday]
    some = lambda rows, want: r.choice([x for x in rows if want(x)] or rows)
    if plain:  # clothes from one, pose from another; what the hands do fits the clothes
        a = some(pool, lambda x: x.covers)
        p = some(pool + more, lambda x: x.stance and x is not a)
        stance, does = list(p.stance), a.does[:1] if r.random() < .6 else []
        if does and any(BUSY.match(x) for x in stance):
            does = []
        if does:
            stance = [x for x in stance if not ARMS.search(x)]
        body, pose = a, [*does, *stance, *a.rest]
    else:  # these lists tie pose and clothing together: the pose stays whole, and only clothes that cover as much may change
        p = some(pool, lambda x: x.pose)
        a = some(pool, lambda x: x.covers == p.covers and x is not p) if p.covers else p
        if a.covers != p.covers or any(wear.BARE.match(x) for x in p.pose):
            a = p
        body, pose = a, p.pose
    worn = list(body.worn)
    for slot in ("feet", "neck"):  # shoes and jewellery of somebody else now and then
        mine, other = [x for x in worn if _slot(x) == slot], [x for x in r.choice(pool).worn if _slot(x) == slot]
        if other and (mine or slot == "neck" and plain) and r.random() < .5:
            worn = [x for x in worn if x not in mine] + other[:1]
    used = [m[1].lower() for x in pool for y in x.worn if (m := DYED.match(y))]
    new = {}
    for i, x in enumerate(worn):  # other colours, out of those the theme uses
        m = DYED.match(x)
        if m and used:
            c = new.setdefault(m[1].lower(), r.choice(used) if r.random() < .7 else m[1].lower())
            worn[i] = c + x[len(m[1]):]
    face = some(pool + more, lambda x: x.face).face[:1]
    return a.who, ", ".join(dict.fromkeys([*a.role, *face, *pose, *worn]))
