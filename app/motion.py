"""Animations that copy the movement of a video: somebody dances or waves in front of a camera, and the character does the same (Wan Animate 2).
The video is cut to the person in it, so it does not matter how far away they stand."""
import base64
import io
import os
import re

import av
import cv2
import numpy as np
from PIL import Image

import pose
import store
import wan

FILES = {"model": ("diffusion_models", "wan_animate_2_distill_int8_convrot.safetensors"), "sight": ("clip_vision", "clip_vision_h.safetensors"),
         "text": ("text_encoders", "umt5_xxl_fp8_e4m3fn_scaled.safetensors"), "vae": ("vae", "wan_2.1_vae.safetensors")}
KINDS = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".gif")
SIZES = ((480, 832), (528, 768), (640, 640), (768, 528), (832, 480))
STEPS = 10
SHARE = (.1, .06, .5, .06, .2)  # the rest is for the copies the window plays
COLOURS = {(0, 200, 70): "green", (30, 80, 255): "blue", (255, 0, 200): "magenta"}


def missing():
    return [n for d, n in FILES.values() if not os.path.isfile(os.path.join(store.ENGINE, "models", d, n))]


# ---------------------------------------------------------------- the collection: ready-made movements, and the clips somebody kept
MOVES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "moves")
MINE = os.path.join(store.DATA, "moves")
OWN = "Your own"
FITS = (("Lying", r"\b(lying|on back|on stomach|on side|sleeping|reclining)\b"), ("Crouching", r"\b(squatting|crouching|all fours)\b"), ("Kneeling", r"\b(kneeling|seiza|one knee)\b"), ("Sitting", r"\b(sitting|wariza|crossed legs|knees up|indian style)\b"))


def moves():
    rows = [{"id": "move:" + r["id"], "name": r["name"], "group": r["group"], "tags": r.get("tags") or "", "mine": False} for r in store.read_json(os.path.join(MOVES, "moves.json"), [])]
    mine = sorted((n for n in os.listdir(MINE) if n.lower().endswith(".mp4")), key=str.lower) if os.path.isdir(MINE) else []
    return rows + [{"id": "mine:" + n[:-4], "name": n[:-4], "group": OWN, "tags": "", "mine": True} for n in mine]


def fits(known):
    """The group of movements that suits how somebody is drawn: the legs keep much of the pose of the picture."""
    return next((g for g, words in FITS if re.search(words, known or "", re.I)), "Standing")


def where(video):
    """A path, or the name of a movement of the collection."""
    video = str(video or "")
    kind, _, name = video.partition(":")
    if kind in ("move", "mine"):
        if name != os.path.basename(name) or not any(r["id"] == video for r in moves()):
            raise store.Problem("This movement is no longer in the collection.")
        return os.path.join(MINE if kind == "mine" else MOVES, name + ".mp4")
    return os.path.abspath(video) if video else ""


def keep(video, start, seconds, name):
    """Puts the chosen part of a video in the collection, small and without sound."""
    name = " ".join(re.sub(r"[^\w .()-]+", " ", str(name or "")).split())[:40].strip(" .")
    if not name:
        raise store.Problem("Give the movement a name.")
    to = os.path.join(MINE, name + ".mp4")
    if os.path.exists(to):
        raise store.Problem("There is already a movement with this name. Choose another one.")
    pics = frames(where(video), start, 24, max(24, round(seconds * 24)))
    if len(pics) < 20:
        raise store.Problem("Less than a second of the video is left there. Choose an earlier start.")
    w, h = pics[0].size
    k = min(1, 720 / max(w, h))
    w, h = max(2, round(w * k / 2) * 2), max(2, round(h * k / 2) * 2)
    os.makedirs(MINE, exist_ok=True)
    try:
        with av.open(to + ".part", "w", format="mp4") as c:
            s = c.add_stream("libx264", rate=24, options={"crf": "22"})
            s.width, s.height, s.pix_fmt = w, h, "yuv420p"
            for im in pics:
                c.mux(s.encode(av.VideoFrame.from_image(im.convert("RGB").resize((w, h), Image.LANCZOS))))
            c.mux(s.encode())
        os.replace(to + ".part", to)
    finally:
        if os.path.exists(to + ".part"):
            os.remove(to + ".part")
    return "mine:" + name


