"""Pure-Python frame math for Character Reframe (no torch, unit-testable)."""

H_ALIGN = ["left", "center-left", "center", "center-right", "right"]
V_ALIGN = ["top", "center", "bottom"]
EPS = 1e-6


def round8(v):
    return max(8, int(round(v / 8.0)) * 8)


def canvas_size(aspect_w, aspect_h, megapixels):
    """Working canvas (W, H) at ~megapixels for the requested aspect ratio, multiples of 8."""
    r = aspect_w / aspect_h
    w = (megapixels * 1_000_000 * r) ** 0.5
    return round8(w), round8(w / r)


def target_size(aspect_w, aspect_h, long_edge):
    """Final output (W, H): the long edge equals long_edge exactly (no VAE pass, so any size is fine)."""
    r = aspect_w / aspect_h
    if r >= 1:
        return int(long_edge), max(1, int(round(long_edge / r)))
    return max(1, int(round(long_edge * r))), int(long_edge)


def subject_rect(src_w, src_h, aspect_w, aspect_h, h_align, v_align, scale, margin):
    """Where the character image sits in the canvas, as normalized (x, y, w, h) in 0..1.

    scale  = how much of the canvas's limiting dimension the character fills (1.0 = full height/width).
    margin = gap (fraction of canvas) kept between the character and a canvas edge for
             left/right/top alignment. 'bottom' is flush, since portraits are usually cropped there.
    """
    if h_align not in H_ALIGN or v_align not in V_ALIGN:
        raise ValueError(f"bad alignment {h_align}/{v_align}")
    r = aspect_w / aspect_h
    s = src_w / src_h
    if s <= r:                      # character is relatively taller than canvas -> height-limited
        h = scale
        w = h * s / r
    else:                           # relatively wider -> width-limited
        w = scale
        h = w * r / s
    fx, fy = max(0.0, 1.0 - w), max(0.0, 1.0 - h)
    mx, my = min(margin, fx), min(margin, fy)

    def clamp(v, lo, hi):
        return max(lo, min(hi, v))

    x = {
        "left": mx,
        "center-left": clamp(1 / 3 - w / 2, mx, fx - mx) if fx > 2 * mx else fx / 2,
        "center": fx / 2,
        "center-right": clamp(2 / 3 - w / 2, mx, fx - mx) if fx > 2 * mx else fx / 2,
        "right": fx - mx,
    }[h_align]
    y = {"top": my, "center": fy / 2, "bottom": fy}[v_align]
    return (x, y, w, h)


def pad_sides(rect):
    """Which sides of the character border newly generated canvas (left, top, right, bottom)."""
    x, y, w, h = rect
    return (x > EPS, y > EPS, x + w < 1 - EPS, y + h < 1 - EPS)


def rect_px(rect, W, H):
    """Normalized rect -> integer pixel box (x0, y0, x1, y1), at least 1px, inside the canvas."""
    x, y, w, h = rect
    x0 = min(max(0, int(round(x * W))), W - 1)
    y0 = min(max(0, int(round(y * H))), H - 1)
    x1 = min(W, max(x0 + 1, int(round((x + w) * W))))
    y1 = min(H, max(y0 + 1, int(round((y + h) * H))))
    return x0, y0, x1, y1
