from unittest import TestCase
from unittest.mock import patch

import numpy as np
import corpus
import evidence
import phrases
from general_scores import collect
from general1_parts import join_caption,compress
from prepare_general1 import interleave
from benchmark_general1 import prompts,EXTRA,read_csv
from report_general1 import difference, summarize


class GeneralOneTests(TestCase):
    def test_captions_share_one_support_document(self):
        a=dict(id=-123,words=[["dog","dog","ball"]],paragraphs=[0])
        b=dict(id=-123,words=[["dog","leash"]],paragraphs=[0])
        row=join_caption(a,b)
        with self.assertRaises(ValueError):
            join_caption(a,dict(b,id=-124))
        ids={"dog":0,"ball":1,"leash":2}
        s,p=collect([row],ids,{},premerged=True,include_components=False)
        for matrix in (s,p):
            np.testing.assert_array_equal(matrix.toarray(),[[1,1,0],[1,0,1]])
        manifest={"settings":{"premerged":True,"dictionary":corpus.digest({})}}
        with patch("corpus.rows",return_value=[row]):
            counts,docs,_=evidence.support(manifest,{})
            self.assertEqual((counts["dog"],docs["dog"]),(3,1))
            self.assertEqual(list(phrases.PhraseSentences(manifest,{})),row["words"])
            with self.assertRaises(ValueError):
                evidence.support(manifest,{"hot dog":"hot dog"})

    def test_phrase_components_stay_removed(self):
        words=[["hot","dog"],["hot","dog"]]
        row=dict(id=2,words=words,pos=[["ADJ","NOUN"]]*2,
                 surfaces=[["hot","dog"],["hot","","dog"]],paragraphs=[1,2])
        x=compress(row,{"hot dog":"hot dogs"})
        self.assertEqual(x["words"],[["hot_dog"],["hot","dog"]])
        self.assertEqual(x["paragraphs"],[1,2])

    def test_mixing(self):
        self.assertEqual(interleave([["a","b"],["c"],["x","y"]]),["a","x","c","b","y"])

    def test_blind_files(self):
        rows,boards,probes=prompts()
        self.assertEqual((len(rows),len(boards),len(probes)),(312,130,90))
        for name,items in [("blind",rows[128:]),("blind_placements",boards[80:]),("blind_new",probes)]:
            original={r["id"]:r for r in items}
            blind=read_csv(EXTRA/(name+".csv"))
            self.assertEqual(set(original),{r["id"] for r in blind})
            for r in blind:
                self.assertNotIn("expected",r)
                for k,v in r.items():
                    self.assertEqual(original[r["id"]].get(k,""),v)
        for r in boards[80:]:
            self.assertEqual(bool(r["z_minus"]),r["mode"]=="full")
        self.assertEqual(len({r["word"] for r in probes}),90)

    def test_aggregate_skips_review_and_missing(self):
        rows=[dict(id="1",passed="0",rank="34",missing="",expected="30"),
              dict(id="2",passed="",rank="",missing="",expected="review"),
              dict(id="3",passed="",rank="",missing="term",expected="A")]
        self.assertEqual(summarize(rows),dict(passed=0,available=1,missing=1,median=34))
        now=[dict(rows[0],passed="1",rank="27"),*rows[1:]]
        self.assertEqual(difference(rows,now),dict(gains=1,losses=0,better=1,worse=0))
