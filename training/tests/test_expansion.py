import unittest
from unittest.mock import patch

import expand
from phrases import merge
from types import SimpleNamespace


class ExpansionTests(unittest.TestCase):
    def test_longest_phrase_and_punctuation(self):
        terms = {"integrated pest management", "pest management"}
        words = "integrated pest management".split()
        tags = ["ADJ", "NOUN", "NOUN"]
        self.assertEqual(merge(words, tags, words, terms), ["integrated_pest_management"])
        self.assertEqual(merge(words, tags, ["integrated", "pest", "", "management"], terms), words)
        self.assertEqual(expand.tokenizer.lemma(SimpleNamespace(lemma_="p", lower_="pest", text="pest")), "pest")

    def test_seed_gate(self):
        anchors = {"1": {"title": "Harvest", "topic": "farm"},
                   "2": {"title": "Livestock", "topic": "animals"}}
        candidates = {"3": {"title": "Combine", "priority": .7},
                      "4": {"title": "Music", "priority": .99}}
        seeds = {"1": "grain harvest machinery", "2": "cow dairy milk"}
        texts = {"3": "grain harvest " * 80, "4": "song concert " * 80}
        with patch.object(expand, "texts", side_effect=[seeds, texts]):
            result = expand.rank(None, candidates, anchors, anchors, 2)
        self.assertEqual(list(result), ["3"])
        self.assertEqual(candidates["4"]["status"], "deferred")

    def test_town_is_not_a_phrase_match(self):
        self.assertFalse(expand.topical("High Level is a town in Canada. Wheat farms surround it."))

    def test_reuse_exclusion_and_semantic_signal(self):
        import numpy as np
        stats = {"soil": dict(df=5, tf=30, spelling="soil", titles=[(1, "Soil"), (2, "Soil (test)")])}
        class Vectors(dict):
            def get_vector(self, key, norm):
                return np.array([1., 0.])
        selected = expand.shortlist(stats, {"1": {}}, {"df": {}, "documents": 100},
                                    Vectors(soil=True), ["soil"], 3)
        self.assertEqual(list(selected), ["2"])
        self.assertEqual(selected["2"]["semantic"], 1.)

    def test_qualified_titles_share_one_shortlist_slot(self):
        import numpy as np
        class Vectors(dict):
            def get_vector(self, key, norm):
                return np.array([1., 0.])
        stats = {"turkey": dict(df=6, tf=8, spelling="turkeys",
                               titles=[(1, "Turkey"), (2, "Turkey (bird)"),
                                       (3, "Turkey (disambiguation)")])}
        candidates = expand.shortlist(stats, {"10": {}}, {"df": {}, "documents": 50},
                                      Vectors(turkey=True), ["turkey"], 1)
        self.assertEqual(set(candidates), {"1", "2"})
        self.assertEqual(candidates["1"]["priority"], candidates["2"]["priority"])

    def test_usage_windows(self):
        row = dict(words=[["farm", "turkey"], ["turkey_PROPN", "country"]],
                   pos=[["NOUN", "NOUN"], ["PROPN", "NOUN"]],
                   surfaces=[["farm", "turkeys"], ["turkey", "country"]])
        with patch.object(expand.corpus, "rows", return_value=[row]):
            windows = expand.senses.contexts({}, {"turkey"})
        candidates = {key: dict(term="turkey") for key in ("bird", "state")}
        expand.senses.compare(candidates, {"bird": "farm animal", "state": "country nation"}, windows)
        self.assertGreater(candidates["bird"]["context"], candidates["state"]["context"])
        self.assertGreater(candidates["state"]["proper_context"], candidates["bird"]["proper_context"])

    def test_proper_context_prioritizes_neighboring_names(self):
        row = dict(words=[["turkey_PROPN", "crop", "greece_PROPN", "iran_PROPN", "iraq_PROPN"]],
                   pos=[["PROPN", "NOUN", "PROPN", "PROPN", "PROPN"]],
                   surfaces=[["turkey", "crop", "greece", "iran", "iraq"]])
        with patch.object(expand.corpus, "rows", return_value=[row]):
            windows = expand.senses.contexts({}, {"turkey"})
        self.assertEqual(set(windows["turkey_PROPN"]), {"greece", "iran", "iraq"})

    def test_incidental_relevance(self):
        self.assertFalse(expand.subject_check(
            "Soil recorded its first album in Chicago. Soil toured with Soil.",
            "Soil (American band)", "soil")[0])
        self.assertFalse(expand.topical(
            "The Mumun pottery period is an archaeological era in Korean prehistory. "
            "Intensive agriculture and farming influenced crop cultivation."))
        self.assertTrue(expand.subject_check(
            "Agricultural robots perform farming tasks such as harvesting crops.",
            "Agricultural robot")[0])

    def test_bonus_is_optional_and_cannot_bypass_relevance(self):
        anchors = {"1": {"title": "Harvest", "topic": "farm"},
                   "2": {"title": "Livestock", "topic": "animals"}}
        seeds = {"1": "grain harvest machinery", "2": "cow dairy milk"}
        docs = {"3": "grain harvest " * 80, "4": "grain harvest " * 80,
                "5": "music group " * 80}
        for categories, expected in [(None, "3"), ({"4": {"categories": ["Crops"]},
                                                   "5": {"categories": ["Crops"]}}, "4")]:
            candidates = {key: dict(title=key, priority=.5) for key in docs}
            with patch.object(expand, "texts", side_effect=[seeds, docs]):
                result = expand.rank(None, candidates, anchors, anchors, 1, categories=categories)
            self.assertEqual(list(result), [expected])
            self.assertEqual(candidates["5"]["category_bonus"], 0)
            self.assertNotIn("novelty", candidates["5"])
            self.assertTrue(candidates["3"]["selected_without_bonus"])

    def test_category_pagination(self):
        from unittest.mock import Mock
        session = Mock()
        session.get.return_value.status_code = 200
        session.get.return_value.json.side_effect = [
            {"continue": {"cmcontinue": "next"}, "query": {"categorymembers": [1]}},
            {"query": {"categorymembers": [2]}}]
        with patch.object(expand.agriculture_categories.time, "sleep"):
            self.assertEqual(list(expand.agriculture_categories.members(session, "Crops")), [1, 2])
        self.assertEqual(session.get.call_args.kwargs["params"]["cmcontinue"], "next")
