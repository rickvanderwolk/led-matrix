"""The flat mode's people and days: deterministic, plausible and without children left alone."""

import os
import sys
import time
import unittest
from datetime import date, datetime, timedelta

os.environ["TZ"] = "Europe/Amsterdam"  # the sun is computed in local time, like on the Pi
time.tzset()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, "modes", "flat"))

import days  # noqa: E402
import fate  # noqa: E402
import life  # noqa: E402
import neighbours  # noqa: E402
import nl  # noqa: E402
import stairs  # noqa: E402
import windows  # noqa: E402

DAY = date(2026, 12, 2)


def sky(day):
    start = datetime(day.year, day.month, day.day, 4)
    return [nl.outside_light(nl.sun_position(start + timedelta(minutes=i), 51.8, 5.6)[0], 0.5)
            for i in range(days.SPAN)]


def building(seed=8, day=DAY):
    b = life.Building(seed)
    b.advance(day)
    return b


class CalendarTest(unittest.TestCase):
    def test_easter_and_holidays(self):
        self.assertEqual(nl.easter(2026), date(2026, 4, 5))
        self.assertEqual(nl.easter(2027), date(2027, 3, 28))
        self.assertEqual(nl.holiday(date(2026, 4, 27)), "King's Day")
        self.assertEqual(nl.holiday(date(2025, 4, 26)), "King's Day")  # the 27th was a Sunday
        self.assertEqual(nl.holiday(date(2026, 5, 14)), "Ascension Day")

    def test_daylight(self):
        noon, _ = nl.sun_position(datetime(2026, 6, 21, 13, 40), 51.8, 5.6)
        midnight, _ = nl.sun_position(datetime(2026, 12, 21, 0, 0), 51.8, 5.6)
        self.assertGreater(noon, 55)
        self.assertLess(midnight, -50)


class LifeTest(unittest.TestCase):
    def test_same_seed_same_people(self):
        a, b = building(), building()
        self.assertEqual([h.describe(DAY) for h in a.households()], [h.describe(DAY) for h in b.households()])

    def test_every_household_has_someone_in_charge(self):
        for seed in (1, 2, 3):
            for h in building(seed).households():
                self.assertTrue(h.members)
                self.assertTrue(h.heads() or h.adults(DAY), h.describe(DAY))
                self.assertLessEqual(len(h.members), 7)

    def test_events_in_order(self):
        b = building()
        dates = [d for d, _, _ in b.events]
        self.assertEqual(dates, sorted(dates))


class DayTest(unittest.TestCase):
    def test_plans_cover_the_day_without_overlaps(self):
        b = building()
        outside = sky(DAY)
        for flat in b.flats:
            plan = days.build_household_day(b, flat, DAY, outside, None)
            for person, segments in plan["people"].items():
                end = days.START
                for start, stop, place, activity in segments:
                    self.assertGreaterEqual(start, end - 0.01, f"{flat.label} {person.name} {activity}")
                    end = stop
                self.assertAlmostEqual(end, days.END, delta=1)

    def test_young_children_never_home_alone(self):
        for seed in (1, 2, 8):
            b = building(seed)
            outside = sky(DAY)
            for flat in b.flats:
                plan = days.build_household_day(b, flat, DAY, outside, None)
                people = plan["people"]
                for child in [p for p in people if p.age(DAY) < 10]:
                    for start, end, place, _ in people[child]:
                        if place == "away" or end - start < 20:
                            continue
                        mid = (start + end) / 2
                        self.assertTrue(any(p.age(DAY) >= 18 and any(s <= mid < e and pl != "away"
                                                                     for s, e, pl, _ in people[p]) for p in people),
                                        f"{flat.label} {child.name} alone at {days.clock(mid)}")

    def test_window_states(self):
        b = building()
        outside = sky(DAY)
        for flat in b.flats:
            plan = days.build_household_day(b, flat, DAY, outside, None)
            states = windows.states(flat, plan, outside, DAY, 8)
            for w in flat.windows:
                self.assertEqual(len(states[w]), days.SPAN)
                for t in (0.0, 10.5):
                    c = windows.color(states[w][1200], flat.household, w, t, outside[1200], 1, 0)
                    self.assertTrue(all(v >= 0 for v in c))


class FateTest(unittest.TestCase):
    def tearDown(self):
        fate.use(None)

    def test_days_before_the_first_follow_the_seed(self):
        f = fate.Fate(None, first_day=DAY, write=False)
        self.assertEqual(f.salt(DAY - timedelta(days=1)), "")
        self.assertNotEqual(f.salt(DAY), "")

    def test_lived_days_replay_the_same(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "flat-8.fate")
            first = fate.Fate(path, first_day=DAY)
            salts = [first.salt(DAY + timedelta(days=k)) for k in range(3)]
            again = fate.Fate(path)
            self.assertEqual(again.first, DAY)
            self.assertEqual([again.salt(DAY + timedelta(days=k)) for k in range(3)], salts)

    def test_open_future_differs_per_building(self):
        a = fate.Fate(None, first_day=DAY, write=False)
        b = fate.Fate(None, first_day=DAY, write=False)
        self.assertNotEqual(a.salt(DAY + timedelta(days=5)), b.salt(DAY + timedelta(days=5)))


class MindTest(unittest.TestCase):
    def test_minds_stay_in_range(self):
        b = life.Building(8)
        days.catch_up(b, DAY)
        for h in b.households():
            for m in h.members:
                self.assertTrue(0 <= m.mind["debt"] <= 300)
                self.assertTrue(0 <= m.mind["social"] <= 1)
                self.assertTrue(0 <= m.mind["stress"] <= 1)

    def test_visits_agree_on_both_sides(self):
        b = life.Building(1)
        days.catch_up(b, DAY)
        for k in range(14):
            social = days.social_day(b, DAY + timedelta(days=k))
            hosts = sorted((round(e[1]), round(e[2])) for v in social.values() for e in v if e[0] == "host")
            guests = sorted((round(e[1]), round(e[2])) for v in social.values() for e in v if e[0] == "visit")
            self.assertEqual(hosts, guests)


