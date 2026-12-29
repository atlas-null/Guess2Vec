"""Check frozen prompts against pre-fit support, without reading expected answers."""
import csv
import json
from collections import defaultdict

import corpus
from config import TRAINING_DIR

BASE = TRAINING_DIR / "benchmarks/general"
SOURCE = corpus.selection_dir("general", "general-gen000")


def coverage(vocabulary):
    report = {}
    for filename in ("blind", "blind_placements"):
        groups = defaultdict(set)
        with (BASE / f"{filename}.csv").open() as stream:
            for row in csv.DictReader(stream):
                fields = (["word", "A", "B"] if filename == "blind" else
                          ["word", "x_minus", "x_plus", "y_minus", "y_plus", "z_minus", "z_plus"])
                key = row["id"].split("-")[0]
                groups[key].update(row[k] for k in fields if row[k])
        required = set().union(*groups.values())
        report[filename] = dict(total=len(groups), complete=sum(words <= vocabulary for words in groups.values()),
                                unique=len(required), missing=sorted(required - vocabulary))
    return report


if __name__ == "__main__":
    report = coverage(set(json.loads((SOURCE / "support.json").read_text())))
    corpus.save_json(SOURCE / "coverage.json", report)
    print(json.dumps(report, indent=2))
