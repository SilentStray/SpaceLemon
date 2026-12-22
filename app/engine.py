"""Runs the included ComfyUI out of sight and turns requests into finished stickers."""
import asyncio
import copy
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
import uuid

import aiohttp
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import animate
import blend
import card
import detail
import dress
import duo
import edit
import face
import group
import gaps
import loras
import pick
import pose
import rules
import mix
import parts
import people
import store
import style
import timing
import vision
import wall
import wardrobe
import wear

PORT = int(os.environ.get("STUDIO_PORT") or 8170) + 1
URL = f"http://127.0.0.1:{PORT}"
DRAFTS = os.path.join(store.DATA, "drafts")
INPUT = os.path.join(store.DATA, "input")
USER = os.path.join(store.DATA, "engine_user")
NODES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nodes").replace("'", "''")  # as text in quotes
GRAPH = store.read_json(os.path.join(os.path.dirname(os.path.abspath(__file__)), "graph.json"), {})
SIZES = {"portrait tall": (896, 1344), "portrait": (960, 1280), "portrait roomy": (1152, 1280), "landscape": (1280, 960), "landscape roomy": (1280, 1152)}
PAGE = {"portrait": (896, 1344), "landscape": (1344, 896)}  # the shapes that can be chosen; anything else follows the pose
STAGE = {"3": "Loading the model", "212": "Face first", "13": "Drawing", "18": "Enlarging", "25": "Face", "27": "Eyes", "29": "Hands", "72": "Adding detail", "73": "Adding detail", "76": "Enlarging", "77": "Saving", "15": "Cutting out", "37": "Saving", "70": "Saving"}
LIVE = ("waiting", "working")
TIMES = os.path.join(store.DATA, "times.json")  # how long things took on this computer
USUAL = {"draft": 8, "finish": 30, "full": 38, "edit": 10, "wall draft": 12, "wear draft": 8, "group draft": 9, "group finish": 7, "group full": 16, "wall finish": 60, "wall full": 70, "anim quick": 36, "anim high": 96, "anim best": 125, "anim high follow": 65, "anim best follow": 90}  # seconds on an RTX 5070 Ti; for a second of animation
TRIES = 3         # how often a figure that runs off the page is drawn again, each time on a page that is a little larger
SHAPES = 2        # when the app chooses the shape, so many other shapes are tried before that
ALONE = 3         # how often a drawing with more than one person is made again
LITTLE = .2       # a figure that touches the edge over less than this part of the short side is only a little cut off: the missing strip is drawn
MOST = 1_900_000  # pixels. On a larger page the model starts to draw people twice


def larger(w, h, n):
    """The page for try n: the same shape, a little more room."""
    k = max(1, min(1 + n / 14, math.sqrt(MOST / (w * h))))
    return round(w * k / 8) * 8, round(h * k / 8) * 8


def other_shape(w, h, sides):
    """The next shape with more room where the figure was cut off: a taller or a wider page."""
    up, across = bool({"top", "bottom"} & set(sides)), bool({"left", "right"} & set(sides))
    row = sorted(SIZES.values(), key=lambda s: s[0] / s[1])
    more = [s for s in row if (s[0] / s[1] < w / h / 1.08 if up else s[0] / s[1] > w / h * 1.08)]
    return (w, h) if up == across or not more else more[-1] if up else more[0]


def cut_off(im):
    """The sides where a draft on a white page runs out of the picture."""
    return list(cut_sides(im))


def cut_sides(im):
    """The same, with how much of each side is touched."""
    px = np.asarray(im.convert("RGB")).astype(int)
    rim = {"top": px[:3], "bottom": px[-3:], "left": px[:, :3].swapaxes(0, 1), "right": px[:, -3:].swapaxes(0, 1)}
    back = np.median(np.concatenate([v.reshape(-1, 3) for v in rim.values()]), axis=0)
    if back.min() < 200:
        return {}
    off = {k: (int((np.abs(v - back).max(-1) > 36).all(0).sum()), v.shape[1]) for k, v in rim.items()}
    return {k: n / size for k, (n, size) in off.items() if n >= max(8, size * .012)}


def look_over(path, draft=False):
    """A remark about a sticker that is worth a second look, or ''."""
    with Image.open(path) as im:
        sides = cut_off(im) if draft else []
        a = im.convert("RGBA").getchannel("A")
        if a.getextrema()[0] == 255:  # a draft still has its white background
            a = im.convert("L").point(lambda v: 255 if v < 235 else 0)
    a.thumbnail((700, 700))
    lab, n = ndi.label(ndi.binary_closing(np.asarray(a) > 100, iterations=2))
    sizes = sorted(np.bincount(lab.ravel())[1:], reverse=True)
    big = sum(x > sizes[0] * .25 for x in sizes) if n else 0
    return " ".join(x for x in (f"Runs off the picture at the {' and '.join(sides)}. It gets a straight edge there." if sides else "",
                                f"There are {big} separate parts in this picture." if big > 1 else "") if x)


