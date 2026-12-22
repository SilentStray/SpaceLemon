"""Prompts in pieces: how somebody looks, what they wear, their pose, what they do, and everything else.
The window shows lists of booru tags for each piece instead of a box to type in. Every tag can have an influence: (red hair:1.2)."""
import random
import re
from functools import lru_cache

import invent
import mix
import rules
import store
import wear

bare = mix.bare  # a tag without its influence
PARTS = ("look", "clothes", "pose", "actions", "special", "intimate")
INTIMATE = ("nsfw+", "nsfw++")
# Intimate details are about the body itself. What the clothes do, what shows through them or how something moves stays under special.
# Words that say what a part of the body is like: its size, shape, colour, hair or skin. Not what happens to it.
DESCRIBE = ("tiny|small|little|medium|large|big|huge|gigantic|enormous|long|short|thick|thin|wide|narrow|broad|full|plump|chubby|round|perky|pointy|saggy|sagging|"
            "flat|heavy|petite|curvy|slim|slender|toned|muscular|soft|firm|smooth|puffy|inverted|pink|dark|light|pale|brown|black|red|tan|tanned|freckled|"
            "hairy|excessive|bushy|trimmed|shaved|sparse|dense|natural|neat|messy|blonde|ginger|grey|gray|white")
BODILY = re.compile(r"^(?:(?:very |slightly )?(?:" + DESCRIBE + r")[ -])+(?P<part>breasts?|nipples?|areolae?|pubic hair|pubes|navel|belly|stomach|hips?|thighs?|butt|ass|buttocks|crotch|groin|pussy|vulva|labia|clitoris|"
                    r"penis|testicles|anus|skin|tan ?lines?|birthmarks?|moles?|freckles|abs|waist|body hair|armpit hair|armpits?)$", re.I)  # with a word that describes it: a part on its own says nothing
STATE = re.compile(r"\b(?:out|slip|peek|through|visible|exposed|lift(?:ed|ing)?|pull(?:ed|ing)?|aside|unbuttoned|unzipped|open|covered|bouncing|jiggle|bursting|grab\w*|squeez\w*|touch\w*|holding|press\w*|cleavage|outline)\b", re.I)


SAME_PART = {"ass": "butt", "buttocks": "butt", "pubes": "pubic hair", "stomach": "belly", "tanlines": "tan lines", "tan line": "tan lines", "areolae": "areola"}


def body_part(x):
    """Which part of the body an intimate detail is about, so that one part is not described twice."""
    m = BODILY.match(bare(x))
    if not m:
        return ""
    p = m["part"].lower()
    p = SAME_PART.get(p, p)
    return SAME_PART.get(p, p if p.endswith(("ss", "is", "abs")) or p in ("tan lines", "body hair", "pubic hair", "armpit hair") else p.rstrip("s"))


def _anywhere(x):
    return bodily(x)


rules.KEEP_ANYWHERE = lambda x: _anywhere(x)


def bodily(x):
    """Is this tag a detail of the body, for the intimate details?"""
    x = bare(x)
    return bool(BODILY.match(x)) and not STATE.search(x) and not wear.is_wear(x)  # ratings with a piece of their own for what the rating shows of the body: R and 18+
