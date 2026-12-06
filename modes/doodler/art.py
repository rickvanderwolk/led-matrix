"""
Artworks, how they are judged, the doodler's taste and the gallery it keeps.

An artwork is a set of genes (media.py): a medium with its formulas, and a palette, lens, trail
and act. Before it is shown it is drawn off screen at a few moments of its life and measured
(measure). The score has three parts:

- quality: what any artwork needs on 8x8: it moves, is not dark or flat, shows shapes rather
  than noise, and neighbouring pixels have similar colours. Fixed.
- taste: how close it comes to what this doodler likes now: how bright, how fast, how many
  colours, how fine, a favourite colour, a favourite medium and how much trail. Every doodler
  starts with its own taste, and the taste drifts a little with every artwork, so it goes
  through periods.
- simplicity: short formulas win from long ones that look alike.

In the gallery, works are ranked by their score under the current taste and lose a little
with age, so old favourites make room when the taste moves on.
"""

import colorsys
import json
import math
import os
import random

import formula
import media

AGEING = 0.996  # a gallery work's rank per artwork made since: half after about 170 works

PAIRS = [(k, k + 1) for k in range(64) if k % 8 != 7] + [(k, k + 8) for k in range(56)]


class Artwork:
    def __init__(self, genes, number=None, parent=None, score=None, family=None):
        medium = genes.get("medium")
        if medium not in media.SLOTS or set(genes.get("formulas", {})) != set(media.SLOTS[medium]):
            raise formula.FormulaError(f"not an artwork: {medium!r}")
        if medium == "growth" and not formula.uses(formula.parse(genes["formulas"]["rule"]), "n"):
            raise formula.FormulaError("a growth rule needs its neighbours (n)")  # or it is just a field
        self.genes = genes
        self.compiled = {}
        for slot, text in genes["formulas"].items():
            tree = formula.parse(text)  # also refuses formulas that are too long
            self.compiled[slot] = formula.compile_tree(tree, media.SLOTS[medium][slot])
        self.number = number
        self.parent = parent
        self.score = score
        self.family = family  # the number of the first work in its line of variations
        self.measures = None  # filled by measure(), kept to rescore under a new taste

    @property
    def medium(self):
        return self.genes["medium"]

    def run(self, duration=90, start=None):
        """A fresh drawing of the artwork: ask its frames in order of time."""
        return media.Run(self.genes, self.compiled, duration, start)

    def to_dict(self):
        return dict(self.genes, number=self.number, parent=self.parent, family=self.family, score=self.score)

    @classmethod
    def from_dict(cls, data):
        if "medium" not in data:  # a gallery from before media: a field with a hue and a bright formula
            data = dict(data, medium="field", formulas={"hue": data["hue"], "bright": data["bright"]},
                        palette=None, lens=["none", 0], trail=0.0, act=["steady", 0], count=0, seed=0)
        genes = {key: data[key] for key in ("medium", "formulas", "palette", "lens", "trail", "act", "count", "seed")}
        return cls(genes, data.get("number"), data.get("parent"), data.get("score"), data.get("family"))

    def __str__(self):
        g = self.genes
        parts = [g["medium"]] + [f"{slot} = {text}" for slot, text in g["formulas"].items()]
        style = []
        if g["palette"]:
            style.append("palette " + "/".join(f"{h:.2f}" for h, _ in g["palette"]))
        if g["lens"][0] != "none":
            style.append(f"lens {g['lens'][0]} {g['lens'][1]:g}")
        if g["trail"]:
            style.append(f"trail {g['trail']:g}")
        if g["act"][0] != "steady":
            style.append(f"act {g['act'][0]}")
        if g["medium"] == "particles":
            style.append(f"{g['count']} particles")
        return "   ".join(parts) + ("   [" + ", ".join(style) + "]" if style else "")


def hue_and_light(pixels):
    """(hue, light) per pixel from (r, g, b) colours."""
    out = []
    for r, g, b in pixels:
        h, _, v = colorsys.rgb_to_hsv(r, g, b)
        out.append((h, v))
    return out


def _band(value, low, high, soft):
    """1 inside [low, high], falling off to 0 outside it (over soft above, over low/2 below)."""
    if value < low:
        return max(0.0, 1 - (low - value) / min(soft, low / 2)) if low > 0 else 1.0
    if value > high:
        return max(0.0, 1 - (value - high) / soft)
    return 1.0


def _hue_gap(p, q):
    gap = abs(p - q)
    return min(gap, 1 - gap)


