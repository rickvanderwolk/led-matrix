"""
The doodler's language: a formula per pixel, made of a few building blocks.

    hue    = x + t * 0.5
    bright = abs(sin(d - t*2))

Variables: x, y (0-7), d (distance to the centre, 0-5), a (angle, -3.14 to 3.14), t (seconds),
and for some media n (the neighbours' light), v (a pixel's own light) and i (a particle's number).
Which variables a formula may use depends on where it is used (see media.py).
Functions: sin, cos, abs, mod(a, b), min(a, b), max(a, b), noise(a, b, c). Operators: + - * /.

Text is parsed into a small tree. The tree is turned back into Python source made only of the
names above and numbers, so a formula can never run anything else. Bad numbers (division by
zero, overflow) become 0 instead of an error.
"""

import math
import re

VARIABLES = ("x", "y", "d", "a", "t", "n", "v", "i")
FIELD = ("x", "y", "d", "a", "t")  # the default: a picture of position and time
FUNCTIONS = {"sin": 1, "cos": 1, "abs": 1, "mod": 2, "min": 2, "max": 2, "noise": 3}
OPERATORS = ("+", "-", "*", "/")
MAX_NODES = 30  # longer formulas are refused: slow to draw, and rarely better


class FormulaError(ValueError):
    pass


# Parsing: text -> tree. Trees are tuples: ("num", 1.5), ("var", "x"), ("neg", a),
# ("op", "+", a, b), ("call", "sin", (a,))

TOKEN = re.compile(r"\s*(?:(\d+\.?\d*|\.\d+)|([a-z]+)|(.))")


def tokens(text):
    out = []
    for number, name, other in TOKEN.findall(text.strip().lower()):
        if number:
            out.append(("num", float(number)))
        elif name:
            out.append(("name", name))
        elif other.strip():
            out.append(("sym", other))
    return out


def parse(text):
    items = tokens(text)
    position = 0

    def peek():
        return items[position] if position < len(items) else (None, None)

    def take(kind=None, value=None):
        nonlocal position
        token = peek()
        if token[0] is None or (kind and token[0] != kind) or (value and token[1] != value):
            raise FormulaError(f"expected {value or kind} in {text!r}")
        position += 1
        return token

    def expression():
        node = term()
        while peek() in (("sym", "+"), ("sym", "-")):
            node = ("op", take()[1], node, term())
        return node

    def term():
        node = unary()
        while peek() in (("sym", "*"), ("sym", "/")):
            node = ("op", take()[1], node, unary())
        return node

    def unary():
        if peek() == ("sym", "-"):
            take()
            inner = unary()
            return ("num", -inner[1]) if inner[0] == "num" else ("neg", inner)
        return atom()

    def atom():
        kind, value = peek()
        if kind == "num":
            take()
            return ("num", value)
        if kind == "name" and value in VARIABLES:
            take()
            return ("var", value)
        if kind == "name" and value in FUNCTIONS:
            take()
            take("sym", "(")
            args = [expression()]
            while peek() == ("sym", ","):
                take()
                args.append(expression())
            take("sym", ")")
            if len(args) != FUNCTIONS[value]:
                raise FormulaError(f"{value} takes {FUNCTIONS[value]} argument(s)")
            return ("call", value, tuple(args))
        if (kind, value) == ("sym", "("):
            take()
            node = expression()
            take("sym", ")")
            return node
        raise FormulaError(f"unexpected {value!r} in {text!r}")

    tree = expression()
    if position != len(items):
        raise FormulaError(f"unexpected {items[position][1]!r} in {text!r}")
    if size(tree) > MAX_NODES:
        raise FormulaError("too long")
    return tree


# Tree -> text

PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2}


