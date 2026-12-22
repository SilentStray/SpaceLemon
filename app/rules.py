"""The rules of themes and ratings: which words may be used in a prompt, and how often.

A character says how somebody looks. A theme says what they wear and do. A rating says how much is shown.
Every word of a theme or rating is in a group (tops, shoes, poses ...) and has a frequency: never, rarely, normal, regularly or always,
and an impact: how strongly it works in the picture, as in (red boots:1.2). How many words of a group are used follows from the words
themselves: a group with only rare words is seldom there. A character has one pair of shoes and one pose, so such words take turns.

Rules that nobody edited are worked out from the prompt lists, so new lists count at once. Edited ones are text files in prompts/rules."""
import os
import random
import re
import shutil
import time
from collections import Counter
from functools import lru_cache

import invent
import mix
import store
import wear

LEVELS = ("never", "rarely", "normal", "regularly", "always")
WEIGHT = (0, 1, 3, 9, 0)
SHARE = (0, .03, .12, .45, 1)  # in which part of the pictures a word is meant to be. Rarely can be less in a group with many rare words
FULL = .8  # when the words of a group for one word add up to this, there is always one
CAPS = {"extras": 4, "colours": 3, "props": 2, "world": 3, "details": 12}  # the most words at a time; the other groups have one
STANCE = ("poses", "views", "faces", "arms")  # together these say how somebody stands and looks:
POSES = 2  # so many of them in one picture. More work against each other. What is under Always comes on top
CHANCE = (0, .15, .45, .75, 1)  # only for files of an older version, where a group had a frequency too
NEVER, RARELY, NORMAL, REGULARLY, ALWAYS = range(5)
GROUPS = {
    "theme": (("world", "World and style", "The feel of the theme. Words under Always are in every picture."),
              ("roles", "Roles", "Who the character is in this theme, such as knight or pirate."),
              ("outfits", "Whole outfits", "One piece that covers the body, such as a dress or a uniform. Takes the place of a top and a bottom."),
              ("tops", "Tops", "Shirts, jackets, armor for the upper body."),
              ("bottoms", "Bottoms", "Skirts, trousers, shorts."),
              ("shoes", "Shoes", "What they wear on their feet."),
              ("extras", "Accessories", "Hats, gloves, jewellery, belts, stockings."),
              ("colours", "Colours", "Given to clothes that have no colour of their own."),
              ("actions", "Actions", "What the character is doing in this theme."),
              ("poses", "Poses", "How the body stands, sits or lies."),
              ("arms", "Hands and arms", "Used when the action leaves the hands free."),
              ("views", "View", "Where we look from, and where the character looks."),
              ("faces", "Expressions", "The mood on the face."),
              ("props", "Other details", "Anything else that belongs to the theme.")),
    "rating": (("details", "What is shown", "How the body and the clothes show. The character's own build stays with the character."),
               ("actions", "Actions", "Takes the place of the theme's action when one is picked."),
               ("poses", "Poses", "Takes the place of the theme's pose when one is picked."),
               ("arms", "Hands and arms", "Takes the place of the theme's when one is picked."),
               ("views", "View", "Takes the place of the theme's when one is picked."),
               ("faces", "Expressions", "Takes the place of the theme's when one is picked."))}
VIEW = re.compile(r"^(?:from |looking |profile|three-quarter view)", re.I)
HEAD = re.compile(r"\s*-{2,}\s*([A-Za-z ]+?)\s*-{2,}\s*")


def same(x):
    """A word without its weight and without a colour that the app may change."""
    x = re.sub(r"^\(+|(?::[\d.]+)?\)+$", "", x.strip()).strip().lower() if x.strip().startswith("(") else x.strip().lower()
    m = invent.DYED.match(x)
    rest = x[len(m[1]) + 1:] if m else x
    return rest if m and wear.PLAIN.match(rest) else x


# ---------------------------------------------------------------- what the lists say
class Table:
    """All outfits of one rating, for women or men: what is in them, and which words go together."""
    def __init__(self, rating, man):
        d, self.rows, self.at = mix.data(), [], {}
        for (theme, g), scenes in d.scenes.items():
            for n, x in scenes.items() if g == rating else ():
                if bool(d.people.get(mix.base(n), {}).get("man")) == man:
                    row = invent.Row(n, mix.tags(x))
                    row.theme = theme
                    self.rows.append(row)
                    for w in {same(y) for y in mix.tags(x)}:
                        self.at.setdefault(w, set()).add(len(self.rows) - 1)
        self.seen = {}

    def fit(self, a, b):
        """How well two words go together: below 1 when the lists keep them apart."""
        k = (a, b) if a < b else (b, a)
        if k not in self.seen:
            x, y = self.at.get(a, ()), self.at.get(b, ())
            hope = len(x) * len(y) / max(1, len(self.rows))
            self.seen[k] = 1.0 if hope < 1 or a == b else (len(x & y) + .2) / (hope + .2)
        return self.seen[k]


_tables = {}


