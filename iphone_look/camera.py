"""Simulate the capture: a noisy sensor, an eight-frame burst and its clean-up.

Everything here takes and returns scene-linear RGB with sRGB (Rec. 709)
primaries, where 1.0 is display white at the chosen exposure.
"""

import cv2 as cv
import numpy as np

# A made-up but plausible sensor: colour filters that overlap, and red and blue
# channels that collect less light than green.
SENSOR = np.diag([0.56, 1, 0.68]).astype("f") @ np.array(
    [[0.76, 0.20, 0.04], [0.15, 0.74, 0.11], [0.04, 0.23, 0.73]], dtype="f"
)
SPAN = 16383 - 512  # 14-bit samples above a black level of 512
HEADROOM = 1.5  # stops between display white and clipping in the longer frames
FULL_WELL = 10500  # electrons, sets the shot noise
READ_NOISE = 0.00021

# The average log brightness of the 22 real phone photos used for calibration
# and testing, in stops relative to 18% grey.
METER_TARGET = -0.55
LUMA = np.array([[0.2126, 0.7152, 0.0722]], dtype="f")


def meter(scene):
    """Return the exposure, in stops, that gives a typical phone brightness."""
    # An eighth of the rows and columns is plenty for an average.
    y = cv.transform(np.ascontiguousarray(scene[::8, ::8]), LUMA)
    return METER_TARGET - float(np.log2(np.maximum(y, 1e-5) / 0.18).mean())


def capture(scene, exposure=0.0, noise=0.2, seed=8149):
    """Merge four normal and four quarter-exposure frames of a static scene."""
    rng = np.random.default_rng(seed)

    def expose(level):
        sigma = noise * np.sqrt(level / FULL_WELL + READ_NOISE**2)
        measured = level + sigma * rng.standard_normal(level.shape, dtype="f")
        return np.rint(np.clip(measured, -0.01, 1) * SPAN) / SPAN

    merged = np.empty_like(scene, dtype="f")
    to_sensor = SENSOR * 2.0 ** (exposure - HEADROOM)
    from_sensor = np.linalg.inv(SENSOR) * 2.0**HEADROOM
    # Four one-pixel offsets cover each phase of the RGGB array. At a fixed
    # position each colour is sampled once per bracket, green twice.
    for top in range(0, len(scene), 256):
        rows = slice(top, top + 256)
        signal = cv.transform(scene[rows].astype("f"), to_sensor)
        total = np.zeros_like(signal)
        mass = np.zeros_like(signal)
        for offset in range(4):
            for phase, channel in enumerate((0, 1, 1, 2)):
                y, x = divmod(phase ^ offset, 2)
                region = np.s_[y::2, x::2, channel]
                level = signal[region]
                normal = expose(level)
                short = expose(level * 0.25)
                # The short frame carries the highlights as the long one
                # saturates. Elsewhere the weights follow collected light.
                weight = np.clip((1 - normal) / 0.06, 0, 1)
                total[region] += normal * weight + short
                mass[region] += weight + 0.25
        merged[rows] = cv.transform(total / mass, from_sensor)
    return merged


def denoise(rgb, noise=0.2):
    """Smooth colour speckle in flat areas and leave the luminance alone."""
    y = cv.transform(rgb, LUMA)
    chroma = rgb - y[:, :, None]
    avg = cv.GaussianBlur(chroma, (0, 0), 0.75)
    variance = np.maximum(0, (cv.GaussianBlur(chroma * chroma, (0, 0), 0.75) - avg * avg).sum(2))
    # In a flat region the sensor's shot and read noise dominate colour
    # variation, so pixels that vary by about that much get smoothed.
    shot = np.maximum(0, y) * 2**HEADROOM / FULL_WELL
    expected = 12 * noise**2 * (READ_NOISE**2 * 4**HEADROOM + shot)
    weight = np.minimum(1.0, 1.5 * expected / (expected + variance + 1e-12))
    return rgb + (avg - chroma) * weight[:, :, None]


def restore(y):
    """Undo some of a render's edge softness. Works on 0-255 luma."""
    corrected = y
    for _ in range(4):
        residual = y - cv.GaussianBlur(corrected, (0, 0), 0.95)
        corrected = corrected + cv.GaussianBlur(residual, (0, 0), 0.55)
    # Limit how far an edge can move past its neighbours, which would leave a
    # halo, and fade the correction out on smooth skies.
    kernel = np.ones((3, 3), np.uint8)
    lo = cv.erode(y, kernel)
    hi = cv.dilate(y, kernel)
    span = hi - lo
    margin = 0.06 * span
    bounded = np.clip(corrected, lo - margin, hi + margin)
    return y + (bounded - y) * span**2 / (span**2 + 25)
