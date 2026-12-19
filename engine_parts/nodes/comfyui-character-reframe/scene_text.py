"""Turn an image caption into a background-only outpaint prompt (pure Python, unit-testable).

The caption describes the whole picture, person included. Anything about the person must not reach the
outpaint prompt, or the sampler paints a second person into the padding. So we keep:
  * sentences / tags with no person words, and
  * location phrases ("on a grey couch", "in a modern living room") pulled out of person sentences.
"""
import re

PERSON_WORDS = r"""
woman women man men girl girls boy boys lady ladies person people persons model models female male
figure subject individual someone she her hers herself he him his himself they them their
body face faces head hair hairs eye eyes eyebrow eyebrows smile smiles smiling grin lips mouth teeth
nose cheek cheeks chin neck shoulder shoulders arm arms hand hands finger fingers fingernails nail nails
leg legs thigh thighs knee knees foot feet toe toes hip hips waist stomach belly navel back skin
breast breasts chest cleavage nipple nipples areola areolae butt buttocks ass anus pussy vagina vulva
clitoris labia pubic penis genitals crotch nude naked topless bottomless uncensored nsfw sexy seductive
wearing wears worn dressed outfit clothes clothing shirt blouse top dress skirt jeans pants shorts
bikini swimsuit lingerie bra panties underwear stockings heels shoes boots sneakers sock socks jacket
coat sweater hoodie hat necklace earrings jewelry bracelet makeup lipstick tattoo tattoos
posing pose poses sitting standing lying kneeling looking gaze expression blonde brunette redhead
solo 1girl 1boy 2girls portrait selfie
"""
_PERSON = set(PERSON_WORDS.split())
_WORD = re.compile(r"[a-z0-9']+")

_LEAD_IN = re.compile(
    r"^(?:in )?(?:the|this) (?:image|photo|photograph|picture|scene|shot)"
    r"(?: is| shows| depicts| features| captures| appears to be| has)*(?: of)?\s*", re.I)
_LOCATION = re.compile(
    r"\b(?:in front of|on top of|next to|in|on|at|inside|outside|against|near|beside|by|under|behind|"
    r"beneath|along|across|over)\s+(?:an?|the)\s+([a-z0-9 \-']+?)"
    r"(?=\s*[,.;:]|\s+(?:with|while|and|wearing|who|that|which|as|where|looking|holding|"
    r"is|are|was|were|stands|sits|has|have|by|in|on|near|beside|under|behind|along|across|over|inside)\b|$)", re.I)
_RELATIVE_TO_PERSON = re.compile(
    r"^(?:behind|beside|next to|around|near|in front of|to the (?:left|right) of) (?:her|him|them|the (?:woman|man|girl|person))"
    r"(?:\s+(?:is|are|stands|stand|sits|there is|there are))?\s*,?\s*", re.I)
_CLAUSE_SPLIT = re.compile(r"\s*(?:,\s*and\s+|;\s*|,\s+(?=(?:an?|the|there|while)\b)|\s+while\s+)", re.I)
_STOP_PHRASE = {"camera", "viewer", "foreground", "center", "centre", "frame", "image", "picture", "photo",
                "left", "right", "middle", "side", "bottom", "top"}


# where things are IN THE PICTURE - meaningless (and harmful) for the padding; stripped, rest of the text kept
_LAYOUT_PHRASE = re.compile(
    r"\b(?:in|on|at|to|towards?) the (?:far )?(?:left|right|center|centre|middle|top|bottom)(?: side| edge| corner)?"
    r"(?: of the (?:image|picture|frame|scene|photo))?|\bin the (?:background|foreground|distance)\b|"
    r"\bfrom an? [a-z\- ]*?(?:camera )?angle\b|\b(?:of|in) the (?:image|picture|frame|photo)\b", re.I)
# the thing the person sits / lies ON belongs to the portrait; naming it makes every window paint another one
_SEATS = {"log", "logs", "couch", "sofa", "bed", "chair", "bench", "rock", "rocks", "stool", "table", "desk", "swing",
          "ledge", "railing", "stump", "boulder", "pier", "dock", "towel", "blanket", "lap", "armchair", "cushion",
          "pillow", "pillows", "counter", "car", "motorcycle", "horse", "throne", "branch", "fence", "step", "steps"}


def _has_person(text):
    return any(w in _PERSON for w in _WORD.findall(text.lower()))


def _clean(text):
    text = _LEAD_IN.sub("", text.strip())
    text = re.sub(r"\s+", " ", text).strip(" ,.;:")
    return text[:1].lower() + text[1:] if text else text


def _is_tag_list(caption):
    return caption.count(",") >= 3 and len(re.findall(r"[.!?](?:\s|$)", caption)) <= 1


def extract_scene(caption):
    """Background/setting description from a caption, with everything about the person removed."""
    caption = (caption or "").strip()
    if not caption:
        return ""
    caption = _LAYOUT_PHRASE.sub("", caption)
    caption = re.sub(r"\b(an?|the) ([a-z\-]+), ([a-z\-]+)", r"\1 \2 \3", caption)   # "a lush, green forest"
    keep = []
    if _is_tag_list(caption):
        for tag in caption.split(","):
            tag = re.sub(r"[()\[\]{}]|:\d+(\.\d+)?", "", tag).strip()
            if tag and not _has_person(tag) and tag.lower() not in _SEATS:
                keep.append(tag.lower())
    else:
        clauses = []
        for sent in re.split(r"(?<=[.!?])\s+", caption):
            clauses += [c.strip(" .!?") for c in _CLAUSE_SPLIT.split(sent) if c and c.strip(" .!?")]
        for clause in clauses:
            if _has_person(clause):
                # "Behind her is a large window ..." -> "a large window ..."
                stripped = _RELATIVE_TO_PERSON.sub("", clause)
                if stripped != clause and stripped and not _has_person(stripped):
                    clause = stripped
            if not _has_person(clause):
                keep.append(_clean(clause))
                continue
            for m in _LOCATION.finditer(clause):
                full = m.group(0).strip()
                noun = m.group(1).strip().lower()
                if _has_person(full) or noun.split()[-1] in _STOP_PHRASE:
                    continue
                if full.lower().startswith("on ") and noun.split()[-1] in _SEATS:
                    continue
                keep.append(full.lower())
    seen, out = set(), []
    for k in keep:
        k = k.strip(" ,.;:")
        if k and k not in seen:
            seen.add(k); out.append(k)
    return ", ".join(out)


MODES = ["auto + scenery prompt", "auto only", "scenery prompt only"]


def build_prompt(scene, scenery, mode, extra_tags):
    """Combine inferred scene, the user's scenery prompt and quality tags according to mode."""
    scene, scenery, extra = (scene or "").strip(), (scenery or "").strip(), (extra_tags or "").strip()
    if mode == "scenery prompt only":
        parts = [scenery]
    elif mode == "auto only":
        parts = [scene or scenery]           # fall back to scenery if the caption gave nothing usable
    else:
        parts = [scenery, scene]
    parts.append(extra)
    return ", ".join(p.strip(" ,") for p in parts if p and p.strip(" ,"))
