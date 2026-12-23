import importlib
import unittest
from unittest.mock import patch

import evidence
import phrases

tokenizer = importlib.import_module("03_tokenize")


class QualityTests(unittest.TestCase):
    def test_technical_endings_and_regular_inflections(self):
        nlp = tokenizer.spacy.load("en_core_web_sm", exclude=["ner", "parser"])
        index = nlp.get_pipe("lemmatizer").lookups.get_table("lemma_index")
        bases = set(index["noun"]) | set(index["verb"])
        for word in "feces faeces phosphorus molasses aquaponics hydroponics aeroponics".split():
            self.assertEqual(tokenizer.protect(word, word[:-1], bases), word)
        for word, base in [("crops", "crop"), ("remains", "remain"), ("eats", "eat"),
                           ("antibodies", "antibody"), ("viruses", "virus")]:
            self.assertEqual(tokenizer.protect(word, word[:-1], bases), base)

    def test_case_and_punctuation(self):
        nlp = tokenizer.spacy.load("en_core_web_sm", exclude=["ner", "parser"])
        nlp.add_pipe("sentencizer")
        data = [{"id": "1", "title": "Tree", "text": "The scion SCION rootstock."}]
        row, = tokenizer.tokenize(nlp, data, 1, 1)
        self.assertEqual(row["excluded_caps"], ["SCION"])
        self.assertEqual(row["surfaces"][0], ["the", "scion", "", "rootstock", ""])
        self.assertEqual(len(row["sentences"][0]), 3)

    def test_phrase_thresholds(self):
        self.assertTrue(phrases.reliable("combine harvester", 10, 10, 8, True))
        self.assertFalse(phrases.reliable("important pollinator", 50, 20, 8, False))
        self.assertFalse(phrases.reliable("rare phrase", 40, 2, 10, True))
        self.assertTrue(phrases.reliable("dairy farm", 74, 23, 6.05, False))

    def test_post_merge_support(self):
        words = "integrated pest management".split()
        row = dict(words=[words], pos=[["ADJ", "NOUN", "NOUN"]], surfaces=[words])
        stats = {k: dict(spelling=k, titles=[1]) for k in ("integrated pest management", "pest management")}
        with patch("corpus.rows", return_value=[row] * 10):
            self.assertEqual(evidence.supported_phrases({}, stats),
                             {"integrated pest management": "integrated pest management"})

    def test_selection_evidence(self):
        from types import SimpleNamespace
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import corpus

        nlp = SimpleNamespace(get_pipe=lambda _: SimpleNamespace(
            lookups=SimpleNamespace(get_table=lambda _: {"verb": ["grow"]})))
        manifest = {"settings": {}, "ids": ["1", "2"]}
        with TemporaryDirectory() as tmp, patch.object(corpus, "TOKENIZED_DIR", Path(tmp)):
            folder = Path(tmp) / corpus.digest({})
            folder.mkdir()
            records = []
            for key, raw in [("1", ["seedling", "", "growing", "scions"]), ("2", ["scion"])]:
                words = ["seedle", "grow", "scion"] if key == "1" else ["scion"]
                records.append(dict(id=key, title="Tree", reason=None, input_tokens=len(raw),
                                    surfaces=[raw], sentences=[[(w, "NOUN") for w in words]]))
            manifest["parts"] = [corpus.write_part(folder, records).name]
            manifest["restore_surface"] = tokenizer.unsupported(manifest, nlp)
            self.assertEqual(manifest["restore_surface"], ["seedle"])
            row = next(corpus.rows(manifest, ["words"]))
            self.assertEqual(row["words"], [["seedling", "grow", "scion"]])
            self.assertNotIn("surfaces", row)