WHO = ("adult woman", "adult man", "adult female", "adult male", "male focus")  # the app puts these in by itself
HAIR = re.compile(r"(?:^bald$|\b(?:aqua|black|blonde|blue|brown|green|gr[ea]y|orange|pink|purple|red|white|silver|multicolored|two-tone|gradient|streaked|split-color)\b.*\bhair$)", re.I)
EYES = re.compile(r"(?:\beyes$|^heterochromia$)", re.I)
COLOURS = "black hair|brown hair|blonde hair|red hair|orange hair|pink hair|purple hair|blue hair|light blue hair|aqua hair|green hair|grey hair|white hair|multicolored hair|two-tone hair|gradient hair|streaked hair"
# (key, name, only one at a time, for women, for men)
LOOKS = (
    ("hair", "Hair colour", True, COLOURS, COLOURS + "|bald"),
    ("length", "Hair length", True, "short hair|medium hair|long hair|very long hair", "very short hair|short hair|medium hair|long hair"),
    ("style", "Hairstyle", False, "straight hair|wavy hair|curly hair|messy hair|ponytail|high ponytail|low ponytail|side ponytail|twintails|low twintails|braid|single braid|twin braids|side braid|crown braid|hair bun|double bun|bob cut|pixie cut|hime cut|wolf cut|"
     "undercut|half updo|twin drills|ahoge|sidelocks|afro|dreadlocks", "straight hair|wavy hair|curly hair|messy hair|spiked hair|hair slicked back|undercut|sidecut|buzz cut|mohawk|pompadour|low ponytail|ponytail|topknot|dreadlocks|afro|ahoge|sidelocks"),
    ("fringe", "Fringe", True, *["blunt bangs|swept bangs|parted bangs|crossed bangs|asymmetrical bangs|hair between eyes|hair over one eye"] * 2),
    ("eyes", "Eye colour", True, *["brown eyes|blue eyes|green eyes|grey eyes|yellow eyes|orange eyes|red eyes|pink eyes|purple eyes|aqua eyes|black eyes|heterochromia"] * 2),
    ("skin", "Skin", True, *["pale skin|fair skin|tan|dark skin|very dark skin|blue skin|green skin|grey skin|red skin|purple skin"] * 2),
    ("build", "Build", False, "toned|muscular female|abs|curvy|plump|tall female|mature female|narrow waist|wide hips|thick thighs|long legs|small breasts|medium breasts|large breasts|huge breasts|gigantic breasts",
     "toned male|muscular male|abs|plump|tall|broad shoulders|large pectorals|mature male|old man"),
    ("beard", "Beard", True, "", "stubble|beard|full beard|long beard|goatee|mustache|sideburns"),
    ("face", "Face", False, *["freckles|mole under eye|mole under mouth|scar on cheek|scar across eye|thick eyebrows|long eyelashes|eyeliner|tsurime|tareme|facial mark|glasses|round eyewear|eyepatch"] * 2),
    ("marks", "Body marks", False, *["tattoo|arm tattoo|back tattoo|body freckles|scar on arm|mechanical arms|prosthetic arm"] * 2),
    ("being", "Ears, horns, wings and tails", False, *["pointy ears|long pointy ears|cat ears|fox ears|wolf ears|rabbit ears|dog ears|horse ears|cow ears|demon horns|dragon horns|curled horns|antlers|fangs|cat tail|fox tail|wolf tail|demon tail|dragon tail|"
                                                         "angel wings|demon wings|dragon wings|fairy wings|bat wings|halo|scales"] * 2))
POSES = (("poses", "Body", "standing|standing on one leg|leaning forward|leaning back|leaning to the side|contrapposto|walking|running|jumping|sitting|crossed legs|indian style|seiza|kneeling|on one knee|squatting|lying|on back|on side|on stomach|stretching|fighting stance"),
         ("arms", "Hands and arms", "hand on own hip|hands on own hips|crossed arms|arms up|arms behind back|arms behind head|outstretched arms|hand on own chin|hand on own cheek|hand in own hair|hands in pockets|own hands together|finger to mouth|waving|salute|v|thumbs up|pointing"),
         ("views", "View", "looking at viewer|looking back|looking to the side|looking up|looking down|from side|from behind|from above|from below|profile"),
         ("faces", "Expression", "smile|light smile|grin|smirk|laughing|open mouth|parted lips|one eye closed|closed eyes|blush|shy|embarrassed|surprised|serious|determined|smug|pout|frown|angry|sad|expressionless|tongue out"))
ACTIONS = (("", "Hold something", "holding flower|holding bouquet|holding book|holding cup|holding drink|holding phone|holding umbrella|holding bag|holding food|holding fruit|holding fan|holding gift|holding lantern|holding sword|holding staff|holding bow \\(weapon\\)|holding shield|holding microphone|holding camera"),
           ("", "Every day", "reading|writing|drinking|eating|cooking|cleaning|sleeping|shopping|gardening|bathing|selfie"),
           ("", "Music and art", "singing|dancing|playing guitar|playing piano|playing instrument|painting \\(action\\)|drawing \\(action\\)|taking picture"),
           ("", "Sport and adventure", "exercising|swimming|surfing|skateboarding|ice skating|riding bicycle|climbing|fishing|fighting|aiming|casting spell|flying|playing games|playing sports"),
           ("", "Friendly", "blowing kiss|beckoning|hugging object|hugging doll|adjusting eyewear|adjusting hair|playing with own hair"))
