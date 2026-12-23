"""Print a CSV review sheet or audit concept coverage without training."""
import argparse
from collections import Counter
import csv
import json
import sys

import numpy as np
from gensim.models import Word2Vec

import config
import corpus
import phrases
from gameplay import ACTIONS, CONCEPTS, label, noun, representatives

RUNS = ("pos-gen004-phrases", "gen4.1")
PAIRS = """hay cattle pasture
tractor wheat combine_harvester
cow milk dairy_farm
flower honey nectar
sheep wool shear
wheat bread flour
soil water irrigation
bee flower pollinate
corn grain maize
farm tractor plough
seed soil plant
crop water irrigate
grass cattle graze
wheat harvest reap
barn hay bale
sheep grass pasture
milk bread butter
bee honey hive
fish plant aquaponics
water plant hydroponics"""


def load_run(run):
    folder = config.MODEL_DIR / "agriculture" / run
    report = json.loads((folder / "run.json").read_text())
    root = corpus.selection_dir("agriculture", report["selection"])
    manifest = json.loads((root / "manifest.json").read_text())
    if corpus.digest(manifest) != report["selection_digest"]:
        raise ValueError(f"Selection changed for {run}")
    wv = Word2Vec.load(str(folder / "w2v.model")).wv
    pos = json.loads((root / "pos_counts.json").read_text())
    return wv, pos, manifest, json.loads((folder / "phrases.json").read_text())


def action_names(keys, pos):
    return {name for name, key in representatives(keys).items()
            if noun(key, pos) or name in ACTIONS or name in CONCEPTS.values()}


def support(manifest, dictionary):
    docs = Counter()
    for row in corpus.rows(manifest, ["words", "pos", "surfaces"]):
        seen = set()
        for sentence in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            seen.update(phrases.merge(*sentence, dictionary))
        docs.update(seen)
    return docs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", choices=RUNS, default=RUNS[0])
    parser.add_argument("--shared", action="store_true", help="Also rank with identical action-enabled answer labels")
    parser.add_argument("--coverage", nargs="+", metavar="CONCEPT")
    parser.add_argument("--pair", nargs=3, action="append", metavar=("LEFT", "RIGHT", "TARGET"))
    args = parser.parse_args()
    wv, pos, manifest, dictionary = load_run(args.run)
    keys = wv.index_to_key
    reps = representatives(keys)
    out = csv.writer(sys.stdout)
    docs = support(manifest, dictionary)
    if args.coverage:
        out.writerow(["concept", "key", "uses", "articles", "preview_allowed", "representative"])
        for term in args.coverage:
            name = label(term)
            matches = [k for k in keys if label(k) == name]
            if not matches:
                out.writerow([name, "", 0, 0, False, False])
            for k in matches:
                out.writerow([name, k, wv.get_vecattr(k, "count"), docs[k],
                              noun(k, pos), reps.get(name) == k])
        return

    X = wv.get_normed_vectors()
    names = np.array([label(k) for k in keys])
    counts = np.array([wv.get_vecattr(k, "count") for k in keys])
    articles = np.array([docs[k] for k in keys])
    baseline = np.array([noun(k, pos) for k in keys])
    unique = np.array([reps.get(label(k)) == k for k in keys])
    reviewed = unique & (baseline | np.isin(names, list(CONCEPTS.values())))
    verbs = reviewed | (unique & np.isin(names, list(ACTIONS)))
    shared = None
    if args.shared:
        other, other_pos, _, _ = load_run(next(run for run in RUNS if run != args.run))
        pool = verbs & np.isin(names, list(action_names(other.index_to_key, other_pos)))
        shared = pool
        print(f"{args.run}: {baseline.sum()} preview, {verbs.sum()} actions, {pool.sum()} shared", file=sys.stderr)
    filtered = verbs & np.array([not k.startswith(("important_", "other_", "various_", "different_"))
                                 for k in keys])
    penalty = .04 * np.maximum(0, 1 - counts / 20) + .04 * np.maximum(0, 1 - articles / 5)
    out.writerow(["left", "right", "variant", "target", "target_rank", "rank", "guess",
                  "key", "uses", "articles", "score", "left_cos", "right_cos"])
    for pair in args.pair or [line.split() for line in PAIRS.splitlines()]:
        left, right, target = map(label, pair)
        if left == right or left not in reps or right not in reps:
            parser.error(f"Need distinct known clues: {left}, {right}")
        a, b = X[[wv.key_to_index[reps[k]] for k in (left, right)]]
        sa, sb = X @ a, X @ b
        raw = .5 * (X @ ((a + b) / np.linalg.norm(a + b))) + .5 * np.minimum(sa, sb)
        eligible = (names != left) & (names != right)
        variants = [
            ("preview", baseline, raw), ("normalized", reviewed, raw),
            ("actions", verbs, raw), ("phrases", filtered, raw),
            ("min10", filtered & (counts >= 10), raw), ("soft", filtered, raw - penalty),
        ]
        if shared is not None:
            variants.append(("shared", shared, raw))
        for variant, pool, score in variants:
            order = np.argsort(-score, kind="stable")
            order = order[(eligible & pool)[order]]
            hits = np.flatnonzero(names[order] == target)
            rank = int(hits[0]) + 1 if hits.size else ("filtered" if target in reps else "missing")
            for n, i in enumerate(order[:10], 1):
                out.writerow([left, right, variant, target, rank, n, names[i], keys[i],
                              counts[i], articles[i], round(float(score[i]), 5),
                              round(float(sa[i]), 5), round(float(sb[i]), 5)])


if __name__ == "__main__":
    main()
