"""
A day in the building, minute by minute.

Every person gets a day plan: when they wake, leave, come home, cook, watch TV, go to bed and get
up in the night. Plans start from habits (work hours, commute, bedtime, chronotype) and vary
from day to day, and they depend on each other: whoever is home first cooks, dinner waits for
the late train, a sick child keeps a parent home.

A plan day runs from 04:00 to 04:00, so a late night belongs to the evening before it.
Minutes in a plan are counted from midnight of the plan day: 240 is 04:00, 1440 is the next
midnight, 1680 is 04:00 the next day.
"""

import random
from datetime import timedelta

import nl
from fate import salt

START = 4 * 60
END = START + 24 * 60
SPAN = 24 * 60

# Care shifts: a three-week rota of early, late and night shifts
ROTA = "EEELL--NNN---EELLL---"
SHIFTS = {"E": (7 * 60, 15 * 60 + 30), "L": (15 * 60, 23 * 60 + 30), "N": (23 * 60, 31 * 60 + 30)}
SPECIAL_DAYS = {(12, 5): "sinterklaas", (12, 24): "christmas eve", (12, 25): "christmas", (12, 26): "boxing day",
                (12, 31): "new year's eve"}


def rng_for(*parts):
    return random.Random("-".join(str(p) for p in parts))


def clock(minute):
    minute = int(minute) % (24 * 60)
    return f"{minute // 60:02d}:{minute % 60:02d}"


# Absences that last days: holidays and illness

def vacation(h, day):
    """'away', or None. Families go in the school holidays, others when it suits them."""
    plan = _vacations(h, day.year)
    for first, last in plan:
        if first <= day <= last:
            return "away"
    return None


_vacation_cache = {}


def _vacations(h, year):
    key = (h.id, year, salt(nl.date(year, 1, 1)))
    if key not in _vacation_cache:
        rng = rng_for(h.vacation_seed, year, salt(nl.date(year, 1, 1)))
        trips = []
        has_school_kids = any(4 <= m.age(nl.date(year, 7, 1)) < 18 for m in h.members)
        oldest = max(m.age(nl.date(year, 7, 1)) for m in h.members)
        holidays = nl.school_holidays(year)
        if has_school_kids:
            summer = next(s for s in holidays if s[2] == "summer holidays")
            start = summer[0] + timedelta(days=7 * rng.randrange(4))
            trips.append((start, start + timedelta(days=rng.choice([13, 16, 20]))))
            if rng.random() < 0.5:
                other = rng.choice([s for s in holidays if s[2] in ("spring break", "May holidays", "autumn break")])
                trips.append((other[0] + timedelta(days=1), other[0] + timedelta(days=rng.choice([4, 6, 7]))))
        elif rng.random() < (0.75 if oldest < 75 else 0.35):
            months = [5, 6, 9] if oldest >= 60 else [4, 5, 6, 7, 8, 9, 10]
            for _ in range(rng.choice([1, 1, 2])):
                start = nl.date(year, rng.choice(months), rng.randint(1, 20))
                trips.append((start, start + timedelta(days=rng.choice([4, 7, 9, 14]))))
        _vacation_cache[key] = trips
        if len(_vacation_cache) > 500:
            _vacation_cache.clear()
            _vacation_cache[key] = trips
    return _vacation_cache[key]


def sick(p, day):
    """Ill at home today: spells of a few days, more often in winter and for small children."""
    winter = day.month in (11, 12, 1, 2, 3)
    rate = (0.004 + 0.008 * (1 - p.health)) * (1.8 if winter else 1.0) * (2.0 if p.age(day) < 6 else 1.0)
    for back in range(6):
        start = day - timedelta(days=back)
        rng = rng_for(p.seed, "sick", start.toordinal(), salt(start))
        if rng.random() < rate and rng.randint(1, 6) > back:
            return True
    return False


# One person's skeleton: the fixed points of their day

class Skeleton:
    def __init__(self):
        self.wake = 7 * 60
        self.bed = 23 * 60
        self.blocks = []  # (leave, back, reason, note): time away from home
        self.home_work = None  # (start, end) working from home
        self.status = "free"  # work, free, sick, vacation...
        self.night_shift_before = False


def busy_week(p, day):
    """Now and then a week with deadlines and overtime."""
    if p.job not in ("office", "technical", "teacher", "freelance", "care"):
        return False
    monday = day - timedelta(days=day.weekday())
    return rng_for(p.seed, "busy", monday.toordinal(), salt(monday)).random() < 0.1


