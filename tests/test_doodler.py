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
import media  # noqa: E402
import studio  # noqa: E402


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


def field(hue, bright, **style):
    genes = {"medium": "field", "formulas": {"hue": hue, "bright": bright}, "palette": None,
             "lens": ["none", 0], "trail": 0.0, "act": ["steady", 0], "count": 0, "seed": 1}
    genes.update(style)
    return art.Artwork(genes)


class ArtTest(unittest.TestCase):
    def test_still_artwork_scores_zero(self):
        self.assertEqual(art.judge(field("x * 0.1", "sin(y)")), 0.0)

    def test_moving_waves_beat_confetti(self):
        waves = field("d + t * 0.5", "abs(sin(d - t * 2))")
        confetti = field("noise(x * 9, y * 9, t * 9)", "mod(noise(x * 7, y * 7, t * 20), 1)")
        self.assertGreater(art.judge(waves), 4)
        self.assertGreater(art.judge(waves), art.judge(confetti))

    def test_refuses_variables_from_another_medium(self):
        with self.assertRaises(formula.FormulaError):
            field("n + 1", "sin(t)")

    def test_old_gallery_entries_still_load(self):
        work = art.Artwork.from_dict({"hue": "x", "bright": "sin(t)", "number": 4, "score": 2})
        self.assertEqual((work.medium, work.number), ("field", 4))

    def test_gallery_survives_a_bad_entry(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "gallery.json")
            with open(path, "w") as f:
                json.dump({"made": 2, "works": [{"hue": "x", "bright": "sin(t)", "score": 3},
                                                 {"hue": "open(x)", "bright": "t", "score": 9}]}, f)
            gallery = art.Gallery(path)
            self.assertEqual([w.genes["formulas"]["hue"] for w in gallery.works], ["x"])
            gallery.add(art.Artwork(field("t", "sin(d - t)").genes, number=gallery.next_number()))
            self.assertEqual(art.Gallery(path).made, 3)

    def test_broken_gallery_file_starts_fresh(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "gallery.json")
            with open(path, "wb") as f:
                f.write(b"{\"made\": 4, \"wor\x00\x00\x00")
            self.assertEqual(art.Gallery(path).works, [])


class MediaTest(unittest.TestCase):
    def test_every_medium_draws_with_any_style(self):
        rng = random.Random(4)
        for _ in range(60):
            medium = rng.choice(media.MEDIA)
            try:
                work = art.Artwork(media.random_genes(rng, medium))
            except formula.FormulaError:
                continue  # a random formula can be too long; the studio skips those too
            run = work.run(20)
            for k in range(30):
                pixels = run.frame(k * 0.7)
                self.assertEqual(len(pixels), 64)
                self.assertTrue(all(0 <= c <= 1 for p in pixels for c in p), work)

    def test_variations_and_crosses_stay_valid(self):
        rng = random.Random(6)
        genes = [media.random_genes(rng, m) for m in media.MEDIA]
        made = 0
        for _ in range(300):
            one, other = rng.choice(genes), rng.choice(genes)
            child = media.mutate_genes(one, rng) if rng.random() < 0.7 else media.cross_genes(one, other, rng)
            try:
                art.Artwork(child)
                made += 1
            except formula.FormulaError:
                pass
        self.assertGreater(made, 250)

    def test_growth_can_start_from_the_last_picture(self):
        rng = random.Random(8)
        work = art.Artwork(media.random_genes(rng, "growth"))
        run = work.run(30, start=[1.0] * 32 + [0.0] * 32)
        self.assertEqual(len(run.frame(0)), 64)

    def test_trail_keeps_light(self):
        dot = field("1", "max(0, 1 - abs(x - t * 4))", trail=0.8)
        run = dot.run(10)
        run.frame(0)
        later = run.frame(0.5)  # the dot has moved on, its trail is still there
        self.assertGreater(max(later[0]), 0)


class TasteTest(unittest.TestCase):
    def test_drift_stays_in_range(self):
        rng = random.Random(5)
        taste = art.Taste(rng=rng)
        for _ in range(5000):
            taste.drift(rng)
            for name, (low, high, _) in art.Taste.RANGES.items():
                self.assertTrue(low <= taste.values[name] <= high, name)

    def test_taste_changes_the_score(self):
        calm = field("d + 6", "abs(sin(d - t * 0.5))")
        slow = art.Taste({"speed": 0.02, "bright": 0.5, "colourful": 0.1, "grain": 0.6, "hue": 0.6})
        fast = art.Taste({"speed": 0.12, "bright": 0.2, "colourful": 0.6, "grain": 0.9, "hue": 0.1})
        self.assertGreater(art.judge(calm, slow), art.judge(calm, fast))

    def test_gallery_keeps_its_taste(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "gallery.json")
            gallery = art.Gallery(path)
            gallery.add(art.Artwork(field("t", "sin(d - t)").genes, number=gallery.next_number(), family=1))
            self.assertEqual(art.Gallery(path).taste.values, gallery.taste.values)

    def test_old_works_make_room(self):
        with tempfile.TemporaryDirectory() as folder:
            gallery = art.Gallery(os.path.join(folder, "gallery.json"))
            gallery.taste = art.Taste({"bright": 0.5, "speed": 0.1, "colourful": 0.1, "grain": 0.7, "hue": 0.6,
                                       "trail": 0.0, "field": 1.0})
            old = art.Artwork(field("d + 6", "abs(sin(d - t * 2))").genes, number=1, family=1)
            gallery.add(old)
            before = gallery.standing(old)
            self.assertGreater(before, 0)
            gallery.made += 300
            self.assertLess(gallery.standing(old), before / 2)


class StudioTest(unittest.TestCase):
    def test_makes_numbered_works_into_the_gallery(self):
        with tempfile.TemporaryDirectory() as folder:
            gallery = art.Gallery(os.path.join(folder, "gallery.json"), duration=20)
            doodler = studio.Studio(gallery, random.Random(2), tries=6)
            works = [doodler.make() for _ in range(4)]
            self.assertEqual([w.number for w in works], [1, 2, 3, 4])
            self.assertTrue(all(w.family for w in works))
            self.assertEqual(len(art.Gallery(os.path.join(folder, "gallery.json")).works), len(gallery.works))


if __name__ == "__main__":
    unittest.main()
