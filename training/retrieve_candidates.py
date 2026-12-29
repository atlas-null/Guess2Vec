"""Extend the frozen Gen 4 title search with previously unseen category pages."""
import csv
import json
import sqlite3

import agriculture_categories
import corpus
import expand
from config import DATA_DIR
from offline_index import INDEX

SOURCE = expand.ROOT / "pos-gen004"
OUT = DATA_DIR / "agriculture/retrieval/gen004-categories"


def additions(db, pages, excluded):
    result = {}
    for key in sorted(pages.keys() - excluded):
        row = db.execute("SELECT title FROM pages WHERE id=?", (key,)).fetchone()
        if row and not row[0].endswith("(disambiguation)"):
            result[key] = dict(title=row[0], discovery="category", priority=0.)
    return result


def main():
    db = sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)
    read = lambda name: json.loads((SOURCE / name).read_text())
    members, review = read("members.json"), read("review.json")
    anchors = expand.seeds(db)
    assert all(members.get(k) == v for k, v in anchors.items())
    pages = agriculture_categories.load()["pages"]
    candidates = additions(db, pages, members.keys() | review.keys())
    print("New category pages", len(candidates), flush=True)
    # Reuse the original independent title/sense checks, including vetoes.
    for key, row in review.items():
        if row["status"] == "proposed" or row["reason"] == "below batch cutoff":
            candidates[key] = {k: v for k, v in row.items() if k not in
                               {"status", "reason", "score", "selected_without_bonus", "novelty"}}
    chosen = expand.rank(db, candidates, anchors, members, 500, categories=pages)
    assert not members.keys() & chosen.keys()
    review.update(candidates)
    OUT.mkdir(parents=True, exist_ok=True)
    corpus.save_json(OUT / "proposed.json", chosen)
    corpus.save_json(OUT / "review.json", review)
    counts = {}
    for method in ("exact", "expanded", "category"):
        rows = [r for r in review.values() if r["discovery"] == method]
        counts[method] = dict(checked=len(rows), proposed=sum(r["status"] == "proposed" for r in rows),
                              eligible=sum(r["status"] == "proposed" or r["reason"] == "below batch cutoff" for r in rows))
    corpus.save_json(OUT / "counts.json", counts)
    print(counts, flush=True)
    sheets(review)


def sheets(review):
    fields = "id title discovery topic closest_seed score anchor_score lead_score paragraph_coverage novelty categories term status reason"
    ranked = sorted(review, key=lambda k: (-review[k].get("score", 0), k))
    reserves = sorted((k for k in ranked if review[k]["reason"] == "below batch cutoff"),
                      key=lambda k: -review[k]["anchor_score"])
    for name, keys in [("ranking", ranked), ("selected", [k for k in ranked if review[k]["status"] == "proposed"]),
                       ("reserves", reserves)]:
        with (OUT / f"{name}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fields.split(), extrasaction="ignore")
            writer.writeheader()
            for k in keys:
                writer.writerow(dict(id=k, **review[k]))


if __name__ == "__main__":
    main()
