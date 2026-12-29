import unittest
from unittest.mock import patch
import train_gen51 as pipeline


class CleanupTests(unittest.TestCase):
    def test_deduplication(self):
        seen = set()
        raw = "a long sentence repeated in two different documents".split()
        self.assertFalse(pipeline.repeated(raw, seen))
        self.assertTrue(pipeline.repeated(raw, seen))
        self.assertFalse(pipeline.repeated(raw[:-1] + ["articles"], seen))
        self.assertFalse(pipeline.repeated(raw[:3], seen))

    def test_contextual_repairs(self):
        row = dict(words=[["specie","species","tax","taxis","taxes_PROPN","berry"]],
                   surfaces=[["species","species","tax","taxes","taxes","berries"]])
        with patch("corpus.rows", return_value=[row]*20):
            self.assertEqual(pipeline.corrections({}), {("species","specie"):"species",
                                                      ("taxes","taxis"):"tax"})

    def test_phrase_boundary(self):
        words = ["red","blood","cell"]
        row = dict(words=[words], pos=[["ADJ","NOUN","NOUN"]], surfaces=[words])
        stats = {"red blood": {"tf":10}, "red blood cell":{"tf":10}}
        with patch("corpus.rows", return_value=[row]*10):
            self.assertEqual(set(pipeline.incomplete({}, stats)), {"red blood"})
        row["surfaces"] = [["red","blood","","cell"]]
        with patch("corpus.rows", return_value=[row]*10):
            self.assertFalse(pipeline.incomplete({}, stats))
