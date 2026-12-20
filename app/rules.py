"""The rules of themes and ratings: which words may be used in a prompt, and how often.

A character says how somebody looks. A theme says what they wear and do. A rating says how much is shown.
Every word of a theme or rating is in a group (tops, shoes, poses ...) and has a frequency: never, rarely, normal, regularly or always.
A group has one too: how often it is used at all, and how many of its words are picked then. Words under always do not need to be picked.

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
CHANCE = (0, .15, .45, .75, 1)  # of a whole group
NEVER, RARELY, NORMAL, REGULARLY, ALWAYS = range(5)
DRESS = ("fully dressed", "partly dressed", "underwear only", "shoes and accessories only", "nothing")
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
    "rating": (("dress", "How dressed", "How much of the theme's clothing is worn."),
               ("details", "What is shown", "How the body and the clothes show. The character's own build stays with the character."),
               ("clothes", "Clothes of this rating", "Clothes that belong to the rating. They take the place of the theme's clothes."),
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
                    row.theme, row.level = theme, _level(row)
                    self.rows.append(row)
                    for w in {same(y) for y in mix.tags(x)} | {"~" + row.level}:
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


def _level(row):
    if "full" in row.covers or {"top", "bottom"} <= row.covers:
        return DRESS[0]
    if row.covers & {"top", "bottom"}:
        return DRESS[1]
    return DRESS[2] if "under" in row.covers else DRESS[3] if row.worn else DRESS[4]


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


def _frequency(counts, rows, least=1):
    """{word: how often} -> {word: frequency}"""
    counts = {k: n for k, n in counts.items() if n >= least}
    mean = sum(counts.values()) / max(1, len(counts))
    return {k: ALWAYS if rows >= 8 and n >= rows * .95 else REGULARLY if n >= mean * 2.5 else RARELY if n <= mean * .4 else NORMAL for k, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))}


def _group(per_row, least=1, most=9):
    """The words of one group in every outfit -> the group"""
    n = sorted(len(x) for x in per_row if x) or [0]
    share = sum(bool(x) for x in per_row) / max(1, len(per_row))
    terms = _frequency(Counter(w for x in per_row for w in dict.fromkeys(x)), len(per_row), least)
    if most == 1:  # one at a time: then nothing is always there
        terms = {k: min(v, REGULARLY) for k, v in terms.items()}
    low, high = n[len(n) // 4], n[len(n) * 3 // 4]
    free = sum(v not in (NEVER, ALWAYS) for v in terms.values())
    return {"often": ALWAYS if share >= .9 else REGULARLY if share >= .6 else NORMAL if share >= .28 else RARELY, "min": max(1, min(low, most, free)), "max": max(1, min(high, most, free)), "terms": terms}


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
        out = {k: _group([w[k] for w in worn], most=1 if k in ("outfits", "tops", "bottoms", "shoes") else 4) for k in ("outfits", "tops", "bottoms", "shoes", "extras")}
        dyes = [[m[1].lower() for x in r.worn if (m := invent.DYED.match(x))] for r in rows]
        for k in ("tops", "bottoms"):  # when there is no whole outfit, there is a top and a bottom
            out[k]["often"] = ALWAYS
        out.update(roles=_group([[x for x in r.role if not wear.BARE.match(x) and not _look(x)] for r in rows], most=1), faces=_group([r.face for r in more], most=1), actions=_group([r.does for r in rows], most=1),
                   poses=_group([x[0] for x in stand], most=1), arms=_group([x[1] for x in stand], most=1), views=_group([x[2] for x in stand], most=1),
                   props=_group([[x for x in r.rest if same(x) not in common and not _look(x)] for r in rows if r.who], most=2),
                   colours={"often": ALWAYS, "min": 1, "max": 3, "terms": {k: REGULARLY if v == ALWAYS else v for k, v in _frequency(Counter(x for r in dyes for x in r) or dict.fromkeys(("black", "white", "brown", "blue", "red"), 1), len(rows)).items()}})
        return out
    rows = table(name, man).rows
    if name == "sfw" or not rows:
        most = [[x for x in r.rest if len({every[i].theme for i in table("sfw", man).at.get(same(x), ())}) > 2 and not _look(x)] for r in every]
        none = {"often": NORMAL, "min": 1, "max": 1, "terms": {}}
        return {"dress": {"often": ALWAYS, "min": 1, "max": 1, "terms": {**dict.fromkeys(DRESS, NEVER), DRESS[0]: ALWAYS}}, "details": _group(most, 2, 2), **{k: dict(none, terms={}) for k in ("clothes", "actions", "poses", "arms", "views", "faces")}}
    mild, stand, least = table("sfw", man).at, [_sort(r.stance) for r in rows], 3 if len(rows) > 99 else 1
    per = Counter(same(x) for r in rows for x in r.worn)
    own = {x for x, n in per.items() if n >= least and n / len(rows) > 3 * len(mild.get(x, ())) / max(1, len(every))}
    return {"dress": {"often": ALWAYS, "min": 1, "max": 1, "terms": {**dict.fromkeys(DRESS, NEVER), **_frequency(Counter(r.level for r in rows), len(rows))}},
            "details": _group([[x for x in (*r.role, *r.rest) if not _look(x) and (x in r.rest or same(x) not in mild)] for r in rows], least, 12),
            "clothes": _group([[same(x) for x in r.worn if same(x) in own] for r in rows], least, 2),
            "actions": _group([[x for x in r.does if same(x) not in mild] for r in rows], least, 1), "poses": _group([x[0] for x in stand], least, 2),
            "arms": _group([x[1] for x in stand], least, 1), "views": _group([x[2] for x in stand], least, 1), "faces": _group([r.face for r in rows], least, 1)}


# ---------------------------------------------------------------- the files
def _path(kind, name, man):
    return os.path.join(store.settings()["prompts"], "rules", f"{kind} {name}{' (men)' if man else ''}.txt")


@lru_cache(maxsize=400)
def _file(path, stamp):
    out, at = {}, None
    with open(path, encoding="utf-8-sig") as f:
        for line in f.read().splitlines():
            m = HEAD.fullmatch(line)
            if m:
                at = out.setdefault(m[1].lower(), {"often": NORMAL, "min": 1, "max": 1, "terms": {}})
            elif at is not None and not line.lstrip().startswith("#"):
                key, _, rest = line.partition(":")
                key = key.strip().lower()
                if key == "how many":
                    n = [int(x) for x in re.findall(r"\d+", rest)][:2] or [1]
                    at["min"], at["max"] = min(n), max(n)
                elif key == "how often" and rest.strip().lower() in LEVELS:
                    at["often"] = LEVELS.index(rest.strip().lower())
                elif key in LEVELS:
                    at["terms"].update({x: LEVELS.index(key) for x in mix.tags(rest)})
    return out


_made = {}


def rules(kind, name, man=False):
    """{group: {min, max, terms: {word: frequency}}}. Not to be changed by the one who asks."""
    p = _path(kind, name, man)
    if os.path.isfile(p):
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
    out = {k: got.get(k) or {"often": NORMAL, "min": 1, "max": 1, "terms": {}} for k, _, _ in GROUPS[kind]}
    if kind == "theme":  # the words of the theme are the ones that are always there
        out["world"] = {**out["world"], "terms": {**{x: v for x, v in out["world"]["terms"].items() if v != ALWAYS}, **dict.fromkeys(mix.tags(mix.data().themes.get(name, "")), ALWAYS)}}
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
        lo, hi = (max(1, min(20, int(g.get(x) or 1))) for x in ("min", "max"))
        terms = {}
        for x, v in (g.get("terms") or {}).items():
            for w in words(x):
                if k != "dress" or w in DRESS:
                    terms[w] = max(0, min(4, int(v)))
        if k == "dress":
            terms = {x: terms.get(x, NEVER) for x in DRESS}
            if not any(terms.values()):
                raise store.Problem("At least one way to be dressed has to be possible.")
        out[k] = {"often": ALWAYS if k == "dress" else max(0, min(4, int(g.get("often", NORMAL)))), "min": min(lo, hi), "max": max(lo, hi), "terms": terms}
    return out


def save(kind, name, man, groups):
    _check(kind, name)
    now = clean(kind, groups)
    with mix.lock:
        if kind == "theme":
            world = [x for x, v in now["world"]["terms"].items() if v == ALWAYS]
            if world != mix.tags(mix.data().themes.get(name, "")):
                mix.save_theme(name, ", ".join(world))
            now["world"]["terms"] = {x: v for x, v in now["world"]["terms"].items() if v != ALWAYS}
        _write(kind, name, man, now)


def _write(kind, name, man, groups):
    p = _path(kind, name, man)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    lines = [f"# The rules of the {kind} {name}, for {'men' if man else 'women'}. The editor in the app writes this file.", "# How often: how often the group is used. How many: how many of its words are picked then, next to those under always."]
    for k, g in groups.items():
        lines += ["", f"--- {k.upper()} ---", f"how often: {LEVELS[g['often']]}", f"how many: {g['min']} to {g['max']}"]
        for i in range(4, -1, -1):
            row = [x for x, v in g["terms"].items() if v == i]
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
    """Back to what the prompt lists say."""
    _check(kind, name)
    _away(_path(kind, name, man))


def shared(rating):
    """The shared prompt and the negative of a rating, as its file has them."""
    return mix.data().shared.get(rating) or mix.data().shared.get("sfw") or (store.COMMON, "")


def save_shared(rating, prompt, negative):
    _check("rating", rating)
    prompt, negative = (" ".join(str(x or "").split())[:6000] for x in (prompt, negative))
    if not prompt:
        raise store.Problem("Write what every picture of this rating should have.")
    if store.YOUNG.search(store.booru(prompt)):
        raise store.Problem("These characters are adults only. Take out the word for a child or teenager.")
    if "{prompt}" not in prompt:
        prompt = "{prompt}, " + prompt
    mix.write(os.path.join(store.settings()["prompts"], rating, "rating.txt"), f"# What every {rating} picture gets. {{prompt}} marks where the character goes.\n\n--- COMMON PROMPT ---\n{prompt}\n\n--- NEGATIVE ---\n{negative}\n")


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
        save_shared(name, *both)
    for man in (False, True):
        _write(kind, name, man, {k: g if k != "world" else {**g, "terms": {x: v for x, v in g["terms"].items() if v != ALWAYS}} for k, g in rules(kind, like, man).items()})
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
def never(theme, rating, man=None):
    """Words that must not be in a picture of this theme and rating."""
    sexes = (False, True) if man is None else (man,)
    found = [x for m in sexes for k, n in (("theme", theme), ("rating", rating)) if n for g, v in rules(k, n, m).items() if g != "dress" for x, f in v["terms"].items() if f == NEVER]
    return list(dict.fromkeys(found))


def fit(scene, theme, rating, man):
    """An outfit from the lists, made to follow the rules: without what is never there, with what is always there."""
    sets = [rules("theme", theme, man), rules("rating", rating, man)]
    no = {same(x) for s in sets for k, g in s.items() if k != "dress" for x, v in g["terms"].items() if v == NEVER}
    out = [x for x in mix.tags(scene) if same(x) not in no]
    have = {same(x) for x in out}
    for s, kind, name in zip(sets, ("theme", "rating"), (theme, rating)):
        if os.path.isfile(_path(kind, name, man)):  # worked out from the lists: then the lists are right as they are
            out += [x for k, g in s.items() if k not in ("dress", "world", "colours") for x, v in g["terms"].items() if v == ALWAYS and same(x) not in have]
    return ", ".join(dict.fromkeys(out))


class Draw:
    def __init__(self, theme, rating, seed, man):
        self.r, self.theme, self.rating = random.Random(f"{theme}|{rating}|{seed}"), rules("theme", theme, man), rules("rating", rating, man)
        self.table, self.have = table(rating if table(rating, man).rows else "sfw", man), []
        self.no = {same(x) for s in (self.theme, self.rating) for k, g in s.items() if k != "dress" for x, v in g["terms"].items() if v == NEVER}

    def pick(self, g, most=None, want=None, keep=True):
        """Words of one group: all that are always there, and some of the others."""
        if not g["often"]:
            return []
        ok = {x: v for x, v in g["terms"].items() if v and (same(x) not in self.no) and (not want or want(x))}
        out = [x for x, v in ok.items() if v == ALWAYS]
        n, left = self.r.randint(g["min"], max(g["min"], g["max"])) if self.r.random() < CHANCE[g["often"]] else 0, [x for x, v in ok.items() if v != ALWAYS]
        if most is not None:
            n = min(n, most)
        self.have += map(same, out) if keep else ()
        while n > 0 and left:
            odds = []
            for x in left:
                k, w = same(x), 1.0
                for y in self.have:
                    fit = self.table.fit(k, y)
                    w *= fit * fit if fit < 1 else fit
                odds.append(WEIGHT[ok[x]] * min(2.5, max(1e-4, w)))
            x = self.r.choices(left, odds)[0]
            left.remove(x)
            out.append(x)
            if keep:
                self.have.append(same(x))
            n -= 1
        return out

    def either(self, k, **more):
        return self.pick(self.rating[k], **more) or self.pick(self.theme[k], **more)

    def make(self):
        r, t, g = self.r, self.theme, self.rating
        level = (self.pick(g["dress"], keep=False) or [DRESS[0]])[0]
        if level not in DRESS:
            level = DRESS[0]
        self.have.append("~" + level)
        out = {"roles": self.pick(t["roles"])}
        bare = lambda x: bool(wear.BARE.match(x))
        details = []
        if level == DRESS[4]:
            naked = {**g["details"], "often": ALWAYS, "min": 1, "max": 1}
            details = self.pick(naked, want=bare)
        out["poses"], out["views"], out["faces"] = self.either("poses"), self.either("views"), self.either("faces")
        busy = any(invent.BUSY.match(x) for x in out["poses"])
        out["actions"] = self.either("actions", most=0 if busy else None)
        out["arms"] = [] if out["actions"] else self.either("arms")
        details += self.pick(g["details"], want=lambda x: not bare(x))
        out["details"] = details
        out["props"], out["world"] = self.pick(t["props"]), self.pick(t["world"], want=lambda x: t["world"]["terms"][x] != ALWAYS)
        # ---- clothes
        own = self.pick(g["clothes"])
        mine = {invent._slot(x) for x in own}
        worn = []
        one = lambda group: self.pick(group, most=0 if ALWAYS in group["terms"].values() else 1)  # a piece that is always worn leaves no room for another
        if level in DRESS[:2]:
            some = lambda k: t[k]["often"] and any(t[k]["terms"].values())
            whole = some("outfits") and (r.random() < CHANCE[t["outfits"]["often"]] or ALWAYS in t["outfits"]["terms"].values() or not some("tops") and not some("bottoms"))
            if "full" in mine or "under" in mine and level == DRESS[1]:
                pass
            elif whole and not mine & {"top", "bottom"}:
                worn = one({**t["outfits"], "often": ALWAYS})
            else:
                need = [k for k, s in (("tops", "top"), ("bottoms", "bottom")) if s not in mine]
                if level == DRESS[1] and len(need) == 2:
                    need = [r.choice(need)]
                worn = [x for k in need for x in one(t[k])]
        elif level == DRESS[2] and "under" not in mine:
            worn = self.pick({**t["outfits"], "often": ALWAYS}, most=1, want=lambda x: invent._slot(x) == "under")
        if level not in DRESS[:2]:
            own = [x for x in own if invent._slot(x) not in ("full", "top", "bottom", *(() if level == DRESS[2] else ("under",)))]
        if level != DRESS[4]:
            worn += ([] if "feet" in mine else one(t["shoes"])) + self.pick(t["extras"])
        worn = [x for x in dict.fromkeys([*worn, *own])]
        # ---- colours: a few that go through the whole outfit
        dyes = self.pick(t["colours"], keep=False)
        out["dress"], out["colours"] = [level], dyes
        out["clothes"] = [f"{r.choice(dyes)} {x}" if dyes and wear.PLAIN.match(x) and not wear.TONE.search(x) else x for x in worn]
        return out


ORDER = ("roles", "faces", "actions", "poses", "arms", "views", "props", "details", "clothes", "world")


def make(theme, rating, seed, man=False):
    """(whose role it is, the outfit). The same seed gives the same outfit, as long as the rules stay the same."""
    got = Draw(theme, rating, seed, man).make()
    role = got["roles"][:1]
    d = mix.data()
    who = next((r.who for r in table("sfw", man).rows if role and r.theme == theme and r.role == role and r.who in d.people), "")
    return who, ", ".join(dict.fromkeys(x for k in ORDER for x in got[k]))


def shares(theme, rating, man, n=100):
    """How often every word really comes up, out of 100 pictures: {word: percent}"""
    seen = {}
    for i in range(n):
        for k, ws in Draw(theme, rating, f"share{i}", man).make().items():
            for x in {same(w) for w in ws}:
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
    got, both = rules(kind, name, man), shared(name) if kind == "rating" else ("", "")
    return {"groups": [{"key": k, "name": n, "tip": tip, "often": got[k]["often"], "min": got[k]["min"], "max": got[k]["max"], "terms": [{"text": x, "level": v} for x, v in got[k]["terms"].items()]} for k, n, tip in GROUPS[kind]],
            "prompt": both[0], "negative": both[1], "edited": os.path.isfile(_path(kind, name, man)), "own": may_remove(kind, name)}


def example(theme, rating, man, seed, name=""):
    """A whole prompt, in its three parts."""
    _check("theme", theme)
    _check("rating", rating)
    p = mix.data().people.get(name) or {}
    man = bool(p["man"]) if p else man
    _, scene = make(theme, rating, seed, man)
    common, negative = mix.shared(theme, rating, man)
    return {"look": p.get("look", ""), "scene": scene, "common": common, "negative": negative, "shares": shares(theme, rating, man), "man": man}