def work_block(p, day, rng, ctx):
    """When someone is out for work or school today, or works at home: (leave, back, reason, note)."""
    extra = ""
    wd = day.weekday()
    holiday = ctx["holiday"]
    job = p.job
    if job in ("none", "retired", "toddler"):
        return None
    if job == "care":
        code = ROTA[(day.toordinal() + p.shift_offset) % len(ROTA)]
        if code == "-":
            return None
        start, end = SHIFTS[code]
        reason = {"E": "early shift", "L": "late shift", "N": "night shift"}[code]
    elif job == "hospitality":
        if wd not in p.workdays or day.month == 1 and day.day == 1:
            return None
        start = p.start + rng.gauss(0, 15)
        end = rng.uniform(23 * 60, 25 * 60 + 30) if wd in (4, 5) else rng.uniform(22 * 60 + 30, 24 * 60)
        reason = "work"
    elif job == "retail":
        if wd not in p.workdays or holiday in ("Christmas", "Boxing Day", "New Year's Day", "Easter"):
            return None
        start = p.start
        end = start + 8 * 60 + 30
        if wd in (3, 4) and rng.random() < 0.35:
            end = 21 * 60 + 15  # late shopping night
        reason = "work"
    elif job == "teacher":
        if not nl.is_school_day(day) or wd not in p.workdays:
            return None
        start = 8 * 60
        end = 13 * 60 + 30 if wd == 2 else 16 * 60 + rng.uniform(0, 60)
        reason = "work"
    elif job in ("primary", "secondary"):
        if not nl.is_school_day(day):
            return None
        if job == "primary":
            start = 8 * 60 + 30
            end = 12 * 60 + 15 if wd == 2 else 15 * 60
        else:
            r = rng_for(p.seed, "timetable", day.year, wd)
            start = r.choice([8 * 60 + 30, 8 * 60 + 30, 9 * 60 + 20, 10 * 60 + 10])
            end = r.choice([13 * 60 + 30, 14 * 60 + 20, 15 * 60 + 10, 16 * 60])
        reason = "school"
    elif job == "student":
        if wd not in p.workdays or nl.school_holiday(day) == "summer holidays" or holiday:
            return None
        start = rng.choice([8 * 60 + 45, 10 * 60 + 45, 13 * 60 + 15])
        end = start + rng.choice([2, 3.5, 5.5, 7]) * 60
        reason = "classes"
    elif job == "freelance":
        if wd >= 5 or holiday:
            return None
        start = 9 * 60 + rng.gauss(0, 40) + p.chrono
        end = start + rng.uniform(6, 9) * 60
        if wd != p.away_day:
            return ("home", start, end)
        reason = "a client"
    else:  # office, technical
        if wd not in p.workdays or holiday:
            return None
        start = p.start + rng.gauss(0, 10) + p.punctual
        end = start + p.hours + rng.gauss(0, 20) - (40 if wd == 4 else 0)
        if busy_week(p, day) and wd < 4:
            end += rng.uniform(40, 120)
            extra = "overtime, a busy week"
        if wd in p.home_days:
            return ("home", start, end)
        reason = "work"

    mode, minutes = p.commute
    there = minutes * rng.lognormvariate(0, 0.12)
    back = minutes * rng.lognormvariate(0, 0.15)
    note = extra
    if mode == "train" and rng.random() < 0.05:
        delay = rng.randint(15, 45)
        back += delay
        note = f"train {delay} min late"
    elif mode == "car" and rng.random() < 0.08:
        delay = rng.randint(10, 35)
        back += delay
        note = f"stuck in traffic for {delay} min"
    if job not in ("primary", "secondary") and rng.random() < 0.15:
        back += rng.uniform(15, 40)
        note = note or "groceries on the way home"
    return (start - there, end + back, reason, note)


def skeleton(p, h, day, ctx, estimate=False):
    """The fixed points of someone's day. With estimate, only the wake time is needed."""
    rng = rng_for(p.seed, day.toordinal(), salt(day))
    s = Skeleton()
    age = p.age(day)
    wd = day.weekday()
    weekend_morning = wd >= 5 or ctx["holiday"]
    if ctx["vacation"]:
        s.status = "vacation"
        s.blocks = [(START, END, "vacation", "")]
        return s

    yesterday = day - timedelta(days=1)
    if p.job == "care" and ROTA[(yesterday.toordinal() + p.shift_offset) % len(ROTA)] == "N":
        s.night_shift_before = True

    is_sick = sick(p, day)
    work = None if is_sick else work_block(p, day, rng, ctx)

    # Waking up
    if s.night_shift_before:
        s.wake = rng.gauss(14 * 60 + 30, 30)  # slept through the morning
    elif work and work[0] != "home":
        routine = rng.gauss(50, 8) + (15 if len(h.members) > 2 else 0) - (12 if age < 30 else 0)
        s.wake = work[0] - routine
    elif age < 4:
        s.wake = rng.gauss(6 * 60 + 50, 20)
    elif age < 12:
        s.wake = rng.gauss(7 * 60 + (40 if weekend_morning else 10), 15)
    elif age < 18:
        s.wake = rng.gauss(10 * 60 + 15 if weekend_morning else 7 * 60 + 20, 35)
    else:
        base = 7 * 60 + 15 + p.chrono
        if weekend_morning:
            base += 60 + (75 if age < 30 else 0)
        if age >= 65:
            base -= 30
        if weekend_morning or not work:
            base += min(90, p.mind["debt"] * 0.6)  # sleeping in after short nights
        if work and work[0] == "home":
            base = min(base, work[1] - 35)
        s.wake = rng.gauss(base, 20)
    if estimate:
        return s

    # Leaving and coming home
    if is_sick:
        s.status = "sick"
    elif work and work[0] == "home":
        s.status = "home work"
        s.home_work = (work[1], work[2])
    elif work:
        s.status = "work"
        s.blocks.append(work)

    # Going to bed: by habit, earlier for an early start tomorrow, later before a free day
    tomorrow = day + timedelta(days=1)
    free_tomorrow = tomorrow.weekday() >= 5 or nl.holiday(tomorrow)
    if age < 4:
        bed = 19 * 60 + 10 * age
    elif age < 12:
        bed = 19 * 60 + 12 * (age - 4) + (30 if free_tomorrow else 0)
    elif age < 18:
        bed = 21 * 60 + 20 * (age - 12) + (60 if free_tomorrow else 0) + p.chrono * 0.5
    else:
        bed = 23 * 60 + p.chrono * 0.8 + (25 if age < 30 else 0) - (35 if age >= 65 else 0)
        if free_tomorrow:
            bed += 45 if age < 50 else 20
    next_ctx = dict(ctx, holiday=nl.holiday(tomorrow), vacation=False)
    next_wake = skeleton(p, h, tomorrow, next_ctx, estimate=True).wake + SPAN
    if age >= 18:
        bed = min(bed, next_wake - p.sleep_need + 25)
    if age >= 12:
        mind = p.mind
        bed -= min(60, max(0, mind["debt"] - 45) * 0.5)  # tired: early to bed
        bed += mind["stress"] * 25  # a busy head goes to bed later
        if mind["recovering"]:
            bed -= 30
    bed = rng.gauss(bed, 15 if age < 12 else 25)
    if is_sick:
        bed -= 45
    s.bed = max(bed, (s.blocks[-1][1] + 20) if s.blocks else 0)
    if s.blocks and s.blocks[-1][2] == "night shift":
        s.bed = None  # at work all night
    return s


