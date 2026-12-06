"""
What an artwork is made of, and how it is drawn frame by frame.

An artwork is a set of genes (a dict that goes into the gallery as JSON):

- medium: how the light is made
    field      a formula per pixel of position and time (hue, bright)
    growth     a rule: each pixel's next light from its own light v and its neighbours' n (hue, rule)
    particles  a few points whose positions are formulas of their number i and time (hue, px, py)
- formulas: one text per slot of the medium (see SLOTS for the variables each may use)
- palette: None (all colours, the hue goes round the rainbow) or 2-4 colours the hue moves through
- lens: how the picture is folded or moved: none, mirror, quad, kaleido, rotate, zoom, swirl
- trail: how much light stays behind after a tenth of a second (0: none, 0.9: long trails)
- act: how the artwork goes over its life: steady, rise, arc, breath, accelerate, slowdown
- count: particles; seed: the start of a growth

Run draws an artwork: frame(t) gives 64 (r, g, b) colours, 0-1, for t seconds into its life.
Growth and trails have memory, so frames must be asked for in order of time.
"""

import colorsys
import math
import random

import formula

FIELD = formula.FIELD
SLOTS = {
    "field": {"hue": FIELD, "bright": FIELD},
    "growth": {"hue": FIELD + ("v",), "rule": FIELD + ("n", "v")},
    "particles": {"hue": ("i", "t"), "px": ("i", "t"), "py": ("i", "t")},
}
MEDIA = tuple(SLOTS)
LENSES = ("none", "mirror", "quad", "kaleido", "rotate", "zoom", "swirl")
ACTS = ("steady", "rise", "arc", "breath", "accelerate", "slowdown")
HUE_ROUND = 10  # the hue formula goes round all colours (or the palette) once every 10
SATURATION = 0.9
GROWTH_RATE = 4  # growth steps per second

BASE = [(x - 3.5, y - 3.5) for y in range(8) for x in range(8)]
NEIGHBOURS = [[((y + dy) % 8) * 8 + (x + dx) % 8 for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]
              for y in range(8) for x in range(8)]


# Making genes

def random_palette(rng):
    if rng.random() < 0.3:
        return None  # the whole rainbow
    h = rng.random()
    scheme = rng.choice(("analogous", "complement", "triad", "pale", "warm-cool", "mono", "accent"))
    stops = {
        "analogous": [(h, 0.95), (h + 0.07, 0.85), (h + 0.14, 1.0)],
        "complement": [(h, 0.95), (h + 0.5, 0.9)],
        "triad": [(h, 0.9), (h + 1 / 3, 0.9), (h + 2 / 3, 0.9)],
        "pale": [(h, 1.0), (h + 0.03, 0.3)],
        "warm-cool": [(h, 1.0), (h + 0.45, 0.75), (h + 0.08, 0.5)],
        "mono": [(h, 1.0), (h, 0.55), (h + 0.02, 0.85)],
        "accent": [(h, 0.9), (h + 0.04, 0.8), (h + 0.55, 1.0), (h + 0.02, 0.85)],
    }[scheme]
    return [[round(hue % 1.0, 3), round(sat, 2)] for hue, sat in stops]


def random_lens(rng):
    name = rng.choice(LENSES + ("none", "none"))
    param = {"kaleido": rng.choice((3, 4, 5, 6)), "rotate": rng.uniform(-0.6, 0.6),
             "zoom": rng.uniform(0.2, 1.2), "swirl": rng.uniform(-1, 1)}.get(name, 0)
    return [name, round(param, 2)]


def random_act(rng):
    name = rng.choice(ACTS + ("steady",))
    return [name, round(rng.uniform(8, 30), 1) if name == "breath" else 0]


def random_trail(rng, medium):
    chance = {"field": 0.35, "growth": 0.3, "particles": 0.9}[medium]
    return round(rng.uniform(0.4, 0.92), 2) if rng.random() < chance else 0.0


def _num(rng, low, high):
    return ("num", round(rng.uniform(low, high), 2))


