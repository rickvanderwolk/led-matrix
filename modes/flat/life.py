"""
The people of the building and their lives over the years.

The building is lived in since it was finished. At startup its history is played month by month
up to today: people move in and out, find a partner, have children, grow old, retire and die.
Everything follows from the seed and the calendar, so every restart arrives at the same residents.
"""

import random
from datetime import date, timedelta

from fate import salt

BUILT = date(1974, 3, 1)

# Rooms behind the street-side windows, by the number of windows a flat has. Kitchens,
# bathrooms and the other bedrooms are at the back, out of sight.
ROOMS = {
    1: ["studio"],  # living and sleeping in one room
    2: ["living", "bedroom"],
    3: ["bedroom", "living", "kids"],
}
CAPACITY = {1: 2, 2: 3, 3: 5}  # people a flat holds before they start looking for something bigger

# Floor plans: windows per flat, left to right. One plan for every floor (like a real building),
# with the entrance on the ground floor.
FLOOR_PLANS = [[2, 3, 1, 2], [3, 2, 3], [2, 2, 2, 2], [1, 3, 2, 2], [3, 1, 1, 3]]

NAMES = {
    # first names by the decade people were born in
    1880: "Jan Piet Kees Gerrit Hendrik Willem Johannes Cornelis Maria Johanna Anna Hendrika Cornelia Wilhelmina Geertruida Elisabeth",
    1935: "Jan Henk Wim Gerard Kees Bert Joop Ton Ria Annie Truus Corrie Joke Riet Bep Nel Gerda Tiny",
    1955: "Peter Hans Rob Frank Ronald Ad Marcel Rene Marian Ingrid Monique Petra Anja Wilma Yvonne Ellen Ahmed Fatma",
    1970: "Mark Dennis Patrick Erik Martijn Jeroen Sander Bas Sandra Linda Marieke Esther Kim Mirjam Saskia Mohamed Khadija Yusuf",
    1985: "Kevin Tim Thomas Niels Joost Rick Stefan Tom Lisa Anouk Sanne Eva Laura Iris Femke Nadia Mehmet Aylin Priya",
    2000: "Daan Sem Thijs Lars Jesse Bram Ruben Milan Emma Julia Sophie Lotte Fleur Sara Noa Anna Mohammed Ilyas Amira",
    2012: "Noah Lucas Finn Levi Luuk Mees Liam Sem Tess Mila Zoë Nora Saar Yara Fenna Lieke Adam Ayoub Maryam",
}


def per_month(per_year):
    """A yearly chance as a monthly chance."""
    return 1 - (1 - min(per_year, 0.999)) ** (1 / 12)


def age_on(born, day):
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


