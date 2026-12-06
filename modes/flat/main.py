#!/usr/bin/env python3
"""
Flat: an apartment building seen from across the street. Every LED is a window.

The building runs on the real clock and has a history: people moved in when it was finished in
1974, and since then they have found partners, had children, grown old, moved away and died.
Every flat has its own household and every person their own habits, work, commute, hobbies,
bedtime and holidays. What you see are the lights that follow from that: kitchens in the
morning, empty windows during the day, TVs and closing curtains in the evening, the odd
light in the night.

The log tells what happens (set "journal" to "life" for only the big events, or "off").
"""

import hashlib
import os
import pickle
import sys
import threading
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # the mode's own modules

from core import Matrix  # noqa: E402
from core import config as core_config  # noqa: E402

import days  # noqa: E402
import fate  # noqa: E402
import life  # noqa: E402
import nl  # noqa: E402
import stairs  # noqa: E402
import windows  # noqa: E402

matrix = Matrix()
settings = matrix.settings

FPS = 12
SPEED = settings.get("speed", 1)  # 1 = real time; 60 = an hour a minute
SEED = settings.get("seed", 8)  # another seed, another building with other people
LATITUDE = settings.get("latitude", 51.8)
LONGITUDE = settings.get("longitude", 5.6)
JOURNAL = settings.get("journal", "all")  # all, life or off
CURTAIN_SECONDS = 4  # how long closing the curtains takes to see


class Today:
    """Everything about one plan day (04:00 to 04:00): plans, window states, the journal."""

    def __init__(self, building, day, previous):
        self.day = day
        clouds = nl.cloudiness(SEED, day)
        start = datetime(day.year, day.month, day.day) + timedelta(minutes=days.START)
        self.outside = []
        for i in range(days.SPAN):
            height, _ = nl.sun_position(start + timedelta(minutes=i), LATITUDE, LONGITUDE)
            self.outside.append(nl.outside_light(height, clouds))
        self.states = {}
        self.households = {}
        self.notes = []
        self.offsets = {}  # (window, minute) -> second within the minute at which it changes
        walks = []
        self.plans = days.building_day(building, day, self.outside)
        for flat in building.flats:
            plan = self.plans[flat.label]
            states = windows.states(flat, plan, self.outside, day, SEED)
            self.states.update(states)
            self.offsets.update(windows.offsets(flat, plan, states, day, SEED))
            for w in flat.windows:
                self.households[w] = flat.household
            walks += stairs.walks(flat, plan, day)
            self.notes += [(minute, flat.label, text) for minute, text in plan["notes"]]
        self.stairwell = stairs.Stairwell(building, walks, SEED)
        self.notes.sort()


def plan_day(moment):
    return (moment - timedelta(minutes=days.START)).date()


start = datetime.now()
if "start" in settings:  # e.g. "18:30", handy to watch the evening in the visualizer
    hours, minutes = (int(v) for v in str(settings["start"]).split(":"))
    start = start.replace(hour=hours, minute=minutes, second=0, microsecond=0)

# Fate and a cache of the building's history live next to the config
STATE_DIR = os.path.dirname(os.path.abspath(core_config.path()))
FATE_PATH = os.path.join(STATE_DIR, f"flat-{SEED}.fate")
CACHE_PATH = os.path.join(STATE_DIR, f"flat-{SEED}.cache")
if SPEED != 1 or "start" in settings:
    # Watching at another speed or time is a preview: it doesn't decide the building's fate
    fate.use(fate.Fate(FATE_PATH, write=False))
else:
    fate.use(fate.Fate(FATE_PATH, first_day=plan_day(start)))


HERE = os.path.dirname(os.path.abspath(__file__))


def code_version(names=("life.py", "fate.py", "days.py", "neighbours.py")):
    """The cache is only valid for the code that made it."""
    digest = hashlib.sha1()
    for name in names:
        with open(os.path.join(HERE, name), "rb") as f:
            digest.update(f.read())
    return digest.hexdigest()


def day_version():
    """A planned day in the cache also depends on the rest of the mode and on where it stands."""
    names = sorted(name for name in os.listdir(HERE) if name.endswith(".py"))
    return code_version(names), LATITUDE, LONGITUDE


def load_building(day):
    """
    The building as it was on its last cached day (or newly built), to be played up to day.
    With it comes the plan for day, if the cache has that: planning a day takes a slow Pi a
    while, and a mode that takes turns with others starts many times a day.
    """
    version = code_version()
    try:
        with open(CACHE_PATH, "rb") as f:
            cached = pickle.load(f)
        if cached["version"] == version and cached["building"].day <= day:
            planned = cached.get("today")
            if not (planned and planned.day == day and cached.get("day_version") == day_version()):
                planned = None
            return cached["building"], version, planned
    except (OSError, pickle.UnpicklingError, EOFError, KeyError, AttributeError, ImportError):
        pass
    return life.Building(SEED), version, None


