import importlib.util
import subprocess
import sys
import types
from pathlib import Path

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


def load_addon_with_fake_bpy():
    """Load blender/__init__.py against an in-memory Blender image datablock store."""

    class FakePixels:
        def __init__(self, width, height, channels=4):
            self.data = np.zeros(width * height * channels, "f")

        def foreach_set(self, values):
            arr = np.asarray(values, "f")
            assert arr.size == self.data.size
            self.data[:] = arr

        def foreach_get(self, out):
            out[:] = self.data

    class FakeImage(dict):
        def __init__(
            self, name, width, height, *, is_float=False, image_type="IMAGE", library=None
        ):
            super().__init__()
            self.name = name
            self.size = [width, height]
            self.channels = 4
            self.is_float = is_float
            self.type = image_type
            self.library = library
            self.pixels = FakePixels(width, height, self.channels)
            self.packed = False

        def scale(self, width, height):
            self.size = [width, height]
            self.pixels = FakePixels(width, height, self.channels)

        def update(self):
            pass

        def pack(self):
            self.packed = True

        def __bool__(self):
            return True

        def __eq__(self, other):
            return self is other

    class FakeImages(list):
        def get(self, name):
            return next((img for img in self if img.name == name), None)

        def new(self, base, width, height, *, float_buffer=False):
            name = base
            suffix = 1
            while any(img.name == name for img in self):
                name = f"{base}.{suffix:03d}"
                suffix += 1
            img = FakeImage(name, width, height, is_float=float_buffer)
            self.append(img)
            return img

    images = FakeImages()
    fake_bpy = types.ModuleType("bpy")
    fake_bpy.types = types.SimpleNamespace(
        PropertyGroup=object, Operator=object, Panel=object, Scene=type("Scene", (), {})
    )
    fake_bpy.props = types.SimpleNamespace(
        BoolProperty=lambda **kw: kw,
        FloatProperty=lambda **kw: kw,
        PointerProperty=lambda **kw: kw,
    )
    fake_bpy.data = types.SimpleNamespace(images=images)

    previous = sys.modules.get("bpy")
    sys.modules["bpy"] = fake_bpy
    try:
        addon_path = Path(__file__).resolve().parents[1] / "blender" / "__init__.py"
        spec = importlib.util.spec_from_file_location("iphone_look_blender_test", addon_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module, images, FakeImage
    finally:
        if previous is None:
            sys.modules.pop("bpy", None)
        else:
            sys.modules["bpy"] = previous


def test_blender_show_preserves_unrelated_image_and_reuses_owned_result():
    addon, images, FakeImage = load_addon_with_fake_bpy()

    unrelated = images.new(addon.RESULT, 8, 8)
    orig = np.tile(np.array([1.0, 0.0, 1.0, 1.0], "f"), 64)
    unrelated.pixels.foreach_set(orig)
    source = images.new("Render.exr", 16, 12, float_buffer=True)

    photo1 = np.full((12, 16, 3), 0.25, "f")
    result1 = addon.show(photo1, source, current=source)
    assert result1 is not unrelated
    assert result1.name == "iPhone Look.001"
    assert result1.packed and result1[addon.SOURCE] == "Render.exr"
    assert tuple(unrelated.size) == (8, 8)
    assert np.array_equal(unrelated.pixels.data, orig)
    assert addon.SOURCE not in unrelated

    # Re-developing from the owned result or back from the source reuses .001.
    photo2 = np.full((20, 24, 3), 0.75, "f")
    result2 = addon.show(photo2, source, current=result1)
    assert result2 is result1 and tuple(result2.size) == (24, 20)
    result3 = addon.show(photo1, source, current=source)
    assert result3 is result1 and images.get("iPhone Look.002") is None

    # Linked library datablocks with SOURCE are never mutated.
    linked = FakeImage(addon.RESULT, 16, 12, library=object())
    linked[addon.SOURCE] = "Render.exr"
    images.append(linked)
    assert addon.find_result(source) is result1


def test_blender_show_normal_control_and_unrelated_float_source():
    addon, images, _ = load_addon_with_fake_bpy()

    # Normal control: creates and reuses "iPhone Look" when no collision exists.
    source = images.new("Scene.exr", 16, 12, float_buffer=True)
    first = addon.show(np.full((12, 16, 3), 0.4, "f"), source, current=source)
    assert first.name == addon.RESULT
    second = addon.show(np.full((14, 18, 3), 0.6, "f"), source, current=first)
    assert second is first and tuple(second.size) == (18, 14)

    # Renamed snapshot carrying SOURCE stays untouched while re-developing.
    first.name = "Saved Snapshot"
    assert addon.find_source(first) is source
    fresh = addon.show(np.full((12, 16, 3), 0.8, "f"), source, current=first)
    assert fresh is not first and fresh.name == addon.RESULT

    # Unrelated float image named "iPhone Look" is developed without overwriting itself.
    images.clear()
    float_named = images.new(addon.RESULT, 16, 12, float_buffer=True)
    assert addon.find_source(float_named) is float_named
    developed = addon.show(np.full((12, 16, 3), 0.5, "f"), float_named, current=float_named)
    assert developed is not float_named and developed.name == "iPhone Look.001"
    assert addon.SOURCE not in float_named and addon.find_source(developed) is float_named