SPECIAL = (("", "Effects", "sparkle|glowing|light particles|petals|falling petals|falling leaves|snowflakes|bubble|fire|lightning|water drop|smoke|wind|wind lift|heart|star \\(symbol\\)|musical note|magic circle|aura|shiny skin|wet"),
           ("", "Animals beside them", "cat|dog|bird|rabbit|fox|horse|owl|snake|butterfly|dragon"),
           ("", "Drawing style", "pastel colors|limited palette|monochrome|sepia|sketch|lineart|flat color|watercolor \\(medium\\)|retro artstyle|1980s \\(style\\)|1990s \\(style\\)|art nouveau"),
           ("", "Light", "backlighting|sunlight|dappled sunlight"))
CLOTHES = (("", "Tops", "shirt|t-shirt|blouse|tank top|crop top|sweater|turtleneck|hoodie|corset"), ("", "Over it", "jacket|leather jacket|denim jacket|coat|trench coat|cardigan|vest|cloak|cape"),
           ("", "Bottoms", "jeans|pants|leggings|shorts|denim shorts|skirt|pleated skirt|long skirt|miniskirt"), ("", "Whole outfits", "dress|sundress|evening gown|kimono|jumpsuit|overalls|suit|armor|swimsuit"),
           ("", "Shoes and socks", "boots|thigh boots|sneakers|high heels|sandals|socks|kneehighs|thighhighs|pantyhose"), ("", "Hats and hair", "hat|witch hat|straw hat|baseball cap|beret|beanie|hood|crown|hairband|hair ribbon|hair flower"),
           ("", "Extras", "gloves|fingerless gloves|scarf|necktie|choker|necklace|earrings|bracelet|belt|sunglasses|backpack"))
FROM = {"poses": "pose", "arms": "pose", "views": "pose", "faces": "pose", "actions": "actions", "roles": "special", "props": "special", "details": "special",
        "outfits": "clothes", "tops": "clothes", "bottoms": "clothes", "shoes": "clothes", "extras": "clothes", "clothes": "clothes"}


def words(text):
    return [x for x in mix.tags(store.booru(re.sub(r"[|\r\n]+", ",", str(text or ""))))]


def _listed(groups):
    return {x for g in groups for x in g[-1].split("|")}


KNOWN = {**dict.fromkeys(_listed(SPECIAL), "special"), **dict.fromkeys(_listed(ACTIONS), "actions"), **dict.fromkeys(_listed(POSES), "pose"),
         **{x: "look" for g in LOOKS for t in g[3:] for x in t.split("|") if x}}


def sort(x, own=None):
    """Which piece a tag belongs to. own: {word: piece} from the prompt editor."""
    x = bare(x)
    low = x.lower()
    if low in WHO or mix.LOOK.match(x) or mix.BODY.match(x):
        return "look"
    if (wear.is_wear(x) or wear.ALSO.match(x) or wear.BARE.match(x)) and not invent.BUSY_WITH.match(x):  # making a coral necklace is something to do
        return "clothes"
    if own and (got := own.get(rules.same(x))):
        return got
    if low in KNOWN:
        return KNOWN[low]
    if rules.VIEW.match(x) or invent.FACE.match(x) or invent.STANCE.match(x):
        return "pose"
    return "actions" if invent.DOES.match(x) else "special"


# What fits two boxes, whichever one somebody types it in
MOVES = {"running", "walking", "jumping", "stretching", "waving", "pointing", "salute", "crying", "sleeping", "laughing", "fighting stance", "leaning", "kneeling", "sitting"}
SEEN = re.compile(r"\b(?:pose|shot|portrait|close-up|upper body|full body|lower body|pov|dutch angle|foreshortening|tears|makeup smile)$", re.I)


