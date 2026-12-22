"""Looks at a picture and thinks up what the character does next, as the text for an animation. The model is Qwen3-VL 4B, and it is optional."""
import json
import os
import re

from PIL import Image

import animate
import store

MODELS = {"qwen3vl_4b_fp8_scaled.safetensors": "Qwen3-VL 4B", "qwen3-vl-4b-heretic_int8.safetensors": "Qwen3-VL 4B Heretic, without refusals"}  # the first one that is here is used, unless another is chosen
PLACES = ("vision", "")  # below models/text_encoders
STANDARD = {"sfw": "Keep it friendly and suitable for everyone. The clothes stay on.", "nsfw": "Flirty and playful: winks, blown kisses, teasing looks and poses. The clothes stay on.",
            "nsfw+": "Sensual and teasing, for adults: slow, confident movements that show off the body. The clothes stay as they are in the drawing.",
            "nsfw++": "Openly seductive, for adults only: slow, inviting movements and an intense look at the viewer. The clothes stay as they are in the drawing.",
            "": "The clothes stay as they are in the drawing."}  # what may happen, for each rating. Can be changed in Advanced
STILL = "The mouth hardly moves: it keeps the shape it has in the drawing. No talking, singing, laughing, shouting or wide grin. Feelings show in the eyes, the eyebrows, the head and the body."
MOST = 600  # length of the answer
# Two steps. In one go the model mostly describes what it sees; asked only for actions, it has to think of some.
# It writes down what is there first, so that the actions are made of that and not of things it imagines.
CHOOSE = """This is an anime illustration of one adult character. It becomes a simple {seconds} second clip: a fun little extra that brings the picture to life. The viewer should think: of course, that is what they were about to do.

First look closely: how the character is posed, what each hand does, what they hold or touch, who or what is with them, and what mood the face shows.
Known about the picture: {known}

Then think of three small things the character could do from exactly this pose, in this mood. Rules for each one:
- It is one simple, clear movement of the hands, the arms, the head or the upper body, of the kind seen in anime: playful, charming or cool, as it suits this character.
- It uses the pose and the things that are in the picture. Nothing else exists: no new objects, people, places, enemies, magic or effects.
- The character stays where they are, and still holds what they hold.
- It can be seen in a small thumbnail: a hand, an arm or the head clearly changes its place. Good: twirls what she holds, spins it round once, taps it on her shoulder, tips her hat, flicks her hair back, leans in and winks, puts a hand on her hip, waves, pets the animal, turns a page. Too little: shifts her weight, changes her stance, looks, breathes, blinks, only smiles.
Say 'she' for a woman and 'he' for a man.

{rules}

Answer with JSON only:
{{"pose": "", "hands": "what each hand holds or does", "with": "other things or animals in the picture, or nothing", "mood": "", "actions": ["6 to 16 words, begins with She or He", "a different one", "another different one"]}}"""
WRITE = """This anime illustration is the first frame of a simple {seconds} second clip. This is all that happens:
{action}

What is in the picture: {seen}

Describe the movement for the animator in short, plain sentences. It starts from exactly the pose in the picture. Say which hand or part of the body moves and where to. Only use what is in the picture. Do not describe looks, clothes, colours or the background, and add no second action.
- main: the movement, one or two sentences
- end: how it ends and what the eyes and face show, one sentence
- follow: what sways along a little, such as hair, clothes or an animal that reacts, one sentence

{rules}

Answer with JSON only, whole sentences that begin with She, He, Her or His:
{{"main": "", "end": "", "follow": ""}}"""


def here():
    """{file: the name the engine knows it by} of the models that are here. Another Qwen3-VL that was put beside them counts too."""
    root, out = os.path.join(store.ENGINE, "models", "text_encoders"), {}
    for d in PLACES:
        for x in sorted(os.listdir(os.path.join(root, d))) if os.path.isdir(os.path.join(root, d)) else []:
            if re.fullmatch(r"qwen_?3[-_]?vl.*\.safetensors", x, re.I):
                out.setdefault(x, os.path.join(d, x))
    return dict(sorted(out.items(), key=lambda x: list(MODELS).index(x[0]) if x[0] in MODELS else len(MODELS)))


def model():
    """The name the engine knows it by, or None when there is none."""
    have = here()
    return have.get(store.settings().get("look_model")) or next(iter(have.values()), None)


def rule(rating):
    own = store.settings().get("ideas") or {}
    return own.get(rating) or STANDARD.get(rating) or STANDARD[""]


def own_rule(rating):
    """The person wrote what may happen for this rating."""
    return bool((store.settings().get("ideas") or {}).get(rating))


def info():
    use = os.path.basename(model() or "")
    return {"use": use, "models": [{"file": x, "name": MODELS.get(x, x.rsplit(".", 1)[0])} for x in here()], "rules": {r: rule(r) for r in store.known()}, "standard": {r: STANDARD.get(r, STANDARD[""]) for r in store.known()}}


