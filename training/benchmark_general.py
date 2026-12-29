"""Fixed General 0 diagnostics over all supported keys. No human labels assumed."""
import csv
import json
import subprocess
from collections import defaultdict

from general_scores import OUT, query, read
import corpus
from config import TRAINING_DIR
from general_coverage import BASE
import numpy as np


def records(name):
    with (BASE / (name+".csv")).open() as f:
        return list(csv.DictReader(f))


def board_axes(row):
    return [(None if axis == "z" and row["mode"] == "half" else row[axis+"_minus"],
             row[axis+"_plus"]) for axis in "xyz"]


def evaluate(rows, scores, ids, anchors):
    stats = defaultdict(lambda: dict(total=0, available=0, passed=0))
    results = []
    for row in rows:
        word, a, b = (row[k] for k in ("word","A","B"))
        answer = row["expected"]
        task = "review" if answer == "review" else row["task"]
        group = stats[row["split"]+"_"+task]
        group["total"] += 1
        missing = [k for k in (word,a,b) if k and k not in ids]
        result = dict(row, missing=" ".join(missing), rank="", margin_A_minus_B="", passed="")
        results.append(result)
        if missing:
            continue
        group["available"] += 1
        if b:
            margin = float(scores[anchors[a],ids[word]] - scores[anchors[b],ids[word]])
            result["margin_A_minus_B"] = margin
            if task == "review":
                continue
            passed = margin > 0 if answer == "A" else margin < 0
        else:
            values = scores[anchors[word]]
            mask = values >= values[ids[a]]
            mask[ids[word]] = False
            result["rank"] = int(mask.sum())
            passed = result["rank"] <= int(answer)
        result["passed"] = int(passed)
        group["passed"] += int(passed)
    for name, group in stats.items():
        if name.endswith("_review"):
            del group["passed"]
    return stats, results


def main(vocabulary=None, output=OUT):
    rows, boards = records("key"), records("boards")
    targets = {"fish","bank","turkey","turkey_PROPN","bat","mouse","dog","hammer","coffee"}
    for row in rows:
        targets.update([row["A"],row["B"]] if row["B"] else [row["word"]])
    for row in boards:
        targets.update(w for axis in board_axes(row) for w in axis if w)
    output.mkdir(exist_ok=True)
    names = sorted(targets & (read("support").keys() if vocabulary is None else set(vocabulary)))
    keys, blends = query(names, vocabulary)
    if vocabulary is not None:
        corpus.save_json(output / "keys.json", keys)
    benchmark(rows, boards, names, keys, blends, output)


def benchmark(rows, boards, names, keys, blends, output):
    ids = {k:i for i,k in enumerate(keys)}
    anchors = {k:i for i,k in enumerate(names)}
    corpus.save_json(output / "anchors.json", names)
    groups = defaultdict(list)
    for row in boards:
        groups[row["id"].split("-")[0]].append(row)
    usable, missing = [], {}
    for board, group in groups.items():
        axes = board_axes(group[0])
        needed = {w for pair in axes for w in pair if w} | {r["word"] for r in group}
        if needed - ids.keys():
            missing[board] = sorted(needed - ids.keys())
            continue
        usable.append(dict(axes=[dict(neg=ids.get(a), pos=ids[b]) for a,b in axes],
                           words=[(r["id"], ids[r["word"]]) for r in group]))
    report = dict(missing_boards=missing, complete_boards=len(usable))
    for name, scores in blends.items():
        if not np.isfinite(scores).all():
            raise ValueError(name)
        path = output / (name+".bin")
        scores.astype("<f4").tofile(path)
        data = dict(path=str(path), count=len(keys), anchors=[ids[k] for k in names],boards=usable)
        positions = json.loads(subprocess.check_output(
            ["node", TRAINING_DIR / "general_positions.mjs"], input=json.dumps(data), text=True))
        corpus.save_json(output / (name+"_positions.json"), positions)
        stats, details = evaluate(rows, scores, ids, anchors)
        with (output / (name+"_results.csv")).open("w", newline="") as f:
            writer = csv.DictWriter(f,fieldnames=details[0])
            writer.writeheader()
            writer.writerows(details)
        report[name] = stats
        neighbors = {}
        for k,i in anchors.items():
            order = np.argsort(-scores[i],kind="stable")
            neighbors[k] = [keys[j] for j in order[:11] if j!=ids[k]][:10]
        corpus.save_json(output / (name+"_neighbors.json"), neighbors)
    corpus.save_json(output / "benchmark.json", report)
    print(report["baseline"], missing)


if __name__ == "__main__":
    main()