class Engine:
    def __init__(self):
        self.proc, self.ready, self.message, self.jobs, self.http = None, False, "Starting", {}, None
        self.frames = {}  # newest live preview of each sticker: id -> (number, type, picture)
        self.stops = 0
        self.client = uuid.uuid4().hex
        self.bodies = {}  # what was sent to the engine for each waiting picture: id -> request
        self.parked = {}  # the same for those that are held back while the queue is paused, in their order
        self.paused, self.until, self.line, self.moving = False, None, [], asyncio.Lock()  # until: goes on by itself at this time; line: the order in the engine
        self.kept = lambda j: None  # called for a finished picture that goes into the library by itself
        self.times = store.read_json(TIMES, {})
        self.log = None
        animate.JOBS, animate.DRAFTS = self.jobs, DRAFTS
        for d in os.listdir(DRAFTS) if os.path.isdir(DRAFTS) else []:  # finished stickers that were not looked at yet
            j = store.read_json(os.path.join(DRAFTS, d, "job.json"), None)
            if j and j.get("kind") == "edit":  # a trial from the Edit screen that was never used
                shutil.rmtree(os.path.join(DRAFTS, d), ignore_errors=True)
            elif j and j.get("status") in ("done", "review") and os.path.isfile(self.draft(j)):
                j["warn"] = (j.get("warn") or "").replace("The sticker gets", "It gets")  # drafts from an older version
                wall.mend(j)
                self.jobs[j["id"]] = j

    # ------------------------------------------------------------ process
    def start(self):
        for d in (DRAFTS, INPUT, USER, os.path.join(store.DATA, "logs")):
            os.makedirs(d, exist_ok=True)
        parts.folders()
        for d in ("custom_nodes/comfyui-impact-pack/js", "web_none", "input"):  # empty folders get lost in copies, and the engine does not start without them
            os.makedirs(os.path.join(store.ENGINE, d), exist_ok=True)
        paths = os.path.join(store.DATA, "model_folders.yaml")
        with open(paths, "w", encoding="utf8") as f:
            for i, d in enumerate(x for x in store.settings()["model_folders"] if os.path.isdir(x)):
                f.write(f"more_{i}:\n    checkpoints: '{d}'\n")
            f.write(f"studio:\n    custom_nodes: '{NODES}'\n")  # the app's own steps
        root = os.path.realpath(os.path.join(store.HOME, "engine"))
        cmd = [os.path.join(root, "python", "python.exe"), "-s", os.path.join(root, "ComfyUI", "main.py"), "--port", str(PORT),
               "--offline", "--disable-auto-launch", "--disable-metadata", "--disable-dynamic-vram", "--use-sage-attention",
               "--front-end-root", os.path.join(root, "ComfyUI", "web_none"), "--database-url", "sqlite:///:memory:",
               "--output-directory", DRAFTS, "--input-directory", INPUT, "--temp-directory", store.DATA, "--user-directory", USER]
        if os.environ.get("STUDIO_CPU"):  # only to see whether it starts, where there is no graphics card
            cmd += ["--cpu"]
        cmd += ["--extra-model-paths-config", paths]
        env = {**os.environ, "STUDIO_PID": str(os.getpid()), "YOLO_CONFIG_DIR": USER, "YOLO_AUTOINSTALL": "false", "YOLO_OFFLINE": "true",
               "PYTHONIOENCODING": "utf8", "HF_HUB_OFFLINE": "1"}
        self.ready, self.message = False, "Starting"
        self.log = open(os.path.join(store.DATA, "logs", "engine.log"), "w", encoding="utf8")
        self.proc = subprocess.Popen(cmd, cwd=os.path.join(root, "ComfyUI"), env=env, stdout=self.log, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    async def get(self, path):
        async with self.http.get(URL + path, timeout=aiohttp.ClientTimeout(total=20)) as r:
            return await r.json()

    async def post(self, path, body):
        async with self.http.post(URL + path, json=body, timeout=aiohttp.ClientTimeout(total=30)) as r:
            return r.status, (await r.json() if "json" in r.headers.get("Content-Type", "") else None)

    async def run(self):
        """Background work: wait for the engine, follow it, pick up what it finishes."""
        self.http = aiohttp.ClientSession()
        self.start()
        asyncio.create_task(self.listen())
        while True:
            try:
                if self.proc.poll() is not None:
                    self.ready, self.message = False, "Stopped"
                    for j in self.live():
                        self.fail(j, "The drawing engine stopped. Use 'Restart engine', then try again.")
                elif not self.ready:
                    await self.get("/system_stats")
                    self.ready, self.message = True, "Ready"
                else:
                    if self.until and time.time() >= self.until:
                        await self.arrange(paused=False)
                    await self.collect()
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                pass
            await asyncio.sleep(1)

    async def listen(self):
        while True:
            try:
                async with self.http.ws_connect(f"ws://127.0.0.1:{PORT}/ws?clientId={self.client}", max_msg_size=0) as ws:
                    async for m in ws:
                        if m.type == aiohttp.WSMsgType.BINARY and m.data[:4] == b"\0\0\0\1":  # a live preview picture
                            j = next((x for x in self.live() if x["status"] == "working"), None)
                            if j:
                                n = self.frames.get(j["id"], (0,))[0] + 1
                                self.frames[j["id"]] = (n, "image/png" if m.data[7] == 2 else "image/jpeg", bytes(m.data[8:]))
                        elif m.type == aiohttp.WSMsgType.TEXT:
                            e = m.json()
                            d = e.get("data") or {}
                            j = next((x for x in self.live() if x["prompt_id"] and x["prompt_id"] == d.get("prompt_id")), None)
                            if j and e["type"] == "executing" and d.get("node"):
                                j["status"], j["began"] = "working", j.get("began") or time.time()
                                step = (j.get("steps") or {}).get(str(d["node"]))
                                if j["phase"] == "anim" and step and j.get("step") and step[1] < j["step"][0] and "face" not in step[0]:  # something is still loading: the bar does not go back. But the last step asks for the close-ups first
                                    continue
                                j["part"] = 0
                                j["stage"] = step[0] if step else STAGE.get(str(d["node"]), j.get("stage") or "Preparing")
                                if j["phase"] == "draft" and str(d["node"]) == "13" and (j.get("grow") or j.get("try") or j.get("pairs")):
                                    j["stage"] = "Cut off a little, adding the rest" if j.get("grow") else f"Two people, redrawing ({j['pairs']} of {ALONE})" if j.get("pair") else f"Cut off, drawing again ({j['try']} of {self.tries(j)})"
                                j["step"] = step[1:] if step else None
                            elif j and e["type"] == "progress":
                                if not (j["phase"] == "anim" and j.get("step") and not j["step"][0]):  # the first step is many small ones
                                    j["part"] = round(d["value"] / max(1, d["max"]), 2)
            except (aiohttp.ClientError, OSError, ValueError):
                pass
            await asyncio.sleep(1)

    # ------------------------------------------------------------ jobs
    # A sticker is made in two steps: a draft (the first drawing), then the finish (enlarging, face, eyes, hands, cutting out).
    # phase: draft = stop after the first step and wait for a decision, finish = the second step, full = both at once
    def live(self):
        return [j for j in self.jobs.values() if j["status"] in LIVE]

    @staticmethod
    def draft(j):
        """The picture to show: the finished sticker, or the draft while it is being looked at."""
        return os.path.join(DRAFTS, j["id"], (j.get("file") if j["status"] == "done" else j.get("draft")) or "none")

    # ------------------------------------------------------------ how long it takes
    @staticmethod
    def pace(j):
        """(what kind of work this is, how much of it)"""
        if j.get("kind") == "anim":
            many = 1 if j.get("redo") else len(j["prompt"].split("\n"))
            return f"anim {j.get('quality') or 'quick'}" + (" follow" if j.get("follow") and not j.get("redo") else ""), max(1, many * float(j.get("seconds") or 3))
        if j.get("kind") == "edit":
            return "edit", 1
        if j.get("group"):  # the more people, the longer
            return "group " + ("full" if j.get("onward") or j["phase"] == "full" else j["phase"]), 3 + len(j["group"])
        return (f"{j['kind']} " if j.get("kind") in ("wall", "wear", "card") else "") + ("full" if j.get("onward") or j["phase"] == "full" else j["phase"]), 1

    def took(self, j):
        """Remembers how long it took, for the next time."""
        if j.get("took"):
            k, n = self.pace(j)
            was = self.times.get(k)
            self.times[k] = round(j["took"] / n if was is None else was * .7 + j["took"] / n * .3, 2)
            store.write_json(TIMES, self.times)

    def left(self, j):
        """About how many seconds are left for this one."""
        if j["status"] not in LIVE:
            return 0
        k, n = self.pace(j)
        whole = self.times.get(k, USUAL.get(k, 40)) * n
        if not j.get("began"):
            return round(whole)
        gone = time.time() - j["began"]
        if j.get("kind") == "anim" and j.get("step"):
            p = j["step"][0] + (j.get("part") or 0) * j["step"][1]
            if p > .2:  # by now it shows how fast this one goes
                whole = gone / p
        return round(max(whole - gone, whole * .04, 1))

    def place(self, j):
        """Where it is in the queue: a small number is sooner."""
        if j["status"] == "working":
            return 0
        if j["id"] in self.parked:
            return 2000 + list(self.parked).index(j["id"])
        return 1 + self.line.index(j["prompt_id"]) if j.get("prompt_id") in self.line else 1000 if j.get("prompt_id") else 5000

    # ------------------------------------------------------------ the queue
    async def arrange(self, order=None, paused=None):
        """Another order for what is waiting (ids, the rest follows as it was), or pause and go on. What is being drawn now is always finished first."""
        async with self.moving:
            q = await self.get("/queue")
            mine = {j["prompt_id"]: j for j in self.live() if j.get("prompt_id") and j["id"] in self.bodies and not j.get("sending")}
            wait = [mine[x[1]] for x in sorted(q["queue_pending"], key=lambda x: x[0]) if x[1] in mine]
            for j in wait:
                j["sending"] = True
            try:
                if wait:
                    await self.post("/queue", {"delete": [j["prompt_id"] for j in wait]})
                    now = {x[1] for x in (await self.get("/queue"))["queue_running"]}
                    for j in wait:
                        if j["prompt_id"] not in now and j["status"] in LIVE:
                            self.parked[j["id"]] = self.bodies[j["id"]]
                            j["prompt_id"] = None
            finally:
                for j in wait:
                    j.pop("sending", None)
            if paused is not None:
                self.paused, self.until = paused, None
            if order:
                at = {x: i for i, x in enumerate(order)}
                self.parked = dict(sorted(self.parked.items(), key=lambda x: at.get(x[0], len(at))))
            if not self.paused:
                for i in list(self.parked):
                    body, j = self.parked.pop(i, None), self.jobs.get(i)
                    if body and j and j["status"] in LIVE:
                        j["sending"] = True  # nobody else sends it meanwhile
                        try:
                            await self.hand(j, {**body, "front": False})
                        except store.Problem as e:
                            self.fail(j, str(e))
                        finally:
                            j.pop("sending", None)
            q = await self.get("/queue")
            self.line = [x[1] for x in q["queue_running"]] + [x[1] for x in sorted(q["queue_pending"], key=lambda x: x[0])]

    async def hand(self, j, body):
        """Gives the work for one picture to the engine."""
        code, a = await self.post("/prompt", body)
        if code != 200:
            why = [x["message"] + " " + x["details"] for n in (a or {}).get("node_errors", {}).values() for x in n["errors"]]
            raise store.Problem("The engine refused this character: " + ("; ".join(why) or str((a or {}).get("error"))))
        j["prompt_id"] = a["prompt_id"]
        self.bodies[j["id"]] = body

    def keep_note(self, j):
        store.write_json(os.path.join(DRAFTS, j["id"], "job.json"), {k: v for k, v in j.items() if k != "frame"})

    def fail(self, j, why):
        self.frames.pop(j["id"], None)
        self.parked.pop(j["id"], None)
        redo = j.pop("redo", None)
        if redo:  # the animation is as it was before
            shutil.rmtree(os.path.join(DRAFTS, j["id"], redo["name"]), ignore_errors=True)
            j.update(status="done", error="" if why == "Stopped." else why)
        elif j["phase"] == "finish":  # the draft is still good
            j.update(status="review", error=why)
        else:
            j.update(status="failed", error=why)

    async def collect(self):
        live = self.live()
        if not live:
            return
        q = await self.get("/queue")
        waiting = {x[1] for x in q["queue_running"] + q["queue_pending"]}
        self.line = [x[1] for x in q["queue_running"]] + [x[1] for x in sorted(q["queue_pending"], key=lambda x: x[0])]
        for j in live:
            pid = j["prompt_id"]
            if pid in waiting or j.get("sending") or j["id"] in self.parked:
                continue
            if not pid:
                await self.release(j)
                continue
            h = (await self.get("/history/" + pid)).get(pid)
            if j["status"] not in LIVE or j["id"] not in self.jobs or j["prompt_id"] != pid or j.get("sending"):
                continue
            if not h:
                self.fail(j, "The engine lost this character. Try again.")
                continue
            if j["phase"] == "edit" and h["status"]["status_str"] == "success":
                name = await asyncio.get_running_loop().run_in_executor(None, edit.compose, os.path.join(DRAFTS, j["id"]), h["outputs"])
                self.frames.pop(j["id"], None)
                if name:
                    j.update(status="done", file=name, took=round(time.time() - j["began"]) if j.get("began") else None)
                    self.keep_note(j)
                    continue
            if j["phase"] == "anim" and h["status"]["status_str"] == "success" and j.get("film"):
                place = os.path.join(DRAFTS, j["id"])
                p = os.path.join(place, "animation.webp")
                redo, film = j.get("redo"), list(j["film"])
                if redo:
                    film[redo["part"] - 1] = redo["name"]
                j.update(stage=animate.LAST[0], step=list(animate.LAST[1:]), part=0)
                try:
                    await asyncio.get_running_loop().run_in_executor(None, lambda: timing.finish(place, film, p, j["rate"], 92 if j.get("quality") == "quick" else 98))
                except (OSError, ValueError) as e:
                    self.fail(j, str(e))
                    continue
                if redo:  # the drawings stay until the animation is saved, so that one movement can be made again
                    shutil.rmtree(os.path.join(place, j["film"][redo["part"] - 1]), ignore_errors=True)
                    lines = j["prompt"].split("\n")
                    lines[redo["part"] - 1], j["seeds"][redo["part"] - 1] = redo["line"], redo["seed"]
                    j.update(film=film, prompt="\n".join(lines))
                for n, size in enumerate(animate.COPIES, 1):  # so it plays at once
                    await asyncio.get_running_loop().run_in_executor(None, animate.strip, p, size)
                    j["part"] = round(n / len(animate.COPIES), 2)
                if j["status"] not in LIVE or j["id"] not in self.jobs or j["prompt_id"] != pid:  # stopped meanwhile
                    continue
                self.frames.pop(j["id"], None)
                j.update(status="done", file=os.path.basename(p), error=None, rev=(j.get("rev") or 0) + 1, took=round(time.time() - j["began"]) if j.get("began") else None)
                self.took(j)
                j.pop("redo", None)
                self.keep_note(j)
                continue
            files = h["outputs"].get("70" if j["phase"] == "draft" else "37", {}).get("images") or []
            if files and h["status"]["status_str"] == "success":
                done = "review" if j["phase"] == "draft" else "done"
                drawn = h["outputs"].get("214", {}).get("images")
                if drawn:  # the face of a new character: the next steps and versions follow it
                    shutil.copyfile(os.path.join(DRAFTS, j["id"], drawn[0]["filename"]), face.file(j, INPUT))
                name = files[0]["filename"]
                if j["phase"] == "draft" and self.may_check(j):
                    more, name = await asyncio.get_running_loop().run_in_executor(None, self.settle, j, name, self.may_retry(j))
                    if j["status"] not in LIVE or j["id"] not in self.jobs or j["prompt_id"] != pid:  # stopped meanwhile
                        continue
                    if more or j.get("onward"):
                        if not more:
                            j["draft"] = name
                        began = j.get("began")
                        try:
                            await self.send(j, "draft" if more else "finish", again=True)
                            j["began"] = began
                        except (store.Problem, aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                            self.fail(j, str(e) or "The engine did not answer. Try again.")
                        continue
                if done == "done" and not j.get("kind") and not j.get("scene"):
                    await asyncio.get_running_loop().run_in_executor(None, self.tidy, os.path.join(DRAFTS, j["id"], name))
                said = ""
                if j.get("kind") == "card":
                    j.update(views=name, face_files=[h["outputs"][f"37{i}"]["images"][0]["filename"] for i in range(len(j["faces"]))])
                    try:
                        name, said = await asyncio.get_running_loop().run_in_executor(None, card.compose, j, os.path.join(DRAFTS, j["id"]))
                    except (OSError, ValueError) as e:
                        self.fail(j, f"The card could not be put together: {e}")
                        continue
                j["draft" if done == "review" else "file"] = name
                warn = said if j.get("kind") == "card" else "" if j.get("kind") in ("wall", "wear") or j.get("scene") else await asyncio.get_running_loop().run_in_executor(None, look_over, os.path.join(DRAFTS, j["id"], name), done == "review")
                if j.get("pair") and not j.get("kind"):
                    warn = " ".join(x for x in ("There seems to be more than one person.", re.sub(r"There are \d+ separate parts in this picture\.", "", warn).strip()) if x)
                self.frames.pop(j["id"], None)
                j.update(status=done, warn=warn, error=None, took=round(time.time() - j["began"]) if j.get("began") else None)
                self.took(j)
                if done == "done" and j.get("auto") and warn:  # worth a look before it takes a place in the library
                    j.pop("auto")
                self.keep_note(j)
                if done == "done" and j.get("auto"):
                    asyncio.create_task(self.kept(j))
            else:
                e = next((m[1].get("exception_message") for m in h["status"]["messages"] if m[0] == "execution_error"), None)
                stopped = any(m[0] == "execution_interrupted" for m in h["status"]["messages"])
                self.fail(j, "Stopped." if stopped else re.sub(r"\bsticker", "character", e.strip()) if e else "No character was found in the picture. Try again with another seed.")

    @staticmethod
    def tidy(path):
        """White that was left between curls and strands of hair goes. When anything is wrong the picture stays as it was."""
        try:
            with Image.open(path) as im:
                new, dpi = gaps.clean(im), im.info.get("dpi")
            if new:
                new.save(path + ".part", "PNG", **({"dpi": dpi} if dpi else {}))
                os.replace(path + ".part", path)
        except (OSError, ValueError, IndexError) as e:
            print("hair was not cleaned:", e)

    @staticmethod
    def may_check(j):
        """New drawings of one character on white are looked at before they are finished: is there one person, and does the figure fit?"""
        return not (j.get("kind") or j["mode"] in ("redraw", "dress") or j.get("scene"))

    @staticmethod
    def may_retry(j):
        """Only new drawings whose figure can fit: not when running off the picture is allowed, or when the pose itself does."""
        if not Engine.may_check(j) or j.get("crop", store.settings()["crop"]):
            return False
        return not any(q and not (0 <= q[0] <= 1 and 0 <= q[1] <= 1) for q in (j.get("pose") or {}).get("points") or [])

    @staticmethod
    def free(j):
        """May the app choose the shape of the page?"""
        return not j.get("pose") and j.get("shape") not in PAGE

    @staticmethod
    def tries(j):
        return TRIES + (SHAPES if Engine.free(j) else 0)

    @staticmethod
    def settle(j, name, fits=True):
        """After a drawing: (is there another step?, the best drawing so far). One with several people is drawn again. A figure that is cut off a little gets the missing strip;
        otherwise, or when that did not help, it is drawn again. fits: False when running off the picture is allowed. The drawing that is used gets the size it was asked for."""
        folder, grown = os.path.join(DRAFTS, j["id"]), j.pop("grow", None)
        with Image.open(os.path.join(folder, name)) as im:
            im.load()
        if grown:
            im = edit.even(im, INPUT, j["id"])
            im.save(os.path.join(folder, name))
        else:  # the missing strip does not bring anybody else
            j["pair"] = people.several(im)
        sides = cut_sides(im) if fits else {}
        cut = sum(sides.values())
        j.setdefault("page", list(im.size))
        best, score = j.get("best"), round(cut, 4) + 10 * j["pair"]  # one person who is cut off is better than two who are not
        if not best or score < best[0]:
            best = j["best"] = [score, name, j["page"]]
        if j["pair"] and j.get("pairs", 0) < ALONE:
            j["pairs"] = j.get("pairs", 0) + 1
            return True, name
        touched = sum(v * (im.width if k in ("top", "bottom") else im.height) for k, v in sides.items()) / min(im.size)
        if cut and not grown and not j["pair"] and touched < LITTLE:
            j["grow"] = edit.extend(im, sides, INPUT, j["id"])
            return True, name
        if cut and not j["pair"] and j.get("try", 0) < Engine.tries(j):
            j["try"] = j.get("try", 0) + 1
            if Engine.free(j) and j["try"] <= SHAPES:
                j["page"] = list(other_shape(*j["page"], sides))
            return True, name
        j["pair"] = best[0] >= 10
        path = os.path.join(folder, best[1])
        with Image.open(path) as im:
            small = im.convert("RGB").resize(best[2], Image.LANCZOS) if list(im.size) != best[2] else None
        if small:
            small.save(path)
        return False, best[1]

    async def release(self, j):
        """A picture that waits for the first one of the same character and theme, to wear the same clothes."""
        first = self.jobs.get(j.get("after"))
        if first and first["status"] in LIVE:
            return
        if first and first["status"] in ("review", "done"):
            await asyncio.get_running_loop().run_in_executor(None, self.follow, j, first)
        else:  # the first one was stopped or failed: this one takes its place
            for x in self.jobs.values():
                if x is not j and x.get("after") == j["after"] and not x.get("prompt_id"):
                    x["after"] = j["id"]
        j.pop("after", None)
        try:
            await self.send(j, j["phase"])
        except (store.Problem, aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            self.fail(j, str(e) or "The engine did not answer. Try again.")

    def follow(self, j, first):
        """Takes the clothes, and the face when it was drawn for this character, from another picture."""
        try:
            if wear.may(first["rating"], j["rating"]):
                wear.picture(self.draft(first), wear.file(j, INPUT))
            if j.get("face_new") and first.get("face_new") == j["face_new"] and os.path.isfile(face.file(first, INPUT)):
                shutil.copyfile(face.file(first, INPUT), face.file(j, INPUT))
        except (OSError, ValueError):  # the clothes in the prompt still count
            pass

    preparing = 0  # how many requests for new pictures are being worked out

    def guide(self, name, theme):
        return wear.guides(name, theme, [j for j in self.jobs.values() if j.get("library", "") == store.current()["id"] and j.get("kind") not in ("wall", "card")], self.draft)

    def build(self, j):
        """The work for one step of one picture, with the LoRAs. Finishing a draft uses the ones it was drawn with."""
        if j["phase"] == "anim":
            j["loras"] = loras.chosen("anim")
            return loras.put_video(self.plan(j), j)
        if j["phase"] != "finish":
            j["loras"] = loras.chosen(j.get("kind"))
        style.check(j.get("style"), j.get("rating"), j["full"])
        plain, two = (j["full"], j["full_negative"]), (j.get("duo") or {}).get("full")
        full, j["full_negative"] = style.put(j.get("style"), *plain)
        feel = j["phase"] != "edit" and not j.get("whole") and not j.get("group") and j.get("kind") not in ("card", "wear", "edit")  # those keep to the picture they start from, or have nobody in them
        j["full"] = loras.words(j, rules.with_feel(full, j.get("theme")) if feel else full)
        if two:
            j["duo"]["full"] = rules.with_feel(two, j.get("theme"))
        try:
            return loras.put(self.plan(j), j)
        finally:
            j["full"], j["full_negative"] = plain
            if two:
                j["duo"]["full"] = two

    def plan(self, j):
        g, j["steps"] = copy.deepcopy(GRAPH), {}
        g["3"]["inputs"]["ckpt_name"] = j["model"]
        if j["phase"] == "edit":
            return edit.graph(g, j)
        if j.get("group"):
            g, j["steps"] = blend.graph(g, j, INPUT, DRAFTS, detail.load(GRAPH), lambda t: loras.words(j, t))
            return g
        if j.get("kind") == "wall":
            g, j["steps"] = wall.graph(g, j, INPUT, wear.put)
            return g
        if j.get("kind") == "wear":
            return wardrobe.graph(g, j)
        if j.get("duo"):
            if j["phase"] != "finish":
                face.keep_file(j, INPUT)
                if j["mode"] == "redraw":
                    self.page(j)
            g, j["steps"] = duo.graph(g, j, INPUT, lambda t: loras.words(j, t), detail.load(GRAPH))
            return g
        if j.get("kind") == "card":
            return card.graph(g, j, INPUT, lambda t: loras.words(j, t))
        if j["phase"] == "anim":
            g, j["steps"] = animate.graph(j, INPUT, GRAPH["17"]["inputs"]["model_name"])
            return g
        g["37"]["inputs"].update(folder=j["id"], name=j["stem"])
        for n in ("49", "50", "55"):
            g[n]["inputs"].update(prompt=j["full"], name=j["stem"], prompt_folder=store.settings()["prompts"])
        if j["phase"] != "draft":
            rows = style.details(j.get("style"), detail.load(GRAPH))
            if j["mode"] == "dress":  # the head comes from the old picture
                rows = [{**x, "on": x["on"] and x["id"] not in ("face", "eyes")} for x in rows]
            j["steps"] = detail.apply(g, j, rows)
            face.put(g, j, INPUT)
            if j["mode"] == "dress":
                dress.head_back(g, j)
        if j["phase"] == "finish":
            g["71"] = {"class_type": "LoadImage", "inputs": {"image": f"{j['id']}/{j['draft']} [output]"}}
            g["18"]["inputs"]["image"] = ["71", 0]
            for n in ("10", "11", "12", "13", "203"):
                g.pop(n, None)
            return self.behind(g, j)
        if j["mode"] == "dress":
            g["10"]["inputs"]["text"], g["11"]["inputs"]["text"] = j["full"], j["full_negative"]
            dress.draw(g, j)
            g.pop("12", None)
            wear.put(g, j, INPUT)
            dress.soft(g)
            if j["phase"] != "draft":
                g["18"]["inputs"]["image"] = ["14", 0]
                return g
            g["70"] = {"class_type": "SaveImage", "inputs": {"images": ["14", 0], "filename_prefix": j["id"] + "/draft"}}
            return {k: v for k, v in g.items() if int(k) < 15 or k in ("70", "80", "81", "82", "83", "84", "85", "100", "101", "102", "201", "202", "220", "221")}
        crop = j.get("shot", "full") != "full" if j.get("scene") else j.get("crop", store.settings()["crop"])  # a closer view of a scene cuts the figure off on purpose
        g["10"]["inputs"]["text"], g["11"]["inputs"]["text"] = (j["full"], j["full_negative"]) if crop else store.whole(j["full"], j["full_negative"])
        if j["phase"] == "draft" and j.get("grow"):
            return edit.extended({k: g[k] for k in ("3", "4", "10", "11")}, j)
        g["13"]["inputs"]["seed"] = j["seed"]
        if crop:  # keep a character that runs off the picture instead of drawing it again
            g["13"]["inputs"]["extra_tries"] = 0
        if j["mode"] == "redraw":
            g["60"] = {"class_type": "LoadImage", "inputs": {"image": self.page(j)}}
            g["61"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["60", 0], "vae": ["3", 2]}}
            g["13"]["inputs"].update(latent_image=["61", 0], denoise=j["amount"], extra_tries=0)
            del g["12"]
        else:
            g["12"]["inputs"]["prompt"] = j["full"] + (", lying" if store.level(j["full"]) else "")  # only the size is taken from it: this node knows 'lying' and 'on back', but not 'lying on stomach' or 'sleeping'
            if j.get("shape") in PAGE:
                W, H = PAGE[j["shape"]]
                g["12"] = {"class_type": "EmptyLatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}}
            pose.put(g, j, INPUT)
            if j["phase"] == "draft":
                g["13"]["inputs"]["extra_tries"] = 0  # settle() decides what happens to a figure that is cut off
            if j["phase"] == "draft" and (j.get("try") or j.get("pairs")):
                W, H = larger(*j["page"], max(0, j.get("try", 0) - (SHAPES if self.free(j) else 0)))
                g["12"] = {"class_type": "EmptyLatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}}
                g["13"]["inputs"].update(seed=(j["seed"] + j.get("try", 0) * 7919 + j.get("pairs", 0) * 104729) % 2 ** 48)  # the same seed always gives the same tries
            if j["phase"] != "draft":
                wear.put(g, j, INPUT)
                wardrobe.follow(g, j, INPUT)
        if j["phase"] == "draft":
            g = {k: g[k] for k in ("3", "4", "10", "11", "12", "13", "60", "61", "100", "101", "102") if k in g}
            face.put(g, j, INPUT)
            wear.put(g, j, INPUT)
            wardrobe.follow(g, j, INPUT)
            g["70"] = {"class_type": "SaveImage", "inputs": {"images": ["13", 0], "filename_prefix": j["id"] + "/draft"}}
        return self.behind(g, j)

    @staticmethod
    def behind(g, j):
        """A picture with a background is not cut out: the whole page is saved."""
        if j.get("scene"):
            if "13" in g:
                wall.calm(g, "13")
            if "15" in g:
                g["37"] = {"class_type": "SaveImage", "inputs": {"images": g.pop("15")["inputs"]["image"], "filename_prefix": f"{j['id']}/{j['stem']}"}}
        return g

    @staticmethod
    def page(j):
        """The picked sticker on a white page, as the starting point for redrawing it."""
        with Image.open(store.sticker_path(j["old"])) as im:
            im = im.convert("RGBA")
        if j.get("scene"):  # with a background it fills the page
            k = math.sqrt(896 * 1344 / (im.width * im.height))
            name = j["id"] + ".png"
            im.convert("RGB").resize(tuple(max(512, round(v * k / 8) * 8) for v in im.size), Image.LANCZOS).save(os.path.join(INPUT, name))
            return name
        w, h = min(SIZES.values(), key=lambda s: abs(math.log(s[0] / s[1] * im.height / im.width)))
        k = min(w / im.width, h / im.height) * .94
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        page = Image.new("RGBA", (w, h), "white")
        page.alpha_composite(im, ((w - im.width) // 2, (h - im.height) // 2))
        name = j["id"] + ".png"
        page.convert("RGB").save(os.path.join(INPUT, name))
        return name

    def need_ready(self):
        if not self.ready:
            raise store.Problem("The drawing engine is still starting. Try again in a moment.")
        parts.need()

    async def send(self, j, phase, again=False):
        """Puts one step of one sticker in the engine's queue."""
        if j.get("sending"):
            raise store.Problem("This character is already on its way.")
        j["sending"] = True
        try:
            await self.send_now(j, phase, again)
        finally:
            j.pop("sending", None)

    async def send_now(self, j, phase, again, front=False):
        """again: the next step of the same request, such as another try for a figure that was cut off. It goes before the rest of the queue. front: so does this one, from the start."""
        if not again and phase in ("draft", "full"):
            for k in ("try", "best", "page", "onward", "grow", "pairs", "pair"):
                j.pop(k, None)
            if phase == "full" and self.may_check(j):  # the drawing is checked before it is finished
                j["onward"], phase = True, "draft"
        j["phase"] = phase
        extra = {"preview_method": "taesd" if store.settings()["preview"] else "none"}
        graph = await asyncio.get_running_loop().run_in_executor(None, self.build, j)
        body = {"prompt": graph, "client_id": self.client, "extra_data": extra, "front": again or front}
        if self.paused and not again and not front:
            self.bodies[j["id"]] = self.parked[j["id"]] = body
            j["prompt_id"] = None
        else:
            await self.hand(j, body)
        j.update(status="waiting", stage="Waiting", step=None, part=0, error=None, began=None, warn="")

    @staticmethod
    def not_taken(name):
        """A new character can't have the name of somebody in this library: their look would change."""
        want = store.slug(name).lower()
        if any(store.slug(x).lower() == want for x in store.people_of(store.current())):
            raise store.Problem(f"There is already a character called {' '.join(name.split())}. Choose them under Existing, or give the new one another name.")

    async def generate(self, r):
        """r: old (sticker to replace), or theme + label, or theme + labels (a batch from the list);
        prompt, common, negative_how ('', add or replace) and negative_own (the words for that), rating, seed, mode, amount, count, sheet, review, pose.
        face: off, light, normal or strong. Follows the face of the picture in the library.
        A batch has people (from the lists) or names (new, with the prompt; without one everybody gets a random look), and themes, ratings, own_theme (also in her own theme),
        outfit ('' her own if the theme has one, otherwise a new one; 'auto' a new one; 'random' the one of somebody in the theme), extra (added to every prompt),
        variations (one version of everybody for each), poses (used in turn)"""
        self.need_ready()
        if r.get("old") and store.prompt_of(r["old"]).get("group"):
            if r.get("mode") == "dress":
                raise store.Problem("The outfit can't be changed in a picture of a group. Change it in the character's own picture, and put them together again.")
            return await self.regroup(r["old"], r)
        where = None  # where: the theme and rating of each character, if they differ
        old, rating, theme = r.get("old") or "", r.get("rating"), store.slug(r.get("theme")).lower()
        how, own = (str(r.get("negative_how") or ""), str(r.get("negative_own") or "")) if "negative_how" in r or not old else (lambda p: (p["negative_how"], p["negative_own"]))(store.prompt_of(old))
        how = how if how in ("add", "replace") else ""
        texts = [r.get("prompt") or "", r.get("common") or "", store.negative(how, own)]
        whose, close = {}, {}  # stem -> whose picture it is; name -> intimate details of a new character
        if old:
            store.sticker_path(old)
            theme = old.split("/")[0]
            m = store.FILE.match(os.path.splitext(old.split("/")[-1])[0])
            if not m:
                raise store.Problem("This file name has no rating in it, so it can't be remade.")
            rating = rating or m[2]
            was = pick.look(store.prompt_of(old)["prompt"] or "")
            if was and texts[0].strip() and not r.get("auto"):
                texts[0] = pick.hold(texts[0], was)
            todo = [(f"{m[1]}_{store.slug(rating)}_{m[3]}", *texts)]
            whose[todo[0][0]] = next((x for x in mix.data().people if store.slug(x) == m[1]), "")
        elif r.get("people") or r.get("names"):
            fresh, keep, want = not r.get("people"), str(r.get("outfit") or ""), []
            names = list(dict.fromkeys(" ".join(str(x).split(",")[0].split()) for x in (r.get("names") if fresh else r["people"])))
            names = [x for x in names if store.slug(x)]
            for x in names if fresh else ():
                self.not_taken(x)
            rates = [x for x in r.get("ratings") or [] if x in store.ratings()]
            if fresh and not rates:
                rates = store.ratings()[:1]
            for x in names:
                home = [] if fresh or not r.get("own_theme") else [mix.person(x)["theme"]]
                want += [(x, t, g) for t in dict.fromkeys(home + [store.slug(t).lower() for t in r.get("themes") or []]) if t for g in rates]
            if not want:
                raise store.Problem("Choose at least one character, one theme and one rating folder.")
            if len(want) > 100:
                raise store.Problem(f"That is {len(want)} pictures at once. The most is 100, so choose fewer.")
            if fresh and not texts[0].strip():  # nobody described them: a random look for each, and an outfit, since the look has no clothes
                texts[0], keep = store.LOOK_MAN if r.get("man") else store.LOOK, keep or "auto"
            if fresh:
                if r.get("man") and not store.man(texts[0]):
                    texts[0] = "adult man, male focus, " + texts[0]
                store.final_prompt(texts[0], "", "")  # every choice is checked, also the ones that are not picked
            # what is picked at random for a new character stays the same in all her pictures
            looks, todo, where = (pick.spread(store.choose(texts[0].replace("{name}", "")), names, bool(r.get("man"))) if r.get("spread") else {x: pick.complete(store.choose(texts[0].replace("{name}", "")), bool(r.get("man"))) for x in names}) if fresh else {}, [], []
            for x, t, g in want:
                c, n = mix.shared(t, g)[0], texts[2]
                if fresh:
                    scene = mix.outfit("", t, g, keep, mix.split(looks[x], x)[0])[1] if keep in ("random", "auto") else ""
                    todo.append((f"{store.slug(x)}_{store.slug(g)}_{t}", mix.join(mix.split(looks[x], x)[0], scene) if scene else looks[x], c, n))
                    if x not in close:
                        close[x] = pick.born(t, bool(r.get("man")), next((k for k in rates if k in pick.INTIMATE), "+"))
                else:
                    todo.append((store.slug(mix.label(x, t, g)), mix.mix(x, t, g, keep)["prompt"], c, n))
                whose[todo[-1][0]] = x
                where.append((t, g))
            rating = where[0][1]
        else:
            parts = [x.strip() for x in str(r.get("label") or "").split(",")]
            name, title = store.slug(parts[0]), store.slug(parts[3]).lower() if len(parts) > 3 else ""
            if not name:
                raise store.Problem("Give the character a name first.")
            if not theme:
                raise store.Problem("Choose a theme first.")
            person = mix.data().people.get(" ".join(parts[0].split()))
            if r.get("look") not in (None, "-"):  # a new character: how she looks is up to the person. The rest is the outfit and the pose
                self.not_taken(parts[0])
                pick.check_look(r["look"])
                close[" ".join(parts[0].split())] = ", ".join(pick.only_bodily(r.get("intimate"))) or pick.born(theme, bool(r.get("man")), rating)  # nothing chosen: at random
                r["look"] = ", ".join([*(["adult man", "male focus"] if r.get("man") else ["adult woman"]), *(x for x in pick.words(r["look"]) if x.lower() not in pick.WHO)])
                r["look"] = pick.toned(r["look"], texts[0])
                texts[0] = mix.join(r["look"], texts[0])
            elif person:  # somebody who is there already keeps their look
                texts[0] = pick.hold(texts[0], person["look"])
                if rating in pick.INTIMATE and not mix.intimate(person["name"]):  # none yet: these are saved with the first picture that is kept
                    close[" ".join(parts[0].split())] = ", ".join(pick.only_bodily(r.get("intimate")))
            texts[0] = texts[0].replace("{name}", parts[0])
            if r.get("man") and not store.man(texts[0]) and texts[0].strip():  # the form is set to a man
                texts[0] = "adult man, male focus, " + texts[0]
            todo = [("_".join(x for x in (name, store.slug(rating), theme, title) if x), *texts)]
            whose[todo[0][0]] = " ".join(parts[0].split())
        if rating not in (store.known() if old else store.ratings()):
            raise store.Problem("Choose a rating, so the character is saved in the right folder.")
        model = r.get("model") or store.model()
        if model not in store.models():
            raise store.Problem(f"The model {model} was not found. Choose another one in Advanced.")
        count = max(1, min(20, int(r.get("count") or 1)))
        vary = [x for x in (str(v).strip() for v in r.get("variations") or []) if x] or [""]
        worn, turns = list(dict.fromkeys(str(x or "") for x in r.get("garments") or [])) if where else [], bool(r.get("garment_turns"))
        times = len(vary) * count * (1 if turns else max(1, len(worn)))
        if len(todo) * times > 100:
            raise store.Problem(f"That is {len(todo) * times} pictures at once. The most is 100, so choose fewer.")
        extra, ready = str(r.get("extra") or "").strip(), []
        selection = {key: r[key] for key in store.APPEARANCE_OPTIONS if key in r}
        same = r.get("clothes", store.settings()["clothes"]) and not (r.get("mode") in ("redraw", "dress") and old)
        leads = {}  # (character, theme) -> the pictures that show the clothes; [] when the first one is still to be made
        if same and where:  # a batch: everybody gets one set of clothes for each theme
            at_ = sorted(range(len(todo)), key=lambda i: wear.rank(where[i][1]))  # the mildest rating goes first, so it can guide the others
            todo, where, people_ = [todo[i] for i in at_], [where[i] for i in at_], [want[i][0] for i in at_]
            suits = {}
            for i, (x, (t, g)) in enumerate(zip(people_, where)):
                if (x, t) not in suits:
                    got = await asyncio.get_running_loop().run_in_executor(None, self.guide, x.replace("_", " "), t)
                    suits[x, t] = got[0]["clothes"] if got else wear.colour(wear.parts(store.choose(todo[i][1]))[0], wear.key(x, t))
                todo[i] = (todo[i][0], wear.dress(todo[i][1], suits[x, t]), *todo[i][2:])
        redraw = r.get("mode") == "redraw" and bool(old)
        clothes_only = r.get("mode") == "dress" and bool(old)
        if clothes_only:
            dress.ready()
        off = asyncio.get_running_loop().run_in_executor
        suit, ref = await off(None, wardrobe.find, r["garment"]) if r.get("garment") else None, await off(None, wardrobe.check, r.get("reference"))
        if ref and not face.ready(model):
            raise store.Problem("A reference picture needs the part \"Faces and clothes\", and an SDXL model. Get it in Advanced, under Set up models.")
        if worn:  # several outfits for a batch; "" is an automatic one
            worn = [await off(None, wardrobe.find, x) if x else None for x in worn]
            order = people_ if same else [x[0] for x in want]
            plan = wardrobe.share(order, worn, turns)
        else:
            plan = [(i, suit) for i in range(len(todo))]
        follows = ref and ref["use"] != "style"
        todo, where = [(*todo[i], x) for i, x in plan], [where[i] for i, _ in plan] if where else where
        for i, (s, p, c, n, x) in enumerate(todo):
            if x or follows:  # these clothes instead of the ones in the prompt
                if not (x and r.get("dressed")):  # dressed: the prompt already has the words, and what the person changed after that stays
                    p = wardrobe.put_on(store.choose(p), x["words"] if x else ref["words"] or "fully clothed")
                todo[i] = s, p, wardrobe.undressed(c), n, x
        same = same and not follows
        mine = ", ".join(x for x in pick.words(r.get("clothing")) if not store.YOUNG.search(x))
        if mine:  # the clothes that were chosen in Create go together with those of the theme
            todo = [(s, await off(None, pick.put_on, store.choose(p), mine, *at, store.man(p)), c, n, x) for (s, p, c, n, x), at in zip(todo, where or [(theme, rating)] * len(todo))]
        has = lambda clothes: {rules.same(pick.bare(x)) for x in pick.words(mine)} <= {rules.same(pick.bare(x)) for x in clothes}  # a guide without the chosen clothes would draw its own
        # the background: '' none, 'auto' one that fits the theme, otherwise in words. A redrawn picture keeps what it has
        want_scene, rows = " ".join(str(r.get("scene") or "").split()).strip(" ,"), None
        light, shot = str(r.get("light") or ""), str(r.get("shot") or "full")
        if redraw:
            was = store.prompt_of(old)
            want_scene, light, shot = was.get("scene") or "", was.get("light") or "", was.get("shot") or "full"
        look = style.known(str(r["style"]) if r.get("style") is not None else store.prompt_of(old).get("style") if old else "")
        for g in {rating, *(x[1] for x in where or [])}:
            style.check(look, g, texts[0])
        light, shot = light if light in wall.LIGHTS else "", shot if shot in wall.SHOTS else "full"
        if want_scene == "auto":
            rows = wall.scenes()
        extras = str((r["extras"] if r.get("extras") is not None else store.prompt_of(old).get("extras") if old else "") or "")
        both = r.get("duo") if r.get("duo") is not None else store.prompt_of(old).get("duo") if old else None
        both = await off(None, duo.second, both, rating) if both and want_scene else None
        for (stem, p, c, n, suit), at in zip(todo, where or [(theme, rating)] * len(todo)):
            who = whose.get(stem) or stem.split(f"_{store.slug(at[1])}_")[0].replace("_", " ")
            p = await off(None, mix.with_intimate, p, who, at[1], close.get(whose.get(stem, ""), ""))  # above PG the character's intimate details are in it, as far as the rating allows
            profile = store.character_appearance(who)
            appearance = store.appearance_options({**profile, **selection}) if selection else profile
            save_appearance = bool(selection and (profile or any(appearance.values())))
            for v in vary:
                whole = ", ".join(x for x in (y.strip().strip(",").strip() for y in (p, extra, v)) if x)
                if r.get("extras"):  # the other details from Create
                    whole = pick.with_extras(whole, r["extras"])
                store.final_prompt(whole, c, n)
                for i in range(count):  # checks every prompt before anything starts
                    one, all_ = store.choose(whole), store.choose(c)
                    scene = wall.scene_for(at[0], rows) if rows is not None else want_scene
                    scene = store.choose(scene) if scene else ""
                    ready.append((suit, at, i, stem, one, all_, n, scene, appearance, save_appearance, *wall.behind(wardrobe.stress(one, r["stress"]) if r.get("stress") else wardrobe.stress(one, suit["words"]) if suit else one, all_, n, scene, light, shot, appearance)))
        stands = [None] if redraw or clothes_only else [pose.check(x) for x in r.get("poses") or [r.get("pose")]]  # a redrawn picture keeps the pose it has
        seed = int(r["seed"]) if str(r.get("seed") or "").strip().isdigit() else None
        follow = face.level(r.get("face"))
        old_face = old if not old or (store.prompt_of(old).get("style") or "") in ("", look) else ""  # the face of a chibi is no guide for another style
        of = {}  # title -> the picture whose face is followed
        review, batch, made = r.get("review", store.settings()["review"]), uuid.uuid4().hex[:8], []
        stops = self.stops
        for k, (suit, (theme, rating), i, stem, p, c, n, scene, appearance, save_appearance, full, neg) in enumerate(ready):
            if self.stops != stops:  # "Stop all" was pressed meanwhile
                break
            if i == 0:
                first = random.randrange(1, 2 ** 48) if seed is None else seed
            j = {"id": uuid.uuid4().hex[:12], "batch": batch, "library": store.current()["id"], "old": old, "theme": theme, "rating": rating, "stem": stem,
                 "title": stem.split(f"_{store.slug(rating)}_")[0].replace("_", " "), "prompt": p, "common": c, "negative": n, "negative_how": how, "negative_own": own if how else "",
                 "full": full, "full_negative": neg, "seed": first + i, "mode": "redraw" if redraw else "dress" if clothes_only else "new", "look": str(r.get("look") or "") if r.get("label") and r.get("look") not in (None, "-") else "",
                 "intimate": close.get(whose.get(stem, ""), ""), "pose": stands[k % len(stands)], "shape": r["shape"] if r.get("shape") in PAGE and not redraw and not clothes_only else "",
                 "style": look, "scene": scene, "crop": bool(r.get("crop", store.settings()["crop"])) and not scene, **({"light": light, "shot": shot} if scene else {}), "clothing": mine, "extras": ", ".join(pick.there(extras, p)),
                 "amount": min(1.0, max(.1, float(r.get("amount") or .5))), "model": model, "sheet": r.get("sheet") or "", "made": time.time()}
            j.update(appearance, save_appearance=save_appearance)
            if both:
                if both["name"].lower() == j["title"].lower():
                    raise store.Problem("Choose somebody else as the second character.")
                j["duo"], j["pose"] = dict(both), None
                j["full"], j["duo"]["full"], j["full_negative"] = duo.words(p, theme, rating, both, scene, light, shot, n)
            if old and r.get("auto") in ("new", "replace"):  # goes into the library by itself
                j["auto"] = r["auto"]
            if follow != face.OFF:
                if j["title"] not in of:
                    src = await asyncio.get_running_loop().run_in_executor(None, face.source, j["title"], old_face)
                    draw = None if src or old else face.first(p, random.randrange(1, 2 ** 48), appearance)
                    # drafts of the same character that are still here: the new ones follow the same face
                    twin = draw and next((x for x in reversed(list(self.jobs.values())) if x.get("title") == j["title"] and (x.get("face_new") or {}).get("look") == draw["look"]), None)
                    of[j["title"]] = src, twin["face_new"] if twin else draw, twin
                j.update(face=follow, face_of=of[j["title"]][0], face_new=of[j["title"]][1])
                twin = of[j["title"]][2]
                if twin and os.path.isfile(face.file(twin, INPUT)):
                    shutil.copyfile(face.file(twin, INPUT), face.file(j, INPUT))
            os.makedirs(os.path.join(DRAFTS, j["id"]), exist_ok=True)
            wait = None
            if both:
                await off(None, duo.prepare, j, INPUT)
            if clothes_only:
                if made:  # the same picture: worked out once
                    for x in dress.FILES:
                        await off(None, shutil.copyfile, dress.file(made[0], x, INPUT), dress.file(j["id"], x, INPUT))
                else:
                    await off(None, dress.prepare, old, j["id"], INPUT)
            if suit:
                j.update(garment=suit["id"], wear=suit["words"].split(", "))
                await off(None, wardrobe.picture, suit["id"], wear.file(j, INPUT))
            if ref:
                j["ref"] = ref
                await off(None, wardrobe.show, ref, wardrobe.file(j, INPUT))
            if same and not suit and wear.parts(p)[0]:
                who = j["title"], theme
                if who not in leads:
                    got = await asyncio.get_running_loop().run_in_executor(None, self.guide, *who)
                    if old:  # a remake follows the picture itself
                        got = [x for x in got if x["f"] == old]
                    busy = next((x for x in self.jobs.values() if not got and not old and x["status"] in LIVE and x.get("kind") not in ("edit", "anim", "wall", "wear", "card") and not wear.borrowed(x) and (x.get("title"), x.get("theme")) == who and not x.get("after")), None)
                    leads[who] = got, busy
                got, lead = leads[who]
                if mine and not has(got[0]["clothes"] if got else wear.parts(lead["prompt"])[0] if lead else []):  # the first one with these clothes guides the others
                    got, lead = [], None
                j["wear"] = got[0]["clothes"] if got else wear.parts(lead["prompt"])[0] if lead else wear.parts(p)[0]
                if got and wear.alike(p, j["wear"]):
                    src = next((x for x in got if wear.may(x["rating"], rating) and wear.alike(p, x["clothes"])), None)
                    if src:
                        await asyncio.get_running_loop().run_in_executor(None, wear.picture, src["path"], wear.file(j, INPUT))
                elif lead and wear.alike(p, j["wear"]):
                    wait = lead
                elif not got and not lead:
                    leads[who] = [], j
            if wait:
                j.update(after=wait["id"], phase="draft" if review else "full", prompt_id=None, status="waiting", stage="Waiting", step=None, part=0, error=None, began=None, warn="")
            else:
                await self.send(j, "draft" if review else "full")
            self.jobs[j["id"]] = j
            made.append(j["id"])
        return made

    async def dress(self, r):
        """r: f, garment (a saved outfit) and words (what it looks like), count, seed. The same picture in another outfit."""
        f = str(r.get("f") or "")
        was = await asyncio.get_running_loop().run_in_executor(None, store.prompt_of, f)
        if not was.get("prompt"):
            raise store.Problem("The prompt of this picture is not known, so its outfit can't be changed.")
        words = ", ".join(wardrobe.tags(r.get("words")))
        if not words:
            raise store.Problem("Choose an outfit, or describe one.")
        rating = next((x["rating"] for x in store.library() if x["f"] == f), None)
        mild = rating == "sfw"  # the old picture may have had less on
        return await self.generate({"old": f, "mode": "dress", "rating": rating, "prompt": wardrobe.put_on(was["prompt"], words), "common": dress.common(store.man(was["prompt"])), "garment": r.get("garment") or "", "dressed": True, "stress": words, "negative_how": was.get("negative_how") or ("add" if mild else ""), "negative_own": was.get("negative_own") or (dress.MILD if mild else ""),
                                    "count": r.get("count"), "seed": r.get("seed"), "crop": True, "face": "off", "clothes": False})

    async def make_card(self, r):
        """r: f, name, line, profile, seed. One page about a character."""
        self.need_ready()
        off, model = asyncio.get_running_loop().run_in_executor, store.model()
        card.ready(model)
        x = await off(None, card.job, r)
        j = {"id": uuid.uuid4().hex[:12], "batch": uuid.uuid4().hex[:8], **x, "seed": int(r["seed"]) if str(r.get("seed") or "").strip().isdigit() else random.randrange(1, 2 ** 48), "model": model, "made": time.time()}
        os.makedirs(os.path.join(DRAFTS, j["id"]), exist_ok=True)
        await off(None, card.prepare, j, INPUT)
        await self.send(j, "full")
        self.jobs[j["id"]] = j
        return [j["id"]]

    async def make_clothes(self, r):
        """Draws clothes by themselves, for the Outfits screen."""
        self.need_ready()
        made, seed = [], random.randrange(1, 2 ** 48)
        for i, x in enumerate(await asyncio.get_running_loop().run_in_executor(None, wardrobe.jobs, r)):
            j = {"id": uuid.uuid4().hex[:12], **x, "seed": seed + i, "model": store.model(), "made": time.time()}
            os.makedirs(os.path.join(DRAFTS, j["id"]), exist_ok=True)
            await self.send(j, "draft")
            self.jobs[j["id"]] = j
            made.append(j["id"])
        return made

    async def redraw_part(self, r):
        """r: image, mask, prompt, fallback, amount, outline, count, seed, model. Makes trials for the Edit screen."""
        self.need_ready()
        model = r.get("model") or store.model()
        if model not in store.models():
            raise store.Problem(f"The model {model} was not found. Choose another one in Advanced.")
        text = str(r.get("prompt") or "").strip() or str(r.get("fallback") or "").strip() or "clean details"
        if store.man(r.get("fallback")) and not store.man(text):
            text = "adult man, " + text
        plain = not await asyncio.get_running_loop().run_in_executor(None, lambda: wear.scenic(edit.picture(r.get("image"))))
        full, neg = store.final_prompt(text, edit.COMMON if plain else wall.drop(edit.COMMON, wall.PLAIN), store.negative())
        seed = int(r["seed"]) if str(r.get("seed") or "").strip().isdigit() else random.randrange(1, 2 ** 48)
        made, loop = [], asyncio.get_running_loop()
        im, marked = await loop.run_in_executor(None, lambda: (edit.picture(r.get("image")), edit.picture(r.get("mask"))))
        for i in range(max(1, min(6, int(r.get("count") or 1)))):
            j = {"id": uuid.uuid4().hex[:12], "kind": "edit", "old": "", "sheet": "", "theme": "", "rating": "", "stem": "", "title": "Edit",
                 "prompt": text, "common": "", "negative": "", "full": full, "full_negative": neg, "seed": seed + i, "mode": "edit", "model": model,
                 "amount": min(1.0, max(.1, float(r.get("amount") or .35))), "outline": bool(r.get("outline")), "made": time.time()}
            j["box"] = await loop.run_in_executor(None, edit.prepare, store.DATA, j["id"], im, marked)
            await self.send(j, "edit")
            self.jobs[j["id"]] = j
            made.append(j["id"])
        return made

    async def look(self, f, r):
        """What happens in an animation, thought up from the picture itself (vision.py). r: wish (every line is a movement of its own), seconds, loop, mouth.
        It goes before what is waiting, but not before what is being drawn. Without the model the words of the picture's prompt have to do."""
        self.need_ready()
        off = asyncio.get_running_loop().run_in_executor
        if not await off(None, vision.model):
            return {"prompt": await off(None, animate.suggest, f, {**r, "text": r["wish"]} if r.get("wish") else {**r, "auto": "other" if r.get("other") else "own"}), "story": ""}
        lines = await off(None, animate.parts, r["wish"]) if r.get("wish") else [""]
        got = [await self.look_once(f, {**r, "wish": x, "loop": r.get("loop") or len(lines) > 1}) for x in lines]
        return {"prompt": "\n".join(x["prompt"] for x in got), "story": " ".join(x["story"] for x in got)}

    async def look_once(self, f, r):
        """First what the character does, unless the person said so, and then how that looks."""
        off, seen, action = asyncio.get_running_loop().run_in_executor, "", r.get("wish")
        if not action:
            seen, found = vision.actions(await self.ask_model(f, await off(None, vision.choose, f, r)))
            action = random.choice(found)
        text = vision.written(await self.ask_model(f, await off(None, vision.write, f, r, action, seen)), await off(None, vision.looks, f))
        return {"prompt": text, "story": action}

    async def ask_model(self, f, question):
        off, name, pid = asyncio.get_running_loop().run_in_executor, f"look_{uuid.uuid4().hex[:12]}.png", None
        try:
            code, a = await self.post("/prompt", {"prompt": await off(None, vision.graph, f, question, name, INPUT, random.randrange(1, 2 ** 48)), "client_id": self.client, "front": True})
            if code != 200:
                raise store.Problem("The engine could not look at this picture.")
            pid = a["prompt_id"]
            for _ in range(540):
                h = (await self.get("/history/" + pid)).get(pid)
                if h:
                    pid = None
                    if h["status"]["status_str"] != "success":
                        raise store.Problem("Looking at the picture did not work. If the graphics card is short of memory, close other programs and try again.")
                    return h["outputs"]["4"]["text"][0]
                await asyncio.sleep(1)
            raise store.Problem("The engine is busy. Try again when the other pictures are finished.")
        finally:
            if pid:
                await self.post("/queue", {"delete": [pid]})
            if os.path.isfile(os.path.join(INPUT, name)):
                os.remove(os.path.join(INPUT, name))

    async def think(self, jobs, r):
        """Thinks up what happens in these animations, one after the other, and hands each one over. When that does not work, the words made from its prompt are used."""
        for j in jobs:
            if j["status"] not in LIVE:
                continue
            try:
                got = (await self.look(j["old"], r))["prompt"]
                if j["status"] in LIVE:
                    j["prompt"] = got
            except (store.Problem, aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
                pass
            if j["status"] in LIVE:
                j.pop("sending", None)
                try:
                    await self.send(j, "anim")
                except (store.Problem, aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                    self.fail(j, str(e) or "The engine did not answer. Try again.")

    async def animate(self, r):
        """r: files, text or auto with wish, seconds (of every movement), rate, loop, mouth, quality, seed. One animation for each picture."""
        self.need_ready()
        gone = animate.missing()
        if gone:
            raise store.Problem("Animations need the AniSora files, and they are not all here. Open Advanced, press Set up models, and tick Animations.")
        files = list(dict.fromkeys(r.get("files") or []))
        if not 1 <= len(files) <= 20:
            raise store.Problem("Choose 1 to 20 pictures to animate.")
        seed, made, batch, stops = int(r["seed"]) if str(r.get("seed") or "").strip().isdigit() else random.randrange(1, 2 ** 48), [], uuid.uuid4().hex[:8], self.stops
        off, thinking = asyncio.get_running_loop().run_in_executor, []
        ready = await off(None, lambda: [animate.job(f, r) for f in files])
        for x in ready:
            if self.stops != stops:
                break
            j = {"id": uuid.uuid4().hex[:12], "batch": batch, **x, "seed": seed, "made": time.time()}
            os.makedirs(os.path.join(DRAFTS, j["id"]), exist_ok=True)
            await self.send(j, "anim")
            self.jobs[j["id"]] = j
            made.append(j["id"])
        return made

    @staticmethod
    def may_redo(j):
        """Are the drawings of every movement still here?"""
        return j.get("kind") == "anim" and j["status"] == "done" and bool(j.get("film")) and bool(j.get("seeds")) and all(os.path.isfile(os.path.join(DRAFTS, j["id"], x, "length.txt")) for x in j["film"])

    @staticmethod
    def may_follow(j):
        """Can a better version be made from this one?"""
        return Engine.may_redo(j) and bool(j.get("lay")) and j.get("quality") != "best" and all(os.path.isdir(os.path.join(DRAFTS, j["id"], x, "raw")) for x in j["film"])

    async def redo(self, j, r):
        """Makes one movement of an animation again, with another seed. r: part (from 1), text (other words, if wanted)"""
        self.need_ready()
        if not self.may_redo(j):
            raise store.Problem("The drawings of this animation are not here any more. Use Animate again.")
        lines, k = j["prompt"].split("\n"), int(r.get("part") or 1)
        if not 1 <= k <= len(lines):
            raise store.Problem("Choose one of the movements.")
        text = animate.parts(r.get("text") or lines[k - 1])
        if len(text) != 1:
            raise store.Problem("Write one movement, on one line.")
        j["redo"] = {"part": k, "line": text[0], "seed": random.randrange(1, 2 ** 48), "name": f"part_{k}_{uuid.uuid4().hex[:6]}"}
        try:
            await self.send(j, "anim")
        except BaseException:
            j.pop("redo", None)
            raise

    async def better(self, j, quality):
        """The same animation in a better quality. It follows the drawings of this one, so the movement stays. The first one stays too."""
        self.need_ready()
        if not self.may_follow(j) or quality not in ("high", "best") or quality == j.get("quality"):
            raise store.Problem("A better version can't be made from this one. Use Animate again.")
        animate.picture(j["old"])
        new = {**{k: j[k] for k in ("kind", "adds", "library", "old", "sheet", "theme", "rating", "title", "stem", "prompt", "common", "negative", "mode", "model", "seconds", "rate", "pace", "loop", "seed")},
               "id": uuid.uuid4().hex[:12], "batch": uuid.uuid4().hex[:8], "quality": quality, "follow": j["lay"], "made": time.time()}
        a, b = os.path.join(DRAFTS, j["id"]), os.path.join(DRAFTS, new["id"])

        def copy_():
            for k, x in enumerate(j["film"], 1):
                shutil.copytree(os.path.join(a, x, "raw"), os.path.join(b, f"follow_{k}"))
        await asyncio.get_running_loop().run_in_executor(None, copy_)
        await self.send(new, "anim")
        self.jobs[new["id"]] = new
        return new["id"]

    async def wallpaper(self, r, old=""):
        """r: files, width, height, scene, light, shot, count, seed, review. One wallpaper for each picture and number. together: everybody in one picture; into "scene": for Characters. old: the picture this is a new version of"""
        self.need_ready()
        model, off = store.model(), asyncio.get_running_loop().run_in_executor
        if model not in store.models():
            raise store.Problem(f"The model {model} was not found. Choose another one in Advanced.")
        ready, made, batch, stops = await off(None, wall.jobs, r), [], uuid.uuid4().hex[:8], self.stops
        seed = int(r["seed"]) if str(r.get("seed") or "").strip().isdigit() else random.randrange(1, 2 ** 48)
        review, follow = r.get("review", store.settings()["review"]), face.level()
        for i, x in enumerate(ready):
            if self.stops != stops:
                break
            j = {"id": uuid.uuid4().hex[:12], "batch": batch, **x, "seed": seed + i, "model": model, "made": time.time()}
            if follow != face.OFF and not j.get("whole"):
                j.update(face=follow, face_of=await off(None, face.source, j["title"], j["src"]), face_new=None)
            worn = wear.parts(j["prompt"])[0]
            if store.settings()["clothes"] and worn and not j.get("whole"):
                j["wear"] = worn
                await off(None, wear.picture, store.sticker_path(j["src"]), wear.file(j, INPUT))
            os.makedirs(os.path.join(DRAFTS, j["id"]), exist_ok=True)
            if j.get("group"):  # its own copies: the pictures in Characters may move or change meanwhile
                await off(None, blend.everybody, j, DRAFTS)
            if old:
                j.update(old=old, **({"auto": r["auto"]} if r.get("auto") in ("new", "replace") else {}))
            await self.send(j, "draft" if review else "full")
            self.jobs[j["id"]] = j
            made.append(j["id"])
        return made

    async def regroup(self, old, r):
        """Draws a group picture from Characters again, with the same people and place."""
        was = store.prompt_of(old)
        w, h = wall.scene_size(was.get("shape"))
        return await self.wallpaper({**{k: r.get(k) for k in ("seed", "count", "review", "auto") if r.get(k) is not None}, "files": [x["f"] for x in was["group"]], "together": True, "into": "scene", "width": w, "height": h,
                                     "shape": was.get("shape") or "", "scene": was.get("scene") or "", "light": was.get("light") or "", "shot": was.get("shot") or ""}, old)

    async def finish(self, j):
        """The draft is approved: enlarge it, do the details and cut it out."""
        self.need_ready()
        if j["status"] != "review":
            raise store.Problem("There is no draft to finish here.")
        await self.send(j, "finish")

    async def new_face(self, j):
        """Another face for a new character. All drafts of the character in this batch are drawn again with it."""
        self.need_ready()
        if not j.get("face_new"):
            raise store.Problem("This character follows a saved face.")
        draw = {**j["face_new"], "seed": random.randrange(1, 2 ** 48)}
        for x in [x for x in self.jobs.values() if x is j or x["batch"] == j["batch"] and x["title"] == j["title"] and x.get("face_new") and x["status"] == "review"]:
            x["face_new"] = draw
            self.drop_face(x)
            await self.again(x)

    @staticmethod
    def drop_face(j):
        if os.path.exists(face.file(j, INPUT)):
            os.remove(face.file(j, INPUT))

    async def again(self, j, prompt=None):
        """Not happy with the draft: draw it again with a new seed, and with another prompt when it was changed."""
        self.need_ready()
        if j["status"] not in ("review", "failed", "done"):
            raise store.Problem("This character is still being made.")
        if j.get("kind") == "anim":
            j["seed"] = random.randrange(1, 2 ** 48)
            j.pop("follow", None)  # another movement
            return await self.send(j, "anim")
        if prompt is not None and prompt.strip() != j["prompt"].strip():
            appearance = {key: j.get(key, "") for key in store.APPEARANCE_OPTIONS}
            if not j.get("whole") and j.get("kind") != "wear":
                now = pick.cut(prompt)["look"]
                if store.man(j["prompt"]) and not store.man(prompt):
                    prompt = "adult man, male focus, " + prompt
                if j.get("old") or j.get("kind") == "wall" or j["title"] in mix.data().people and not store.stranger(j["title"]):  # a saved character keeps their look
                    prompt = pick.hold(prompt, pick.look(j["prompt"]))
                else:
                    pick.check_look(", ".join(now))
                    if (whole := pick.toned(", ".join(now), j["prompt"])) != ", ".join(now):  # the skin tone was taken out: they keep the one they had
                        prompt = f"{prompt.rstrip(' ,')}, {pick.words(whole)[-1]}"
                        now = pick.words(whole)
                    if j.get("look"):
                        j["look"] = ", ".join([*(["adult man", "male focus"] if store.man(j["prompt"]) else ["adult woman"]), *now])
            full, neg = wardrobe.prompt(prompt) if j.get("kind") == "wear" else wall.words_around(prompt, bool(j.get("group"))) if j.get("whole") else wall.behind(prompt, j["common"], j["negative"], j.get("scene"), j.get("light") or "", j.get("shot") or "full", appearance)
            if j.get("duo"):
                full, j["duo"]["full"], neg = duo.words(prompt, j["theme"], j["rating"], j["duo"], j["scene"], j.get("light") or "", j.get("shot") or "full", j["negative"])
            j.update(prompt=prompt, full=full, full_negative=neg)
            if j.get("extras"):  # one that was taken out is gone
                j["extras"] = ", ".join(pick.there(j["extras"], prompt))
            if j.get("whole"):
                j["empty"] = prompt
                if j.get("scene"):
                    j.update(scene=prompt, light="")
            if j.get("face_new"):
                draw = face.first(prompt, j["face_new"]["seed"], appearance)
                if draw["look"] != j["face_new"]["look"]:  # other hair or eyes: the old face would work against it
                    j["face_new"] = draw
                    self.drop_face(j)
        j["seed"] = random.randrange(1, 2 ** 48)
        await self.send(j, "full" if j["phase"] == "full" or j.get("onward") else "draft")

    @staticmethod
    def may_restart(j):
        """Only what is being drawn now. Finishing a draft that was checked is stopped instead: then the draft is back."""
        return j["status"] == "working" and not j.get("sending") and j.get("kind") != "edit" and (j["phase"] != "finish" or bool(j.get("onward")))

    async def restart(self, j):
        """The preview does not look right: stop this drawing, and start it again at once with a new seed."""
        self.need_ready()
        if not self.may_restart(j):
            raise store.Problem("This one is not being drawn any more.")
        pid, j["sending"] = j["prompt_id"], True  # it stays alive meanwhile, so nobody takes its place
        try:
            q = await self.get("/queue")
            if any(x[1] == pid for x in q["queue_running"]):
                await self.post("/interrupt", {"prompt_id": pid})
            else:
                await self.post("/queue", {"delete": [pid]})
            j["seed"] = random.randrange(1, 2 ** 48)
            if j.get("redo"):
                j["redo"]["seed"] = j["seed"]
            new = j.get("face_new")
            if new and j.get("stage") == "Face first" and not any(x is not j and x["status"] in LIVE and x.get("face_new") == new for x in self.jobs.values()):
                j["face_new"] = {**new, "seed": random.randrange(1, 2 ** 48)}  # it was the face that was being drawn
            phase = "anim" if j.get("kind") == "anim" else "full" if j["phase"] == "full" or j.get("onward") else "draft"
            j.update(status="waiting", part=0, step=None)
            self.frames.pop(j["id"], None)
            await self.send_now(j, phase, False, True)
        except (store.Problem, aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            self.fail(j, str(e) or "The engine did not answer. Try again.")
            raise store.Problem(j["error"]) from None
        finally:
            j.pop("sending", None)

    async def cancel(self, j):
        if j["status"] in LIVE:
            q = await self.get("/queue") if j["prompt_id"] else {"queue_running": []}
            if any(x[1] == j["prompt_id"] for x in q["queue_running"]):
                await self.post("/interrupt", {"prompt_id": j["prompt_id"]})
            elif j["prompt_id"]:
                await self.post("/queue", {"delete": [j["prompt_id"]]})
            self.fail(j, "Stopped.")

    async def stop_all(self):
        """Stops everything that is being made or waiting. Drafts and finished pictures stay. Returns how many were stopped."""
        self.stops += 1  # a batch that is still being sent stops there
        live = self.live()
        if live:
            q = await self.get("/queue")
            now = {x[1] for x in q["queue_running"]}
            await self.post("/queue", {"delete": [j["prompt_id"] for j in live if j["prompt_id"] and j["prompt_id"] not in now]})
            for j in live:
                if j["prompt_id"] in now:
                    await self.post("/interrupt", {"prompt_id": j["prompt_id"]})
            for j in live:
                if j["status"] in LIVE:
                    self.fail(j, "Stopped.")
        return len(live)

    def moved(self, j, new):
        """A new character is in the library now: its animations belong to that picture."""
        for x in self.jobs.values():
            if x.get("kind") == "anim" and x.get("old") == "job:" + j["id"]:
                x["old"] = new
                if x["status"] == "done":
                    self.keep_note(x)

    def forget(self, j):
        """Drops a draft this app made. The library is not touched."""
        self.jobs.pop(j["id"], None)
        for x in (self.frames, self.bodies, self.parked):
            x.pop(j["id"], None)
        shutil.rmtree(os.path.join(DRAFTS, j["id"]), ignore_errors=True)
        for end in ("", "_face", "_face2", "_half1", "_half2", "_clothes", "_ref", "_pose", "_page", "_wear", "_large", "_head", "_crop", "_blend", "_area", "_anim", "_sharp", "_look", "_wide", "_strip", *(f"_{x}{n}" for x in ("keep", "hold", "free") for n in ("", "2", "3"))):
            p = os.path.join(INPUT, j["id"] + end + ".png")
            if os.path.exists(p):
                os.remove(p)
