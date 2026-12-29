from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

import corpus
import prepare_simple as simple
import prepare_tatoeba as supplements


class SimpleTest(unittest.TestCase):
    def test_meaning_lists(self):
        for text in ("Bass or Basses may mean:", "Wash could mean:", "A bat can be:"):
            self.assertTrue(simple.exclusion(dict(title="Example", text=text)))
        self.assertIsNone(simple.exclusion(dict(title="Dog", text="Dogs are mammals.")))

    def test_priorities(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"pool.parquet"
            rows = [dict(title=t, id=str(i), text="Two words.") for i,t in
                    enumerate(["Fern", "Excluded", "Rain", "Snow"])]
            seeds = dict(subjects={"plants":[["fern","Fern"]]},exclude={"Excluded":"sense"})
            support = dict(excluded=[200,100],rain=[50,3],snow=[40,7])
            for order in [rows,rows[::-1]]:
                pq.write_table(pa.Table.from_pylist(order),path)
                selected = simple.choose(path,seeds,support,target=4)
                self.assertEqual({r["title"] for r in selected},{"Fern","Snow"})

    def test_multiple_paragraphs_and_duplicate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def row(key,words):
                tokens = [[w] for w in words]
                return dict(id=key, words=tokens, pos=[["NOUN"] for w in words],
                            original=tokens, surfaces=tokens, offsets=[[0] for w in words],
                            paragraphs=list(range(len(words))))
            parent = dict(ids=[1],parts=["base.parquet"],settings={"stage":"base"},
                          counts=dict(kept=1,sentences=1,paragraphs=1,tokens=1),pos={"NOUN":1})
            settings = dict(stage="test")
            base = root/corpus.digest(parent["settings"])
            dest = root/corpus.digest(settings)
            base.mkdir()
            dest.mkdir()
            simple.tg.write(base/"base.parquet",[row(1,["river"])])
            raw = dest/"raw-1.parquet"
            simple.tg.write(raw,[row(-2,["sea","river","beach"])])
            corpus.save_json(root/"phrases.json",{})
            with patch.object(corpus,"TOKENIZED_DIR",root), patch.object(
                    supplements,"TOKENIZED_DIR",root), patch.object(simple.coco,"DEST",root):
                m = supplements.finish(parent,settings,dest,[raw],{},"test",dest,"simple")
                self.assertEqual(m["counts"]["paragraphs"],3)
                self.assertEqual(m["counts"]["duplicates"],1)
                self.assertEqual(list(corpus.rows(m,["paragraphs"]))[-1]["paragraphs"],[0,2])