def allowed(part, x, own=None):
    """May this tag be typed or chosen in this box? every, vary: the boxes of Multi, where pose and actions have none of their own."""
    x = bare(x)
    k, low = sort(x, own), x.lower()
    if part == "look":
        return k == "look"
    body = bodily(x)
    if part == "intimate":
        return body
    first = re.split(r" (?:with|of|and|in|on|under|over) ", x)[0]  # "neon jacket with lights" is a jacket
    worn = k == "clothes" or k in ("special", "look") and (sort(first) == "clothes" or any(r.search(first) for _, r in AT))
    if part == "clothes":
        return worn
    if part in ("pose", "actions"):
        return part in (k, sort(x)) or low in MOVES or part == "pose" and bool(SEEN.search(x))
    if part == "vary" and worn:
        return True
    return not body and not worn and k in (("special", "intimate") if part == "extras" else ("special", "pose", "actions"))


def home(x, own=None):
    """The box where a tag belongs."""
    k = sort(x, own)
    return k if k in ("look", "pose", "actions") else next((p for p in ("clothes", "intimate") if allowed(p, x, own)), "extras")


def sift(part, text, theme="", rating=""):
    """What was typed in a box: the tags that fit there, and where the others belong."""
    own = _own(theme, rating)
    names = [x for x in words(text) if not store.YOUNG.search(x)]
    good = [x for x in names if allowed(part, x, own)]
    return {"names": good, "home": {x: home(x, own) for x in names if x not in good}}


# Where a piece of clothing goes. Two pieces for the same place don't go together; a whole outfit takes the place of a top and a bottom
AT = tuple((k, re.compile(rf"\b(?:{w})$", re.I)) for k, w in (
    ("feet", "boots|heels|sandals|sneakers|shoes|footwear|loafers|slippers|stilettos|geta|flip-flops|high tops"),
    ("legs", "socks|kneehighs|thighhighs|pantyhose|tights|stockings"),
    ("under", "bra|panties|lingerie|thong|underwear|negligee|babydoll|chemise"),
    ("over", "jacket|coat|raincoat|blazer|cardigan|cape|cloak|capelet|poncho|parka|vest|waistcoat|haori|shawl"),
    ("full", "dress|gown|sundress|minidress|leotard|bodysuit|jumpsuit|catsuit|robes?|kimono|yukata|toga|uniform|costume|suit|spacesuit|pantsuit|overalls|wetsuit|bikini|swimsuit|armor"),
    ("top", "shirt|t-shirt|blouse|top|sweater|hoodie|turtleneck|corset|bustier|breastplate|tunic|halterneck|bandeau"),
    ("bottom", "skirt|miniskirt|pants|trousers|jeans|shorts|leggings|hakama|loincloth|sarong|swim trunks"),
    ("head", "hat|cap|beret|helmet|crown|tiara|circlet|hood|beanie|headdress|headscarf|bandana|fedora|tricorne|turban"),
    ("hands", "gloves|mittens|gauntlets"), ("neck", "choker|necklace|pendant|amulet"), ("throat", "scarf|necktie|bowtie|tie|ascot|neckerchief"), ("waist", "belt|sash|obi"), ("ears", "earrings?"), ("eyes", "goggles|sunglasses|glasses|eyewear")))
OUT = {"full": {"full", "top", "bottom", "under"}, "top": {"top", "full"}, "bottom": {"bottom", "full"}}


def place(x):
    """Where it is worn; what has no place of its own only goes with itself."""
    x = re.sub(r" \\\(.*", "", bare(x)).lower()
    return next((k for k, r in AT if r.search(x)), rules.same(x))


def put_on(text, mine, theme="", rating="", man=False):
    """The clothes that somebody chose, together with those of the theme: a chosen piece takes the place of what the
    prompt has there, and everything else stays."""
    mine = words(mine)
    if not mine:
        return text
    at, had = {place(x) for x in mine}, words(text)
    gone = at.union(*(OUT.get(k, ()) for k in at))
    names = {rules.same(bare(x)) for x in mine}
    is_worn = lambda x: sort(x) == "clothes" and not wear.BARE.match(bare(x))
    left = [x for x in had if rules.same(bare(x)) not in names and not (is_worn(x) and place(x) in gone) and not (at & set(OUT) and wear.BARE.match(bare(x)))]
    more = []
    if any(is_worn(x) and place(x) == "full" for x in had) and theme in store.themes() and rating in store.ratings():
        for a, b, k in (("top", "bottom", "bottoms"), ("bottom", "top", "tops")):  # the theme had one piece, such as a dress: now the other half is missing
            if a in at and b not in at and "full" not in at:
                d = rules.Draw(theme, rating, "|".join(sorted(names)), man)
                more = wear.colour(d.pick(d.theme[k], need=True, want=lambda x: place(x) == b and not store.YOUNG.search(x)), "|".join(sorted(names)))
    return ", ".join([*left, *more, *mine])