def build_household_day(building, flat, day, sky, previous_ends=None, social=None):
    """
    Plans for everyone in a flat for one plan day.

    Returns {"people": {person: [(start, end, place, activity)]}, "notes": [(minute, text)],
             "passes": [minutes someone used the entrance], "ends": {person.id: carry-over}}
    """
    h = flat.household
    if h is None:
        return vacant_day(building, flat, day)
    ctx = {"holiday": nl.holiday(day), "vacation": vacation(h, day) == "away",
           "special": SPECIAL_DAYS.get((day.month, day.day)),
           "school_holiday": nl.school_holiday(day)}
    if day == nl.kings_day(day.year):
        ctx["special"] = "king's day"
    rng = rng_for(h.seed, day.toordinal(), salt(day))
    notes = []
    members = sorted(h.members, key=lambda m: m.born)
    skel = {m: skeleton(m, h, day, ctx) for m in members}
    adults = [m for m in members if m.age(day) >= 18]
    children = [m for m in members if m.age(day) < 18]

    moving_day = flat.moved_in == day
    if ctx["vacation"]:
        first = vacation(h, day - timedelta(days=1)) != "away"
        last = vacation(h, day + timedelta(days=1)) != "away"
        if first:
            notes.append((rng.uniform(7 * 60, 10 * 60), "leaving on holiday"))
        if last:
            notes.append((rng.uniform(16 * 60, 21 * 60), "back from holiday"))

    # Children: daycare, after-school care and someone staying home when they're ill
    def home_at(m, minute):
        s = skel[m]
        if s.status == "vacation":
            return False
        return not any(a <= minute < b for a, b, *_ in s.blocks)

    for c in children:
        s = skel[c]
        if s.status == "vacation":
            continue
        age = c.age(day)
        if s.status == "sick" and adults:
            carer = min(adults, key=lambda a: 0 if not skel[a].blocks else 1 if a.job in ("office", "freelance") else 2)
            if skel[carer].blocks:
                skel[carer].blocks = []
                if skel[carer].bed is None:  # was going to work the night
                    skel[carer].bed = rng.gauss(23 * 60, 20)
                skel[carer].status = "home work" if carer.job in ("office", "freelance") else "free"
                if skel[carer].status == "home work":
                    skel[carer].home_work = (9 * 60, 16 * 60 + 30)
                notes.append((8 * 60, f"{carer.name} stays home with {c.name}, who is ill"))
            continue
        if age < 4:
            working = [a for a in adults if skel[a].blocks and skel[a].blocks[0][2] not in ("night shift",)]
            if adults and len(working) == len(adults):
                leave = min(skel[a].blocks[0][0] for a in working)
                back = min(skel[a].blocks[0][1] for a in working)
                s.blocks = [(leave, back, "daycare", "")]
        elif c.job == "primary" and s.blocks:
            leave, back, reason, note = s.blocks[0]
            if adults and not any(home_at(a, back + 5) for a in adults):
                pickup = min(skel[a].blocks[0][1] for a in adults if skel[a].blocks) + 10
                s.blocks[0] = (leave, max(back, pickup), "school and after-school care", "")
        # A weekly hobby after school or in the evening
        if c.hobby and c.hobby[0] == day.weekday() and s.status != "sick" and not ctx["school_holiday"]:
            _, start, end, what = c.hobby
            s.blocks.append((start - 10, end + 10, what, ""))

    # Visits between flats in the building, decided for the whole building (see social_day)
    host_visit = None
    for entry in (social or {}).get(flat.label, []):
        if entry[0] == "host":
            host_visit = entry[1:]
        elif entry[0] == "visit" and not ctx["vacation"]:
            _, start, end, reason, who = entry
            for m in members:
                if (who == "all" or m.age(day) >= 18) and skel[m].status not in ("vacation", "sick") and \
                        not any(a < end and start < b for a, b, *_ in skel[m].blocks):
                    skel[m].blocks.append((start, end, reason, ""))
                    if skel[m].bed is not None:
                        skel[m].bed = max(skel[m].bed, end + 20)

    # Special days change the evening for everyone
    special = ctx["special"]
    evening = {}  # household evening: what the living room is for
    if special == "sinterklaas" and any(3 <= c.age(day) <= 10 for c in children):
        evening = {"start": 18 * 60 + 45, "end": 21 * 60, "activity": "party", "why": "Sinterklaas evening"}
    elif special in ("christmas eve", "christmas", "boxing day"):
        if rng.random() < 0.35:
            evening = {"away": (rng.uniform(15 * 60, 17 * 60), rng.uniform(22 * 60, 24 * 60 + 30)),
                       "why": "Christmas with family"}
        else:
            evening = {"start": 17 * 60 + 30, "end": 22 * 60, "activity": "festive", "why": "Christmas dinner"}
    elif special == "new year's eve":
        evening = {"start": 19 * 60, "end": 24 * 60 + 45, "activity": "festive", "why": "New Year's Eve"}
    elif special == "king's day" and rng.random() < 0.7:
        evening = {"day_away": (10 * 60 + rng.uniform(0, 60), 17 * 60 + rng.uniform(0, 90)), "why": "King's Day"}
    elif host_visit:
        start, end, who = host_visit
        evening = {"start": start, "end": end, "activity": "guests", "why": f"{who} over"}
    elif day.weekday() >= 4 and adults and rng.random() < (0.05 + 0.15 * sum(a.social for a in adults) / len(adults)) \
            * (0.5 + sum(a.mind["social"] for a in adults) / len(adults)):
        evening = {"start": 19 * 60 + 30, "end": rng.uniform(23 * 60, 25 * 60), "activity": "guests",
                   "why": "friends over"}
    elif day.weekday() < 4 and adults and rng.random() < 0.04:
        evening = {"start": 19 * 60 + 30, "end": rng.uniform(21 * 60 + 30, 23 * 60), "activity": "guests",
                   "why": "someone visiting"}
    if evening.get("why") and not ctx["vacation"]:
        notes.append((evening.get("start", 17 * 60), evening["why"]))

    # Dinner: whoever is home first cooks, and dinner waits for the late ones (within reason)
    shared = h.kind == "shared"
    dinner = None
    if not shared and adults and not ctx["vacation"] and "away" not in evening:
        target = h.dinner + rng.gauss(0, 10) + (25 if day.weekday() >= 5 else 0)
        if evening.get("activity") in ("festive", "party"):
            target = min(target, evening["start"])

        def back_by(m):
            blocks = [b for b in skel[m].blocks if b[0] < target + 60]
            return max([b[1] for b in blocks], default=0)

        home_adults = [a for a in adults if back_by(a) < target + 90 and skel[a].status != "vacation"]
        if home_adults:
            cook = max(home_adults, key=lambda a: a.cooks - (back_by(a) > target - 40) * 2)
            target = max(target, back_by(cook) + 35)
            target = max(target, min(back_by(a) for a in home_adults) + 30)
            dinner = {"cook": cook, "start": target, "end": target + rng.uniform(25, 40),
                      "prep": rng.uniform(25, 50) if rng.random() > 0.15 else 12}

    # Evenings out: hobbies and going out. With young children, one parent stays home.
    young_kids = any(c.age(day) < 12 for c in children)
    for a in adults:
        if young_kids and any(b[0] >= 17 * 60 and b[2] not in ("work",) for o in adults if o is not a
                              for b in skel[o].blocks):
            continue
        s = skel[a]
        if s.status in ("vacation", "sick") or (s.blocks and s.blocks[-1][2] in ("night shift", "late shift")):
            continue
        if evening.get("activity") in ("festive", "party", "guests") or "away" in evening:
            continue
        if any(b[0] >= 17 * 60 or b[1] > 19 * 60 and b[2].startswith("visiting") for b in s.blocks
               if b[2] not in ("work", "classes", "school")):
            continue  # already has plans tonight
        mood = (0.4 + 1.2 * a.mind["social"]) * (1 - 0.5 * a.mind["stress"])
        if a.hobby and a.hobby[0] == day.weekday() and rng.random() < 0.85 - 0.3 * a.mind["stress"]:
            _, start, end, what = a.hobby
            s.blocks.append((start - 15, end + rng.uniform(10, 45), what, ""))
        elif day.weekday() in (4, 5) and rng.random() < a.social * (0.45 if a.age(day) < 35 else 0.15) * mood:
            leave = rng.uniform(19 * 60 + 30, 21 * 60 + 30)
            back = rng.uniform(23 * 60 + 30, 26 * 60 + 30) if a.age(day) < 35 else rng.uniform(22 * 60 + 30, 24 * 60 + 30)
            s.blocks.append((leave, back, "going out", ""))
            s.bed = max(s.bed or 0, back + 15)
        elif rng.random() < a.social * 0.08 * mood:
            leave = rng.uniform(19 * 60, 20 * 60)
            s.blocks.append((leave, leave + rng.uniform(90, 180), "visiting friends", ""))

    # Daytime outings for people at home: shopping, a walk, family, sports at the weekend
    someone_ill = any(skel[c].status == "sick" for c in children)
    for m in members:
        s = skel[m]
        if s.status != "free" or m.age(day) < 12 or ctx["vacation"] or (someone_ill and m in adults):
            continue
        if "day_away" in evening:
            s.blocks.append((*evening["day_away"], "King's Day", ""))
            continue
        for _ in range(rng.choice([0, 1, 1, 2]) if m.age(day) >= 18 else rng.choice([0, 1])):
            start = rng.uniform(max(s.wake + 60, 9 * 60 + 30), 16 * 60)
            length = rng.uniform(40, 150)
            if not any(a < start + length and start < b for a, b, *_ in s.blocks):
                what = rng.choice(["shopping", "a walk", "errands", "visiting family", "the market"]) \
                    if m.age(day) >= 18 else "friends"
                s.blocks.append((start, start + length, what, ""))
    if "away" in evening and not ctx["vacation"]:
        leave, back = evening["away"]
        for m in members:
            if skel[m].status != "vacation" and skel[m].bed is not None:  # night shifts still go to work
                skel[m].blocks = [b for b in skel[m].blocks if b[1] < leave] + [(leave, back, evening["why"], "")]
                skel[m].bed = max(skel[m].bed, back + 20)

    # Late evenings for special days
    if evening.get("activity") in ("festive", "party", "guests"):
        for m in members:
            if skel[m].bed and m.age(day) >= 12:
                skel[m].bed = max(skel[m].bed, evening["end"] + rng.uniform(10, 40))
            elif skel[m].bed and evening.get("activity") != "guests":
                skel[m].bed += 45

    people = {}
    passes = []
    for m in members:
        segments = person_day(m, h, flat, day, skel[m], dinner, evening, previous_ends, notes, rng)
        segments = with_night_wakes(segments, night_wakes(m, h, day, segments, rng), flat, h)
        people[m] = segments
        # Everyone going in or out uses the front door
        for start, end, place, activity in segments:
            if place == "away":
                if start > START:
                    passes.append(start)
                if end < END:
                    passes.append(end)
    supervise(people, day, notes, rng)
    if moving_day:
        notes.append((9 * 60, "moving day"))
    ends = {m.id: _carry(people[m]) for m in members}
    return {"people": people, "notes": sorted(notes), "passes": sorted(set(int(p) for p in passes)),
            "ends": ends, "dinner": dinner, "evening": evening, "moving": moving_day, "ctx": ctx}


