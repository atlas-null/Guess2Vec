import unittest
import numpy as np

from scoring_benchmark import association, experiments, score, summarize
from spelling import variants, canonical


class ScoringTests(unittest.TestCase):
    def test_spelling(self):
        words = "plough plow fertiliser fertilizer mechanised mechanized four for flour flor colour".split()
        aliases = variants(words)
        self.assertEqual(aliases, {"plough": "plow", "fertiliser": "fertilizer",
                                   "mechanised": "mechanized"})
        self.assertEqual(canonical("mechanised_plough", aliases), "mechanized_plow")
        self.assertEqual(canonical("plough_PROPN", aliases), "plough_PROPN")

    def test_association(self):
        values = association(np.array([0, 1, 5, 30]), np.ones(4))
        np.testing.assert_array_equal(values[:2], [0, 0])
        self.assertTrue(0 < values[2] < values[3] < 1)

    def test_factorial(self):
        settings = dict(experiments())
        self.assertEqual(len(set(settings.values())), 8)
        for method, expected in [("base", .5), ("hub", .4), ("context+support", .62)]:
            self.assertAlmostEqual(score(.5, .8, .8, .1, settings[method]), expected)

    def test_filtered_is_a_miss(self):
        rows = [dict(model="m", pool="p", method="base", subset="original", rank=i, under20=0)
                for i in (1, None)]
        result = summarize(rows)[0]
        self.assertEqual((result["eligible"], result["mrr"]), (1, .5))