def random_formula(rng, medium, slot):
    variables = SLOTS[medium][slot]
    if slot == "hue":  # with a base colour of its own: sin and cos alone stay close to red
        return ("op", "+", formula.random_tree(rng, rng.choice((1, 2, 3)), variables), _num(rng, 0, 10))
    if slot == "bright":
        return formula.random_bright(rng, variables)
    if slot == "rule":
        return random_rule(rng)
    # px, py: often an orbit, sometimes anything
    if rng.random() < 0.5:
        phase = ("op", "+", ("op", "*", ("var", "t"), _num(rng, -1.5, 1.5)), ("op", "*", ("var", "i"), _num(rng, 0.3, 2.5)))
        return ("op", "+", ("op", "*", ("call", rng.choice(("sin", "cos")), (phase,)), _num(rng, 1.5, 4)), ("num", 3.5))
    return ("op", "*", formula.random_tree(rng, 3, variables), _num(rng, 0.5, 3))


def random_rule(rng):
    """A growth rule: one of a few shapes that are known to grow (spreading, crystals, ripples),
    with numbers of its own and sometimes a small random term. Mutation takes it further."""
    variables = SLOTS["growth"]["rule"]
    v, n = ("var", "v"), ("var", "n")

    def term(low, high):  # a number, or now and then a small formula times a number
        if rng.random() < 0.3:
            return ("op", "*", formula.random_tree(rng, 2, variables), _num(rng, low * 0.5, high * 0.5))
        return _num(rng, low, high)

    def times(a, b):
        return ("op", "*", a, b)

    def plus(a, b):
        return ("op", "+", a, b)

    def minus(a, b):
        return ("op", "-", a, b)

    shape = rng.random()
    if shape < 0.4:  # spreading: light flows to darker neighbours and comes round again
        spread = ("call", "max", (("num", 0.0), minus(n, times(v, _num(rng, 0.5, 1.2)))))
        return ("call", "mod", (plus(plus(v, term(0.0, 0.06)), times(spread, _num(rng, 0.5, 2))), ("num", 1.0)))
    if shape < 0.75:  # crystals: lit by neighbours, held back by its own light
        grow = ("call", "max", (("num", 0.0), ("call", "min", (("num", 1.0), minus(times(n, _num(rng, 1.5, 3.5)), times(v, _num(rng, 0.5, 2)))))))
        return plus(times(grow, ("num", 0.95)), times(v, term(0.0, 0.2)))
    # ripples
    inside = plus(minus(times(n, _num(rng, 1, 4)), times(v, _num(rng, 0.5, 3))), times(("var", "t"), _num(rng, 0, 0.6)))
    return ("call", "abs", (("call", "sin", (inside,)),))


def random_genes(rng, medium):
    genes = {
        "medium": medium,
        "formulas": {slot: formula.text(random_formula(rng, medium, slot)) for slot in SLOTS[medium]},
        "palette": random_palette(rng),
        "lens": random_lens(rng),
        "trail": random_trail(rng, medium),
        "act": random_act(rng),
        "count": rng.randint(2, 7) if medium == "particles" else 0,
        "seed": rng.randrange(1 << 30),
    }
    return genes


def mutate_genes(genes, rng):
    """A variation: one gene changed, most often one of the formulas."""
    new = dict(genes, formulas=dict(genes["formulas"]))
    roll = rng.random()
    if roll < 0.6:
        slot = rng.choice(list(new["formulas"]))
        tree = formula.parse(new["formulas"][slot])
        new["formulas"][slot] = formula.text(formula.mutate(tree, rng, SLOTS[new["medium"]][slot]))
    elif roll < 0.7:
        palette = new["palette"]
        if palette and rng.random() < 0.6:  # the same colours, turned a little
            shift = rng.uniform(-0.12, 0.12)
            new["palette"] = [[round((h + shift) % 1.0, 3), s] for h, s in palette]
        else:
            new["palette"] = random_palette(rng)
    elif roll < 0.8:
        name, param = new["lens"]
        new["lens"] = [name, round(param * rng.uniform(0.6, 1.6), 2)] if param and rng.random() < 0.5 else random_lens(rng)
    elif roll < 0.87:
        new["trail"] = 0.0 if new["trail"] and rng.random() < 0.3 else round(rng.uniform(0.4, 0.92), 2)
    elif roll < 0.95:
        new["act"] = random_act(rng)
    else:
        new["seed"] = rng.randrange(1 << 30)
        if new["medium"] == "particles":
            new["count"] = max(1, min(8, new["count"] + rng.choice((-1, 1))))
    return new