def save_building(building, version, planned=None):
    """Write the cache next to the config (only in real time, never for a preview)."""
    if not fate._current or not fate._current.write:
        return
    try:
        temporary = CACHE_PATH + ".tmp"
        with open(temporary, "wb") as f:
            # One file, so the plan keeps pointing at the people in this building
            pickle.dump({"version": version, "building": building,
                         "today": planned, "day_version": day_version()}, f)
        os.replace(temporary, CACHE_PATH)
    except OSError as e:
        print(f"Could not write {CACHE_PATH}: {e}")


building, version, today = load_building(plan_day(start))
seen = len(building.events)
if today is None:
    days.catch_up(building, plan_day(start))  # history up to today, and the last two weeks in everyone's mind
    today = Today(building, plan_day(start), None)
    save_building(building, version, today)
building.events_seen = seen if seen < len(building.events) and seen > 0 else len(building.events)

if JOURNAL != "off":
    print(f"Flat (seed {SEED}), built in {life.BUILT.year}: {len(building.households())} households, "
          f"{sum(len(h.members) for h in building.households())} people")
    for flat in building.flats:
        who = flat.household.describe(today.day) if flat.household else "empty"
        print(f"  {flat.label} ({flat.size} window{'s' if flat.size > 1 else ''}): {who}")
    for day_, label, text in building.events[-5:]:
        print(f"  recently: {day_} {label} {text}")

shown = {}  # per window: the curtain as it's shown and how long the kitchen light has been on
drawn = {}  # per window: the last color and what it was drawn from, to skip windows that don't change
ANIMATED = ("tv:", "candles", "tree:", "game", "kitchen")
next_note = None
tomorrow = None  # the next day, computed in the background so the lights don't stall at 04:00


def prepare(day, lived):
    """Take the day that ended into everyone's mind, then plan the next one."""
    global tomorrow
    days.update_minds(lived.plans, lived.day)
    building.minds_day = lived.day
    days.catch_up(building, day)
    tomorrow = Today(building, day, None)
    save_building(building, version, tomorrow)


for frame in matrix.frames(fps=FPS):
    t = frame / FPS
    now = start + timedelta(seconds=t * SPEED)
    if plan_day(now) != today.day:
        if tomorrow is None:
            if not any(t.name == "flat-next-day" for t in threading.enumerate()):
                threading.Thread(target=prepare, args=(plan_day(now), today), name="flat-next-day", daemon=True).start()
        elif tomorrow.day == plan_day(now):
            today, tomorrow = tomorrow, None
            next_note = 0
            drawn.clear()
    minute = int((now - datetime.combine(today.day, datetime.min.time())).total_seconds() // 60)
    i = max(0, min(days.SPAN - 1, minute - days.START))

    # The journal: what happens, as it happens
    if JOURNAL != "off":
        for day_, label, text in building.events[building.events_seen:]:
            print(f"{day_} {label} {text}")
        building.events_seen = len(building.events)
    if next_note is None:  # don't repeat what happened before the start
        next_note = sum(1 for note in today.notes if note[0] <= minute)
    if JOURNAL == "all":
        while next_note < len(today.notes) and today.notes[next_note][0] <= minute:
            note_minute, label, text = today.notes[next_note]
            print(f"{today.day} {days.clock(note_minute)} {label} {text}")
            next_note += 1

    celebrating = now.month == 1 and now.day == 1 and now.hour == 0 and now.minute < 30
    in_minute = (now - datetime.combine(today.day, datetime.min.time())).total_seconds() % 60
    for w, timeline in today.states.items():
        state = timeline[i]
        if i and in_minute < today.offsets.get((w, i), 0):
            state = timeline[i - 1]  # this window changes a little later in the minute
        h = today.households[w]
        curtain, kitchen_on = shown.get(w, (state[1], 99.0))
        step = 1 / (FPS * CURTAIN_SECONDS)
        curtain = min(state[1], curtain + step) if state[1] > curtain else max(state[1], curtain - step)
        has_kitchen = any(name == "kitchen" for name, _ in state[0])
        kitchen_on = kitchen_on + 1 / FPS if has_kitchen else 0.0
        shown[w] = (curtain, kitchen_on)
        # Most windows don't move: draw them again only when their state, the minute or the curtain changes
        moving = celebrating or any(name.startswith(ANIMATED) for name, _ in state[0])
        key = (state, i, curtain)
        if not moving and drawn.get(w, (None,))[0] == key:
            continue
        c = windows.color(state, h, w, t, today.outside[i], curtain, kitchen_on)
        sparks = windows.fireworks(now, t, w)
        if sparks:
            c = windows.add(c, sparks)
        color = (min(255, int(c[0])), min(255, int(c[1])), min(255, int(c[2])))
        drawn[w] = (key, color)
        matrix[w] = color

    # The stairwell, by the second: people walking up and down, the front door
    second = (now - datetime.combine(today.day, datetime.min.time())).total_seconds() - days.START * 60
    for w, c in zip(building.stairs, today.stairwell.colors(second, today.outside[i], t)):
        if celebrating:
            c = windows.add(c, windows.fireworks(now, t, w) or (0, 0, 0))
        color = (min(255, int(c[0])), min(255, int(c[1])), min(255, int(c[2])))
        if drawn.get(w) != color:
            drawn[w] = color
            matrix[w] = color
