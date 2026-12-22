"""Characters, themes and ratings, kept apart so that they can be mixed. All of it is plain text in the prompts folder:

characters/*.txt       Name, job | how she looks                     the file is her own theme
themes/*.txt           tags that everybody in the theme gets
rules/*.txt            which words a theme or rating uses, and how often (rules.py). Only those that were edited
<rating>/rating.txt    the shared prompt of the rating. A negative in it is not used: there is one for everything (store.negative)
<rating>/*.txt         Name | outfit, expression and pose            from this theme, for this rating

A prompt is: look + an outfit of the theme for the rating, inside the shared prompt of the rating with the theme's tags.
Older lists (Name, rating, theme, job | whole prompt) are understood too: they are taken apart while reading."""
import os
import random
import re
import threading
import time
from collections import Counter
from functools import lru_cache

import store

KEEP = ("characters", "themes", "rules")  # folders in prompts that are not ratings
COLOUR = (r"(?:aqua|black|blonde|blue|brown|green|gr[ea]y|orange|pink|purple|red|white|yellow|amber|silver|gold|golden|hazel|violet|teal|platinum|auburn|lavender|turquoise|"
          r"crimson|copper|strawberry|multicolored|two-tone|gradient|emerald|honey|chestnut|ginger|burgundy|magenta|maroon|navy|olive|peach|rose|ash|sandy|steel|ice|icy|bright|pale|dark|light)")
LOOK = re.compile(r"^(?!(?:showing|blowing|playing|spreading|holding|touching|grabbing|tuning|polishing|cleaning|raising|drinking from|adjusting|removing)\b)(?:" + "|".join([
    rf"(?:{COLOUR}[ -])*{COLOUR} eyes|heterochromia|tsurime|tareme|jitome|sanpaku|(?:colored|black) sclera|eyeliner|(?:long )?eyelashes|bags under eyes",
    r"(?!.*\b(?:pubic|anal|armpit|holding|adjusting|playing|tucking|brushing|hands?|grabbing|pulling|tying|ribbon|ornament|flower|bow|scrunchie|tie|pin|clip|bobbles|band|wet|washing|drying|combing|flip|flipping|own|messy)\b)(?:[\w-]+ ){1,4}hair",
    r"hair over (?:one eye|eyes|shoulder|both eyes)|hair between eyes|hair (?:intakes|slicked back|bun|rings|flaps|pulled back)|messy hair|ahoge|widow's peak|sidelocks|sidecut|undercut|mohawk|afro|cornrows|pompadour|beehive hairdo|bald|quiff|buzz cut|"
    r"(?:hime|pixie|wolf|bob|bowl|crew) cut|mullet|ringlets|topknot|flipped hair|antenna hair",
    r"(?:[\w-]+ )*(?:bangs|ponytail|twintails|braids?|buns?|drills|updo|curls|dreadlocks|locs|chignon)",
    r"\(?(?:(?:huge|large|medium|small|gigantic|big|flat|perky|sagging|heavy|massive|enormous|saggy) )?breasts(?::[\d.]+)?\)?|flat chest",
    r"(?:(?:very )?dark|pale|tanned|olive|light|fair|brown|colored|blue|green|gr[ea]y|red|purple|pink|white|golden)[ -](?:skin|skinned)(?: female)?|tan|tanned|freckles|body freckles|beauty mark|mole(?: .*)?|facial mark|forehead mark|scar(?: .*)?|"
    r"(?!.*pubic)(?:[\w]+ )*tattoos?|birthmark|vitiligo|gyaru|kogal",
    r"adult man|adult male|adult female|male focus|mature male|old man|(?:muscular|toned|tall|slim) male|(?:large )?pectorals|(?:(?:full|short|long|thick|neat|trimmed|braided|grey|white|black|brown|red|blonde) )*(?:beard|mustache|goatee|stubble|sideburns)|facial hair|clean-shaven|bald|"
    r"curvy|thick thighs|wide hips|plump|muscular(?: female)?|toned|abs|slim|slender|petite|tall(?: female)?|narrow waist|chubby|voluptuous|hourglass figure|athletic|skinny|(?:big|huge|large) ass|bubble butt|broad shoulders|mature female|thick eyebrows|long legs|(?:thick|full) lips",
    r"(?:pointy|elf|long pointy|cat|fox|wolf|rabbit|bunny|dog|cow|horse|mouse|tiger|lion|bear|raccoon|sheep|goat|deer|animal|squirrel|dragon|leopard) ears|(?:[\w-]+ )*(?:horns?|antlers|halo)|fangs?|(?:[\w-]+ )*tails?|(?!.*(?:like|arms)\b)(?:[\w-]+ )*wings|scales|gills|"
    r"glasses|round eyewear|(?:semi-rimless|black-framed) eyewear|eyepatch|(?:prosthetic|mechanical) arms?|cyborg",
]) + ")$", re.I)
# other words for the body and lasting marks, as people type them; also taken out of the outfits, where they would go to somebody else
BODY = re.compile(r"^\(?(?:busty|(?:very |extremely )?(?:large|big|huge|gigantic|medium|small|round|heavy|full|natural) (?:breasts|bust|hips|butt|thighs)|(?:narrow|large|big|round|thick) hips|thick(?: legs| body)?|fit|lean|stocky|bbw|"
                  r"(?:pear|apple|hourglass)[ -]shaped?(?: figure| body)?|hourglass(?: body)?|(?:curvy|slim|slender|toned|muscular|athletic|voluptuous|plump|chubby|mature) (?:body|figure|build|woman|female)|muscular (?:arms|legs|thighs)|tall woman|long neck|"
                  r"(?:round|oval|heart-shaped|square|long) face|high cheekbones|dimples|wrinkles|crow's feet|laugh lines|stretch marks|(?:bat|ram|cheetah|panther|monkey|pig|ferret|hyena|jackal) ears|"
                  r"(?:ear|lip|nose|eyebrow|tongue|navel|labret) piercings?|piercings?)(?::[\d.]+)?\)?$", re.I)
