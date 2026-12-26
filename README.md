<div align="center">
  <h1>iphone look</h1>
  <p>makes a blender render look like a photo straight off an iphone, as a blender add-on or from the command line.</p>
  <p>
    <a href="https://github.com/Microck/iphone-look/actions/workflows/ci.yml"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/github/ci/Microck/iphone-look.svg?workflow=ci.yml&amp;branch=main&amp;variant=secondary&amp;size=xs&amp;logo=false&amp;mode=dark"><img src="https://shieldcn.dev/github/ci/Microck/iphone-look.svg?workflow=ci.yml&amp;branch=main&amp;variant=secondary&amp;size=xs&amp;logo=false&amp;mode=light" alt="ci"></picture></a>
    <a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/github/license/Microck/iphone-look.svg?variant=secondary&amp;size=xs&amp;logo=false&amp;mode=dark"><img src="https://shieldcn.dev/github/license/Microck/iphone-look.svg?variant=secondary&amp;size=xs&amp;logo=false&amp;mode=light" alt="license"></picture></a>
  </p>
  <p>
    <a href="docs/method.md">how it works</a> ·
    <a href="https://github.com/Microck/iphone-look/releases/latest">releases</a> ·
    <a href="CREDITS.md">credits</a>
  </p>
</div>

![three renders, each shown plain on the left and with the iphone look on the right](docs/images/examples.jpg)

each pair is one render at the same exposure. plain srgb on the left, iphone look on the right.

iphones merge several frames, brighten shadows, hold back skies and sharpen hard. this copies the result of those steps, with settings fitted to real iphone 15 pro max photos.

**this is not apple's method.** apple's processing is closed, and none of its code is in here. i compared raw photos with the finished pictures the phone made from them and fitted my own steps to match. it gets close, not identical. [the test scores and known misses](docs/method.md#how-close-it-gets) are in the docs. not affiliated with apple.

## blender add-on

download the zip for your system. you need blender 4.5 or later.

| system | download |
| --- | --- |
| windows (x64) | [iphone_look-0.1.1-windows_x64.zip](https://github.com/Microck/iphone-look/releases/download/v0.1.1/iphone_look-0.1.1-windows_x64.zip) |
| macos 15+ (apple silicon) | [iphone_look-0.1.1-macos_arm64.zip](https://github.com/Microck/iphone-look/releases/download/v0.1.1/iphone_look-0.1.1-macos_arm64.zip) |
| linux (x64) | [iphone_look-0.1.1-linux_x64.zip](https://github.com/Microck/iphone-look/releases/download/v0.1.1/iphone_look-0.1.1-linux_x64.zip) |

1. **install it.** drag the zip into blender, or use edit > preferences > add-ons > install from disk.
2. **render an image**, then press `N` in the render window and open the **iPhone Look** tab.
3. **click Develop** and save the result with image > save as.

you can change a setting and click Develop again, it always starts from the original render. blender freezes while it works. a 12 MP render takes about 4 seconds on an m5 mac, and took about a minute on an older, busy server.

![the iPhone Look tab next to a finished photo in blender](docs/images/addon.png)

## command line

save your render as an openexr file and run it with [uv](https://docs.astral.sh/uv/):

```sh
uvx --from git+https://github.com/Microck/iphone-look iphone-look render.exr photo.jpg
```

| option | what it does |
| --- | --- |
| `--exposure 0.5` | brightens by half a stop. use a negative number to darken |
| `--no-auto-exposure` | keeps the render's own brightness |
| `--noise 0.4` | doubles the sensor noise (default is `0.2`) |
| `--no-deblur` | skips the correction for soft render edges |
| `--seed 1` | changes the noise pattern |

the exr has to use blender's default color space, linear rec.709.

## getting a convincing result

- **render at 3024 × 4032 or close.** the sharpening was fitted at that size.
- **skip blender's color grading and glare.** this starts from the raw light in the render.
- **use a phone's field of view**, like a 24 mm or 28 mm full-frame lens.

if you publish a comparison made with this, say the iphone side is simulated.

## python

```python
import iphone_look

photo = iphone_look.develop(render, exposure=0.5)  # linear rgb in, srgb from 0 to 1 out
```

## license

[gpl-3.0](LICENSE). the settings were fitted to cc by-sa 4.0 photos by christophe meneboeuf, see the [credits](CREDITS.md).
