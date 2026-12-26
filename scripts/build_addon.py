"""Build the Blender add-on, one zip per platform, into dist/.

    python scripts/build_addon.py path/to/blender

Blender has no OpenCV of its own, so each zip carries the matching wheel.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "build" / "addon"
DIST = ROOT / "dist"
OPENCV = "opencv-python-headless==5.1.0.95"
PLATFORMS = ["manylinux2014_x86_64", "macosx_15_0_arm64", "win_amd64"]


def main():
    blender = sys.argv[1] if len(sys.argv) > 1 else "blender"
    shutil.rmtree(STAGE, ignore_errors=True)
    shutil.copytree(ROOT / "blender", STAGE, ignore=shutil.ignore_patterns("__pycache__"))
    engine = STAGE / "engine"
    engine.mkdir()
    for name in ("__init__.py", "camera.py", "look.py", "calibration.json"):
        shutil.copy(ROOT / "iphone_look" / name, engine)
    shutil.copy(ROOT / "LICENSE", STAGE)

    wheels = STAGE / "wheels"
    for platform in PLATFORMS:
        subprocess.run(
            [sys.executable, "-m", "pip", "download", OPENCV, "--no-deps", "--quiet"]
            + ["--only-binary=:all:", "--python-version", "3.11"]
            + ["--platform", platform, "--dest", str(wheels)],
            check=True,
        )
    names = [f'  "./wheels/{wheel.name}",' for wheel in sorted(wheels.iterdir())]
    manifest = STAGE / "blender_manifest.toml"
    # Top-level keys have to come before the [permissions] table.
    head, permissions = manifest.read_text().split("[permissions]")
    listed = "\n".join(["wheels = [", *names, "]"])
    manifest.write_text(f"{head}{listed}\n\n[permissions]{permissions}")

    DIST.mkdir(exist_ok=True)
    subprocess.run(
        [blender, "--command", "extension", "build", "--split-platforms"]
        + ["--source-dir", str(STAGE), "--output-dir", str(DIST)],
        check=True,
    )


if __name__ == "__main__":
    main()
