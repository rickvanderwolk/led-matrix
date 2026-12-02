"""
Artworks, how they are judged, and the gallery the doodler keeps.

An artwork is two formulas: hue and bright. Before it is shown it is drawn off screen at a few
moments of its life and measured: not too dark or bright, not flat, smooth rather than noise,
moving but not flickering. That gives a score from 0 to 10.
"""

import json
import math
import os

import formula

SATURATION = 0.9
HUE_ROUND = 10  # hue 0 is red, about 3 green, 6 blue, 10 red again: so hue = y is a rainbow

# The pixel grid with each pixel's centre distance and angle
GRID = []
for _y in range(8):
    for _x in range(8):
        GRID.append((_x, _y, math.hypot(_x - 3.5, _y - 3.5), math.atan2(_y - 3.5, _x - 3.5)))


class Artwork:
    def __init__(self, hue, bright, number=None, parent=None, score=None, family=None):
        self.hue_tree = formula.parse(hue) if isinstance(hue, str) else hue
        self.bright_tree = formula.parse(bright) if isinstance(bright, str) else bright
        self.hue = formula.text(self.hue_tree)
        self.bright = formula.text(self.bright_tree)
        self._hue = formula.compile_tree(self.hue_tree)
        self._bright = formula.compile_tree(self.bright_tree)
        self.number = number
        self.parent = parent
        self.score = score
        self.family = family  # the number of the first work in its line of variations

    def pixels(self, t):
        """(hue, brightness) per pixel at t seconds, both 0-1. The hue formula goes round once every 10."""
        hue_of, bright_of = self._hue, self._bright
        out = []
        for x, y, d, a in GRID:
            try:
                h = hue_of(x, y, d, a, t) / HUE_ROUND % 1.0
                v = bright_of(x, y, d, a, t)
            except (ArithmeticError, ValueError):
                h, v = 0.0, 0.0
            out.append((h, 0.0 if v < 0 else 1.0 if v > 1 else v))
        return out

    def to_dict(self):
        return {"number": self.number, "parent": self.parent, "family": self.family, "score": self.score,
                "hue": self.hue, "bright": self.bright}

    @classmethod
    def from_dict(cls, data):
        return cls(data["hue"], data["bright"], data.get("number"), data.get("parent"), data.get("score"),
                   data.get("family"))

    def __str__(self):
        return f"hue = {self.hue}   bright = {self.bright}"


def _band(value, low, high, soft):
    """1 inside [low, high], falling off to 0 outside it (over soft above, over low/2 below)."""
    if value < low:
        return max(0.0, 1 - (low - value) / min(soft, low / 2))
    if value > high:
        return max(0.0, 1 - (value - high) / soft)
    return 1.0


def _hue_gap(p, q):
    gap = abs(p - q)
    return min(gap, 1 - gap)


PAIRS = [(k, k + 1) for k in range(64) if k % 8 != 7] + [(k, k + 8) for k in range(56)]


