"""Sticker sheets for Cricut Print Then Cut: what is on them, how they look, the files to upload."""
import io
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage as ndi

import store

GAP_CM, DPI = 0.4, 300
SIZES = {"A4": (21.0, 29.7), "US Letter": (21.59, 27.94), "A5": (14.8, 21.0), "A3": (29.7, 42.0), "US Legal": (21.59, 35.56), "Tabloid": (27.94, 43.18),
         "Photo 5 x 7 in": (12.7, 17.78), "Photo 4 x 6 in": (10.16, 15.24), "12 x 12 in": (30.48, 30.48), "A2": (42.0, 59.4)}
# which Cricut machines take the page for Print Then Cut (help.cricut.com, "How large can I Print Then Cut?", December 2026)
CRICUT = {"A4": "", "US Letter": "", "US Legal": "Explore, Maker or Venture", "Tabloid": "Explore, Maker or Venture", "A3": "Explore, Maker or Venture",
          "12 x 12 in": "Venture", "A2": "Venture"}
# kept free for the cutting marks: 1.8 cm at the sides and 3 cm at the top and bottom, because the marks take the corners
SIDES_CM, ENDS_CM = 3.6, 6.0
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")


def px(cm):
    return round(cm / 2.54 * DPI)


def page_of(p):
    """A checked page size. p: {name, w, h}; a known name sets the size, turned when w is more than h."""
    p = p or {}
    name = p.get("name") if p.get("name") in SIZES or p.get("name") == "Custom" else "A4"
    try:
        w, h = float(p.get("w") or 0), float(p.get("h") or 0)
    except (TypeError, ValueError):
        raise store.Problem("Check the width and height of the page.") from None
    if name != "Custom":
        w, h = sorted(SIZES[name], reverse=w > h)
    elif not (8 <= w <= 61 and 10 <= h <= 72):
        raise store.Problem("A page can be 8 to 61 cm wide and 10 to 72 cm high.")
    return {"name": name, "w": round(w, 2), "h": round(h, 2)}


def layout(page, height):
    """(columns, rows, width of one place in cm) for stickers of this height."""
    W, H = page["w"] - SIDES_CM, page["h"] - ENDS_CM
    least = max(min(height * 1.04, 5.2), height * .7)
    cols, rows = int((W + GAP_CM + .001) / (least + GAP_CM)), int((H + GAP_CM + .001) / (height + GAP_CM))
    if cols < 1 or rows < 1:
        raise store.Problem(f"Characters of {height:g} cm don't fit on this page. Make them smaller or choose a bigger page.")
    return cols, rows, round((W - GAP_CM * (cols - 1)) / cols, 3)


def cricut_note(page):
    if page["name"] in CRICUT:
        m = CRICUT[page["name"]]
        return f"Print Then Cut on this size needs a Cricut {m}. A Joy Xtra takes A4 and US Letter." if m else ""
    return "Check in Design Space that your Cricut takes this size for Print Then Cut. A Joy Xtra takes A4 and US Letter."


def load(path):
    with Image.open(path) as f:
        im = ImageOps.exif_transpose(f).convert("RGBA")
    im.thumbnail((2600, 2600), Image.LANCZOS)
    if im.getchannel("A").getextrema()[0] == 255:  # no transparency: clear white from the edges
        light = np.pad(np.asarray(im.convert("RGB")).min(2) >= 240, 1, constant_values=True)
        lab, _ = ndi.label(light)
        im.putalpha(Image.fromarray(np.where(lab == lab[0, 0], 0, 255)[1:-1, 1:-1].astype("uint8")))
    box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    if not box:
        raise store.Problem(f"{os.path.basename(path)} is blank.")
    return im.crop(box)


