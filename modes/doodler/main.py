#!/usr/bin/env python3
"""
Doodler: keeps making new moving artworks on the 64 lights.

Every artwork is made in one of three media (media.py): a field (a formula per pixel), a
growth (a rule from each pixel's neighbours) or particles (points moved by formulas), with a
palette, a lens, trails and an arc over its life. It makes a new one while the current one is
shown, judges it off screen under its own taste (art.py, studio.py) and keeps the best in a
gallery. New works are often variations on the best of the gallery. The taste drifts with every
artwork, so the doodler goes through periods, and two doodlers grow apart.

For now the formulas come from chance and small mutations; a language model that
writes them is the next step.
"""

import json
import multiprocessing
import os
import queue
import random
import sys
import time

from core import Matrix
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

# The brain judges in a process of its own (see studio.work_forever). Fork where there is fork
# (the Pi): other ways of starting would run this file again in the new process.
context = multiprocessing.get_context("fork" if sys.platform.startswith("linux") else "spawn")
ready = context.Queue(maxsize=1)


def start_brain():
    process = context.Process(target=studio.work_forever, name="doodler-brain", daemon=True,
                              args=(GALLERY_PATH, DURATION, settings.get("tries", 40),
                                    settings.get("variation", 0.6), ready))
    process.start()
    return process


brain = start_brain()


def to_leds(pixels):
    return [(int(r * 255), int(g * 255), int(b * 255)) for r, g, b in pixels]


def from_gallery():
    """A work from the gallery to open with, so the lights are on while the first new one is made."""
    try:
        with open(GALLERY_PATH) as f:
            return art.Artwork.from_dict(random.choice(json.load(f)["works"]))
    except Exception:  # no gallery yet, or one the brain will report on; wait for the first new work
        return None


current = previous = None  # runs: an artwork being drawn
started = previous_started = 0.0
opening = from_gallery()
if opening is not None:
    print(f"Opening with #{opening.number} from the gallery: {opening}")
    current, started = opening.run(DURATION), time.monotonic()

for frame in matrix.frames(fps=FPS):
    now = time.monotonic()

    data = None
    if current is None or now - started >= DURATION:
        try:
            data, taste = ready.get_nowait()
        except queue.Empty:
            if not brain.is_alive():  # it crashed (the error is in the log): start a new one
                print("Doodler brain stopped; starting it again")
                brain = start_brain()
    if data is not None:
        work = art.Artwork.from_dict(data)
        origin = f" (after #{work.parent})" if work.parent else ""
        print(f"#{work.number}{origin} score {work.score}: {work}")
        if work.number % 20 == 1:
            print(f"Taste now: {taste}")
        # A growth starts from what was on the matrix, so one work grows out of the last
        start = current.light() if current is not None and work.medium == "growth" else None
        previous, previous_started = current, started
        current, started = work.run(DURATION, start), now
    if current is None:
        continue  # the first artwork is still being made

    pixels = current.frame(now - started)
    fade = (now - started) / FADE if FADE else 1
    if previous is not None and fade < 1:
        old = previous.frame(now - previous_started)
        pixels = [(o[0] + (p[0] - o[0]) * fade, o[1] + (p[1] - o[1]) * fade, o[2] + (p[2] - o[2]) * fade)
                  for o, p in zip(old, pixels)]
    for i, color in enumerate(to_leds(pixels)):
        matrix[i] = color