def supervise(people, day, notes, rng):
    """
    Young children are never home without an adult. Where a plan leaves them alone, they go
    along instead: to after-school care, a neighbour, or a night at their grandparents'.
    From 10 they may be home alone for a while in the daytime.
    """
    adults = [p for p in people if p.age(day) >= 18]
    adult_home = [False] * SPAN
    for p in adults:
        for start, end, place, activity in people[p]:
            if place != "away":
                for i in range(max(0, int(start) - START), min(SPAN, int(end) - START)):
                    adult_home[i] = True
    for child in [p for p in people if p.age(day) < 12]:
        alone = [False] * SPAN
        for start, end, place, activity in people[child]:
            if place != "away":
                for i in range(max(0, int(start) - START), min(SPAN, int(end) - START)):
                    alone[i] = not adult_home[i]
        runs = []
        i = 0
        while i < SPAN:
            if alone[i]:
                j = i
                while j < SPAN and (alone[j] or (j + 1 < SPAN and alone[j + 1])):
                    j += 1
                runs.append((i, j))
                i = j
            i += 1
        for a, b in runs:
            start, end = START + a, START + b
            night = any(act == "sleep" and s < end and start < e for s, e, _, act in people[child])
            if b - a < 15 or (child.age(day) >= 10 and not night and b - a < 120):
                continue
            if night:
                why = "a night at grandma's"
                # Taken there in the evening, back the next morning or when someone is home again
                start = max(START, start - 30)
            elif 7 * 60 <= start < 9 * 60:
                why = "before-school care"
            elif day.weekday() < 5 and 12 * 60 <= start < 19 * 60:
                why = "after-school care"
            else:
                why = rng.choice(["playing at a friend's", "the neighbours"])
            people[child] = _cut(people[child], start, end, why)
            notes.append((start, f"{child.name} goes to {why}" if night else f"{child.name}: {why}"))


