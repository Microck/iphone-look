"""Make a linear render look like a photo straight off a phone."""

import numpy as np

from . import camera, look

__version__ = "0.1.1"


def develop(scene, exposure=0.0, auto_exposure=True, noise=0.2, deblur=True, seed=8149):
    """Turn a scene-linear Rec. 709 render into an sRGB photo.

    scene is a float array of height x width x 3. exposure is in stops and adds
    to the automatic exposure when that is on. The result has the same shape,
    with display-ready values from 0 to 1.
    """
    # A stray NaN or infinite sample would spread through every blur.
    scene = np.clip(np.nan_to_num(np.asarray(scene, "f"), nan=0, posinf=65504), 0, 65504)
    if auto_exposure:
        exposure += camera.meter(scene)
    light = camera.denoise(camera.capture(scene, exposure, noise, seed), noise)
    return look.srgb(finish(light, deblur)).astype("f")


def finish(light, deblur=True):
    """Apply the look to an exposed linear photo and return linear sRGB."""
    base = look.develop(light)
    y = look.brightness(look.srgb(base) * 255)
    sharp = camera.restore(y) if deblur else y
    detail = look.fine_contrast(np.clip(sharp, 0, 255))
    return look.display(base, sharp - y + detail)
