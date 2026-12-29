"""Compare General 1 to General 0 under the same merged-only association policy."""
import csv
import json
import numpy as np

import general_scores as gs
import benchmark_general as bench
from test_phrase_policy import anchor_matrix
from config import DATA_DIR, MODEL_DIR, TRAINING_DIR
import corpus

REFERENCE = "general-gen000-coco"
RUNS = (REFERENCE,"general-gen001a","general-gen001b","general-gen001c")
EXTRA = TRAINING_DIR/"benchmarks/general1"
RESULTS = DATA_DIR/"general/benchmarks/gen001"


def read_csv(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def prompts():
    rows = bench.records("key")+read_csv(EXTRA/"key.csv")
    boards = bench.records("boards")+read_csv(EXTRA/"boards.csv")
    probes = read_csv(EXTRA/"new.csv")
    return rows,boards,probes


def targets(rows,boards):
    names = set()
    for row in rows:
        names.update([row["A"],row["B"]] if row["B"] else [row["word"]])
    for row in boards:
        names.update(w for axis in bench.board_axes(row) for w in axis if w)
    return names


def reference(names,keys):
    # The original saved matrices included phrase components. Regenerate just
    # the frozen reference rows and verify them against the prior experiment.
    raw,vectors = gs.verified_vectors()
    if raw != keys:
        raise ValueError("Unexpected reference order")
    manifest = gs.read("manifest")
    rows = corpus.rows(manifest,["words","pos","surfaces","paragraphs"])
    ids = {k:i for i,k in enumerate(keys)}
    units = gs.collect(rows,ids,gs.read("phrases"),include_components=False)
    indices = [ids[k] for k in names]
    semantic = vectors[indices]@vectors.T - .1*(vectors@vectors.mean(axis=0))
    sentence,para = [anchor_matrix(m,indices)[0] for m in units]
    blends = {label:a*semantic+b*sentence+c*para for label,(a,b,c) in gs.BLENDS.items()}
    source = gs.OUT/"merged_only"
    prior = json.loads((source/"anchors.json").read_text())
    for label,values in blends.items():
        saved = np.fromfile(source/(label+".bin"),dtype="<f4").reshape(len(prior),len(keys))
        for i,k in enumerate(prior):
            if k in names:
                np.testing.assert_allclose(values[names.index(k)],saved[i],atol=1e-6,rtol=0)
    return blends


def main():
    run = gs.OUTPUT.name
    if run not in RUNS:
        raise ValueError(run)
    folder = RESULTS/run
    folder.mkdir(exist_ok=True,parents=True)
    base = MODEL_DIR/"general"/REFERENCE
    keys = json.loads((base/"scores/keys.json").read_text())
    baseline = json.loads((base/"run.json").read_text())
    report = json.loads((gs.OUTPUT/"run.json").read_text())
    for field in ("settings","min_documents","phrases"):
        if report[field]!=baseline[field]:
            raise ValueError(field)
    if gs.read("phrases") != json.loads((base/"phrases.json").read_text()):
        raise ValueError("Changed phrase dictionary")
    rows,boards,probes = prompts()
    corpus.save_json(folder/"inputs.json",dict(digest=corpus.digest([rows,boards,probes]),
                     selection=report["selection_digest"],policy="merged_only"))
    names = sorted(targets(rows,boards)&set(keys))
    if run==REFERENCE:
        blends = reference(names,keys)
    else:
        if not gs.read("manifest")["settings"]["premerged"]:
            raise ValueError("Expected premerged input")
        _,blends = gs.query(names,keys)
    corpus.save_json(folder/"keys.json",keys)
    bench.benchmark(rows,boards,names,keys,blends,folder)
    if run==REFERENCE:
        return
    # Measure coverage on the actual expanded vocabulary. New-source probes
    # are reported separately and never added to the matched comparison.
    extra = folder/"full"
    extra.mkdir(exist_ok=True)
    names = sorted(targets(rows+probes,boards)&gs.read("support").keys())
    keys,blends = gs.query(names)
    corpus.save_json(extra/"keys.json",keys)
    bench.benchmark(rows+probes,boards,names,keys,{"baseline":blends["baseline"]},extra)


if __name__=="__main__":
    main()