def cross_genes(genes, other, rng):
    """The formulas of one artwork with some of the style of another: palette, lens, trail, act."""
    new = dict(genes, formulas=dict(genes["formulas"]))
    for key in ("palette", "lens", "trail", "act"):
        if rng.random() < 0.5:
            new[key] = other[key]
    if other["medium"] == new["medium"] and rng.random() < 0.5:
        slot = rng.choice(list(new["formulas"]))
        new["formulas"][slot] = other["formulas"][slot]
    return new


# Drawing

def _lensed(lens, t):
    """Pixel coordinates (x, y, d, a) as seen through the lens at time t."""
    name, param = lens
    out = []
    for cx, cy in BASE:
        if name == "mirror":
            cx = abs(cx)
        elif name == "quad":
            cx, cy = abs(cx), abs(cy)
        elif name in ("kaleido", "rotate", "swirl"):
            r, angle = math.hypot(cx, cy), math.atan2(cy, cx)
            if name == "kaleido":
                segment = math.tau / max(2, int(param))
                angle = abs(angle % segment - segment / 2)
            elif name == "rotate":
                angle += t * param
            else:
                angle += r * param * 0.5
            cx, cy = r * math.cos(angle), r * math.sin(angle)
        elif name == "zoom":
            scale = 1 + 0.6 * math.sin(t * param)
            cx, cy = cx * scale, cy * scale
        out.append((cx + 3.5, cy + 3.5, math.hypot(cx, cy), math.atan2(cy, cx)))
    return out


def _copies(lens, x, y, t):
    """Where a particle at (x, y) shows through the lens: one or more places."""
    name, param = lens
    cx, cy = x - 3.5, y - 3.5
    if name == "mirror":
        points = [(cx, cy), (-cx, cy)]
    elif name == "quad":
        points = [(cx, cy), (-cx, cy), (cx, -cy), (-cx, -cy)]
    elif name == "kaleido":
        n = max(2, int(param))
        r, angle = math.hypot(cx, cy), math.atan2(cy, cx)
        points = [(r * math.cos(angle + k * math.tau / n), r * math.sin(angle + k * math.tau / n)) for k in range(n)]
    elif name in ("rotate", "swirl"):
        r, angle = math.hypot(cx, cy), math.atan2(cy, cx)
        angle += t * param if name == "rotate" else r * param * 0.5
        points = [(r * math.cos(angle), r * math.sin(angle))]
    elif name == "zoom":
        scale = 1 + 0.6 * math.sin(t * param)
        points = [(cx * scale, cy * scale)]
    else:
        points = [(cx, cy)]
    return [(px + 3.5, py + 3.5) for px, py in points]


def _bounce(value):
    """Any number to a place on the matrix, 0-7, going back and forth."""
    if not -1e6 < value < 1e6:
        return 3.5
    m = value % 14
    return m if m <= 7 else 14 - m