def table(rating, man):
    d = mix.data()
    if _tables.get("of") is not d:
        _tables.clear()
        _tables["of"] = d
    k = rating, bool(man)
    if k not in _tables:
        _tables[k] = Table(*k)
    return _tables[k]


def _heavy(x):
    """(red boots:1.2) -> ("red boots", 1.2)"""
    m = re.fullmatch(r"\(([^():]+):(\d*\.?\d+)\)", x.strip())
    return (m[1].strip(), float(m[2])) if m else (x.strip(), 1.0)


def weigh(x, v):
    return x if abs(v - 1) < .001 or not v else f"({x}:{v:g})"


def cap(kind, key):
    return 2 if (kind, key) == ("rating", "poses") else CAPS.get(key, 1)


def _empty():
    return {"on": True, "rare": SHARE[RARELY], "terms": {}, "force": {}}


def _levels(parts, amount):
    """{word: how often it is used compared with the others}, and how many of them there are in a picture -> (frequencies, what rarely is here)"""
    total = sum(parts.values()) or 1
    want = {x: min(1, amount * n / total) for x, n in parts.items()}
    if sure := {x: ALWAYS for x, p in want.items() if p >= .85}:
        terms, rare = _levels({x: n for x, n in parts.items() if x not in sure}, max(0, amount - sum(want[x] for x in sure)))
        return {x: sure.get(x) or terms[x] for x in parts}, rare
    a, b = (SHARE[RARELY] * SHARE[NORMAL]) ** .5, (SHARE[NORMAL] * SHARE[REGULARLY]) ** .5
    terms = {x: RARELY if p < a else NORMAL if p < b else REGULARLY for x, p in want.items()}
    # the steps are coarse: words close to the next one move, as long as the number of words in a picture gets closer to what it was
    here = lambda t: sum(SHARE[v] for v in t.values())
    for up in (1, -1):
        while True:
            can = {x: want[x] / SHARE[v] for x, v in terms.items() if RARELY <= v + up <= REGULARLY}
            if not can:
                break
            far = max(can.values()) if up > 0 else min(can.values())
            now = {**terms, **{x: terms[x] + up for x, r in can.items() if abs(r - far) < 1e-9}}
            if abs(here(now) - amount) >= abs(here(terms) - amount) or (here(terms) - amount) * up > 0:
                break
            terms = now
    few = sum(v == RARELY for v in terms.values())
    rest = (amount - sum(SHARE[v] for v in terms.values() if v != RARELY)) / few if few else SHARE[RARELY]
    return terms, round(min(SHARE[RARELY], max(.001, rest)), 4)


def _group(per_row, least=1, most=1, amount=None):
    """The words of one group in every outfit -> the group. amount: how many words there are; otherwise counted."""
    seen = [[_heavy(w) for w in dict.fromkeys(x)] for x in per_row]
    counts, force = Counter(w for x in seen for w, _ in x), {}
    for w, v in {w: Counter(v for x in seen for y, v in x if y == w).most_common(1)[0][0] for w in {w for x in seen for w, v in x if v != 1}}.items():
        if v != 1:
            force[w] = v
    counts = {k: n for k, n in sorted(counts.items(), key=lambda x: (-x[1], x[0])) if n >= least}
    always = {k for k, n in counts.items() if most > 1 and len(seen) >= 8 and n >= len(seen) * .95}
    if amount is None:
        amount = sum(min(most, sum(w not in always for w, _ in x)) for x in seen) / max(1, len(seen))
    terms, rare = _levels({k: n for k, n in counts.items() if k not in always}, amount)
    return {"on": True, "rare": rare, "terms": {k: ALWAYS if k in always else terms[k] for k in counts}, "force": {k: v for k, v in force.items() if k in counts}}


def _older(kind, key, g):
    """A group of a file from before: it had a frequency of its own, and a number of words at a time."""
    often, low, high = g.pop("often", NORMAL), g.pop("min", 1), g.pop("max", 1)
    free = {x: WEIGHT[v] for x, v in g["terms"].items() if v not in (NEVER, ALWAYS)}
    if key != "dress":
        one = cap(kind, key) == 1
        amount = 1 if key in ("tops", "bottoms") else CHANCE[often or NORMAL] * (1 if one else min(cap(kind, key), (low + high) / 2))
        terms, rare = _levels(free, min(amount, len(free)))
        g["terms"], g["rare"] = {x: terms.get(x, v) for x, v in g["terms"].items()}, rare
    g["on"] = often != NEVER
    return g


def _sort(words, *kinds):
    """Pose words, taken apart: (body, arms, view)"""
    out = [], [], []
    for x in words:
        out[2 if VIEW.match(x) else 1 if invent.ARMS.search(x) else 0].append(x)
    return out


def _look(x):
    return bool(mix.LOOK.match(x) or mix.BODY.match(x) or re.match(r"^(?:inverted bob|tusks)$", x, re.I))


def _clothes(row):
    out = {"outfits": [], "tops": [], "bottoms": [], "shoes": [], "extras": []}
    for x in row.worn:
        s = invent._slot(x)
        out[{"full": "outfits", "under": "outfits", "top": "tops", "bottom": "bottoms", "feet": "shoes"}.get(s, "extras")].append(same(x))
    return out