def there(mine, text):
    """Which of these tags are in the prompt, whatever their influence is."""
    had = {rules.same(bare(x)) for x in words(text)}
    return [x for x in words(mine) if rules.same(bare(x)) in had]


def with_extras(text, mine):
    """The prompt with the extra details of the person behind it. One that is in it already gets the influence they gave it."""
    mine = list({rules.same(bare(x)): x for x in words(mine)}.values())
    names = {rules.same(bare(x)) for x in mine}
    return ", ".join([*(x for x in words(text) if rules.same(bare(x)) not in names), *mine])


def _own(theme, rating):
    out = {}
    for kind, name in (("theme", theme), ("rating", rating)):
        if name and name in (store.themes() if kind == "theme" else store.ratings()):
            for man in (False, True):
                for k, g in rules.rules(kind, name, man).items():
                    if k in FROM:
                        out.update({rules.same(x): "intimate" if k == "details" and kind == "rating" and name in INTIMATE and bodily(x) else FROM[k] for x in g["terms"]})
    return out


def always(theme, rating):
    """The words that the theme and rating put into every picture (the Always column in Prompts). They need no box in Create."""
    out = set()
    for kind, name in (("theme", theme), ("rating", rating)):
        if name and name in (store.themes() if kind == "theme" else store.ratings()):
            for man in (False, True):
                out |= {rules.same(bare(x)) for g in rules.rules(kind, name, man).values() for x, v in g["terms"].items() if v == rules.ALWAYS}
    return out


def cut(text, theme="", rating="", garment="", name=""):
    """A whole prompt in pieces. garment: the words of a saved outfit, which belong to the clothes whatever they say."""
    own, worn, out = _own(theme, rating), {x.lower() for x in words(garment)}, {k: [] for k in (*PARTS, "always")}
    sure = always(theme, rating)
    for x in words(text):
        if x.lower() not in ("{name}", name.lower()) and bare(x).lower() not in WHO:
            k = "clothes" if x.lower() in worn else "always" if rules.same(bare(x)) in sure else sort(x, own)
            if x not in out[k]:
                out[k].append(x)
    return out


def groups(theme, rating, man):
    """The lists to choose from, for each piece."""
    got = {"look": [{"key": k, "name": n, "one": one, "tags": t.split("|")} for k, n, one, *both in LOOKS if (t := both[bool(man)])]}
    later = rating == "+"  # a new character: the intimate details of R and 18+, kept for later
    sets = [(name, rules.for_rating(x, rating if rating != "+" else rules.ABOVE[0], man) if kind == "theme" else rules.fitting(theme, x, man)) for kind, x, name in (("theme", theme, "theme"), *((("rating", r, "rating") for r in INTIMATE if r in store.ratings()) if later else [("rating", rating, "rating")])) if x]
    def some(key):
        rows = [(v, x) for _, s in sets for x, v in s.get(key, {"terms": {}})["terms"].items() if v > 0]
        return list(dict.fromkeys(x for _, x in sorted(rows, key=lambda r: -r[0])))
    got["pose"] = [{"key": k, "name": n, "one": k != "poses", "tags": list(dict.fromkeys([*some(k), *t.split("|")]))} for k, n, t in POSES]
    plain = lambda rows: [{"key": "", "name": n, "one": False, "tags": t.split("|")} for _, n, t in rows]
    def fits(key, name, keep=lambda x: True):
        tags = [x for x in some(key) if keep(x)]
        return [{"key": key, "name": name, "one": False, "tags": tags}] if tags else []
    got["actions"] = fits("actions", "Fits the theme and rating") + plain(ACTIONS)
    close = rating in INTIMATE or later  # what the rating shows has a piece of its own
    got["special"] = fits("roles", "Role in this theme") + fits("props", "Details of this theme", lambda x: not store.PLACE.match(x)) + fits("details", "What this rating shows", lambda x: not (close and bodily(x))) + plain(SPECIAL)
    got["intimate"] = fits("details", "Body details of this rating", bodily) if close else []
    got["clothes"] = [g for key, name in (("outfits", "Whole outfits of this theme"), ("tops", "Tops of this theme"), ("bottoms", "Bottoms of this theme"), ("shoes", "Shoes of this theme"), ("extras", "Extras of this theme"))
                      for g in fits(key, name, lambda x: sort(x) == "clothes")] + plain(CLOTHES)
    own = _own(theme, rating)
    for part, rows in got.items():
        for g in rows:
            g["tags"] = [x for x in g["tags"] if not store.YOUNG.search(x) and (part != "special" or allowed("extras", x, own))]
        got[part] = [g for g in rows if g["tags"]]
    return got


