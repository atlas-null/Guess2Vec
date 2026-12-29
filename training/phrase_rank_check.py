"""Check whether rank gains persist when competing phrases are excluded."""
import csv
import json
from pathlib import Path
from statistics import median
import numpy as np
from config import MODEL_DIR, TRAINING_DIR

BASE = MODEL_DIR/"general/general-gen000-coco/scores"


def main():
    keys = json.loads((BASE/"keys.json").read_text())
    anchors = json.loads((BASE/"anchors.json").read_text())
    ids = {k:i for i,k in enumerate(keys)}
    names = {k:i for i,k in enumerate(anchors)}
    single = np.array(["_" not in k.removesuffix("_PROPN") for k in keys])
    print("single keys",single.sum())
    with (TRAINING_DIR/"benchmarks/general/phrase_comparison.csv").open("w",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        fields = "id split theme task word A B expected rank merged_rank margin_A_minus_B merged_margin passed merged_passed missing".split()
        writer.writerow(["model","blend",*fields,"single_rank","merged_single_rank"])
        for suffix in ("","-tatoeba","-simple-clean"):
            folder = BASE.parent.with_name(BASE.parent.name+suffix)/"scores"
            old = folder/"matched" if suffix else folder
            new = folder/"merged_only"
            for p in (old,new):
                if (json.loads((p/"keys.json").read_text()) != keys or
                    json.loads((p/"anchors.json").read_text()) != anchors):
                    raise ValueError("Inconsistent keys")
            for blend in ("baseline","context","sentence"):
                scores = [np.fromfile(p/(blend+".bin"),dtype="<f4").reshape(len(names),len(keys))
                          for p in (old,new)]
                pairs = []
                with (new/(blend+"_changes.csv")).open() as stream:
                    for row in csv.DictReader(stream):
                        ranks = ["",""]
                        if row["rank"]:
                            a,b = ids[row["word"]],ids[row["A"]]
                            mask = single.copy()
                            mask[a] = False
                            if not mask[b]:
                                raise ValueError(row)
                            values = [s[names[row["word"]]] for s in scores]
                            ranks = [int((v[mask]>=v[b]).sum()) for v in values]
                            pairs.append(ranks)
                        writer.writerow([folder.parent.name,blend,*[row[k] for k in fields],*ranks])
                print(suffix,blend,sum(a>b for a,b in pairs),sum(a<b for a,b in pairs),
                      [median(col) for col in zip(*pairs)])


if __name__ == "__main__":
    main()
