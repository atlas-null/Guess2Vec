"""Frozen COCO vocabulary, same embeddings, merged-only association units."""
import hashlib
from pathlib import Path

import general_scores as gs
from benchmark_general import records, benchmark
from compare_coco import compare, load
import corpus
import numpy as np
from scipy import sparse
from config import MODEL_DIR

ROOT = MODEL_DIR / "general/general-gen000-coco/scores"
PROBES = ("dog","hot_dog","ice","ice_cream","cream","bank","bat","fish","mouse","coffee","water")


def anchor_matrix(units, indices):
    # Keep the original unit denominator, even for units with no supported words.
    freq = np.asarray(units.sum(axis=0)).ravel().astype(float)
    joint = (units[:,indices].T @ units).toarray().astype(float)
    expected = np.outer(freq[indices],freq)/units.shape[0]
    values = gs.association(joint,expected).astype(np.float32)
    values[np.arange(len(indices)),indices] = 0
    return values, joint


def main():
    keys = load(ROOT/"keys.json")
    names = load(ROOT/"anchors.json")
    old = gs.OUT if gs.OUT == ROOT else gs.OUT/"matched"
    if load(old/"keys.json") != keys or load(old/"anchors.json") != names:
        raise ValueError("Baseline key ordering mismatch")
    target = gs.OUT/"merged_only"
    target.mkdir(exist_ok=True)
    all_keys, vectors = gs.verified_vectors()
    report = load(gs.OUT/"report.json")
    if (report["vectors_sha256"] != hashlib.sha256(vectors.tobytes()).hexdigest()
            or report["digest"] != gs.read("summary")["digest"]):
        raise ValueError("Baseline changed")
    ids = {k:i for i,k in enumerate(all_keys)}
    columns = [ids[k] for k in keys]
    anchors = names+[k for k in PROBES if k in keys and k not in names]
    indices = [ids[k] for k in anchors]
    v = vectors[columns] if gs.OUT != ROOT else vectors
    hub = v @ v.mean(axis=0)
    semantic = vectors[indices] @ v.T - .1*hub
    m = gs.read("manifest")
    rows = corpus.rows(m,["words","pos","surfaces","paragraphs"])
    matrices = gs.collect(rows,ids,gs.read("phrases"),include_components=False)
    old_links, merged_links, joint = [], [], {}
    for kind, matrix in zip(("sentence","paragraph"),matrices):
        if len(matrix.indptr)-1 != report[kind]["units"]:
            raise ValueError("Changed unit count")
        before = gs.association_storage.load(gs.OUT/(kind+".npz"))[indices][:,columns].toarray()
        after, counts = anchor_matrix(matrix,indices)
        old_links.append(before)
        merged_links.append(after[:,columns])
        joint[kind] = {k:int(counts[anchors.index("dog"),ids[k]]) for k in ("hot_dog","bun","brown","cat")}
    blends, probes = {}, {}
    for blend,(a,b,c) in gs.BLENDS.items():
        before = a*semantic + b*old_links[0] + c*old_links[1]
        after = a*semantic + b*merged_links[0] + c*merged_links[1]
        saved = np.fromfile(old/(blend+".bin"),dtype="<f4").reshape(len(names),len(keys))
        np.testing.assert_allclose(before[:len(names)],saved,atol=1e-6,rtol=0)
        blends[blend] = after[:len(names)]
        if blend == "baseline":
            for k in PROBES:
                if k not in anchors:
                    continue
                probes[k] = {}
                for policy, values in [("components",before),("merged",after)]:
                    scores = values[anchors.index(k)]
                    order = [keys[j] for j in np.argsort(-scores,kind="stable") if keys[j]!=k]
                    probes[k][policy] = dict(top=order[:10],ranks={t:order.index(t)+1 for t in
                        ("hot_dog","bun","brown","cat","dog","ice_cream","cream","ice","water","shrimp")
                        if t!=k and t in keys})
    corpus.save_json(target/"keys.json",keys)
    benchmark(records("key"),records("boards"),names,keys,blends,target)
    comparison = {label:compare(label,old,target,("components","merged")) for label in blends}
    corpus.save_json(target/"comparison.json",dict(comparison=comparison,probes=probes,
                     merged_joint=joint,digest=report["digest"],vectors_sha256=report["vectors_sha256"]))
    print(gs.OUT.parent.name,"complete",flush=True)


if __name__ == "__main__":
    main()
