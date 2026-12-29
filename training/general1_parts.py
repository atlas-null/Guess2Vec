"""Merge the fixed phrase dictionary once per document and preserve paragraph alignment."""
from collections import Counter
import json

import corpus
import phrases
import pyarrow.parquet as pq
import tokenize_general as tg
from config import DATA_DIR, TOKENIZED_DIR
from select_general1 import DEST

PARENT = DATA_DIR / "general/tokens/general-gen000-coco"
SIMPLE = PARENT.with_name("general-gen000-coco-simple-clean")
CACHE = DEST / "merged"
FIELDS = ["words","pos","surfaces","paragraphs"]


def load(path):
    return json.loads(path.read_text())


def checkpoints(kind, dest=DEST):
    info = load(dest/(kind+".json"))
    return [DATA_DIR/"general/checkpoints"/corpus.digest(info["settings"])/p for p in info["parts"]]


def compress(row,dictionary):
    sentences = [phrases.merge(*items,dictionary)
                 for items in zip(row["words"],row["pos"],row["surfaces"],strict=True)]
    if len(sentences)!=len(row["paragraphs"]):
        raise ValueError("Unaligned paragraphs")
    return dict(id=row["id"],words=sentences,paragraphs=row["paragraphs"])


def join_caption(first, second):
    if first["id"]!=second["id"] or first["id"]>=0:
        raise ValueError("Invalid caption pair")
    return dict(id=first["id"],words=first["words"]+second["words"],
                paragraphs=[0]*len(first["words"])+[1]*len(second["words"]))


def write_batch(name,rows,cache=CACHE):
    path = cache / (name+".parquet")
    tg.write(path, rows)
    return path.name


def read_rows(path,columns=FIELDS):
    for batch in pq.ParquetFile(path).iter_batches(batch_size=128,columns=["id",*columns]):
        yield from batch.to_pylist()


def existing():
    CACHE.mkdir(exist_ok=True)
    parent = load(PARENT/"manifest.json")
    dictionary = load(PARENT/"phrases.json")
    second = {}
    for path in checkpoints("coco"):
        for row in read_rows(path):
            second[row["id"]] = compress(row,dictionary)
    parts = dict(pilot=[],single=[],double=[])
    for i,name in enumerate(parent["parts"]):
        path = TOKENIZED_DIR/corpus.digest(parent["settings"])/name
        first = [compress(row,dictionary) for row in read_rows(path)]
        if name.startswith("coco-"):
            parts["single"].append(write_batch(f"single-{i}",first))
            paired = [join_caption(r,second.pop(r["id"])) if r["id"] in second else r for r in first]
            parts["double"].append(write_batch(f"double-{i}",paired))
        else:
            parts["pilot"].append(write_batch(f"pilot-{i}",first))
    if second:
        raise ValueError("Unmatched additional captions")
    corpus.save_json(DEST/"existing.json",parts)


if __name__=="__main__":
    existing()
