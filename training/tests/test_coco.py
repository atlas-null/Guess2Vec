from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from scipy.sparse import csr_matrix, save_npz

import compare_coco
import corpus
import general_scores
import prepare_coco


class CocoTests(unittest.TestCase):
    def test_caption_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            rows = [dict(reference=image, id=caption, text="text")
                    for image,caption in [("10","9"),("10","1"),("2","17")]]
            with patch.object(prepare_coco,"SOURCE",folder):
                pq.write_table(pa.Table.from_pylist(rows),folder/"pool.parquet")
                chosen = prepare_coco.choose()
                self.assertEqual([r["reference"] for r in chosen],["2","10"])
                pq.write_table(pa.Table.from_pylist(rows[::-1]),folder/"pool.parquet")
                self.assertEqual(prepare_coco.choose(),chosen)

    def test_projected_hub_and_order(self):
        import hashlib
        keys = ["x","y","z"]
        vectors = np.array([[1.,0.],[0.,1.],[-1.,0.]])
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            corpus.save_json(out/"keys.json",keys)
            report = dict(digest="fixture",vectors_sha256=hashlib.sha256(vectors.tobytes()).hexdigest())
            corpus.save_json(out/"report.json",report)
            for unit in ["sentence","paragraph"]:
                save_npz(out/(unit+".npz"),csr_matrix((3,3)))
            with patch.object(general_scores,"OUT",out), patch.object(
                    general_scores,"verified_vectors",return_value=(keys,vectors)), patch.object(
                    general_scores,"read",return_value=report):
                target, scores = general_scores.query(["x"],["y","x"])
            self.assertEqual(target,["y","x"])
            np.testing.assert_allclose(scores["baseline"],[[-.05*.35,.95*.35]])

    def test_movement(self):
        self.assertEqual(compare_coco.delta({"a":[0,0,0]},{"a":[0,0,.5]})["over035"],1)
        with self.assertRaises(ValueError):
            compare_coco.delta({"a":[0,0,0]},{"b":[0,0,0]})
