"""Drawing styles: the same character as a 90s anime, a watercolour, a chibi ... A style is only words, added when a picture is drawn.
It is kept with the picture, apart from its prompt, so a new version has the same style and another one can be chosen at any time."""
import os
import re

import store
import wall

PICTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "styles")
ONE = "(inset, panel, border, chibi inset, multiple views:1.15)"
# key: (name, what it looks like, words that are added, tags of the prompt that work against it, words to avoid)
STYLES = {
    "anime90": ("90s anime", "Hand-painted colours and sharp shadows, like a series from the 1990s", r"(1990s \(style\), retro artstyle:1.3), anime screencap, anime coloring", "thick outlines", ""),
    "anime80": ("80s anime", "Big hair, simple shading and soft film grain", r"(1980s \(style\), retro artstyle:1.25), anime coloring, film grain", "thick outlines", ""),
    "chibi": ("Chibi", "A small body with a big head. Good for stickers. For PG pictures", "(chibi, big head, small body:1.25), super deformed", "", "(nsfw, nude, cleavage, underwear, suggestive:1.3), " + ONE),
    "watercolour": ("Watercolour", "Soft paint on paper", r"(watercolor \(medium\), traditional media:1.3), watercolor painting, soft colors, paper texture", "thick outlines", "3d, cel shading"),
    "comic": ("Bold comic", "Thick black lines and flat colours, like an American comic", r"(western comics \(style\), bold lineart:1.25), flat color, ink shading", "", "3d, soft shading, " + ONE),
    "flat": ("Flat colours", "Clean lines, few colours and no shading", "(flat color, minimalist, vector art:1.3), clean lines, limited palette", "", "gradient, 3d, detailed shading"),
    "pastel": ("Soft pastel", "Light, dreamy colours and thin lines", "(pastel colors, soft shading:1.3), dreamy, light colors, thin lines", "thick outlines", "dark, high contrast"),
    "ink": ("Ink", "Black and white like a manga page. Strong colours in the tags stay as accents", "(monochrome, greyscale:1.3), manga, lineart, screentones, ink", "", "(colorful:1.2)"),
    "paint": ("Oil painting", "Visible brush strokes and strong light", r"(painterly, oil painting \(medium\):1.25), visible brush strokes, dramatic lighting", "thick outlines", "flat color, cel shading, lineart"),
    "pixel": ("Pixel art", "Like a character from a 16-bit game", "(pixel art:1.2)", "thick outlines", ONE),
    "figure": ("3D figure", "Like a painted collector's figure", r"(3d, blender \(medium\), figure:1.2), toon shading, soft studio lighting", "thick outlines", "flat color, lineart, machine, furniture"),
}
FREE = re.compile(r"^(?:monochrome|sketch|concept art|old|oldest|early|unfinished)$", re.I)  # in the negative prompt these work against most styles
CHIBI = re.compile(r"\bchibi\b|\bsuper deformed\b", re.I)
BARE = re.compile(r"\b(?:nude|naked|topless|bottomless|nipples?|areolae?|pussy|vagina|penis|sex|cum|orgasm|masturbat\w*|no (?:bra|panties)|uncensored|spread legs|undress\w*|lingerie|underwear)\b", re.I)


def rows():
    return [{"id": k, "name": v[0], "about": v[1]} for k, v in STYLES.items()]


def known(x):
    return x if x in STYLES else ""


def check(style, rating, prompt):
    """Chibi figures are small and round, so they are for everybody's eyes only."""
    if style != "chibi" and not CHIBI.search(prompt or ""):
        return
    if rating not in ("", None, "sfw") or BARE.search(prompt or ""):
        raise store.Problem("Chibi is only for PG pictures, with clothes on. Choose the rating PG or another style.")


def put(style, full, negative):
    """(prompt, negative) in this style."""
    if style not in STYLES:
        return full, negative
    _, _, add, off, avoid = STYLES[style]
    if off:
        full = wall.drop(full, re.compile(rf"^(?:{off})$", re.I))
    m = re.match(r"\((?:1girl|1boy|2girls|2boys)[^()]*\), ", full)  # how many people there are stays in front
    at = m.end() if m else 0
    return full[:at] + add + ", " + full[at:], ", ".join(x for x in (avoid, wall.drop(negative, FREE)) if x)


def details(style, detailers):
    """The detailers draw the face, eyes and hands in the same style."""
    if style not in STYLES:
        return detailers
    _, _, add, _, avoid = STYLES[style]
    return [{**r, "prompt": ", ".join(x for x in (add, r["prompt"]) if x), "avoid": ", ".join(x for x in (avoid, r["avoid"]) if x)} for r in detailers]


def ease(style):
    """How much of the usual strength a reference picture gets: it is drawn in the standard style, and would pull towards it."""
    return 1.0 if style not in STYLES else .15 if style == "chibi" else .35