class Person:
    def __init__(self, building, rng, born, today):
        self.id = building.new_id()
        self.born = born
        decade = max(k for k in NAMES if k <= born.year)
        self.name = rng.choice(NAMES[decade].split())
        # Traits that stay with someone for life
        self.chrono = rng.gauss(0, 35)  # minutes: early bird (<0) or night owl (>0)
        self.punctual = rng.gauss(0, 8)  # always a little early or late
        self.sleep_need = rng.gauss(7 * 60 + 20, 30)
        self.social = rng.random()  # how often they go out or have people over
        self.tv = rng.random()  # how much they like TV
        self.screens = rng.random()  # laptop, phone, games
        self.health = rng.random()  # low: ill more often
        self.cooks = rng.random()  # who cooks in a household
        self.restless = rng.random()  # how often they wake at night
        self.seed = rng.randrange(1 << 30)
        self.hobby = None  # (weekday, start minute, end minute, what) once they're old enough
        self.child_of_household = age_on(born, today) < 18  # grows up here and leaves home one day
        # How someone is doing, carried from day to day (see days.update_minds)
        self.mind = {"debt": 0.0, "social": 0.5, "stress": 0.2, "recovering": 0}
        self.job = None
        self.assign_job(rng, today)
        self.maybe_hobby(rng, today)

    def age(self, day):
        return age_on(self.born, day)

    def is_child(self, day):
        return self.age(day) < 18

    def assign_job(self, rng, day, job=None):
        """What someone does on weekdays, for their age. Called again at life changes."""
        age = self.age(day)
        if job:
            pass
        elif age < 4:
            job = "toddler"
        elif age < 12:
            job = "primary"
        elif age < 18:
            job = "secondary"
        elif age >= 67 or (age >= 62 and rng.random() < 0.3):
            job = "retired"
        elif age < 26 and rng.random() < 0.55:
            job = "student"
        else:
            job = weighted(rng, {"office": 34, "care": 10, "retail": 10, "hospitality": 5, "teacher": 6,
                                 "technical": 14, "freelance": 7, "none": 9})
        self.job = job
        self.job_since = day
        # How the job fills a week
        self.workdays = set(range(5))
        self.home_days = set()
        self.start = 8 * 60 + 30
        self.hours = 8 * 60 + 30
        self.commute = ("bike", 15)
        self.shift_offset = rng.randrange(21)
        if job == "office":
            days = weighted(rng, {5: 55, 4: 30, 3: 15})
            self.workdays = set(rng.sample(range(5), days))
            if day.year >= 2021:  # working from home became normal
                self.home_days = set(rng.sample(sorted(self.workdays), weighted(rng, {0: 25, 1: 35, 2: 30, 3: 10})))
            self.start = rng.gauss(8 * 60 + 40, 25)
            self.commute = (weighted(rng, {"bike": 40, "car": 30, "train": 30}), rng.uniform(12, 55))
        elif job == "technical":
            self.start = rng.gauss(7 * 60 + 15, 15)
            self.commute = ("car", rng.uniform(15, 45))
        elif job == "teacher":
            self.workdays = set(rng.sample(range(5), weighted(rng, {5: 60, 4: 40})))
            self.start = 8 * 60
            self.commute = ("bike", rng.uniform(8, 30))
        elif job == "retail":
            self.workdays = set(rng.sample(range(6), 5 if rng.random() < 0.6 else 4))
            self.start = rng.choice([9 * 60, 9 * 60 + 30, 12 * 60])
            self.commute = ("bike", rng.uniform(8, 25))
        elif job == "hospitality":
            self.workdays = {2, 3, 4, 5, 6}
            self.start = rng.gauss(16 * 60, 30)
            self.commute = ("bike", rng.uniform(8, 25))
        elif job == "care":
            self.commute = ("bike" if rng.random() < 0.7 else "car", rng.uniform(10, 30))
        elif job == "freelance":
            self.home_days = set(range(5))
            self.workdays = set(range(5))
            self.away_day = rng.randrange(5)
        elif job == "student":
            self.workdays = set(rng.sample(range(5), rng.choice([3, 4, 4, 5])))
            self.commute = (weighted(rng, {"bike": 45, "train": 55}), rng.uniform(15, 60))
        elif job in ("none", "retired"):
            self.workdays = set()
        elif job == "secondary":
            self.commute = ("bike", rng.uniform(10, 30))

    def maybe_hobby(self, rng, day):
        """A fixed evening a week: sports, a choir, a club. Not everyone has one."""
        age = self.age(day)
        if age < 8 or self.hobby is not None:
            return
        if rng.random() < (0.6 if age < 18 else 0.4 if age < 70 else 0.25):
            weekday = rng.randrange(5)
            if age < 13:
                self.hobby = (weekday, rng.choice([15 * 60 + 30, 16 * 60]), 0, rng.choice(["football", "swimming", "gym"]))
                self.hobby = (weekday, self.hobby[1], self.hobby[1] + 75, self.hobby[3])
            else:
                start = rng.choice([19 * 60, 19 * 60 + 30, 20 * 60])
                self.hobby = (weekday, start, start + rng.choice([90, 120, 150]),
                              rng.choice(["football", "choir", "the gym", "band practice", "a club", "a course"]))

    def describe(self, day):
        return f"{self.name} ({self.age(day)}, {self.job})"


