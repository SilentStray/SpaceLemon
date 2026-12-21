"""Clothes: telling them apart from pose and look, and using the first picture of a character in a theme as the guide for the next ones."""
import os
import re
import zlib

import numpy as np
from PIL import Image, ImageDraw

import face
import heads
import mix
import store
import style

G=(r"dress|gown|sundress|minidress|leotard|bodysuit|jumpsuit|catsuit|shirt|t-shirt|blouse|top|crop top|tank top|tube top|halterneck|sweater|hoodie|cardigan|turtleneck|jacket|coat|raincoat|overcoat|trench coat|blazer|vest|waistcoat|tailcoat|corset|bustier|bodice|"
   r"robe|robes|kimono|yukata|toga|chiton|tunic|poncho|cape|cloak|capelet|shawl|stole|sarong|apron|overalls|skirt|miniskirt|pants|trousers|jeans|shorts|leggings|yoga pants|hakama|loincloth|pelvic curtain|swimsuit|bikini|one-piece|wetsuit|uniform|costume|suit|armor|breastplate|chainmail|pauldrons?|gauntlets|greaves|"
   r"bra|panties|lingerie|negligee|nightgown|babydoll|chemise|pajamas|underwear|garter belt|garter straps|garters?|thong|fundoshi|sarashi|"
   r"socks|kneehighs|thighhighs|over-kneehighs|pantyhose|tights|stockings|bodystocking|boots|thigh boots|shoes|sneakers|sandals|heels|high heels|loafers|slippers|footwear|geta|flip-flops|stilettos|ice skates|roller skates|"
   r"gloves|elbow gloves|fingerless gloves|mittens|bracers|vambraces|sleeves|detached sleeves|long sleeves|short sleeves|arm warmers|armlets?|bracelets?|bangles?|wristbands?|cuffs|wrist cuffs|"
   r"hat|cap|beret|helmet|crown|tiara|circlet|hood|headdress|headband|hairband|headscarf|bandana|veil|tricorne|fedora|beanie|earmuffs|goggles|headset|headphones|hard hat|santa hat|witch hat|top hat|cowboy hat|visor cap|laurel crown|laurel wreath|head wreath|"
   r"choker|necklace|pendant|amulet|earrings?|jewelry|ring|rings|wedding ring|collar|neck bell|necktie|tie|bowtie|bow tie|neckerchief|ascot|scarf|brooch|belt|utility belt|sash|obi|suspenders|harness|"
   r"hair ribbon|hair bow|hair flower|hair ornament|hair stick|hairclip|hairpin|scrunchie|ribbon|epaulettes|badge|name tag|insignia|sunglasses|monocle|eyewear|glasses|mask|backpack|satchel|shoulder bag|handbag|holster|scabbard|quiver|tool belt|pouch|watch|wristwatch|shoulder armor|fur trim|gold trim|lace trim|frills|fishnets|striped|plaid|polka dot|floral print|animal print|leopard print|tropical print|camouflage")
VERB=re.compile(r"^(?:holding|adjusting|wearing|removing|tying|pulling|lifting|putting on|taking off|grabbing|tipping|untying|fixing|sewing|ironing|folding|polishing|polish|trying|twirling|spinning|playing|touching|throwing|waving|hand|hands|arm|arms|standing|sitting|looking|buttoning|unbuttoning|unzipping|zipping|shining|painting|washing|clutching|tossing|tugging|lacing|hanging|catching|kicking|dangling|hugging|raising|swinging|shaking|reading|carrying|balancing|drying|wringing|cleaning|stirring|drawing|licking|biting)\b",re.I)
WEAR=re.compile(r"^\(?(?:.*[ -])?(?:"+G+r")(?::[\d.]+)?\)?$|^(?:highleg|strapless|backless|sleeveless|off-shoulder|high-waist|lace-trimmed|fur-trimmed|see-through|latex|leather|denim|pleated|frilled|side slit|clothing cutout|cleavage cutout|open jacket|open coat|open shirt|open robe|tied shirt|taut shirt|off shoulder|rolled up sleeves|sleeves rolled up)\b.*$",re.I)
def is_wear(t): return bool(WEAR.match(t)) and not VERB.match(t)
# words about clothes that do not end in the name of a piece
ALSO = re.compile(r"^(?:topless male|jumpsuit around waist|hand wraps|(?:[\w-]+ )*(?:swim trunks|sunglasses|chaps)|(?:[\w-]+ )*(?:haori|parka|turban|jinbei|tabi|tuxedo|scrubs|tabard|cravat|headpiece|oven mitts|feather boa|ninja outfit|arm guards|jodhpurs)|goggles on head|eyewear on head|gas mask around neck|mask around neck|whistle around neck|towel around neck|dog tags|stethoscope|sportswear|knee pads|thigh strap|armband|lanyard|feather boa|shoulder spikes|neon trim|star print|"
                  r"(?:\w+ )?pantsuit|spacesuit|(?:silver|white|black|orange) spacesuit|(?:\w+ )*bathrobe|(?:chinese|egyptian|greek|tactical|winter|medieval|victorian|work|traditional) clothes|sweatband|high tops|bracer|tabi|flippers|bandeau|\w+ bandeau|hat feather|id card|headlamp|large bow|black bow)$", re.I)