# what belongs to the role of an outfit: somebody who wears the clothes of an elf gets the ears too
TRAITS = {"ears": re.compile(r"\bears$", re.I), "horns": re.compile(r"\b(?:horns?|antlers)$", re.I), "tail": re.compile(r"\btails?$", re.I), "wings": re.compile(r"\bwings$", re.I), "halo": re.compile(r"\bhalo$", re.I),
          "fangs": re.compile(r"^fangs?$", re.I), "cyborg": re.compile(r"^(?:(?:prosthetic|mechanical) arms?|cyborg)$", re.I)}
lock = threading.RLock()


def tags(text):
    return [x.strip() for x in (text or "").split(",") if x.strip()]


WEIGHT = re.compile(r"^\((.+):(\d*\.?\d+)\)$")


def bare(x):
    """A tag without its influence: (red hair:1.2) -> red hair"""
    x = x.strip()
    while m := WEIGHT.match(x) or re.match(r"^\(([^():]+)\)$", x):
        x = m[1].strip()
    return x


def split(prompt, *names):
    """A whole prompt -> (how she looks, the rest). Her name goes: it is kept beside the prompt, not in it."""
    names = {n.lower() for n in names} | {"{name}"}
    look, rest = [], []
    for x in tags(prompt):
        if x.lower() not in names:
            (look if LOOK.match(bare(x)) or BODY.match(bare(x)) else rest).append(x)
    return ", ".join(look), ", ".join(rest)


# ---------------------------------------------------------------- reading
@lru_cache(maxsize=1500)
def _read(path, stamp):
    """-> ([(label, text)], {section: text})"""
    with open(path, encoding="utf-8-sig") as f:
        lines = f.read().splitlines()
    rows, parts, key = [], {}, ""
    for line in lines:
        m = re.fullmatch(r"\s*-{2,}\s*([A-Za-z ]+?)\s*-{2,}\s*", line)
        if m:
            key = m[1].upper()
        elif key in ("COMMON PROMPT", "NEGATIVE", "ADDITIONAL PROMPTS"):
            parts.setdefault(key, []).append(line)
        elif "|" in line and not line.lstrip().startswith("#"):
            a, _, b = line.strip().lstrip("! ").partition("|")
            rows.append((a.strip().strip(",").strip(), b.strip().strip(",").strip()))
    return rows, {k: " ".join(v).strip().strip(",") for k, v in parts.items()}


MEN = re.compile(r" \(men\)$", re.I)  # "02_fantasy (men).txt" belongs to fantasy as well. Who is a man is told by the look, not by the file


def for_men(file):
    return bool(MEN.search(os.path.splitext(file)[0]))