def _cut(segments, start, end, why):
    """Replace whatever happens between start and end with being away."""
    out = []
    for s, e, place, act in segments:
        if e <= start or s >= end:
            out.append((s, e, place, act))
            continue
        if s < start:
            out.append((s, start, place, act))
        if e > end:
            out.append((end, e, place, act))
    out.append((start, end, "away", why))
    return sorted(out, key=lambda x: x[0])


def _carry(segments):
    """What someone is doing at 04:00 when the next plan day starts."""
    for start, end, place, activity in segments:
        if start <= END - 1 < end:
            return (place, activity)
    return ("bed", "sleep")


def person_day(m, h, flat, day, s, dinner, evening, previous_ends, notes, rng):
    """Turn a skeleton into a full day: where someone is and what they do, every minute."""
    age = m.age(day)
    rooms = flat.rooms
    living = "studio" if "studio" in rooms else "living"
    bedroom = "studio" if "studio" in rooms else "bedroom"
    study = "kids" if "kids" in rooms and not any(c.age(day) < 18 or c.child_of_household for c in h.members) else None
    if age < 18 and "kids" in rooms:
        own_room = "kids"
    elif age < 18 or m.child_of_household:
        own_room = "back"  # a bedroom at the back
    else:
        own_room = bedroom
    kitchen = living if flat.size == 1 or (h.seed % 3 == 0) else "back"  # open kitchen in some flats
    segs = []

    def put(start, end, place, activity):
        start, end = max(START, start), min(END, end)
        if end > start:
            segs.append([start, end, place, activity])

    if s.status == "vacation":
        put(START, END, "away", "vacation")
        return segs

    carry = (previous_ends or {}).get(m.id)
    blocks = sorted(s.blocks, key=lambda b: b[0])
    first_block = blocks[0] if blocks else None
    if first_block and not s.night_shift_before and first_block[0] < s.wake + 20:
        s.wake = first_block[0] - rng.uniform(25, 40)  # woken early to be on time

    # The early morning: asleep, or still at work after a night shift
    t = START
    if s.night_shift_before:
        home = 7 * 60 + 30 + m.commute[1] * rng.uniform(0.9, 1.3)
        put(START, home, "away", "night shift")
        notes.append((home, f"{m.name} home from the night shift"))
        put(home, home + 15, "back", "bathroom")
        put(home + 15, home + 20, own_room, "undress")
        put(home + 20, s.wake, own_room, "sleep_day")
        t = s.wake
    elif carry and carry[0] == "away" and first_block is None:
        pass
    else:
        put(START, s.wake, own_room, "sleep")
        t = s.wake

    # Morning routine
    if not s.night_shift_before:
        leave = first_block[0] if first_block and first_block[0] < s.wake + 180 else None
        dress = rng.uniform(3, 8)
        put(t, t + dress, own_room, "dress" if age >= 4 else "sleep")
        t += dress
        if leave:
            bath = min(rng.uniform(10, 20), max(0, (leave - t) * 0.4))
            put(t, t + bath, "back", "bathroom")
            t += bath
            put(t, leave, kitchen if rng.random() < 0.7 else living, "breakfast")
            t = leave
        else:
            bath = rng.uniform(10, 25)
            put(t, t + bath, "back", "bathroom")
            t += bath
            breakfast = rng.uniform(15, 40)
            put(t, t + breakfast, kitchen, "breakfast")
            t += breakfast

    # The day until bedtime: blocks away, and at home whatever fits the time and the person
    bed = s.bed if s.bed is not None else END
    awake_until = bed
    for leave, back, reason, note in blocks:
        if back <= t:
            continue
        leave = max(leave, t)
        _home(segs, put, m, h, flat, day, t, leave, dinner, evening, kitchen, living, own_room, rng, s, study)
        put(leave, back, "away", reason)
        if leave > START + 5 and reason not in ("vacation",):
            notes.append((leave, f"{m.name} leaves: {reason}"))
        if back < END:
            notes.append((back, f"{m.name} home from {reason}" + (f" ({note})" if note else "")))
        t = back
    if s.bed is None:  # out all night
        return _finish(segs)
    _home(segs, put, m, h, flat, day, t, awake_until - 12, dinner, evening, kitchen, living, own_room, rng, s, study)

    # Bedtime: bathroom, a little reading or a phone in bed, then sleep with the odd wake-up
    t = max(t, awake_until - 12)
    put(t, t + 8, "back", "bathroom")
    t += 8
    put(t, t + 3, own_room, "undress" if age >= 4 else "sleep")
    t += 3
    if age >= 10:
        if rng.random() < 0.35:
            read = rng.uniform(5, 30)
            put(t, t + read, own_room, "read")
            t += read
        elif age < 40 and rng.random() < 0.3 + 0.4 * m.mind["stress"]:
            phone = rng.uniform(5, 30)
            put(t, t + phone, own_room, "phone")
            t += phone
    put(t, END, own_room, "sleep")
    return _finish(segs)


