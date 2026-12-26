<div align="center">

<h1>phonelook</h1>

<p>phonelook makes a Blender render look like a photo straight off a phone. Use it as a Blender add-on or from the command line.</p>

<a href="https://github.com/Microck/phonelook/actions/workflows/ci.yml"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/github/ci/Microck/phonelook.svg?workflow=ci.yml&amp;branch=main&amp;variant=secondary&amp;size=xs&amp;logo=false&amp;mode=dark"><img src="https://shieldcn.dev/github/ci/Microck/phonelook.svg?workflow=ci.yml&amp;branch=main&amp;variant=secondary&amp;size=xs&amp;logo=false&amp;mode=light" alt="CI"></picture></a> <a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/github/license/Microck/phonelook.svg?variant=secondary&amp;size=xs&amp;logo=false&amp;mode=dark"><img src="https://shieldcn.dev/github/license/Microck/phonelook.svg?variant=secondary&amp;size=xs&amp;logo=false&amp;mode=light" alt="license"></picture></a>

</div>

![Three renders, each shown plain on the left and developed with phonelook on the right](docs/images/examples.jpg)

Each pair is one render at the same exposure. The left side is the plain sRGB view and the right side is phonelook.

Phones merge several frames, lift shadows, hold back skies and sharpen hard. phonelook imitates those steps, with settings fitted to real iPhone 15 Pro Max photos. It is an approximation and contains none of Apple's code. [How it works](docs/method.md) has the test scores and the cases it gets wrong.

## Blender add-on

[**Windows**](https://github.com/Microck/phonelook/releases/download/v0.1.0/phonelook-0.1.0-windows_x64.zip) · [**Mac (Apple silicon)**](https://github.com/Microck/phonelook/releases/download/v0.1.0/phonelook-0.1.0-macos_arm64.zip) · [**Linux**](https://github.com/Microck/phonelook/releases/download/v0.1.0/phonelook-0.1.0-linux_x64.zip)

You need Blender 4.5 or later. The Mac version needs macOS 15 or later.

1. Drag the zip into Blender, or use **Edit > Preferences > Add-ons > Install from Disk**.
2. Render an image.
3. In the render window, press **N** and open the **Phone Look** tab.
4. Click **Develop**, then save the result with **Image > Save As**.

Blender freezes while it works. A 12 MP render takes about 4 seconds on an Apple M5 and took about a minute on an older, busy server.

![The Phone Look tab beside a finished photo in Blender's image editor](docs/images/addon.png)

## Command line

Save your render as an OpenEXR file, then run it with [uv](https://docs.astral.sh/uv/).

```sh
uvx --from git+https://github.com/Microck/phonelook phonelook render.exr photo.jpg
```

| Option | What it does |
|---|---|
| `--exposure 0.5` | Brightens by half a stop. Use a negative number to darken. |
| `--no-auto-exposure` | Keeps the render's own brightness. |
| `--noise 0.4` | Doubles the sensor noise. The default is 0.2. |
| `--no-deblur` | Skips the correction for soft render edges. |
| `--seed 1` | Changes the noise pattern. |

The EXR must use Blender's default Linear Rec.709 color space.

## Get a convincing result

- Render at 3024 × 4032 or close to it. The sharpening was fitted at that size.
- Skip Blender's own color grading and glare. phonelook starts from the raw light in the render.
- Set the camera to a phone's field of view, such as a 24 mm or 28 mm full-frame lens.

If you publish a comparison with this, say that the phone side is simulated.

## Python

```python
import phonelook

photo = phonelook.develop(render, exposure=0.5)  # linear RGB in, sRGB from 0 to 1 out
```

## License

[GPL-3.0](LICENSE). The calibration comes from CC BY-SA 4.0 photos by Christophe Meneboeuf. See the [credits](CREDITS.md).
