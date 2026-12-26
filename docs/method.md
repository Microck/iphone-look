# How it works

## The steps

1. **Exposure.** The average log brightness of the render moves to where 22 real phone photos sit, 0.55 stops below 18% grey.
2. **Burst.** An invented Bayer sensor samples the render eight times, four frames at normal exposure and four at a quarter of it. Each frame gets shot noise, read noise and 14-bit rounding. The frames shift by a pixel so that every pixel sees every colour. Merging them recovers highlights up to 3.5 stops above display white.
3. **Colour noise.** A filter smooths colour in areas that vary no more than the noise would. It leaves brightness alone.
4. **Tone and colour.** A network with 12 hidden units picks each pixel's lightness from its own brightness and colour and from eight measures of the light around it. A linear fit in Oklab picks the colour.
5. **Edges.** Four passes undo some of a render's softness, with limits around strong edges.
6. **Fine contrast.** Luma splits into five bands of detail. The gain on each one depends on the texture and brightness nearby.

Step 4 matters most. No single tone curve fits, because phones brighten a shadow in a sunny scene more than the same shadow in a dim one. On the calibration photos, a single curve missed by about 24 levels out of 255. Adding the surroundings brought that to about 17, before I fixed a two-stop mismatch between 12 MP and 48 MP files.

## Where the numbers come from

A ProRAW file holds linear light and also the phone's own finished JPEG of the same shot. `calibrate/fit.py` learns to get from one to the other. The 247 numbers in `iphone_look/calibration.json` come from 14 iPhone 15 Pro Max photos taken by [Christophe Meneboeuf](https://www.xtof.info/iPhone-15-pro-for-serious-photography.html).

Steps 1, 2, 3 and 5 are not learned from the photos' pixels. ProRAW is already merged and has its colours filled in, so it cannot show what the sensor saw.

## How close it gets

I kept eight more photos from the same photographer out of the fit. Scores are the mean absolute error on a 0 to 255 scale, so lower is better.

| Test on the eight photos | Error |
|---|---:|
| RGB at 1008 pixels, against the preview in the same file | 12.90 |
| RGB at 12 MP, against the preview in the same file | 12.56 |
| Fine detail at 12 MP, against the preview in the same file | 3.14 |
| RGB at 1008 pixels, against a separate HEIC of the same scene | 16.61 |

For scale, those previews and HEICs differ from each other by 11.71. They were taken seconds apart.

I had tried an earlier version on the same eight photos, so they are not perfectly fresh. One new photo, from an iPhone 14 Pro and another photographer, scored 19.42 at 12 MP and came out too dark.

## Known misses

- Fine texture can look oversharpened, petals and foliage above all. On a single-frame RAW of a hydrangea, the result had more fine contrast than the phone's version.
- The fit saw one phone model, one photographer and only a few night scenes.
- It does not recognise faces, skies or food. Phones do, and treat them differently.
- The edge correction was tuned on three renders. Turn it off if your render is already crisp.
- The sharpening works in pixels and was fitted at 12 MP. Smaller renders get a heavier look than a phone photo shrunk to the same size.
- The output is standard dynamic range. I left out an HDR version because it came out about 0.28 stops too bright.

## Fit it to another phone

You need ProRAW files from that phone and a Mac to decode them.

```sh
swiftc -O calibrate/decode.swift -o decode
./decode pairs/train photos/*.dng
./decode pairs/test other-photos/*.dng
uv run python calibrate/fit.py pairs/train --test pairs/test --out iphone_look/calibration.json
uv run pytest
```

Fitting the original 14 photos again gives slightly different network weights, because the optimiser is sensitive to rounding. The score stays the same, 12.89 against 12.90.

Use photos from many days and keep whole days out for testing. Pictures from one outing look alike, and splitting them across both folders makes the scores too good. The test suite checks that brighter light never comes out darker, which would show as bands in a sky.