MOST = {"pose": rules.POSES, "actions": 3, "special": 6, "intimate": 6}  # tags from one press of the random button. Nobody can do more than three things at once
# which lists the tags of a piece come from, in this order, until there are enough
ORDER = {"pose": rules.STANCE, "actions": ("actions",) * 3, "special": ("props", "roles", "details", "props", "details", "props"), "intimate": ("details",) * 6}
ONCE = ("poses", "views", "roles")  # a second one works against the first
EYES = re.compile(r"\b(?:eyes?|eyebrows?|blush|wink|tears?|tongue|biting)\b", re.I)
# What the body is like belongs to the look. A random tag does not add fins, a tail or a snake body to somebody
# who was made without them: only a tag the person chose does.
BODY = re.compile(r"\b(?:fins?|wings?|tails?|horns?|halo|scales|tentacles?|feathers|fur|paws?|hooves|claws|gills|extra (?:arms|eyes)|one eye|third eye|"
                  r"cyclops|gorgon|medusa|harpy|phoenix|sphinx|titan|giant(?:ess)?|centaur|lamia|naga|mermaid|merfolk|slime girl|kitsune|fox|wolf|cat|dragon(?:ess)?|"
                  r"animal ears|\w+ ears|beastkin \w+|monster girl|snake hair|multiple arms)\b", re.I)
BOTH_ARMS = re.compile(r"\b(?:arms|hands|hugging|clasped|stretching|waving|salute)\b", re.I)
SPARE = "wind|sparkle|light particles|petals|falling petals|bubble|heart|musical note|sunlight|backlighting"  # goes with every theme


def _within(a, b):
    """nun and traditional nun: one says what the other says"""
    a, b = (f" {rules.same(bare(x))} " for x in (a, b))
    return a in b or b in a


def _beside(k, x, got):
    """Can this tag stand beside the ones that were drawn before? got: [(list, tag)]"""
    same = [y for g, y in got if g == k]
    if k == "faces":  # one for the mood and one for the eyes, not two smiles
        return all(bool(EYES.search(x)) != bool(EYES.search(y)) for y in same)
    if k == "arms":  # two only when each needs one hand
        return not same or not any(BOTH_ARMS.search(y) for y in (x, *same))
    return True