def theme_of(file, rating=""):
    ends = "|".join(re.escape(x) for x in (rating, *store.RATINGS[::-1]) if x)
    return re.sub(r"^\d+_", "", re.sub(f"_({ends})$", "", MEN.sub("", os.path.splitext(file)[0]), flags=re.I))


def _files():
    root, out = store.settings()["prompts"], []
    for kind in (*KEEP[:2], *store.ratings()):
        d = os.path.join(root, kind)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.lower().endswith(".txt"):
                p = os.path.join(d, f)
                out.append((kind, f, p, os.path.getmtime(p)))
    return tuple(out)


def base(name):
    """Whose outfit it is: Name (2) is another one of Name."""
    return re.sub(r" \(\d+\)$", "", name)


TONE = re.compile(r"\b(?:skin(?:ned)?|tan(?:ned)?)\b(?! ?lines?)|(?:^|, *)\(*(?:body fur|furry|fur|scales|robot|android|skeleton)\b", re.I)
NOT_TONE = re.compile(r"\b(?:shiny|freckled|smooth|soft|oily|wet|scarred|glossy|sweaty) skin\b", re.I)


def toned(look, tone="fair skin"):
    """A look that always says what the skin is like. Without a word for it the model draws fair skin (measured in 317 pictures), so for somebody who is there already it says that."""
    return look if not look.strip() or TONE.search(NOT_TONE.sub("", look)) else f"{look.rstrip(' ,')}, {tone}"


class Data:
    def __init__(self, files):
        self.people = {}   # name -> {name, theme, job, look}
        self.scenes = {}   # (theme, rating) -> {name: outfit, expression and pose}
        self.themes = {}   # theme -> its own prompt
        self.shared = {}   # rating or (theme, rating) -> (shared prompt, negative)
        also, found, saved = {}, {}, store.read_json(os.path.join(store.DATA, "themes.json"), {})
        for kind, f, p, stamp in files:
            if kind == "themes":
                with open(p, encoding="utf-8-sig") as t:
                    self.themes[theme_of(f)] = store.filled(", ".join(x.strip().strip(",") for x in t.read().splitlines() if x.strip() and not x.lstrip().startswith("#")))
                continue
            rows, parts = _read(p, stamp)
            if kind == "characters":
                for label, look in rows:
                    name, _, job = (x.strip() for x in label.partition(","))
                    self.people.setdefault(name, {"name": name, "theme": theme_of(f), "job": job, "look": look})
                continue
            theme = theme_of(f, kind)
            both = (parts.get("COMMON PROMPT", "").replace("{sticker}", store.MARK), parts.get("NEGATIVE", ""))
            if f.lower() == "rules.txt":
                continue
            if f.lower() == "rating.txt":
                self.shared[kind] = both
                continue
            if both[0]:
                found.setdefault(kind, []).append((theme, both))
            here = self.scenes.setdefault((theme, kind), {})
            for label, text in rows:
                p4 = [x.strip() for x in label.split(",")]
                name = p4[0]
                if len(p4) > 2 or len(p4) == 2 and p4[1] in (kind, *store.RATINGS):  # an older list: the prompt is still in one piece
                    first = (tags(text) or [""])[0]
                    look, text = split(text, name, first if re.fullmatch(r"[A-Z][\w'-]+(?: [A-Z][\w'-]+)+", first) else name)
                    if name not in self.people:
                        name = also.get(name, name)  # the same person, under the spelling of another list
                    if name not in self.people:
                        self.people[name] = {"name": name, "theme": theme, "job": p4[3] if len(p4) > 3 else "", "look": look}
                    also.setdefault(first, name)
                k, n = name, 1  # a name can be in a list more than once: the others are Name (2), Name (3)
                while k in here and here[k] != text:
                    n += 1
                    k = f"{name} ({n})"
                here[k] = text
        for kind, all_ in found.items():
            self.shared.setdefault(kind, Counter(b for _, b in all_).most_common(1)[0][0])
            self.shared.update({(t, kind): b for t, b in all_ if b != self.shared[kind]})
        for t, p in saved.items():
            self.themes.setdefault(t, p)
        for rows in self.scenes.values():
            for name, text in rows.items():
                mine = [x for x in tags(text) if BODY.match(x)] if base(name) in self.people else []
                if mine:
                    p = self.people[base(name)]
                    p["look"] = ", ".join([*tags(p["look"]), *(x for x in mine if x not in tags(p["look"]))])
                    rows[name] = ", ".join(x for x in tags(text) if x not in mine)
        self.scenes = {k: v for k, v in self.scenes.items() if v}
        for p in self.people.values():
            p["look"] = toned(p["look"])
            p["man"] = store.man(p["look"])


