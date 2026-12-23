"""Audit the original and proposed Gen 4 vocabulary without building a model."""
from collections import Counter, defaultdict
import csv
import json
import sqlite3

from gensim.models import Word2Vec
import spacy

import corpus
import evidence
import phrases
from config import MODEL_DIR
from offline_index import INDEX


def write(folder, name, header, rows):
    with (folder / name).open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header.split())
        writer.writerows(rows)


def forms(manifest):
    raw = defaultdict(Counter)
    caps = Counter()
    columns = ["words", "surfaces"]
    if manifest["settings"]["format_version"] >= 6:
        columns.append("excluded_caps")
    for row in corpus.rows(manifest, columns):
        caps.update(row.get("excluded_caps", []))
        for words, surface in zip(row["words"], row["surfaces"], strict=True):
            for key, text in zip(words, filter(bool, surface), strict=True):
                raw[key][text] += 1
    return raw, caps


def main():
    old = corpus.selection_dir("agriculture", "pos-gen004")
    folder = corpus.selection_dir("agriculture", "clean-gen004")
    original, updated = [json.loads((p / "manifest.json").read_text()) for p in (old, folder)]
    if original["ids"] != updated["ids"] or updated["counts"]["kept"] != 1000:
        raise ValueError("Expected the complete frozen Gen 4 selection")
    db = sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)
    stats = phrases.discover(updated, db)
    db.close()
    dictionary = evidence.supported_phrases(updated, stats)
    corpus.save_json(folder / "phrases.json", dictionary)
    counts, docs, peak = evidence.support(updated, dictionary)
    minimum, articles = evidence.thresholds(updated)
    keep = {k for k, n in counts.items() if n >= minimum and docs[k] >= articles}
    wv = Word2Vec.load(str(MODEL_DIR / "agriculture/pos-gen004-phrases/w2v.model")).wv
    before, _ = forms(original)
    after, caps = forms(updated)
    write(folder, "caps.csv", "surface removed", caps.most_common())
    write(folder, "vocabulary.csv", "key original_count new_count articles peak_article_count retained",
          ((k, int(wv.get_vecattr(k, "count")) if k in wv else 0, counts[k], docs[k], peak[k], k in keep)
           for k in sorted(set(wv.index_to_key) | set(counts))))
    index = spacy.load("en_core_web_sm").get_pipe("lemmatizer").lookups.get_table("lemma_index")
    bases = set().union(*index.values())
    def changes():
        for key in sorted(set(before) | set(after)):
            if key.endswith("_PROPN"):
                continue
            for surface in sorted(set(before[key]) | set(after[key])):
                if surface == key:
                    continue
                suspect = key not in bases and not after[key][key]
                yield (key, surface, before[key][surface], after[key][surface], suspect, key in keep)
    write(folder, "lemmas.csv", "key surface old_uses new_uses unsupported retained", changes())
    print("Original vectors:", len(wv), "projected:", len(keep), "phrases:", len(dictionary))
    print("All-caps occurrences excluded:", caps.total(), "SCION:", caps["SCION"])


if __name__ == "__main__":
    main()
