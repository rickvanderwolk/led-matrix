#!/usr/bin/env python3
"""
Flat: an apartment building at night, seen from across the street. Every LED is a window,
8 floors of 8 apartments. The building runs on the real clock: kitchens light up when people
get up, windows go dark when they leave for work, TVs flicker in the evening and the last
lights go out late at night.

Each apartment has a resident with their own rhythm (office worker, home worker, night shift,
retired, student, family) or stands empty. Their days follow from the date, so after a
restart the building shows the same people doing the same things.
"""

import math
import random
import time
from datetime import datetime, timedelta

from core import Matrix

matrix = Matrix()
settings = matrix.settings

W = H = 8
FPS = 15
SPEED = settings.get("speed", 1)  # 1 = real time; 60 = an hour per minute
SEED = settings.get("seed", 8)  # another seed, another building
LATITUDE = settings.get("latitude", 51.8)
LONGITUDE = settings.get("longitude", 5.6)
DAY_START = 4 * 60  # a resident's day runs from 04:00 to 04:00, so late nights belong to the evening

# What a lit window looks like, per activity
KITCHEN = (215, 225, 255)  # tube light, cool white
LAMP = (255, 95, 15)  # warm living room light, deep amber on the LEDs
SCREEN = (90, 120, 230)  # a monitor in a dark room
BATHROOM = (230, 235, 255)
BARE_BULB = (255, 225, 170)  # an empty apartment, no curtains or lampshade
DAY_GLASS = (16, 16, 24)  # daylight reflected in the glass: dim, so lit rooms still show
STRING_LIGHTS = [(255, 40, 20), (40, 255, 60), (255, 190, 30), (60, 80, 255)]
FIREWORKS = [(255, 60, 30), (60, 255, 90), (255, 220, 80), (120, 120, 255), (255, 80, 220)]

KINDS = {
    # how many apartments of each kind the building has (64 in total)
    "office": 16,
    "homework": 8,
    "night": 4,
    "retired": 10,
    "student": 8,
    "family": 12,
    "empty": 6,
}


def jitter(rng, minutes, spread):
    """A time in minutes (since midnight) that varies a little from day to day."""
    return minutes + rng.gauss(0, spread)