def text(node, parent=0, right=False):
    kind = node[0]
    if kind == "num":
        value = f"{round(node[1], 2):.2f}".rstrip("0").rstrip(".")
        value = "0" if value == "-0" else value
        return value if not value.startswith("-") or parent == 0 else f"({value})"
    if kind == "var":
        return node[1]
    if kind == "neg":
        return "-" + text(node[1], 3)
    if kind == "call":
        return f"{node[1]}(" + ", ".join(text(arg) for arg in node[2]) + ")"
    level = PRECEDENCE[node[1]]
    out = f"{text(node[2], level)} {node[1]} {text(node[3], level, True)}"
    # Parentheses when the parent binds stronger, or on the right of - and / (a - (b + c))
    if level < parent or (right and level == parent and parent in (1, 2)):
        out = f"({out})"
    return out


# Tree -> a fast Python function of (x, y, d, a, t)

def _safe(value):
    return value if -1e6 < value < 1e6 else 0.0


def _sin(v):
    return math.sin(v) if -1e6 < v < 1e6 else 0.0


def _cos(v):
    return math.cos(v) if -1e6 < v < 1e6 else 0.0


def _div(a, b):
    return _safe(a / b) if abs(b) > 1e-6 else 0.0


def _mod(a, b):
    if abs(b) < 1e-6 or not -1e6 < a < 1e6:
        return 0.0
    return a - b * math.floor(a / b)


def _noise(a, b, c):
    """Smooth value noise in three dimensions, about -1 to 1."""
    if not (-1e6 < a < 1e6 and -1e6 < b < 1e6 and -1e6 < c < 1e6):
        return 0.0
    ia, ib, ic = math.floor(a), math.floor(b), math.floor(c)
    fa, fb, fc = a - ia, b - ib, c - ic
    fa, fb, fc = fa * fa * (3 - 2 * fa), fb * fb * (3 - 2 * fb), fc * fc * (3 - 2 * fc)

    def corner(i, j, k):
        h = (i * 374761393 + j * 668265263 + k * 1274126177) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        return (h & 0xFFFF) / 32767.5 - 1

    def lerp(p, q, f):
        return p + (q - p) * f

    return lerp(
        lerp(lerp(corner(ia, ib, ic), corner(ia + 1, ib, ic), fa),
             lerp(corner(ia, ib + 1, ic), corner(ia + 1, ib + 1, ic), fa), fb),
        lerp(lerp(corner(ia, ib, ic + 1), corner(ia + 1, ib, ic + 1), fa),
             lerp(corner(ia, ib + 1, ic + 1), corner(ia + 1, ib + 1, ic + 1), fa), fb), fc)


NAMESPACE = {"__builtins__": {}, "_sin": _sin, "_cos": _cos, "_abs": abs, "_mod": _mod, "_div": _div,
             "_min": min, "_max": max, "_noise": _noise, "_safe": _safe}


def source(node):
    kind = node[0]
    if kind == "num":
        return repr(float(node[1]))
    if kind == "var":
        return node[1]
    if kind == "neg":
        return f"(-{source(node[1])})"
    if kind == "call":
        return f"_{node[1]}(" + ", ".join(source(arg) for arg in node[2]) + ")"
    if node[1] == "/":
        return f"_div({source(node[2])}, {source(node[3])})"
    if node[1] == "*":
        return f"_safe({source(node[2])} * {source(node[3])})"
    return f"({source(node[2])} {node[1]} {source(node[3])})"


def compile_tree(tree, variables=FIELD):
    """A Python function of the given variables, in that order."""
    unknown = [name for name in VARIABLES if uses(tree, name) and name not in variables]
    if unknown:
        raise FormulaError(f"{', '.join(unknown)} cannot be used here")
    return eval(f"lambda {', '.join(variables)}: {source(tree)}", dict(NAMESPACE))


# Making and changing trees, for the random brain

def size(node):
    if node[0] in ("num", "var"):
        return 1
    if node[0] == "neg":
        return 1 + size(node[1])
    if node[0] == "call":
        return 1 + sum(size(arg) for arg in node[2])
    return 1 + size(node[2]) + size(node[3])


def uses(node, name):
    if node[0] == "var":
        return node[1] == name
    if node[0] == "num":
        return False
    if node[0] == "neg":
        return uses(node[1], name)
    if node[0] == "call":
        return any(uses(arg, name) for arg in node[2])
    return uses(node[2], name) or uses(node[3], name)