def measure(artwork, duration=90, samples=8):
    """What the artwork looks like over its life, as averages. Kept on the artwork."""
    if artwork.measures is not None:
        return artwork.measures
    totals = dict(bright=0.0, contrast=0.0, grain=0.0, calm=0.0, speed=0.0, hue_speed=0.0,
                  spread=0.0, hue_x=0.0, hue_y=0.0)
    run = artwork.run(duration)
    for i in range(samples):
        t = duration * i / (samples - 1)
        for lead in (0.6, 0.4, 0.2):  # a few frames before, so trails are there as they would be
            if t - lead > (run.last_t if run.last_t is not None else -1):
                run.frame(t - lead)
        now = hue_and_light(run.frame(t))
        soon = hue_and_light(run.frame(t + 0.1))
        v = [p[1] for p in now]
        mean = sum(v) / 64
        std = math.sqrt(sum((b - mean) ** 2 for b in v) / 64)
        totals["bright"] += mean
        totals["contrast"] += std
        # Grain: how different neighbours are compared to pixels in general (low: big shapes)
        neighbour = sum(abs(v[j] - v[k]) for j, k in PAIRS) / len(PAIRS)
        totals["grain"] += neighbour / std if std > 0.02 else 1.5
        # Calm colour: lit neighbours of a similar hue (no confetti)
        lit_pairs = [(j, k) for j, k in PAIRS if v[j] > 0.15 and v[k] > 0.15]
        if lit_pairs:
            gap = sum(_hue_gap(now[j][0], now[k][0]) for j, k in lit_pairs) / len(lit_pairs)
            totals["calm"] += _band(gap, 0, 0.08, 0.15)
        # Speed per tenth of a second
        totals["speed"] += sum(abs(p[1] - q[1]) for p, q in zip(now, soon)) / 64
        totals["hue_speed"] += sum(_hue_gap(p[0], q[0]) * p[1] for p, q in zip(now, soon)) / 64
        # Colour: the spread of hue over lit pixels and its main hue (weighted by light)
        lit = [p for p in now if p[1] > 0.1]
        if lit:
            cx = sum(math.cos(p[0] * math.tau) for p in lit) / len(lit)
            cy = sum(math.sin(p[0] * math.tau) for p in lit) / len(lit)
            totals["spread"] += 1 - math.hypot(cx, cy)
            totals["hue_x"] += cx
            totals["hue_y"] += cy
    m = {key: value / samples for key, value in totals.items()}
    m["hue"] = math.atan2(m["hue_y"], m["hue_x"]) / math.tau % 1.0
    m["focus"] = min(1.0, math.hypot(m["hue_x"], m["hue_y"]))  # 1: one colour, 0: all colours
    sizes = [formula.size(formula.parse(text)) for text in artwork.genes["formulas"].values()]
    m["size"] = sum(sizes) / len(sizes)
    artwork.measures = m
    return m


def quality(m):
    """0-1: what any artwork needs, whatever the taste. Multiplied, so one failure is enough."""
    motion = 0.75 * _band(m["speed"], 0.008, 0.2, 0.1) + 0.25 * _band(m["hue_speed"], 0.003, 0.05, 0.05)
    return (_band(m["bright"], 0.08, 0.8, 0.12) * _band(m["contrast"], 0.12, 0.6, 0.1) ** 0.7 * motion
            * _band(m["grain"], 0, 1.0, 0.4) ** 0.7 * (0.2 + 0.8 * m["calm"]))