def _from_lists(kind, name, man):
    every = table("sfw", man).rows
    if kind == "theme":
        rows = [r for r in every if r.theme == name] or [r for g in store.ratings()[1:] for r in table(g, man).rows if r.theme == name]
        daily = [invent.Row("", x) for x in (invent.EVERYDAY_MEN if man else invent.EVERYDAY)]
        more = rows + (daily if len(rows) < 10 else [])  # poses and expressions fit everywhere, clothes do not
        rows = rows if len(rows) > 3 else more
        common = {w for w, at in table("sfw", man).at.items() if len({every[i].theme for i in at}) > 2}  # these belong to the rating
        worn, stand = [_clothes(r) for r in rows], [_sort(r.stance) for r in more]
        out = {k: _group([w[k] for w in worn], most=cap(kind, k), amount=1 if k in ("tops", "bottoms") else None) for k in ("outfits", "tops", "bottoms", "shoes", "extras")}
        dyes = [[m[1].lower() for x in r.worn if (m := invent.DYED.match(x))] for r in rows]
        out.update(roles=_group([[x for x in r.role if not wear.BARE.match(x) and not _look(x)] for r in rows]), faces=_group([r.face for r in more]), actions=_group([r.does for r in rows]),
                   poses=_group([x[0] for x in stand]), arms=_group([x[1] for x in stand]), views=_group([x[2] for x in stand]),
                   props=_group([[x for x in r.rest if same(x) not in common and not _look(x)] for r in rows if r.who], most=2),
                   colours=_group(dyes if any(dyes) else [["black", "white", "brown", "blue", "red"]], most=3, amount=2))
        out["colours"]["terms"] = {k: min(v, REGULARLY) for k, v in out["colours"]["terms"].items()}
        return out
    rows = table(name, man).rows
    if name == "sfw" or not rows:
        most = [[x for x in r.rest if len({every[i].theme for i in table("sfw", man).at.get(same(x), ())}) > 2 and not _look(x)] for r in every]
        return {"details": _group(most, 2, 2), **{k: _empty() for k in ("actions", "poses", "arms", "views", "faces")}}
    mild, stand, least = table("sfw", man).at, [_sort(r.stance) for r in rows], 3 if len(rows) > 99 else 1
    return {"details": _group([[x for x in (*r.role, *r.rest) if not _look(x) and (x in r.rest or same(x) not in mild)] for r in rows], least, 12),
            "actions": _group([[x for x in r.does if same(x) not in mild] for r in rows], least, 1), "poses": _group([x[0] for x in stand], least, 2),
            "arms": _group([x[1] for x in stand], least, 1), "views": _group([x[2] for x in stand], least, 1), "faces": _group([r.face for r in rows], least, 1)}


# ---------------------------------------------------------------- the files
def _path(kind, name, man):
    return os.path.join(store.settings()["prompts"], "rules", f"{kind} {name}{' (men)' if man else ''}.txt")


READY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "defaults")


def _ready(kind, name, man):
    """The rules that came with the app or with the prompts of a rating, or None: then the prompt lists say how often."""
    p = os.path.join(READY, f"{kind} {name}{' (men)' if man else ''}.txt")
    if not os.path.isfile(p) and kind == "rating" and not man:
        p = os.path.join(store.settings()["prompts"], name, "rules.txt")
    return p if os.path.isfile(p) else None


@lru_cache(maxsize=400)
def _file(path, stamp):
    out, at, kind = {}, None, os.path.basename(path).partition(" ")[0]
    with open(path, encoding="utf-8-sig") as f:
        for line in f.read().splitlines():
            m = HEAD.fullmatch(line)
            if m:
                at = out.setdefault(m[1].lower(), _empty())
            elif at is not None and not line.lstrip().startswith("#"):
                key, _, rest = line.partition(":")
                key = key.strip().lower()
                if key == "how many":
                    n = [int(x) for x in re.findall(r"\d+", rest)][:2] or [1]
                    at["min"], at["max"] = min(n), max(n)
                elif key == "how often" and rest.strip().lower() in LEVELS:
                    at["often"] = LEVELS.index(rest.strip().lower())
                elif key == "in use":
                    at["on"] = rest.strip().lower() != "no"
                elif key == "rarely means":
                    n = re.search(r"\d*\.?\d+", rest)
                    at["rare"] = round(min(SHARE[RARELY], max(.001, float(n[0]) / 100)), 4) if n else SHARE[RARELY]
                elif key in LEVELS:
                    for x, v in map(_heavy, mix.tags(rest)):
                        at["terms"][x] = LEVELS.index(key)
                        if v != 1:
                            at["force"][x] = v
    return {k: _older(kind, k, g) if "often" in g or "min" in g else g for k, g in out.items()}


_made = {}


THEME_TAGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "theme_tags.json")
NOT_SPECIAL = re.compile(r"^(?:adult (?:wo|fe)?ma(?:n|le)|1girl|1boy|solo|male focus)$", re.I)
KEEP_ANYWHERE = lambda x: False  # pick.py: body details belong to the character, not to a theme