def random_number(rng):
    return ("num", round(rng.choice((rng.uniform(0.1, 1), rng.uniform(0.5, 3), rng.uniform(-2, 2))), 1) or 0.5)


def random_tree(rng, depth=3, variables=FIELD):
    if depth <= 0 or rng.random() < 0.25:
        if rng.random() < 0.6:
            return ("var", rng.choice(variables))
        return random_number(rng)
    roll = rng.random()
    if roll < 0.45:
        return ("op", rng.choice(OPERATORS), random_tree(rng, depth - 1, variables),
                random_tree(rng, depth - 1, variables))
    if roll < 0.6:  # a variable times a number: the most useful pair
        return ("op", "*", ("var", rng.choice(variables)), random_number(rng))
    name = rng.choice(list(FUNCTIONS))
    return ("call", name, tuple(random_tree(rng, depth - 1, variables) for _ in range(FUNCTIONS[name])))


def nodes(node):
    """All subtrees, in a fixed order."""
    yield node
    if node[0] == "neg":
        yield from nodes(node[1])
    elif node[0] == "call":
        for arg in node[2]:
            yield from nodes(arg)
    elif node[0] == "op":
        yield from nodes(node[2])
        yield from nodes(node[3])


def replace(node, index, new):
    """The tree with subtree number index (as in nodes()) replaced by new."""
    counter = [index]

    def walk(n):
        if counter[0] == 0:
            counter[0] = -1
            return new
        counter[0] -= 1
        if n[0] == "neg":
            return ("neg", walk(n[1]))
        if n[0] == "call":
            return ("call", n[1], tuple(walk(arg) for arg in n[2]))
        if n[0] == "op":
            return ("op", n[1], walk(n[2]), walk(n[3]))
        return n

    return walk(node)


def mutate(tree, rng, variables=FIELD):
    """A small change: another number, variable, function or operator, or a new branch."""
    for _ in range(20):
        all_nodes = list(nodes(tree))
        index = rng.randrange(len(all_nodes))
        node = all_nodes[index]
        kind = node[0]
        roll = rng.random()
        if kind == "num":
            value = node[1] * rng.uniform(0.5, 2) if roll < 0.7 else node[1] + rng.uniform(-1, 1)
            new = ("num", round(max(-50.0, min(50.0, value)), 2))
        elif kind == "var":
            new = ("var", rng.choice(variables)) if roll < 0.7 else random_tree(rng, 2, variables)
        elif kind == "call" and roll < 0.5:
            same = [n for n, k in FUNCTIONS.items() if k == FUNCTIONS[node[1]] and n != node[1]]
            new = ("call", rng.choice(same), node[2]) if same else random_tree(rng, 2, variables)
        elif kind == "op" and roll < 0.5:
            new = ("op", rng.choice(OPERATORS), node[2], node[3])
        elif roll < 0.75:
            new = random_tree(rng, 2, variables)
        else:  # wrap in a function
            name = rng.choice(("sin", "cos", "abs", "noise"))
            args = (node,) if FUNCTIONS[name] == 1 else (node, ("var", rng.choice(variables)), ("op", "*", ("var", "t"), random_number(rng)))
            new = ("call", name, args)
        result = replace(tree, index, new)
        if result != tree and size(result) <= MAX_NODES:
            return result
    return tree


def random_bright(rng, variables=FIELD):
    """A brightness formula: mostly wrapped in a function that keeps it in a useful range."""
    inner = random_tree(rng, rng.choice((2, 3, 3, 4)), variables)
    roll = rng.random()
    if roll < 0.35:
        return ("call", "sin", (inner,))
    if roll < 0.55:
        return ("call", "abs", (("call", "sin", (inner,)),))
    if roll < 0.7:
        return ("call", "mod", (inner, ("num", 1.0)))
    if roll < 0.85:
        return ("call", "noise", (inner, ("var", rng.choice(variables)), ("op", "*", ("var", "t"), random_number(rng))))
    return inner