def _home(segs, put, m, h, flat, day, t, until, dinner, evening, kitchen, living, own_room, rng, s, study=None):
    """Fill time at home between t and until."""
    age = m.age(day)
    if until <= t:
        return
    minute = t
    while minute < until:
        # Cooking and dinner
        if dinner and dinner["cook"] is m and minute < dinner["start"] - dinner["prep"] + 1 <= until and \
                dinner["start"] - dinner["prep"] >= minute:
            start = dinner["start"] - dinner["prep"]
            _fill(put, m, h, day, minute, start, living, own_room, kitchen, rng, s, evening, flat, study)
            put(start, min(until, dinner["start"]), kitchen, "cook")
            minute = min(until, dinner["start"])
            continue
        if dinner and minute <= dinner["start"] < until and (dinner["cook"] is not m or minute >= dinner["start"]):
            _fill(put, m, h, day, minute, dinner["start"], living, own_room, kitchen, rng, s, evening, flat, study)
            eat_end = min(until, dinner["end"])
            put(dinner["start"], eat_end, living, "eat")
            minute = eat_end
            if dinner["cook"] is not m and age >= 12 and rng.random() < 0.4:
                put(minute, min(until, minute + 12), kitchen, "dishes")
                minute = min(until, minute + 12)
            continue
        if not dinner and minute <= 18 * 60 + 30 < until and age >= 18 and h.kind in ("shared", "single", "couple"):
            # Cooking for yourself, whenever it suits
            start = max(minute, rng.uniform(17 * 60 + 45, 19 * 60 + 30))
            if start < until - 30:
                _fill(put, m, h, day, minute, start, living, own_room, kitchen, rng, s, evening, flat, study)
                cook = min(rng.uniform(10, 35), until - start)
                put(start, start + cook, kitchen, "cook")
                put(start + cook, min(until, start + cook + 25), living if h.kind != "shared" else own_room, "eat")
                minute = min(until, start + cook + 25)
                continue
        _fill(put, m, h, day, minute, until, living, own_room, kitchen, rng, s, evening, flat, study)
        minute = until


