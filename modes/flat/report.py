#!/usr/bin/env python3
"""
Look inside the building without the LEDs: who lives where, what happened lately, and a day
per flat as a timeline.

    python3 modes/flat/report.py                      # residents and recent events today
    python3 modes/flat/report.py --flat 3.02          # one flat's day: people and windows
    python3 modes/flat/report.py --date 2026-12-24 --all
    python3 modes/flat/report.py --history            # everything since 1974

Window timeline, one character per 15 minutes from 04:00:
    .  dark   L lamp   C ceiling light   K kitchen   T TV   S screen   G games   b bedside lamp
    h  hall light (someone up in the night)   p phone   * Christmas tree   c candles
    n  night light   a aquarium   B bare bulb   W work lights
    ~  closed curtains; a lowercase letter is a light behind closed curtains
"""

import argparse
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import days  # noqa: E402
import fate  # noqa: E402
import life  # noqa: E402
import nl  # noqa: E402
import stairs  # noqa: E402
import windows  # noqa: E402

LETTERS = [("bare", "B"), ("work", "W"), ("ceiling", "C"), ("tv:", "T"), ("game", "G"), ("kitchen", "K"),
           ("screen", "S"), ("lamp", "L"), ("bedside", "b"), ("phone", "p"), ("hall", "h"), ("tree:", "*"),
           ("candles", "c"), ("nightlight", "n"), ("aquarium", "a")]


def letter(state):
    sources, curtain, net = state
    names = [name for name, strength in sources if strength >= 0.5]
    for key, ch in LETTERS:
        if any(n.startswith(key) for n in names):
            return ch
    return "."


def timeline(states):
    out = ""
    for i in range(0, days.SPAN, 15):
        state = states[i]
        ch = letter(state)
        out += ch if not state[1] else ("~" if ch == "." else ch.lower() if ch.isupper() else ch)
    return out


def mood(h):
    """How the adults are doing, in short: tired, lonely, stressed or recovering."""
    marks = []
    for m in h.members:
        mind = m.mind
        words = [w for w, on in (("tired", mind["debt"] > 90), ("wants company", mind["social"] > 0.8),
                                 ("stressed", mind["stress"] > 0.6), ("recovering", mind["recovering"] > 0)) if on]
        if words:
            marks.append(f"{m.name}: {', '.join(words)}")
    return f"  [{'; '.join(marks)}]" if marks else ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", default=None, help="YYYY-MM-DD (default: today)")
    ap.add_argument("--seed", type=int, default=8)
    ap.add_argument("--flat", help="show one flat's day, e.g. 3.02")
    ap.add_argument("--all", action="store_true", help="show every flat's day")
    ap.add_argument("--history", action="store_true", help="list every life event since the building was finished")
    ap.add_argument("--config", help="config.json of the building, to read its fate next to it")
    ap.add_argument("--latitude", type=float, default=51.8)
    ap.add_argument("--longitude", type=float, default=5.6)
    a = ap.parse_args()

    day = date.fromisoformat(a.date) if a.date else (datetime.now() - timedelta(hours=4)).date()
    # Read the building's fate if there is one, but never decide it: days to come stay open
    config_dir = os.path.dirname(os.path.abspath(a.config)) if a.config else \
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    fate.use(fate.Fate(os.path.join(config_dir, f"flat-{a.seed}.fate"), write=False))
    building = life.Building(a.seed)
    days.catch_up(building, day)
    social = days.social_day(building, day)

    clouds = nl.cloudiness(a.seed, day)
    start = datetime(day.year, day.month, day.day, 4)
    outside = [nl.outside_light(nl.sun_position(start + timedelta(minutes=i), a.latitude, a.longitude)[0], clouds)
               for i in range(days.SPAN)]
    extra = [x for x in (nl.holiday(day), nl.school_holiday(day)) if x]
    print(f"{day:%A %d %B %Y}" + (f" ({', '.join(extra)})" if extra else "") + f", clouds {clouds:.0%}")
    sunrise = next((i for i in range(days.SPAN) if outside[i] > 0.28), None)
    sunset = next((i for i in range(days.SPAN - 1, 0, -1) if outside[i] > 0.28), None)
    if sunrise is not None:
        print(f"light from about {days.clock(days.START + sunrise)} to {days.clock(days.START + sunset)}")
    print()

    events = building.events if a.history else building.events[-12:]
    print("Life events" + (" since 1974" if a.history else ", most recent"))
    for d, label, text in events:
        print(f"  {d} {label:5} {text}")
    print()

    print("    hour  " + "".join(f"{(4 + k) % 24:<4d}" for k in range(24)))
    previous = {}
    yesterday = day - timedelta(days=1)
    for flat in building.flats:
        plan = days.build_household_day(building, flat, day, outside, None, social)
        states = windows.states(flat, plan, outside, day, a.seed)
        who = (flat.household.describe(day) + mood(flat.household)) if flat.household else \
            f"empty since {flat.vacancy['since']} ({flat.vacancy['reason']})" if flat.vacancy else "empty"
        for k, (w, room) in enumerate(zip(flat.windows, flat.rooms)):
            label = flat.label if k == 0 else ""
            print(f"{label:5} {room[:6]:6} {timeline(states[w])}" + (f"  {who}" if k == 0 else ""))
        if a.all or a.flat == flat.label:
            for person, segments in plan["people"].items():
                print(f"      {person.name} ({person.age(day)}, {person.job}):")
                merged = []
                for s, e, place, act in segments:
                    if merged and merged[-1][2:] == (place, act):
                        merged[-1] = (merged[-1][0], e, place, act)
                    else:
                        merged.append((s, e, place, act))
                print("        " + ", ".join(f"{days.clock(s)} {act}" + (f" ({place})" if place not in ("away",) else " (out)")
                                             for s, e, place, act in merged))
            for minute, text in plan["notes"]:
                print(f"      {days.clock(minute)} {text}")
            print()
    walks = []
    for flat in building.flats:
        walks += stairs.walks(flat, days.build_household_day(building, flat, day, outside, None, social), day)
    starts = [0] * (days.SPAN // 15)
    for second, _, _, _ in walks:
        starts[min(len(starts) - 1, int(second // 900))] += 1
    print(f"{'':5} {'stairs':6} " + "".join("." if n == 0 else str(min(9, n)) for n in starts)
          + "  (walks through the stairwell per quarter)")


if __name__ == "__main__":
    main()