_last, _looked = (None, None), -9.0


def data():
    """Everything in the prompts folder. Looks for changed files at most once a second."""
    global _last, _looked
    if _last[1] and time.monotonic() - _looked < 1:
        return _last[1]
    files = _files()
    key = (files, os.path.getmtime(p) if os.path.exists(p := os.path.join(store.DATA, "themes.json")) else 0)
    with lock:
        if _last[0] != key:
            _last = (key, Data(files))
        _looked = time.monotonic()
        return _last[1]


# ---------------------------------------------------------------- mixing
def shared(theme, rating):
    """(shared prompt, negative): the prompt of the rating with the theme's tags in it, and the one negative of everything."""
    d = data()
    common, _ = d.shared.get((theme, rating)) or d.shared.get(rating) or d.shared.get((theme, "sfw")) or d.shared.get("sfw") or (store.COMMON, "")
    extra = d.themes.get(theme)
    if extra:
        a, mark, b = common.partition(store.MARK)
        common = ", ".join(x for x in (p.strip().strip(",").strip() for p in ((a, store.MARK, extra, b) if mark else (a, extra))) if x)
    return common, store.negative()


def own_outfits(theme, rating, man=False):
    """{name: outfit} that the lists have for this theme and rating: those of the men, or those of the women."""
    d = data()
    return {n: x for n, x in d.scenes.get((theme, rating), {}).items() if d.people.get(base(n), {}).get("man", False) == man}


def outfits(theme, rating, man=False):
    """{name: outfit} of a theme. A rating that has none for it uses the sfw ones."""
    return own_outfits(theme, rating, man) or own_outfits(theme, "sfw", man)


def outfit(name, theme, rating, want="", look=""):
    """(whose, outfit). An outfit of somebody else brings what belongs to its role, such as the ears of an elf, unless the look has its own. want: '' is her own, if she has one in this theme, otherwise a new one; 'auto': a new one, made from the words of the theme ('auto:7' gives number 7 again);
    'random': the one of somebody else; or the name of somebody."""
    man = store.man(look or data().people.get(name, {}).get("look"))
    pool = outfits(theme, rating, man)
    got = ""
    if want.startswith("auto") and want not in pool or not want and name not in pool or not pool:
        got = want if re.fullmatch(r"auto:\d{1,9}", want) else f"auto:{random.randrange(1, 10 ** 9)}"
        who, scene = rules.make(theme, rating, got[5:], man)
    else:
        who = want if want in pool else name if not want else random.choice([n for n in pool if base(n) in store.people_of(store.current())] or list(pool))
        scene = rules.fit(pool[who], theme, rating, man)
    if base(who) != name:
        have, theirs = tags(look or data().people.get(name, {}).get("look")), tags(data().people.get(base(who), {}).get("look"))
        extra = [x for kind in TRAITS.values() if not any(kind.search(y) for y in have) for x in theirs if kind.search(x)]
        if extra:
            first, *rest = tags(scene) or [""]
            scene = ", ".join(x for x in (first, *extra, *rest) if x)
    return got or who, scene


def join(look, scene):
    look, scene = tags(look), tags(scene)
    seen = []
    for x in [*scene[:1], *look, *scene[1:]]:  # the role comes first, such as 'fantasy elf'
        if x not in seen:
            seen.append(x)
    return ", ".join(seen)


def person(name):
    p = data().people.get(name)
    if not p:
        raise store.Problem(f"{name} was not found in the character lists.")
    return p


def label(name, theme, rating, d=None):
    """Her name, rating and theme, and her job when she is in her own theme."""
    p = (d or data()).people.get(name) or {}
    return ", ".join(x for x in (name, rating, theme, p.get("job", "") if p.get("theme") == theme else "") if x)