class Household:
    def __init__(self, building, rng, members, flat, since, kind):
        self.id = building.new_id()
        self.members = members
        self.flat = flat
        self.since = since
        self.kind = kind  # family, couple, single, shared, elderly...
        unique_names(rng, members)
        self.seed = rng.randrange(1 << 30)
        oldest = max(m.age(since) for m in members)
        young = oldest < 35
        # How the home looks from the street
        self.lighting = weighted(rng, {"cozy": 45, "bright": 20, "mixed": 35})
        warm = rng.uniform(0, 1) if not young else rng.uniform(0.3, 1.2)
        self.lamp = mix_warmth(warm)
        self.ceiling = (225, 230, 255) if rng.random() < (0.6 if young else 0.3) else (255, 210, 150)
        self.curtains = weighted(rng, {"never": 20 if young else 8, "dusk": 45, "tv": 20, "always": 7})
        self.net_curtains = rng.random() < (0.7 if oldest >= 65 else 0.15)
        self.curtain_color = rng.choice([(255, 120, 60), (255, 200, 140), (200, 60, 40), (120, 140, 255),
                                         (255, 230, 200), (150, 200, 120), (255, 160, 90)])
        self.candles = rng.random() < 0.35
        self.tree = rng.choice([None, None, "colored", "warm", "warm"]) if oldest < 75 else rng.choice([None, "warm"])
        self.tree_timer = rng.random() < 0.3
        self.aquarium = rng.random() < 0.05
        self.night_light = rng.random() < 0.2  # leaves a small lamp on at night
        self.away_lamp = rng.random() < 0.25  # leaves a lamp on when out in the dark
        self.dinner = rng.gauss(18 * 60 + (20 if young else 0) - (30 if oldest >= 65 else 0), 15)
        self.vacation_seed = rng.randrange(1 << 30)
        self.close_on_vacation = rng.random() < 0.5

    def heads(self):
        return [m for m in self.members if not m.child_of_household]

    def adults(self, day):
        return [m for m in self.members if not m.is_child(day)]

    def children(self, day):
        return [m for m in self.members if m.is_child(day)]

    def describe(self, day):
        return ", ".join(m.describe(day) for m in sorted(self.members, key=lambda m: m.born))


class Flat:
    def __init__(self, label, floor, windows):
        self.label = label
        self.floor = floor
        self.windows = windows  # LED indices, left to right
        self.size = len(windows)
        self.rooms = ROOMS[self.size]
        self.household = None
        self.moved_in = None
        self.vacancy = None  # while empty: {"since", "reason", "clearing", "renovation", "moving_in"}


def unique_names(rng, members):
    """Two people called Kees in one home would be confusing in the journal."""
    taken = set()
    for m in members:
        decade = max(k for k in NAMES if k <= m.born.year)
        options = [n for n in NAMES[decade].split() if n not in taken]
        if m.name in taken and options:
            m.name = rng.choice(options)
        taken.add(m.name)


def mix_warmth(t):
    """Lamp color from very warm (0) to neutral white (1)."""
    t = max(0.0, min(1.0, t))
    warm, neutral = (255, 95, 15), (255, 190, 120)
    return tuple(int(a + (b - a) * t) for a, b in zip(warm, neutral))


def weighted(rng, choices):
    total = sum(choices.values())
    pick = rng.uniform(0, total)
    for value, weight in choices.items():
        pick -= weight
        if pick <= 0:
            return value
    return value


