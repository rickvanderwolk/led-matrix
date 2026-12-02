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

import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # the mode's own modules

from core import Matrix  # noqa: E402

import days  # noqa: E402
import life  # noqa: E402
import nl  # noqa: E402
import windows  # noqa: E402

matrix = Matrix()
settings = matrix.settings

FPS = 15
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
        self.ends = {}
        passes = []
        for flat in building.flats:
            carry = previous.ends.get(flat.label) if previous else None
            plan = days.build_household_day(building, flat, day, self.outside, carry)
            self.ends[flat.label] = plan["ends"]
            self.states.update(windows.states(flat, plan, self.outside, day, SEED))
            for w in flat.windows:
                self.households[w] = flat.household
            passes += plan["passes"]
            self.notes += [(minute, flat.label, text) for minute, text in plan["notes"]]
        if building.entrance is not None:
            self.states[building.entrance] = windows.entrance_states(sorted(passes), self.outside)
            self.households[building.entrance] = None
        self.notes.sort()


def plan_day(moment):
    return (moment - timedelta(minutes=days.START)).date()


start = datetime.now()
if "start" in settings:  # e.g. "18:30", handy to watch the evening in the visualizer
    hours, minutes = (int(v) for v in str(settings["start"]).split(":"))
    start = start.replace(hour=hours, minute=minutes, second=0, microsecond=0)

building = life.Building(SEED)
building.advance(plan_day(start) - timedelta(days=1))
yesterday = Today(building, plan_day(start) - timedelta(days=1), None)
building.advance(plan_day(start))
building.events_seen = len(building.events)
today = Today(building, plan_day(start), yesterday)

if JOURNAL != "off":
    print(f"Flat (seed {SEED}), built in {life.BUILT.year}: {len(building.households())} households, "
          f"{sum(len(h.members) for h in building.households())} people")
    for flat in building.flats:
        who = flat.household.describe(today.day) if flat.household else "empty"
        print(f"  {flat.label} ({flat.size} window{'s' if flat.size > 1 else ''}): {who}")
    for day_, label, text in building.events[-5:]:
        print(f"  recently: {day_} {label} {text}")

shown = {}  # per window: the curtain as it's shown and how long the kitchen light has been on
next_note = None

for frame in matrix.frames(fps=FPS):
    t = frame / FPS
    now = start + timedelta(seconds=t * SPEED)
    if plan_day(now) != today.day:
        building.advance(plan_day(now))
        today = Today(building, plan_day(now), today)
        next_note = 0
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

    for w, timeline in today.states.items():
        state = timeline[i]
        h = today.households[w]
        curtain, kitchen_on = shown.get(w, (state[1], 99.0))
        step = 1 / (FPS * CURTAIN_SECONDS)
        curtain = min(state[1], curtain + step) if state[1] > curtain else max(state[1], curtain - step)
        has_kitchen = any(name == "kitchen" for name, _ in state[0])
        kitchen_on = kitchen_on + 1 / FPS if has_kitchen else 0.0
        shown[w] = (curtain, kitchen_on)
        c = windows.color(state, h, w, t, today.outside[i], curtain, kitchen_on)
        sparks = windows.fireworks(now, t, w)
        if sparks:
            c = windows.add(c, sparks)
        matrix[w] = (min(255, int(c[0])), min(255, int(c[1])), min(255, int(c[2])))
