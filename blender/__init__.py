"""Blender add-on: develop the open render into a phone-style photo.

scripts/build_addon.py copies the iphone_look package in as `engine`.
"""

import tempfile
from pathlib import Path

import bpy
import numpy as np

RESULT = "iPhone Look"
SOURCE = "iphone_look_source"


class IPhoneLookSettings(bpy.types.PropertyGroup):
    auto_exposure: bpy.props.BoolProperty(
        name="Auto Exposure",
        description="Set the brightness the way a phone would. Turn off to use the render's own",
        default=True,
    )
    exposure: bpy.props.FloatProperty(
        name="Exposure",
        description="Brighten or darken, in stops. Adds to Auto Exposure",
        soft_min=-3,
        soft_max=3,
    )
    noise: bpy.props.FloatProperty(
        name="Noise", description="Amount of sensor noise", default=0.2, min=0, soft_max=1
    )
    deblur: bpy.props.BoolProperty(
        name="Sharpen Edges",
        description="Correct the slight softness of a render before the phone's own sharpening",
        default=True,
    )


def render_to_exr(image, scene, path):
    """Save the Render Result as a linear EXR.

    Blender gives scripts no direct access to its pixels, and save_render uses
    the scene's output settings, so those change for a moment.
    """
    settings = scene.render.image_settings
    names = ["file_format", "color_mode", "color_depth", "exr_codec"]
    if hasattr(settings, "media_type"):  # Blender 5.0 and later
        names.insert(0, "media_type")
    before = {name: getattr(settings, name) for name in names}
    try:
        if "media_type" in before:
            settings.media_type = "IMAGE"
        settings.file_format = "OPEN_EXR"
        settings.color_mode = "RGB"
        settings.color_depth = "32"
        settings.exr_codec = "ZIP"
        image.save_render(str(path), scene=scene)
    finally:
        for name, value in before.items():
            # The EXR-only options reject values once another format is back.
            try:
                setattr(settings, name, value)
            except TypeError:
                pass


def read_pixels(image):
    width, height = image.size
    pixels = np.empty(width * height * image.channels, "f")
    image.pixels.foreach_get(pixels)
    # Blender stores the bottom row first.
    return pixels.reshape(height, width, image.channels)[::-1, :, :3]


def scene_light(image, scene):
    if image.type != "RENDER_RESULT":
        return read_pixels(image)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "render.exr"
        render_to_exr(image, scene, path)
        saved = bpy.data.images.load(str(path))
        try:
            return read_pixels(saved)
        finally:
            bpy.data.images.remove(saved)


def is_result_name(name):
    return name == RESULT or (name.startswith(f"{RESULT}.") and name[len(RESULT) + 1 :].isdigit())


def is_owned_result(image, source=None):
    """Return True if image is a local result datablock created by this add-on."""
    return (
        image is not None
        and image != source
        and image.library is None
        and image.type == "IMAGE"
        and not image.is_float
        and image.channels == 4
        and is_result_name(image.name)
        and isinstance(image.get(SOURCE), str)
        and bool(image[SOURCE])
    )


def find_result(source, current=None):
    """Return an existing add-on-owned result image to reuse, or None."""
    if is_owned_result(current, source):
        return current
    owned = [image for image in bpy.data.images if is_owned_result(image, source)]
    for image in owned:
        if image.name == RESULT:
            return image
    for image in owned:
        if image[SOURCE] == source.name:
            return image
    return owned[0] if owned else None


def find_source(image):
    """Return the linear image to develop, or None.

    With a finished photo open, that is the render it came from, so changing a
    setting and developing again always starts from the original light.
    """
    if image and isinstance(image.get(SOURCE), str):
        image = bpy.data.images.get(image[SOURCE])
    if image and (image.type == "RENDER_RESULT" or image.is_float):
        return image
    return None


def show(photo, source, current=None):
    height, width = photo.shape[:2]
    image = find_result(source, current)
    if image and tuple(image.size) != (width, height):
        image.scale(width, height)
    if image is None:
        image = bpy.data.images.new(RESULT, width, height)
    rgba = np.ones((height, width, 4), "f")
    rgba[:, :, :3] = photo[::-1]
    image.pixels.foreach_set(rgba.ravel())
    image[SOURCE] = source.name
    image.update()
    image.pack()  # keep it when the .blend is saved
    return image


class IMAGE_OT_iphone_look(bpy.types.Operator):
    bl_idname = "image.iphone_look"
    bl_label = "Develop"
    bl_description = "Develop the open render into a phone-style photo"

    @classmethod
    def poll(cls, context):
        return find_source(getattr(context.space_data, "image", None)) is not None

    def execute(self, context):
        # Loaded here so that enabling the add-on does not load OpenCV.
        from . import engine

        space = getattr(bpy.data, "colorspace", None)
        if getattr(space, "working_space", "Linear Rec.709") != "Linear Rec.709":
            self.report({"ERROR"}, "Set the file's working color space to Linear Rec.709 first")
            return {"CANCELLED"}
        current = context.space_data.image
        image = find_source(current)
        if image.type == "RENDER_RESULT" and not image.has_data:
            self.report({"ERROR"}, "Render an image first")
            return {"CANCELLED"}
        options = context.scene.iphone_look
        context.window.cursor_set("WAIT")
        try:
            photo = engine.develop(
                scene_light(image, context.scene),
                exposure=options.exposure,
                auto_exposure=options.auto_exposure,
                noise=options.noise,
                deblur=options.deblur,
            )
        finally:
            context.window.cursor_set("DEFAULT")
        context.space_data.image = show(photo, image, current=current)
        self.report({"INFO"}, "Done. Save it with Image > Save As")
        return {"FINISHED"}


class IMAGE_PT_iphone_look(bpy.types.Panel):
    bl_label = "iPhone Look"
    bl_space_type = "IMAGE_EDITOR"
    bl_region_type = "UI"
    bl_category = "iPhone Look"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        options = context.scene.iphone_look
        for name in ("auto_exposure", "exposure", "noise", "deblur"):
            layout.prop(options, name)
        layout.operator(IMAGE_OT_iphone_look.bl_idname, icon="CAMERA_DATA")


CLASSES = (IPhoneLookSettings, IMAGE_OT_iphone_look, IMAGE_PT_iphone_look)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.iphone_look = bpy.props.PointerProperty(type=IPhoneLookSettings)


def unregister():
    del bpy.types.Scene.iphone_look
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