class Building:
    def __init__(self, seed, width=8, height=8):
        self.seed = seed
        self._next_id = 0
        rng = random.Random(f"{seed}-building")
        plan = rng.choice(FLOOR_PLANS)
        self.flats = []
        self.entrance = None  # LED index of the entrance hall
        for floor in range(height):
            y = height - 1 - floor
            widths = list(plan)
            if floor == 0:  # the ground floor gives up a window for the entrance
                widths = self._ground_floor(widths)
            x = 0
            number = 1
            for w in widths:
                if w == 0:
                    self.entrance = y * width + x
                    x += 1
                    continue
                self.flats.append(Flat(f"{floor}.{number:02d}", floor, [y * width + x + i for i in range(w)]))
                x += w
                number += 1
        self.day = BUILT - timedelta(days=1)
        self.month = None
        self.pending = []  # (date, order, action, args) events of this month still to come
        self.events = []  # (date, flat label, text) for the journal
        self.events_seen = 0
        self.friends = {}  # household id -> ids of befriended households in the building
        self.family = []  # (parents' household id, child's household id): a grown-up child living here too
        self.minds_day = None  # the last day whose plans have been taken into everyone's mind

    def _ground_floor(self, widths):
        """Swap one window of the widest flat for the entrance, in the middle of the building."""
        widths = list(widths)
        i = max(range(len(widths)), key=lambda k: (widths[k], -abs(k - len(widths) / 2)))
        widths[i] -= 1
        middle = len(widths) // 2
        widths.insert(middle, 0)
        return widths

    def new_id(self):
        self._next_id += 1
        return self._next_id

    def households(self):
        return [f.household for f in self.flats if f.household]

    def log(self, day, flat, text):
        self.events.append((day, flat.label, text))

    # Moving through time

    def advance(self, today):
        """Play the building's life up to and including today."""
        while True:
            next_month = date(BUILT.year, BUILT.month, 1) if self.month is None else \
                date(self.month.year + self.month.month // 12, self.month.month % 12 + 1, 1)
            if self.pending and self.pending[0][0] <= today and self.pending[0][0] < next_month:
                day, _, action, args = self.pending.pop(0)
                self.day = day
                action(day, *args)
                continue
            if next_month <= today:
                self.month = next_month
                self._plan_month(next_month)
                continue
            break
        self.day = today

    def _schedule(self, day, action, *args):
        self.pending.append((day, len(self.pending), action, args))
        self.pending.sort(key=lambda e: (e[0], e[1]))

    def _plan_month(self, month):
        """Decide what happens to everyone this month, at random days in it."""
        rng = random.Random(f"{self.seed}-{month.isoformat()}{salt(month)}")
        days_in_month = ((date(month.year + month.month // 12, month.month % 12 + 1, 1)) - month).days

        def some_day():
            return month + timedelta(days=rng.randrange(days_in_month))

        if month == date(BUILT.year, BUILT.month, 1):
            # A new building: everyone moves in during the first months
            for flat in self.flats:
                self._schedule(BUILT + timedelta(days=rng.randrange(120)), self._move_in, flat, "first")
            return

        self._befriend(rng, month)
        for flat in self.flats:
            h = flat.household
            if h is None:
                continue
            ages = {m.id: m.age(month) for m in h.members}
            adults = [m for m in h.members if ages[m.id] >= 18]
            children = [m for m in h.members if ages[m.id] < 18]
            heads = [m for m in h.members if not m.child_of_household]  # the people who run the home

            # Moving out, for a bigger home, a job elsewhere or a partner
            if len(adults) == 1 and ages[adults[0].id] < 30:
                rate = 0.15
            elif any(ages[a.id] >= 70 for a in adults):
                rate = 0.02
            elif children:
                rate = 0.05
            else:
                rate = 0.08
            if len(h.members) > CAPACITY[flat.size]:
                rate += 0.35
            if h.kind == "shared":
                rate = 0.25  # students: someone leaves, the rest goes too
            if rng.random() < per_month(rate):
                self._schedule(some_day(), self._move_out, flat, "moves away")
                continue

            for person in list(h.members):
                age = ages[person.id]
                # Dying, more likely with age
                if rng.random() < per_month(0.0003 * 2.718 ** (0.1 * (age - 30))):
                    self._schedule(some_day(), self._death, flat, person)
                    continue
                # Children leaving home
                if 18 <= age and person.child_of_household and \
                        rng.random() < per_month(min(0.45, 0.06 + 0.06 * (age - 18))):
                    self._schedule(some_day(), self._leaves_home, flat, person)
                    continue
                # Retiring, finding work, changing jobs, starting secondary school...
                if person.job not in ("retired",) and (
                        (person.job == "toddler" and age >= 4) or (person.job == "primary" and age >= 12) or
                        (person.job == "secondary" and age >= 18) or (age >= 67) or
                        (person.job == "student" and age >= 23 and rng.random() < per_month(0.5)) or
                        (age >= 18 and rng.random() < per_month(0.04))):
                    self._schedule(some_day(), self._new_job, flat, person)
                if person.hobby is None and age >= 8 and rng.random() < per_month(0.05):
                    self._schedule(some_day(), self._hobby, flat, person)
                elif person.hobby is not None and rng.random() < per_month(0.12):
                    self._schedule(some_day(), self._stop_hobby, flat, person)

            # The elderly moving into care, couples later than people living alone
            oldest = max(ages[a.id] for a in adults) if adults else 0
            if adults and not children and oldest >= (78 if len(adults) == 1 else 84) and \
                    rng.random() < per_month(0.02 + 0.012 * (oldest - 78)):
                self._schedule(some_day(), self._move_out, flat, "moves into a care home")
                continue

            # A partner moves in
            if len(heads) == 1 and 20 <= ages[heads[0].id] <= 60 and h.kind != "shared" and \
                    rng.random() < per_month(0.07):
                self._schedule(some_day(), self._partner, flat)
            # Splitting up
            if len(heads) == 2 and h.kind in ("couple", "family") and max(ages[m.id] for m in heads) < 65 and \
                    rng.random() < per_month(0.025):
                self._schedule(some_day(), self._split, flat)
            # A baby
            if len(heads) == 2 and h.kind in ("couple", "family") and \
                    all(24 <= ages[a.id] <= 42 for a in heads) and len(children) < 3:
                rate = [0.12, 0.12, 0.05][len(children)]
                if rng.random() < per_month(rate):
                    self._schedule(some_day(), self._birth, flat)

    def _befriend(self, rng, month):
        """Neighbours sometimes become friends: more likely close by and of a similar age."""
        flats = [f for f in self.flats if f.household]
        for a in flats:
            for b in flats:
                if a.label >= b.label:
                    continue
                ha, hb = a.household, b.household
                if hb.id in self.friends.get(ha.id, ()):
                    continue
                if len(self.friends.get(ha.id, ())) >= 3 or len(self.friends.get(hb.id, ())) >= 3:
                    continue
                near = abs(a.floor - b.floor) <= 1 and (a.floor != b.floor or abs(a.windows[0] - b.windows[0]) <= 4)
                age_a = max(m.age(month) for m in ha.members)
                age_b = max(m.age(month) for m in hb.members)
                chance = (0.012 if near else 0.002) * (1.0 if abs(age_a - age_b) <= 15 else 0.3)
                if rng.random() < chance:
                    self.friends.setdefault(ha.id, set()).add(hb.id)
                    self.friends.setdefault(hb.id, set()).add(ha.id)

    def household_by_id(self, hid):
        for f in self.flats:
            if f.household and f.household.id == hid:
                return f.household
        return None

    def friends_of(self, h):
        return [x for x in (self.household_by_id(i) for i in self.friends.get(h.id, ())) if x]

    def family_of(self, h):
        """Households in the building that are family: (household, 'parents' or 'child')."""
        out = []
        for parents, child in self.family:
            if parents == h.id and self.household_by_id(child):
                out.append((self.household_by_id(child), "child"))
            elif child == h.id and self.household_by_id(parents):
                out.append((self.household_by_id(parents), "parents"))
        return out

    def _free_flat(self, day, size_max=2):
        """An empty flat nobody has been promised yet, for someone leaving a home in this building."""
        for f in self.flats:
            v = f.vacancy
            if v and not v.get("reserved") and f.size <= size_max and v["moving_in"] > day:
                return f
        return None

    def _forget(self, hid):
        for other in self.friends.pop(hid, set()):
            self.friends.get(other, set()).discard(hid)
        self.family = [(a, b) for a, b in self.family if hid not in (a, b)]

    # What happens

    def _move_in(self, day, flat, why):
        rng = random.Random(f"{self.seed}-move-in-{flat.label}-{day.isoformat()}{salt(day)}")
        reserved = (flat.vacancy or {}).get("reserved")
        if reserved:
            person, from_id, relation = reserved
            person.child_of_household = False
            h = Household(self, rng, [person], flat, day, "single")
            if relation == "child":
                self.family.append((from_id, h.id))
            origin = next((f.label for f in self.flats if f.household and f.household.id == from_id), None)
            where = f", from {origin}" if origin else ""
            self.log(day, flat, f"moving in: {h.describe(day)}{where}")
        else:
            h = self._new_household(rng, flat, day, first=(why == "first"))
            self.log(day, flat, f"moving in: {h.describe(day)}")
        flat.household = h
        flat.moved_in = day
        flat.vacancy = None

    def _vacate(self, day, flat, reason):
        """The flat is empty: cleared out (after a death or a move to care), renovated, viewed, let."""
        rng = random.Random(f"{self.seed}-vacant-{flat.label}-{day.isoformat()}{salt(day)}")
        clearing = day + timedelta(days=rng.randint(14, 40)) if reason in ("death", "care") else day
        renovation = clearing + timedelta(days=rng.randint(10, 35))
        moving_in = renovation + timedelta(days=rng.randint(10, 50))
        moving_in += timedelta(days=(5 - moving_in.weekday()) % 7 if rng.random() < 0.5 else 0)  # often a Saturday
        if flat.household:
            self._forget(flat.household.id)
        flat.household = None
        flat.vacancy = {"since": day, "reason": reason, "clearing": clearing, "renovation": renovation,
                        "moving_in": moving_in, "seed": rng.randrange(1 << 30)}
        self._schedule(moving_in, self._move_in, flat, "new")

    def _move_out(self, day, flat, why):
        if flat.household is None:
            return
        self.log(day, flat, f"{why}: {flat.household.describe(day)}")
        self._vacate(day, flat, "care" if "care" in why else "moved")

    def _death(self, day, flat, person):
        h = flat.household
        if h is None or person not in h.members:
            return
        h.members.remove(person)
        self.log(day, flat, f"{person.name} died, aged {person.age(day)}")
        if not h.heads():
            adults = h.adults(day)
            if not adults:
                if h.members:  # children without parents go to family elsewhere
                    self.log(day, flat, "the children go to live with family")
                self._vacate(day, flat, "death")
                return
            for m in adults:  # grown-up children stay on and take over the lease
                m.child_of_household = False
        heads = h.heads()
        kids = [m for m in h.members if m.child_of_household]
        h.kind = ("single parent" if kids else "single") if len(heads) == 1 else ("family" if kids else "couple")

    def _leaves_home(self, day, flat, person):
        h = flat.household
        if h is None or person not in h.members:
            return
        h.members.remove(person)
        rng = random.Random(f"{self.seed}-leaves-{person.id}-{day.isoformat()}{salt(day)}")
        home = self._free_flat(day, size_max=2) if rng.random() < 0.3 else None
        if home:
            home.vacancy["reserved"] = (person, h.id, "child")
            self.log(day, flat, f"{person.name} ({person.age(day)}) leaves home, and will move into {home.label}")
        else:
            self.log(day, flat, f"{person.name} ({person.age(day)}) leaves home")
        if not any(m.child_of_household for m in h.members):
            h.kind = "couple" if len(h.heads()) == 2 else "single"

    def _new_job(self, day, flat, person):
        h = flat.household
        if h is None or person not in h.members:
            return
        rng = random.Random(f"{self.seed}-job-{person.id}-{day.isoformat()}{salt(day)}")
        old = person.job
        person.assign_job(rng, day)
        if person.job != old and person.age(day) >= 18:
            self.log(day, flat, f"{person.name} ({person.age(day)}): {old} -> {person.job}")

    def _hobby(self, day, flat, person):
        rng = random.Random(f"{self.seed}-hobby-{person.id}-{day.isoformat()}{salt(day)}")
        person.maybe_hobby(rng, day)

    def _stop_hobby(self, day, flat, person):
        person.hobby = None

    def _partner(self, day, flat):
        h = flat.household
        heads = h.heads() if h else []
        if len(heads) != 1:
            return
        rng = random.Random(f"{self.seed}-partner-{flat.label}-{day.isoformat()}{salt(day)}")
        other = heads[0]
        born = other.born + timedelta(days=int(rng.gauss(0, 4) * 365))
        partner = Person(self, rng, born, day)
        h.members.append(partner)
        unique_names(rng, h.members)
        h.kind = "family" if h.children(day) else "couple"
        self.log(day, flat, f"{partner.describe(day)} moves in with {other.name}")

    def _split(self, day, flat):
        h = flat.household
        heads = h.heads() if h else []
        if len(heads) != 2:
            return
        rng = random.Random(f"{self.seed}-split-{flat.label}-{day.isoformat()}{salt(day)}")
        leaving = rng.choice(heads)
        staying = heads[0] if leaving is heads[1] else heads[1]
        h.members.remove(leaving)
        h.kind = "single parent" if any(m.child_of_household for m in h.members) else "single"
        home = self._free_flat(day, size_max=2) if rng.random() < 0.2 else None
        if home:
            home.vacancy["reserved"] = (leaving, h.id, "ex")
            self.log(day, flat, f"{leaving.name} and {staying.name} split up; {leaving.name} will move into {home.label}")
        else:
            self.log(day, flat, f"{leaving.name} and {staying.name} split up; {leaving.name} moves out")

    def _birth(self, day, flat):
        h = flat.household
        if h is None:
            return
        rng = random.Random(f"{self.seed}-birth-{flat.label}-{day.isoformat()}{salt(day)}")
        baby = Person(self, rng, day, day)
        h.members.append(baby)
        unique_names(rng, h.members)
        h.kind = "family"
        self.log(day, flat, f"{baby.name} is born")

    def _new_household(self, rng, flat, day, first=False):
        """Who moves in, depending on the size of the flat (and a new building attracts families)."""
        if flat.size == 1:
            kind = weighted(rng, {"young single": 50, "single": 25, "elderly single": 25})
        elif flat.size == 2:
            kind = weighted(rng, {"single": 25, "young couple": 30, "couple": 15, "young family": 10,
                                  "elderly couple": 15, "single parent": 5})
        else:
            kind = weighted(rng, {"family": 45 if not first else 70, "big family": 10, "couple": 15, "shared": 10,
                                  "elderly couple": 10 if not first else 0, "single parent": 10})

        def born(age_low, age_high):
            return day - timedelta(days=int(rng.uniform(age_low, age_high) * 365.25))

        def person(age_low, age_high):
            return Person(self, rng, born(age_low, age_high), day)

        members = []
        if kind == "young single":
            members, kind = [person(19, 30)], "single"
        elif kind == "single":
            members = [person(28, 62)]
        elif kind == "elderly single":
            members, kind = [person(66, 88)], "single"
        elif kind == "young couple":
            a = rng.uniform(22, 32)
            members, kind = [person(a - 1, a + 1), person(a - 3, a + 3)], "couple"
        elif kind == "couple":
            a = rng.uniform(30, 62)
            members = [person(a - 2, a + 2), person(a - 4, a + 4)]
        elif kind == "elderly couple":
            a = rng.uniform(66, 84)
            members, kind = [person(a - 2, a + 2), person(a - 4, a + 3)], "couple"
        elif kind in ("young family", "family", "big family"):
            a = rng.uniform(27, 40) if kind != "big family" else rng.uniform(32, 44)
            members = [person(a - 2, a + 2), person(a - 3, a + 3)]
            count = {"young family": 1, "family": rng.choice([1, 2, 2]), "big family": 3}[kind]
            oldest = min(a - 24, 16)
            for k in range(count):
                members.append(person(max(0, oldest - 2.5 * k - 2), max(0.1, oldest - 2.5 * k)))
            kind = "family"
        elif kind == "single parent":
            a = rng.uniform(28, 45)
            members = [person(a - 1, a + 1)]
            for k in range(rng.choice([1, 2])):
                members.append(person(1, min(a - 20, 15)))
        elif kind == "shared":
            members = [person(18, 25) for _ in range(rng.choice([2, 3]))]
            for m in members:
                m.assign_job(random.Random(m.seed), day, job="student")
        return Household(self, rng, members, flat, day, kind)
