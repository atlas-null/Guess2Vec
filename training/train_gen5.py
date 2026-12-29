"""Train Gen 5 from the selected category review without proposing another round."""
import argparse
import csv
import json
import sqlite3

import corpus
import expand
import evidence
import phrases
from config import DATA_DIR, MODEL_DIR
from offline_index import INDEX


def selection():
    base = expand.ROOT / "pos-gen004"
    review = DATA_DIR / "agriculture/retrieval/gen004-categories"
    members = json.loads((base / "members.json").read_text())
    original = corpus.selection_dir("agriculture", "clean-gen004")
    manifest = json.loads((original / "manifest.json").read_text())
    if len(members) != 1000 or sorted(members) != manifest["ids"]:
        raise ValueError("Gen 4.1 membership mismatch")
    with (review / "selected.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    additions = {r["id"]: dict(title=r["title"], topic=r["topic"]) for r in rows}
    if len(rows) != 500 or len(additions) != 500 or additions.keys() & members.keys():
        raise ValueError("Expected 500 unique new IDs")
    if additions != json.loads((review / "proposed.json").read_text()):
        raise ValueError("Selected CSV and proposal disagree")
    return {**members, **additions}


def verify():
    import numpy as np
    from gensim.models import Word2Vec

    output = MODEL_DIR / "agriculture/gen5"
    source = corpus.selection_dir("agriculture", "clean-gen005")
    manifest = json.loads((source / "manifest.json").read_text())
    report = json.loads((output / "run.json").read_text())
    prior = json.loads((output.parent / "gen4.1/run.json").read_text())
    for field in ("settings", "min_documents", "preprocessing", "phrases"):
        if report[field] != prior[field]:
            raise ValueError(f"Gen 4.1 mismatch in {field}")
    if report["selection_digest"] != corpus.digest(manifest) or sorted(selection()) != manifest["ids"]:
        raise ValueError("Training selection mismatch")
    dictionary = json.loads((output / "phrases.json").read_text())
    concepts = json.loads((expand.ROOT / "clean-gen005/concepts.json").read_text())
    counts, docs, _ = evidence.support(manifest, dictionary)
    expected = {k for k, n in counts.items() if n >= 10 and docs[k] >= 3}
    wv = Word2Vec.load(str(output / "w2v.model")).wv
    if wv.vectors.shape != (len(expected), 150) or not np.isfinite(wv.vectors).all():
        raise ValueError("Invalid vector matrix")
    if expected != set(wv.index_to_key) or any(wv.get_vecattr(k, "count") != counts[k] for k in expected):
        raise ValueError("Post-merge vocabulary differs from model")
    for term in dictionary:
        key = term.replace(" ", "_")
        if key not in wv or not phrases.supported(counts[key], docs[key], bool(concepts[term]["titles"])):
            raise ValueError(f"Insufficient phrase evidence for {term}")
    old = Word2Vec.load(str(output.parent / "gen4.1/w2v.model")).wv
    with (source / "vocabulary.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["key", "gen4.1_vector_count", "gen5_count", "articles", "gen5_kept"])
        for k in sorted(set(old.index_to_key) | set(counts)):
            writer.writerow([k, old.get_vecattr(k, "count") if k in old else "", counts[k], docs[k], k in wv])
    print("Verified", len(wv), "vectors,", len(dictionary), "phrases,",
          sum(t.count(" ") == 2 for t in dictionary), "triples")


def main():
    members = selection()
    folder = expand.ROOT / "clean-gen005"
    output = MODEL_DIR / "agriculture/gen5"
    if output.exists():
        raise FileExistsError(output)
    db = sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)
    for key, entry in members.items():
        if db.execute("SELECT title FROM pages WHERE id=?", (key,)).fetchone() != (entry["title"],):
            raise ValueError(f"Snapshot title mismatch for {key}")
    expand.prepare(db, folder, members)
    db.close()
    corpus.save_json(folder / "preparation.json", expand.TIMES)
    source = corpus.selection_dir("agriculture", folder.name)
    manifest = json.loads((source / "manifest.json").read_text())
    prior = json.loads((MODEL_DIR / "agriculture/gen4.1/run.json").read_text())
    if manifest["settings"] != prior["preprocessing"] or "spellings" in manifest:
        raise ValueError("Expected the Gen 4.1 tokenizer")
    flags = ["--corpus", "agriculture", "--selection", folder.name, "--run-id", "gen5", "--phrases"]
    for key, value in prior["settings"].items():
        if key not in ("sg", "hs"):
            flags.extend(["--" + key.replace("_", "-"), str(value)])
    expand.trainer.train(expand.trainer.parse_args(flags))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    if not parser.parse_args().verify_only:
        main()
    verify()
