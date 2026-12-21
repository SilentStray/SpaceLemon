"""Outfits taken apart into clothes, expression, pose and what somebody does, and everyday clothes for themes without lists.

rules.py puts new outfits together from the parts."""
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


BUSY_WITH = re.compile(r"^(?!clothing)\w+ing (?:an?|the|two|three|some|behind|with|at|on) ", re.I)  # 'hammering a gold ring' is something to do, not jewellery


class Row:
    """One outfit of the lists, taken apart."""
    def __init__(self, who, words):
        self.who, self.worn, self.face, self.stance, self.does, self.role, self.rest = who, [], [], [], [], [], []
        for i, x in enumerate(words):
            (self.does if BUSY_WITH.match(x) and not STANCE.match(x) else self.worn if wear.is_wear(x) or wear.ALSO.match(x) else self.face if FACE.match(x) else self.stance if STANCE.match(x) else self.does if DOES.match(x) else self.role if not i else self.rest).append(x)
        self.pose = [x for x in words if x not in self.worn and x not in self.face and x not in self.role]  # everything that is neither clothes nor face
        self.covers = frozenset(_slot(x) for x in self.worn) & {"full", "top", "bottom", "under"}
