"""
From who is where to what the windows look like.

states() turns a flat's day plan into a state per window per minute: which lights are on,
whether the curtains are closed. color() turns a state into a color for one frame, with what
moves: a TV, candles, a Christmas tree, a tube light flickering on.
"""

import functools
import math
import random

import nl
from fate import salt

KITCHEN = (215, 225, 255)
HALL = (255, 170, 90)
PHONE = (70, 100, 220)
SCREEN = (90, 120, 230)
CANDLE = (255, 110, 20)
AQUARIUM = (30, 120, 255)
NIGHT_LIGHT = (255, 120, 40)
BARE_BULB = (255, 225, 170)
WORK_LIGHT = (235, 240, 255)
ENTRANCE = (255, 190, 110)
DAY_GLASS = (16, 16, 24)
NET_CURTAIN = (34, 33, 30)  # net curtains catch the daylight
TREE_COLORS = [(255, 30, 20), (40, 255, 50), (255, 190, 20), (50, 80, 255), (255, 60, 200)]
FIREWORKS = [(255, 60, 30), (60, 255, 90), (255, 220, 80), (120, 120, 255), (255, 80, 220)]

AWAKE_LIVING = {"breakfast", "cook", "eat", "dishes", "kitchen", "relax", "read", "tv", "kids tv", "screen",
                "game", "work", "homework", "play", "ill", "chores", "party", "festive", "guests", "water"}
BRIGHT_TASKS = {"breakfast", "cook", "eat", "dishes", "kitchen", "work", "homework", "chores", "party", "festive",
                "guests"}

_interned = {}


def intern(state):
    return _interned.setdefault(state, state)


# Television: one broadcast for the whole country, so neighbours watching the same channel see the
# same pictures at the same moment and their windows flicker in step. Streaming is their own.
CHANNELS = ("1", "2", "3", "rtl", "sbs", "sport")
CHANNEL_SEEDS = {c: 1009 * (k + 1) for k, c in enumerate(CHANNELS)}
QUARTERS = 96  # the schedule is per quarter of an hour, from midnight


@functools.lru_cache(maxsize=4)
def broadcast(day):
    """What's on per channel per quarter of an hour. The same for every building."""
    rng = random.Random(f"broadcast-{day.toordinal()}")
    weekend = day.weekday() >= 5
    guide = {c: [None] * QUARTERS for c in CHANNELS}

    def put(channel, start, end, program):
        for q in range(int(start * 4), min(QUARTERS, int(end * 4))):
            guide[channel][q] = program

    for c in ("1", "2", "rtl", "sbs"):
        hour = 0.0
        while hour < 24:  # programs of half an hour to two hours
            length = rng.choice([0.5, 0.5, 1, 1, 1.5, 2])
            if 1 <= hour < 6:
                program = "talk" if c != "sbs" else "film"
            elif c == "1":
                program = rng.choice(["talk", "talk", "quiz", "series", "nature"]) if hour >= 6 else "film"
            elif c == "2":
                program = rng.choice(["nature", "nature", "talk", "quiz", "film"])
            elif c == "rtl":
                program = rng.choice(["series", "series", "quiz", "talk", "film"])
            else:
                program = rng.choice(["film", "film", "series", "talk"])
            put(c, hour, hour + length, program)
            hour += length
    for hour in (6.5, 7, 7.5, 8, 13, 18, 20, 22):  # the news, on the hour, for everyone at once
        put("1", hour, hour + (0.5 if hour in (18, 20) else 0.25), "news")
    put("1", 20.5, 21.5, rng.choice(["series", "nature", "film"]))
    put("rtl", 19.5, 20, "news")
    put("rtl", 20, 21, rng.choice(["quiz", "series"]))
    put("3", 0, 24, "talk")
    put("3", 6.5, 19.5, "kids")
    # Football: Wednesday evening, Saturday evening and Sunday afternoon, with half time in the studio
    kickoff = {2: 21, 5: 20, 6: 14.5}.get(day.weekday())
    if kickoff is not None:
        put("sport", kickoff - 0.5, kickoff, "talk")
        put("sport", kickoff, kickoff + 0.75, "sport")
        put("sport", kickoff + 0.75, kickoff + 1, "talk")
        put("sport", kickoff + 1, kickoff + 1.75, "sport")
        put("sport", kickoff + 1.75, kickoff + 2.25, "talk")
    if weekend:
        put("3", 6.5, 11, "kids")
    return guide


