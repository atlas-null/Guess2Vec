"""Inspect General 0 token distinctions without changing baseline vocabulary."""
import csv
from importlib import import_module
import re

import pyarrow.parquet as pq
import spacy

from prepare_supplements import ROOT, SOURCES

tokenizer = import_module("03_tokenize")
CUES = {
    "bat": {"animal": {"cave", "wing", "nocturnal", "mammal", "roost", "echolocation"},
            "sports": {"baseball", "cricket", "softball", "swing", "hitter"}},
    "bank": {"finance": {"loan", "deposit", "mortgage", "account", "money"},
             "shore": {"river", "stream", "creek", "lake"}},
    "mouse": {"animal": {"rodent", "cheese", "cat", "trap"},
              "device": {"computer", "keyboard", "cursor", "click", "wireless"}},
}
TARGETS = {"turkey", "fish", "play", "saw", "may", *CUES}
PATTERN = re.compile(r"\b(?:turkey|fish|play|saw|may|bats?|banks?|mouse|mice)\b", re.I)


def pipeline():
    nlp = spacy.load("en_core_web_sm", exclude=["ner", "parser"])
    nlp.add_pipe("sentencizer")
    return nlp


def analyze(doc):
    """Return aligned evidence. Sense hints are for review only."""
    for sentence in doc.sents:
        for t in sentence:
            if not t.is_alpha:
                continue
            key = tokenizer.lemma(t)
            if t.lower_ not in TARGETS and key not in CUES:
                continue
            hint = ""
            if key in CUES and t.pos_ == "NOUN":
                context = {w.lemma_.lower() for w in doc[max(sentence.start, t.i-6):
                                                          min(sentence.end, t.i+7)]}
                hits = [sense for sense, cues in CUES[key].items() if context & cues]
                hint = hits[0] if len(hits) == 1 else "uncertain"
            yield (t.idx, t.text, key, t.pos_, hint, sentence.text)


def examples(source, limit=150):
    counts = {}
    for batch in pq.ParquetFile(ROOT / source / "pool.parquet").iter_batches(batch_size=512):
        for row in batch.to_pylist():
            for paragraph in row["text"].splitlines():
                match = PATTERN.search(paragraph)
                if match and counts.get(match[0].lower(), 0) < 20:
                    word = match[0].lower()
                    yield paragraph, row["id"]
                    counts[word] = counts.get(word, 0) + 1
                    if sum(counts.values()) >= limit:
                        return


if __name__ == "__main__":
    nlp = pipeline()
    with (ROOT / "homographs.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source", "id", "paragraph_offset", "surface", "key", "pos",
                         "sense_hint", "sentence"])
        for source in SOURCES:
            for doc, key in nlp.pipe(examples(source), as_tuples=True, batch_size=32):
                for evidence in analyze(doc):
                    writer.writerow((source, key, *evidence))