def draw(part, theme, rating, man, now="", others="", seed=None, many=None):
    """Tags for one piece at random, from the words of this theme and rating in the Prompts tab: what is used
    often comes up often, what is never used does not. They fit the other tags of the prompt, and differ from now.
    many: how many there should be; there can be fewer when the lists are short."""
    if part not in ("pose", "actions", "special", "intimate"):
        raise store.Problem("There is nothing to draw at random here.")
    if rating == "+":  # a new character: the intimate details of R and 18+, kept for later
        rating = random.choice([r for r in INTIMATE if r in store.ratings()] or ["-"])
    if part == "intimate" and rating not in INTIMATE:
        raise store.Problem("Intimate details are only for R and 18+.")
    if theme not in store.themes() or rating not in store.ratings():
        raise store.Problem("Choose a theme and a rating first.")
    d = rules.Draw(theme, rating, random.random() if seed is None else seed, bool(man))
    d.have += [rules.same(bare(x)) for x in words(others)]
    old = {rules.same(bare(x)) for x in words(now)}
    good = lambda x: rules.same(bare(x)) != rules.same(theme) and (part != "special" or rules.worn_with(x, others)) and not store.YOUNG.search(x) and not wear.BARE.match(x) and not BODY.search(x) and sort(x, own) == part
    own, got_ = _own(theme, rating), []

    def one(*groups, most=1, name=""):
        """From the first of these groups that has something. A group that is never used stays out."""
        groups = [g for g in groups if g and g["on"] and any(g["terms"].values())]
        if len(groups) > 1 and d.r.random() >= d.likely(groups[0]):
            groups.reverse()
        for g in groups:
            new = lambda x: good(x) and x not in [y for _, y in got_] and (not many or _beside(name, x, got_)) and not (body_part(x) and body_part(x) in {body_part(y) for _, y in got_}) and not any(_within(x, y) for _, y in got_)
            for want in (lambda x: new(x) and rules.same(x) not in old, new):  # something else than now, if there is
                if got := d.pick(g, most, need=True, want=want):
                    got_.extend((name, x) for x in got)
                    return got
        return []
    if man:  # the lists for men are short: what anybody can do or hold in this theme goes too
        hers = rules.rules("theme", theme, False)
        for k in ("actions", "props"):
            more = {x: v for x, v in hers[k]["terms"].items() if v and not store.NOT_HIS.match(x)}
            d.theme = {**d.theme, k: {**d.theme[k], "terms": {**more, **d.theme[k]["terms"]}}}
    both = lambda k: (d.rating.get(k), d.theme.get(k))
    if many or part == "pose":
        many = max(1, min(MOST[part], int(many or MOST[part])))
        order = ("poses", *d.r.sample(["faces", "views", "arms"], 3)) if part == "pose" else ORDER[part]  # the pose first, then one of the others
        for k in order * 2:  # the second time round for what another list did not have
            most = 1 if k in ONCE else 2 if k == "details" and part == "special" else MOST[part]  # special attributes are mostly of the theme: what the rating shows is at most two of them
            if len(got_) < many and sum(g == k for g, _ in got_) < most:
                one(*both(k), name=k)
        got = [x for _, x in got_][:many]
    elif part == "actions":
        got = one(*both("actions"))
    elif part == "intimate":
        got = one(d.rating.get("details"), most=2)
    else:  # something of the rating and something of the theme
        got = one(d.rating.get("details"), most=2) + one(*d.r.sample([d.theme["props"], d.theme["roles"]], 2))
    if not got:
        raise store.Problem("This theme and rating have no words for this. Add some in the Prompts tab.")
    return list(dict.fromkeys(map(d.heavy, got)))


def only_bodily(text):
    """The tags that may be intimate details: they describe a part of the body."""
    return list(dict.fromkeys(x for x in words(text) if bodily(x) and not store.YOUNG.search(x)))


def born(theme, man, rating="+"):
    """Intimate details for a new character, at random. They are saved with the character and go into R and 18+. rating: what the first picture has."""
    try:
        return ", ".join(dict.fromkeys(bare(x) for x in draw("intimate", theme, rating if rating in INTIMATE else "+", man, many=store.settings()["tags"].get("intimate") or 2)))
    except store.Problem:  # no words for it, or no ratings above PG
        return ""


@lru_cache(maxsize=1)
def _sorted():
    return {t: sort(t) for t, _, _ in store._tags() if not store.YOUNG.search(t)}


def find(part, q, limit=40):
    """Booru tags that fit one box, the most used first."""
    of, out = _sorted(), []
    for x in store.tags(q, 10 ** 6):
        if x["tag"] in of and allowed(part, x["tag"]):
            out.append(x)
            if len(out) == limit:
                break
    return out


# ---------------------------------------------------------------- how a saved character looks does not change any more
def locked(name):
    """Is there a saved picture of this character, in any library?"""
    return bool(str(name or "").strip()) and store.pictured(name)


def check_look(look):
    """A new character needs at least hair and eyes."""
    have = [bare(x) for x in words(look)]
    if not any(HAIR.search(x) for x in have) or not any(EYES.search(x) and mix.LOOK.match(x) for x in have):
        raise store.Problem("Choose at least a hair colour and an eye colour, or press Random look.")


def look(text):
    """The look in a prompt, with the words that say who it is."""
    return ", ".join(x for x in words(text) if bare(x).lower() in WHO or sort(x) == "look")


def _group(x):
    x = bare(x).lower()
    return next((g[0] for g in LOOKS if any(x in t.split("|") for t in g[3:])), "hair" if HAIR.search(x) else "eyes" if EYES.search(x) else x)