def cut_sticker(path, height_cm, border_mm, cell_w, colour):
    """(picture with its border, notes)"""
    im, notes, b = load(path), [], px(border_mm / 10)
    k = min((px(height_cm) - 2 * b - 2) / im.height, (px(cell_w) - 2 * b - 2) / im.width)
    if k > 1.15:
        notes.append("low resolution, may print soft")
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    art = Image.new("RGBA", (im.width + 2 * b + 2, im.height + 2 * b + 2))
    art.paste(im, (b + 1, b + 1))
    if b:
        solid = ndi.binary_fill_holes(np.asarray(art.getchannel("A")) > 100)  # no cuts inside a sticker
        d = ndi.gaussian_filter(ndi.distance_transform_edt(~solid), 3)
        a = ndi.binary_fill_holes(d < b)
        alpha = np.maximum(np.clip(b + .5 - d, 0, 1), a & (d < b - 1)) * 255
        alpha[ndi.binary_erosion(a, iterations=2)] = 255
        base = Image.new("RGBA", art.size, colour)
        base.putalpha(Image.fromarray(alpha.round().astype("uint8")))
        art = Image.alpha_composite(base, art)
    pieces = ndi.label(np.asarray(art.getchannel("A")) > 100)[1]
    if pieces > 1 and b:  # only a sticker sheet is cut out along the border
        notes.append(f"has {pieces} separate pieces and will cut as {pieces} stickers")
    return art, notes


@lru_cache(maxsize=120)
def _cut(path, stamp, height_cm, border_mm, cell_w, colour):
    return cut_sticker(path, height_cm, border_mm, cell_w, colour)


def cut(path, height_cm, border_mm, cell_w, colour="#ffffff"):
    return _cut(path, os.path.getmtime(path), height_cm, border_mm, cell_w, colour)


def colour_of(v):
    return v.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", str(v or "")) else "#ffffff"


def source(slot):
    return LOGO if slot.get("logo") else store.sticker_path(slot["sticker"])


