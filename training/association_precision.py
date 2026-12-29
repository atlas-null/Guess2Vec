"""Temporary disk round-trips of General 1C association scores only."""
import csv
import hashlib
import json
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy import sparse

from benchmark_general1 import EXTRA, RESULTS, bench, gs, prompts, read_csv


def read(path):
    return json.loads(path.read_text())


def roundtrip(source, kind, temp, indices):
    matrix = sparse.load_npz(source)
    values = matrix.data
    if values.dtype != np.float32 or not (0 <= values.min() <= values.max() <= 1):
        raise ValueError(source)
    if kind == "float32":
        return matrix[indices].toarray(), source.stat().st_size, 0, 0, 0
    scale = np.float32(1)
    if kind.startswith("uint"):
        scale = np.float32(values.max() / float(np.iinfo(kind).max))
        encoded = np.rint(values / scale).astype(kind)
    else:
        encoded = values.astype(kind)
    path = temp / "trial.npz"
    np.savez(path, data=encoded, indices=matrix.indices, indptr=matrix.indptr,
             shape=matrix.shape, scale=scale)
    with np.load(path) as data:
        decoded = data["data"].astype(np.float32) * data["scale"]
        restored = sparse.csr_matrix((decoded, data["indices"], data["indptr"]),
                                     shape=tuple(data["shape"]))
    error = np.abs(values - decoded)
    return (restored[indices].toarray(), path.stat().st_size, float(error.mean(dtype=float)),
            float(error.max()), int(np.count_nonzero(decoded == 0)))


def main(temp):
    if gs.OUTPUT.name != "general-gen001c":
        raise ValueError("Set GENERAL_SELECTION and GENERAL_RUN to general-gen001c")
    folder = RESULTS / gs.OUTPUT.name / "full"
    keys, vectors = gs.verified_vectors()
    assert keys == read(folder/"keys.json") == read(gs.OUT/"keys.json")
    assert hashlib.sha256(vectors.tobytes()).hexdigest() == read(gs.OUT/"report.json")["vectors_sha256"]
    names = read(folder/"anchors.json")
    rows, boards, probes = prompts()
    ids = {k:i for i,k in enumerate(keys)}
    indices = [ids[k] for k in names]
    semantic = vectors[indices] @ vectors.T - .1*np.load(gs.OUT/"hub.npy")
    old = read_csv(folder/"baseline_results.csv")
    positions = read(folder/"baseline_positions.json")
    result = []
    def nearest(scores):
        masked = scores.copy()
        masked[np.arange(len(indices)), indices] = -np.inf
        return np.argsort(-masked, axis=1, kind="stable")[:, :30]

    for kind in ["float32","float16","uint16","uint8"]:
        stats = dict(storage=kind)
        scores = .35*semantic
        for name in ["sentence","paragraph"]:
            data, size, mae, peak, zeros = roundtrip(gs.OUT/(name+".npz"), kind, temp, indices)
            for label, value in zip(["bytes","mae","max_error","zeros"], [size,mae,peak,zeros]):
                stats[name+"_"+label] = value
            scores += .325*data
            del data
        if kind == "float32":
            reference = np.fromfile(folder/"baseline.bin", dtype="<f4").reshape(scores.shape)
            np.testing.assert_array_equal(scores,reference)
            top = nearest(scores)
        bench.benchmark(rows+probes, boards, names, keys, {"baseline":scores}, temp)
        new = read_csv(temp/"baseline_results.csv")
        assert [x["id"] for x in new] == [x["id"] for x in old]
        current = read(temp/"baseline_positions.json")
        assert current.keys() == positions.keys()
        moves = [dist(v,current[k]) for k,v in positions.items()]
        neighbors = nearest(scores)
        stats.update(passes=sum(x["passed"]=="1" for x in new[:len(rows)]),
                     probe_passes=sum(x["passed"]=="1" for x in new[len(rows):]),
                     flips=sum(a["passed"]!=b["passed"] for a,b in zip(old,new)),
                     changed_ranks=sum(a["rank"]!=b["rank"] for a,b in zip(old,new)),
                     ranked=sum(bool(a["rank"]) for a in old),
                     anchors=len(names), top30_replaced=sum(len(set(a)-set(b)) for a,b in zip(top,neighbors)),
                     placements=len(moves), median_move=np.median(moves), max_move=max(moves))
        print(stats,flush=True)
        result.append(stats)
    with (EXTRA/"precision.csv").open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=result[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        main(Path(tmp))