class Taste:
    """What one doodler likes now. Each part drifts a little with every artwork it makes."""

    RANGES = {  # name: (lowest, highest, step per artwork)
        "bright": (0.15, 0.55, 0.008),  # mean brightness
        "speed": (0.015, 0.12, 0.002),  # brightness change per tenth of a second
        "colourful": (0.05, 0.6, 0.011),  # hue spread
        "grain": (0.3, 0.9, 0.012),  # big shapes (low) or fine ones (high)
        "hue": (0.0, 1.0, 0.01),  # favourite colour, wraps
        "trail": (0.0, 0.9, 0.02),  # how much trail it likes
        "field": (0.2, 1.0, 0.03),  # how much it likes each medium: also how often it tries it
        "growth": (0.2, 1.0, 0.03),
        "particles": (0.2, 1.0, 0.03),
    }

    def __init__(self, values=None, rng=None):
        rng = rng or random.Random()
        self.values = {name: rng.uniform(low, high) for name, (low, high, _) in self.RANGES.items()}
        for name, value in (values or {}).items():
            if name in self.values and isinstance(value, (int, float)):
                self.values[name] = float(value)

    def drift(self, rng):
        for name, (low, high, step) in self.RANGES.items():
            value = self.values[name] + rng.gauss(0, step)
            if name == "hue":
                value %= 1.0
            else:  # bounce off the ends of the range
                value = low + abs(value - low) if value < low else value
                value = high - abs(value - high) if value > high else value
            self.values[name] = value

    def likes(self, m, genes=None):
        """About 0.01 to 1: how close an artwork comes to this taste."""
        t = self.values
        close = [
            math.exp(-((m["bright"] - t["bright"]) / 0.12) ** 2),
            math.exp(-(math.log(max(m["speed"], 0.002) / t["speed"]) / 0.6) ** 2),
            math.exp(-((m["spread"] - t["colourful"]) / 0.15) ** 2),
            math.exp(-((m["grain"] - t["grain"]) / 0.2) ** 2),
        ]
        result = 1.0
        for c in close:
            result *= 0.4 + 0.6 * c
        # The favourite colour counts as much as the artwork has one main colour
        hue_close = math.exp(-(_hue_gap(m["hue"], t["hue"]) / 0.1) ** 2)
        result *= 1 - 0.5 * m["focus"] * (1 - hue_close)
        if genes:
            result *= 0.7 + 0.3 * math.exp(-((genes["trail"] - t["trail"]) / 0.3) ** 2)
            result *= t[genes["medium"]] / max(t[name] for name in media.MEDIA)
        return result

    def media_weights(self):
        return [self.values[name] for name in media.MEDIA]

    def describe(self):
        t = self.values
        names = ["red", "orange", "yellow", "green", "green", "cyan", "blue", "blue", "purple", "pink"]
        liked = max(media.MEDIA, key=lambda name: t[name])
        return (f"brightness {t['bright']:.2f}, speed {t['speed']:.3f}, colourful {t['colourful']:.2f}, "
                f"grain {t['grain']:.2f}, trail {t['trail']:.2f}, favourite {names[int(t['hue'] * 10) % 10]}, "
                f"mostly {liked}")


def judge(artwork, taste=None, duration=90):
    """A score from 0 to 10 under a taste (none: quality and simplicity only)."""
    m = measure(artwork, duration)
    simple = _band(m["size"], 0, 10, 15)
    likes = taste.likes(m, artwork.genes) if taste else 1.0
    return round(10 * quality(m) * likes * (0.3 + 0.7 * simple), 1)


def fingerprint(artwork, duration=90):
    """What the artwork looks like at a few moments, to compare it with others."""
    run = artwork.run(duration)
    return [run.frame(duration * k / 5) for k in range(6)]


def difference(one, other):
    """0 for two artworks that look the same, towards 1 for two that look nothing alike."""
    total = 0.0
    for now, then in zip(one, other):
        total += sum(abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) for p, q in zip(now, then)) / 64 / 1.5
    return min(1.0, total / len(one))


def novelty(artwork, recent, duration=90):
    """1 when the artwork looks unlike all recent ones, down to 0 for a near copy."""
    if not recent:
        return 1.0
    mine = fingerprint(artwork, duration)
    return min(_band(difference(mine, other), 0.3, 1, 1) for other in recent)


class Gallery:
    """The best artworks under the current taste, with the taste itself, in a JSON file."""

    def __init__(self, path, size=24, per_family=3, duration=90):
        self.path = path
        self.size = size
        self.per_family = per_family  # so one line of variations cannot take over the gallery
        self.duration = duration
        self.works = []
        self.made = 0
        taste = None
        try:
            with open(path) as f:
                data = json.load(f)
            self.made = int(data.get("made", 0))
            taste = data.get("taste") if isinstance(data.get("taste"), dict) else None
            for item in data.get("works", []):
                try:
                    self.works.append(Artwork.from_dict(item))
                except (formula.FormulaError, KeyError, TypeError):
                    continue  # one bad entry should not cost the rest
        except (OSError, ValueError, AttributeError) as e:
            if os.path.exists(path):
                print(f"Could not read {path} ({e}); starting a new gallery")
        self.taste = Taste(taste)
        self.rank()

    def next_number(self):
        self.made += 1
        return self.made

    def rank(self):
        """Score every work under the current taste, minus age; keep the best few per family."""
        for work in self.works:
            work.score = judge(work, self.taste, self.duration)
        self.works.sort(key=self.standing, reverse=True)
        kept, count = [], {}
        for work in self.works:
            family = work.family or work.number
            if count.get(family, 0) < self.per_family:
                count[family] = count.get(family, 0) + 1
                kept.append(work)
        self.works = kept[:self.size]

    def standing(self, work):
        return (work.score or 0) * AGEING ** max(0, self.made - (work.number or self.made))

    def add(self, artwork):
        self.works.append(artwork)
        self.rank()
        self.save()

    def save(self):
        """Write to a temporary file first, so a power cut leaves the old or the new gallery."""
        temporary = self.path + ".tmp"
        try:
            with open(temporary, "w") as f:
                json.dump({"made": self.made, "taste": self.taste.values,
                           "works": [w.to_dict() for w in self.works]}, f, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, self.path)
        except OSError as e:
            print(f"Could not write {self.path}: {e}")
