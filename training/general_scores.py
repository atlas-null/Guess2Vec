"""Compute sparse general association matrices and hub-adjusted query scores."""
from array import array
import hashlib
import json
from time import perf_counter

from train_general import OUTPUT, read, trainer
import numpy as np
from scipy import sparse

import corpus
import association_storage
import phrases
from scoring_benchmark import association

OUT = OUTPUT / "scores"
BLENDS = {"baseline": (.35, .325, .325), "context": (.2, .4, .4),
          "sentence": (.35, .65, 0)}


def verified_vectors():
    report = json.loads((OUTPUT / "run.json").read_text())
    model = trainer.Word2Vec.load(str(OUTPUT / "w2v.model"))
    wv = model.wv
    support = read("support")
    if (report["selection_digest"] != corpus.digest(read("manifest"))
            or json.loads((OUTPUT / "phrases.json").read_text()) != read("phrases")
            or report["tokens_per_epoch"] != read("summary")["merged"]
            or report["min_documents"] != 3 or report["settings"]["min_count"] != 10
            or set(wv.index_to_key) != set(support)
            or any(wv.get_vecattr(k, "count") != n or docs < 3 for k,(n,docs) in support.items())):
        raise ValueError("Training inputs or vocabulary changed")
    vectors = wv.get_normed_vectors()
    if not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors, axis=1), 1):
        raise ValueError("Invalid vectors")
    return wv.index_to_key, vectors


class Units:
    def __init__(self):
        self.indices = array("i")
        self.ptr = array("i", [0])

    def append(self, ids):
        self.indices.extend(sorted(ids))
        self.ptr.append(len(self.indices))

    def matrix(self, size):
        return sparse.csr_matrix((np.ones(len(self.indices), dtype=np.float32),
                                  self.indices, self.ptr), shape=(len(self.ptr)-1, size))


def collect(rows, ids, dictionary, *, include_components=True, premerged=False):
    sentences, paragraphs = Units(), Units()
    for row in rows:
        blocks = {}
        for i,(words,paragraph) in enumerate(zip(row["words"],row["paragraphs"],strict=True)):
            if premerged:
                if include_components:
                    raise ValueError("Cannot reconstruct component words from merged streams")
                terms = words
            else:
                merged = phrases.merge(words,row["pos"][i],row["surfaces"][i],dictionary)
                terms = words + merged if include_components else merged
            unit = {ids[k] for k in terms if k in ids}
            sentences.append(unit)
            blocks.setdefault(paragraph, set()).update(unit)
        for block in blocks.values():
            paragraphs.append(block)
    return sentences.matrix(len(ids)), paragraphs.matrix(len(ids))


def associations(matrix, batch=256):
    freq = np.asarray(matrix.sum(axis=0)).ravel().astype(float)
    blocks = []
    for i in range(0, matrix.shape[1], batch):
        joint = (matrix[:, i:i+batch].T @ matrix).tocoo()
        row = joint.row + i
        expected = freq[row] * freq[joint.col] / matrix.shape[0]
        joint.data = association(joint.data.astype(float), expected).astype(np.float32)
        joint.data[row == joint.col] = 0
        joint.eliminate_zeros()
        blocks.append(joint.tocsr())
    return sparse.vstack(blocks, format="csr")


def main():
    start = perf_counter()
    keys, vectors = verified_vectors()
    ids = {k:i for i,k in enumerate(keys)}
    OUT.mkdir(exist_ok=True)
    corpus.save_json(OUT / "keys.json", keys)
    np.save(OUT / "hub.npy", vectors @ vectors.mean(axis=0))
    manifest = read("manifest")
    premerged = manifest["settings"].get("premerged",False)
    components = manifest["settings"].get("association") != "merged_only"
    columns = ["words","paragraphs"] if premerged else ["words","pos","surfaces","paragraphs"]
    rows = corpus.rows(manifest,columns)
    matrices = collect(rows,ids,read("phrases"),premerged=premerged,include_components=components)
    report = dict(blends=BLENDS, digest=read("summary")["digest"],
                  vectors_sha256=hashlib.sha256(vectors.tobytes()).hexdigest(),
                  units_seconds=perf_counter()-start)
    for name, matrix in zip(("sentence","paragraph"), matrices):
        then = perf_counter()
        if matrix.shape[0] != manifest["counts"][name+"s"]:
            raise ValueError("Unit count mismatch")
        scores = associations(matrix)
        if not np.isfinite(scores.data).all() or (scores.data <= 0).any() or (scores.data >= 1).any():
            raise ValueError("Invalid associations")
        storage = association_storage.save(OUT / (name+".npz"), scores)
        report[name] = dict(**storage, units=matrix.shape[0], pairs=scores.nnz//2, seconds=perf_counter()-then)
        print(name, report[name], flush=True)
        del scores
    report["seconds"] = perf_counter()-start
    corpus.save_json(OUT / "report.json", report)


def query(words, vocabulary=None, *, quantize_legacy=False):
    keys, vectors = verified_vectors()
    report = json.loads((OUT / "report.json").read_text())
    if (keys != json.loads((OUT / "keys.json").read_text())
            or report["digest"] != read("summary")["digest"]
            or report["vectors_sha256"] != hashlib.sha256(vectors.tobytes()).hexdigest()):
        raise ValueError("Mismatched score data")
    ids = {key:i for i,key in enumerate(keys)}
    indices = [ids[k] for k in words]
    columns = slice(None) if vocabulary is None else [ids[k] for k in vocabulary]
    candidates = vectors[columns]
    hub = np.load(OUT / "hub.npy") if vocabulary is None else candidates @ candidates.mean(axis=0)
    semantic = vectors[indices] @ candidates.T - .1*hub
    sentence, paragraph = [association_storage.load(OUT / (name+".npz"), quantize_legacy)[indices][:,columns].toarray()
                           for name in ("sentence","paragraph")]
    return vocabulary if vocabulary is not None else keys, {name:a*semantic+b*sentence+c*paragraph for name,(a,b,c) in BLENDS.items()}


if __name__ == "__main__":
    main()