def plan_day(kind, rng, weekday):
    """
    What happens in one apartment on one day: a list of (minute, activity) from 04:00 onward.
    Minutes past midnight run on past 1440, so a late evening stays on the same day.
    """
    weekend = weekday >= 5
    friday_or_saturday = weekday in (4, 5)
    p = []

    def at(minute, activity):
        # Keep the order the day is written in, however the times vary
        if p:
            minute = max(minute, p[-1][0] + 2)
        p.append((minute, activity))

    if kind == "empty":
        if not weekend and rng.random() < 0.15:  # a viewing
            start = jitter(rng, 14 * 60, 120)
            at(start, "bare")
            at(start + rng.uniform(20, 45), "off")
        return p

    if kind == "office" and not weekend:
        up = jitter(rng, 6 * 60 + 45, 20)
        at(up, "kitchen")
        at(up + rng.uniform(30, 60), "off")  # off to work
        home = jitter(rng, 17 * 60 + 45, 40)
        at(home, "lamp")
        at(home + rng.uniform(15, 40), "cook")
        at(home + rng.uniform(70, 100), "tv")
        at(jitter(rng, 22 * 60 + 40, 30), "lamp")
        at(jitter(rng, 23 * 60 + 15, 30), "off")
    elif kind == "homework" and not weekend:
        up = jitter(rng, 7 * 60 + 30, 30)
        at(up, "kitchen")
        at(up + 30, "screen")
        at(jitter(rng, 12 * 60 + 30, 10), "kitchen")
        at(jitter(rng, 13 * 60 + 5, 10), "screen")
        at(jitter(rng, 17 * 60 + 30, 30), "cook")
        at(jitter(rng, 18 * 60 + 40, 20), "lamp")
        at(jitter(rng, 20 * 60, 30), "tv" if rng.random() < 0.6 else "screen")
        at(jitter(rng, 23 * 60 + 30, 40), "off")
    elif kind == "night":
        if weekend:
            at(jitter(rng, 13 * 60, 60), "kitchen")
            at(jitter(rng, 14 * 60, 30), "lamp")
            at(jitter(rng, 20 * 60, 60), "tv")
            at(jitter(rng, 26 * 60, 60), "off")
        else:
            at(jitter(rng, 6 * 60 + 40, 15), "bathroom")  # home from the night shift
            at(jitter(rng, 7 * 60 + 5, 10), "off")
            at(jitter(rng, 15 * 60, 30), "kitchen")
            at(jitter(rng, 16 * 60, 20), "tv")
            at(jitter(rng, 20 * 60, 20), "cook")
            at(jitter(rng, 21 * 60 + 30, 10), "off")  # off to work
    elif kind == "retired":
        up = jitter(rng, 6 * 60 + 30, 30)
        at(up, "kitchen")
        at(up + 40, "lamp")
        if rng.random() < 0.5:  # out for the day
            at(jitter(rng, 10 * 60, 30), "off")
            at(jitter(rng, 15 * 60, 60), "lamp")
        at(jitter(rng, 17 * 60, 20), "cook")
        at(jitter(rng, 18 * 60, 15), "tv")
        at(jitter(rng, 22 * 60, 30), "off")
    elif kind == "student":
        up = jitter(rng, 10 * 60 + 30, 60)
        at(up, "kitchen")
        at(up + 20, "screen" if rng.random() < 0.5 else "off")
        at(jitter(rng, 17 * 60, 60), "off")
        at(jitter(rng, 19 * 60, 60), "cook")
        if friday_or_saturday and rng.random() < 0.3:
            at(jitter(rng, 21 * 60 + 30, 30), "party")
            at(jitter(rng, 27 * 60, 40), "off")
        elif friday_or_saturday and rng.random() < 0.6:
            at(jitter(rng, 21 * 60, 30), "off")  # out
            at(jitter(rng, 26 * 60 + 30, 50), "bathroom")
            at(jitter(rng, 26 * 60 + 45, 50), "off")
        else:
            at(jitter(rng, 20 * 60, 30), "game")
            at(jitter(rng, 25 * 60 + 30, 60), "off")
    else:  # family, and everyone else at the weekend
        up = jitter(rng, (8 * 60 if weekend else 6 * 60 + 30), 25)
        at(up, "kitchen")
        if weekend:
            at(up + 60, "lamp")
            if rng.random() < 0.6:  # out for the day
                at(jitter(rng, 11 * 60, 60), "off")
                at(jitter(rng, 16 * 60 + 30, 60), "lamp")
        else:
            at(up + rng.uniform(50, 80), "off")  # school and work
            at(jitter(rng, 16 * 60, 60), "lamp")
        at(jitter(rng, 17 * 60 + 30, 20), "cook")
        at(jitter(rng, 18 * 60 + 30, 15), "lamp")
        at(jitter(rng, 20 * 60, 20), "tv")
        at(jitter(rng, 23 * 60 + (30 if weekend else 0), 30), "off")

    # Some evenings people go out: sports, friends, family
    if kind not in ("night", "student") and rng.random() < 0.25:
        out = jitter(rng, 19 * 60 + 30, 30)
        back = out + rng.uniform(90, 180)
        p[:] = [(m, a) for m, a in p if not out <= m < back]
        bedtime = not any(m > back for m, _ in p)
        p += [(out, "off"), (back, "lamp")]
        if bedtime:  # home after their usual bedtime: straight to bed
            p.append((back + rng.uniform(15, 40), "off"))

    # Someone gets up in the night
    if rng.random() < 0.12:
        night = jitter(rng, 27 * 60 + 30, 50)
        p += [(night, "bathroom"), (night + rng.uniform(2, 6), "off")]

    p.sort()
    return p


class Apartment:
    def __init__(self, index, kind, rng):
        self.index = index
        self.kind = kind
        self.seed = rng.randrange(1 << 30)
        # Every home has its own lamps, curtains and TV
        self.lamp = scale(mix(LAMP, (255, 160, 60), rng.random() * 0.5), rng.uniform(0.45, 0.7))
        self.curtain = rng.uniform(0.45, 1.0)  # how much light gets through
        self.string_lights = rng.random() < 0.25  # in December
        self.tv_seed = rng.random() * 1000
        self.plans = {}
        self.activity = "off"
        self.since = 0.0  # seconds the current activity has been going (for flickering tubes)

    def plan(self, day):
        if day not in self.plans:
            if len(self.plans) > 3:
                self.plans.clear()
            rng = random.Random(f"{self.seed}-{day.isoformat()}")
            self.plans[day] = plan_day(self.kind, rng, day.weekday())
        return self.plans[day]

    def activity_at(self, now):
        """What is going on behind this window at a moment in time."""
        minutes = now.hour * 60 + now.minute + now.second / 60
        day = now.date()
        if minutes < DAY_START:  # still the evening before
            day -= timedelta(days=1)
            minutes += 24 * 60
        activity = "off"
        for minute, a in self.plan(day):
            if minute > minutes:
                break
            activity = a
        return activity


def mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


