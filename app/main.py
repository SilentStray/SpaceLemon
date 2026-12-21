"""SpaceLemon Studio: design stickers, build sheets, fix a character on the sheet, export for Cricut."""
import asyncio
import base64
import ctypes
import io
import os
import socket
import subprocess
import sys
import time
from functools import lru_cache, partial

APP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP)

import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

import animate  # noqa: E402
import care  # noqa: E402
import clips  # noqa: E402
import detail  # noqa: E402
import edit  # noqa: E402
import engine as eng  # noqa: E402
import export as export_  # noqa: E402
import face  # noqa: E402
import find  # noqa: E402
import gaps  # noqa: E402
import heads  # noqa: E402
import loras  # noqa: E402
import mix
import packs  # noqa: E402
import parts  # noqa: E402
import pick
import pose  # noqa: E402
import read  # noqa: E402
import rename as rename_  # noqa: E402
import renew  # noqa: E402
import rules  # noqa: E402
import sheets  # noqa: E402
import store  # noqa: E402
import story  # noqa: E402
import card  # noqa: E402
import duo  # noqa: E402
import style  # noqa: E402
import upgrade  # noqa: E402
import wall  # noqa: E402
import wardrobe  # noqa: E402
import wear  # noqa: E402

PORT = int(os.environ.get("STUDIO_PORT") or 8170)  # another one only for trying things out
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
E = eng.Engine()
routes = web.RouteTableDef()


async def work(fn, *a):
    return await asyncio.get_running_loop().run_in_executor(None, partial(fn, *a))


THERE = lambda: True  # is the window still open?


@web.middleware
async def guard(request, handler):
    """Only this app's own window may use the app, no web page. Problems come back as plain text."""
    if request.host not in HOSTS or "Origin" in request.headers:
        return web.Response(status=403)
    if not THERE():  # the window was closed: a new one must not hold on to a server that is about to stop
        return web.Response(status=503)
    if request.method != "GET" and request.headers.get("X-Studio") != "1":
        return web.Response(status=403)
    try:
        return await handler(request)
    except store.Problem as e:
        return web.json_response({"problem": str(e)}, status=400)


def job(request):
    j = E.jobs.get(request.match_info["id"])
    if not j:
        raise store.Problem("That character is no longer waiting here.")
    return j


# ---------------------------------------------------------------- pages and pictures
@lru_cache(maxsize=3000)
def _thumb(path, stamp, size):
    with Image.open(path) as im:
        im = im.convert("RGBA")
        im.thumbnail((size, size))
        out = io.BytesIO()
        im.save(out, "PNG", compress_level=3)
        return out.getvalue()


def picture(data):
    return web.Response(body=data, content_type="image/png", headers={"Cache-Control": "no-cache"})


@routes.get("/img/thumb")
async def thumb(request):
    p = store.sticker_path(request.query["f"])
    return picture(await work(_thumb, p, os.path.getmtime(p), 240))


@routes.get("/img/head")
async def head(request):
    return web.FileResponse(await work(heads.head, request.query["f"]))


async def make_head(f):
    try:
        await work(heads.head, f)
    except (store.Problem, OSError, ValueError) as e:
        print("headshot", f, e)


async def upgrades():
    """Older libraries get the new way of keeping prompts, in the background."""
    try:
        await work(upgrade.everything, lambda: CLOSING)
    except Exception as e:  # the app works without it, and the next start tries again
        print("upgrade", type(e).__name__, e)


async def all_heads():
    """Makes the headshots that are still missing, quietly, when nothing is being drawn."""
    await asyncio.sleep(4)
    for x in await work(store.library):
        if x.get("head"):
            while E.live():
                await asyncio.sleep(2)
            await make_head(x["f"])
            await asyncio.sleep(.02)


@routes.get("/img/full")
async def full(request):
    return web.FileResponse(store.sticker_path(request.query["f"]))


@routes.get("/img/draft/{id}")
async def draft(request):
    return web.FileResponse(E.draft(job(request)))


@routes.get("/img/live/{id}")
async def live(request):
    n = E.frames.get(request.match_info["id"])
    return web.Response(body=n[2], content_type=n[1], headers={"Cache-Control": "no-store"}) if n else web.Response(status=404)


@routes.get("/img/cell")
async def cell(request):
    q = request.query
    p = sheets.LOGO if q.get("logo") else store.sticker_path(q["f"])
    return picture(await work(sheets.cell, p, min(30.0, max(1.0, float(q.get("h", 5)))), min(8.0, max(0.0, float(q.get("b", 3)))), min(60.0, max(1.0, float(q.get("w", 5.533)))), "#" + q.get("c", "ffffff")))


# ---------------------------------------------------------------- state, library, prompts
@routes.get("/api/state")
async def state(request):
    show = ("id", "status", "stage", "part", "old", "theme", "rating", "title", "seed", "mode", "sheet", "made", "error", "warn", "took", "phase", "batch", "kind", "rev", "step", "pose", "shape", "style", "duo", "scene", "light", "shot", "garment", "ref", "look", "prompt", "common", "negative", "negative_how", "negative_own", "model", "face_of", "w", "h", "quality", "seconds", "auto")
    s = store.settings()
    now = parts.NOW
    return web.json_response({"fetch": -1 if not now["busy"] else round(100 * now["done"] / max(1, now["total"])), "engine": E.message, "ready": E.ready, "review": s["review"], "preview": s["preview"], "crop": s["crop"], "play": s["play"], "face": s["face"], "clothes": s["clothes"], "notify": s["notify"], "updates": s["updates"], "tags": s["tags"],
                              "paused": E.paused, "until": E.until or 0, "left": sum(E.left(j) for j in E.live()), "stories": [{"id": s["id"], "title": s["title"], "stage": s["stage"], "part": s["part"]} for s in story.ALL.values() if s["making"]], "saved": SAVED[-20:],
                              "jobs": [{**{k: j.get(k) for k in show}, "whole": bool(j.get("whole")), "held": bool(j.get("after")) and not j.get("prompt_id"), "retry": E.may_restart(j), "left": E.left(j), "place": E.place(j), "redo": E.may_redo(j), "better": E.may_follow(j), "redoing": (j.get("redo") or {}).get("part", 0), "own_face": bool(j.get("face_new")) and os.path.isfile(face.file(j, eng.INPUT)), "frame": E.frames.get(j["id"], (0,))[0]} for j in sorted(E.jobs.values(), key=lambda j: j["made"]) if not j.get("tale")]})


@routes.get("/api/models")
async def models(request):
    return web.json_response(await work(store.models))


@routes.post("/api/model")
async def set_model(request):
    """'' goes back to the standard model."""
    m = (await request.json()).get("model") or ""
    if m and m not in await work(store.models):
        raise store.Problem("That model was not found.")
    store.save_settings(own_model="" if m == store.DEFAULT_MODEL else m)
    return web.json_response({})