def keep(r):
    """r: use (a file), rules {rating: text}. An empty text is the one that came with the app."""
    if r.get("use"):
        if r["use"] not in here():
            raise store.Problem("This model is not here any more.")
        store.save_settings(look_model=r["use"])
    if r.get("rules"):
        own = dict(store.settings().get("ideas") or {})
        for k, v in r["rules"].items():
            text = " ".join(str(v or "").split())[:3000]
            if k not in store.known():
                raise store.Problem("Choose one of the ratings.")
            if store.YOUNG.search(store.booru(text)):
                raise store.Problem("The text has a word for a child or teenager. These characters are adults only, so take it out.")
            own.pop(k, None)
            if text and text != STANDARD.get(k, STANDARD[""]):
                own[k] = text
        store.save_settings(ideas=own)
    return info()


def rules(f, r):
    rating = animate.rated(f, r)
    told = rule(rating)
    more = [f"The person who ordered the shot says what kind of action it has to be. Follow this before everything else: {told}" if own_rule(rating) else f"The kind of clip, which decides the mood and the action: {told}", STILL if r.get("mouth") else "",
            "At the end the character is back in exactly the pose of the drawing." if r.get("loop") else ""]
    return "\n".join(x for x in more if x)


def choose(f, r):
    """The question for the first step: what could happen?"""
    return CHOOSE.format(seconds=f"{animate._seconds(r):g}", known=looks(f), rules=rules(f, r))


def write(f, r, action, seen=""):
    """The question for the second step: how does this action look?"""
    return WRITE.format(seconds=f"{animate._seconds(r):g}", rules=rules(f, r), action=animate.check(action), seen=seen or looks(f))


def looks(f):
    """Who is in the picture, from its prompt. The model does not have to spend words on it."""
    return animate.suggest(f, {"auto": "own", "seconds": 3}).split(". ")[0].rstrip(".") + "."


def graph(f, question, name, folder, seed):
    """The work for the engine. name: the file for the picture in its input folder"""
    with Image.open(animate.picture(f)) as im:
        im = im.convert("RGBA")
        page = Image.new("RGBA", im.size, "white")
        page.alpha_composite(im)
    page.thumbnail((1024, 1024))
    page.convert("RGB").save(os.path.join(folder, name), compress_level=1)
    how = {"sampling_mode": "on", **{"sampling_mode." + k: v for k, v in {"temperature": .8, "top_k": 40, "top_p": .95, "min_p": 0.0, "repetition_penalty": 1.0, "seed": seed}.items()}}
    return {"1": {"class_type": "CLIPLoader", "inputs": {"clip_name": model(), "type": "stable_diffusion"}}, "2": {"class_type": "LoadImage", "inputs": {"image": name}},
            "3": {"class_type": "TextGenerate", "inputs": {"clip": ["1", 0], "image": ["2", 0], "prompt": question, "max_length": MOST, **how}},
            "4": {"class_type": "PreviewAny", "inputs": {"source": ["3", 0]}}}


def _fields(answer, *names):
    try:
        got = json.loads(answer[answer.index("{"):answer.rindex("}") + 1])
    except ValueError:  # a quote or a bracket is missing: the sentences before it are still there
        got = {k: m[1] for k in names if (m := re.search(rf'"{k}"\s*:\s*"((?:[^"\\]|\\.)*)', answer))}
    return got if isinstance(got, dict) else {}


def _plain(x):
    x = " ".join(x) if isinstance(x, list) else x
    return " ".join(str(x or "").replace("\u2019", "'").replace("\\", "").split())


NOTHING = "No idea came out of it this time. Press New idea again."


def actions(answer):
    """The first step -> (what is in the picture, [actions])"""
    names = ("pose", "hands", "with", "mood")
    got = _fields(answer, *names)
    found = got.get("actions")
    if not isinstance(found, list):
        m = re.search(r'"actions"\s*:\s*\[(.*)', answer, re.S)
        found = re.findall(r'"((?:[^"\\]|\\.)*)"', m[1]) if m else []
    found = [x for x in map(_plain, found) if len(x) > 12 and not store.YOUNG.search(store.booru(x))]
    found = [x for x in found if not re.search(r"\b(subtly|barely|shifts? (her|his) (weight|stance)|breathes)\b", x, re.I)] or found  # hardly anything to see
    if not found:
        raise store.Problem(NOTHING)
    seen = " ".join(f"{k.capitalize()}: {_plain(got[k])[:200].rstrip('.')}." for k in names if got.get(k))
    return "" if store.YOUNG.search(store.booru(seen)) else seen, found


def written(answer, who):
    """The second step -> the prompt"""
    got = _fields(answer, "main", "end", "follow")
    lines = [x if x[-1] in ".!" else x + "." for x in (_plain(got.get(k)) for k in ("main", "end", "follow")) if x]
    if len(" ".join(lines)) < 40:
        raise store.Problem(NOTHING)
    return animate.check(" ".join([who, *lines]))
