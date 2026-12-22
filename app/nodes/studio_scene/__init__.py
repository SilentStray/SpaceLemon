"""A part of the app."""
import numpy as np
import torch
from scipy import ndimage as ndi


def _soft(a, s):
    return ndi.gaussian_filter(a, s, mode="nearest", truncate=3)


def surroundings(rgb, held, size):
    """The colour of the light at every place: the scene without the figures, very soft."""
    w = (~held).astype(np.float32) + 1e-4
    k = max(1, round(min(held.shape) / 128))  # small is enough
    small, sw = rgb[::k, ::k], w[::k, ::k]
    s = size / k
    low = np.stack([_soft(small[..., c] * sw, s) for c in range(3)], -1) / _soft(sw, s)[..., None]
    grow = [n / m for n, m in zip(rgb.shape[:2], low.shape[:2])]
    out = ndi.zoom(low, (*grow, 1), order=1)
    return out[:rgb.shape[0], :rgb.shape[1]]


def settle(rgb, who, light=1.0):
    """Figures that were laid on a scene take on its light, stand in their own shadow, and shade each other.
    rgb: height, width, 3 (0..1). who: the number of the figure at every place, 0 for the scene. The highest number stands in front."""
    h, w = who.shape
    held = who > 0
    if not held.any() or held.all():
        return rgb
    lin, luma = rgb.astype(np.float32) ** 2.2, np.array([.2126, .7152, .0722], np.float32)
    near = surroundings(lin, ndi.binary_dilation(held, iterations=max(2, h // 200)), h * .16)
    bright = near @ luma
    tint = near / np.maximum(bright, 1e-4)[..., None]
    tint = np.clip(tint, .55, 1.7) ** (.42 * light)
    tint /= np.maximum(tint @ luma, 1e-4)[..., None]
    shade, out = np.ones((h, w), np.float32), lin.copy()
    y = np.arange(h, dtype=np.float32)[:, None]
    for n in sorted(int(x) for x in np.unique(who) if x):
        m = who == n
        ys, xs = np.nonzero(m)
        top, foot = np.percentile(ys, 1), ys.max()
        tall = max(8.0, foot - top)
        mine = float((lin[m] @ luma).mean())
        gain = np.clip((bright / max(mine, .02)) ** (.5 * light), .42, 1.12)
        down = 1 - .22 * light * np.clip((y - top) / tall, 0, 1) ** 1.5  # less light near the ground
        out[m] = (lin * tint * gain[..., None] * down[..., None])[m]
        behind = who < n
        # where the feet are: a dark line of contact, and a wide soft shadow on the ground
        feet = (m & (y > foot - tall * .07)).astype(np.float32)
        contact = ndi.gaussian_filter(feet, (tall * .010, tall * .022))
        pool = ndi.shift(ndi.gaussian_filter(feet, (tall * .026, tall * .10)), (tall * .012, 0), order=1)
        for part, force in ((contact, 1.1), (pool, 2.1)):
            part = np.clip(part * force, 0, 1)
            shade = np.where(behind, shade * (1 - .55 * light * part), shade)
        # whoever is behind gets a little darker beside the one in front
        beside = ndi.gaussian_filter(m.astype(np.float32), tall * .025)
        shade = np.where(behind & held, shade * (1 - .5 * light * np.clip(beside, 0, 1)), shade)
    return np.clip(out * shade[..., None], 0, 1) ** (1 / 2.2)


class StudioSettle:
    """Figures that were laid on a scene take on its light and stand in their own shadow."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",), "who": ("IMAGE",), "light": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.5, "step": .05})}}

    RETURN_TYPES, FUNCTION, CATEGORY = ("IMAGE",), "run", "studio"

    def run(self, image, who, light):
        rgb = image[0, ..., :3].cpu().numpy()
        n = np.rint(who[0, ..., 0].cpu().numpy() * 255 / 20).astype(int)
        return (torch.from_numpy(settle(rgb, n, light).astype(np.float32))[None],)


NODE_CLASS_MAPPINGS = {"StudioSettle": StudioSettle}
