#!/usr/bin/env python3
"""
Doodler: keeps making new moving artworks on the 64 lights.

Every artwork is two small formulas (see formula.py): one for the hue and one for the
brightness of each pixel, over time. It makes a new one while the current one is
shown, judges it off screen (art.py) and keeps the best in a gallery. New works are often
variations on the best of the gallery, so over days the gallery drifts towards a style.

For now the formulas come from chance and small mutations; a language model that
writes them is the next step.
"""

import os
import queue
import random
import sys
import threading
import time

from core import Matrix, hsv, mix
from core import config as core_config

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # the mode's own modules
import art  # noqa: E402
import formula  # noqa: E402

matrix = Matrix()
settings = matrix.settings

FPS = settings.get("fps", 20)
DURATION = settings.get("duration", 90)  # seconds an artwork is shown
FADE = settings.get("fade", 5)  # seconds of crossfade between two artworks
TRIES = settings.get("tries", 40)  # candidates judged per artwork; the best one is shown
VARIATION = settings.get("variation", 0.6)  # chance a new work is a variation on one in the gallery
RECENT = 6  # a new work should look unlike the last six
FAMILY_GAP = 2  # and mostly come from another line of variations than the last two
GALLERY_PATH = os.path.join(os.path.dirname(os.path.abspath(core_config.path())), "doodler.gallery.json")

gallery = art.Gallery(GALLERY_PATH)
rng = random.Random()
ready = queue.Queue(maxsize=1)


def candidate():
    """A new artwork: a variation on a gallery work, or something new."""
    if gallery.works and rng.random() < VARIATION:
        weights = [max(0.1, w.score or 0) for w in gallery.works]
        parent = rng.choices(gallery.works, weights)[0]
        hue, bright = parent.hue_tree, parent.bright_tree
        roll = rng.random()
        if roll < 0.45:
            hue = formula.mutate(hue, rng)
        elif roll < 0.9:
            bright = formula.mutate(bright, rng)
        else:
            hue, bright = formula.mutate(hue, rng), formula.mutate(bright, rng)
        return art.Artwork(hue, bright, parent=parent.number, family=parent.family or parent.number)
    # A base colour of its own, as part of the formula: sin and cos alone stay close to red
    hue = ("op", "+", formula.random_tree(rng, rng.choice((2, 3, 3))), ("num", round(rng.uniform(0, 10), 1)))
    return art.Artwork(hue, formula.random_bright(rng))


def brain():
    recent = []  # fingerprints of the last works, so the next one is something else
    recent_families = []  # and lines of variations: one line should not fill the evening
    while True:
        best, best_value = None, -1
        for _ in range(TRIES):
            try:
                work = candidate()
            except formula.FormulaError:
                continue
            work.score = art.judge(work, DURATION)
            # The score says how good it is; the choice also asks how new it is
            value = work.score * (0.2 + 0.8 * art.novelty(work, recent, DURATION)) if work.score else 0
            if work.family is not None and work.family in recent_families:
                value *= 0.4
            if value > best_value:
                best, best_value = work, value
            time.sleep(0.01)  # leave the drawing room on a single-core Pi
        if best is not None:
            best.number = gallery.next_number()
            best.family = best.family or best.number
            recent = (recent + [art.fingerprint(best, DURATION)])[-RECENT:]
            recent_families = (recent_families + [best.family])[-FAMILY_GAP:]
            ready.put(best)  # waits until the current artwork makes room


threading.Thread(target=brain, name="doodler-brain", daemon=True).start()


def colors(work, t):
    return [hsv(h, art.SATURATION, v) for h, v in work.pixels(t)]


current = previous = None
started = previous_started = 0.0
print(f"Doodler: gallery in {GALLERY_PATH} ({len(gallery.works)} works)")

for frame in matrix.frames(fps=FPS):
    now = time.monotonic()

    if current is None or (now - started >= DURATION and not ready.empty()):
        try:
            work = ready.get_nowait()
        except queue.Empty:
            continue  # the first artwork is still being made
        origin = f" (after #{work.parent})" if work.parent else ""
        print(f"#{work.number}{origin} score {work.score}: {work}")
        gallery.add(work)
        previous, previous_started = current, started
        current, started = work, now

    pixels = colors(current, now - started)
    fade = (now - started) / FADE if FADE else 1
    if previous is not None and fade < 1:
        old = colors(previous, now - previous_started)
        pixels = [mix(o, p, fade) for o, p in zip(old, pixels)]
    for i, color in enumerate(pixels):
        matrix[i] = color
