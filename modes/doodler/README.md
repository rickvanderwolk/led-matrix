# doodler

Keeps making new moving artworks on the 64 lights, and keeps the best ones.

Every artwork is two small formulas, one for the colour and one for the brightness of each pixel, over time:

```
hue    = x + t * 0.5
bright = abs(sin(d - t * 2))
```

While one artwork is shown, the next is made: 40 candidates are drawn off screen and scored, and the best one fades in after the current one. Most new works are variations on works from the gallery; every fifth work is only new ideas, so new families keep coming. The next work should also look unlike the last few, and come from another family than the last two.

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

From 0 to 10, measured at a few moments of the artwork's life. Three parts, multiplied:

- **Quality**, the same for every doodler: it moves (but does not flicker), is not dark or flat, shows shapes rather than noise, and neighbouring pixels have similar colours.
- **Taste**: how close the artwork comes to what this doodler likes now: how bright, how fast, how many colours, big or fine shapes, and a favourite colour. Every doodler starts with a random taste, and the taste drifts a little with every artwork, so it goes through periods and two doodlers grow apart.
- **Simplicity**: short formulas win from long ones.

## The gallery

`doodler.gallery.json` next to `config.json` holds the taste and the best 24 works (at most 3 per family), with the number of the work each is a variation of. Works are ranked by their score under the current taste and lose a little with age (half after about 170 works), so old favourites make room when the taste moves on. Delete the file to start a new doodler.

The log shows every work as it starts, for example `#7 (after #5) score 5.8: hue = ...`, and the taste every 20 works.

## Settings

In `mode_settings` → `doodler`:

| Setting | Default | |
|---|---|---|
| `duration` | 90 | seconds an artwork is shown |
| `fade` | 5 | seconds of crossfade between artworks |
| `tries` | 40 | candidates scored per artwork |
| `variation` | 0.6 | chance a new work is a variation on one from the gallery |
| `fps` | 20 | frames per second |
