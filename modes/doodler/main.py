#!/usr/bin/env python3
"""
Doodler: keeps making new moving artworks on the 64 lights.

Every artwork is two small formulas (see formula.py): one for the hue and one for the
brightness of each pixel, over time. It makes a new one while the current one is
shown, judges it off screen under its own taste (art.py, studio.py) and keeps the best in a
gallery. New works are often variations on the best of the gallery. The taste drifts with every
artwork, so the doodler goes through periods, and two doodlers grow apart.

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
import studio  # noqa: E402

matrix = Matrix()
settings = matrix.settings

FPS = settings.get("fps", 20)
DURATION = settings.get("duration", 90)  # seconds an artwork is shown
FADE = settings.get("fade", 5)  # seconds of crossfade between two artworks
GALLERY_PATH = os.path.join(os.path.dirname(os.path.abspath(core_config.path())), "doodler.gallery.json")

gallery = art.Gallery(GALLERY_PATH, duration=DURATION)
doodler = studio.Studio(gallery, random.Random(), tries=settings.get("tries", 40),
                        variation=settings.get("variation", 0.6))
ready = queue.Queue(maxsize=1)


def brain():
    while True:
        work = doodler.make(pause=lambda: time.sleep(0.01))  # leave the drawing room on a single-core Pi
        if work is not None:
            ready.put((work, gallery.taste.describe()))  # waits until the current artwork makes room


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
            work, taste = ready.get_nowait()
        except queue.Empty:
            continue  # the first artwork is still being made
        origin = f" (after #{work.parent})" if work.parent else ""
        print(f"#{work.number}{origin} score {work.score}: {work}")
        if work.number % 20 == 1:
            print(f"Taste now: {taste}")
        previous, previous_started = current, started
        current, started = work, now

    pixels = colors(current, now - started)
    fade = (now - started) / FADE if FADE else 1
    if previous is not None and fade < 1:
        old = colors(previous, now - previous_started)
        pixels = [mix(o, p, fade) for o, p in zip(old, pixels)]
    for i, color in enumerate(pixels):
        matrix[i] = color
