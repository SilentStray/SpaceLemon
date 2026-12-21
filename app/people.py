"""Is there more than one person in a drawing? Measured on 180 drawings with 8 pairs: the tag reader was right about all of them,
the pose reader never saw a pair where there was none, but missed three pairs that touch."""
import os

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import pose
import read

MANY = ("2girls", "3girls", "multiple girls", "2boys", "3boys", "multiple boys", "multiple views")
SURE = .4    # pairs scored .62 or more, single characters 0
PART = .12   # a figure is at least this part of the largest one; smaller ones are things
BODY = .45   # how sure the pose reader is of the body


def _apart(im):
    """How many separate figures with a body are on the plain page."""
    im = im.convert("RGB")
    im.thumbnail((900, 900))
    a = np.asarray(im).astype(int)
    page = np.median(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]), axis=0)
    lab, n = ndi.label(ndi.binary_closing(np.abs(a - page).max(2) > 30, iterations=2))
    size, found = np.bincount(lab.ravel())[1:], 0
    if sum(size > size.max() * PART) < 2 if n else True:
        return n and 1
    for i, box in enumerate(ndi.find_objects(lab)):
        if size[i] <= size.max() * PART:
            continue
        one = np.where((lab == i + 1)[..., None], a, 255).astype(np.uint8)[box]
        got = pose._find(np.ascontiguousarray(np.pad(one, ((20, 20), (20, 20), (0, 0)), constant_values=255)))
        found += bool(got) and float(got[1][:17].mean()) > BODY
    return found


def several(im):
    """True when the drawing shows more than one person, or the same one more than once. When it can't be told: False."""
    try:
        if read.here():
            got = read.scores(im)
            return max(got.get(x, 0) for x in MANY) >= SURE and got.get("solo", 0) < .5
        return os.path.isfile(pose.READER) and _apart(im) > 1
    except Exception as e:  # the check never stands in the way of a drawing
        print("people were not counted:", e)
        return False
