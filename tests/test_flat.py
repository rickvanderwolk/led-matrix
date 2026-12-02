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
import nl  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
