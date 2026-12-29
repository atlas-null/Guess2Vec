import csv
from collections import Counter
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

import evidence
import phrases
import tokenize_general as general


class GeneralTokens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        general.initialize()

    def parse(self, text):
        return general.aligned(dict(id=1, title="Example", text=text), general.model, general.bases)

    def test_alignment(self):
        text = "Red apple, pie\n\nGreen grass. DNA and TV."
        row = self.parse(text)
        self.assertEqual(row["paragraphs"], [0, 2, 2])
        for tokens, starts in zip(row["original"], row["offsets"], strict=True):
            for token, start in zip(tokens, starts, strict=True):
                self.assertEqual(text[start:start+len(token)], token)
        self.assertIn("dna", row["surfaces"][-1])
        self.assertIn("tv", row["surfaces"][-1])
        self.assertEqual(row["surfaces"][0][2], "")
        for words, tags, raw in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            merged = phrases.merge(words, tags, raw, {"apple pie": "", "pie green grass": ""})
            self.assertEqual(merged, words)

    def test_project_lemmas(self):
        row = self.parse("Phosphorus and feces. The dogs bark.")
        self.assertEqual(row["words"][0], ["phosphorus", "and", "feces"])
        self.assertIn("dog", row["words"][1])
        self.assertEqual(general.repaired("taxes", "taxis", "NOUN", {}), "tax")
        self.assertEqual(general.repaired("taxis", "taxi", "NOUN", {}), "taxi")
        self.assertEqual(general.repaired("taxes", "taxes_PROPN", "PROPN", {}), "taxes_PROPN")
        fixes = {("species", "specie"): "species", ("crosses", "crosse"): "cross"}
        for (surface, key), expected in fixes.items():
            self.assertEqual(general.repaired(surface, key, "NOUN", fixes), expected)

    def test_resume(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "part.parquet"
            self.assertFalse(general.valid(path, [1]))
            general.write(path, [self.parse("Hello.")])
            self.assertTrue(general.valid(path, [1]))
            self.assertFalse(general.valid(path, [2]))
            path.write_bytes(b"truncated")
            self.assertFalse(general.valid(path, [1]))

    def test_support(self):
        m = dict(corpus="general", settings={})
        self.assertEqual(evidence.thresholds(m), (5, 1))
        m["settings"]["support"] = dict(occurrences=10, documents=3)
        self.assertEqual(evidence.thresholds(m), (10, 3))


class Benchmark(unittest.TestCase):
    def test_frozen_inputs(self):
        base = Path(__file__).resolve().parents[1] / "benchmarks/general"
        def read(name):
            with (base / (name+".csv")).open() as f:
                return list(csv.DictReader(f))
        key, boards = read("key"), read("boards")
        self.assertEqual(Counter(r["split"] for r in key), {"dev":64,"eval":64})
        self.assertEqual(Counter(r["mode"] for r in boards), {"half":40,"full":40})
        self.assertEqual(len({r["theme"] for r in key}), 16)
        self.assertEqual(len({(r["theme"],r["split"]) for r in key+boards}), 16)
        for rows, name in [(key,"blind"),(boards,"blind_placements")]:
            blind = read(name)
            self.assertEqual(len(set(r["id"] for r in rows)), len(rows))
            for full, prompt in zip(rows, blind, strict=True):
                for k in full.keys() & prompt.keys():
                    self.assertEqual(full[k], prompt[k])