ONE = {g[0] for g in LOOKS if g[2]}  # groups that take a single tag, such as hair colour


def toned(look, before=""):
    """The look of a new character always has a skin tone: the one they had before, or one at random."""
    had = next((x for x in words(before) if _group(x) == "skin"), "")
    return mix.toned(look, had or random.choice(("pale skin", "fair skin", "tan", "dark skin")))


def complete(chosen, man):
    """One of several new characters: what was chosen for all of them, and the rest at random."""
    mine, rest = [x for x in words(chosen) if bare(x).lower() not in WHO], words(store.choose(store.LOOK_MAN if man else store.LOOK))
    last = {_group(x): x for x in mine if _group(x) in ONE}  # two hair colours for all of them: the last one counts
    mine = [x for x in mine if _group(x) not in ONE or last[_group(x)] is x]
    have = {_group(x) for x in mine}
    return toned(", ".join([*(x for x in rest if bare(x).lower() in WHO), *mine, *(x for x in rest if bare(x).lower() not in WHO and _group(x) not in have)]))


def spread(chosen, names, man, r=random):
    """Several new characters, with the chosen tags shared out among them. Tags of one group take turns,
    such as red, blonde and black hair; each character gets one tag of every group that was chosen.
    A group with a single tag goes to everybody. Everything else is random."""
    by = {}
    for x in words(chosen):
        if bare(x).lower() not in WHO:
            by.setdefault(_group(x), []).append(x)
    deal = {}
    for g, tags in by.items():
        order = []
        while len(order) < len(names):  # each tag once before any comes back, in a random order
            s = tags[:]
            r.shuffle(s)
            order += s
        deal[g] = order
    return {n: complete(", ".join(deal[g][i] for g in deal), man) for i, n in enumerate(names)}


SHARED = (("hair", 3), ("eyes", 3), ("build", 2))  # how many tags of each group are shared out


def together(share, man, now=""):
    """Random tags for the look of several new characters. same: three things they have in common.
    spread: a few hair colours, eye colours and builds, to share out. Something else than now, if there is."""
    old, many, got = {bare(x).lower() for x in words(now)}, share == "spread", {}
    for i in range(400):
        if many and all(len(got.get(g, [])) >= n for g, n in SHARED):
            break
        look_ = [x for x in words(store.choose(store.LOOK_MAN if man else store.LOOK)) if bare(x).lower() not in WHO and x != "mature female"]  # every woman gets that one
        if not many:
            got = random.sample(list({_group(x): x for x in look_}.values()), 3)
            if i > 20 or not old & {x.lower() for x in got}:
                return got
            continue
        for x in look_:
            row, most = got.setdefault(_group(x), []), dict(SHARED).get(_group(x), 0)
            if len(row) < most and x not in row and (i > 300 or x.lower() not in old):
                row.append(x)
    return [x for g, _ in SHARED for x in got.get(g, [])]


def _look_set(j):
    return {bare(x).lower() if not mix.WEIGHT.search(x) else x.strip().lower() for x in words(j.get("look") or look(j.get("prompt") or "")) if bare(x).lower() not in WHO}


def rivals(j, jobs):
    """Pictures of a new character that are not saved and have another look than j. Once j is finished
    and saved, that look is fixed, so they could never be saved. A character with saved pictures has none:
    the server already holds every picture of them to that look."""
    if j.get("kind") or j.get("whole") or j.get("old") or not j.get("title") or locked(j["title"]):
        return []
    mine, name = _look_set(j), j["title"].strip().lower()
    return [x["id"] for x in jobs if x is not j and not x.get("kind") and not x.get("whole") and not x.get("old")
            and (x.get("title") or "").strip().lower() == name and _look_set(x) != mine]


def hold(prompt, look):
    """The prompt with exactly this look: tags that would change it are taken out."""
    c, keep = cut(prompt), [x for x in words(look)]
    more = [x for x in c["look"] if bare(x).lower() not in {bare(y).lower() for y in keep} and any(k.search(bare(x)) for k in mix.TRAITS.values()) and not any(k.search(bare(x)) and k.search(bare(y)) for k in mix.TRAITS.values() for y in keep)]
    rest = [x for x in words(prompt) if bare(x).lower() not in WHO and sort(x) != "look"]
    return mix.join(", ".join(keep + more), ", ".join(rest))
