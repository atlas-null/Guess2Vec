"""Replay the shipped hybrid benchmark and isolate Gen 5 changes."""
import csv
import json
import numpy as np

import scoring_benchmark as b
from config import DATA_DIR, MODEL_DIR
from spelling import canonical

OUT = DATA_DIR / "agriculture/benchmark-gen5"


def save(name, rows):
    with (OUT / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    bundle = MODEL_DIR / "agriculture/hybrid-4.1"
    meta = json.loads((bundle / "meta.json").read_text())
    aliases = meta["aliases"]
    prior = {meta["keys"][i] for i in meta["allowed"]}
    checks = {(a, c): top for a, c, top in json.loads((bundle / "checks.json").read_text())}
    old = b.evaluation.load_run("gen4.1")
    reference = b.evaluation.load_run("gen4.2")
    new = b.evaluation.load_run("gen5")
    g1, g5 = [b.groups(r[0], aliases) for r in (old, new)]
    actions = {canonical(k, aliases) for k in b.ACTIONS} | set(b.CONCEPTS.values())
    current = {k for k, vs in g5.items() if k in actions or any(b.noun(v, new[1]) for v in vs)}
    trials = list(b.pairs(aliases))
    clues = {k for _, a, c, _ in trials for k in (a, c)}
    keys = sorted(prior | current | clues)
    # Apply the shipped aliases to Gen 5 evidence, leaving its trained vectors intact.
    manifest = dict(new[2], spellings=aliases)
    dictionary = {canonical(k.replace(" ", "_"), aliases).replace("_", " "): v for k,v in new[3].items()}
    old_e = b.evidence(reference[2], reference[3], clues, keys)
    new_e = b.evidence(manifest, dictionary, clues, keys)
    rows, changes = [], []
    shared = prior & current
    for label, run, groups, pool, ev in [
        ("handoff", old, g1, prior, old_e), ("4.1-shared", old, g1, shared, old_e),
        ("5-vectors", new, g5, shared, old_e), ("5-shared", new, g5, shared, new_e),
        ("5-full", new, g5, current, new_e)]:
        idx = [i for i,k in enumerate(keys) if k in pool or k in clues]
        names = [keys[i] for i in idx]
        index = {k:i for i,k in enumerate(names)}
        mask = np.array([k in pool for k in names])
        X = b.vectors(run[0], groups, names, False)
        hub = X @ X[mask].mean(axis=0)
        for subset, left, right, target in trials:
            a,c = X[index[left]], X[index[right]]
            semantic = .5 * (X @ ((a+c)/np.linalg.norm(a+c))) + .5*np.minimum(X@a, X@c)
            context = np.sqrt(ev[0][left][idx]*ev[0][right][idx])
            scores = .65*(semantic-.10*hub)+.35*context
            valid = mask.copy()
            valid[[index[left], index[right]]] = False
            order = np.argsort(-scores, kind="stable")
            order = order[valid[order]]
            top = [names[i] for i in order[:10]]
            if label == "handoff" and top != checks[left,right]:
                raise ValueError((left,right,top))
            hits = np.flatnonzero(order == index.get(target,-1))
            rank = int(hits[0])+1 if hits.size else None
            rows.append(dict(model=label, pool=len(pool), subset=subset, method="hybrid",
                             left=left,right=right,target=target,rank=rank,
                             under20=int(sum(ev[2][idx[i]]<20 for i in order[:10])),
                             phrase_slots=sum("_" in k for k in top),
                             new_slots=sum(k not in prior for k in top), top10=" | ".join(top)))
    for i, (_, left, right, target) in enumerate(trials):
        stages = rows[i::len(trials)]
        changes.append(dict(left=left,right=right,target=target,
                            **{r["model"]:r["rank"] for r in stages},
                            previous=stages[0]["top10"], current=stages[-1]["top10"]))
    save("comparison.csv", changes)
    save("rankings.csv", rows)
    save("summary.csv", b.summarize(rows))
    save("pool_changes.csv", [dict(key=k,change="added" if k in current else "removed",
                                   vector=k in g5) for k in sorted(prior ^ current)])




def audit():
    from collections import Counter, defaultdict
    import corpus
    import phrases
    before = {}
    for run in ("gen4.1", "gen5"):
        wv, _, manifest, dictionary = b.evaluation.load_run(run)
        forms = Counter()
        neighbors = defaultdict(Counter)
        examples = defaultdict(Counter)
        for row in corpus.rows(manifest, ["words", "pos", "surfaces"]):
            for words, tags, raw in zip(row["words"], row["pos"], row["surfaces"], strict=True):
                forms.update((k,s) for k,s in zip(words,filter(bool,raw),strict=True)
                             if k != s and not k.endswith("_PROPN"))
                if run == "gen5":
                    merged = phrases.merge(words, tags, raw, dictionary)
                    for i,k in enumerate(merged):
                        if "_" in k and not k.endswith("_PROPN"):
                            neighbors[k][merged[i+1] if i+1<len(merged) else "<end>"] += 1
                            examples[k][" ".join(filter(bool,raw))] += 1
        if run == "gen4.1":
            before = forms
    save("surface_review.csv", [dict(key=k,surface=s,gen41=before[k,s],gen5=v)
                                for (k,s),v in forms.most_common() if k in wv and v>=5])
    rows = []
    for k in sorted(neighbors):
        following, freq = neighbors[k].most_common(1)[0]
        rows.append(dict(key=k, occurrences=neighbors[k].total(), distinct_sentences=len(examples[k]),
                         most_common_next=following, next_count=freq,
                         repeated_sentence_max=max(examples[k].values())))
    save("phrase_review.csv", rows)


if __name__ == "__main__":
    main()
    audit()
