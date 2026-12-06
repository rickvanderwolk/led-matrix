# doodler

Keeps making new moving artworks on the 64 lights, and keeps the best ones.

Every artwork is made in one of three media, each driven by small formulas:

| Medium | What the formulas say | Looks like |
|---|---|---|
| field | the colour and light of each pixel, from its position and time | waves, rings, spokes, clouds |
| growth | each pixel's next light, from its own light `v` and its neighbours' `n` | seeds that spread, crystals, ripples |
| particles | where a few points are, from their number `i` and time | orbits, swarms, figures |

```
field      hue = x + t * 0.5               bright = abs(sin(d - t * 2))
growth     hue = v * 3 + 5                 rule = mod(v + 0.02 + max(0, n - v * 0.8) * 1.1, 1)
particles  px = sin(t * 0.7 + i * 1.3) * 3 + 3.5    py = cos(t * 0.4 + i * 2) * 2 + 3.5
```

On top of that each artwork has a style:

- **palette**: all colours, or 2-4 chosen ones (analogous, complementary, pale, ...) the hue moves through
- **lens**: none, mirror, quad, kaleido(scope), rotate, zoom or swirl
- **trail**: how long light stays behind
- **act**: how it goes over its life: steady, rise, arc, breath, accelerate or slowdown

While one artwork is shown, the next is made: up to 40 candidates are drawn off screen and scored (for at most half the showing time, so a slow Pi stays in time), and the best one fades in after the current one. A growth starts from the last picture of the work before it. Most new works are variations on works from the gallery (one gene changed) or crosses of two (the formulas of one with style of another); every fifth work is only new ideas, so new families keep coming. The next work should also look unlike the last few, and come from another family than the last two.

The judging runs in a process of its own at a lower priority, so it does not make the animation stutter.

For now the formulas come from chance and small changes. A small language model writing them (through a grammar, so the output is always a valid formula) could be a next step.

## The formulas

| | |
|---|---|
| `x`, `y` | position, 0-7 |
| `d` | distance to the centre, 0-5 |
| `a` | angle around the centre, -3.14 to 3.14 |
| `t` | seconds since the artwork started |
| `v`, `n` | growth: a pixel's own light and its neighbours' average, 0-1 |
| `i` | particles: the number of the particle |
| `sin` `cos` `abs` | one argument |
| `mod` `min` `max` | two arguments |
| `noise` | three arguments: smooth random values, -1 to 1 |
| `+ - * /` | division by zero gives 0 |

`hue` goes round the colours (or the palette) once every 10, so `hue = y` gives a rainbow from top to bottom. Light is clipped to 0-1, particle positions bounce between the edges. Formulas are parsed into a tree and only ever run as these building blocks.

## The score

From 0 to 10, measured at a few moments of the artwork's life. Three parts, multiplied:

- **Quality**, the same for every doodler: it moves (but does not flicker), is not dark or flat, shows shapes rather than noise, and neighbouring pixels have similar colours.
- **Taste**: how close the artwork comes to what this doodler likes now: how bright, how fast, how many colours, big or fine shapes, a favourite colour, how much trail and which medium (which it then also tries more often). Every doodler starts with a random taste, and the taste drifts a little with every artwork, so it goes through periods and two doodlers grow apart.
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
| `tries` | 40 | candidates scored per artwork, at most |
| `variation` | 0.6 | chance a new work is a variation on one from the gallery |
| `fps` | 20 | frames per second |
