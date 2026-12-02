"""The doodler mode's formula language: safe to run, round trips, mutations stay valid."""

import json
import os
import random
import sys
import tempfile
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, "modes", "doodler"))

import art  # noqa: E402
import formula  # noqa: E402


class FormulaTest(unittest.TestCase):
    def test_round_trip(self):
        for text in ("sin(x * 0.5 + t) * 0.3 + 0.6", "abs(sin(d - t * 2))", "x - (y + t)",
                     "noise(x, y, t * 0.1)", "-mod(a, 2) / (d - 1)", "x * (-0.5)"):
            tree = formula.parse(text)
            self.assertEqual(formula.parse(formula.text(tree)), tree, text)

    def test_refuses_anything_else(self):
        for text in ("__import__('os')", "x.real", "open(x)", "sin(x, y)", "x +", "2 ** 3", "lambda: 1", "x y"):
            with self.assertRaises(formula.FormulaError, msg=text):
                formula.parse(text)

    def test_bad_numbers_become_zero(self):
        f = formula.compile_tree(formula.parse("x / (y - y) + mod(t, 0) + sin(t * t * t * t * t * t * t)"))
        self.assertEqual(f(1, 2, 0, 0, 1e6), 0.0)

    def test_noise_is_smooth_and_bounded(self):
        values = [formula._noise(i * 0.01, 0.3, 0.7) for i in range(1000)]
        self.assertTrue(all(-1 <= v <= 1 for v in values))
        self.assertTrue(all(abs(p - q) < 0.1 for p, q in zip(values, values[1:])))

    def test_mutations_stay_valid(self):
        rng = random.Random(3)
        tree = formula.parse("sin(x * 0.5 + t)")
        for _ in range(300):
            tree = formula.mutate(tree, rng)
            self.assertLessEqual(formula.size(tree), formula.MAX_NODES)
            self.assertEqual(formula.parse(formula.text(tree)), tree)


class ArtTest(unittest.TestCase):
    def test_still_artwork_scores_zero(self):
        self.assertEqual(art.judge(art.Artwork("x * 0.1", "sin(y)")), 0.0)

    def test_moving_waves_beat_confetti(self):
        waves = art.Artwork("d + t * 0.5", "abs(sin(d - t * 2))")
        confetti = art.Artwork("noise(x * 9, y * 9, t * 9)", "mod(noise(x * 7, y * 7, t * 20), 1)")
        self.assertGreater(art.judge(waves), 4)
        self.assertGreater(art.judge(waves), art.judge(confetti))

    def test_gallery_survives_a_bad_entry(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "gallery.json")
            with open(path, "w") as f:
                json.dump({"made": 2, "works": [{"hue": "x", "bright": "sin(t)", "score": 3},
                                                 {"hue": "open(x)", "bright": "t", "score": 9}]}, f)
            gallery = art.Gallery(path)
            self.assertEqual([w.hue for w in gallery.works], ["x"])
            gallery.add(art.Artwork("t", "sin(d - t)", number=gallery.next_number(), score=5))
            self.assertEqual(art.Gallery(path).made, 3)

    def test_broken_gallery_file_starts_fresh(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "gallery.json")
            with open(path, "wb") as f:
                f.write(b"{\"made\": 4, \"wor\x00\x00\x00")
            self.assertEqual(art.Gallery(path).works, [])


class TasteTest(unittest.TestCase):
    def test_drift_stays_in_range(self):
        rng = random.Random(5)
        taste = art.Taste(rng=rng)
        for _ in range(5000):
            taste.drift(rng)
            for name, (low, high, _) in art.Taste.RANGES.items():
                self.assertTrue(low <= taste.values[name] <= high, name)

    def test_taste_changes_the_score(self):
        calm = art.Artwork("d + 6", "abs(sin(d - t * 0.5))")
        slow = art.Taste({"speed": 0.02, "bright": 0.5, "colourful": 0.1, "grain": 0.6, "hue": 0.6})
        fast = art.Taste({"speed": 0.12, "bright": 0.2, "colourful": 0.6, "grain": 0.9, "hue": 0.1})
        self.assertGreater(art.judge(calm, slow), art.judge(calm, fast))

    def test_gallery_keeps_its_taste(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "gallery.json")
            gallery = art.Gallery(path)
            gallery.add(art.Artwork("t", "sin(d - t)", number=gallery.next_number(), family=1))
            self.assertEqual(art.Gallery(path).taste.values, gallery.taste.values)

    def test_old_works_make_room(self):
        with tempfile.TemporaryDirectory() as folder:
            gallery = art.Gallery(os.path.join(folder, "gallery.json"))
            old = art.Artwork("d + 6", "abs(sin(d - t * 2))", number=1, family=1)
            gallery.add(old)
            before = gallery.standing(old)
            gallery.made += 300
            self.assertLess(gallery.standing(old), before / 2)


if __name__ == "__main__":
    unittest.main()
