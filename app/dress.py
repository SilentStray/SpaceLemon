"""Another outfit on a picture that is there already: the clothes are drawn again, and the face, hair and pose stay.
The head of the old picture is laid over the new one at the end, so it stays exactly as it is."""
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import heads
import pose
import store
import wear

ROOM = 40  # white around the figure
MILD = "(nsfw, bare back, bare thighs, underwear, leotard, cleavage:1.2)"  # for PG
HOLD = .8  # how strictly the pose is kept
FILES = ("page", "wear", "pose", "large", "head")


def common(man):
    """What goes with the prompt: nothing about the theme, whose clothes would come back."""
    return ("(1boy, solo:1.5), adult male, adult man, (mature male:1.2)" if man else "(1girl, solo:1.5), adult female, adult woman, (mature female:1.2)") + f", (full body, wide shot:1.2), (white background, plain background, simple background:1.5), {store.MARK}, thick outlines, masterpiece, best quality, amazing quality"


def file(name, what, folder):
    return os.path.join(folder, f"{name}_{what}.png")


def _head(page, fig, bones):
    """What must stay: the head, and the hair that hangs over the clothes."""
    got, sure = heads.find(np.asarray(page))
    if not got or sure < .25:
        raise store.Problem("The face can't be seen well enough in this picture, so its outfit can't be changed. Choose another picture.")
    x, y, side = got
    H, W = fig.shape
    oval = Image.new("L", (W, H), 0)
    ImageDraw.Draw(oval).ellipse((x - side * .42, y - side * .5, x + side * .42, y + side * .36), fill=255)
    oval = (np.asarray(oval) > 0) & fig
    yy, xx = np.mgrid[:H, :W]
    lab = cv2.cvtColor(np.asarray(page), cv2.COLOR_RGB2LAB).astype(np.float32)
    top = lab[oval & (yy < y - side * .12)].reshape(-1, 3)  # mostly hair
    keep = oval.copy()
    if len(top) > 200:
        cv2.setRNGSeed(1)
        _, which, mid = cv2.kmeans(top, 4, None, (3, 20, 1.0), 3, cv2.KMEANS_PP_CENTERS)
        near = np.min([np.linalg.norm(lab - v, axis=-1) for v in mid], axis=0) < 16
        keep |= near & fig & (np.abs(xx - x) < side * 1.6) & (yy < y + side * 1.7)
    raised = any(bones[i] and bones[i][1] * H < y + side * .5 for i in (3, 4, 6, 7))
    if not raised:  # nothing but the head, a hat and hair is up here
        keep |= fig & (yy < y + side * .3) & (np.abs(xx - x) < side * 1.2)
    keep = cv2.morphologyEx(keep.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) | oval.astype(np.uint8)
    _, parts = cv2.connectedComponents(keep)
    keep = parts == np.bincount(parts[oval]).argmax()
    return cv2.morphologyEx(keep.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)) > 0


