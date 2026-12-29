"""Fit a verified general selection."""
from importlib import import_module
from collections import Counter
import json
import os
from time import perf_counter

trainer = import_module("04_train")
import corpus
import phrases
from config import MODEL_DIR

NAME = corpus.label(os.environ.get("GENERAL_SELECTION", "general-gen000"))
SOURCE = corpus.selection_dir("general", NAME)
RUN = corpus.label(os.environ.get("GENERAL_RUN", NAME))
OUTPUT = MODEL_DIR / "general" / RUN


def read(name):
    return json.loads((SOURCE / (name + ".json")).read_text())


def main(vector_size=150):
    if OUTPUT.exists():
        raise FileExistsError(OUTPUT)
    start = perf_counter()
    m, d, summary = map(read, ["manifest", "phrases", "summary"])
    sentences, documents, counts = [], Counter(), Counter()
    premerged = m["settings"].get("premerged", False)
    fields = ["words"] if premerged else ["words","pos","surfaces"]
    for row in corpus.rows(m, fields):
        seen = set()
        stream = row["words"] if premerged else (phrases.merge(*s,d) for s in
                zip(row["words"],row["pos"],row["surfaces"],strict=True))
        for merged in stream:
            sentences.append(merged)
            counts.update(merged)
            seen.update(merged)
        documents.update(seen)
    digest = corpus.digest([m,d])
    vocab = {k:[n,documents[k]] for k,n in counts.items() if n>=10 and documents[k]>=3}
    if digest != summary["digest"] or vocab != read("support") or counts.total()!=summary["merged"]:
        raise ValueError("Selection or support mismatch")
    print("Prepared", len(sentences), "sentences in", perf_counter()-start, flush=True)
    args = trainer.parse_args(["--corpus","general","--selection",NAME,"--run-id",RUN,
                               "--vector-size",str(vector_size),
                               "--phrases","--epochs","20"])
    trainer.train(args, prepared=(digest,sentences,documents))


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vector-size", type=int, default=150)
    main(parser.parse_args().vector_size)
