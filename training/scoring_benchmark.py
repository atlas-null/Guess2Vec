"""Paired scoring experiments on frozen Gen 4 runs. No training or discovery."""
import csv
import importlib
import itertools
from collections import Counter, defaultdict

import numpy as np

from config import DATA_DIR, TRAINING_DIR
import corpus
import phrases
from spelling import canonical
from gameplay import ACTIONS, CONCEPTS, noun

evaluation = importlib.import_module("05_evaluate")
OUTPUT = DATA_DIR / "agriculture/scoring-4.2"
FACTORS = ("context", "support", "hub")


def experiments():
    for flags in itertools.product((False, True), repeat=3):
        yield "+".join(f for f, on in zip(FACTORS, flags) if on) or "base", flags


def score(base, context, support, hub, flags):
    use_context, use_support, correct_hub = flags
    result = .6 * (base - hub if correct_hub else base)
    if use_context:
        result += .3 * context
    if use_support:
        result += .1 * support
    return result / (.6 + .3 * use_context + .1 * use_support)


def association(joint, expected):
    # Shrink sparse evidence toward zero. Only reward above-chance overlap.
    lift = np.maximum(0, np.log2((joint + 1) / (expected + 1)))
    return joint / (joint + 4) * lift / (lift + 2)


def groups(wv, aliases):
    result = defaultdict(list)
    for key in wv.index_to_key:
        if not key.endswith("_PROPN"):
            result[canonical(key, aliases)].append(key)
    return result


def vectors(wv, grouped, keys, average):
    rows = []
    for key in keys:
        members = grouped[key]
        if average and len(members) > 1:
            v = np.average([wv.get_vector(k, norm=True) for k in members], axis=0,
                           weights=[int(wv.get_vecattr(k, "count")) for k in members])
            rows.append(v / np.linalg.norm(v))
        else:
            rows.append(wv.get_vector(key if key in members else members[0], norm=True))
    return np.asarray(rows, dtype=np.float32)


def evidence(manifest, dictionary, clues, keys):
    # Share exactly the same evidence across all runs. Preserve unigram mentions
    # inside phrases for sentence associations, use merged counts for support.
    freq, docs, sentences = Counter(), Counter(), Counter()
    joint = {k: Counter() for k in clues}
    n = 0
    for row in corpus.rows(manifest, ["words", "pos", "surfaces"]):
        seen = set()
        for words, tags, raw in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            merged = phrases.merge(words, tags, raw, dictionary)
            freq.update(merged)
            seen.update(merged)
            present = set(words).union(merged)
            sentences.update(present)
            for clue in clues.intersection(present):
                joint[clue].update(present)
            n += 1
        docs.update(seen)
    def array(counter):
        return np.array([counter[k] for k in keys], dtype=float)
    counts = array(freq)
    support = .5 * (np.minimum(1, counts / 20) + np.minimum(1, array(docs) / 5))
    context = {c: association(array(joint[c]), array(sentences) * sentences[c] / n) for c in clues}
    return context, support, counts, joint


def pairs(aliases):
    extra = (TRAINING_DIR / "benchmark_pairs.txt").read_text().splitlines()
    for group, lines in [("original", evaluation.PAIRS.splitlines()), ("additional", extra)]:
        for line in lines:
            if line and not line.startswith("#"):
                left, right, target = [canonical(k, aliases) for k in line.split()]
                yield group, left, right, target