@lru_cache(maxsize=1)
def _theme_tags(stamp):
    import json
    with open(THEME_TAGS, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def theme_tags(theme):
    """Roles and special attributes that belong to a theme, from theme_tags.json: {roles: [...], props: [...]}"""
    try:
        return _theme_tags(os.path.getmtime(THEME_TAGS)).get(theme, {})
    except (OSError, ValueError):
        return {}


FEEL = .7  # measured with the same seeds: at full strength they color the white page and draw things around the character
THEME_WORDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "theme_words.json")


@lru_cache(maxsize=1)
def _theme_words(stamp):
    import json
    with open(THEME_WORDS, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def with_feel(full, theme):
    """The prompt for the engine, with the words for the feel of the theme in front of the quality tags.
    engine.py adds them just before a picture is drawn, so they are never saved or shown."""
    try:
        words = _theme_words(os.path.getmtime(THEME_WORDS)).get(theme) or []
    except (OSError, ValueError):
        words = []
    words = [x for x in words if x.lower() not in full.lower()]
    if not words:
        return full
    who = re.search(r"\badult (?:fe)?male\b|\badult (?:wo)?man\b", full, re.I)
    at = re.compile(r", \(*masterpiece\b", re.I).search(full, who.end() if who else 0)
    at = at.start() if at else len(full)
    return f"{full[:at]}, ({', '.join(words)}:{FEEL}){full[at:]}"


WORN = ("outfits", "tops", "bottoms", "shoes", "extras")
ABOVE = ("nsfw+", "nsfw++")  # R and 18+
STEPS = (("nsfw",), ABOVE)  # PG13 first, then R and 18+ together
KNOWS = "# With the clothes of: "  # in a file that was saved with them: what is not there was taken out


def _worn_above(theme, man):
    """({group: {word: frequency}}, {word: the first rating that has it}) of what a theme wears above PG only"""
    d = mix.data()
    if _made.get("of") is not d:
        _made.clear()
        _made["of"] = d
    k = "late", theme, bool(man)
    if k not in _made:
        p = _ready("theme", theme, man)
        base = _file(p, os.path.getmtime(p)) if p else _from_lists("theme", theme, man)
        have = {same(x) for g in WORN for x in base.get(g, _empty())["terms"]}
        out, first = {g: {} for g in WORN}, {}
        for step in STEPS:
            every = [r for g in step if g in store.ratings() for r in table(g, man).rows]
            own = [_clothes(r) for r in every if r.theme == theme]
            for g in WORN:
                if own:
                    got = _group([w[g] for w in own], 1, cap("theme", g), 1 if g in ("tops", "bottoms") else None)["terms"]
                else:  # a theme without outfits of its own for them: the most used ones that many themes have
                    many = {}
                    for r in every:
                        for x in _clothes(r)[g]:
                            many.setdefault(x, []).append(r.theme)
                    got = dict.fromkeys(sorted((x for x, ts in many.items() if len(set(ts)) > 4 and same(x) not in have), key=lambda x: (-len(many[x]), x))[:4], NORMAL)
                for x, v in got.items():
                    if not (same(x) in have or same(x) in first or wear.BARE.match(x) or store.YOUNG.search(x) or man and store.NOT_HIS.match(x)):
                        out[g][x], first[same(x)] = min(v, REGULARLY), step[0]
        _made[k] = out, first
    return _made[k]


def late(theme, man=False):
    """What a theme wears above PG only: {group: {word: frequency}}. It is in the theme, and milder pictures leave it out."""
    return _worn_above(theme, man)[0]


def _too_much(theme, rating, man=False):
    """The clothes of a theme that are not for this rating."""
    if rating in ABOVE:
        return set()
    first = _worn_above(theme, man)[1]
    return {same(x) for g in late(theme, man).values() for x in g if not (rating == "nsfw" and first.get(same(x)) == "nsfw")}


def dressed_for(theme, rating, man=False):
    """Does this theme have clothes for this rating, above those of PG?"""
    if rating not in ("nsfw", *ABOVE):
        return False
    return bool({same(x) for g in late(theme, man).values() for x in g} - _too_much(theme, rating, man))


@lru_cache(maxsize=200)
def _knows(path, stamp):
    """The ratings whose clothes were in this file when it was saved."""
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    m = re.search(rf"^{re.escape(KNOWS)}(.*)$", text, re.M)
    return {x.strip() for x in m[1].split(",")} if m else set(ABOVE) if "# With the clothes of R and 18+." in text else set()


def for_rating(theme, rating, man=False):
    """The rules of a theme for a picture of this rating."""
    out, no = rules("theme", theme, man), _too_much(theme, rating, man)
    return {k: {**g, "terms": {x: v for x, v in g["terms"].items() if same(x) not in no}} if k in WORN else g for k, g in out.items()} if no else out


def _tidy_theme(name, out, man):
    """Roles and special attributes of a theme: only what belongs to it. Words of a rating, of the look,
    the name of a theme and the like go; the theme's own roles and attributes are added where they are missing."""
    names = {same(t) for t in store.themes()} | {same(x) for x, v in out["world"]["terms"].items() if v == ALWAYS}
    mild = _everywhere(man)
    for k in ("roles", "props"):
        g = out[k]
        keep = {x: v for x, v in g["terms"].items() if not (v and (same(x) in names or same(x) in mild or NOT_SPECIAL.match(x) or wear.BARE.match(x) or _look(x)))}
        have = {same(x) for x in keep}
        keep.update({x: NORMAL for x in theme_tags(name).get(k, []) if same(x) not in have and same(x) not in names and not (man and store.NOT_HIS.match(x))})
        out[k] = {**g, "on": g["on"] or not os.path.isfile(_path("theme", name, man)), "terms": keep}  # switched off in the editor stays off
    return out


def _everywhere(man):
    """Words that are used in many themes: they belong to a rating, not to a theme"""
    d = mix.data()
    if _made.get("of") is not d:
        _made.clear()
        _made["of"] = d
    k = ("everywhere", bool(man))
    if k not in _made:
        every = table("sfw", man).rows
        _made[k] = {w for w, at in table("sfw", man).at.items() if len({every[i].theme for i in at}) > 2}
    return _made[k]


def used_in(theme, man=False):
    """Every word used in the prompts of this theme, in any rating. Empty for a theme without prompts."""
    d = mix.data()
    if _made.get("of") is not d:
        _made.clear()
        _made["of"] = d
    k = ("used", theme, bool(man))
    if k not in _made:
        _made[k] = {same(x) for r in store.ratings() for row in table(r, man).rows if row.theme == theme for x in (*row.role, *row.rest, *row.worn, *row.does)}
    return _made[k]


def fitting(theme, rating, man=False):
    """The rules of a rating, with only those details that are used in prompts of this theme. A theme without prompts keeps them all."""
    g = rules("rating", rating, man)
    used = used_in(theme, man) if theme in store.themes() else set()
    if not used:
        return g
    d = g["details"]
    return {**g, "details": {**d, "terms": {x: v for x, v in d["terms"].items() if same(x) in used or KEEP_ANYWHERE(x)}}}


def rules(kind, name, man=False):
    """{group: {on, rare, terms: {word: frequency}, force: {word: impact}}}. Not to be changed by the one who asks."""
    p = _path(kind, name, man)
    if not os.path.isfile(p):
        p = _ready(kind, name, man)
    knows = _knows(p, os.path.getmtime(p)) if p else set()
    if p:
        got = _file(p, os.path.getmtime(p))
    else:
        d = mix.data()
        if _made.get("of") is not d:
            _made.clear()
            _made["of"] = d
        k = kind, name, bool(man)
        if k not in _made:
            _made[k] = _from_lists(*k)
        got = _made[k]
    out = {k: got.get(k) or _empty() for k, _, _ in GROUPS[kind]}
    if kind == "theme":  # the words of the theme are the ones that are always there
        own = dict(map(_heavy, mix.tags(mix.data().themes.get(name, ""))))
        out["world"] = {**out["world"], "terms": {**{x: v for x, v in out["world"]["terms"].items() if v != ALWAYS}, **dict.fromkeys(own, ALWAYS)},
                        "force": {**{x: v for x, v in out["world"]["force"].items() if x not in own}, **{x: v for x, v in own.items() if v != 1}}}
        out = _tidy_theme(name, out, man)
        have, first = {same(x) for g in WORN for x in out[g]["terms"]}, _worn_above(name, man)[1]
        for g, more in late(name, man).items():
            new = {x: v for x, v in more.items() if same(x) not in have and first.get(same(x), ABOVE[0]) not in knows}
            if new:
                out[g] = {**out[g], "terms": {**out[g]["terms"], **new}}
    return out


def edited(kind, name):
    return any(os.path.isfile(_path(kind, name, m)) for m in (False, True))


def _check(kind, name):
    if kind not in GROUPS:
        raise store.Problem("There are rules for themes and for ratings.")
    if name not in (store.themes() if kind == "theme" else store.ratings()):
        raise store.Problem(f"The {kind} {name} was not found.")


def words(text):
    """What somebody typed -> words that can go into the rules."""
    out = [" ".join(re.sub(r"[|{}\[\]\r\n#]", " ", x).split())[:80] for x in re.split(r"[,\n]", store.booru(str(text or "")))]
    out = list(dict.fromkeys(x for x in out if x))
    if any(store.YOUNG.search(x) for x in out):
        raise store.Problem("These characters are adults only. Take out the word for a child or teenager.")
    return out


def clean(kind, groups):
    out = {}
    for k, _, _ in GROUPS[kind]:
        g = (groups or {}).get(k) or {}
        terms, force, given = {}, {}, g.get("force") or {}
        for x, v in (g.get("terms") or {}).items():
            for w, much in map(_heavy, words(x)):
                if w:
                    terms[w] = max(0, min(4, int(v)))
                    much = round(max(.1, min(2, float(given.get(x) or much))), 2)
                    force.pop(w, None)
                    if much != 1:
                        force[w] = much
        out[k] = {"on": bool(g.get("on", True)), "rare": round(max(.001, min(SHARE[RARELY], float(g.get("rare") or SHARE[RARELY]))), 4), "terms": terms, "force": force}
    return out


def save(kind, name, man, groups):
    _check(kind, name)
    now = clean(kind, groups)
    with mix.lock:
        if kind == "theme":
            world = [weigh(x, now["world"]["force"].get(x, 1)) for x, v in now["world"]["terms"].items() if v == ALWAYS]
            if world != mix.tags(mix.data().themes.get(name, "")):
                mix.save_theme(name, ", ".join(world))
            now["world"] = _loose(now["world"])
        _write(kind, name, man, now)


def _loose(g):
    """Without the words that are always there: those are in the file of the theme."""
    terms = {x: v for x, v in g["terms"].items() if v != ALWAYS}
    return {**g, "terms": terms, "force": {x: v for x, v in g["force"].items() if x in terms}}


def _write(kind, name, man, groups):
    p = _path(kind, name, man)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    lines = [f"# The rules of the {kind} {name}, for {'men' if man else 'women'}. The editor in the app writes this file.", "# Every word is in the line of its frequency. (word:1.2) has more impact, (word:0.8) less. In use: no leaves the whole group out."]
    if kind == "theme" and any(late(name, man).values()):
        lines.append(KNOWS + ", ".join(r for r in ("nsfw", *ABOVE) if r in store.ratings()))
    for k, g in groups.items():
        lines += ["", f"--- {k.upper()} ---", f"in use: {'yes' if g['on'] else 'no'}", f"rarely means: {g['rare'] * 100:.2f}%"]
        for i in range(4, -1, -1):
            row = [weigh(x, g["force"].get(x, 1)) for x, v in g["terms"].items() if v == i]
            if row:
                lines.append(f"{LEVELS[i]}: {', '.join(row)}")
    mix.write(p, "\n".join(lines) + "\n")


def _away(*paths):
    """Into data/removed, not deleted."""
    to = os.path.join(store.DATA, "removed", "prompts_" + time.strftime("%Y%m%d_%H%M%S") + f"_{random.randrange(1000):03d}")
    for p in paths:
        if os.path.exists(p):
            os.makedirs(to, exist_ok=True)
            shutil.move(p, os.path.join(to, os.path.basename(p)))
    mix._looked = -9.0


def reset(kind, name, man):
    """Back to what came with the app."""
    _check(kind, name)
    _away(_path(kind, name, man))


def shared(rating):
    """The shared prompt of a rating, as its file has it."""
    return (mix.data().shared.get(rating) or mix.data().shared.get("sfw") or (store.COMMON, ""))[0]


def save_shared(rating, prompt):
    _check("rating", rating)
    prompt = " ".join(str(prompt or "").split())[:6000]
    if not prompt:
        raise store.Problem("Write what every picture of this rating should have.")
    if store.YOUNG.search(store.booru(prompt)):
        raise store.Problem("These characters are adults only. Take out the word for a child or teenager.")
    if "{prompt}" not in prompt:
        prompt = "{prompt}, " + prompt
    mix.write(os.path.join(store.settings()["prompts"], rating, "rating.txt"), f"# What every {rating} picture gets. {{prompt}} marks where the character goes.\n\n--- COMMON PROMPT ---\n{prompt}\n")


def new(kind, name, like):
    """A new theme or rating, with the rules of another one to start from."""
    _check(kind, like)
    if kind == "theme":
        name = store.save_theme(name, mix.data().themes.get(like, "") or str(name), True)
    else:
        name = " ".join(str(name or "").split())
        if store.inner(name) not in (name, *store.ratings()):  # one of the standard ratings that is not here, such as R
            name = store.inner(name)
        if not re.fullmatch(r"[^\W_][\w+ -]{0,39}", name) or store.YOUNG.search(re.sub(r"[_-]", " ", name)) or name.lower() in (*mix.KEEP, "con", "nul", "aux", "prn"):
            raise store.Problem("Give the rating a name with letters and numbers.")
        if store.slug(name).lower() in {store.slug(x).lower() for x in store.ratings()} or store.inner(name) != name or name.lower() in store.themes():
            raise store.Problem(f"There is already a rating or theme called {name}.")
        both = shared(like)
        os.makedirs(os.path.join(store.settings()["prompts"], name))
        save_shared(name, both)
    for man in (False, True):
        _write(kind, name, man, {k: g if k != "world" else _loose(g) for k, g in rules(kind, like, man).items()})
    return name


def may_remove(kind, name):
    """Only what the person made: the ones that came with lists of characters or outfits stay."""
    d = mix.data()
    if kind == "rating":
        return name not in store.RATINGS and not any(g == name for _, g in d.scenes)
    return not any(t == name for t, _ in d.scenes) and not any(p["theme"] == name for p in d.people.values())


def remove(kind, name):
    _check(kind, name)
    if not may_remove(kind, name):
        raise store.Problem(f"The {kind} {name} has prompt lists, so it stays. Only a {kind} you made can be removed.")
    root = store.settings()["prompts"]
    if kind == "rating":
        gone = [os.path.join(root, name)]
    else:
        d = os.path.join(root, "themes")
        gone = [os.path.join(d, f) for f in os.listdir(d) if mix.theme_of(f) == name] if os.path.isdir(d) else []
        old = os.path.join(store.DATA, "themes.json")
        saved = store.read_json(old, {})
        if saved.pop(name, None) is not None:
            store.write_json(old, saved)
    _away(*gone, _path(kind, name, False), _path(kind, name, True))


# ---------------------------------------------------------------- using them
def fit(scene, theme, rating, man):
    """An outfit from the lists, made to follow the rules: without what is never there, with what is always there."""
    sets = [rules("theme", theme, man), rules("rating", rating, man)]
    no = {same(x) for s in sets for k, g in s.items() for x, v in g["terms"].items() if v == NEVER}
    out = [x for x in mix.tags(scene) if same(x) not in no]
    have = {same(x) for x in out}
    for s, kind, name in zip(sets, ("theme", "rating"), (theme, rating)):
        if os.path.isfile(_path(kind, name, man)):
            much = {same(x): v for g in s.values() for x, v in g["force"].items()}
            out = [weigh(x, much.get(same(x), 1)) if _heavy(x)[1] == 1 else x for x in out]
            # without a file the rules come from the lists, and the lists are right as they are
            out += [weigh(x, g["force"].get(x, 1)) for k, g in s.items() if g["on"] and k not in ("world", "colours") for x, v in g["terms"].items() if v == ALWAYS and same(x) not in have]
    return ", ".join(dict.fromkeys(out))


class Draw:
    def __init__(self, theme, rating, seed, man):
        self.pg = rating == "sfw"
        self.r, self.theme, self.rating = random.Random(f"{theme}|{rating}|{seed}"), for_rating(theme, rating, man), fitting(theme, rating, man)
        self.table, self.have = table(rating if table(rating, man).rows else "sfw", man), []
        self.no = {same(x) for s in (self.theme, self.rating) for k, g in s.items() for x, v in g["terms"].items() if v == NEVER}

        self.force = {same(x): v for s in (self.theme, self.rating) for g in s.values() for x, v in g["force"].items()}

    def heavy(self, x):
        return weigh(x, self.force.get(same(x), 1))

    @staticmethod
    def part(g, ok):
        """How many of these words belong in one picture, going by their frequencies."""
        return sum((g["rare"] if v == RARELY else SHARE[v]) for v in ok.values() if v != ALWAYS)

    def likely(self, g):
        """How likely it is that this group is used."""
        terms = {x: v for x, v in g["terms"].items() if v}
        return 0 if not g["on"] or not terms else 1 if ALWAYS in terms.values() else min(1, self.part(g, terms))

    def pick(self, g, most=1, need=False, want=None, keep=True):
        """Words of one group: all that are always there, and as many of the others as their frequencies say. need: at least one, if there is any."""
        if not g["on"]:
            return []
        r, ok = self.r, {x: v for x, v in g["terms"].items() if v and (same(x) not in self.no) and (not want or want(x))}
        out, left = [x for x, v in ok.items() if v == ALWAYS], [x for x, v in ok.items() if v != ALWAYS]
        total = self.part(g, ok)
        odds_of = lambda x: g["rare"] if ok[x] == RARELY else SHARE[ok[x]]
        if most == 1:
            n = 0 if out else int(need or total >= FULL or r.random() < total)
        else:
            n = min(most, sum(r.random() < odds_of(x) * min(1, most / max(total, .001)) for x in left))
            n = max(n, int(need and not out))
        self.have += map(same, out) if keep else ()
        while n > 0 and left:
            odds = []
            for x in left:
                k, w = same(x), 1.0
                for y in self.have:
                    fit = self.table.fit(k, y)
                    w *= fit * fit if fit < 1 else fit
                odds.append(odds_of(x) * min(2.5, max(1e-4, w)))
            x = r.choices(left, odds)[0]
            left.remove(x)
            out.append(x)
            if keep:
                self.have.append(same(x))
            n -= 1
        return out

    def either(self, k):
        return self.pick(self.rating[k], cap("rating", k)) or self.pick(self.theme[k])

    def few(self, out):
        """Not more than two tags for how somebody stands and looks: the pose itself first, then one of the others."""
        sure = {x for s in (self.theme, self.rating) for k in STANCE for x, v in s[k]["terms"].items() if v == ALWAYS}
        rest = [(k, x) for k in STANCE for x in out[k] if x not in sure]
        room = max(0, POSES - sum(x in sure for k in STANCE for x in out[k]))
        first, others = rest[:1] if rest and rest[0][0] == "poses" else [], rest
        others = others[len(first):]
        self.r.shuffle(others)
        keep = (first + others)[:room]
        for k in STANCE:
            out[k] = [x for x in out[k] if x in sure or (k, x) in keep]

    def make(self):
        r, t, g = self.r, self.theme, self.rating
        out = {"roles": self.pick(t["roles"])}
        bare = lambda x: bool(wear.BARE.match(x))
        out["poses"], out["views"], out["faces"] = self.either("poses"), self.either("views"), self.either("faces")
        busy = any(invent.BUSY.match(x) for x in out["poses"])
        out["actions"] = [] if busy else self.either("actions")
        out["arms"] = [] if out["actions"] else self.either("arms")
        self.few(out)
        details = self.pick(g["details"], CAPS["details"], want=lambda x: not (self.pg and bare(x)))
        out["details"] = details
        out["props"], out["world"] = self.pick(t["props"], CAPS["props"], want=lambda x: not store.PLACE.match(x)), self.pick(t["world"], CAPS["world"], want=lambda x: t["world"]["terms"][x] != ALWAYS)
        # ---- clothes
        worn = []
        if not any(map(bare, details)):  # what is worn comes from the theme
            some = lambda k: t[k]["on"] and any(t[k]["terms"].values())
            if some("outfits") and (r.random() < self.likely(t["outfits"]) or not some("tops") and not some("bottoms")):
                worn = self.pick(t["outfits"], need=True)
            else:
                worn = [x for k in ("tops", "bottoms") for x in self.pick(t[k], need=True)]
            worn += self.pick(t["shoes"]) + self.pick(t["extras"], CAPS["extras"])
        worn = list(dict.fromkeys(worn))
        # ---- colours: a few that go through the whole outfit
        dyes = self.pick(t["colours"], CAPS["colours"], need=True, keep=False)
        out["colours"] = dyes
        out["clothes"] = [f"{r.choice(dyes)} {x}" if dyes and not x.lower().startswith("no ") and wear.PLAIN.match(x) and not wear.TONE.search(x) else x for x in worn]
        on = " ".join(out["clothes"])
        shod = any(invent._slot(x) == "feet" for x in out["clothes"])
        out["details"] = [x for x in out["details"] if worn_with(x, on) and not (shod and same(x) == "barefoot")]  # no bikini pull without a bikini
        return out


# Who they are, what they wear, then the expression, what they do and how they stand, and last the view:
# the order of Danbooru-trained models such as Illustrious (subject, appearance, clothes, pose, composition)
ORDER = ("world", "roles", "clothes", "props", "details", "faces", "actions", "poses", "arms", "views")

GARMENT = re.compile(r"\b(bikini|leotard|sweater|shirt|skirt|dress|pants|panties|bra|kimono|swimsuit|jacket|coat|shorts|apron|stockings|pantyhose|thighhighs|hoodie|robe|towel|uniform|leggings|jeans|blouse|corset|bodysuit|tank top|crop top)s?\b", re.I)


def worn_with(x, clothes):
    """A word about a garment only goes with an outfit that has it"""
    return all(re.search(rf"\b{m}", clothes, re.I) for m in {g.lower() for g in GARMENT.findall(x)})


def make(theme, rating, seed, man=False):
    """(whose role it is, the outfit). The same seed gives the same outfit, as long as the rules stay the same."""
    d = Draw(theme, rating, seed, man)
    got = d.make()
    role = got["roles"][:1]
    people = mix.data().people
    who = next((r.who for r in table("sfw", man).rows if role and r.theme == theme and [_heavy(x)[0] for x in r.role] == role and r.who in people), "")
    return who, ", ".join(dict.fromkeys(d.heavy(x) for k in ORDER for x in got[k]))


def shares(theme, rating, man, n=100):
    """How often every word really comes up, out of 100 pictures: {word: percent}"""
    seen = {}
    for i in range(n):
        for k, ws in Draw(theme, rating, f"share{i}", man).make().items():
            for x in {same(w) for w in ws}:
                seen.setdefault(x, set()).add(i)
    only = _too_much(theme, rating, man)
    if only:  # what only higher ratings wear is counted there
        top = next((r for r in (*ABOVE, "nsfw") if r in store.ratings()), rating)
        for i in range(n):
            for x in only & {same(w) for k in Draw(theme, top, f"share{i}", man).make().values() for w in k}:
                seen.setdefault(x, set()).add(i)
    out = {}
    for k, name in (("theme", theme), ("rating", rating)):
        for g, v in rules(k, name, man).items():
            for x, f in v["terms"].items():
                out[x] = max(out.get(x, 0), 100 if g == "world" and f == ALWAYS else round(100 * len(seen.get(same(x), ())) / n))
    return out


def listing():
    return {"themes": [{"name": t, "edited": edited("theme", t), "own": may_remove("theme", t)} for t in store.themes()],
            "ratings": [{"name": r, "edited": edited("rating", r), "own": may_remove("rating", r)} for r in store.ratings()]}


def look(kind, name, man):
    _check(kind, name)
    got, both = rules(kind, name, man), shared(name) if kind == "rating" else ""
    return {"groups": [{"key": k, "name": n, "tip": tip, "on": got[k]["on"], "rare": got[k]["rare"], "terms": [{"text": x, "level": v, "force": got[k]["force"].get(x, 1)} for x, v in got[k]["terms"].items()]} for k, n, tip in GROUPS[kind]],
            "prompt": both, "edited": os.path.isfile(_path(kind, name, man)), "own": may_remove(kind, name)}