def scale(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def add(c1, c2):
    return tuple(min(255, a + b) for a, b in zip(c1, c2))


def daylight(now):
    """0 at night, 1 in daylight, from the height of the sun at this place and time."""
    day_of_year = now.timetuple().tm_yday
    declination = math.radians(-23.44) * math.cos(2 * math.pi * (day_of_year + 10) / 365)
    utc_offset = (time.localtime().tm_gmtoff or 0) / 3600
    solar_hours = now.hour + now.minute / 60 - utc_offset + LONGITUDE / 15
    hour_angle = math.radians(15 * (solar_hours - 12))
    lat = math.radians(LATITUDE)
    sin_height = math.sin(lat) * math.sin(declination) + math.cos(lat) * math.cos(declination) * math.cos(hour_angle)
    height = math.degrees(math.asin(sin_height))
    return max(0.0, min(1.0, (height + 6) / 12))  # dark below -6 degrees, full daylight above 6


def tv_light(apartment, t):
    """A TV seen from outside: blue-white light that jumps at every cut and shimmers in between."""
    scene = int((t + apartment.tv_seed) / 2.5 + math.sin(t * 0.7 + apartment.tv_seed) * 0.8)
    rng = random.Random(scene * 7919 + apartment.index)
    level = rng.uniform(0.35, 1.0) * (0.9 + 0.1 * math.sin(t * 9 + apartment.index))
    tint = rng.choice([(80, 110, 255), (140, 160, 255), (200, 210, 255), (110, 140, 220), (255, 190, 150)])
    return scale(tint, level)


def window(apartment, activity, t, frame, now, light):
    """The color of one window."""
    if activity == "off":
        color = (0, 0, 0)
    elif activity in ("kitchen", "cook"):
        color = KITCHEN if activity == "kitchen" else mix(KITCHEN, apartment.lamp, 0.35)
        if apartment.since < 0.6 and int(apartment.since * 12) % 3 == 1:  # a tube flickering on
            color = scale(color, 0.2)
    elif activity == "lamp":
        color = apartment.lamp
    elif activity == "tv":
        color = add(scale(apartment.lamp, 0.3), tv_light(apartment, t))
    elif activity == "screen":
        color = scale(SCREEN, 0.55 + 0.05 * math.sin(t * 0.3 + apartment.index))
    elif activity == "game":
        color = scale(hue(t * 0.05 + apartment.index * 0.1), 0.7)
    elif activity == "party":
        beat = int(t * 2.1)
        color = scale(hue(random.Random(beat * 31 + apartment.index).random()), 0.6 + 0.4 * (beat % 2))
    elif activity == "bathroom":
        color = BATHROOM
    elif activity == "bare":
        color = BARE_BULB
    else:
        color = (0, 0, 0)

    if activity not in ("bare", "party"):
        color = scale(color, apartment.curtain)

    # In December, string lights in some windows, on from dusk whether anyone is home or not
    if apartment.string_lights and now.month == 12 and now.day >= 6 and light < 0.5 and now.hour >= 16:
        k = int(t / 1.5 + apartment.index) % len(STRING_LIGHTS)
        color = add(scale(color, 0.7), scale(STRING_LIGHTS[k], 0.35))

    # Daylight on the glass makes the light behind it hard to see
    glass = mix((0, 0, 0), scale(DAY_GLASS, 0.8 + 0.4 * ((apartment.index * 37) % 7) / 7), light)
    return add(glass, scale(color, 1 - 0.5 * light))


def hue(h):
    h = (h % 1) * 6
    i = int(h)
    f = h - i
    return [(255, int(255 * f), 0), (int(255 * (1 - f)), 255, 0), (0, 255, int(255 * f)),
            (0, int(255 * (1 - f)), 255), (int(255 * f), 0, 255), (255, 0, int(255 * (1 - f)))][i % 6]


def fireworks(now, t, i):
    """New Year: the first minutes of the year, fireworks reflected in every window."""
    if not (now.month == 1 and now.day == 1 and now.hour == 0 and now.minute < 20):
        return None
    burst = int(t * 1.3)
    rng = random.Random(burst)
    cx, cy = rng.uniform(-2, 9), rng.uniform(-2, 4)
    x, y = i % W, i // W
    fade = 1 - (t * 1.3 - burst)
    near = max(0.0, 1 - math.hypot(x - cx, y - cy) / 7)
    return scale(rng.choice(FIREWORKS), near * fade)


rng = random.Random(SEED)
kinds = [kind for kind, count in KINDS.items() for _ in range(count)]
rng.shuffle(kinds)
apartments = [Apartment(i, kind, rng) for i, kind in enumerate(kinds)]

start = datetime.now()
if "start" in settings:  # e.g. "18:30", handy to watch the evening in the visualizer
    hours, minutes = (int(v) for v in settings["start"].split(":"))
    start = start.replace(hour=hours, minute=minutes, second=0)

for frame in matrix.frames(fps=FPS):
    t = frame / FPS  # seconds this mode has been running
    now = start + timedelta(seconds=t * SPEED)
    light = daylight(now)
    for a in apartments:
        activity = a.activity_at(now)
        if activity != a.activity:
            a.activity, a.since = activity, 0.0
        else:
            a.since += 1 / FPS
        color = window(a, activity, t, frame, now, light)
        sparks = fireworks(now, t, a.index)
        if sparks:
            color = add(color, sparks)
        matrix[a.index] = color