NO_SHIRT = re.compile(r"^topless male$", re.I)  # counts as clothes, so that it stays with the outfit; not a thing somebody wears
BARE = re.compile(r"^(?:completely )?(?:nude|naked)$", re.I)
CHOSEN = "clothes.json"  # {"name|theme": the picture whose clothes are the guide}, for each library
WEIGHT = .75
ORDER = [*store.RATINGS]
TONE = re.compile(r"\b(?:aqua|black|blonde|blue|brown|green|gr[ea]y|orange|pink|purple|red|white|yellow|silver|gold|golden|violet|teal|turquoise|crimson|copper|burgundy|magenta|maroon|navy|olive|khaki|beige|tan|cream|ivory|bronze|brass|denim|blue jeans|fishnet|"
                  r"striped|plaid|polka dot|print|camouflage|rainbow|multicolored|leather|fur|rain|army|chainmail)\b", re.I)
PLAIN = re.compile(r"^(?:[\w-]+ )?(?:boots|shoes|sneakers|sandals|heels|loafers|slippers|footwear|gloves|mittens|scarf|beanie|hat|cap|beret|hood|cape|cloak|shirt|blouse|top|sweater|jacket|coat|vest|dress|gown|skirt|shorts|pants|trousers|leggings|apron|"
                   r"overalls|thighhighs|kneehighs|socks|pantyhose|tights|leotard|bodysuit|corset|robe|kimono|tunic|belt|sash|choker|hair ribbon|hairband|headband|bandana|neckerchief|necktie)$", re.I)
BASE, BRIGHT = ("black", "brown", "white", "grey"), ("red", "blue", "green", "purple", "yellow", "orange", "pink", "teal")


def colour(clothes, seed):
    """Pieces without a colour get one, always the same for this character and theme: otherwise every picture has another."""
    out = []
    for x in clothes:
        if PLAIN.match(x) and not TONE.search(x):
            pool = BASE if re.search(r"(?:boots|shoes|sneakers|sandals|heels|loafers|footwear|gloves|belt|choker|pantyhose|tights|thighhighs)$", x, re.I) else BASE + BRIGHT
            x = f"{pool[zlib.crc32(f'{seed}|{x}'.lower().encode()) % len(pool)]} {x}"
        out.append(x)
    return out


def parts(prompt):
    """(clothes, everything else)"""
    worn, rest = [], []
    for x in mix.tags(store.booru(prompt)):
        (worn if is_wear(mix.bare(x)) or ALSO.match(mix.bare(x)) else rest).append(x)
    return worn, rest


def dress(prompt, clothes):
    """The same prompt, in other clothes."""
    worn, rest = parts(prompt)
    if not clothes or any(BARE.match(x) for x in rest):
        return prompt
    return ", ".join([*rest, *clothes])


def alike(prompt, clothes):
    """False when the prompt asks for other clothes than those of the guide: then the guide stays out of the way."""
    worn, _ = parts(prompt)
    return bool(worn) and bool(clothes) and len({x.lower() for x in worn} & {x.lower() for x in clothes}) * 2 >= len(set(worn))


def may(guide, rating):
    """A picture guides its own rating and the ones after it, never a milder one."""
    if guide in (rating, "sfw"):
        return True
    return guide in ORDER and rating in ORDER and ORDER.index(guide) <= ORDER.index(rating)


def rank(rating):
    return ORDER.index(rating) if rating in ORDER else .5  # sfw can guide all others, so it goes first