@routes.get("/api/advanced")
async def advanced(request):
    have = await work(store.models)
    return web.json_response({"use": await work(store.model), "standard": store.DEFAULT_MODEL, "own": store.settings()["own_model"], "found": store.model() in have, "models": have, "loras": await work(loras.load)})


# ---------------------------------------------------------------- the model files
@routes.get("/api/parts")
async def get_parts(request):
    return web.json_response(await work(parts.state))


@routes.post("/api/parts/download")
async def get_files(request):
    r = await request.json()
    await work(parts.download, r.get("ids"), r.get("agreed"))
    return web.json_response({})


@routes.post("/api/parts/pause")
async def pause_files(request):
    parts.pause()
    return web.json_response({})


@routes.post("/api/parts/adopt")
async def adopt_files(request):
    await work(parts.adopt, (await request.json()).get("path"))
    return web.json_response({})


@routes.post("/api/parts/open")
async def open_part(request):
    f = next((f for p in parts.LIST for f in p["files"] if f["to"] == request.query.get("to")), None)
    if not f:
        raise store.Problem("That file is not on the list.")
    d = os.path.dirname(parts.path(f))
    os.makedirs(d, exist_ok=True)
    os.startfile(d)
    return web.json_response({})


@routes.put("/api/loras")
async def set_loras(request):
    return web.json_response(await work(loras.save, await request.json()))


@routes.get("/api/wallpapers")
async def wallpapers(request):
    return web.json_response({"saved": await work(wall.saved), "scenes": await work(wall.offered), "shapes": [{"name": n, "sizes": [{"w": w, "h": h, "note": t} for w, h, t in s]} for n, s in wall.SIZES]})


@routes.post("/api/wallpapers")
async def make_wallpapers(request):
    return web.json_response({"jobs": await E.wallpaper(await request.json())})


@routes.post("/api/wallpapers/remove")
async def remove_wallpaper(request):
    await work(wall.remove, (await request.json())["f"])
    return web.json_response({})


@routes.post("/api/wallpapers/show")
async def show_wallpaper(request):
    """Opens the folder, with one wallpaper selected when it is given."""
    f = (await request.json()).get("f")
    os.makedirs(wall.root(), exist_ok=True)
    if f and os.path.isfile(wall.path(f)):
        subprocess.Popen(["explorer", "/select,", wall.path(f)])
    else:
        os.startfile(wall.root())
    return web.json_response({})


@routes.get("/img/wall")
async def wall_picture(request):
    p = wall.path(request.query["f"])
    if not os.path.isfile(p):
        raise web.HTTPNotFound()
    if request.query.get("small"):
        return web.Response(body=await work(wall.thumb, p, os.path.getmtime(p)), content_type="image/jpeg", headers={"Cache-Control": "no-cache"})
    return web.FileResponse(p)


@routes.post("/api/option")
async def option(request):
    r = await request.json()
    if r.get("key") == "face" and (r.get("value") in face.LEVELS or r.get("value") == face.OFF):
        await work(partial(store.save_settings, face=r["value"]))
        return web.json_response({})
    if r.get("key") == "tags" and r.get("part") in pick.ORDER:  # how many tags the random button gives
        many = max(1, min(pick.MOST[r["part"]], int(r.get("value") or 1)))
        await work(lambda: store.save_settings(tags={**store.settings()["tags"], r["part"]: many}))
        return web.json_response({})
    if r.get("key") not in ("review", "preview", "crop", "clothes", "play", "notify", "updates"):
        raise store.Problem("Unknown setting.")
    store.save_settings(**{r["key"]: bool(r.get("value"))})
    return web.json_response({})


@routes.get("/api/negative")
async def get_negative(request):
    return web.json_response({"text": await work(store.negative), "standard": store.NEGATIVE})


@routes.post("/api/negative")
async def set_negative(request):
    await work(store.save_negative, (await request.json()).get("text"))
    return web.json_response({"text": await work(store.negative), "standard": store.NEGATIVE})


@routes.get("/api/setup")
async def setup(request):
    """What the screens need once at the start."""
    s = await work(store.settings)
    return web.json_response({"ratings": await work(store.ratings), "template": s["template"], "standard": store.TEMPLATE, "template_man": s["template_man"], "standard_man": store.TEMPLATE_MAN, "theme_template": s["theme_template"], "theme_standard": store.THEME_TEMPLATE, "scenes": await work(wall.offered),
                              "sizes": [{"name": k, "w": w, "h": h, "note": sheets.cricut_note({"name": k})} for k, (w, h) in sheets.SIZES.items()]})


@routes.get("/api/ratings")
async def get_ratings(request):
    return web.json_response({"ratings": await work(store.ratings)})


@routes.post("/api/template")
async def template(request):
    r = await request.json()
    t, theme = str(r.get("text") or "").strip()[:4000], bool(r.get("theme"))
    if not t:
        raise store.Problem("The template is empty.")
    if store.YOUNG.search(store.booru(t)):
        raise store.Problem("The template has a word for a child or teenager. These characters are adults only, so take it out.")
    await work(partial(store.save_settings, **{"theme_template" if theme else "template_man" if r.get("man") else "template": t}))
    return web.json_response({"template": t})


@routes.get("/api/name")
async def name(request):
    n, names = max(1, min(50, int(request.query.get("n") or 1))), []
    for _ in range(n):
        names.append(await work(store.random_name, names, request.query.get("man") == "1"))
    return web.json_response({"name": names[0], "names": names})


@routes.get("/api/tags")
async def tags(request):
    return web.json_response(await work(store.tags, request.query.get("q", "")))


@routes.get("/api/folders")
async def folders(request):
    count = lambda d: sum(f.lower().endswith((".safetensors", ".ckpt", ".pt", ".pth", ".onnx")) for _, _, fs in os.walk(d) for f in fs)
    return web.json_response([{"name": n, "path": d, "about": a, "files": await work(count, d)} for n, d, a in await work(store.folders)])


@routes.post("/api/folders/{i}/open")
async def open_models(request):
    f = await work(store.folders)
    i = int(request.match_info["i"]) if request.match_info["i"].isdigit() else -1
    if not 0 <= i < len(f):
        raise store.Problem("Folder not found.")
    os.makedirs(f[i][1], exist_ok=True)
    os.startfile(f[i][1])
    return web.json_response({})


@routes.get("/api/libraries")
async def libraries(request):
    return web.json_response(await work(store.library_list))


@routes.post("/api/libraries")
async def add_library(request):
    r = await request.json()
    i = await work(store.add_library, r.get("name"), r.get("path") or "", r.get("people") or "")
    if r.get("path"):  # a folder that was there already may have older pictures
        LATER.append(asyncio.create_task(upgrades()))
    return web.json_response({"id": i})