def prepare(rel, name, folder):
    """Saves what the engine needs, and returns the size of the page."""
    from engine import SIZES
    with Image.open(store.sticker_path(rel)) as im:
        im = im.convert("RGBA")
    if wear.scenic(im):
        raise store.Problem("The outfit can only be changed in a picture without a background.")
    box = im.getchannel("A").getbbox()
    if im.getchannel("A").getextrema()[0] == 255:  # on white
        box = im.convert("L").point(lambda v: 255 if v < 246 else 0).getbbox()
    if not box:
        raise store.Problem("There is nobody in this picture.")
    im = im.crop(box)
    W, H = min(SIZES.values(), key=lambda s: abs(np.log((s[0] - 2 * ROOM) / (s[1] - 2 * ROOM) * im.height / im.width)))
    k = min((W - 2 * ROOM) / im.width, (H - 2 * ROOM) / im.height)

    def lay(times):
        fig = im.resize((max(1, round(im.width * k * times)), max(1, round(im.height * k * times))), Image.LANCZOS)
        page, at = Image.new("RGBA", (W * times, H * times), "white"), ((W * times - fig.width) // 2, (H * times - fig.height) // 2)
        page.alpha_composite(fig, at)
        return page.convert("RGB"), fig, at
    page, fig_, at = lay(1)
    fig = np.zeros((H, W), bool)
    a = np.asarray(fig_.getchannel("A")) > 128 if im.getchannel("A").getextrema()[0] < 255 else np.asarray(fig_.convert("L")) < 246
    fig[at[1]:at[1] + fig_.height, at[0]:at[0] + fig_.width] = a
    got = pose.read(page)
    p, (ox, oy, sw, sh) = got["pose"], got["place"]  # the reader puts the figure in the middle; here it has to lie on the picture
    bones = [None if not q else [(q[0] - ox) / sw, (q[1] - oy) / sh] for q in p["points"]]
    keep = _head(page, fig, bones)
    area = cv2.dilate(fig.astype(np.uint8) * 255, np.ones((49, 49), np.uint8))
    area[keep] = 0
    os.makedirs(folder, exist_ok=True)
    page.save(file(name, "page", folder))
    Image.fromarray(area).filter(ImageFilter.GaussianBlur(4)).convert("RGB").save(file(name, "wear", folder))
    pose.draw({**p, "w": W, "h": H, "points": bones}, W, H).save(file(name, "pose", folder))
    lay(2)[0].save(file(name, "large", folder))
    Image.fromarray(keep.astype(np.uint8) * 255).resize((W * 2, H * 2), Image.BILINEAR).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(3)).convert("RGB").save(file(name, "head", folder))
    return [W, H]


def ready():
    if not os.path.isfile(os.path.join(store.ENGINE, "models", "controlnet", pose.MODEL)):
        raise store.Problem("Changing an outfit needs the model for poses. Open Advanced, press Set up models, and tick Poses.")


def draw(g, j):
    """The first drawing: only the clothes are new. The picture comes out of node 14."""
    n, how = j["id"], {k: v for k, v in g["13"]["inputs"].items() if k in ("steps", "cfg", "sampler_name", "scheduler")}
    load = lambda what: {"class_type": "LoadImage", "inputs": {"image": f"{n}_{what}.png"}}
    g.update({
        "80": load("page"), "81": {"class_type": "LoadImageMask", "inputs": {"image": f"{n}_wear.png", "channel": "red"}},
        "82": {"class_type": "VAEEncode", "inputs": {"pixels": ["80", 0], "vae": ["3", 2]}},
        "83": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["82", 0], "mask": ["81", 0]}},
        "100": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": pose.MODEL}}, "101": load("pose"),
        "102": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["10", 0], "negative": ["11", 0], "control_net": ["100", 0], "image": ["101", 0],
                                                                    "strength": HOLD, "start_percent": 0.0, "end_percent": .85, "vae": ["3", 2]}},
        "13": {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["102", 0], "negative": ["102", 1], "latent_image": ["83", 0], **how, "seed": j["seed"], "denoise": 1.0}},
        "84": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 2]}},
        "14": {"class_type": "ImageCompositeMasked", "inputs": {"destination": ["80", 0], "source": ["84", 0], "x": 0, "y": 0, "resize_source": False, "mask": ["81", 0]}}})


def soft(g):
    """The drawing may change less and less towards the head. Goes on last, after the reference pictures."""
    g["85"] = {"class_type": "DifferentialDiffusion", "inputs": {"model": g["13"]["inputs"]["model"], "strength": 1.0}}
    g["13"]["inputs"]["model"] = ["85", 0]


def head_back(g, j):
    """The old head on the finished picture, before it is cut out."""
    n = j["id"]
    g["86"] = {"class_type": "LoadImage", "inputs": {"image": f"{n}_large.png"}}
    g["87"] = {"class_type": "LoadImageMask", "inputs": {"image": f"{n}_head.png", "channel": "red"}}
    g["88"] = {"class_type": "ImageCompositeMasked", "inputs": {"destination": g["15"]["inputs"]["image"], "source": ["86", 0], "x": 0, "y": 0, "resize_source": False, "mask": ["87", 0]}}
    g["15"]["inputs"]["image"] = ["88", 0]
