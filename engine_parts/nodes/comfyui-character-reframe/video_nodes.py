"""Looping-video helpers: video work size + frame-by-frame upscale to the exact target, streamed into ffmpeg."""
import math
import os
import shutil
import subprocess
import tempfile

import numpy as np
import torch
import torch.nn.functional as F

import comfy.model_management
import comfy.utils

from .nodes import _resize, _gaussian_blur


class CharacterReframeVideoSize:
    """Downscale the finished still to a video-model working size with the same aspect (multiples of 16)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "megapixels": ("FLOAT", {"default": 0.92, "min": 0.2, "max": 2.0, "step": 0.01,
                                     "tooltip": "0.92 = 1280x720 for 16:9. Lower to 0.4-0.6 if Wan is slow or runs out of memory"}),
            "multiple": ("INT", {"default": 16, "min": 8, "max": 64, "step": 8}),
        }, "optional": {
            "use_end_frame": ("BOOLEAN", {"default": True,
                                          "tooltip": "On: the still is also the LAST frame (motion returns to start). "
                                                     "Off: free image-to-video; let the loop node close the loop"}),
            "min_short_side": ("INT", {"default": 480, "min": 0, "max": 1088, "step": 16,
                                       "tooltip": "Never let the short side drop below this (wide frames like 32:9 "
                                                  "would otherwise be tiny). Wan is trained at 480p and 720p"}),
        }}

    RETURN_TYPES = ("IMAGE", "INT", "INT", "IMAGE")
    RETURN_NAMES = ("frame", "width", "height", "end_frame")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, image, megapixels, multiple, use_end_frame=True, min_short_side=0):
        _, h, w, _ = image.shape
        s = math.sqrt(megapixels * 1e6 / (w * h))
        if min_short_side > 0 and min(w, h) * s < min_short_side:
            s = min_short_side / min(w, h)
        W = max(multiple, int(round(w * s / multiple)) * multiple)
        H = max(multiple, int(round(h * s / multiple)) * multiple)
        frame = _resize(image[:1, ..., :3], W, H)
        return (frame, W, H, frame if use_end_frame else None)


def _match_stats(frames, ref, strength):
    """Per-frame, per-channel mean/std transfer to ref ([1,H,W,C]) - removes brightness/colour drift."""
    if strength <= 0:
        return frames
    ref = ref.to(frames.device, frames.dtype)
    mu_r = ref.mean(dim=(1, 2), keepdim=True)
    sd_r = ref.std(dim=(1, 2), keepdim=True).clamp_min(1e-4)
    mu = frames.mean(dim=(1, 2), keepdim=True)
    sd = frames.std(dim=(1, 2), keepdim=True).clamp_min(1e-4)
    matched = (frames - mu) / sd * sd_r + mu_r
    return (frames + (matched - frames) * strength).clamp(0, 1)


class CharacterReframeMakeLoop:
    """Turns a generated clip into a seamless loop. Output ends with a copy of its first frame so frame
    interpolation also bridges the wrap-around; the save node's drop_last_frame then removes that copy.

    colour_lock    : matches every frame's colour stats to the reference (the still) - kills the drift that
                     makes the seam 'snap'.
    crossfade      : the clip's tail is blended into its head over N frames (no hard cut, no colour step).
    ping-pong      : plays forward then backward - always seamless, motion reverses at each end.
    as generated   : no change (first/last-frame clips already return to the start).
    """

    MODES = ["crossfade (smooth)", "ping-pong (forward + reverse)", "as generated"]
    RATES = ["8 fps (every 2nd frame - anime on twos)", "16 fps (all frames)"]

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "frames": ("IMAGE",),
                "mode": (cls.MODES, {"default": cls.MODES[0]}),
                "crossfade_frames": ("INT", {"default": 0, "min": 0, "max": 120,
                                             "tooltip": "0 = auto: finds the frame closest to the first one, cuts there, "
                                                        "and fades over just enough frames to hide what is left of the jump. "
                                                        "Counted at the output frame rate."}),
                "colour_lock": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.05}),
                "trim_start": ("INT", {"default": 0, "min": 0, "max": 60,
                                       "tooltip": "Drop frames from the start first (e.g. a VAE colour flash on frame 0)"}),
                "output_fps": (cls.RATES, {"default": cls.RATES[1],
                                           "tooltip": "Wan generates 16 fps. 8 keeps every 2nd frame: same duration, "
                                                      "hand-drawn 'on twos' timing, half the frames to upscale."}),
            },
            "optional": {"reference": ("IMAGE",),
                         "source_fps": ("FLOAT", {"default": 16.0, "min": 1.0, "max": 120.0}),
                         "min_loop_seconds": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 60.0, "step": 0.5,
                                                        "tooltip": "Auto cut never makes the loop shorter than this "
                                                                   "(0 = anywhere in the last 40%). Generate a few "
                                                                   "frames more than this needs, for the crossfade."})},
        }

    RETURN_TYPES = ("IMAGE", "FLOAT", "STRING")
    RETURN_NAMES = ("frames", "fps", "info")
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    @staticmethod
    def _diff(a, b):
        return (a - b).abs().mean().item()

    @staticmethod
    def _step(f):
        """Typical frame-to-frame change of the clip (median, so motion spikes don't skew it)."""
        steps = (f[1:] - f[:-1]).abs().mean(dim=(1, 2, 3))
        return max(steps.median().item(), 1e-4)

    def _auto_cut(self, f, min_frames=0):
        """Best loop end: the frame in the last 40% that looks most like frame 0, and the crossfade
        length that spreads the remaining jump into steps no bigger than the clip's normal motion.
        min_frames: the finished loop (end - crossfade) must be at least this long when possible."""
        n = f.shape[0]
        step = self._step(f)
        lo = max(2, int(n * 0.6))
        cands = []
        for e in range(lo, n + 1):
            jump = self._diff(f[e], f[0]) if e < n else self._diff(f[-1], f[0])  # e = n: keep every frame
            ratio = jump / step
            k = 0 if ratio <= 1.5 else min(int(math.ceil(ratio)) + 1, e // 3)
            cands.append((jump, e, k, ratio))
        ok = [c for c in cands if c[1] - c[2] >= min_frames] if min_frames else cands
        if not ok:                                    # clip too short for the minimum: keep as much as possible
            ok = [max(cands, key=lambda c: c[1] - c[2])]
        jump, end, k, ratio = min(ok)
        return end, k, ratio

    def run(self, frames, mode, crossfade_frames, colour_lock, trim_start, output_fps=RATES[1],
            reference=None, source_fps=16.0, min_loop_seconds=0.0):
        f = frames[..., :3]
        if trim_start and f.shape[0] - trim_start >= 3:
            f = f[trim_start:]
        ref = reference[:1, ..., :3] if reference is not None else f[:1]
        if ref.shape[1:3] != f.shape[1:3]:
            ref = _resize(ref, f.shape[2], f.shape[1])
        f = _match_stats(f, ref, colour_lock)
        closed = f.shape[0] > 2 and torch.allclose(f[0], f[-1], atol=2e-2)   # first/last-frame clip
        if closed:
            f = f[:-1]
        step = 2 if output_fps.startswith("8") else 1
        if step > 1 and f.shape[0] >= 6:
            f = f[::step]
        fps = source_fps / step
        n = f.shape[0]
        info = f"{n} frames @ {fps:g} fps"
        if mode.startswith("crossfade") and n >= 4:
            if crossfade_frames > 0:
                end, k = n, max(1, min(crossfade_frames, n // 2))
                info += f", crossfade {k} (manual)"
            elif closed:
                # clip already returns to the start: blend only if the wrap is bigger than a normal step
                end = n
                ratio = self._diff(f[-1], f[0]) / self._step(f)
                k = 0 if ratio <= 1.5 else min(int(math.ceil(ratio)) + 1, n // 3)
                info += f", ends on the start frame (seam {ratio:.1f}x a normal step), crossfade {k} (auto)"
            else:
                end, k, ratio = self._auto_cut(f, int(math.ceil(min_loop_seconds * fps - 1e-6)))
                info += f", loop cut at frame {end}/{n} (seam {ratio:.1f}x a normal step), crossfade {k} (auto)"
            f = f[:end]
            if k > 0:
                loop_len = f.shape[0] - k
                w = ((torch.arange(k, dtype=f.dtype, device=f.device) + 1) / (k + 1)).view(k, 1, 1, 1)
                w = w * w * (3 - 2 * w)                          # smoothstep ease in/out
                head = f[loop_len:] * (1 - w) + f[:k] * w        # tail fades into head
                f = torch.cat([head, f[k:loop_len]], dim=0)
            info += f" -> {f.shape[0]} frame loop = {f.shape[0] / fps:.2f} s"
        elif mode.startswith("ping-pong") and n >= 3:
            f = torch.cat([f, f[1:-1].flip(0)], dim=0)
            info += f", ping-pong -> {f.shape[0]} frames = {f.shape[0] / fps:.2f} s"
        print(f"[CharacterReframe] loop: {info}")
        # output ends with a copy of frame 0; the save node's drop_last_frame removes it
        return (torch.cat([f, f[:1]], dim=0), fps, info)


def _is_oom(e):
    oom_t = getattr(comfy.model_management, "OOM_EXCEPTION", torch.cuda.OutOfMemoryError)
    return isinstance(e, oom_t) or "out of memory" in str(e).lower()


def _prepare_upscaler(model):
    mm = comfy.model_management
    if hasattr(model, "patcher"):
        mm.load_models_gpu([model.patcher], force_full_load=True)
        return model.patcher.load_device
    device = mm.get_torch_device()
    model.to(device)
    return device


def _model_upscale(model, img, device, half=True):
    """[1,H,W,C] -> model-upscaled [1,h,w,3] on device (tiled; tiles shrink on OOM).

    half: run under fp16 autocast when the model supports it - ~1.7x faster on RTX cards, max pixel
    difference ~0.004 vs fp32 (measured on 4x-UltraSharp / 4x-AnimeSharp).
    """
    x = img[..., :3].movedim(-1, -3).to(device)
    use_half = half and getattr(model, "supports_half", False) and getattr(device, "type", str(device)) == "cuda"
    tile = 512
    while True:
        try:
            if use_half:
                with torch.autocast("cuda", dtype=torch.float16), torch.no_grad():
                    s = comfy.utils.tiled_scale(x, lambda a: model(a), tile_x=tile, tile_y=tile, overlap=32,
                                                upscale_amount=model.scale, output_device=device)
                s = s.float()
            else:
                s = comfy.utils.tiled_scale(x, lambda a: model(a.float()), tile_x=tile, tile_y=tile, overlap=32,
                                            upscale_amount=model.scale, output_device=device)
            return s.movedim(-3, -1).clamp(0, 1)
        except Exception as e:
            if not _is_oom(e) or tile <= 128:
                raise
            tile //= 2
            comfy.model_management.soft_empty_cache()


def _still_blend(frame, still, still_small, strength, thresh=None, exclude=None):
    """Where the frame barely differs from the still, show the full-resolution still (cinemagraph style).

    The threshold adapts to the clip: Wan frames are softer than the still everywhere, so 'not moving'
    means 'no more different than the typical (median) pixel', not 'identical'.
    """
    _, h, w, _ = frame.shape
    sh, sw = still_small.shape[1:3]
    d = (_gaussian_blur(_resize(frame, sw, sh).movedim(-1, 1).flatten(0, 1), 1.0).view(1, 3, sh, sw).movedim(1, -1)
         - still_small).abs().mean(-1)
    d = _gaussian_blur(d, 2.0)
    if thresh is None:
        thresh = max(0.02, 2.0 * float(d.median()))
    m = 1.0 - ((d - thresh) / thresh).clamp(0, 1)
    m = F.interpolate(m.unsqueeze(1), size=(h, w), mode="bilinear", align_corners=False).squeeze(1).unsqueeze(-1)
    m = m * strength
    if exclude is not None:        # faces: a half-blend of a blink with the still's open eye = ghost eye
        m = m * (1 - exclude)
    return frame * (1 - m) + still * m


def _face_regions(face_mask, TW, TH, device, pad=0.45):
    """Face mask (from the still) -> list of (x0, y0, x1, y1, soft_mask[1,h,w,1]) at target size."""
    import cv2
    m = face_mask[:1].float()
    if m.dim() == 4:
        m = m[..., 0]
    m = F.interpolate(m.unsqueeze(1), size=(TH, TW), mode="bilinear", align_corners=False)[0, 0]
    b = (m > 0.5).cpu().numpy().astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(b)
    boxes = []
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < 100:
            continue
        p = int(max(w, h) * pad)
        boxes.append([max(0, x - p), max(0, y - p), min(TW, x + w + p), min(TH, y + h + p), max(w, h)])
    merged = True                                         # overlapping crops -> one crop
    while merged:
        merged = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, c = boxes[i], boxes[j]
                if a[0] < c[2] and c[0] < a[2] and a[1] < c[3] and c[1] < a[3]:
                    boxes[i] = [min(a[0], c[0]), min(a[1], c[1]), max(a[2], c[2]), max(a[3], c[3]), max(a[4], c[4])]
                    del boxes[j]; merged = True; break
            if merged:
                break
    out = []
    for x0, y0, x1, y1, size in boxes:
        k = max(3, int(size * 0.18)) | 1
        grown = cv2.dilate(b[y0:y1, x0:x1], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        soft = cv2.GaussianBlur(grown.astype(np.float32), (0, 0), max(1.0, size * 0.08))
        out.append((x0, y0, x1, y1, torch.from_numpy(soft).to(device).view(1, y1 - y0, x1 - x0, 1)))
    return out


def _blur_img(x, sigma):
    """[1,H,W,C] gaussian blur."""
    c = x.shape[-1]
    return _gaussian_blur(x.movedim(-1, 1).flatten(0, 1), sigma).view(1, c, *x.shape[1:3]).movedim(1, -1)


def _flow_to(frame_crop, still_crop, max_side=384):
    """Dense flow d with frame(x) ~ still(x + d), in crop pixels. [h,w,2] torch (x, y)."""
    import cv2
    h, w = frame_crop.shape[1:3]
    s = min(1.0, max_side / max(h, w))
    sw, sh = max(8, int(w * s)), max(8, int(h * s))
    def gray(t):
        g = _resize(t, sw, sh)[0].mul(255).clamp(0, 255).byte().cpu().numpy()
        return cv2.cvtColor(np.ascontiguousarray(g), cv2.COLOR_RGB2GRAY)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    fl = dis.calc(gray(frame_crop), gray(still_crop), None)
    fl = torch.from_numpy(fl).to(frame_crop.device).permute(2, 0, 1).unsqueeze(0)
    fl = F.interpolate(fl, size=(h, w), mode="bilinear", align_corners=False)[0].permute(1, 2, 0)
    return fl * torch.tensor([w / sw, h / sh], device=fl.device)


def _warp(img, flow):
    """Sample img [1,h,w,C] at x + flow."""
    h, w = img.shape[1:3]
    ys, xs = torch.meshgrid(torch.arange(h, device=img.device, dtype=flow.dtype),
                            torch.arange(w, device=img.device, dtype=flow.dtype), indexing="ij")
    gx = (xs + flow[..., 0]) / max(1, w - 1) * 2 - 1
    gy = (ys + flow[..., 1]) / max(1, h - 1) * 2 - 1
    grid = torch.stack([gx, gy], -1).unsqueeze(0).to(img.dtype)
    return F.grid_sample(img.movedim(-1, 1), grid, mode="bicubic", padding_mode="border",
                         align_corners=True).movedim(1, -1)


FACE_MODES = ["sharpen + keep Wan expressions (blinks, mouth)",
              "pin to still (identical face, follows head motion, no blinks)", "off"]


def _smooth_flow(flow, sigma):
    return torch.stack([_gaussian_blur(flow[..., c].unsqueeze(0), sigma)[0] for c in range(2)], -1)


def _match_conf(Fc, Wp, lowF, lowW, sigma, t=0.03):
    """1 where the warped still matches the frame, 0 where Wan really changed something (blink, open
    mouth, a new highlight). Mid-band + low-band error, eroded so a half-matching area drops out completely
    instead of ghosting the still on top of the change. -> [1,h,w,1]"""
    midF, midW = _blur_img(Fc, sigma * 0.6), _blur_img(Wp, sigma * 0.6)
    err = torch.maximum((lowF - lowW).abs().mean(-1), 0.6 * (midF - midW).abs().mean(-1))
    err = _gaussian_blur(err, sigma)
    conf = (1 - (err - t) / t).clamp(0, 1)
    k = 2 * int(sigma * 4) + 1
    conf = -F.max_pool2d(-conf.unsqueeze(1), k, stride=1, padding=k // 2).squeeze(1)
    return _gaussian_blur(conf, sigma * 2).unsqueeze(-1)


def _flow_detail(frame, still, sigma, strength, exclude=None, max_side=1280, sharpen=0.5):
    """Whole-frame detail from the sharp still WITHOUT freezing motion.

    The still is tracked onto the frame with optical flow. Static areas (flow < ~1 px) show the tracked
    still (no Wan 'boil'); moving areas keep Wan's motion (its low frequencies) with the still's fine
    detail carried along by the flow; where Wan changed something the still doesn't have, the frame is
    kept (sharpened). The old blend pasted the still wherever motion was small - which froze water
    ripples, hair sway and breathing."""
    flow = _smooth_flow(_flow_to(frame, still, max_side=max_side), 1.5)
    # sub-pixel flow in static areas is noise: resampling the still by it every frame = shimmer -> snap to 0
    g = ((flow.norm(dim=-1, keepdim=True) - 0.3) / 0.6).clamp(0, 1)
    flow = flow * (g * g * (3 - 2 * g))
    Wp = _warp(still, flow)
    lowF, lowW = _blur_img(frame, sigma), _blur_img(Wp, sigma)
    # compare at a band Wan's frames can actually hold (finer = false 'changes' on every outline -> soft patches)
    s2 = sigma * 1.5
    conf = _match_conf(frame, Wp, _blur_img(frame, s2), _blur_img(Wp, s2), s2)
    mv =((flow.norm(dim=-1) - 1.0) / 1.5).clamp(0, 1)
    mv = _gaussian_blur((mv * mv * (3 - 2 * mv)).unsqueeze(0), sigma * 2).unsqueeze(-1)
    matched = Wp * (1 - mv) + (lowF + (Wp - lowW)) * mv
    sharp = (frame + sharpen * (frame - _blur_img(frame, sigma * 0.5))).clamp(0, 1)
    out = (sharp * (1 - conf) + matched * conf).clamp(0, 1)
    m = strength if exclude is None else strength * (1 - exclude)
    return frame * (1 - m) + out * m


def _face_lock(frame, still_t, regions, lock, sigma, sharpen=0.6, pin=False):
    """Keep faces sharp and consistent.

    pin: the still's face, moved with the head (heavily smoothed optical flow = near-rigid motion), replaces
         the frame's face. Identical in every frame; Wan's blinks / mouth movement are not kept.
    else: the still's face is warped onto each frame's face (optical flow), its fine detail replaces Wan's
         soft detail and `lock` of its shape/colour is kept. Where Wan really changed the face (blink,
         open mouth) the warp can't match, so the frame is kept there (sharpened)."""
    frame = frame.clone()
    for x0, y0, x1, y1, msk in regions:
        Fc = frame[:, y0:y1, x0:x1]
        Sc = still_t[:, y0:y1, x0:x1]
        flow = _flow_to(Fc, Sc)
        if pin:
            Wp = _warp(Sc, _smooth_flow(flow, max(y1 - y0, x1 - x0) / 8))
            frame[:, y0:y1, x0:x1] = Fc * (1 - msk) + Wp * msk
            continue
        Wp = _warp(Sc, flow)
        lowF, lowW = _blur_img(Fc, sigma), _blur_img(Wp, sigma)
        conf = _match_conf(Fc, Wp, lowF, lowW, sigma)
        locked = lowF * (1 - lock) + lowW * lock + (Wp - lowW)
        sharp = (Fc + sharpen * (Fc - _blur_img(Fc, sigma * 0.5))).clamp(0, 1)
        fixed = sharp * (1 - conf) + locked * conf
        frame[:, y0:y1, x0:x1] = Fc * (1 - msk) + fixed * msk
    return frame


def _loop_smooth(x, sigma):
    """Gaussian smoothing along dim 0 (time), wrapping around: the clip is a loop, so the last frame's
    neighbours are the first frames and the seam stays seamless."""
    n = x.shape[0]
    if sigma <= 0 or n < 3:
        return x
    r = max(1, min(n // 2, int(math.ceil(3 * sigma))))
    k = torch.exp(-0.5 * (torch.arange(-r, r + 1, dtype=torch.float32) / sigma) ** 2)
    k = (k / k.sum()).tolist()
    out = torch.zeros_like(x, dtype=torch.float32)
    for j, kv in zip(range(-r, r + 1), k):
        out += kv * torch.roll(x, j, 0).float()
    return out.to(x.dtype)


def _crop_resample(img, box, cw, ch):
    """img [1,H,W,C] (any resolution of the same picture) -> the target-space box (x0,y0,x1,y1 in target px,
    target size TW,TH implied by box_norm) resampled to cw x ch. box = (x0, y0, x1, y1, TW, TH)."""
    x0, y0, x1, y1, TW, TH = box
    dev = img.device
    u = (torch.arange(cw, device=dev, dtype=torch.float32) + 0.5) * ((x1 - x0) / cw) + x0
    v = (torch.arange(ch, device=dev, dtype=torch.float32) + 0.5) * ((y1 - y0) / ch) + y0
    gy, gx = torch.meshgrid(v / TH * 2 - 1, u / TW * 2 - 1, indexing="ij")
    grid = torch.stack([gx, gy], -1).unsqueeze(0).to(img.dtype)
    return F.grid_sample(img.movedim(-1, 1), grid, mode="bilinear", padding_mode="border",
                         align_corners=False).movedim(1, -1)


def _texture_weight(img):
    """[1,h,w,3] -> [h,w] 0 flat .. 1 textured (structure tensor min eigenvalue)."""
    g = (img[0] * torch.tensor([0.299, 0.587, 0.114], device=img.device)).sum(-1)
    g = _gaussian_blur(g.unsqueeze(0), 1.0)[0]
    gx = F.pad(g[:, 2:] - g[:, :-2], (1, 1)) * 0.5
    gy = F.pad(g[2:] - g[:-2], (0, 0, 1, 1)) * 0.5
    st = [_gaussian_blur(v.unsqueeze(0), 2.0)[0] for v in (gx * gx, gy * gy, gx * gy)]
    tr, det = st[0] + st[1], st[0] * st[1] - st[2] * st[2]
    lmin = (tr / 2 - torch.sqrt((tr * tr / 4 - det).clamp(min=0))).clamp(min=0)
    k = float(lmin.flatten().kthvalue(max(1, int(lmin.numel() * 0.6))).values) + 1e-8
    return lmin / (lmin + k)


def _fit_similarity(fl, wgt, iters=5, delta=1.0):
    """Robust weighted fit of fl ([h,w,2], frame(x) ~ still(x + fl)) to one rigid move:
    still point = c + [[1+a, -b], [b, 1+a]] (x - c) + t, c = crop centre. -> tensor [a, b, tx, ty]."""
    h, w = wgt.shape
    dev = wgt.device
    ys, xs = torch.meshgrid(torch.arange(h, device=dev, dtype=torch.float32) - (h - 1) / 2,
                            torch.arange(w, device=dev, dtype=torch.float32) - (w - 1) / 2, indexing="ij")
    X, Y, W = xs.flatten(), ys.flatten(), wgt.flatten().float()
    dx, dy = fl[..., 0].flatten().float(), fl[..., 1].flatten().float()
    one, zero = torch.ones_like(X), torch.zeros_like(X)
    A = torch.cat([torch.stack([X, -Y, one, zero], 1), torch.stack([Y, X, zero, one], 1)])   # params (a, b, tx, ty)
    rhs = torch.cat([dx, dy])                                    # displacement = a*X - b*Y + tx, ...
    rob = torch.ones_like(X)
    p = torch.zeros(4, device=dev)
    for _ in range(iters):
        ww = torch.cat([W * rob, W * rob]).unsqueeze(1)
        M = A.t() @ (A * ww) + torch.eye(4, device=dev) * 1e-6
        p = torch.linalg.solve(M, A.t() @ (rhs * ww[:, 0]))
        r = (A @ p - rhs).view(2, -1).norm(dim=0)
        rob = (delta / r.clamp(min=1e-6)).clamp(max=1.0)         # Huber: an eye blink or open mouth can't pull it
    return p


class _FaceTrack:
    """Head motion for 'pin to still', measured on the whole clip first.

    Each face moves as ONE rigid piece (shift, uniform scale, slight rotation) fitted to the optical flow of
    every frame, then smoothed over time with a looping gaussian. A head that hardly moves (< ~0.5 px over
    the loop) is not moved at all. The old pin warped the still by a fresh, slightly different flow every
    frame, so the face crept and wobbled a little."""

    def __init__(self, frames, still_t, faces, t_sigma):
        dev = still_t.device
        TH, TW = still_t.shape[1:3]
        n, h, w = frames.shape[:3]
        self.params, self.amps, self.dense = [], [], []
        for x0, y0, x1, y1, msk in faces:
            bw, bh = x1 - x0, y1 - y0
            s = min(1.0, max(w / TW, 160.0 / max(bw, bh)))       # measure at Wan's own detail level (min 160 px)
            cw, ch = max(16, int(round(bw * s))), max(16, int(round(bh * s)))
            box = (x0, y0, x1, y1, TW, TH)
            Sc = _crop_resample(still_t, box, cw, ch)
            m = F.interpolate(msk.movedim(-1, 1).float(), size=(ch, cw), mode="bilinear", align_corners=False)[0, 0]
            wgt = m * (_texture_weight(Sc) + 0.05)
            ps, ds = [], []
            unit = torch.tensor([bw / cw, bh / ch], device=dev)
            for i in range(n):
                Fc = _crop_resample(frames[i:i + 1, ..., :3].to(dev).float(), box, cw, ch)
                fl = _flow_to(Fc, Sc, max_side=256)
                p = _fit_similarity(fl, wgt)
                ps.append(torch.stack([p[0], p[1], p[2] * bw / cw, p[3] * bh / ch]).cpu())
                ds.append((_smooth_flow(fl, max(2.0, cw / 25)) * unit).half().cpu())
            P = _loop_smooth(torch.stack(ps), t_sigma)
            D = _loop_smooth(torch.stack(ds), t_sigma)              # Wan's own (smoothed) motion around the face
            r = max(bw, bh) * 0.3                                  # ~face radius in target px
            disp = (P[:, 0].abs() + P[:, 1].abs()) * r + P[:, 2:].norm(dim=1)
            amp = float(disp.max())
            g = min(1.0, max(0.0, (amp - 0.4) / 0.6))
            g = g * g * (3 - 2 * g)
            self.params.append(P * g)
            self.dense.append(D * g)
            self.amps.append(amp)


def _face_pin_rigid(frame, still_t, faces, track, i):
    """Paste the still's face, moved rigidly by the smoothed head motion of frame i.

    Only the motion is blended at the edge, not the pictures: the face moves as one rigid piece, the band
    around it (hairline, ears, accessories) follows Wan's own smoothed motion, so where the pasted area meets
    the frame both line up and nothing shows twice when the head moves a lot."""
    frame = frame.clone()
    TH, TW = still_t.shape[1:3]
    dev = frame.device
    for k, (x0, y0, x1, y1, msk) in enumerate(faces):
        a, b, tx, ty = [float(v) for v in track.params[k][i]]
        bw, bh = x1 - x0, y1 - y0
        cx, cy = x0 + (bw - 1) / 2, y0 + (bh - 1) / 2
        ys, xs = torch.meshgrid(torch.arange(y0, y1, device=dev, dtype=torch.float32) - cy,
                                torch.arange(x0, x1, device=dev, dtype=torch.float32) - cx, indexing="ij")
        rig = torch.stack([a * xs - b * ys + tx, b * xs + a * ys + ty], -1)          # rigid displacement
        dn = track.dense[k][i].to(dev).float().permute(2, 0, 1).unsqueeze(0)
        dn = F.interpolate(dn, size=(bh, bw), mode="bilinear", align_corners=False)[0].permute(1, 2, 0)
        m = msk[0, ..., 0].float()
        core = (m * 1.6).clamp(0, 1)                                                  # rigid face
        wide = _gaussian_blur((m > 0.02).float().unsqueeze(0), max(2.0, max(bw, bh) * 0.04))[0]
        wide = torch.maximum(wide, m)                                                 # pasted area
        wr = core * core * (3 - 2 * core)
        disp = rig * wr.unsqueeze(-1) + dn * (1 - wr).unsqueeze(-1)
        sx, sy = xs + cx + disp[..., 0], ys + cy + disp[..., 1]
        grid = torch.stack([sx / max(1, TW - 1) * 2 - 1, sy / max(1, TH - 1) * 2 - 1], -1).unsqueeze(0)
        Wp = F.grid_sample(still_t.movedim(-1, 1).float(), grid, mode="bicubic", padding_mode="border",
                           align_corners=True).movedim(1, -1).to(frame.dtype)
        lg = torch.stack([(sx - x0) / max(1, bw - 1) * 2 - 1, (sy - y0) / max(1, bh - 1) * 2 - 1], -1).unsqueeze(0)
        mw = F.grid_sample(wide.view(1, 1, bh, bw), lg, mode="bilinear", padding_mode="zeros",
                           align_corners=True).movedim(1, -1).to(frame.dtype)
        Fc = frame[:, y0:y1, x0:x1]
        frame[:, y0:y1, x0:x1] = Fc * (1 - mw) + Wp.clamp(0, 1) * mw
    return frame

class _ClipTrack:
    """Still -> frame tracking for the whole clip, smoothed over time.

    Per-frame optical flow is noisy by a fraction of a pixel; resampling the sharp still by a slightly different
    flow every frame makes slow-moving areas (a breathing body, clothes) shimmer. Here the flow, the 'does the
    still match' confidence and Wan's broad shading are measured for every frame first (at <= max_side px) and
    smoothed over time with a looping gaussian: slow real motion stays, frame-to-frame jitter and Wan's
    shading boil go."""

    def __init__(self, frames, still_t, t_sigma, max_side=1280):
        dev = still_t.device
        TH, TW = still_t.shape[1:3]
        self.s = min(1.0, max_side / max(TW, TH))
        fw, fh = max(8, int(TW * self.s)), max(8, int(TH * self.s))
        S = _resize(still_t, fw, fh)
        self.sig = max(1.0, 0.8 * fh / max(1, frames.shape[1]))          # detail Wan's work size can't hold
        n = frames.shape[0]
        # optical flow is only trustworthy where the still has texture (corners, lines); on smooth skin, plain
        # cloth or a flat wall it is noise -> those areas take the motion of the textured edges around them
        g = (S[0] * torch.tensor([0.299, 0.587, 0.114], device=dev)).sum(-1)
        g = _gaussian_blur(g.unsqueeze(0), 1.0)[0]
        gx = F.pad(g[:, 2:] - g[:, :-2], (1, 1)) * 0.5
        gy = F.pad(g[2:] - g[:-2], (0, 0, 1, 1)) * 0.5
        st = [_gaussian_blur(v.unsqueeze(0), 3.0)[0] for v in (gx * gx, gy * gy, gx * gy)]
        tr, det = st[0] + st[1], st[0] * st[1] - st[2] * st[2]
        lmin = (tr / 2 - torch.sqrt((tr * tr / 4 - det).clamp(min=0))).clamp(min=0)
        k = float(lmin.flatten().kthvalue(max(1, int(lmin.numel() * 0.6))).values) + 1e-8
        tw = (lmin / (lmin + k)).unsqueeze(-1)                              # [fh,fw,1] 0 flat .. 1 textured
        big = max(4.0, fh / 40)
        # + 0.05: a flat area far from any texture gets no motion (it could not show any) instead of noise
        tw_b = torch.stack([_gaussian_blur(tw[..., 0].unsqueeze(0), big)[0]] * 2, -1) + 0.05
        flows = []
        for i in range(n):
            f = _resize(frames[i:i + 1, ..., :3].to(dev), fw, fh)
            fl = _smooth_flow(_flow_to(f, S, max_side=max_side), 1.5)
            prop = _smooth_flow(fl * tw, big) / tw_b                       # motion carried in from textured areas
            flows.append((fl * tw + prop * (1 - tw)).half().cpu())
        self.flow_raw = torch.stack(flows)                                 # per frame (for fast motion)
        self.flow = _loop_smooth(self.flow_raw, t_sigma)                   # [n,fh,fw,2] in work px, smoothed
        # what really moves = how much the flow changes over the loop (a constant sub-pixel offset is not motion)
        amp = (self.flow.float() - self.flow.float().mean(0, keepdim=True)).norm(dim=-1).quantile(0.9, dim=0) / self.s
        gate = ((amp - 0.3) / 0.5).clamp(0, 1)
        gate = _gaussian_blur((gate * gate * (3 - 2 * gate)).to(dev).unsqueeze(0), self.sig * 2)[0]
        self.gate = gate.unsqueeze(-1).cpu()                                # [fh,fw,1] 0 static .. 1 moving
        # fast motion (water, hair in wind) would be flattened by the time smoothing: there the per-frame flow
        # is used (its sub-pixel jitter is tiny next to the motion)
        amp_raw = (self.flow_raw.float() - self.flow.float()).norm(dim=-1).quantile(0.9, dim=0) / self.s + amp
        fast = ((amp_raw - 0.7) / 0.6).clamp(0, 1)
        fast = _gaussian_blur((fast * fast * (3 - 2 * fast)).to(dev).unsqueeze(0), self.sig * 2)[0]
        self.fast = fast.unsqueeze(-1).cpu()
        self.gate = torch.maximum(self.gate, self.fast)                     # fast motion is always 'moving'
        confs, res = [], []
        s2 = self.sig * 1.5
        for i in range(n):
            f = _resize(frames[i:i + 1, ..., :3].to(dev), fw, fh)
            Wp = _warp(S, self.flow[i].to(dev).float())
            confs.append(_match_conf(f, Wp, _blur_img(f, s2), _blur_img(Wp, s2), s2)[0].half().cpu())
            res.append(_blur_img(f - Wp, self.sig * 2)[0].half().cpu())
        self.conf = _loop_smooth(torch.stack(confs), t_sigma)              # [n,fh,fw,1]
        self.res = _loop_smooth(torch.stack(res), t_sigma * 2)             # [n,fh,fw,3] Wan's broad shading change

    def get(self, i, TW, TH, device):
        up = lambda x: F.interpolate(x.to(device).float().movedim(-1, 0).unsqueeze(0), size=(TH, TW),
                                     mode="bilinear", align_corners=False)[0].movedim(0, -1).unsqueeze(0)
        fast = up(self.fast)[0]
        flow = (up(self.flow[i])[0] * (1 - fast) + up(self.flow_raw[i])[0] * fast) / self.s
        return flow, up(self.conf[i]), up(self.res[i]), up(self.gate), fast.unsqueeze(0)


def _flow_detail_steady(frame, still, track, i, strength, exclude=None, sharpen=0.5):
    """_flow_detail with the clip-smoothed tracking: static areas = the still (identical every frame), slow
    motion (breathing, swaying clothes) = the still moved by the smoothed flow + Wan's smoothed broad shading,
    areas Wan really changed (water, hair, blinks) = the frame, sharpened."""
    TH, TW = frame.shape[1:3]
    flow, conf, res, gate, fast = track.get(i, TW, TH, frame.device)
    Wp = _warp(still, flow * gate[0])                                    # static over the loop = exactly the still
    sigma = track.sig / track.s
    lowF, lowW = _blur_img(frame, sigma), _blur_img(Wp, sigma)
    slow = Wp + res                                                      # smoothed tracking + smoothed shading
    quick = lowF + (Wp - lowW)                                           # Wan's motion now + the still's detail
    if float(fast.max()) > 0:
        s2 = sigma * 1.5
        cq = _match_conf(frame, Wp, _blur_img(frame, s2), _blur_img(Wp, s2), s2)
        conf = conf * (1 - fast) + cq * fast
    matched = Wp * (1 - gate) + gate * (slow * (1 - fast) + quick * fast)
    conf = 1 - (1 - conf) * gate                                         # static: never swap in Wan's frame
    sharp = (frame + sharpen * (frame - _blur_img(frame, sigma * 0.5))).clamp(0, 1)
    out = (sharp * (1 - conf) + matched * conf).clamp(0, 1)
    m = strength if exclude is None else strength * (1 - exclude)
    return frame * (1 - m) + out * m


class CharacterReframeSaveLoopVideo:
    """Upscale every frame to the exact target size and stream it into ffmpeg -> seamless looping MP4.

    Frames are processed one at a time, so a 4K loop never has to fit in RAM.
    drop_last_frame: a first/last-frame loop ends on a copy of its first frame; dropping it makes the
    wrap-around seamless (no held frame).
    """

    CODECS = ["h264 (mp4, most compatible)", "h265 (mp4, smaller)"]

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "frames": ("IMAGE",),
                "filename_prefix": ("STRING", {"default": "wallpaper"}),
                "fps": ("FLOAT", {"default": 32.0, "min": 1.0, "max": 120.0, "step": 1.0}),
                "drop_last_frame": ("BOOLEAN", {"default": True}),
                "codec": (cls.CODECS, {"default": cls.CODECS[0]}),
                "crf": ("INT", {"default": 16, "min": 0, "max": 51, "tooltip": "Lower = better quality, bigger file"}),
                "still_detail": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.05,
                                           "tooltip": "Sharp detail from the full-res still, tracked onto every frame "
                                                      "with optical flow: static areas show the still, moving areas "
                                                      "(water, hair, breathing) keep Wan's motion with the still's "
                                                      "detail. 1 = full, 0 = off (Wan frames as upscaled)."}),
                # required (not optional) so every ComfyUI frontend shows them; only used with a face_mask
                "face_mode": (FACE_MODES, {"default": FACE_MODES[0], "tooltip":
                    "Needs face_mask. sharpen (default): Wan's animated face (blinks, mouth, expression) with "
                    "the sharp still's fine detail tracked onto it. pin: the still's face moved with the head - "
                    "identical every frame but it does not blink or change expression."}),
                "face_lock": ("FLOAT", {"default": 0.3, "min": 0.0, "max": 1.0, "step": 0.05,
                                        "tooltip": "sharpen mode: how much of the still's face shape/colour is "
                                                   "kept besides its detail (0 = Wan's, 1 = the still's)."}),
                "steadiness": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 3.0, "step": 0.1, "tooltip":
                    "Removes shimmer on slow-moving areas (body, clothes): the still's tracking and Wan's shading "
                    "are smoothed over time (about 2 x this many frames). Breathing and swaying stay. "
                    "0 = old per-frame tracking. Higher = steadier, but quick motion is followed less."}),
            },
            "optional": {
                "upscale_model": ("UPSCALE_MODEL",),
                "reframe_info": ("REFRAME_INFO",),
                "still": ("IMAGE",),
                "face_mask": ("MASK", {"tooltip": "Faces on the still (e.g. face SEGS -> mask). Turns on face fix."}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("video_path",)
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "image/reframe"

    def run(self, frames, filename_prefix, fps, drop_last_frame, codec, crf, still_detail, face_mode=FACE_MODES[0],
            face_lock=0.3, steadiness=1.0,
            upscale_model=None, reframe_info=None, still=None, face_mask=None):
        import folder_paths

        n = frames.shape[0] - (1 if drop_last_frame and frames.shape[0] > 1 else 0)
        if reframe_info is not None:
            TW, TH = reframe_info["target"]
        elif still is not None:
            TH, TW = still.shape[1:3]
        else:
            TH, TW = frames.shape[1:3]
        TW, TH = int(TW) - int(TW) % 2, int(TH) - int(TH) % 2      # yuv420p needs even sizes

        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg not found: install imageio-ffmpeg (comes with VideoHelperSuite) or add ffmpeg to PATH")

        out_dir = folder_paths.get_output_directory()
        folder, fname, counter, _, _ = folder_paths.get_save_image_path(filename_prefix, out_dir, TW, TH)
        path = os.path.join(folder, f"{fname}_{counter:05}_.mp4")
        venc = ["-c:v", "libx264", "-preset", "medium"] if codec.startswith("h264") else \
               ["-c:v", "libx265", "-preset", "medium", "-tag:v", "hvc1"]
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{TW}x{TH}",
               "-r", f"{fps}", "-i", "-", *venc, "-crf", str(crf), "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", path]

        device = comfy.model_management.get_torch_device()
        if upscale_model is not None:
            device = _prepare_upscaler(upscale_model)
        still_t = still_small = None
        if still is not None:
            still_t = _resize(still[:1, ..., :3].to(device), TW, TH)
            still_small = _resize(still_t, max(1, TW // 8), max(1, TH // 8))
        faces = []
        if still_t is not None and face_mask is not None and face_mode != "off" and float(face_mask.max()) > 0:
            faces = _face_regions(face_mask.to(device), TW, TH, device)
        face_sigma = max(1.2, 0.8 * TH / max(1, frames.shape[1]))     # detail Wan's work size can't hold
        pin = face_mode.startswith("pin")
        face_excl = None
        if faces:
            face_excl = torch.zeros(1, TH, TW, 1, device=device)
            for x0, y0, x1, y1, msk in faces:
                face_excl[:, y0:y1, x0:x1] = torch.maximum(face_excl[:, y0:y1, x0:x1], msk)
            print(f"[CharacterReframe] face fix: {len(faces)} face region(s), "
                  + ("pinned to the still" if pin else f"sharpen, lock {face_lock:g}"))

        face_track = None
        if faces and pin:
            face_track = _FaceTrack(frames[:n], still_t, faces, 2.0 * max(0.5, steadiness))
            print("[CharacterReframe] face pin: head motion per face (px over the loop): "
                  + ", ".join(f"{a:.1f}" for a in face_track.amps) + " (under ~0.5 = held still)")

        track = None
        if still_t is not None and still_detail > 0 and steadiness > 0:
            track = _ClipTrack(frames[:n], still_t, 2.0 * steadiness)
            print(f"[CharacterReframe] still detail: clip tracked and smoothed over ~{4 * steadiness:.0f} frames")

        pbar = comfy.utils.ProgressBar(n)
        err = tempfile.TemporaryFile()
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
        try:
            for i in range(n):
                comfy.model_management.throw_exception_if_processing_interrupted()
                f = frames[i:i + 1, ..., :3].to(device)
                if upscale_model is not None:
                    f = _model_upscale(upscale_model, f, device)
                f = _resize(f, TW, TH)
                if face_track is not None:
                    f = _face_pin_rigid(f, still_t, faces, face_track, i)
                elif faces:
                    f = _face_lock(f, still_t, faces, face_lock, face_sigma, pin=pin)
                if track is not None:
                    f = _flow_detail_steady(f, still_t, track, i, still_detail, exclude=face_excl)
                elif still_t is not None and still_detail > 0:
                    f = _flow_detail(f, still_t, face_sigma, still_detail, exclude=face_excl)
                arr = (f[0].clamp(0, 1) * 255).round().to(torch.uint8).cpu().numpy()
                proc.stdin.write(arr.tobytes())
                pbar.update(1)
            proc.stdin.close()
            rc = proc.wait()
        except BrokenPipeError:
            rc = proc.wait()
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        if rc != 0:
            err.seek(0)
            raise RuntimeError("ffmpeg failed: " + err.read().decode(errors="replace")[-2000:])
        print(f"[character-reframe] saved loop: {path} ({n} frames, {TW}x{TH} @ {fps:g} fps)")
        return {"ui": {"text": [path]}, "result": (path,)}


NODE_CLASS_MAPPINGS = {
    "CharacterReframeVideoSize": CharacterReframeVideoSize,
    "CharacterReframeSaveLoopVideo": CharacterReframeSaveLoopVideo,
    "CharacterReframeMakeLoop": CharacterReframeMakeLoop,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "CharacterReframeMakeLoop": "Character Reframe: Make Seamless Loop",
    "CharacterReframeVideoSize": "Character Reframe: Video Work Size",
    "CharacterReframeSaveLoopVideo": "Character Reframe: Save Looping Video (upscale to target)",
}
