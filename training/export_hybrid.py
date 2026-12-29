"""Export the Gen 4.1 benchmark winner for local or browser scoring."""
import csv
import json
from pathlib import Path
import shutil
import numpy as np
from scipy.sparse import csr_matrix

import corpus
import phrases
import scoring_benchmark as bench
from config import MODEL_DIR, TRAINING_DIR


def export_arrays(folder, X, mask, index, manifest, dictionary):
    keys = list(index)
    if len(keys) > 65536 or any(i != index[k] for i,k in enumerate(keys)):
        raise ValueError("Invalid uint16 key order")
    X.astype("<f4").tofile(folder / "vectors.bin")
    (X @ X[mask].mean(axis=0)).astype("<f4").tofile(folder / "hub.bin")
    pointers, indices = [0], []
    for row in corpus.rows(manifest, ["words", "pos", "surfaces"]):
        for words, tags, raw in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            present = set(words).union(phrases.merge(words, tags, raw, dictionary))
            indices.extend(index[k] for k in present if k in index)
            pointers.append(len(indices))
    n = len(pointers)-1
    S = csr_matrix((np.ones(len(indices), dtype=np.int32), indices, pointers), shape=(n,len(keys)))
    joint = (S.T @ S).tocsr()
    marginal = joint.diagonal().astype(float)
    rows = np.repeat(np.arange(len(keys)), np.diff(joint.indptr))
    expected = marginal[rows] * marginal[joint.indices] / n
    joint.data = bench.association(joint.data, expected).astype("<f4")
    joint.eliminate_zeros()
    joint.sort_indices()
    joint.indptr.astype("<u4").tofile(folder / "offsets.bin")
    joint.indices.astype("<u2").tofile(folder / "columns.bin")
    joint.data.tofile(folder / "association.bin")
    return n


def main():
    _, new, _, _, keys, index, pools, models = bench.setup()
    folder = MODEL_DIR / "agriculture/hybrid-4.1"
    folder.mkdir(exist_ok=True)
    sweep = bench.OUTPUT.parent / "hub-sweep"
    name, wv, groups, average = models[0]
    assert name == "4.1" and not average
    X = bench.vectors(wv, groups, keys, average)
    n = export_arrays(folder, X, pools["actions"], index, new[2], new[3])
    meta = dict(version="hybrid-4.1", dimensions=X.shape[1], keys=keys, sentences=n,
                allowed=np.flatnonzero(pools["actions"]).tolist(), aliases=new[2]["spellings"])
    (folder / "meta.json").write_text(json.dumps(meta))
    with (sweep / "rankings.csv").open() as f:
        cases = [[r["left"], r["right"], r["top10"].split(" | ")] for r in csv.DictReader(f)
                 if r["model"] == name and r["pool"] == "actions" and r["method"] == "hub-0.10"]
    assert len(cases) == 60
    (folder / "checks.json").write_text(json.dumps(cases))
    shutil.copy(sweep / "summary.csv", folder)
    for path in (TRAINING_DIR / "handoff").iterdir():
        if path.is_file():
            shutil.copy(path, folder)
    shutil.make_archive(str(folder), "zip", folder)


if __name__ == "__main__":
    main()