def key(name, theme):
    return f"{store.slug(name).replace('_', ' ').lower()}|{theme}"


def choose(rel):
    """This picture is the guide for the clothes of this character in this theme. Again: back to the first one."""
    x = next((x for x in store.library() if x["f"] == rel), None)
    if not x:
        raise store.Problem("This picture is not in Characters any more.")
    if not parts(store.prompt_of(rel)["prompt"])[0] or store.prompt_of(rel)["source"] not in ("picture", "list"):
        raise store.Problem("The app does not know which clothes these are: this picture has no saved prompt with clothes in it.")
    saved, k = store.read_json(store.own(CHOSEN), {}), key(x["name"], x["theme"])
    on = saved.get(k) != rel
    if on:
        saved[k] = rel
    else:
        del saved[k]
    store.write_json(store.own(CHOSEN), saved)
    return on


def borrowed(j):
    """Wears a saved outfit, or the one of a reference picture: that says nothing about the automatic outfit of the theme."""
    return bool(j.get("garment") or (j.get("ref") or {}).get("use") in ("clothes", "both"))


def guides(name, theme, jobs, draft):
    """Pictures of this character in this theme, the first one in front: [{clothes, rating, path, f or job}]"""
    k, out = key(name, theme), []
    chosen = store.read_json(store.own(CHOSEN), {}).get(k)
    mine = sorted((x for x in store.library() if x["theme"] == theme and x["name"].lower() == k.split("|")[0]), key=lambda x: (x["f"] != chosen, x["t"]))
    for x in mine:
        p = store.prompt_of(x["f"])
        clothes = parts(p["prompt"])[0] if p["source"] in ("picture", "list") and (x["f"] == chosen or not p.get("borrowed")) else []
        if clothes:
            out.append({"clothes": clothes, "rating": x["rating"], "path": store.sticker_path(x["f"]), "f": x["f"], "job": "", "chosen": x["f"] == chosen})
    for j in sorted(jobs, key=lambda j: j["made"]):
        if j.get("kind") not in ("edit", "anim", "wear") and not borrowed(j) and j.get("theme") == theme and (j.get("title") or "").lower() == k.split("|")[0] and j["status"] in ("review", "done") and os.path.isfile(draft(j)):
            clothes = parts(j["prompt"])[0]
            if clothes:
                out.append({"clothes": clothes, "rating": j["rating"], "path": draft(j), "f": "", "job": j["id"], "chosen": False})
    return out


SHOE = re.compile(r"\b(?:boots|shoes|sneakers|sandals|heels|loafers|footwear|high tops)$", re.I)
FROCK = re.compile(r"\b(?:dress|gown|sundress|minidress|robe|robes|kimono|yukata)$", re.I)
LEGS, HATS = re.compile(r"\b(?:skirt|miniskirt|pants|trousers|jeans|shorts|leggings|hakama)$", re.I), re.compile(r"\b(?:hat|cap|beret|helmet|tricorne|fedora|beanie|hood)$", re.I)
VAGUE = re.compile(r"^(?:long|short|detached)? ?sleeves$|sleeves rolled up|rolled up sleeves|\b(?:uniform|costume|suit|jewelry|frills|collar|ribbon)$|cutout|cleavage|see-through|highleg|unworn|^open |^denim$", re.I)


def noun(x):
    """What kind of thing it is: brown boots and black footwear are the same."""
    x = mix.bare(x).lower()
    return "footwear" if SHOE.search(x) else "bottom" if LEGS.search(x) else "hat" if HATS.search(x) else "dress" if FROCK.search(x) else re.sub(r"(?<=[^s])s$", "", x.split()[-1]) if x else ""


def complete(words, seen, more=6):
    """The whole outfit, always in the same words, so that every picture of a story shows the same one.
    words: the clothes in the prompt. seen: what the reader finds in the picture, {tag: how sure}. It gives a colour to pieces without one, and adds what the prompt does not mention."""
    found = [x for x in sorted(seen, key=lambda x: -seen[x]) if is_wear(x) and not VAGUE.search(x)]
    hue = {}
    for x in found:
        c = TONE.match(x)
        if c:
            hue.setdefault(noun(x), (c[0], seen[x], x.split()[-1]))

    def hued(x):
        c, sure, of = hue.get(noun(x), ("", 0, ""))
        if not c or c.lower() in x.lower():
            return x
        if not TONE.search(x):
            return f"{c} {x}"
        return TONE.sub(c, x, 1) if sure >= .5 and TONE.match(x) and (noun(x) == "footwear" or x.split()[-1].lower() == of) else x  # the picture is what everybody sees, so its colour counts
    out = [hued(mix.bare(x)) for x in words]
    have, extra, said = {noun(x) for x in out}, {}, {w.rstrip("s") for x in out for w in x.lower().split()}
    if have & {"dress", "jumpsuit", "leotard"}:
        have.add("bottom")
    for x in found:
        n = noun(x)
        if n not in have and n not in said and seen[x] >= .6 and (n not in extra or len(extra[n].split()) < len(x.split())):
            extra[n] = x
    return out + [hued(x) for x in list(extra.values())[:more]]