def write(name, rows):
    with (OUTPUT / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def summarize(rows):
    buckets = defaultdict(list)
    for r in rows:
        for subset in ("all", r["subset"]):
            buckets[r["model"], r["pool"], subset, r["method"]].append(r)
    summary = []
    for (model, pool, subset, method), items in buckets.items():
        ranks = [r["rank"] for r in items if r["rank"]]
        summary.append(dict(model=model, pool=pool, subset=subset, method=method,
                            pairs=len(items), eligible=len(ranks), first=ranks.count(1),
                            top5=sum(i <= 5 for i in ranks), top10=sum(i <= 10 for i in ranks),
                            mrr=round(sum(1/i for i in ranks)/len(items), 5),
                            low_count_slots=sum(r["under20"] for r in items)))
    return summary


def contrasts(rows):
    """Compare one change at a time, matching every other setting and pair."""
    groups = defaultdict(dict)
    for r in rows:
        groups[r["model"], r["pool"], r["method"]][r["left"], r["right"]] = r["rank"]
    names = {flags: name for name, flags in experiments()}
    results = []
    for (model, pool, method), before in groups.items():
        changes = []
        flags = dict(experiments())[method]
        for i, factor in enumerate(FACTORS):
            if not flags[i]:
                changes.append((factor, model, names[flags[:i] + (True,) + flags[i+1:]]))
        if model == "4.1":
            changes.extend([("pool_spellings", "4.1-pooled", method),
                            ("training_bundle", "4.2", method)])
        for change, other, variant in changes:
            after = groups[other, pool, variant]
            ranks = [(a, after[k]) for k, a in before.items() if a and after[k]]
            results.append(dict(pool=pool, change=change, before=model, after=other,
                                method_before=method, method_after=variant, eligible=len(ranks),
                                improved=sum(b < a for a, b in ranks),
                                worsened=sum(b > a for a, b in ranks),
                                tied=sum(b == a for a, b in ranks),
                                entered_top10=sum(b <= 10 < a for a, b in ranks),
                                left_top10=sum(a <= 10 < b for a, b in ranks),
                                delta_mrr=round(sum(1/b - 1/a for a, b in ranks)/len(before), 5)))
    return results


def setup():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    old, new = [evaluation.load_run(k) for k in ("gen4.1", "gen4.2")]
    if old[2]["ids"] != new[2]["ids"]:
        raise ValueError("Different articles")
    aliases = new[2]["spellings"]
    trials = list(pairs(aliases))
    clues = {k for _, a, b, _ in trials for k in (a, b)}
    g1, g2 = [groups(run[0], aliases) for run in (old, new)]
    keys = sorted(g1.keys() & g2.keys())
    index = {k: i for i, k in enumerate(keys)}
    if clues.difference(keys):
        raise ValueError(clues.difference(keys))
    actions = {canonical(k, aliases) for k in ACTIONS} | set(CONCEPTS.values())
    def allowed(k, group, pos):
        return k in actions or any(noun(v, pos) for v in group[k])
    pools = {"actions": np.array([allowed(k, g1, old[1]) and allowed(k, g2, new[1]) for k in keys]),
             "all": np.ones(len(keys), dtype=bool)}
    models = [("4.1", old[0], g1, False), ("4.1-pooled", old[0], g1, True),
              ("4.2", new[0], g2, False)]
    return old, new, trials, clues, keys, index, pools, models


def main(sweep=False):
    global OUTPUT
    if sweep:
        OUTPUT = OUTPUT.parent / "hub-sweep"
    old, new, trials, clues, keys, index, pools, models = setup()
    aliases = new[2]["spellings"]
    context, confidence, counts, joint = evidence(new[2], new[3], clues, keys)
    write("spellings.csv", [dict(source=k, canonical=v, original_count=old[1][k]["total"],
                                   combined_count=new[1][v]["total"]) for k, v in sorted(aliases.items())])
    rows = []
    for model, wv, group, average in models:
        X = vectors(wv, group, keys, average)
        if not np.isfinite(X).all():
            raise ValueError("Invalid vectors")
        for pool, mask in pools.items():
            hub = X @ X[mask].mean(axis=0)
            for subset, left, right, target in trials:
                a, b = X[index[left]], X[index[right]]
                base = .5 * (X @ ((a+b)/np.linalg.norm(a+b))) + .5 * np.minimum(X @ a, X @ b)
                direct = np.sqrt(context[left] * context[right])
                eligible = mask.copy()
                eligible[[index[left], index[right]]] = False
                candidates = np.flatnonzero(eligible)
                if sweep:
                    methods = [(f"hub-{h:.2f}", .65 * (base - h * hub) + .35 * direct)
                               for h in np.linspace(0, 1, 11)]
                else:
                    methods = [(name, score(base, direct, confidence, hub, flags))
                               for name, flags in experiments()]
                for method, scores in methods:
                    order = candidates[np.argsort(-scores[candidates], kind="stable")]
                    hits = np.flatnonzero(order == index.get(target, -1))
                    top = order[:10]
                    rows.append(dict(model=model, pool=pool, subset=subset, method=method,
                                     left=left, right=right, target=target, candidates=len(order),
                                     rank=int(hits[0])+1 if hits.size else None,
                                     status="ranked" if hits.size else ("filtered" if target in index else "absent"),
                                     target_left_sentences=joint[left][target],
                                     target_right_sentences=joint[right][target],
                                     under20=int(sum(counts[top] < 20)),
                                     top10=" | ".join(keys[i] for i in top)))
    write("rankings.csv", rows)
    write("summary.csv", summarize(rows))
    if not sweep:
        write("contrasts.csv", contrasts(rows))
    print(len(rows), "rankings", {p: int(m.sum()) for p, m in pools.items()})


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--sweep", action="store_true")
    main(parser.parse_args().sweep)