def tv_programs(h, day, rng):
    """Which channel this home has on, per quarter of an hour: a favourite, the news, zapping, streaming."""
    guide = broadcast(day)
    adults = h.adults(day)
    young = bool(adults) and min(m.age(day) for m in adults) < 45
    favourite = ["1", "rtl", "sbs", "2", "1", "rtl"][h.seed % 6]
    news_watchers = h.seed % 7 < 4
    football = h.seed % 10 < 3
    streams = 0.5 if young else 0.1
    programs = {}
    channel = favourite
    for q in range(QUARTERS):
        hour = q / 4
        if q % 2 == 0:  # decide every half hour whether to stay
            if football and guide["sport"][q]:
                channel = "sport"
            elif news_watchers and guide["1"][q] == "news" and 18 <= hour < 21:
                channel = "1"
            elif news_watchers and guide["rtl"][q] == "news" and favourite == "rtl":
                channel = "rtl"
            elif rng.random() < (0.35 if channel != favourite else 0.15):
                if 20 <= hour or hour < 2:
                    channel = "stream" if rng.random() < streams else rng.choice(["1", "2", "rtl", "sbs", favourite])
                else:
                    channel = rng.choice(["1", "2", "rtl", "sbs", favourite, favourite])
            elif channel == "sport" and not guide["sport"][q]:
                channel = favourite
        if channel == "stream":
            programs[q] = rng.choice(["film", "series"]) if q % 4 == 0 or q - 1 not in programs \
                else programs[q - 1]
        else:
            programs[q] = f"{guide[channel][q]}@{channel}"
    return programs


