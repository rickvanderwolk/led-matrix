"""
What one flat does to the flats around it. Walls and floors are thin: a party after half past ten
or a baby crying in the night can wake the people next door, above or below. They lie awake with
the bedside lamp or their phone on, and now and then someone gets dressed and walks over to
complain, which shows in the stairwell. The lost sleep counts like any other short night.

Runs after every flat's day has been planned, so both sides of a wall agree.
"""

from fate import salt

import days

LATE = 22 * 60 + 30  # noise before this is just life
NOISE = {"party": 1.0, "festive": 0.5, "guests": 0.3}


def columns(flat):
    return {w % 8 for w in flat.windows}


def next_to(a, b):
    """Flats that share a wall or a floor."""
    if a is b:
        return False
    ca, cb = columns(a), columns(b)
    if a.floor == b.floor:
        return min(cb) == max(ca) + 1 or min(ca) == max(cb) + 1
    return abs(a.floor - b.floor) == 1 and bool(ca & cb)


def noises(plan):
    """(start, end, kind, strength) of what can be heard through the walls tonight."""
    out = []
    for person, segments in plan.get("people", {}).items():
        for start, end, place, activity in segments:
            if place == "away":
                continue
            if activity in NOISE and end > LATE:
                out.append((max(start, LATE), end, activity, NOISE[activity]))
            elif activity == "baby" and (start >= 23 * 60 or start < 6 * 60 + 30):  # in the night only
                out.append((start, end, "baby", 0.18))
    # Everyone at a party is the same noise: merge what overlaps
    out.sort()
    merged = []
    for n in out:
        if merged and n[2] == merged[-1][2] and n[0] <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], n[1]), n[2], n[3])
        else:
            merged.append(n)
    return merged


def can_leave(person, household, day):
    """Only walks over to complain when no young child would be left without an adult."""
    if any(m.age(day) < 12 for m in household.members):
        return sum(1 for m in household.adults(day) if m is not person) >= 1
    return True


def disturb(building, plans, day):
    """Let the noise of tonight wake the neighbours. Changes plans in place."""
    rng = days.rng_for(building.seed, "neighbours", day.toordinal(), salt(day))
    flats = [f for f in building.flats if f.household]
    for source in flats:
        heard = noises(plans[source.label])
        if not heard:
            continue
        for flat in flats:
            if not next_to(source, flat):
                continue
            h = flat.household
            for person, segments in plans[flat.label]["people"].items():
                age = person.age(day)
                if age < 14:
                    continue  # children sleep through it
                for start, end, kind, strength in heard:
                    woken = wake(person, segments, start, end, kind, strength, rng)
                    if woken is None:
                        continue
                    at, until = woken
                    notes = plans[flat.label]["notes"]
                    what = "the party" if kind in ("party", "festive") else "the guests" if kind == "guests" else "the baby"
                    notes.append((at, f"{person.name} woken by {what} in {source.label}"))
                    complain = kind != "baby" and age >= 25 and end - at > 40 and can_leave(person, h, day) \
                        and rng.random() < 0.25 + 0.3 * person.mind["debt"] / 300
                    activity = "phone" if age < 45 else "read"
                    if complain:
                        go = at + rng.uniform(8, 20)
                        back = go + rng.uniform(3, 7)
                        insert(segments, at, go, activity)
                        insert(segments, go, back, f"complaining in {source.label}", away=True)
                        insert(segments, back, min(until, back + rng.uniform(5, 15)), activity)
                        notes.append((go, f"{person.name} goes to complain at {source.label}"))
                        plans[source.label]["notes"].append((go + 1, f"the neighbours from {flat.label} complain about the noise"))
                    else:
                        insert(segments, at, until, activity)
            plans[flat.label]["notes"].sort()
        plans[source.label]["notes"].sort()


def wake(person, segments, start, end, kind, strength, rng):
    """When the noise wakes this person, and until when they lie awake; None if they sleep on."""
    for s0, e0, place, activity in segments:
        if activity != "sleep" or e0 <= start or s0 >= end:
            continue
        a, b = max(s0 + 10, start), min(e0 - 5, end)
        if b - a < 5:
            continue
        chance = strength * (0.25 + 0.5 * person.restless) * min(1.0, (b - a) / 60 + 0.3)
        if rng.random() >= chance:
            return None
        at = rng.uniform(a, min(b, a + 45))
        if kind == "baby":
            return at, min(e0 - 2, at + rng.uniform(4, 15))
        return at, min(e0 - 2, max(at + 10, min(end + rng.uniform(5, 25), at + 120)))
    return None


def insert(segments, start, end, activity, away=False):
    """Cut a stretch of being awake (or out) into the sleep that covers it."""
    if end - start < 1:
        return
    for i, (s0, e0, place, act) in enumerate(segments):
        if act == "sleep" and s0 <= start < e0:
            end = min(end, e0)
            middle = (start, end, "away" if away else place, activity)
            parts = [(s0, start, place, "sleep"), middle, (end, e0, place, "sleep")]
            segments[i:i + 1] = [p for p in parts if p[1] - p[0] > 0]
            return