def mix(name, theme, rating, want="", text="", whole=False):
    """text: the prompt of a new character, instead of a name. whole: it still has clothes and a pose in it, that make way for the outfit."""
    man = store.man(data().people.get(name, {}).get("look") if name else text)
    common, negative = shared(theme, rating)
    pool = outfits(theme, rating, man)
    out = {"prompt": "", "common": common, "negative": negative, "outfit": "", "scene": "", "own": name in pool, "lent": not own_outfits(theme, rating, man) and not rules.dressed_for(theme, rating, man), "man": man, "label": "",
           "outfits": [{"name": n, "job": data().people.get(base(n), {}).get("job", "")} for n in pool]}
    if name:
        p = person(name)
        out.update(store.character_appearance(name))
        out["outfit"], out["scene"] = outfit(name, theme, rating, want)
        out.update(prompt=join(p["look"], out["scene"]), label=label(name, theme, rating))
    elif text:
        out["outfit"], out["scene"] = outfit("", theme, rating, want, split(text)[0])
        out["prompt"] = join(split(text)[0] if whole else text, out["scene"]) if out["scene"] else text
    return out


# ---------------------------------------------------------------- intimate details
# Picked at random when a character is made, and kept with them like the look. A first picture in PG or PG13 does not have them:
# they go into the pictures of the ratings above PG, each rating only the ones it has in its own lists.
CLOSE = 1.2  # how strongly they count


def _intimate_file():
    return os.path.join(store.settings()["prompts"], "intimate.json")


def intimate(name):
    all_ = store.read_json(_intimate_file(), {})
    return tags(next((v for k, v in all_.items() if store._plain(k) == store._plain(name)), ""))


def keep_intimate(name, text):
    got = [x for x in tags(store.booru(str(text or "")).replace("|", " ")) if not store.YOUNG.search(x)]
    with lock:
        all_ = store.read_json(_intimate_file(), {})
        all_.pop(name, None)
        if got:
            all_[name] = ", ".join(got)
        store.write_json(_intimate_file(), all_)


def with_intimate(text, name, rating, new=""):
    """A prompt with the intimate details of this character that fit the rating, at 1.2. One that has an influence of its own keeps it.
    new: what was chosen for somebody who has none saved."""
    more = {rules.same(bare(x)): x if x != bare(x) else f"({x}:{CLOSE:g})" for x in intimate_for(name, rating, store.man(text), new)}
    if not more:
        return text.strip().strip(",")
    had = tags(text)
    left = [x for x in had if x != bare(x) or rules.same(x) not in more]  # there without an influence: it gets the one of the character
    have = {rules.same(bare(x)) for x in left}
    return ", ".join([*left, *(x for k, x in more.items() if k not in have)])


def rename_intimate(old, new):
    with lock:
        all_ = store.read_json(_intimate_file(), {})
        hit = next((k for k in all_ if store._plain(k) == store._plain(old)), None)
        if hit is not None:
            all_[new] = all_.pop(hit)
            store.write_json(_intimate_file(), all_)


def intimate_for(name, rating, man=False, new=""):
    """The saved intimate details of a character that fit this rating: never in PG and PG13. A tag no rating has in its lists goes into R and 18+."""
    mine = intimate(name) or tags(new)
    if not mine or rating in ("sfw", "nsfw") or rating not in store.ratings():
        return []
    words_of = lambda r: {rules.same(x) for g in rules.rules("rating", r, man).values() for x, v in g["terms"].items() if v}
    here, known = words_of(rating), set().union(*(words_of(r) for r in store.ratings()))
    top = rating in ("nsfw+", "nsfw++") or store.ratings()[-1] == rating
    return [x for x in mine if rules.same(bare(x)) in here or top and rules.same(bare(x)) not in known]


# ---------------------------------------------------------------- writing
def _add(folder, theme, line, head, rating="", man=False):
    d = os.path.join(store.settings()["prompts"], folder)
    os.makedirs(d, exist_ok=True)
    f = next((x for x in sorted(os.listdir(d)) if x.lower().endswith(".txt") and x.lower() not in store.FIXED and theme_of(x, rating) == theme and for_men(x) == man), f"{theme}{' (men)' if man else ''}.txt")
    p, lines = os.path.join(d, f), []
    if os.path.exists(p):
        with open(p, encoding="utf-8-sig") as t:
            lines = t.read().splitlines()
    at = max((i for i, x in enumerate(lines) if "|" in x and not x.lstrip().startswith("#")), default=None)
    if at is None:
        lines += [head]
        at = len(lines) - 1
    lines.insert(at + 1, line)
    write(p, "\n".join(lines) + "\n")