def drop(video):
    if not str(video).startswith("mine:"):
        raise store.Problem("Only your own movements can be removed.")
    os.remove(where(video))


def _open(path):
    path = where(path)
    if not path.lower().endswith(KINDS) or not os.path.isfile(path):
        raise store.Problem("Choose a video first: MP4, MOV, WebM, MKV, AVI or GIF.")
    try:
        c = av.open(path)
        s = c.streams.video[0]
    except (av.FFmpegError, IndexError, OSError):
        raise store.Problem("This video could not be read. Try another one, or save it as MP4.") from None
    s.thread_type = "AUTO"
    return c, s


def _upright(f):
    im = f.to_image()
    turn = round(getattr(f, "rotation", 0) or 0) % 360  # phones save a video lying down, with a note how to hold it
    return im.rotate(turn, expand=True) if turn else im


def _long(c, s):
    n = float(s.duration * s.time_base) if s.duration else c.duration / av.time_base if c.duration else 0
    return max(0.0, n)


def frames(path, start, fps, count):
    """count pictures, fps in a second, from a moment on. Fewer when the video ends."""
    out = []
    c, s = _open(path)
    try:
        with c:
            zero = float((s.start_time or 0) * s.time_base)
            if start > 1:
                c.seek(int((start + zero) / s.time_base), stream=s)
            last = None
            for f in c.decode(s):
                t = float(f.time or 0) - zero
                if t < start - 1e-3:
                    last = f
                    continue
                while len(out) < count and start + len(out) / fps <= t + 1e-3:
                    near = last if last is not None and t - (start + len(out) / fps) > 1 / fps else f
                    im = _upright(near)
                    im.thumbnail((1280, 1280))
                    out.append(im)
                last = f
                if len(out) >= count:
                    break
    except av.FFmpegError:
        pass  # what could be read until here is used
    return out


def about(path, start, seconds):
    """For the window: how long it is, and four small pictures of the chosen part."""
    c, s = _open(path)
    with c:
        long = _long(c, s)
    pics = []
    for i in range(4):
        one = frames(path, start + seconds * i / 3 * .97, 8, 1)
        if one:
            one[0].thumbnail((240, 150))
            b = io.BytesIO()
            one[0].convert("RGB").save(b, "JPEG", quality=85)
            pics.append(base64.b64encode(b.getvalue()).decode())
    if not pics:
        raise store.Problem("The video has nothing at that moment. Choose an earlier start.")
    return {"seconds": round(long, 1), "pics": pics}


def _body(im):
    """Where somebody is in a picture, and how tall they are: (x0, y0, x1, y1, length of back and leg, middle), or None. In pixels."""
    page = Image.new("RGB", im.size, "white")
    page.paste(im, mask=im.getchannel("A") if im.mode == "RGBA" else None)
    got = pose._find(np.asarray(page))
    if not got:
        return None
    pts, sure = got[0][:17], got[1][:17] > .3
    (a, b), (c, d) = pts[sure].min(0), pts[sure].max(0)
    mid = lambda i, k: (pts[i] + pts[k]) / 2 if sure[i] and sure[k] else None
    top, hip, far = mid(5, 6), mid(11, 12), lambda p, q: float(np.hypot(*(p - q)))
    leg = max((far(pts[h], pts[k]) + far(pts[k], pts[f]) for h, k, f in ((11, 13, 15), (12, 14, 16)) if sure[h] and sure[k] and sure[f]), default=0)
    back = far(top, hip) if top is not None and hip is not None else 0
    return float(a), float(b), float(c), float(d), (back + leg) if back and leg else back * 2.6, float(hip[0] if hip is not None else (a + c) / 2)