def without(words, rating):
    """What somebody in this outfit does not wear, for the negative prompt: a skirt never becomes jeans in the next picture."""
    have, text, out = {noun(x) for x in words}, ", ".join(words).lower(), []
    if re.search(r"skirt|\bdress\b|gown", text) and not re.search(r"pants|jeans|shorts|trousers|leggings", text):
        out += ["pants", "jeans", "shorts"]
    elif re.search(r"pants|jeans|shorts|trousers|leggings", text) and "skirt" not in text and "dress" not in have:
        out += ["skirt", "dress"]
    if words and "hat" not in have and not re.search(r"crown|tiara|veil|headdress|helm|headband|goggles", text):
        out.append("hat")
    if rating == "sfw" and not re.search(r"cleavage|cutout|bikini|swimsuit|strapless|corset|low neck", text):
        out += ["(cleavage:1.15)", "unbuttoned", "open shirt"]
    return out


def scenic(im):
    """Does this picture have a background of its own? Not one that is cut out, or that stands on white."""
    im = im.convert("RGBA")
    im.thumbnail((400, 400))
    px = np.asarray(im).astype(int)
    rim = np.concatenate([px[:3].reshape(-1, 4), px[-3:].reshape(-1, 4), px[:, :3].reshape(-1, 4), px[:, -3:].reshape(-1, 4)])
    return bool((rim[:, 3] > 250).mean() > .98 and (rim[:, :3].min(-1) < 235).mean() > .5)


def picture(path, to, near=False):
    """The figure without the head, on white: only the clothes should be copied, not the face. near: only the upper half, for a picture that shows no more than that"""
    with Image.open(path) as im:
        im = im.convert("RGBA")
    if scenic(im):  # the background would be copied too; the words for the clothes still count
        return
    page = Image.new("RGBA", im.size, "white")
    page.alpha_composite(im)
    page = page.convert("RGB")
    page.thumbnail((1400, 1400))
    got, _ = heads.find(np.asarray(page))
    if got:
        x, y, side = got
        ImageDraw.Draw(page).ellipse((x - side * .42, y - side * .5, x + side * .42, y + side * .36), fill="white")
    box = page.convert("L").point(lambda v: 255 if v < 238 else 0).getbbox()
    if box:
        page = page.crop(box)
    if near:
        page = page.crop((0, 0, page.width, max(1, round(page.height * .52))))
    k = max(page.size)
    out = Image.new("RGB", (k, k), "white")
    out.paste(page, ((k - page.width) // 2, (k - page.height) // 2))
    out.resize((672, 672), Image.LANCZOS).save(to)


def file(j, folder, second=False):
    return os.path.join(folder, j["id"] + ("_clothes2.png" if second else "_clothes.png"))


def put(g, j, folder):
    """Adds the clothes to the first drawing, after the face."""
    if "13" not in g or not j.get("wear") or not os.path.isfile(file(j, folder)) or not face.ready(j["model"]) or not (j.get("garment") or alike(j["prompt"], j["wear"])):
        return
    g.setdefault("201", {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": face.MODEL}})
    g.setdefault("202", {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": face.READER}})
    g["220"] = {"class_type": "LoadImage", "inputs": {"image": j["id"] + "_clothes.png"}}
    g["221"] = {"class_type": "IPAdapterAdvanced", "inputs": {"model": g["13"]["inputs"]["model"], "ipadapter": ["201", 0], "image": ["220", 0], "clip_vision": ["202", 0],
                "weight": WEIGHT * style.ease(j.get("style")), "weight_type": "linear", "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0, "embeds_scaling": "V only"}}
    g["13"]["inputs"]["model"] = ["221", 0]