def judge(artwork, duration=90, samples=8):
    """A score from 0 to 10, from how the artwork looks over its life. Still artworks score 0."""
    if not (formula.uses(artwork.hue_tree, "t") or formula.uses(artwork.bright_tree, "t")):
        return 0.0
    coverage = contrast = smooth = calm = motion = hue_spread = 0.0
    dt = 0.1
    for i in range(samples):
        t = duration * i / (samples - 1)
        now, soon = artwork.pixels(t), artwork.pixels(t + dt)
        v = [p[1] for p in now]
        mean = sum(v) / 64
        std = math.sqrt(sum((b - mean) ** 2 for b in v) / 64)
        coverage += _band(mean, 0.15, 0.6, 0.15)
        contrast += _band(std, 0.15, 0.5, 0.1)
        # Shapes: neighbours closer to each other than random pixels are
        neighbour = sum(abs(v[j] - v[k]) for j, k in PAIRS) / len(PAIRS)
        smooth += _band(neighbour / (std + 1e-6), 0, 0.8, 0.5) if std > 0.02 else 0
        # Colour without confetti: lit neighbours of a similar hue
        lit_pairs = [(j, k) for j, k in PAIRS if v[j] > 0.15 and v[k] > 0.15]
        if lit_pairs:
            calm += _band(sum(_hue_gap(now[j][0], now[k][0]) for j, k in lit_pairs) / len(lit_pairs), 0, 0.08, 0.15)
        # Motion per tenth of a second: shapes that move count more than colours that cycle
        bright_change = sum(abs(p[1] - q[1]) for p, q in zip(now, soon)) / 64
        hue_change = sum(_hue_gap(p[0], q[0]) * p[1] for p, q in zip(now, soon)) / 64
        motion += 0.75 * _band(bright_change, 0.01, 0.15, 0.1) + 0.25 * _band(hue_change, 0.003, 0.03, 0.03)
        # Colour: the spread of hue over lit pixels (circular)
        lit = [p for p in now if p[1] > 0.1]
        if lit:
            cx = sum(math.cos(p[0] * math.tau) for p in lit) / len(lit)
            cy = sum(math.sin(p[0] * math.tau) for p in lit) / len(lit)
            hue_spread += _band(1 - math.hypot(cx, cy), 0.05, 0.5, 0.3)
    coverage, contrast, smooth, calm, motion, hue_spread = (
        m / samples for m in (coverage, contrast, smooth, calm, motion, hue_spread))
    # Multiplied, not added: a dark, flat, noisy or still artwork fails however well it does otherwise
    # Simple formulas win from long ones that look alike: they are calmer and easier to vary
    simple = _band(formula.size(artwork.hue_tree) + formula.size(artwork.bright_tree), 0, 16, 40)
    score = (10 * coverage * contrast ** 0.7 * motion * smooth ** 0.7 * (0.2 + 0.8 * calm)
             * (0.7 + 0.3 * hue_spread) * (0.5 + 0.5 * simple))
    return round(score, 1)


def fingerprint(artwork, duration=90):
    """What the artwork looks like at a few moments, to compare it with others."""
    return [artwork.pixels(duration * k / 5) for k in range(6)]


def difference(one, other):
    """0 for two artworks that look the same, towards 1 for two that look nothing alike."""
    total = 0.0
    for now, then in zip(one, other):
        total += sum(abs(p[1] - q[1]) + _hue_gap(p[0], q[0]) * 2 * min(p[1], q[1]) for p, q in zip(now, then)) / 64
    return min(1.0, total / len(one))


def novelty(artwork, recent, duration=90):
    """1 when the artwork looks unlike all recent ones, down to 0 for a near copy."""
    if not recent:
        return 1.0
    mine = fingerprint(artwork, duration)
    return min(_band(difference(mine, other), 0.3, 1, 1) for other in recent)


class Gallery:
    """The best artworks so far, kept in a JSON file next to the config."""

    def __init__(self, path, size=24, per_family=3):
        self.path = path
        self.size = size
        self.per_family = per_family  # so one line of variations cannot take over the gallery
        self.works = []
        self.made = 0
        try:
            with open(path) as f:
                data = json.load(f)
            self.made = int(data.get("made", 0))
            for item in data.get("works", []):
                try:
                    self.works.append(Artwork.from_dict(item))
                except (formula.FormulaError, KeyError, TypeError):
                    continue  # one bad entry should not cost the rest
        except (OSError, ValueError, AttributeError) as e:
            if os.path.exists(path):
                print(f"Could not read {path} ({e}); starting a new gallery")

    def next_number(self):
        self.made += 1
        return self.made

    def add(self, artwork):
        self.works.append(artwork)
        self.works.sort(key=lambda w: -(w.score or 0))
        kept, count = [], {}
        for work in self.works:
            family = work.family or work.number
            if count.get(family, 0) < self.per_family:
                count[family] = count.get(family, 0) + 1
                kept.append(work)
        self.works = kept[:self.size]
        self.save()

    def save(self):
        """Write to a temporary file first, so a power cut leaves the old or the new gallery."""
        temporary = self.path + ".tmp"
        try:
            with open(temporary, "w") as f:
                json.dump({"made": self.made, "works": [w.to_dict() for w in self.works]}, f, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, self.path)
        except OSError as e:
            print(f"Could not write {self.path}: {e}")