class StairwellTest(unittest.TestCase):
    def test_a_column_above_the_front_door(self):
        b = building()
        self.assertEqual(len(b.stairs), 8)
        self.assertEqual(b.entrance, b.stairs[0])
        self.assertEqual(len({s % 8 for s in b.stairs}), 1)
        taken = [w for f in b.flats for w in f.windows] + b.stairs
        self.assertEqual(sorted(taken), list(range(64)))

    def test_walks_climb_floor_by_floor(self):
        b = building()
        outside = sky(DAY)
        social = days.social_day(b, DAY)
        walks = []
        for flat in b.flats:
            walks += stairs.walks(flat, days.build_household_day(b, flat, DAY, outside, None, social), DAY)
        self.assertTrue(walks)
        well = stairs.Stairwell(b, [w for w in walks if w[1] == 0 and w[2] >= 3][:1], 8)
        second, _, top, _ = [w for w in walks if w[1] == 0 and w[2] >= 3][0]
        firsts = [well.passes[f][0] for f in range(top + 1)]
        self.assertEqual(firsts, sorted(firsts))
        self.assertEqual(well.level(0, second + 1), 1.0)
        self.assertEqual(well.level(top, second - 1), 0.0)
        self.assertEqual(well.level(top, second + stairs.UP * 1.8 * top + 1), 1.0)
        self.assertEqual(well.level(top, second + stairs.UP * 1.8 * top + stairs.LANDING_HOLD + 60), 0.0)

    def test_visits_inside_skip_the_front_door(self):
        class F:
            floor = 2
        plan = {"people": {None: [(19 * 60, 21 * 60, "away", "visiting friends in 5.01")]}}
        walks = stairs.walks(F, plan, DAY)
        self.assertEqual([(a, b) for _, a, b, _ in walks], [(2, 5), (5, 2)])


class TelevisionTest(unittest.TestCase):
    def test_one_broadcast_for_everyone(self):
        guide = windows.broadcast(DAY)
        self.assertEqual(guide["1"][20 * 4], "news")
        self.assertTrue(all(len(v) == windows.QUARTERS and all(v[q] for q in range(windows.QUARTERS) if k != "sport")
                            for k, v in guide.items()))
        for t in (0.0, 3.3, 47.1):
            self.assertEqual(windows.tv_color("news@1", t, 11), windows.tv_color("news@1", t, 98765))

    def test_the_news_at_eight(self):
        b = building()
        outside = sky(DAY)
        social = days.social_day(b, DAY)
        i = 20 * 60 + 5 - days.START
        watching = 0
        for flat in b.flats:
            plan = days.build_household_day(b, flat, DAY, outside, None, social)
            for timeline in windows.states(flat, plan, outside, DAY, 8).values():
                watching += any(n == "tv:news@1" for n, _ in timeline[i][0])
        self.assertGreaterEqual(watching, 3)


class NeighboursTest(unittest.TestCase):
    def test_walls_and_floors(self):
        b = building()
        by = {f.label: f for f in b.flats}
        for a in b.flats:
            for c in b.flats:
                self.assertEqual(neighbours.next_to(a, c), neighbours.next_to(c, a))
            self.assertFalse(neighbours.next_to(a, a))
        self.assertTrue(any(neighbours.next_to(by["3.01"], f) for f in b.flats if f.floor == 4))

    def test_a_party_keeps_the_neighbours_up(self):
        b = building()
        flat = next(f for f in b.flats if f.household and f.floor == 3)
        below = next(f for f in b.flats if f.household and neighbours.next_to(flat, f) and f.floor == 2)
        sleeper = below.household.adults(DAY)[0]
        sleeper.restless = 1.0
        host = flat.household.members[0]
        night = [(22 * 60, 30 * 60, below.rooms[0], "sleep")]
        woken = complained = 0
        for k in range(40):
            plans = {f.label: {"people": {}, "notes": []} for f in b.flats}
            plans[flat.label]["people"] = {host: [(21 * 60, 26 * 60, "living", "party")]}
            plans[below.label]["people"] = {sleeper: list(night)}
            neighbours.disturb(b, plans, DAY + timedelta(days=k))
            segments = plans[below.label]["people"][sleeper]
            self.assertAlmostEqual(sum(e - s for s, e, *_ in segments), 8 * 60)
            slept = sum(e - s for s, e, _, act in segments if act == "sleep")
            woken += slept < 8 * 60
            complained += any(act == f"complaining in {flat.label}" for *_, act in segments)
        self.assertGreater(woken, 10)
        self.assertGreater(complained, 0)

    def test_rooms_take_turns(self):
        b = building()
        outside = sky(DAY)
        plans = days.building_day(b, DAY, outside)
        seconds = []
        for flat in b.flats:
            states = windows.states(flat, plans[flat.label], outside, DAY, 8)
            found = windows.offsets(flat, plans[flat.label], states, DAY, 8)
            for (w, i), second in found.items():
                self.assertIn(w, flat.windows)
                self.assertIsNot(states[w][i], states[w][i - 1])
                self.assertTrue(0 <= second < 60)
            seconds += found.values()
        self.assertGreater(len({int(s) for s in seconds}), 40)  # not everything on the whole minute


if __name__ == "__main__":
    unittest.main()
