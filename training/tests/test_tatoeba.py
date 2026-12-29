import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow.parquet as pq
import prepare_tatoeba as stage
import tokenize_general as general


class TatoebaTest(unittest.TestCase):
    def test_duplicate_signature(self):
        self.assertEqual(stage.signature(["A", "dog", "."]), stage.signature(["a", "DOG"]))
        self.assertNotEqual(stage.signature(["Dogs"]), stage.signature(["Dog"]))

    @classmethod
    def setUpClass(cls):
        general.initialize()

    def test_short_context_preserves_tagger_output(self):
        # The current tagger sometimes calls the food a proper name here.
        text = "We ate turkey."
        doc = general.model(text)
        row, = stage.coco.tokenize_records([dict(id="1",reference=1,text=text)],{},set(),"Tatoeba")
        self.assertEqual(row["pos"][0][2],doc[2].pos_)
        self.assertEqual(row["words"][0][2],general.tokenizer.lemma(doc[2],general.bases))
        self.assertEqual(row["original"][0][2],"turkey")

    def test_distinct_records_and_alignment(self):
        examples = [dict(id="37", text="I visited Turkey. We ate turkey for dinner."),
                    dict(id="38", text="The dogs ran.")]
        with TemporaryDirectory() as folder:
            path = Path(folder)/"part.parquet"
            stage.tokenize((path,examples,{},set()))
            a,b = pq.read_table(path).to_pylist()
        self.assertEqual(a["id"], -stage.OFFSET-37)
        self.assertNotEqual(a["id"],b["id"])
        self.assertEqual(a["title"],"Tatoeba 37")
        self.assertEqual(a["paragraphs"],[0,0])
        self.assertEqual(b["paragraphs"],[0])
        self.assertIn("turkey_PROPN",a["words"][0])
        self.assertIn("turkey",a["words"][1])
        self.assertIn("dog",b["words"][0])
        for row, example in zip([a,b],examples):
            for tokens, offsets in zip(row["original"],row["offsets"],strict=True):
                for token, start in zip(tokens,offsets,strict=True):
                    self.assertEqual(example["text"][start:start+len(token)],token)
