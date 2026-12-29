"""Compare Gen 5 and Gen 5.1 on the same puzzle targets without changing the handoff."""
import csv
import json
import numpy as np

import scoring_benchmark as b
from config import DATA_DIR, MODEL_DIR
from spelling import canonical

OUT = DATA_DIR / "agriculture/benchmark-gen5.1"


def save(name, rows, folder=OUT):
    with (folder / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(sweep=False):
    folder = OUT / "context-sweep" if sweep else OUT
    folder.mkdir(exist_ok=True, parents=True)
    aliases = json.loads((MODEL_DIR / "agriculture/hybrid-4.1/meta.json").read_text())["aliases"]
    trials = list(b.pairs(aliases))
    clues = {k for _, a, c, _ in trials for k in (a, c)}
    actions = {canonical(k, aliases) for k in b.ACTIONS} | set(b.CONCEPTS.values())
    runs = {}
    for name in (("gen5.1",) if sweep else ("gen5", "gen5.1")):
        wv, pos, manifest, dictionary = b.evaluation.load_run(name)
        groups = b.groups(wv, aliases)
        pool = {k for k, variants in groups.items() if k in actions or any(b.noun(v, pos) for v in variants)}
        normalized = {canonical(k.replace(" ", "_"), aliases).replace("_", " "): v for k,v in dictionary.items()}
        runs[name] = (wv, groups, pool, dict(manifest, spellings=aliases), normalized)
    shared = set.intersection(*(r[2] for r in runs.values()))
    rows = []
    comparisons = [dict(left=a, right=c, target=t) for _,a,c,t in trials]
    for name, (wv, groups, pool, manifest, dictionary) in runs.items():
        keys = sorted(pool | clues)
        index = {k:i for i,k in enumerate(keys)}
        X = b.vectors(wv, groups, keys, False)
        context, _, counts, _ = b.evidence(manifest, dictionary, clues, keys)
        for mode, choices in [("shared",shared), ("full",pool)]:
            if sweep and mode != "full":
                continue
            mask = np.array([k in choices for k in keys])
            hub = X @ X[mask].mean(axis=0)
            for comparison,(subset,left,right,target) in zip(comparisons,trials,strict=True):
                a,c = X[index[left]], X[index[right]]
                semantic = .5*(X @ ((a+c)/np.linalg.norm(a+c))) + .5*np.minimum(X@a,X@c)
                direct = np.sqrt(context[left]*context[right])
                valid = mask.copy()
                valid[[index[left],index[right]]] = False
                weights = [i/20 for i in range(21)] if sweep else [.35, .25, .45]
                for weight in weights + (["raw"] if sweep else []):
                    scores = semantic if weight == "raw" else (1-weight)*(semantic-.10*hub) + weight*direct
                    # Abstain on zero context rather than rank thousands of ties alphabetically.
                    if weight == 1:
                        valid_context = valid & (direct > 0)
                    else:
                        valid_context = valid
                    order = np.argsort(-scores,kind="stable")
                    order = order[valid_context[order]]
                    ranks = {keys[i]:j for j,i in enumerate(order,1)}
                    top = " | ".join(keys[i] for i in order[:10])
                    ties = 0
                    if target in ranks:
                        ties = int(np.count_nonzero(scores[order] == scores[index[target]]))
                        if ties > 1:
                            ranks[target] = 1 + int(np.count_nonzero(scores[order] > scores[index[target]]))
                    if weight == .35:
                        comparison[name+"_"+mode] = ranks.get(target)
                        if mode == "full":
                            comparison[name+"_top10"] = top
                    rows.append(dict(model=name, pool=mode, subset=subset, method=weight,
                                     left=left,right=right,target=target,rank=ranks.get(target),
                                     ties=ties,pool_size=len(choices),eligible=target in choices,positive_context=int(sum(valid & (direct>0))),under20=int(sum(counts[order[:10]]<20)),
                                     british_government=ranks.get("british_government"),top10=top))
    if not sweep:
        save("comparison.csv", comparisons)
    save("rankings.csv", rows, folder)
    summary = b.summarize(rows)
    for item in summary:
        item["ranked"] = item["eligible"]
        matches = [r for r in rows if r["model"]==item["model"] and r["pool"]==item["pool"]
                   and r["method"]==item["method"] and item["subset"] in ("all",r["subset"])]
        item["eligible"] = sum(r["eligible"] for r in matches)
        positions = [(i, 1/r["ties"]) for r in matches if r["rank"]
                     for i in range(r["rank"], r["rank"] + r["ties"])]
        item["mrr"] = round(sum(p/i for i,p in positions)/len(matches),5)
        for field, k in (("first",1), ("top5",5), ("top10",10)):
            item[field] = sum(p for i,p in positions if i<=k)
    save("summary.csv", summary, folder)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--sweep", action="store_true")
    main(parser.parse_args().sweep)