def _fill(put, m, h, day, t, until, living, own_room, kitchen, rng, s, evening, flat, study=None):
    """Ordinary time at home: working from home, relaxing, TV, homework, games, chores."""
    age = m.age(day)
    minute = t
    while minute < until:
        hour = (minute // 60) % 24
        length = rng.uniform(20, 75)
        end = min(until, minute + length)
        if s.home_work and s.home_work[0] <= minute < s.home_work[1]:
            end = min(until, s.home_work[1], minute + rng.uniform(50, 120))
            place = study or (own_room if flat.size >= 2 and m.seed % 3 == 0 and own_room != "back" else living)
            put(minute, end, place, "work")
            minute = end
            if minute < until:  # coffee, the toilet, lunch
                pause = rng.uniform(5, 15) if not 12 * 60 <= minute < 13 * 60 + 30 else rng.uniform(20, 35)
                put(minute, min(until, minute + pause), kitchen, "kitchen")
                minute = min(until, minute + pause)
            continue
        ev = evening.get("activity")
        if ev and evening["start"] <= minute < evening["end"]:
            end = min(until, evening["end"])
            put(minute, end, living, ev)
            minute = end
            continue
        if rng.random() < 0.12:
            end = min(until, minute + rng.uniform(5, 20))
            put(minute, end, "back", "chores")
            minute = end
            continue
        if s.status == "sick":
            put(minute, end, own_room if hour < 16 and own_room != "back" else living, "ill")
            minute = end
            continue
        if age < 4:
            activity, place = ("play", living)
        elif age < 12:
            if 15 * 60 <= minute < 18 * 60 and rng.random() < 0.5:
                activity, place = ("kids tv", living)
            else:
                activity, place = ("play", own_room if own_room != "back" and rng.random() < 0.5 else living)
        elif age < 18 or (m.child_of_household and age < 26):
            if own_room != "back" and rng.random() < 0.75:
                activity, place = (rng.choice(["game", "game", "screen", "homework"]) if m.screens > 0.3 else "homework",
                                   own_room)
            else:
                activity, place = (rng.choice(["tv", "relax"]), living)
        else:
            evening_time = hour >= 19 or hour < 2
            r = rng.random()
            if evening_time and r < 0.25 + 0.6 * m.tv:
                activity = "tv"
            elif hour < 16 and age >= 65 and r < 0.25 * m.tv:
                activity = "tv"
            elif r < 0.85 and m.screens > 0.75 and age < 40:
                activity = "game" if r > 0.7 else "screen"
                if study and rng.random() < 0.6:
                    put(minute, end, study, activity)
                    minute = end
                    continue
            elif study and r < 0.7 and rng.random() < 0.25:
                put(minute, end, study, rng.choice(["screen", "chores", "read"]))
                minute = end
                continue
            elif r < 0.9:
                activity = "relax"
            else:
                activity = "read"
            place = living
        put(minute, end, place, activity)
        minute = end


def _finish(segs):
    """Sort and add getting up in the night: the toilet, a glass of water, a crying baby."""
    segs.sort(key=lambda s: s[0])
    return [tuple(s) for s in segs]


def night_wakes(m, h, day, segments, rng):
    """Short trips out of bed in the night, more with age; parents of a baby get up for it."""
    age = m.age(day)
    rate = 0.25 + m.restless * 0.4 + (0.6 if age >= 60 else 0) + (0.9 if age >= 75 else 0) + m.mind["stress"] * 0.8
    babies = [c for c in h.members if c.age(day) < 1]
    out = []
    for start, end, place, activity in segments:
        if activity != "sleep" or end - start < 60:
            continue
        hours = (end - start) / 60
        count = sum(1 for _ in range(int(hours * 3)) if rng.random() < rate / 24)
        for _ in range(count):
            at = rng.uniform(start + 30, end - 20)
            out.append((at, at + rng.uniform(2, 6), "back" if rng.random() < 0.75 else "kitchen", "night", place))
        if babies and m in h.heads() and age >= 18:
            for _ in range(rng.choice([1, 2, 2, 3])):
                if rng.random() < 0.6 if m is h.heads()[0] else 0.4:
                    at = rng.uniform(start + 60, end - 30)
                    out.append((at, at + rng.uniform(10, 30), "baby", "baby", place))
    return out


def with_night_wakes(segments, wakes, flat, h):
    """
    Cut the trips out of bed into the sleep. A trip to the toilet shows as the hall light
    through the bedroom door; a glass of water as the kitchen light; a baby as a dim lamp.
    """
    kitchen_visible = flat.size == 1 or h.seed % 3 == 0
    for start, end, kind, activity, bed in sorted(wakes):
        for i, (s0, e0, place, act) in enumerate(segments):
            if act == "sleep" and s0 <= start and end <= e0:
                if kind == "kitchen":
                    where = ("studio" if flat.size == 1 else "living") if kitchen_visible else "back"
                    middle = (start, end, where, "water")
                elif kind == "baby":
                    where = "kids" if "kids" in flat.rooms else bed
                    middle = (start, end, where, "baby")
                else:
                    middle = (start, end, bed, "toilet")  # out of bed; the hall light shines in
                segments[i:i + 1] = [(s0, start, place, "sleep"), middle, (end, e0, place, "sleep")]
                break
    return segments


def vacant_day(building, flat, day):
    """An empty flat: cleared out, renovated, shown to people who might move in."""
    v = flat.vacancy or {}
    rng = rng_for(v.get("seed", 0), day.toordinal(), salt(day))
    segments = []
    notes = []
    passes = []
    if not v:
        return {"people": {}, "vacant": segments, "notes": notes, "passes": passes, "ends": {}}
    weekend = day.weekday() >= 5
    if day < v["clearing"] and v["reason"] in ("death", "care"):
        if weekend and rng.random() < 0.7 or not weekend and rng.random() < 0.15:
            start = rng.uniform(10 * 60, 14 * 60) if weekend else rng.uniform(18 * 60 + 30, 19 * 60 + 30)
            end = start + rng.uniform(90, 300 if weekend else 120)
            segments.append((start, end, "clearing"))
            notes.append((start, "family clearing out the flat"))
    elif day < v["renovation"]:
        if day.weekday() < 5:
            start = rng.uniform(7 * 60 + 30, 8 * 60 + 15)
            end = rng.uniform(15 * 60 + 30, 16 * 60 + 30)
            segments.append((start, end, "renovation"))
            notes.append((start, "builders at work"))
    elif day < v["moving_in"]:
        if rng.random() < 0.25:
            start = rng.choice([rng.uniform(10 * 60, 16 * 60), rng.uniform(18 * 60, 19 * 60 + 30)])
            segments.append((start, start + rng.uniform(15, 35), "viewing"))
            notes.append((start, "a viewing"))
    for start, end, _ in segments:
        passes += [int(start), int(end)]
    return {"people": {}, "vacant": segments, "notes": notes, "passes": passes, "ends": {}}


def social_day(building, day):
    """
    Who visits whom today: family on Sunday afternoons and for dinner, friends in the evening.
    Decided for the whole building at once, so both sides of a visit agree.
    """
    rng = rng_for(building.seed, "social", day.toordinal(), salt(day))
    plans = {}
    busy = set()
    flat_of = {f.household.id: f for f in building.flats if f.household}

    def free(h):
        return h.id not in busy and vacation(h, day) != "away"

    def need(h):
        adults = [m for m in h.members if m.age(day) >= 18] or h.members
        return sum(m.mind["social"] for m in adults) / len(adults)

    def names(h):
        adults = [m.name for m in h.members if m.age(day) >= 18]
        return " and ".join(adults[:2]) if adults else h.members[0].name

    weekday = day.weekday()
    for parents_id, child_id in list(building.family):
        parents, child = flat_of.get(parents_id), flat_of.get(child_id)
        if not parents or not child or not (free(parents.household) and free(child.household)):
            continue
        if weekday == 6 and rng.random() < 0.35:
            host, guest = (parents, child) if rng.random() < 0.6 else (child, parents)
            start, end = rng.uniform(13 * 60 + 30, 14 * 60 + 30), rng.uniform(17 * 60, 18 * 60)
            who = "all"
        elif weekday < 5 and rng.random() < 0.05:
            host, guest = parents, child
            start, end = rng.uniform(17 * 60 + 30, 18 * 60), rng.uniform(20 * 60, 21 * 60 + 30)
            who = "adults"
        else:
            continue
        relation = "parents" if host is parents else "daughter or son"
        plans.setdefault(host.label, []).append(("host", start, end, f"{names(guest.household)} from {guest.label}"))
        plans.setdefault(guest.label, []).append(("visit", start, end, f"visiting {relation} in {host.label}", who))
        busy.update({host.household.id, guest.household.id})

    for hid, others in sorted(building.friends.items()):
        for oid in sorted(others):
            if hid > oid or hid not in flat_of or oid not in flat_of:
                continue
            a, b = flat_of[hid], flat_of[oid]
            if not (free(a.household) and free(b.household)):
                continue
            chance = (0.05 if weekday in (4, 5) else 0.012) * (0.5 + need(a.household) + need(b.household))
            if rng.random() < chance:
                host, guest = (a, b) if rng.random() < 0.5 else (b, a)
                if weekday in (4, 5):
                    start, end = rng.uniform(19 * 60 + 45, 20 * 60 + 30), rng.uniform(22 * 60 + 30, 24 * 60 + 30)
                else:
                    start, end = rng.uniform(19 * 60 + 15, 20 * 60), rng.uniform(21 * 60 + 15, 22 * 60 + 30)
                plans.setdefault(host.label, []).append(("host", start, end, f"{names(guest.household)} from {guest.label}"))
                plans.setdefault(guest.label, []).append(("visit", start, end, f"visiting friends in {host.label}", "adults"))
                busy.update({hid, oid})
    return plans


SOCIAL = ("going out", "visiting friends", "Christmas with family", "King's Day")


def update_minds(plans, day):
    """
    Carry a day into tomorrow: short nights add up, company satisfies the need for it,
    work and overtime build stress, free days and holidays let it go.
    """
    for flat_label, plan in plans.items():
        evening = plan.get("evening") or {}
        guests = evening.get("activity") in ("guests", "festive", "party")
        for person, segments in plan.get("people", {}).items():
            mind = person.mind
            slept = sum(e - s for s, e, place, act in segments if act in ("sleep", "sleep_day"))
            on_vacation = any(act == "vacation" for *_, act in segments)
            if not on_vacation:
                mind["debt"] = max(0.0, min(300.0, mind["debt"] * 0.6 + person.sleep_need - slept))
            else:
                mind["debt"] *= 0.5
            social = guests or on_vacation or any(
                place == "away" and (act in SOCIAL or act.startswith("visiting") or person.hobby and act == person.hobby[3]
                                     or act in ("the market", "friends", "playing at a friend's", "a night at grandma's"))
                for s, e, place, act in segments)
            # School, work and a household full of people are company too, just less
            daily = any(place == "away" and act in ("school", "school and after-school care", "work", "classes",
                                                    "early shift", "late shift", "daycare") for s, e, place, act in segments)
            if social:
                mind["social"] = max(0.0, mind["social"] - 0.5)
            else:
                lonely = 0.03 + 0.06 * person.social + (0.03 if len(plan.get("people", {})) == 1 else 0)
                mind["social"] = max(0.0, min(1.0, mind["social"] + lonely - (0.06 if daily else 0)))
            worked = sum(e - s for s, e, place, act in segments if place == "away" and act in ("work", "early shift", "late shift", "night shift"))
            worked += sum(e - s for s, e, place, act in segments if act == "work" and place != "away")
            if on_vacation:
                mind["stress"] = max(0.0, mind["stress"] - 0.15)
            elif worked > 9.5 * 60:
                mind["stress"] = min(1.0, mind["stress"] + 0.12)
            elif worked > 0:
                mind["stress"] = max(0.0, min(1.0, mind["stress"] + 0.01))
            else:
                mind["stress"] = max(0.0, mind["stress"] - 0.1)
            ill = any(act == "ill" for *_, act in segments)
            mind["recovering"] = 3 if ill else max(0, mind["recovering"] - 1)


MEMORY_DAYS = 14


def catch_up(building, day):
    """
    Bring everyone's mind up to the start of day. After a pause (another mode in a playlist, or
    a restart without cache) the missed days are lived again, at most the last two weeks.
    """
    last = building.minds_day
    first = day - timedelta(days=MEMORY_DAYS)
    if last is None or last < first - timedelta(days=1):
        for h in building.households():
            for m in h.members:
                m.mind = {"debt": 0.0, "social": 0.5, "stress": 0.2, "recovering": 0}
        last = first - timedelta(days=1)
    d = last + timedelta(days=1)
    while d < day:
        building.advance(d)
        social = social_day(building, d)
        plans = {f.label: build_household_day(building, f, d, None, None, social) for f in building.flats}
        update_minds(plans, d)
        building.minds_day = d
        d += timedelta(days=1)
    building.advance(day)
