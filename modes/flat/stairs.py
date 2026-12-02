"""
The stairwell: a column of landing windows above the front door.

Everyone who goes out or comes home walks the stairs, and every landing has a motion-sensor light
that stays on for a little while after someone passed. Seen from across the street, a light climbs
the building floor by floor and a few seconds later a window comes on. Neighbours visiting each
other walk from landing to landing without using the front door.

Unlike the windows, which change per minute, the stairwell works in seconds.
"""

import bisect
import math
import random
import re

from days import END, START
from windows import DAY_GLASS, ENTRANCE, scale

UP = 11.0  # seconds per floor going up
DOWN = 7.5  # and going down
LANDING_HOLD = 45  # seconds a landing light stays on after the last person passed
DOOR_HOLD = 90  # the entrance hall stays lit a little longer
FADE = 1.5  # seconds the light takes to dim when the timer runs out
VISIT = re.compile(r" in (\d+)\.\d\d$")  # "visiting friends in 5.01"


def pace(person, day):
    """Seconds-per-floor factor: children run, the very old take their time."""
    if person is None:
        return 1.0
    age = person.age(day)
    if age < 13:
        return 0.75
    if age >= 80:
        return 1.8
    if age >= 70:
        return 1.35
    return 1.0


def walks(flat, plan, day):
    """
    Every walk through the stairwell for one flat's plan day: (second of the plan day at which
    the walk starts, from floor, to floor, pace). Floor 0 is the entrance hall; going out means
    walking down to it, coming home means starting there.
    """
    out = []
    home = flat.floor

    def walk(minute, a, b, factor):
        if START < minute < END:
            out.append(((minute - START) * 60, a, b, factor))

    for person, segments in plan.get("people", {}).items():
        factor = pace(person, day)
        for start, end, place, activity in segments:
            if place != "away":
                continue
            visit = VISIT.search(activity)
            there = int(visit.group(1)) if visit else 0
            walk(start, home, there, factor)
            # Coming back: start on the way so the window comes on when they're in
            climb = abs(home - there) * (UP if home > there else DOWN) * factor / 60
            walk(end - climb, there, home, factor)
    for start, end, _ in plan.get("vacant", []):
        walk(start - home * UP / 60, 0, home, 1.0)
        walk(end, home, 0, 1.0)
    return out


class Stairwell:
    """When each landing is lit during one plan day, and its color at any second."""

    def __init__(self, building, walks_today, seed):
        rng = random.Random(f"{seed}-stairwell")
        self.tube = rng.random() < 0.5  # old fluorescent tubes or newer LED fittings
        self.light = (215, 230, 255) if self.tube else (255, 205, 150)
        self.floors = len(building.stairs)
        passes = [[] for _ in range(self.floors)]
        for second, a, b, factor in walks_today:
            step = (UP if b > a else DOWN) * factor
            direction = 1 if b > a else -1
            for k, floor in enumerate(range(a, b + direction, direction)):
                passes[floor].append(second + k * step)
        self.passes = [sorted(p) for p in passes]

    def level(self, floor, second):
        """How bright a landing is: 1 while lit, fading out after its timer, flickering on for tubes."""
        times = self.passes[floor]
        k = bisect.bisect_right(times, second) - 1
        if k < 0:
            return 0.0
        hold = DOOR_HOLD if floor == 0 else LANDING_HOLD
        # The timer restarts with everyone passing; find when this lit spell began
        start = k
        while start > 0 and times[start] - times[start - 1] < hold + FADE:
            start -= 1
        since = second - times[k]
        if since >= hold + FADE:
            return 0.0
        if since > hold:
            return 1 - (since - hold) / FADE
        on = second - times[start]
        if self.tube and on < 0.8 and int(on * 12) % 3 == 1:
            return 0.15
        return 1.0

    def colors(self, second, outside, t):
        """A color per stairwell window, ground floor (the entrance hall) first."""
        out = []
        for floor in range(self.floors):
            lit = self.level(floor, second)
            glass = scale(DAY_GLASS, outside * 1.3)  # frosted glass catches more daylight
            if floor == 0:
                night = 0.2 if outside < 0.3 else 0.0  # the hall is never quite dark at night
                c = scale(ENTRANCE, 0.85 * max(night, lit))
            else:
                c = scale(self.light, 0.45 * lit)
            if lit and self.tube and floor:
                c = scale(c, 0.97 + 0.03 * math.sin(t * 50 + floor))
            out.append(tuple(g + v * (1 - 0.55 * outside) for g, v in zip(glass, c)))
        return out