def take(path, start, seconds, fps):
    """The chosen part, cut to the person. -> (pictures, {w, h, tall: back and leg, low: the feet, middle}) in the pixels of the animation"""
    n = max(5, round(seconds * fps / 4) * 4 + 1)
    pics = frames(path, start, fps, n)
    if len(pics) < fps * .8:
        raise store.Problem("Less than a second of the video is left there. Choose an earlier start.")
    pics = pics[:(len(pics) - 1) // 4 * 4 + 1]
    W, H = pics[0].size
    seen = [b for b in (_body(pics[i]) for i in np.linspace(0, len(pics) - 1, min(10, len(pics))).round().astype(int)) if b]
    if not seen:
        raise store.Problem("Nobody was found in this part of the video. It works best with one person who is in view from head to toe.")
    tall = max(max(b[4] for b in seen), max(b[3] - b[1] for b in seen) * .5, 1)
    x0, y0, x1, y1 = min(b[0] for b in seen) - tall * .28, min(b[1] for b in seen) - tall * .3, max(b[2] for b in seen) + tall * .28, max(b[3] for b in seen) + tall * .16
    x0, y0, x1, y1 = max(x0, -tall * .1), max(y0, -tall * .1), min(x1, W + tall * .1), min(y1, H + tall * .1)
    w, h = min(SIZES, key=lambda s: max((x1 - x0) / s[0], (y1 - y0) / s[1]) * (s[0] * s[1]) ** .5)
    k = min(w / (x1 - x0), h / (y1 - y0))
    cx, low = (x0 + x1) / 2, y1
    ox, oy = w / 2 - cx * k, h - low * k
    m = np.array([[k, 0, ox], [0, k, oy]])
    out = [Image.fromarray(cv2.warpAffine(np.asarray(p.convert("RGB").resize((W, H)) if p.size != (W, H) else p.convert("RGB")), m, (w, h), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)) for p in pics]
    first = seen[0]
    return out, {"w": w, "h": h, "tall": tall * k, "low": min(h * .985, (first[3] + tall * .09) * k + oy), "middle": first[5] * k + ox}


def save(pics, to):
    pics[0].save(to, "WEBP", save_all=True, append_images=pics[1:], duration=62, quality=90, method=1)


def words(known, clothes):
    """Who it is. known: the tags of the picture."""
    who = wan.write("She moves.", known=known, clothes=clothes, loop=False, seconds=1)
    return re.sub(r",? (is|comes) .*$", "", who.split(". ")[0]).rstrip(".,")  # without the pose: the video decides that


def page(im, at, back):
    """The character on a flat colour, as large as the person in the video and in the same place."""
    im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    im = im.crop(box) if box else im
    body, w, h = _body(im), at["w"], at["h"]
    k = at["tall"] / body[4] if body and body[4] > 0 else h * .8 / im.height
    k = min(max(k, h * .35 / im.height), h * .95 / im.height, w * .95 / im.width)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    middle = body[5] * k if body else im.width / 2
    x = min(max(round(at["middle"] - middle), round(w * .02)), w - im.width - round(w * .02))
    y = min(max(round(at["low"] - im.height), round(h * .02)), h - im.height)
    out = Image.new("RGBA", (w, h), back)
    out.alpha_composite(im, (x, y))
    return out.convert("RGB")


def _lean(px, back):
    """How much a colour leans towards the flat colour behind, grey left out."""
    d = np.array(back, np.float32) - np.mean(back)
    return px @ (d / np.linalg.norm(d))


def most(im, back):
    """The strongest lean that belongs to the character. Anything beyond it is the colour behind that shines through."""
    px = np.asarray(im.convert("RGBA")).reshape(-1, 4)
    px = px[px[:, 3] > 200][:, :3].astype(np.float32)
    return max(6.0, float(np.percentile(_lean(px, back), 99.7)) + 4) if len(px) else 6.0


def clean(path, back, limit):
    """Fast limbs are drawn blurred and mix with the colour behind: takes that colour out, and makes those parts as transparent as they are mixed."""
    pics, stay, full = [], [], float(_lean(np.array(back, np.float32), back))
    d = np.array(back, np.float32) - np.mean(back)
    d /= np.linalg.norm(d)
    with Image.open(path) as im:
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            px = np.asarray(im.convert("RGBA")).astype(np.float32)
            stay.append(im.info.get("duration") or 62)
            rgb, a = px[..., :3], px[..., 3]
            mix = np.clip((_lean(rgb, back) - limit) / max(1, full - limit), 0, .96)[..., None]
            own = np.clip((rgb - mix * np.array(back, np.float32)) / (1 - mix), 0, 255)
            over = np.maximum(_lean(own, back) - limit, 0)[..., None]
            pics.append(Image.fromarray(np.dstack([np.clip(own - over * d, 0, 255), a * (1 - mix[..., 0])]).round().astype(np.uint8), "RGBA"))
    pics[0].save(path + ".part", "WEBP", save_all=True, append_images=pics[1:], duration=stay, loop=0, quality=93, alpha_quality=97, method=1)
    os.replace(path + ".part", path)


def graph(j, name, upscaler, colour):
    """name: the picture of the character on its colour; the video lies beside it."""
    at, N = j["video"], lambda c, **i: {"class_type": c, "inputs": i}
    text = (f"Character Description: 2D anime character with clean line art and flat cel shading. {j['prompt']}. {j['adds']}\n"
            f"Background description: One single flat {colour} colour fills the whole picture evenly, like a sheet of coloured paper. The character floats in front of it.")
    bad = "photorealistic, 3d render, motion blur, blurry, subtitles, text, worst quality, extra fingers, deformed hands, deformed face, extra limbs, scenery, shadows on the ground, several people"
    g = {"1": N("UNETLoader", unet_name=FILES["model"][1], weight_dtype="default"), "2": N("WanAnimate2Cache", model=["1", 0], device="cpu", dtype="int8"), "5": N("ModelSamplingSD3", model=["2", 0], shift=5.0),
         "7": N("CLIPLoader", clip_name=FILES["text"][1], type="wan"), "8": N("VAELoader", vae_name=FILES["vae"][1]), "6": N("CLIPVisionLoader", clip_name=FILES["sight"][1]),
         "9": N("CLIPTextEncode", clip=["7", 0], text=text), "10": N("CLIPTextEncode", clip=["7", 0], text=bad), "18": N("CLIPTextEncode", clip=["7", 0], text="A video of one person who moves. The camera is fixed."),
         "11": N("LoadImage", image=name), "19": N("LoadImage", image=j["id"] + "_drive.webp"), "20": N("ImageFromBatch", image=["19", 0], batch_index=0, length=1),
         "21": N("CLIPVisionEncode", clip_vision=["6", 0], image=["11", 0], crop="none"), "22": N("CLIPVisionEncode", clip_vision=["6", 0], image=["20", 0], crop="none"),
         "12": N("WanAnimate2ToVideo", positive=["9", 0], negative=["10", 0], vae=["8", 0], width=at["w"], height=at["h"], length=at["n"], batch_size=1, reference_image=["11", 0], pose_video=["19", 0], clip_vision_output=["21", 0],
                 positive_pose=["18", 0], clip_vision_output_pose=["22", 0], video_frame_offset=0, pose_strength=1.0, pose_start_percent=0.0, pose_end_percent=1.0, reference_image_strength=1.0),
         "23": N("BasicScheduler", model=["2", 0], scheduler="simple", steps=STEPS, denoise=1.0), "24": N("KSamplerSelect", sampler_name="lcm"),
         "13": N("SamplerCustom", model=["5", 0], add_noise=True, noise_seed=j["seed"], cfg=1.0, positive=["12", 0], negative=["12", 1], sampler=["24", 0], sigmas=["23", 0], latent_image=["12", 2]),
         "14": N("TrimVideoLatent", samples=["13", 0], trim_amount=["12", 3]), "15": N("VAEDecode", samples=["14", 0], vae=["8", 0]), "16": N("UpscaleModelLoader", model_name=upscaler),
         "37": N("StudioAnimation", images=["15", 0], upscale_model=["16", 0], every=j["every"], fps=j["rate"], loop=False, folder=j["id"])}
    steps = {"Loading the video model": ("1", "2", "5", "6", "7", "8", "9", "10", "11", "16", "18", "19", "20", "21", "22", "23", "24"), "Reading the movement": ("12",), "Drawing the movement": ("13", "14"), "Making the pictures": ("15",), "Enlarging, cutting out and saving": ("37",)}
    return g, {k: [label, round(sum(SHARE[:i]), 3), SHARE[i]] for i, (label, ids) in enumerate(steps.items()) for k in ids}