class Run:
    def __init__(self, genes, compiled, duration, start=None):
        self.genes = genes
        self.f = compiled
        self.duration = duration
        self.medium = genes["medium"]
        self.lens = genes["lens"]
        self.static_lens = self.lens[0] in ("none", "mirror", "quad", "kaleido", "swirl")
        self.coords = _lensed(self.lens, 0) if self.static_lens else None
        self.trail = genes["trail"]
        self.act, self.act_param = genes["act"]
        self.count = genes.get("count") or 3
        self.last_t = None
        self.shown = None
        palette = genes["palette"]
        self.stops = [colorsys.hsv_to_rgb(h % 1.0, s, 1.0) for h, s in palette] if palette else None
        if self.medium == "growth":
            rng = random.Random(genes["seed"])
            if start:
                self.state = [min(1.0, max(0.0, v)) for v in start]
            else:
                self.state = [0.0] * 64
                for k in rng.sample(range(64), rng.randint(5, 14)):
                    self.state[k] = rng.uniform(0.6, 1.0)
            self.previous_state = list(self.state)
            self.steps = 0

    # Time and the arc of the artwork

    def _warp(self, t):
        span = self.duration
        if self.act == "accelerate":
            return 0.4 * t + 0.6 * t * t / span
        if self.act == "slowdown":
            return 1.6 * t - 0.6 * t * t / span
        return t

    def _envelope(self, t):
        u = min(1.0, t / self.duration)
        if self.act == "rise":
            return min(1.0, 0.1 + u * 2.5)
        if self.act == "arc":
            return 0.35 + 0.65 * math.sin(math.pi * u)
        if self.act == "breath":
            return 0.6 + 0.4 * math.sin(t * math.tau / max(2.0, self.act_param))
        return 1.0

    def _colour(self, position, value):
        if self.stops is None:
            r, g, b = colorsys.hsv_to_rgb(position, SATURATION, 1.0)
        else:
            n = len(self.stops)
            p = position * n
            k = int(p) % n
            f = p - int(p)
            c1, c2 = self.stops[k], self.stops[(k + 1) % n]
            r, g, b = (c1[0] + (c2[0] - c1[0]) * f, c1[1] + (c2[1] - c1[1]) * f, c1[2] + (c2[2] - c1[2]) * f)
        return (r * value, g * value, b * value)

    # The media

    def _field(self, tt):
        coords = self.coords if self.static_lens else _lensed(self.lens, tt)
        hue_of, bright_of = self.f["hue"], self.f["bright"]
        out = []
        for x, y, d, a in coords:
            try:
                h = hue_of(x, y, d, a, tt) / HUE_ROUND % 1.0
                v = bright_of(x, y, d, a, tt)
            except (ArithmeticError, ValueError):
                h, v = 0.0, 0.0
            out.append(self._colour(h, 0.0 if v < 0 else 1.0 if v > 1 else v))
        return out

    def _grow(self, tt):
        rule = self.f["rule"]
        target = int(tt * GROWTH_RATE)
        coords = self.coords if self.static_lens else _lensed(self.lens, tt)
        if target - self.steps > 1000:  # far behind (a long jump): skip ahead instead of catching up
            self.steps = target - 1000
        while self.steps < target:
            self.steps += 1
            ts = self.steps / GROWTH_RATE
            state = self.state
            new = []
            for k, (x, y, d, a) in enumerate(coords):
                n = sum(state[j] for j in NEIGHBOURS[k]) / 8
                try:
                    v = rule(x, y, d, a, ts, n, state[k])
                except (ArithmeticError, ValueError):
                    v = 0.0
                new.append(0.0 if v < 0 else 1.0 if v > 1 else v)
            self.previous_state, self.state = state, new
        f = tt * GROWTH_RATE - int(tt * GROWTH_RATE)  # smooth between two steps
        hue_of = self.f["hue"]
        out = []
        for k, (x, y, d, a) in enumerate(coords):
            v = self.previous_state[k] + (self.state[k] - self.previous_state[k]) * f
            try:
                h = hue_of(x, y, d, a, tt, v) / HUE_ROUND % 1.0
            except (ArithmeticError, ValueError):
                h = 0.0
            out.append(self._colour(h, v))
        return out

    def _particles(self, tt):
        px_of, py_of, hue_of = self.f["px"], self.f["py"], self.f["hue"]
        dots = []
        for i in range(self.count):
            try:
                x, y = _bounce(px_of(i, tt)), _bounce(py_of(i, tt))
                h = hue_of(i, tt) / HUE_ROUND % 1.0
            except (ArithmeticError, ValueError):
                continue
            for cx, cy in _copies(self.lens, x, y, tt):
                dots.append((cx, cy, h))
        out = []
        for k in range(64):
            gx, gy = k % 8, k // 8
            best_v, best_h = 0.0, 0.0
            for cx, cy, h in dots:
                v = 1 - math.hypot(gx - cx, gy - cy) / 1.3
                if v > best_v:
                    best_v, best_h = v, h
            out.append(self._colour(best_h, best_v) if best_v > 0 else (0.0, 0.0, 0.0))
        return out

    def frame(self, t):
        tt = self._warp(t)
        if self.medium == "field":
            pixels = self._field(tt)
        elif self.medium == "growth":
            pixels = self._grow(tt)
        else:
            pixels = self._particles(tt)
        envelope = self._envelope(t)
        if envelope != 1.0:
            pixels = [(r * envelope, g * envelope, b * envelope) for r, g, b in pixels]
        if self.trail and self.shown is not None and self.last_t is not None and t > self.last_t:
            keep = self.trail ** ((t - self.last_t) / 0.1)
            pixels = [(max(r, pr * keep), max(g, pg * keep), max(b, pb * keep))
                      for (r, g, b), (pr, pg, pb) in zip(pixels, self.shown)]
        self.shown, self.last_t = pixels, t
        return pixels

    def light(self):
        """The light of the last frame per pixel, 0-1: a start for a growth that follows."""
        return [max(p) for p in self.shown] if self.shown else None