@routes.post("/api/libraries/open")
async def open_library(request):
    if E.live() or E.preparing or any(s["making"] for s in story.ALL.values()):
        raise store.Problem("Pictures are still being made. Open another library when they are ready, or press Stop all.")
    await work(store.open_library, (await request.json()).get("id"))
    return web.json_response({})


@routes.post("/api/libraries/rename")
async def rename_library(request):
    r = await request.json()
    await work(store.rename_library, r.get("id"), r.get("name"))
    return web.json_response({})


@routes.post("/api/libraries/people")
async def library_people(request):
    r = await request.json()
    await work(store.set_people, r.get("id"), r.get("people") or "")
    return web.json_response({})


@routes.post("/api/libraries/forget")
async def forget_library(request):
    await work(store.forget_library, (await request.json()).get("id"))
    return web.json_response({})


@routes.post("/api/libraries/folder")
async def library_folder(request):
    x = await work(store.library_of, (await request.json()).get("id"))
    if not os.path.isdir(x["path"]):
        raise store.Problem("That folder was not found.")
    os.startfile(x["path"])
    return web.json_response({})


@routes.get("/api/library")
async def library(request):
    return web.json_response(await work(store.library))


@routes.get("/api/library/find")
async def find_pictures(request):
    return web.json_response(await work(find.pictures, request.query.get("tags", "")))


@routes.get("/api/library/tags")
async def library_tags(request):
    return web.json_response(await work(find.tags, request.query.get("q", "")))


@routes.get("/api/prompt")
async def prompt(request):
    return web.json_response(await work(store.prompt_of, request.query["f"]))


@routes.get("/api/themes")
async def themes(request):
    return web.json_response([{"name": k, "prompt": v} for k, v in (await work(store.themes)).items()])


@routes.post("/api/themes")
async def save_theme(request):
    r = await request.json()
    return web.json_response({"name": await work(store.save_theme, r.get("name"), r.get("prompt"), bool(r.get("new")))})


@routes.get("/api/people")
async def people(request):
    return web.json_response([{k: p[k] for k in ("name", "theme", "job", "man")} for p in (await work(lambda: store.people_of(store.current()))).values()])


@routes.post("/api/people/rename")
async def rename_person(request):
    """Another name for a character, in every library."""
    r = await request.json()
    old = str(r.get("name") or "")
    if E.preparing or any(store._plain(str(j.get("title") or "")) == store._plain(old) or j.get("kind") == "wall" for j in E.live()):
        raise store.Problem(f"Pictures of {old} are being made right now. Change the name when they are ready.")
    name, places, made = await work(rename_.rename, old, r.get("new"))
    for j in E.jobs.values():
        if rename_.draft(j, old, name, places, made):
            E.keep_note(j)
    here = places.get(store.current()["id"], {})
    for a, b in here.items():
        await work(story.moved, a, b, name)
    return web.json_response({"name": name, "moved": [{"f": a, "now": b} for a, b in here.items() if a != b]})


# ---------------------------------------------------------------- the prompt editor: the rules of themes and ratings, and how characters look
@routes.get("/api/rules")
async def all_rules(request):
    return web.json_response(await work(rules.listing))


@routes.get("/api/rules/one")
async def one_rules(request):
    q = request.query
    return web.json_response(await work(rules.look, q.get("kind", ""), q.get("name", ""), q.get("man") == "1"))


@routes.get("/api/rules/shares")
async def rule_shares(request):
    """In how many of 100 pictures each word of a theme and rating is."""
    q = request.query
    return web.json_response({"shares": await work(rules.shares, q.get("theme", ""), q.get("rating", ""), q.get("man") == "1")})


@routes.post("/api/rules/{what}")
async def change_rules(request):
    r, what = await request.json(), request.match_info["what"]
    kind, name, man = str(r.get("kind") or ""), str(r.get("name") or ""), bool(r.get("man"))
    if what == "save":
        await work(rules.save, kind, name, man, r.get("groups"))
    elif what == "shared":
        await work(rules.save_shared, name, r.get("prompt"))
    elif what == "reset":
        await work(rules.reset, kind, name, man)
    elif what == "new":
        name = await work(rules.new, kind, name, str(r.get("like") or ""))
    elif what == "remove":
        await work(rules.remove, kind, name)
    else:
        raise web.HTTPNotFound()
    return web.json_response({"name": name})


@routes.post("/api/pieces")
async def pieces(request):
    """A whole prompt in pieces: look, clothes, pose, actions and special."""
    r = await request.json()
    worn = (await work(wardrobe.find, r["garment"]))["words"] if r.get("garment") else ""
    return web.json_response(await work(pick.cut, r.get("text"), r.get("theme") or "", r.get("rating") or "", worn, str(r.get("name") or "")))


@routes.post("/api/pieces/random")
async def random_piece(request):
    """Tags for one piece at random, that fit the theme and rating."""
    r = await request.json()
    return web.json_response({"names": await work(pick.draw, r.get("part"), r.get("theme") or "", r.get("rating") or "", bool(r.get("man")), r.get("now") or "", r.get("others") or "", None, r.get("many"))})


@routes.get("/api/choices")
async def choices(request):
    """The tags to choose from, in groups, for every piece."""
    q = request.query
    return web.json_response(await work(pick.groups, q.get("theme", ""), q.get("rating", ""), q.get("man") == "1"))


@routes.get("/api/choices/find")
async def find_choice(request):
    return web.json_response(await work(pick.find, request.query.get("part", ""), request.query.get("q", "")))


@routes.get("/api/random-look")
async def random_look(request):
    """A random look for a new character: hair, eyes, skin and build. No clothes. share: tags for several characters instead."""
    if share := request.query.get("share"):
        return web.json_response({"names": pick.together(share, request.query.get("man") == "1", request.query.get("now", ""))})
    return web.json_response({"look": store.choose(store.LOOK_MAN if request.query.get("man") == "1" else store.LOOK)})


@routes.post("/api/look-of")
async def look_of(request):
    return web.json_response({"look": await work(mix.look_of, (await request.json()).get("text"))})


@routes.get("/api/mix")
async def mixed(request):
    """The prompt of a character in a theme and a rating."""
    q = request.query
    out = await work(mix.mix, q.get("name", ""), q.get("theme", ""), q.get("rating", "sfw"), q.get("outfit", ""), q.get("text", ""), q.get("whole") == "1")
    out["locked"] = bool(q.get("name")) and await work(pick.locked, q["name"])
    who = q.get("name") or q.get("called") or ""
    if q.get("garment"):
        words = (await work(wardrobe.find, q["garment"]))["words"]
        out.update(prompt=wardrobe.put_on(out["prompt"], words), scene=wardrobe.put_on(out["scene"], words))
        return web.json_response(out)
    got = await work(E.guide, who, q.get("theme", "")) if who and store.settings()["clothes"] else []
    if got:  # the clothes of the first picture; the rest of the outfit gives expression and pose
        g = got[0]
        out.update(prompt=wear.dress(out["prompt"], g["clothes"]), scene=wear.dress(out["scene"], g["clothes"]) if out["scene"] else "", clothes=", ".join(g["clothes"]), clothes_f=g["f"], clothes_job=g["job"])
    elif store.settings()["clothes"] and out["scene"]:
        worn = wear.colour(wear.parts(out["prompt"])[0], wear.key(who, q.get("theme", "")))
        out.update(prompt=wear.dress(out["prompt"], worn), scene=wear.dress(out["scene"], worn))
    return web.json_response(out)


