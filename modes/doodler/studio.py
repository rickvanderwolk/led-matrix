"""
The doodler at work: makes candidates, judges them under its taste and picks the next artwork.

Kept apart from main.py so it runs without LEDs (tests, simulations).
"""

import os
import queue
import random
import time

import art
import formula
import media


class Studio:
    def __init__(self, gallery, rng=None, tries=40, variation=0.6, recent=6, family_gap=2, explore_every=5):
        self.gallery = gallery
        self.rng = rng or random.Random()
        self.tries = tries  # candidates judged per artwork; the best one is shown
        self.variation = variation  # chance a candidate is a variation on a gallery work
        self.recent_size = recent  # a new work should look unlike the last few
        self.family_gap = family_gap  # and mostly come from another line of variations
        self.explore_every = explore_every  # every so many works only new ideas, so new families keep coming
        self.recent = []
        self.recent_families = []

    def candidate(self, explore=False):
        """A new artwork: a variation on a gallery work, a cross of two, or something new."""
        rng, works = self.rng, self.gallery.works
        if works and not explore and rng.random() < self.variation:
            weights = [max(0.1, self.gallery.standing(w)) for w in works]
            parent = rng.choices(works, weights)[0]
            others = [w for w in works if (w.family or w.number) != (parent.family or parent.number)]
            if others and rng.random() < 0.2:
                genes = media.cross_genes(parent.genes, rng.choice(others).genes, rng)
            else:
                genes = media.mutate_genes(parent.genes, rng)
            return art.Artwork(genes, parent=parent.number, family=parent.family or parent.number)
        medium = rng.choices(media.MEDIA, self.gallery.taste.media_weights())[0]
        return art.Artwork(media.random_genes(rng, medium))

    def make(self, pause=None, budget=None):
        """The next artwork: numbered, in the gallery, and the taste moved on a little.

        Judges up to `tries` candidates, or fewer when `budget` seconds run out (a slow Pi)."""
        best, best_value = None, -1.0
        gallery = self.gallery
        explore = self.explore_every and (gallery.made + 1) % self.explore_every == 0
        started = time.monotonic()
        for attempt in range(self.tries):
            if budget and attempt >= 5 and time.monotonic() - started > budget:
                break
            try:
                work = self.candidate(explore)
            except formula.FormulaError:
                continue
            work.score = art.judge(work, gallery.taste, gallery.duration)
            # The score says how good it is; the choice also asks how new it is
            value = work.score * (0.2 + 0.8 * art.novelty(work, self.recent, gallery.duration)) if work.score else 0
            if work.family is not None and work.family in self.recent_families:
                value *= 0.4
            if value > best_value:
                best, best_value = work, value
            if pause:
                pause()
        if best is None:
            return None
        best.number = gallery.next_number()
        best.family = best.family or best.number
        self.recent = (self.recent + [art.fingerprint(best, gallery.duration)])[-self.recent_size:]
        self.recent_families = (self.recent_families + [best.family])[-self.family_gap:]
        gallery.taste.drift(self.rng)
        gallery.add(best)
        return best


def work_forever(path, duration, tries, variation, out):
    """The doodler in a process of its own: makes artworks and hands them over through out.

    Runs apart from the drawing, at a lower priority, so judging never makes the animation
    stutter (a thread would share Python's lock with the drawing)."""
    try:
        os.nice(10)
    except (AttributeError, OSError):
        pass
    parent = os.getppid()

    def check_parent():  # stop when the drawing process is gone, also when it was killed hard
        if os.getppid() != parent:
            os._exit(0)

    gallery = art.Gallery(path, duration=duration)
    doodler = Studio(gallery, random.Random(), tries=tries, variation=variation)
    print(f"Doodler: gallery in {path} ({len(gallery.works)} works)", flush=True)
    hurry = not gallery.works  # nothing to show yet: the first work should be there in seconds
    while True:
        # Judge for at most about half the showing time, so a slow Pi is ready in time
        work = doodler.make(pause=check_parent, budget=0.1 if hurry else duration * 0.5)
        hurry = False
        while work is not None:  # wait until the current artwork makes room
            try:
                out.put((work.to_dict(), gallery.taste.describe()), timeout=5)
                break
            except queue.Full:
                check_parent()
