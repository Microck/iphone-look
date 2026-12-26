"""Fit iphone_look/calibration.json to pairs of raw light and phone previews.

    python calibrate/fit.py pairs/train --test pairs/test --out calibration.json

Each folder holds one subfolder per photo, as written by decode.swift:
linear.exr and preview.png at full size, and small-linear.exr and
small-preview.png at 1008 pixels.

Tone and colour are fitted on the small images, which cover the whole frame
cheaply. Fine contrast is fitted afterwards on the full-size ones, on top of
the tone and colour just found. The test photos never influence the fit.
"""

import argparse
import json
import sys
from pathlib import Path

import cv2 as cv
import numpy as np
import OpenEXR
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from iphone_look import look

HIDDEN = 12


def load(folder, size=""):
    preview = cv.imread(str(folder / f"{size}preview.png"), cv.IMREAD_COLOR_RGB)
    channels = OpenEXR.File(str(folder / f"{size}linear.exr")).channels()
    light = next(iter(channels.values())).pixels[:, :, :3].astype("f")
    if preview is None or preview.shape != light.shape:
        raise SystemExit(f"{folder.name}: the preview and linear image must match in size")
    return light, preview


def ridge(systems, penalty):
    """Least squares where every photo counts equally, whatever its size."""
    gram = np.mean([s[0] for s in systems], axis=0)
    target = np.mean([s[1] for s in systems], axis=0)
    return np.linalg.solve(gram + np.diag(np.broadcast_to(penalty, len(gram))), target)


def tone_samples(folder):
    light, preview = load(folder, "small-")
    lab = look.oklab(light)
    z = look.stops(lab[:, :, 0])
    a, b = look.relative_chroma(lab)
    grid = np.s_[4::9, 4::9]
    edges = [(z - level)[grid].ravel() for level in look.surroundings(z)]
    z, a, b = (field[grid].ravel() for field in (z, a, b))
    target = look.oklab(look.linear(preview[grid].astype("f") / 255).astype("f"))
    return (
        look.light_features(z, a, b, edges),
        look.color_features(z, a, b, edges),
        target.reshape(-1, 3),
    )


def fit_lightness(inputs, target, penalty=0.00022, seed=13):
    count, width = inputs.shape
    rng = np.random.default_rng(seed)
    start = 0.22 * rng.standard_normal(HIDDEN * (width + 1))
    start[:HIDDEN] *= 0.14

    def split(p):
        return p[HIDDEN:].reshape(width, HIDDEN), p[:HIDDEN]

    def loss(p):
        context, light = split(p.astype("f"))
        hidden = np.tanh(inputs @ context)
        # Lightness is 0.5 + 0.5 * tanh(...), so compare on the -1 to 1 scale.
        value = 2 * look.lightness(inputs, context, light) - 1
        error = value - (2 * target - 1)
        slope = error * (1 - value * value)
        gradient = [hidden.T @ slope, (inputs.T @ ((1 - hidden**2) * slope[:, None] * light))]
        gradient = np.concatenate([g.ravel() for g in gradient]) / count
        return float(error @ error / count / 2 + penalty * (p @ p) / 2), gradient + penalty * p

    options = {"maxiter": 185, "maxcor": 12, "ftol": 1e-10, "gtol": 3e-8}
    return split(minimize(loss, start, jac=True, method="L-BFGS-B", options=options).x)


def fit_color(photos):
    systems = []
    for _, features, target in photos:
        x = (features * target[:, :1]).astype("d")
        systems.append((x.T @ x / len(x), x.T @ target[:, 1:].astype("d") / len(x)))
    return ridge(systems, 1e-6)


def detail_system(folder):
    light, preview = load(folder)
    y = look.brightness(look.srgb(look.develop(light)).astype("f") * 255)
    truth = look.brightness(preview.astype("f"))
    truth = truth - look.blur(truth, 5)
    grid = np.s_[19:-19:8, 19:-19:8]

    def sample(field):
        return field[grid].ravel()[::4]

    bands = np.stack([sample(band) for band in look.detail_bands(y)], -1)
    micro, small, wide = (sample(field) for field in look.activity(y))
    features = look.detail_features(sample(y), bands, micro, small, wide)
    x = (features[:, :, None] * bands[:, None, :]).reshape(len(bands), -1).astype("d")
    # Strong edges would otherwise outvote everything else.
    weight = 1 / np.sqrt(1 + (wide / 24) ** 2)
    wanted = sample(truth) - bands.sum(1)
    return x.T @ (x * weight[:, None]) / len(x), x.T @ (weight * wanted) / len(x)


def score(folder):
    """Mean absolute error on a 0-255 scale: small RGB and full-size detail."""
    light, preview = load(folder, "small-")
    small = np.rint(look.srgb(look.develop(light)) * 255)
    light, full = load(folder)
    base = look.develop(light)
    y = look.brightness(look.srgb(base).astype("f") * 255)
    photo = look.srgb(look.display(base, look.fine_contrast(y))).astype("f")
    ours, theirs = (look.brightness(p) for p in (np.rint(photo * 255), full.astype("f")))
    residual = (ours - look.blur(ours, 5)) - (theirs - look.blur(theirs, 5))
    return np.abs(small - preview).mean(), np.abs(residual[16:-16, 16:-16]).mean()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("train", type=Path, help="folder of photo pairs to fit")
    parser.add_argument("--test", type=Path, help="folder of photo pairs to score")
    parser.add_argument("--out", type=Path, default=Path("calibration.json"))
    parser.add_argument("--score-only", action="store_true", help="score the shipped numbers")
    args = parser.parse_args()

    if not args.score_only:
        train = sorted(p.parent for p in args.train.glob("*/linear.exr"))
        photos = [tone_samples(folder) for folder in train]
        context, light = fit_lightness(
            # Neighbouring samples are nearly the same, so every seventh is enough.
            np.vstack([p[0][::7] for p in photos]),
            np.concatenate([p[2][::7, 0] for p in photos]),
        )
        fitted = {"context": context, "light": light, "chroma": fit_color(photos)}
        look.WEIGHTS.update({k: v.astype("f") for k, v in fitted.items()})
        # Every band's plain gain (the first five terms) gets a lighter penalty.
        penalty = np.full(45, 0.005)
        penalty[:5] *= 0.1
        detail = ridge([detail_system(folder) for folder in train], penalty)
        look.WEIGHTS["detail"] = detail.reshape(9, 5).astype("f")
        numbers = {k: v.astype("d").tolist() for k, v in look.WEIGHTS.items()}
        args.out.write_text(json.dumps(numbers, indent=1) + "\n")
        print(f"Fitted {len(train)} photos, wrote {args.out}")

    if args.test:
        results = {p.parent.name: score(p.parent) for p in sorted(args.test.glob("*/linear.exr"))}
        for name, (rgb, detail) in results.items():
            print(f"{name}  RGB {rgb:.2f}  detail {detail:.2f}")
        rgb, detail = np.mean(list(results.values()), axis=0)
        print(f"Mean of {len(results)}  RGB {rgb:.2f}  detail {detail:.2f}")


if __name__ == "__main__":
    main()