@routes.post("/api/face")
async def choose_face(request):
    f = (await request.json()).get("f")
    on = await work(face.choose, f)
    return web.json_response({"on": on})


@routes.get("/img/face/{id}")
async def face_first(request):
    f = face.file(job(request), eng.INPUT)
    if not os.path.isfile(f):
        raise web.HTTPNotFound()
    return web.FileResponse(f, headers={"Cache-Control": "no-cache"})


@routes.post("/api/favourite")
async def favourite(request):
    r = await request.json()
    await work(store.set_favourite, r.get("files"), r.get("person"), bool(r.get("on")))
    return web.json_response({})


@routes.post("/api/rating")
async def set_rating(request):
    """Pictures of the library get another rating. A picture on a sheet stays: a sheet has one rating."""
    r = await request.json()
    moved, left = [], []
    for f in list(dict.fromkeys(r.get("files") or [])):
        used = await work(sheets.users_of, f)
        if used:
            left.append(f"{f.split('/')[1].replace('_', ' ') if '/' in f else f} (on {used[0]})")
            continue
        new = await work(store.set_rating, f, r.get("rating"))
        await work(story.moved, f, new)
        for j in E.jobs.values():
            for k in ("old", "face_of"):
                if j.get(k) == f:
                    j[k] = new
        if new != f:
            moved.append({"f": f, "now": new})
    if left and not moved:
        raise store.Problem("A character sheet has one rating, so pictures on a sheet stay as they are: " + ", ".join(left[:3]) + ". Take them off the sheet first.")
    return web.json_response({"moved": moved, "left": left})


# ---------------------------------------------------------------- clothes by themselves, and reference pictures
@routes.get("/api/wardrobe")
async def clothes_kept(request):
    return web.json_response(await work(wardrobe.rows))


@routes.get("/api/wardrobe/invent")
async def clothes_invent(request):
    q = request.query
    return web.json_response({"words": await work(wardrobe.invent, q.get("theme", ""), q.get("man") == "1", q.get("seed", "1")[:20])})


@routes.post("/api/wardrobe/wear")
async def wear_garment(request):
    """A prompt in a saved outfit. was: the outfit it had."""
    r = await request.json()
    was = next((x["words"] for x in await work(wardrobe.rows) if x["id"] == r.get("was")), "")
    return web.json_response({"words": wardrobe.put_on(str(r.get("text") or ""), (await work(wardrobe.find, r.get("id")))["words"], was)})


@routes.post("/api/wardrobe/{what:make|change|remove}")
async def clothes_do(request):
    r, what = await request.json(), request.match_info["what"]
    if what == "make":
        return web.json_response({"jobs": await E.make_clothes(r)})
    if what == "change":
        return web.json_response(await work(wardrobe.change, r.get("id"), r.get("name"), r.get("words")))
    await work(wardrobe.remove, r.get("id"))
    return web.json_response({})


@routes.post("/api/reference")
async def reference(request):
    return web.json_response(await work(wardrobe.take, await request.json()))


@routes.post("/api/reference/tags")
async def reference_tags(request):
    """What is in a reference picture, as tags for the form. ready false: the model that reads pictures is not there yet."""
    r = await request.json()
    path = wardrobe.seen(r.get("id"))
    if not os.path.isfile(path):
        raise store.Problem("The reference picture is not there any more. Choose it again.")
    got = await work(read.tags, path, str(r.get("f") or ""), str(r.get("rating") or ""))
    return web.json_response({"ready": got is not None, **(got or {})})


@routes.get("/img/{what:wardrobe|reference}/{id}")
async def clothes_picture(request):
    f = (wardrobe.path if request.match_info["what"] == "wardrobe" else wardrobe.seen)(request.match_info["id"])
    if not os.path.isfile(f):
        raise web.HTTPNotFound()
    return web.FileResponse(f, headers={"Cache-Control": "no-cache"})


@routes.post("/api/clothes")
async def choose_clothes(request):
    return web.json_response({"on": await work(wear.choose, (await request.json()).get("f"))})


@routes.post("/api/remove")
async def remove(request):
    f = (await request.json())["f"]
    used = await work(sheets.users_of, f)
    if used:
        raise store.Problem("This character is on a sheet (" + ", ".join(used[:3]) + "). Replace it there first.")
    return web.json_response({"kept": await work(store.remove, f)})


# ---------------------------------------------------------------- removed pictures, collections, backup, storage, new versions
@routes.get("/api/removed")
async def removed(request):
    return web.json_response(await work(care.removed))


@routes.get("/img/removed")
async def removed_picture(request):
    p = await work(care.removed_path, request.query["f"])
    if p.lower().endswith(".webp"):
        return picture(await work(_still, p))
    return picture(await work(_thumb, p, os.path.getmtime(p), 240)) if request.query.get("small") else web.FileResponse(p)


