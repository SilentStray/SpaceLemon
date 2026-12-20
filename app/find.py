"""Finding pictures in the library by the booru tags of the prompt they were made with."""
import re
import threading

import mix
import store

_seen, _lock = {}, threading.Lock()  # {path: (stamp, tags)}


def plain(tag):
    """One tag as it is compared: (long_hair:1.2) -> long hair"""
    tag = re.sub(r":[\d.]+(?=\W*$)", "", str(tag).replace("\\", "").replace("_", " ").lower())
    inner = re.fullmatch(r"[\s({\[]*(.*?)[\s)}\]]*", tag)[1]
    return " ".join((inner + ")" if inner.count("(") > inner.count(")") else inner).split())  # hat (fantasy) keeps its bracket


def split(text):
    return [x for x in (plain(t) for t in re.split(r"[,\n|]", store.booru(text))) if x]


def of(x):
    """The tags of one picture from the library, and of its background."""
    p = store.prompt_of(x["f"])
    if p["source"] == "look":  # only how the character looks is known, not this outfit
        return set(split(mix.split(p["prompt"], x["name"])[0]))
    return {t for t in split(f"{p['prompt']}, {p.get('scene') or ''}") if t != x["name"].lower() and t != "{name}"}


def index():
    """{picture: its tags}. Every prompt is read once, and again only when the picture or the lists change."""
    root, lists, out = store.settings()["library"], mix.data(), {}
    with _lock:
        for x in store.library():
            key, stamp = (root, x["f"]), (x["t"], lists)
            old = _seen.get(key)
            if not old or old[0][0] != stamp[0] or old[0][1] is not lists:
                try:
                    old = stamp, of(x)
                except (OSError, store.Problem):  # moved or removed meanwhile
                    continue
                _seen[key] = old
            out[x["f"]] = old[1]
        for key in [k for k in _seen if k[0] != root or k[1] not in out]:
            del _seen[key]
    return out


def _fits(want, have, start):
    return re.search(rf"(?<!\w){re.escape(want)}" + ("" if start else r"(?!\w)"), have)


def pictures(text):
    """The pictures that have every tag, as a whole word: "hat" also finds "witch hat". A minus leaves pictures out.
    The last tag may still be half typed: then it is enough when a tag begins like that."""
    text = store.booru(text)
    words = [x.strip() for x in re.split(r"[,\n]", text)]
    open_ = bool(words and words[-1])
    want = [(w.startswith("-"), plain(w.lstrip("- "))) for w in words]
    all_ = index()
    known = {t for tags in all_.values() for t in tags}
    left = set(all_)
    for i, (out, w) in enumerate(want):
        if not w:
            continue
        hit = {t for t in known if _fits(w, t, False)}
        if not hit and open_ and i == len(want) - 1:
            if out:  # nothing is left out by half a word
                continue
            hit = {t for t in known if _fits(w, t, True)}
        left = {f for f in left if bool(all_[f] & hit) != out}
    return [f for f in all_ if f in left]


def tags(q, limit=12):
    """Tags that are in the library and fit what was typed, with the number of pictures."""
    q, n = plain(str(q or "").lstrip("- ")), {}
    if len(q) < 2:
        return []
    for have in index().values():
        for t in have:
            if len(t) <= 40 and _fits(q, t, True):
                n[t] = n.get(t, 0) + 1
    return [{"tag": t, "n": c} for t, c in sorted(n.items(), key=lambda x: (not x[0].startswith(q), -x[1], x[0]))[:limit]]
