import unittest
from types import SimpleNamespace
import numpy as np

from constellation_context import paragraph_units, scores
from scoring_benchmark import association


class ContextTests(unittest.TestCase):
    def test_paragraph_boundary_and_duplicate_gap(self):
        def token(text, ending):
            return SimpleNamespace(text=text, lower_=text, text_with_ws=text+ending, is_alpha=True)
        tokens = [token("fish"," "),token("farm","\n"),token("omitted","\n"),token("water","")]
        nlp = SimpleNamespace(make_doc=lambda _:tokens)
        record = dict(words=[["fish","farm"],["water"]],pos=[["NOUN","NOUN"],["NOUN"]],
                      surfaces=[["fish","farm"],["water"]])
        sentences = []
        blocks = paragraph_units(record, "", nlp, {"fish farm"}, {"fish":0,"farm":1,"water":2,"fish_farm":3}, sentences)
        self.assertEqual(blocks,[{0,1,3},{2}])
        self.assertEqual(sentences,blocks)

    def test_binary_marginals(self):
        a = scores([{0,1},{0,1},{0},set()],3,[1])
        self.assertAlmostEqual(a[0,0], association(2,1.5))
        self.assertEqual(a[0,2],0)