def states(flat, plan, outside, day, seed):
    """
    A state per window per minute of the plan day (1440 minutes from 04:00). A state is a
    tuple: (sources, curtain, net) where sources is a tuple of (name, strength).
    """
    from days import START, SPAN
    h = flat.household
    rooms = flat.rooms
    out = {w: [None] * SPAN for w in flat.windows}
    rng = random.Random(f"{seed}-windows-{flat.label}-{day.toordinal()}{salt(day)}")

    if h is None:
        segments = plan.get("vacant", [])
        for i in range(SPAN):
            minute = START + i
            sources = ()
            for start, end, what in segments:
                if start <= minute < end:
                    if what == "renovation":
                        sources = (("work", 1.0),)
                    elif outside[i] < 0.35:
                        sources = (("bare", 1.0),)
            state = intern((sources, 0, False))
            for w in flat.windows:
                out[w][i] = state
        return out

    # Who is where: per room the segments spent there, per minute whether anyone is home or awake
    occupancy = {room: [] for room in set(rooms)}
    home_awake = [False] * SPAN
    anyone_home = [False] * SPAN
    changes = {0}
    for person, segments in plan["people"].items():
        for start, end, place, activity in segments:
            a, b = max(0, int(start) - START), min(SPAN, int(end) - START)
            if b <= a:
                continue
            changes.add(a)
            changes.add(b)
            if place != "away":
                anyone_home[a:b] = [True] * (b - a)
                if activity not in ("sleep", "sleep_day"):
                    home_awake[a:b] = [True] * (b - a)
            if place in occupancy:
                occupancy[place].append((a, b, activity, person))

    threshold = 0.28 + (h.seed % 100) / 400  # how dark before the lights go on
    # Everything else that can change a window: the light outside, the clock, the TV schedule
    for level in (threshold, 0.15, 0.25):
        for i in range(1, SPAN):
            if (outside[i] < level) != (outside[i - 1] < level):
                changes.add(i)
    changes.update(range(0, SPAN, 15))  # the TV schedule changes per quarter of an hour
    changes.discard(SPAN)
    changes = sorted(changes)

    programs = tv_programs(h, day, rng)
    christmas = nl.christmas_season(day)
    candle_season = day.month in (10, 11, 12, 1, 2, 3)
    new_home = flat.moved_in is not None and (day - flat.moved_in).days < 14
    moving = plan.get("moving")
    habit = "never" if new_home else h.curtains
    on_vacation = plan["ctx"]["vacation"] if plan.get("ctx") else False
    open_delay = rng.uniform(2, 25)
    close_delay = rng.uniform(2, 20)
    bedroom_closed_by_day = h.seed % 10 < 3
    opens_early = h.seed % 10 >= 3  # most people open the curtains in the morning, light or not

    for w, room in zip(flat.windows, rooms):
        cells = occupancy[room]
        living_like = room in ("living", "studio")
        net = h.net_curtains and living_like
        first_sleepers = any(a <= 0 < b and act in ("sleep", "sleep_day") for a, b, act, _ in cells)
        curtain = 1 if outside[0] < 0.25 and habit in ("dusk", "tv", "always") else 0
        if not living_like:
            curtain = 1 if first_sleepers and habit != "never" else 0
        if habit == "always":
            curtain = 1
        closing_at = opening_at = None
        held = None  # the living room stays lit for a while when someone just stepped out of it
        held_until = None
        lit = False
        timeline = out[w]
        k = 0
        i = 0
        while i < SPAN:
            minute = START + i
            hour = (minute // 60) % 24
            dark = outside[i] < threshold
            here = [(act, p) for a, b, act, p in cells if a <= i < b]
            acts = {a for a, _ in here if a not in ("sleep", "sleep_day")}
            sleepers = [p for a, p in here if a in ("sleep", "sleep_day")]
            sources = []

            if living_like:
                main = None
                if acts & {"party", "festive", "guests"}:
                    sources += [("ceiling", 1.0), ("lamp", 1.0)]
                    if candle_season or "festive" in acts:
                        sources.append(("candles", 1.0))
                elif acts - {"water"}:
                    tasks = acts & BRIGHT_TASKS
                    if h.lighting == "bright" or (h.lighting == "mixed" and tasks):
                        main = ("ceiling", 1.0)
                    else:
                        main = ("lamp", 1.0)
                    if acts & {"tv", "kids tv"}:
                        quarter = (minute % 1440) // 15
                        if "kids tv" in acts:
                            program = "kids@3" if broadcast(day)["3"][quarter] == "kids" else "kids"
                        else:
                            program = programs[quarter]
                        sources.append(("tv:" + program, 1.0))
                        main = ("lamp", 0.6) if h.lighting != "bright" else ("ceiling", 0.6)
                    if acts & {"game"}:
                        sources.append(("game", 1.0))
                    if acts & {"screen", "work"}:
                        sources.append(("screen", 1.0))
                    if candle_season and h.candles and 17 <= hour < 23 and acts & {"relax", "tv", "eat", "read"}:
                        sources.append(("candles", 0.8))
                    if dark and main:
                        sources.append(main)
                    if acts & {"cook", "breakfast", "dishes", "kitchen"} and dark:
                        sources.append(("kitchen", 1.0))
                elif "water" in acts:
                    sources.append(("kitchen", 0.5))
                if room == "studio":
                    sources += bedroom_sources(acts, dark, h)
                # Stepping out to the bathroom or the kitchen at the back: the lights stay on
                lit = bool(sources and acts - {"water"})
                if lit:
                    held, held_until = tuple(sources), None  # until 25 minutes after this state ends
                elif not acts and held and home_awake[i] and held_until is not None and i < held_until:
                    # A TV left on goes on with whatever is on now
                    now_on = "tv:" + programs[(minute % 1440) // 15]
                    sources = [(now_on if n.startswith("tv:") and "kids" not in n else n, v) for n, v in held]
                else:
                    held = None
                if not anyone_home[i] or not home_awake[i]:
                    if h.away_lamp and dark and 17 <= hour < 23 and not anyone_home[i]:
                        sources.append(("lamp", 0.7))
                    if h.night_light and anyone_home[i] and dark and (hour >= 22 or hour < 6):
                        sources.append(("lamp", 0.25))
                if christmas and h.tree and dark and (home_awake[i] or (h.tree_timer and 16 <= hour < 23)):
                    sources.append(("tree:" + h.tree, 1.0))
                if h.aquarium and 8 <= hour < 22:
                    sources.append(("aquarium", 1.0))
            else:
                sources += bedroom_sources(acts, dark, h)
                if room == "kids" and sleepers and any(p.age(day) < 6 for p in sleepers) and dark:
                    sources.append(("nightlight", 1.0))

            if moving and 9 <= hour < 24 and dark:
                sources = [("bare", 1.0)]

            # Curtains: closing and opening happen a little while after the reason for it
            if habit == "always" or on_vacation and h.close_on_vacation:
                curtain = 1
            elif habit == "never":
                curtain = 0
            elif living_like:
                wants_closed = dark and home_awake[i] and (habit == "dusk" or acts & {"tv", "kids tv"} or curtain)
                if room == "studio" and sleepers:
                    wants_closed = True
                wants_open = curtain and home_awake[i] and not sleepers and \
                    (outside[i] > 0.15 or opens_early and acts & {"breakfast", "relax", "tv", "kids tv", "play"})
                if not curtain and wants_closed:
                    closing_at = closing_at if closing_at is not None else i + close_delay
                    if i >= closing_at:
                        curtain, closing_at = 1, None
                else:
                    closing_at = None
                if curtain and wants_open:
                    opening_at = opening_at if opening_at is not None else i + open_delay
                    if i >= opening_at:
                        curtain, opening_at = 0, None
                else:
                    opening_at = None
            else:
                if sleepers or acts & {"undress"} or (dark and acts):
                    curtain, opening_at = 1, None
                elif curtain and not bedroom_closed_by_day and outside[i] > 0.15 and anyone_home[i]:
                    opening_at = opening_at if opening_at is not None else i + open_delay
                    if i >= opening_at:
                        curtain, opening_at = 0, None
                else:
                    opening_at = None

            state = intern((tuple(sorted(set(sources))), curtain, net))
            # Nothing changes until the next change of the plan, the light or the clock, or a pending curtain
            while k < len(changes) and changes[k] <= i:
                k += 1
            following = changes[k] if k < len(changes) else SPAN
            for timer in (closing_at, opening_at, held_until if held and held_until is not None else None):
                if timer is not None and i < timer:
                    following = min(following, int(timer) + (0 if timer == int(timer) else 1))
            following = max(following, i + 1)
            if living_like and lit:
                held_until = following - 1 + 25
            timeline[i:following] = [state] * (following - i)
            i = following
    return out


def offsets(flat, plan, states, day, seed):
    """
    The second within the minute at which each window changes, so a building doesn't switch on
    the whole minute and a flat's rooms take turns: walking from one room to the next, the light
    in the new room comes on a few seconds before or after the old one goes out. Someone coming
    home switches on just after the stairwell light reached their floor.
    Returns {(window, minute index): second}.
    """
    from days import START, SPAN
    rng = random.Random(f"{seed}-seconds-{flat.label}-{day.toordinal()}")
    exact = {}
    for segments in plan.get("people", {}).values():
        for start, end, place, activity in segments:
            for minute, extra in ((start, -3 if place == "away" else 2), (end, 6 if place == "away" else 2)):
                i = int(minute) - START
                if 0 < i < SPAN:
                    exact.setdefault(i, (minute - int(minute)) * 60 + extra)
    out = {}
    windows = flat.windows
    for i in range(1, SPAN):
        changed = [w for w in windows if states[w][i] is not states[w][i - 1]]
        if not changed:
            continue
        base = exact.get(i, rng.uniform(0, 46))  # leave room for the next room within the minute
        lights_first = rng.random() < 0.45  # the new room on before the old one goes out
        for w in changed:
            before, after = bool(states[w][i - 1][0]), bool(states[w][i][0])
            if after and not before:
                second = base + (0 if lights_first else rng.uniform(3, 7))
            elif before and not after:
                second = base + (rng.uniform(4, 14) if lights_first else 0)
            else:
                second = base + rng.uniform(0, 1.5)
            out[(w, i)] = max(0.0, min(59.5, second))
    return out


def bedroom_sources(acts, dark, h):
    sources = []
    if acts & {"dress", "undress", "play", "chores"} and dark:
        sources.append(("ceiling", 0.9))
    if "read" in acts:
        sources.append(("bedside", 1.0))
    if "phone" in acts:
        sources.append(("phone", 1.0))
    if "toilet" in acts:
        sources.append(("hall", 1.0))
    if "baby" in acts:
        sources.append(("bedside", 0.6))
    if acts & {"work", "screen", "homework"}:
        sources.append(("screen", 1.0))
        if dark:
            sources.append(("lamp", 0.7))
    if "game" in acts:
        sources.append(("game", 1.0))
        if dark and h.seed % 2:
            sources.append(("lamp", 0.4))
    if "ill" in acts and dark:
        sources.append(("bedside", 1.0))
    return sources


# Colors

def scale(c, f):
    return (c[0] * f, c[1] * f, c[2] * f)


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def tv_color(program, t, seed):
    """
    A TV seen from across the street: every kind of program has its own light and rhythm. A
    broadcast ("news@1") looks the same in every home tuned to it; a stream follows the home's seed.
    """
    if "@" in program:
        program, channel = program.split("@")
        seed = CHANNEL_SEEDS[channel]
    cut = {"news": 9, "talk": 7, "sport": 12, "film": 4, "series": 5, "quiz": 3, "nature": 8, "kids": 2}[program]
    shot = int((t + seed % 97) / cut + 0.6 * math.sin(t * 0.37 + seed))
    r = random.Random(shot * 7919 + seed)
    shimmer = 0.92 + 0.08 * math.sin(t * 7.3 + seed)
    if program == "news":
        base = r.choice([(140, 165, 255), (150, 170, 255), (210, 190, 170), (120, 150, 200)])
        level = r.uniform(0.75, 0.95)
    elif program == "sport":
        base = r.choice([(80, 190, 100), (90, 200, 110), (150, 170, 180)])
        level = r.uniform(0.7, 0.85)
    elif program == "film":
        base = r.choice([(60, 80, 160), (140, 110, 90), (40, 60, 90), (200, 160, 120), (90, 120, 200)])
        level = r.uniform(0.25, 0.85)
    elif program == "kids":
        base = r.choice([(255, 80, 40), (60, 200, 255), (255, 220, 40), (120, 255, 80), (230, 90, 255)])
        level = r.uniform(0.7, 1.0)
    elif program == "quiz":
        base = r.choice([(90, 60, 255), (40, 120, 255), (255, 190, 60), (170, 80, 255)])
        level = r.uniform(0.7, 1.0)
    elif program == "nature":
        base = r.choice([(60, 160, 90), (70, 140, 200), (150, 160, 80), (40, 90, 160)])
        level = r.uniform(0.5, 0.85)
    else:  # talk, series
        base = r.choice([(220, 170, 140), (150, 160, 230), (200, 180, 160), (110, 130, 200)])
        level = r.uniform(0.5, 0.9)
    return scale(base, level * shimmer)


def hue(h):
    h = (h % 1) * 6
    i = int(h)
    f = h - i
    return [(255, 255 * f, 0), (255 * (1 - f), 255, 0), (0, 255, 255 * f),
            (0, 255 * (1 - f), 255), (255 * f, 0, 255), (255, 0, 255 * (1 - f))][i % 6]


def color(state, h, w, t, outside, curtain_shown, since_kitchen):
    """The color of one window in one frame (floats, not yet clamped)."""
    sources, curtain, net = state
    seed = (h.seed if h else 0) + w * 131
    light = (0.0, 0.0, 0.0)
    for name, strength in sources:
        if name == "ceiling":
            c = scale(h.ceiling, 0.8)
        elif name == "lamp":
            c = scale(h.lamp, 0.55)
        elif name == "kitchen":
            c = scale(KITCHEN, 0.6)
            if since_kitchen < 0.7 and int(since_kitchen * 14) % 3 == 1:  # a tube flickering on
                c = scale(c, 0.15)
        elif name == "bedside":
            c = scale(h.lamp, 0.3)
        elif name == "hall":
            c = scale(HALL, 0.1)
        elif name == "phone":
            c = scale(PHONE, 0.13)
        elif name == "screen":
            c = scale(SCREEN, 0.3)
        elif name == "game":
            c = scale(hue(t * 0.04 + seed * 0.01), 0.35)
            c = add(c, scale(random.Random(int(t * 3) + seed).choice(TREE_COLORS), 0.15))
        elif name.startswith("tv:"):
            c = scale(tv_color(name[3:], t, seed), 0.55)
        elif name == "candles":
            flicker = 0.75 + 0.15 * math.sin(t * 11 + seed) + 0.1 * math.sin(t * 17.3 + seed * 2)
            c = scale(CANDLE, 0.22 * flicker)
        elif name.startswith("tree:"):
            if name == "tree:colored":
                k = int(t / 1.3 + seed) % len(TREE_COLORS)
                c = add(scale(TREE_COLORS[k], 0.2), scale(TREE_COLORS[(k + 2) % len(TREE_COLORS)], 0.12))
            else:
                c = scale((255, 160, 50), 0.25 * (0.85 + 0.15 * math.sin(t * 1.7 + seed)))
        elif name == "aquarium":
            c = scale(AQUARIUM, 0.2)
        elif name == "nightlight":
            c = scale(NIGHT_LIGHT, 0.06)
        elif name == "bare":
            c = BARE_BULB
        elif name == "work":
            c = WORK_LIGHT
        else:
            continue
        light = add(light, scale(c, strength))

    # Curtains: closed ones glow in their own color, net curtains soften and whiten the light
    if h is not None and curtain_shown > 0:
        cc = h.curtain_color
        through = (light[0] * cc[0] / 255 * 0.35, light[1] * cc[1] / 255 * 0.35, light[2] * cc[2] / 255 * 0.35)
        light = add(scale(light, 1 - curtain_shown), scale(through, curtain_shown))
    if net:
        bright = (light[0] + light[1] + light[2]) / 3
        light = add(scale(light, 0.65), (bright * 0.12, bright * 0.12, bright * 0.12))

    # Daylight on the glass: reflections hide what's inside
    glass = scale(DAY_GLASS, outside * (0.85 + 0.3 * ((w * 37) % 7) / 7))
    if h is not None and curtain_shown > 0:
        glass = add(glass, scale(h.curtain_color, 0.05 * outside * curtain_shown))
    if net:
        glass = add(glass, scale(NET_CURTAIN, outside))
    return add(glass, scale(light, 1 - 0.55 * outside))


def fireworks(now, t, w):
    """The first half hour of the new year: fireworks reflected in every window."""
    if not (now.month == 1 and now.day == 1 and now.hour == 0 and now.minute < 30):
        return None
    burst = int(t * 1.3)
    r = random.Random(burst)
    cx, cy = r.uniform(-2, 9), r.uniform(-3, 3)
    x, y = w % 8, w // 8
    fade = 1 - (t * 1.3 - burst)
    near = max(0.0, 1 - math.hypot(x - cx, y - cy) / 7)
    return scale(r.choice(FIREWORKS), near * fade * 0.8)