def _still(p):
    with Image.open(p) as im:
        im = im.convert("RGBA")
    im.thumbnail((240, 240), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


@routes.post("/api/removed/back")
async def removed_back(request):
    return web.json_response({"files": await work(care.put_back, (await request.json()).get("files") or [])})


@routes.post("/api/removed/wipe")
async def removed_wipe(request):
    return web.json_response({"n": await work(care.wipe, (await request.json()).get("files") or [])})


@routes.get("/api/collections")
async def collections(request):
    return web.json_response([{"name": k, "files": v} for k, v in (await work(care.collections)).items()])


@routes.post("/api/collections")
async def collect(request):
    """r: name, and files to put in or (on = false) take out; or rename; or drop."""
    r = await request.json()
    if r.get("drop"):
        await work(care.drop_collection, r.get("name"))
        return web.json_response({"name": ""})
    if r.get("rename"):
        return web.json_response({"name": await work(care.rename_collection, r.get("name"), r["rename"])})
    return web.json_response({"name": await work(care.collect, r.get("name"), r.get("files") or [], r.get("on") is not False)})


@routes.get("/api/backup")
async def backup_state(request):
    s = await work(store.settings)
    return web.json_response({**care.NOW, "folder": s["backup"], "at": s["backup_at"]})


@routes.post("/api/backup")
async def backup(request):
    """r: folder, what = look, back (what is missing here) or nothing (a backup); small = also prompts, sheets and settings."""
    r = await request.json()
    if r.get("what") == "look":
        return web.json_response(await work(care.look, r.get("folder")))
    await work(care._place, r.get("folder"))  # a wrong folder is said at once
    if care.NOW["busy"]:
        raise store.Problem("A backup is already running.")
    asyncio.create_task(work(care.bring_back, r.get("folder"), bool(r.get("small"))) if r.get("what") == "back" else work(care.backup, r.get("folder")))
    await asyncio.sleep(.2)
    return web.json_response({})


@routes.get("/api/storage")
async def storage(request):
    return web.json_response(await work(care.storage))


@routes.post("/api/storage/clear")
async def storage_clear(request):
    return web.json_response({"freed": await work(care.clear, str((await request.json()).get("id") or ""))})


@routes.get("/api/update")
async def update_look(request):
    return web.json_response(renew.NOW if request.query.get("now") else await work(renew.newest))


@routes.post("/api/update")
async def update(request):
    if E.live() or care.NOW["busy"] or parts.NOW["busy"] or any(s["making"] for s in story.ALL.values()):
        raise store.Problem("Wait until everything is finished, then update.")
    return web.json_response({"version": await work(renew.update)})


@routes.post("/api/queue")
async def queue(request):
    """r: order (ids), paused, until (seconds since 1970: goes on by itself then)"""
    r = await request.json()
    if "order" in r or "paused" in r:
        await E.arrange([str(x) for x in r.get("order") or []], bool(r["paused"]) if "paused" in r else None)
    if E.paused:
        E.until = float(r["until"]) if r.get("until") else None
    return web.json_response({})


@routes.post("/api/restore")
async def restore(request):
    r = await request.json()
    await work(store.restore, r["kept"], r["f"])
    return web.json_response({})


@routes.post("/api/library/undo")
async def undo_overwrite(request):
    """The old picture takes its place again, and the one that took it goes to the removed pictures."""
    r = await request.json()
    await work(store.restore, r["kept"], r["old"])
    await work(sheets.swap_all, r["f"], r["old"])
    await work(store.moved, r["f"], r["old"])
    await work(story.moved, r["f"], r["old"])
    return web.json_response({"kept": await work(store.remove, r["f"])})


# ---------------------------------------------------------------- making stickers
@routes.get("/api/card")
async def card_words(request):
    """The words a card starts with. For a card that is there already: the words it has."""
    j = E.jobs.get(request.query.get("id") or "")
    return web.json_response(j["said"] if j else await work(card.start, request.query["f"]))


@routes.post("/api/card")
async def make_card(request):
    """A new card, or other words on one that is there."""
    r = await request.json()
    j = E.jobs.get(r.get("id") or "")
    if not r.get("id"):
        return web.json_response({"jobs": await E.make_card(r)})
    if not j or j.get("kind") != "card" or j["status"] != "done":
        raise store.Problem("This card is not here any more.")
    j["said"] = card.words(r)
    await work(card.compose, j, os.path.join(eng.DRAFTS, j["id"]))
    j["rev"] = (j.get("rev") or 0) + 1
    E.keep_note(j)
    return web.json_response({"jobs": [j["id"]]})


@routes.post("/api/card/show")
async def show_card(request):
    p = os.path.join(card.TO, os.path.basename(str((await request.json()).get("card") or "")))
    subprocess.Popen(["explorer", "/select,", p] if os.path.isfile(p) else ["explorer", card.TO if os.path.isdir(card.TO) else store.HOME])
    return web.json_response({})


@routes.post("/api/dress")
async def dress_picture(request):
    """The same picture in another outfit."""
    E.preparing += 1
    try:
        return web.json_response({"jobs": await E.dress(await request.json())})
    finally:
        E.preparing -= 1


@routes.get("/api/together")
async def together(request):
    """What two characters can do together."""
    return web.json_response([{"name": a, "prompt": b} for a, b in duo.DO])


@routes.get("/api/styles")
async def styles(request):
    return web.json_response(style.rows())


@routes.get("/img/style/{id}")
async def style_picture(request):
    return web.FileResponse(os.path.join(style.PICTURES, (style.known(request.match_info["id"]) or "none") + ".jpg"), headers={"Cache-Control": "max-age=3600"})


@routes.post("/api/generate")
async def generate(request):
    E.preparing += 1  # no other library is opened meanwhile
    try:
        return web.json_response({"jobs": await E.generate(await request.json())})
    finally:
        E.preparing -= 1


# ---------------------------------------------------------------- stories
def tale(request):
    return story.find(request.match_info["id"])


@routes.get("/api/stories")
async def stories(request):
    return web.json_response({**await work(story.lists), "stories": [story.few(s) for s in await work(story.here)]})


@routes.post("/api/stories")
async def new_story(request):
    return web.json_response(story.show(await work(story.begin, await request.json()), E))


@routes.get("/api/stories/{id}")
async def one_story(request):
    return web.json_response(await work(story.show, tale(request), E))


@routes.post("/api/stories/{id}")
async def change_story(request):
    s, r = tale(request), await request.json()
    was = list(s["shots"])
    await work(story.change, r, s)
    for x in was:
        if not any(x is y for y in s["shots"]):
            await story.drop(E, x)
    return web.json_response(await work(story.show, s, E))


@routes.post("/api/stories/{id}/{what:draw|preview|make|stop|move|remove}")
async def do_story(request):
    """draw: pictures (shots: which ones, otherwise all that are missing), move: the movement of one shot again"""
    s, r, what = tale(request), await request.json(), request.match_info["what"]
    if what in ("draw", "move") and s["making"]:
        raise store.Problem("This story is being made. Stop it first, then change it.")
    if what in ("draw", "preview", "make", "move"):
        if s["library"] != store.current()["id"]:
            raise store.Problem("This story belongs to another library. Open that library first.")
        E.preparing += 1
        try:
            if what == "draw":
                await story.draw(E, s, r.get("shots"))
            elif what in ("make", "preview"):
                await story.make(E, s, what == "preview")
            else:
                await story.move(E, s, next(x for x in s["shots"] if x["id"] in r["shots"]))
        finally:
            E.preparing -= 1
    else:
        await (story.stop(E, s) if what == "stop" else story.remove(E, s))
    return web.json_response({} if what == "remove" else await work(story.show, s, E))


@routes.post("/api/stories/{id}/open")
async def open_story(request):
    """Plays the film or its quick preview, or shows the film in its folder."""
    r = await request.json()
    p = tale(request).get("preview" if r.get("preview") else "film") or ""
    if not os.path.isfile(p):
        raise store.Problem("The preview is not there any more. Make it again." if r.get("preview") else "The film is not in the Stories folder any more. Make it again.")
    if r.get("play"):
        os.startfile(p)
    else:
        subprocess.Popen(["explorer", "/select,", p])
    return web.json_response({})


@routes.get("/img/story/{id}/{shot}")
async def story_picture(request):
    p = await work(story.picture, tale(request), request.match_info["shot"], E)
    if not p:
        return web.Response(status=404)
    return picture(await work(_thumb, p, os.path.getmtime(p), 480)) if request.query.get("small") else web.FileResponse(p)


async def tell():
    """Stories go on by themselves, step by step."""
    await work(story.load)
    while not CLOSING:
        try:
            if E.ready:
                await story.advance(E, asyncio.get_running_loop().run_in_executor)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            print("story", type(e).__name__, e)
        await asyncio.sleep(1)


@routes.get("/api/animations")
async def animations(request):
    """What can be chosen, and what each rating adds."""
    return web.json_response({"items": await work(animate.presets), "adds": {r: await work(animate.adds, r) for r in await work(store.known)}})


@routes.post("/api/animations/write")
async def write_animation(request):
    r = await request.json()
    return web.json_response({"prompt": await work(animate.suggest, r["f"], r)})


@routes.post("/api/animations")
async def add_animation(request):
    r = await request.json()
    return web.json_response({"name": await work(animate.add_preset, r.get("name"), r.get("text"), r.get("ratings"))})


@routes.post("/api/animate")
async def animate_(request):
    E.preparing += 1
    try:
        r = await request.json()
        for k, v in (r.get("adds") or {}).items():
            await work(animate.set_adds, k, v)
        return web.json_response({"jobs": await E.animate(r)})
    finally:
        E.preparing -= 1


@routes.post("/api/animate/remove")
async def animate_remove(request):
    return web.json_response({"kept": await work(animate.drop, (await request.json()).get("f"))})


@routes.post("/api/jobs/{id}/redo")
async def redo(request):
    """One movement of an animation again."""
    await E.redo(job(request), await request.json())
    return web.json_response({})


@routes.post("/api/jobs/{id}/better")
async def better(request):
    return web.json_response({"jobs": [await E.better(job(request), (await request.json()).get("quality"))]})


@routes.post("/api/clip")
async def clip(request):
    """An animation as MP4 or GIF. r: f (a picture of the library) or job, and what clips.run() needs."""
    r = await request.json()
    if r.get("job"):
        j = E.jobs.get(r["job"])
        if not j or j["status"] != "done":
            raise store.Problem("That animation is no longer waiting here.")
        p, name = E.draft(j), j["title"]
    else:
        p, name = animate.beside(store.sticker_path(r.get("f") or "")), next((x["name"] for x in await work(store.library) if x["f"] == r.get("f")), "animation")
    if not os.path.isfile(p):
        raise store.Problem("This picture has no animation.")
    return web.json_response({"folder": await work(clips.run, p, name, r)})


@routes.get("/api/strip")
async def strip(request):
    """Where the drawings of an animation are: of a picture (f), or one that was just made (job)."""
    q = request.query
    if q.get("job"):
        if q["job"] not in E.jobs:
            raise store.Problem("That animation is no longer waiting here.")
        p = E.draft(E.jobs[q["job"]])
    else:
        p = animate.beside(store.sticker_path(q["f"]))
    if not os.path.isfile(p):
        raise store.Problem("This picture has no animation.")
    return web.json_response(await work(animate.strip, p, "head" if q.get("h") == "head" else min(1600, max(80, int(q.get("h") or 200)))))


@routes.get("/img/strip/{key}")
async def strip_picture(request):
    k = request.match_info["key"]
    p = os.path.join(animate.STRIPS, k + ".png")
    return web.FileResponse(p) if k.isalnum() and os.path.isfile(p) else web.Response(status=404)


@routes.post("/api/stop")
async def stop_all(request):
    return web.json_response({"stopped": await E.stop_all()})


@routes.post("/api/jobs/{id}/finish")
async def finish(request):
    await E.finish(job(request))
    return web.json_response({})


@routes.post("/api/jobs/{id}/again")
async def again(request):
    r = await request.json()
    if job(request)["status"] == "done":  # the finished picture goes, and what was made from it with it
        for x in [x for x in E.jobs.values() if x.get("old") == "job:" + job(request)["id"]]:
            await E.cancel(x)
            await work(E.forget, x)
    await (E.new_face(job(request)) if r.get("face") else E.again(job(request), r.get("prompt")))
    return web.json_response({})


@routes.post("/api/jobs/{id}/restart")
async def restart(request):
    await E.restart(job(request))
    return web.json_response({})


@routes.post("/api/jobs/{id}/cancel")
async def cancel(request):
    await E.cancel(job(request))
    return web.json_response({})


@routes.get("/api/jobs/{id}/rivals")
async def rivals(request):
    """Other pictures of the same new character with another look: finishing this one throws them away."""
    j = job(request)
    return web.json_response({"ids": await work(pick.rivals, j, list(E.jobs.values()))})


@routes.post("/api/jobs/{id}/discard")
async def discard(request):
    j = E.jobs.get(request.match_info["id"])
    if not j:  # it went together with its picture
        return web.json_response({})
    for x in [x for x in E.jobs.values() if x.get("old") == "job:" + j["id"]]:  # animations of a picture that goes
        await E.cancel(x)
        await work(E.forget, x)
    await E.cancel(j)
    await work(E.forget, j)
    return web.json_response({})


@routes.post("/api/jobs/{id}/keep")
async def keep(request):
    """Moves a finished sticker into the library and, when it was made for a sheet, onto that sheet."""
    return web.json_response(await keep_job(job(request), await request.json()))


async def keep_job(j, r):
    if j.get("kind") == "wear":
        if j["status"] != "review":
            raise store.Problem("This outfit is not finished yet.")
        x = await work(wardrobe.keep, j, E.draft(j))
        await work(E.forget, j)
        return {"f": x["id"], "note": ""}
    if j["status"] != "done":
        raise store.Problem("This character is not finished yet.")
    if (j["old"] or j["sheet"]) and j.get("library", "") != store.current()["id"]:
        raise store.Problem("This is a new version of a picture in another library. Open that library first.")
    if j.get("kind") == "anim":
        if j["old"].startswith("job:"):  # its picture is not in the library yet: that one goes first
            first = E.jobs.get(j["old"][4:])
            if not first:
                raise store.Problem("The picture of this animation was discarded.")
            await keep_job(first, {})
        await work(animate.keep, j, E.draft(j))
        await work(E.forget, j)
        return {"f": j["old"], "note": ""}
    if j.get("kind") == "card":
        p = await work(card.keep, j, E.draft(j))
        await work(E.forget, j)
        return {"f": "", "note": "", "card": os.path.basename(p)}
    if j.get("kind") == "wall":
        f = await work(wall.keep, j, E.draft(j))
        await work(E.forget, j)
        return {"f": f, "note": ""}
    meta = {k: j[k] for k in ("prompt", "common", "negative", "seed", "model", "mode")}
    if j.get("negative_how"):
        meta.update(negative_how=j["negative_how"], negative_own=j["negative_own"])
    if j.get("pose"):
        meta["pose"] = j["pose"]
    if j.get("shape"):
        meta["shape"] = j["shape"]
    if j.get("scene"):
        meta.update(scene=j["scene"], light=j.get("light") or "", shot=j.get("shot") or "full")
    if j.get("style"):
        meta["style"] = j["style"]
    if j.get("duo"):
        meta["duo"] = {k: j["duo"][k] for k in ("f", "name", "act")}
    if wear.borrowed(j):
        meta["borrowed"] = True
    other = not j["old"] and await work(store.stranger, j["title"])
    new = await work(store.add_to_library, E.draft(j), j["stem"], j["theme"], j["rating"], meta)
    await make_head(new)
    if not j["old"] and r.get("replaces"):  # made in Create for a place on a sheet
        out = await settle(new, str(r["replaces"]), str(r.get("sheet") or ""), False)
    else:
        out = await settle(new, j["old"], j["sheet"] if r.get("swap") else "", r.get("remove_old"))
    await work(face.remember, j, eng.INPUT)
    if not j["old"]:  # a new character can be mixed with other themes and ratings from now on
        job_ = j["stem"].partition(f"_{store.slug(j['rating'])}_{j['theme']}")[2].replace("_", " ").strip()
        if other:
            await work(mix.drop, j["title"])
        out["learned"] = await work(mix.learn, j["title"], j["theme"], j["rating"], j["prompt"], job_, j.get("look") or "")
        await work(store.add_person, j["title"], out["learned"])
    E.moved(j, new)
    await work(E.forget, j)
    return out


SAVED = []  # what went into the library by itself, for the window


async def auto_keep(j):
    """A picture that was drawn again from the library: saved as a new version, or in the place of the old one. The old one goes to the removed pictures."""
    how, old = j.pop("auto"), j["old"]
    try:
        out = await keep_job(j, {})
        new, kept = out["f"], ""
        if how == "replace":
            await work(sheets.swap_all, old, new)
            await work(store.moved, old, new)
            await work(story.moved, old, new)
            for x in E.jobs.values():  # others that were made from the old one
                if x.get("old") == old and x.get("kind") != "anim":
                    x["old"] = new
            kept = await work(store.remove, old)
        SAVED.append({"n": (SAVED[-1]["n"] if SAVED else 0) + 1, "f": new, "old": old, "how": how, "title": j["title"], "kept": kept})
    except (store.Problem, OSError) as e:  # it waits in Create
        if j["id"] in E.jobs:
            j["warn"] = str(e)
            j["rev"] = (j.get("rev") or 0) + 1


E.kept = auto_keep


async def settle(new, old, sheet, remove_old):
    """A new version is in the library: put it on the sheet and take the old one away, when asked."""
    out = {"f": new, "note": ""}
    if sheet and old:
        try:
            await work(sheets.swap, sheet, old, new)
        except store.Problem as e:
            out["note"] = f"Saved in Characters, but not put on the sheet: {e}"
    if remove_old and old:
        used = await work(sheets.users_of, old)
        if used:
            out["note"] = "The old one stays in Characters, because it is still on: " + ", ".join(used[:3])
        else:
            await work(store.remove, old)
    return out


@routes.post("/api/edit/redraw")
async def edit_redraw(request):
    return web.json_response({"jobs": await E.redraw_part(await request.json())})


@routes.post("/api/edit/clear")
async def edit_clear(request):
    """Removes the background inside the marked area."""
    r = await request.json()
    if r.get("hair"):  # the whole picture: white between the strands
        new = await work(lambda: gaps.clean(edit.picture(r.get("image"))))
        if not new:
            raise store.Problem("No white was found between the hair. Use the magic wand for what you still see.")
        return web.json_response({"image": await work(edit.png, new)})
    im, marked = await work(edit.picture, r.get("image")), await work(edit.picture, r.get("mask"))
    return web.json_response({"image": await work(lambda: edit.png(edit.unback(im, marked, max(5, min(120, float(r.get("amount") or 30))), bool(r.get("solid")))))})


@routes.post("/api/edit/save")
async def edit_save(request):
    """Saves an edited picture: back into its draft, or as a new version in the library. The old file is never changed."""
    r = await request.json()
    im = await work(edit.picture, r.get("image"))
    if r.get("job"):
        j = E.jobs.get(r["job"])
        if not j or j["status"] not in ("review", "done"):
            raise store.Problem("That draft is no longer waiting. Save it as a copy instead.")
        drafted, rev = j["status"] == "review", (j.get("rev") or 0) + 1
        name = f"edited_{rev}.png"
        await work((edit.flat(im) if drafted else edit.trim(im)).save, os.path.join(eng.DRAFTS, j["id"], name))
        j.update({"draft" if drafted else "file": name, "rev": rev, "warn": ""})
        E.keep_note(j)
        return web.json_response({"note": ""})
    old, rating = r.get("old") or "", r.get("rating")
    store.sticker_path(old)
    m = store.FILE.match(os.path.splitext(old.split("/")[-1])[0])
    if not m:
        raise store.Problem("This file name has no rating in it, so it can't be saved as a new version.")
    if rating not in store.known():
        raise store.Problem("Choose a rating, so the character is saved in the right folder.")
    was = await work(store.prompt_of, old)
    meta = {**{k: was[k] for k in ("prompt", "common", "negative", "negative_how", "negative_own", "seed", "model", "pose", "shape", "scene", "light", "shot", "borrowed", "style", "duo") if k in was}, "mode": "edited"}
    tmp = os.path.join(store.DATA, f"edit_{os.getpid()}_{time.time_ns()}.png")
    try:
        await work(edit.trim(im).save, tmp)
        new = await work(store.add_to_library, tmp, f"{m[1]}_{store.slug(rating)}_{m[3]}", old.split("/")[0], rating, meta)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    await make_head(new)
    return web.json_response(await settle(new, old, r.get("sheet"), r.get("remove_old")))


@routes.post("/api/engine/restart")
async def restart(request):
    if E.proc.poll() is None:
        raise store.Problem("The engine is still running.")
    await work(E.start)
    return web.json_response({})


# ---------------------------------------------------------------- detailers
def detailer_list():
    return {"items": detail.load(eng.GRAPH), "files": detail.files(), "defaults": detail.built_in(eng.GRAPH)}


@routes.get("/api/detailers")
async def detailers(request):
    return web.json_response(await work(detailer_list))


@routes.put("/api/detailers")
async def put_detailers(request):
    await work(detail.save, await request.json(), eng.GRAPH)
    return web.json_response(await work(detailer_list))


@routes.post("/api/detectors")
async def add_detector(request):
    """Adds a detection model the person picked. It is only stored here; the engine's safe loader opens it."""
    p = detail.new_file(request.query.get("name", ""))
    tmp, size = p + ".part", 0
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.content.iter_chunked(1 << 20):
                size += len(chunk)
                if size > 1 << 30:
                    raise store.Problem("This file is too big for a detection model.")
                await work(f.write, chunk)
        with open(tmp, "rb") as f:
            if f.read(2) != b"PK":
                raise store.Problem("This is not a YOLO model the app can read.")
        os.rename(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return web.json_response({"model": "bbox/" + os.path.basename(p), "files": await work(detail.files)})


@routes.post("/api/open-prompts")
async def open_prompts(request):
    d = store.settings()["prompts"]
    os.makedirs(d, exist_ok=True)
    os.startfile(d)
    return web.json_response({})


@routes.post("/api/packs/look")
async def look_pack(request):
    return web.json_response(await work(packs.look, (await request.json()).get("paths")))


@routes.get("/api/packs/extra")
async def extra_pack(request):
    return web.json_response(await work(packs.extra))


@routes.post("/api/packs/extra")
async def get_extra_pack(request):
    got = await work(packs.get_extra, (await request.json()).get("agreed"))
    return web.json_response(got)


@routes.post("/api/packs/import")
async def import_pack(request):
    r = await request.json()
    return web.json_response(await work(packs.take, r.get("paths"), r.get("rating") or "", bool(r.get("replace"))))


@routes.post("/api/open-detectors")
async def open_detectors(request):
    os.startfile(detail.FOLDER)
    return web.json_response({})


# ---------------------------------------------------------------- poses
def read_pose(r):
    if r.get("f"):
        with Image.open(store.sticker_path(r["f"])) as im:
            return pose.read(im)
    try:
        with Image.open(io.BytesIO(base64.b64decode(r.get("image") or ""))) as im:
            return pose.read(ImageOps.exif_transpose(im))
    except (OSError, ValueError, Image.DecompressionBombError):
        raise store.Problem("This file is not a picture the app can read. Use a PNG, JPG or WebP.") from None


@routes.post("/api/pose/read")
async def pose_read(request):
    return web.json_response(await work(read_pose, await request.json()))


@routes.get("/api/poses")
async def poses(request):
    return web.json_response(await work(pose.saved))


@routes.post("/api/poses")
async def keep_pose(request):
    r = await request.json()
    await work(pose.keep, r.get("name"), r.get("pose"))
    return web.json_response({})


@routes.post("/api/poses/remove")
async def drop_pose(request):
    await work(pose.drop, (await request.json()).get("name"))
    return web.json_response({})


# ---------------------------------------------------------------- sheets
@routes.get("/api/sheets")
async def list_sheets(request):
    return web.json_response(await work(sheets.all_sheets))


@routes.post("/api/sheets")
async def new_sheet(request):
    r = await request.json()
    return web.json_response(await work(sheets.auto, r.get("name"), r.get("theme"), r.get("rating"), set(r.get("characters") or []),
                                        bool(r.get("logos", True)), float(r.get("height", 5)), float(r.get("border", 3)), r.get("page"),
                                        bool(r.get("sticker", True)), r.get("colour"), [str(x) for x in r.get("pictures") or []]))


@routes.put("/api/sheets/{id}")
async def put_sheet(request):
    s = await request.json()
    sheets.get(request.match_info["id"])
    s["id"] = request.match_info["id"]
    return web.json_response(await work(sheets.save, s))


@routes.post("/api/show")
async def show_file(request):
    """Opens the folder in Windows with this picture selected."""
    p = await work(store.sticker_path, str((await request.json()).get("f") or ""))
    subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
    return web.json_response({})


@routes.delete("/api/sheets/{id}")
async def del_sheet(request):
    await work(sheets.delete, request.match_info["id"])
    return web.json_response({})


@routes.post("/api/sheets/{id}/export")
async def export(request):
    return web.json_response(await work(sheets.export, request.match_info["id"]))


@routes.post("/api/export-characters")
async def export_characters(request):
    r = await request.json()
    return web.json_response(await work(export_.run, r.get("files") or [], r.get("ratings") or [], bool(r.get("prompts")), bool(r.get("zip"))))


@routes.post("/api/open-export")
async def open_export(request):
    p = os.path.realpath((await request.json()).get("folder") or export_.TO)
    if os.path.normcase(p) != os.path.normcase(export_.TO) and not os.path.normcase(p).startswith(os.path.normcase(export_.TO) + os.sep) or not os.path.exists(p):
        raise store.Problem("That export was not found.")
    await work(subprocess.Popen, ["explorer", "/select,", p] if os.path.isfile(p) else ["explorer", p])
    return web.json_response({})


@routes.post("/api/open-folder")
async def open_folder(request):
    os.makedirs(store.EXPORTS, exist_ok=True)
    os.startfile(store.EXPORTS)
    return web.json_response({})


app = web.Application(middlewares=[guard], client_max_size=96 * 1024 * 1024)
app.add_routes(routes)


# ---------------------------------------------------------------- start and stop
# The window is "SpaceLemon Studio.exe" (source in app/ui). It starts this program out of sight with --for <its process id>.
WINDOW = os.path.join(store.HOME, "SpaceLemon Studio.exe")


def watch(pid):
    """Returns a question: is the window still there?"""
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x100000, False, pid)
    return lambda: bool(h) and k.WaitForSingleObject(ctypes.c_void_p(h), 0) == 258


CLOSING, LATER = False, []


async def main():
    global CLOSING
    store.start_empty()
    global THERE
    if "--for" in sys.argv:
        THERE = watch(int(sys.argv[sys.argv.index("--for") + 1]))
    there = THERE
    for _ in range(40):  # opened again right after closing: the old one needs a moment to stop
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", PORT)):
                break
        await asyncio.sleep(.5)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()
    await work(renew.tidy)
    task = asyncio.create_task(E.run())
    quiet = asyncio.create_task(all_heads())
    LATER.append(asyncio.create_task(upgrades()))
    LATER.append(asyncio.create_task(tell()))
    try:
        while there() and not task.done():
            await asyncio.sleep(1)
        if task.done():
            task.result()
    finally:
        CLOSING = True
        quiet.cancel()
        E.stop()


if __name__ == "__main__":
    if "--for" not in sys.argv and "--no-window" not in sys.argv:
        subprocess.Popen([WINDOW])
        sys.exit()
    os.makedirs(os.path.join(store.DATA, "logs"), exist_ok=True)
    if sys.stdout is None:
        sys.stdout = sys.stderr = open(os.path.join(store.DATA, "logs", "app.log"), "w", encoding="utf8", buffering=1)
    asyncio.run(main())
