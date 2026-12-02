# doodler

Keeps making new moving artworks on the 64 lights, and keeps the best ones.

Every artwork is two small formulas, one for the colour and one for the brightness of each pixel, over time:

```
hue    = x + t * 0.5
bright = abs(sin(d - t * 2))
```

While one artwork is shown, the next is made: 40 candidates are drawn off screen and scored, and the best one fades in after the current one. Most new works are variations on works from the gallery, so the gallery slowly drifts towards a style of its own.

For now the formulas come from chance and small mutations. A small language model writing them (through a grammar, so the output is always a valid formula) is the next step.

## The formulas

| | |
|---|---|
| `x`, `y` | position, 0-7 |
| `d` | distance to the centre, 0-5 |
| `a` | angle around the centre, -3.14 to 3.14 |
| `t` | seconds since the artwork started |
| `sin` `cos` `abs` | one argument |
| `mod` `min` `max` | two arguments |
| `noise` | three arguments: smooth random values, -1 to 1 |
| `+ - * /` | division by zero gives 0 |

`hue` goes round the colours once every 10 (0 red, about 3 green, 6 blue, 10 red again), so `hue = y` gives a rainbow from top to bottom. `bright` is clipped to 0-1. Formulas are parsed into a tree and only ever run as these building blocks.

## The score

From 0 to 10, measured at a few moments of the artwork's life: not too dark or too bright, enough contrast, shapes rather than noise, neighbouring pixels of similar colour, and movement that is neither still nor flickering. The parts are multiplied, so an artwork that is still, dark or noisy scores close to 0 however well it does otherwise.

## The gallery

The best 24 works are saved in `doodler.gallery.json` next to `config.json`, with their score and the number of the work they are a variation of. The log shows every work as it starts, for example `#7 (after #5) score 5.8: hue = ...`.

## Settings

In `mode_settings` → `doodler`:

| Setting | Default | |
|---|---|---|
| `duration` | 90 | seconds an artwork is shown |
| `fade` | 5 | seconds of crossfade between artworks |
| `tries` | 40 | candidates scored per artwork |
| `variation` | 0.6 | chance a new work is a variation on one from the gallery |
| `fps` | 20 | frames per second |
