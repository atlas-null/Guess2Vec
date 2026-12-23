import importlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

import corpus

tokenizer = importlib.import_module("03_tokenize")
trainer = importlib.import_module("04_train")


class TrainingTests(unittest.TestCase):
    def test_checkpoint_selection_and_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "original"
            original.mkdir()
            cache = root / "cache"
            pq.write_table(pa.table({
                "id": ["1", "2", "3"], "title": ["Farm", "Ocean", "Stub"],
                "text": ["Farmers grow carrots. Farmers harvest wheat. " * 100,
                         "Dolphins swim in oceans. " * 50, "Short."],
            }), original / "test.parquet")
            args = SimpleNamespace(ids=root / "ids", min_words=100, corpus="general",
                                   selection="first", checkpoint_size=2, workers=1, batch_size=4)
            with patch.multiple(tokenizer, ORIGINAL_DIR=original, TOKENIZED_DIR=cache), \
                    patch.multiple(corpus, DATA_DIR=root, TOKENIZED_DIR=cache), \
                    patch.object(trainer, "MODEL_DIR", root / "models"):
                args.ids.write_text("1 2 3 1")
                write = corpus.write_part
                def interrupt(folder, records):
                    if list(folder.glob("*.parquet")):
                        raise InterruptedError()
                    return write(folder, records)

                with patch.object(corpus, "write_part", side_effect=interrupt):
                    with self.assertRaises(InterruptedError):
                        tokenizer.persist(args)
                self.assertFalse((root / "general/tokens/first/manifest.json").exists())
                with patch.object(tokenizer, "process_batch", wraps=tokenizer.process_batch) as process:
                    tokenizer.persist(args)
                    self.assertEqual([a["id"] for a in process.call_args.args[0]], ["3"])
                args.corpus = "agriculture"
                args.ids.write_text("1 3")
                with patch.object(tokenizer, "process_batch", side_effect=AssertionError):
                    tokenizer.persist(args)
                    tokenizer.persist(args)
                folder = corpus.selection_dir("agriculture", "first")
                manifest = json.loads((folder / "manifest.json").read_text())
                self.assertEqual(manifest["counts"]["short"], 1)
                self.assertEqual(manifest["counts"]["kept"], 1)
                pos = json.loads((folder / "pos_counts.json").read_text())
                self.assertEqual(pos["farmer"]["noun"], 200)
                self.assertNotIn("dolphin", pos)
                options = trainer.parse_args(["--corpus", "agriculture", "--selection",
                                              "first", "--run-id", "fixture"])
                trainer.train(options)
                model = trainer.Word2Vec.load(str(root / "models/agriculture/fixture/w2v.model"))
                self.assertEqual((model.sg, model.vector_size, model.epochs), (1, 150, 10))
                self.assertIn("farmer", model.wv)
                self.assertNotIn("dolphin", model.wv)
                with self.assertRaises(FileExistsError):
                    trainer.train(options)
                args.ids.write_text("2")
                with self.assertRaises(ValueError):
                    tokenizer.persist(args)
