"""Compare each supplementary run on the full vocabulary of its parent."""
import csv
import json
from math import dist
from statistics import median

import benchmark_general
import corpus
from config import MODEL_DIR
from general_scores import OUT, BLENDS

BASE = MODEL_DIR / "general/general-gen000/scores"
MATCHED = OUT / "matched"


def load(path):
    return json.loads(path.read_text())


def delta(old, new):
    if old.keys() != new.keys():
        raise ValueError("Mismatched placements")
    distances = [dist(old[k],new[k]) for k in old]
    return dict(count=len(distances), median=median(distances),
                over035=sum(d>.35 for d in distances))


def compare(blend, base=BASE, target=MATCHED, labels=("wiki", "coco")):
    left, right = labels
    def results(folder):
        with (folder / (blend+"_results.csv")).open() as f:
            return list(csv.DictReader(f))
    changes, stats = [], {}
    for a,b in zip(results(base),results(target),strict=True):
        if any(a[k]!=b[k] for k in ("id","word","A","B","split","expected","task","missing")):
            raise ValueError("Different prompts or coverage")
        label = a["split"]+"_"+a["task"]
        if a["passed"]:
            group = stats.setdefault(label, dict(total=0, gains=0, losses=0, **{left:0, right:0}))
            x,y = int(a["passed"]), int(b["passed"])
            group["total"] += 1
            group[left] += x
            group[right] += y
            group["gains"] += y>x
            group["losses"] += y<x
        changes.append({**a, right+"_rank":b["rank"], right+"_margin":b["margin_A_minus_B"],
                        right+"_passed":b["passed"]})
    with (target / (blend+"_changes.csv")).open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=changes[0])
        writer.writeheader()
        writer.writerows(changes)
    modes = {r["id"]:r["mode"] for r in benchmark_general.records("boards")}
    positions = [load(p / (blend+"_positions.json")) for p in (base,target)]
    shifts = {mode:delta(*[{k:v for k,v in pos.items() if modes[k]==mode} for pos in positions])
              for mode in ("half","full")}
    return dict(checks=stats, shifts=shifts)


def compare_supplement():
    stages = {
        "general-gen000-coco": (BASE, ("wiki", "coco")),
        "general-gen000-coco-simple-clean": (MODEL_DIR/"general/general-gen000-coco/scores",
                                              ("coco", "simple")),
        "general-gen000-coco-simple": (MODEL_DIR/"general/general-gen000-coco/scores",
                                        ("coco", "simple")),
        "general-gen000-coco-tatoeba": (MODEL_DIR/"general/general-gen000-coco/scores",
                                         ("coco", "tatoeba")),
    }
    if OUT.parent.name not in stages:
        raise ValueError("Select a supported supplementary run with GENERAL_SELECTION")
    parent, labels = stages[OUT.parent.name]
    keys = load(parent/"keys.json")
    if not set(keys).issubset(load(OUT/"keys.json")):
        raise ValueError("Supplement lost baseline terms")
    old, new = (load(p.parent/"run.json") for p in (parent, OUT))
    for field in ("settings", "min_documents", "phrases"):
        if old[field] != new[field]:
            raise ValueError(field)
    if load(parent.parent/"phrases.json") != load(OUT.parent/"phrases.json"):
        raise ValueError("Phrase dictionary changed")
    benchmark_general.main(keys, MATCHED)
    summary = {blend:compare(blend, parent, MATCHED, labels) for blend in BLENDS}
    corpus.save_json(MATCHED/"comparison.json", summary)
    print(summary["baseline"])


if __name__ == "__main__":
    compare_supplement()
