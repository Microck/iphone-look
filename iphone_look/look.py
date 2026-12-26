"""The fitted phone look: local tone mapping, colour and fine contrast.

The numbers in calibration.json come from calibrate/fit.py. Changing any
feature here means fitting them again.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2 as cv
import numpy as np

from .camera import LUMA

# Linear sRGB to Oklab, in two steps with a cube root between them.
LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    dtype="f",
)
OPPONENT = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ],
    dtype="f",
)
RGB = np.linalg.inv(LMS)
CONE = np.linalg.inv(OPPONENT)
# Both spaces use D65 white, so one matrix converts linear sRGB to Display P3.
TO_P3 = np.array(
    [
        [0.82246197, 0.17753803, 0],
        [0.03319420, 0.96680580, 0],
        [0.01708263, 0.07239744, 0.91051993],
    ],
    dtype="f",
)
TO_SRGB = np.linalg.inv(TO_P3)
BLACK = 0.00055
WEIGHTS = {
    name: np.array(values, dtype="f")
    for name, values in json.loads(Path(__file__).with_name("calibration.json").read_text()).items()
}


def srgb(light):
    x = np.clip(light, 0, 1)
    return np.where(x < 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)


def linear(code):
    return np.where(code < 0.04045, code / 12.92, ((code + 0.055) / 1.055) ** 2.4)


def oklab(rgb):
    return cv.transform(np.cbrt(np.maximum(0.000001, cv.transform(rgb, LMS))), OPPONENT)


def blur(a, sigma):
    return cv.GaussianBlur(a, (0, 0), sigma)


def stops(lightness):
    """Brightness in stops relative to 18% grey."""
    return np.clip(np.log2(np.maximum(BLACK, lightness**3) / 0.18), -8.0, 6.0)


def in_strips(work, height):
    """Run work on 96-row strips in parallel. The feature stacks are too large
    to build for a whole frame, and NumPy uses one core for most of this."""
    with ThreadPoolExecutor() as pool:
        list(pool.map(work, (slice(top, top + 96) for top in range(0, height, 96))))


def surroundings(z):
    """Yield eight measures of how bright the area around each pixel is."""
    # Radii are a fixed fraction of the frame, set on a 1008 px image. The
    # fourth power mean lets small sunny regions influence nearby shade.
    h, w = z.shape
    scale = max(w, h) / 1008
    size = max(1, round(w / (4 * scale))), max(1, round(h / (4 * scale)))

    def small(a):
        return cv.resize(a, size, interpolation=cv.INTER_AREA)

    def up(a):
        return cv.resize(a, (w, h), interpolation=cv.INTER_LINEAR)

    base = small(z)
    yield blur(z, 2 * scale)
    yield up(blur(base, 2.6))
    yield up(cv.bilateralFilter(base, 15, 1.8, 5.5))
    yield up(blur(base, 10))
    yield up(blur(base, 30))
    power = small(np.exp2((z - 1) * 4))
    for radius in (10, 30, 65):
        yield up(1 + 0.25 * np.log2(blur(power, radius)))


def light_features(z, a, b, edges):
    """Inputs of the small network that picks each pixel's lightness."""
    local = [
        np.tanh(0.7 * np.clip(edge, -cap, cap))
        for edge, cap in zip(edges, (1.7, 2.0, 2.0, 2.5, 3.0))
    ]
    peaks = [np.tanh(np.clip(edge / 3, -1.5, 1.5)) for edge in edges[5:]]
    return np.stack([np.ones_like(z), z / 2, 5 * a, 5 * b, *local, *peaks], -1)


def lightness(features, context, light):
    hidden = np.tanh(features @ context)
    return 0.5 + 0.5 * np.tanh(0.135 + 0.62 * features[..., 1] + hidden @ light)


def color_features(z, a, b, edges):
    s = np.clip((z + 1) / 4, -1, 1)
    r = np.hypot(a, b)
    terms = [3 * a * r, 3 * b * r, 3 * a * a, 3 * a * b, 3 * b * b]
    near, mid = (np.clip(edges[i], -2, 2) for i in (0, 3))
    return np.stack(
        [
            *(a, b, a * s, b * s, a * s * s, b * s * s),
            *terms,
            *(term * s for term in terms),
            *(a * mid, a * near, b * mid, b * near),
            *(0.04 * s, 0.04 * s * s, np.full_like(s, 0.04)),
        ],
        -1,
    )


def develop(scene):
    """Apply tone and colour. Linear RGB in, linear RGB limited to white out."""
    lab = oklab(scene)
    z = stops(lab[:, :, 0])
    levels = list(surroundings(z))
    out = np.empty_like(scene)

    def work(rows):
        strip = z[rows]
        a, b = relative_chroma(lab[rows])
        edges = [strip - level[rows] for level in levels]
        value = lightness(light_features(strip, a, b, edges), WEIGHTS["context"], WEIGHTS["light"])
        chroma = color_features(strip, a, b, edges) @ WEIGHTS["chroma"]
        corrected = np.dstack((value, chroma * value[:, :, None]))
        out[rows] = cv.transform(cv.transform(corrected, CONE) ** 3, RGB)

    in_strips(work, len(z))
    return out


def relative_chroma(lab):
    L, a, b = cv.split(lab)
    floor = np.maximum(0.09, L)
    return np.clip(a / floor, -0.38, 0.38), np.clip(b / floor, -0.38, 0.38)


def detail_bands(y):
    """Split 0-255 luma into five bands of fine detail, finest first."""
    bands = []
    previous = y
    for radius in (0.65, 1.15, 1.9, 3.2, 5.0):
        smoother = blur(y, radius)
        bands.append(previous - smoother)
        previous = smoother
    return bands


def activity(y):
    """Local texture strength: very fine, small and wide."""

    def spread(s):
        return np.sqrt(np.maximum(0, blur(y * y, s) - blur(y, s) ** 2))

    return blur(np.abs(y - blur(y, 0.9)), 1.6), spread(1.0), spread(3.0)


def detail_features(y, bands, micro, small, wide):
    """What decides how much each band is boosted. bands is stacked last."""
    ends = np.minimum(y, 255 - y)
    return np.stack(
        [
            np.ones_like(y),
            3 / (micro + 3),
            20 / (wide + 20),
            small / (wide + 1),
            y / 255,
            (y / 128 - 1) ** 2,
            ends / (ends + wide + 1),
            np.tanh(bands.sum(-1) / 20),
            np.tanh(bands[..., 0] / 8),
        ],
        -1,
    )


def fine_contrast(y, cap=32):
    """Return the change in 0-255 luma that adds the phone's sharpening."""
    texture = activity(y)
    bands = detail_bands(y)
    delta = np.empty_like(y)

    def work(rows):
        strip = np.stack([band[rows] for band in bands], -1)
        gains = detail_features(y[rows], strip, *(t[rows] for t in texture)) @ WEIGHTS["detail"]
        delta[rows] = (gains * strip).sum(2)

    in_strips(work, len(y))
    return cap * np.tanh(delta / cap)


def brightness(rgb):
    return cv.transform(rgb, LUMA)


def display(base, delta):
    """Add the luma change in Display P3, then return linear sRGB."""
    # Clipping in the wider space keeps saturated reds that sRGB would lose.
    p3 = srgb(cv.transform(base, TO_P3))
    corrected = np.clip(p3 + delta[:, :, None] / 255, 0, 1)
    return cv.transform(linear(corrected), TO_SRGB)
