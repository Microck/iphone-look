"""Command line: one linear EXR in, one photo out."""

import argparse
from pathlib import Path

import cv2 as cv
import numpy as np
import OpenEXR

from . import __version__, develop


def read_exr(path):
    channels = OpenEXR.File(str(path)).channels()
    # Blender's multilayer files name the picture "<view layer>.Combined".
    for name in sorted(channels, key=lambda n: (n not in ("RGB", "RGBA"), n)):
        if name in ("RGB", "RGBA") or ".Combined" in name:
            pixels = channels[name].pixels
            if pixels.ndim == 3:
                return pixels[:, :, :3].astype("f")
    raise SystemExit(f"{path} has no RGB picture. It contains: {', '.join(channels)}")


def main():
    parser = argparse.ArgumentParser(prog="iphone-look", description=__doc__)
    parser.add_argument("render", type=Path, help="scene-linear Rec. 709 EXR")
    parser.add_argument("photo", type=Path, help="output .jpg or .png")
    parser.add_argument(
        "--exposure", type=float, default=0, metavar="STOPS", help="brighten or darken"
    )
    parser.add_argument(
        "--no-auto-exposure", action="store_true", help="use the render's own brightness"
    )
    parser.add_argument("--noise", type=float, default=0.2, help="sensor noise, default 0.2")
    parser.add_argument(
        "--no-deblur", action="store_true", help="skip the correction for soft render edges"
    )
    parser.add_argument("--seed", type=int, default=8149, help="noise pattern")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    if args.photo.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        parser.error("the photo must end in .jpg or .png")
    if args.noise < 0:
        parser.error("--noise cannot be negative")

    photo = develop(
        read_exr(args.render),
        exposure=args.exposure,
        auto_exposure=not args.no_auto_exposure,
        noise=args.noise,
        deblur=not args.no_deblur,
        seed=args.seed,
    )
    pixels = cv.cvtColor(np.rint(photo * 255).astype(np.uint8), cv.COLOR_RGB2BGR)
    args.photo.parent.mkdir(parents=True, exist_ok=True)
    jpeg = args.photo.suffix.lower() != ".png"
    if not cv.imwrite(str(args.photo), pixels, [cv.IMWRITE_JPEG_QUALITY, 95] if jpeg else []):
        raise SystemExit(f"Could not write {args.photo}")


if __name__ == "__main__":
    main()