def write(p, text):
    with open(p + ".tmp", "w", encoding="utf8") as f:
        f.write(text)
    os.replace(p + ".tmp", p)
    global _looked
    _looked = -9.0


def learn(name, theme, rating, prompt, job="", own="", close=""):
    """A new character that was kept goes into the lists, so she can be mixed with other themes and ratings. own: the look the person chose; otherwise it comes from the prompt."""
    clean = lambda x: re.sub(r"[|,\r\n]+", " ", x or "").strip()
    name, job = clean(name), clean(job)
    with lock:
        if not name or name in data().people:
            if name and close and not intimate(name):  # the first intimate details of somebody who was there already. They don't change after that
                keep_intimate(name, close)
            return False
        look, scene = split(store.booru(prompt).replace("|", " "), name)
        look = ", ".join(tags(store.booru(own).replace("|", " "))) or look
        if not look:
            return False
        _add("characters", theme, f"{name}{', ' + job if job else ''} | {look}", "--- CHARACTERS ---", man=store.man(look))
        if scene:
            _add(rating, theme, f"{name} | {scene}", "--- OUTFITS ---", rating, store.man(look))
    if close:
        keep_intimate(name, close)
    return True


def drop(name):
    """Takes a ready-made character off the lists, because somebody new has that name."""
    with lock:
        d = os.path.join(store.settings()["prompts"], "characters")
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.lower().endswith(".txt"):
                q = os.path.join(d, f)
                with open(q, encoding="utf-8-sig") as t:
                    lines = t.read().splitlines()
                left = [x for x in lines if "|" not in x or x.lstrip().startswith("#") or x.partition("|")[0].strip().lstrip("! ").partition(",")[0].strip() != name]
                if len(left) < len(lines):
                    write(q, "\n".join(left) + "\n")


def look_of(text):
    """Only how somebody looks, from a whole prompt: without clothes, pose and expression."""
    import pick
    return pick.look(text)


def save_theme(theme, prompt):
    d = os.path.join(store.settings()["prompts"], "themes")
    os.makedirs(d, exist_ok=True)
    f = next((x for x in sorted(os.listdir(d)) if x.lower().endswith(".txt") and theme_of(x) == theme), f"{theme}.txt")
    write(os.path.join(d, f), f"# Everybody in the theme {theme} gets these tags.\n{prompt}\n")


def export(to):
    """Writes everything as separate character, theme and rating files into a new folder."""
    d, names = data(), {}
    for kind, f, _, _ in _files():
        if kind not in KEEP and f.lower() not in store.FIXED:
            names.setdefault(theme_of(f, kind), re.sub(f"_{re.escape(kind)}$", "", MEN.sub("", f[:-4]), flags=re.I))
    def put(folder, file, text):
        os.makedirs(os.path.join(to, folder), exist_ok=True)
        with open(os.path.join(to, folder, file), "x", encoding="utf8") as out:
            out.write(text)
    for t, file in names.items():
        rows = [p for p in d.people.values() if p["theme"] == t]
        if rows:
            put("characters", file + ".txt", f"# The characters of {t}: who they are and how they look, without clothes or pose.\n# Name, job | look\n\n--- CHARACTERS ---\n"
                + "".join(f"{p['name']}{', ' + p['job'] if p['job'] else ''} | {p['look']}\n" for p in rows))
        put("themes", file + ".txt", f"# Everybody in the theme {t} gets these tags.\n{d.themes.get(t, '')}\n")
    for r in store.ratings():
        common, negative = d.shared.get(r, ("", ""))
        if common:
            put(r, "rating.txt", f"# What every {r} picture gets. {{prompt}} marks where the character goes.\n\n--- COMMON PROMPT ---\n{common}\n\n--- NEGATIVE ---\n{negative}\n")
        for (t, g), rows in d.scenes.items():
            if g == r:
                own = d.shared.get((t, r))
                put(r, names[t] + ".txt", f"# Outfits, expressions and poses of {t}, for {r}. Anybody can wear them.\n# Whose it is | outfit, expression, pose\n\n"
                    + (f"--- COMMON PROMPT ---\n{own[0]}\n\n--- NEGATIVE ---\n{own[1]}\n\n" if own else "") + "--- OUTFITS ---\n" + "".join(f"{base(n)} | {x}\n" for n, x in rows.items()))


import invent  # noqa: E402  (these need the functions above)
import rules  # noqa: E402
