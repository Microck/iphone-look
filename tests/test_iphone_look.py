import subprocess
import sys

import cv2 as cv
import numpy as np
import OpenEXR
import pytest

import iphone_look
from iphone_look import camera, look


def ramp(low, high, width=1008, height=96):
    """Neutral light rising from low to high, in stops around 18% grey."""
    light = 0.18 * np.exp2(np.linspace(low, high, width, dtype="f"))
    return np.repeat(np.tile(light, (height, 1))[:, :, None], 3, axis=2)


@pytest.mark.parametrize("low, high", [(-8, 6), (-3, 4), (-4, 1), (-1, 5), (-8, 0), (0, 6)])
def test_brighter_light_never_comes_out_darker(low, high):
    # A dip here shows up as bands in a sky.
    code = look.srgb(look.brightness(look.develop(ramp(low, high))))[48] * 255
    assert np.max(np.maximum.accumulate(code) - code) < 0.01


def test_burst_recovers_highlights_a_single_frame_clips():
    bright = np.full((64, 64, 3), 2.0 ** (camera.HEADROOM + 1), "f")
    merged = camera.capture(bright)
    assert merged.mean() == pytest.approx(bright.mean(), rel=0.01)


def test_auto_exposure_cancels_the_brightness_of_the_render():
    scene = ramp(-4, 2)
    dim = iphone_look.develop(scene / 16, noise=0)
    normal = iphone_look.develop(scene, noise=0)
    assert np.abs(dim - normal).max() < 0.02


def test_odd_sizes_and_broken_samples():
    scene = ramp(-4, 2, width=301, height=203)
    scene[10, 10] = np.nan
    scene[20, 20] = np.inf
    scene[30, 30] = -1
    photo = iphone_look.develop(scene)
    assert photo.shape == scene.shape
    assert np.isfinite(photo).all() and photo.min() >= 0 and photo.max() <= 1


@pytest.mark.parametrize("channel", ["RGB", "RGBA", "ViewLayer.Combined"])
def test_command_line(tmp_path, channel):
    scene = ramp(-4, 2, width=320, height=200)
    if channel != "RGB":
        scene = np.dstack([scene, np.ones(scene.shape[:2], "f")])
    header = {"compression": OpenEXR.ZIP_COMPRESSION, "type": OpenEXR.scanlineimage}
    OpenEXR.File(header, {channel: scene}).write(str(tmp_path / "render.exr"))
    photo = tmp_path / "new folder" / "photo.jpg"
    subprocess.run(
        [sys.executable, "-m", "iphone_look.cli", tmp_path / "render.exr", photo], check=True
    )
    assert cv.imread(str(photo)).shape == (200, 320, 3)
