"""Compare six models on General 1A keys and on each model's native keys."""
import json
import numpy as np
import corpus
from benchmark_general1 import (bench, gs, prompts as previous, read_csv, targets,
                                RESULTS as PRIOR, MODEL_DIR)
from general2_cases import EXTRA

RESULTS = PRIOR.with_name("gen002")
RUNS = tuple("general-gen00"+gen+v for gen in "12" for v in "abc")


def prompts():
    questions, boards, probes = previous()
    return (questions+read_csv(EXTRA/"key.csv"), boards+read_csv(EXTRA/"boards.csv"),
            probes+read_csv(EXTRA/"new.csv"))


def load(path):
    return json.loads(path.read_text())


def main():
    run = gs.OUTPUT.name
    if run not in RUNS:
        raise ValueError(run)
    root = MODEL_DIR/"general"
    base = root/RUNS[0]
    info = load(gs.OUTPUT/"run.json")
    control = load(base/"run.json")
    for field in ("settings","min_documents","phrases"):
        if info[field]!=control[field]:
            raise ValueError(field)
    if gs.read("phrases") != load(base/"phrases.json") or gs.read("manifest")["settings"]["association"]!="merged_only":
        raise ValueError("Changed phrase policy")
    report = load(gs.OUT/"report.json")
    if run in RUNS[3:]:
        for unit in ("sentence","paragraph"):
            if report[unit]["storage"]!="uint16-csr-v1":
                raise ValueError("Storage mismatch")
    rows, boards, probes = prompts()
    digest = corpus.digest([rows,boards,probes])
    for mode in ("matched","native"):
        dest = RESULTS/run/mode
        dest.mkdir(exist_ok=True,parents=True)
        common = mode=="matched"
        keys = load(base/"scores/keys.json") if common else load(gs.OUT/"keys.json")
        questions = rows if common else rows+probes
        names = sorted(targets(questions,boards)&set(keys))
        actual, blends = gs.query(names,keys if common else None,quantize_legacy=True)
        if actual!=keys:
            raise ValueError("Wrong vocabulary")
        corpus.save_json(dest/"keys.json",keys)
        bench.benchmark(questions,boards,names,keys,blends if common else {"baseline":blends["baseline"]},dest)
        corpus.save_json(dest/"inputs.json",dict(digest=digest,selection=info["selection_digest"],
                         encoding="uint16-csr-v1",key_digest=corpus.digest(keys)))
        del blends


if __name__=="__main__":
    main()
