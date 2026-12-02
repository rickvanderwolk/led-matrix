"""
The doodler at work: makes candidates, judges them under its taste and picks the next artwork.

Kept apart from main.py so it runs without LEDs (tests, simulations).
"""

import random

import art
import formula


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
        """A new artwork: a variation on a gallery work, or something new."""
        rng, works = self.rng, self.gallery.works
        if works and not explore and rng.random() < self.variation:
            parent = rng.choices(works, [max(0.1, self.gallery.standing(w)) for w in works])[0]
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

    def make(self, pause=None):
        """The next artwork: numbered, in the gallery, and the taste moved on a little."""
        best, best_value = None, -1.0
        gallery = self.gallery
        explore = self.explore_every and (gallery.made + 1) % self.explore_every == 0
        for _ in range(self.tries):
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