@lru_cache(maxsize=600)
def _cell(path, stamp, height_cm, border_mm, cell_w, colour):
    """One place on the sheet, at screen size: exactly what gets printed there."""
    art = cut(path, height_cm, border_mm, cell_w, colour)[0]
    cell = Image.new("RGBA", (px(cell_w), px(height_cm)))
    cell.alpha_composite(art, ((cell.width - art.width) // 2, (cell.height - art.height) // 2))
    cell.thumbnail((520, 520), Image.LANCZOS)
    out = io.BytesIO()
    cell.save(out, "PNG", compress_level=3)
    return out.getvalue()


def cell(path, height_cm, border_mm, cell_w, colour):
    return _cell(path, os.path.getmtime(path), height_cm, border_mm, cell_w, colour_of(colour))


# ---------------------------------------------------------------- saved sheets
def _file(sid):
    if not re.fullmatch(r"[0-9a-f]{10}", sid or ""):
        raise store.Problem("Sheet not found.")
    return store.own("sheets", sid + ".json")


def get(sid):
    s = store.read_json(_file(sid), None)
    if not s:
        raise store.Problem("Sheet not found.")
    return s


def all_sheets():
    d = store.own("sheets")
    out = [store.read_json(os.path.join(d, f), None) for f in os.listdir(d) if f.endswith(".json")] if os.path.isdir(d) else []
    out = [shape(s) for s in out if s]
    return sorted(out, key=lambda s: -s["changed"])


def shape(s):
    """Adds the columns, rows and width that follow from the page. Sheets from before there were page sizes are A4."""
    page = page_of(s.get("page"))
    c, r, w = layout(page, s["height"])
    slots, was = s["slots"], int(s.get("per") or 12)
    if was != c * r:
        slots = reflow(slots, was, c * r)
    return {**s, "sticker": s.get("sticker", True), "colour": colour_of(s.get("colour")), "slots": slots, "per": c * r, "page": page, "cols": c, "rows": r, "cell_w": w, "note": cricut_note(page) if s.get("sticker", True) else ""}


def reflow(slots, old, new):
    """The same stickers in the same order on pages with another number of places."""
    logos = min(sum(bool(x and x.get("logo")) for x in slots[:old]), new // 3)
    rest, out = [x for x in slots if x and not x.get("logo")], []
    per = new - logos
    for i in range(0, max(1, len(rest)), per):
        page = rest[i:i + per]
        out += page + [None] * (per - len(page)) + [{"logo": True} for _ in range(logos)]
    return out


def save(s):
    """Checks a sheet and stores it. Ratings never share a sheet."""
    slots = []
    for x in s.get("slots", []):
        if not x:
            slots.append(None)
        elif x.get("logo"):
            slots.append({"logo": True})
        else:
            store.inside(store.settings()["library"], x["sticker"])
            slots.append({"sticker": x["sticker"]})
    page = page_of(s.get("page"))
    try:
        height, border = min(30.0, max(1.0, float(s.get("height", 5)))), min(8.0, max(0.0, float(s.get("border", 3))))
    except (TypeError, ValueError):
        raise store.Problem("Check the height and the border.") from None
    cols, rows, _ = layout(page, height)
    per, was = cols * rows, int(s.get("per") or 12)
    if was != per and any(slots):
        slots = reflow(slots, was, per)
    while len(slots) % per or not slots:
        slots.append(None)
    if len(slots) > per * 40:
        raise store.Problem("That is more than 40 pages. Split it into smaller sheets.")
    ratings = {store.rating_of(x["sticker"]) for x in slots if x and "sticker" in x}
    if len(ratings) > 1:
        raise store.Problem("Ratings can't share a sheet: " + " and ".join(store.shown(x) for x in sorted(ratings)) + ".")
    new = {"id": s.get("id") or uuid.uuid4().hex[:10], "name": (str(s.get("name") or "").strip() or "Character sheet")[:80],
           "rating": next(iter(ratings), s.get("rating") or ""), "height": height, "border": border, "sticker": bool(s.get("sticker", True)),
           "colour": colour_of(s.get("colour")), "page": page, "per": per, "slots": slots, "changed": time.time()}
    store.write_json(_file(new["id"]), new)
    return shape(new)


def auto(name, theme, rating, chars, logos, height, border, page=None, sticker=True, colour=None, pictures=None):
    """A new sheet with the newest sticker of every character, or with these pictures."""
    if pictures:
        for f in pictures:
            store.sticker_path(f)
        found = sorted({store.rating_of(f) for f in pictures})
        if len(found) > 1:
            raise store.Problem("Ratings can't share a sheet: " + " and ".join(found) + ".")
        rating, name = found[0], name or "Character sheet"
    elif rating not in store.known():
        raise store.Problem("Choose one rating for the sheet.")
    newest = {}
    for x in store.library():
        if x["theme"] == theme and x["rating"] == rating and (not chars or x["name"] in chars):
            if x["name"] not in newest or x["t"] >= newest[x["name"]]["t"]:
                newest[x["name"]] = x
    files = [{"sticker": f} for f in pictures or [x["f"] for x in newest.values()]]
    page = page_of(page)
    cols, rows, _ = layout(page, height)
    total = cols * rows
    two = min(2, total // 3) if logos else 0
    per, slots = total - two, []
    for i in range(0, max(1, len(files)), per):
        some = files[i:i + per]
        slots += some + [None] * (per - len(some)) + [{"logo": True}] * two
    return save({"name": name or f"{theme} {store.shown(rating)}", "rating": rating, "slots": slots, "height": height, "border": border, "sticker": sticker, "colour": colour, "page": page, "per": total})


def users_of(rel, but=None):
    return [s["name"] for s in all_sheets() if s["id"] != but and any(x and x.get("sticker") == rel for x in s["slots"])]


def swap(sid, old, new):
    s = get(sid)
    for x in s["slots"]:
        if x and x.get("sticker") == old:
            x["sticker"] = new
    return save(s)


def swap_all(old, new):
    """Another picture takes the place of this one on every sheet."""
    for s in all_sheets():
        if any(x and x.get("sticker") == old for x in s["slots"]):
            swap(s["id"], old, new)


def take_off(rel):
    """Empties the places of a picture on every sheet. -> [[sheet, place]], to put it back"""
    out = []
    for s in all_sheets():
        at = [i for i, x in enumerate(s["slots"]) if x and x.get("sticker") == rel]
        if at:
            out += [[s["id"], i, s["slots"][i]] for i in at]
            for i in at:
                s["slots"][i] = None
            save(s)
    return out


def put_on(places):
    """The other way round. A place that was filled in the meantime stays as it is."""
    for sid, i, slot in places:
        try:
            s = get(sid)
        except store.Problem:  # the sheet is gone
            continue
        if i < len(s["slots"]) and not s["slots"][i]:
            s["slots"][i] = slot
            save(s)


def delete(sid):
    p = _file(sid)
    get(sid)
    d = store.own("removed", "_sheets")
    os.makedirs(d, exist_ok=True)
    os.replace(p, os.path.join(d, os.path.basename(p)))


def export(sid):
    """Writes the pages as PNG files with transparent background, ready for Design Space."""
    s = shape(get(sid))
    COLS, ROWS, cw = s["cols"], s["rows"], s["cell_w"]
    SLOTS, CELL_W = COLS * ROWS, px(cw)
    os.makedirs(store.EXPORTS, exist_ok=True)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", s["name"]).strip(" .") or "sheet"
    ch, g, files, notes = px(s["height"]), px(GAP_CM), [], []
    with ThreadPoolExecutor(6) as pool:
        for p in range(0, len(s["slots"]), SLOTS):
            page = s["slots"][p:p + SLOTS]
            if not any(page):
                continue
            paths = {}
            for i, x in enumerate(page):
                if x:
                    try:
                        paths[i] = source(x)
                    except store.Problem:
                        raise store.Problem(f"Page {p // SLOTS + 1}, place {i + 1}: that character is no longer in Characters. Replace it first.")
            uniq = list(dict.fromkeys(paths.values()))
            done = dict(zip(uniq, pool.map(lambda f: cut(f, s["height"], s["border"] if s["sticker"] else 0, cw, s["colour"]), uniq)))
            sheet = Image.new("RGBA", (COLS * CELL_W + (COLS - 1) * g, ROWS * ch + (ROWS - 1) * g))
            for i, f in paths.items():
                art, n = done[f]
                sheet.alpha_composite(art, (i % COLS * (CELL_W + g) + (CELL_W - art.width) // 2, i // COLS * (ch + g) + (ch - art.height) // 2))
                notes += [m for t in n if (m := f"Page {p // SLOTS + 1}, place {i + 1}: {t}") not in notes]
            sheet = sheet.crop(sheet.getchannel("A").getbbox())  # Design Space trims empty edges, so the width must be the trimmed one
            w, h = sheet.width / DPI * 2.54, sheet.height / DPI * 2.54
            fn = f"{name} - page {p // SLOTS + 1}" + (f" - SET WIDTH {w:.2f}cm" if s["sticker"] else "") + ".png"
            for old in os.listdir(store.EXPORTS):  # an earlier export of this same page with another width
                if re.fullmatch(re.escape(f"{name} - page {p // SLOTS + 1}") + r"( - SET WIDTH [\d.]+cm)?\.png", old) and old != fn:
                    os.remove(os.path.join(store.EXPORTS, old))
            sheet.save(os.path.join(store.EXPORTS, fn), dpi=(DPI, DPI), compress_level=4)
            files.append({"file": fn, "w": round(w, 2), "h": round(h, 2)})
    if not files:
        raise store.Problem("The sheet is empty.")
    return {"files": files, "notes": notes, "folder": store.EXPORTS, "page": s["page"], "size_note": s["note"]}
