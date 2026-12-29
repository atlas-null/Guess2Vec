"""Build the General 0 pilot from ordered, sense-specific title allowlists."""
import csv
import hashlib
import json
import sqlite3
import statistics
from contextlib import closing
from importlib import import_module

from config import DATA_DIR, METADATA_DIR, TRAINING_DIR, WIKIPEDIA_REVISION
from offline_index import INDEX, normalize, read_articles

cleaner = import_module("02_clean")
SEEDS = TRAINING_DIR / "selection/general_seeds.json"
OUTPUT = DATA_DIR / "general/generations/general-gen000"
QUOTA = 50


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def resolve(db, seeds):
    """Allow only explicitly curated spellings, including parenthetical senses."""
    candidates = []
    for subject, rows in seeds["subjects"].items():
        for rank, (concept, *titles) in enumerate(rows, 1):
            for i, title in enumerate(titles):
                page = db.execute(
                    "SELECT id, shard, rg, pos FROM pages WHERE term=? AND title=? ORDER BY id",
                    (normalize(title), title),
                ).fetchone()
                candidates.append(dict(subject=subject, rank=rank, concept=concept,
                                       title=title, method="alternate" if i else "exact",
                                       id=page[0] if page else None,
                                       location=page[1:] if page else None,
                                       tags=seeds["tags"].get(title, [])))
    return candidates


def inspect_articles(candidates):
    locations = {c["location"]: (c["id"], c["title"]) for c in candidates if c["location"]}
    records = {}
    for expected, article in zip(sorted(locations), read_articles(locations), strict=True):
        key = int(article["id"])
        if (key, article["title"]) != locations[expected]:
            raise ValueError(f"Snapshot/index mismatch at {expected}")
        text = cleaner.clean(article["text"])
        words = text.split()
        records[key] = dict(words=len(words), opening=text[:240].replace("\n", " "),
                            fingerprint=digest(" ".join(words).casefold()),
                            exclusion=cleaner.exclusion_reason(article["title"], text))
    return records


def select(seeds, candidates, records, quota=QUOTA):
    groups = {subject: [] for subject in seeds["subjects"]}
    ids, prose, filled = set(), set(), set()
    reviews = []
    for candidate in candidates:
        row = {**candidate, **records.get(candidate["id"], {})}
        group = groups[row["subject"]]
        slot = row["subject"], row["rank"]
        if row["id"] is None:
            reason = "missing"
        elif row["exclusion"]:
            reason = row["exclusion"]
        elif row["title"] in seeds["exclude"]:
            reason = seeds["exclude"][row["title"]]
        elif slot in filled:
            reason = "alternate_unused"
        elif row["id"] in ids:
            reason = "duplicate_id"
        elif row["fingerprint"] in prose:
            reason = "duplicate_prose"
        elif len(group) >= quota:
            reason = "reserve"
        else:
            reason = "backfill" if row["rank"] > quota else "primary"
            ids.add(row["id"])
            prose.add(row["fingerprint"])
            filled.add(slot)
            group.append(row)
        row["reason"] = reason
        reviews.append(row)
    return groups, reviews


def stats(rows):
    lengths = [r["words"] for r in rows]
    return dict(count=len(rows), retained_words=sum(lengths),
                median_words=statistics.median(lengths) if lengths else None,
                longest=[(r["title"], r["words"]) for r in
                         sorted(rows, key=lambda r: -r["words"])[:5]])


def main():
    snapshot = json.loads((METADATA_DIR / "snapshot.json").read_text())
    if not snapshot["verified"] or snapshot["revision"] != WIKIPEDIA_REVISION:
        raise ValueError("Expected verified pinned Wikipedia snapshot")
    source = SEEDS.read_text()
    seeds = json.loads(source)
    with closing(sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)) as db:
        candidates = resolve(db, seeds)
    groups, reviews = select(seeds, candidates, inspect_articles(candidates))
    members = [r for group in groups.values() for r in group]
    ids = "".join(f"{r['id']}\n" for r in members)
    provenance = dict(revision=snapshot["revision"], config=snapshot["config"],
                      seed_sha256=digest(source), ids_sha256=digest(ids))
    summary = dict(**provenance, **stats(members), quota=QUOTA,
                   units="Whitespace tokens after cleaning, no cap or sampling",
                   subjects={s: stats(rows) for s, rows in groups.items()})
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "ids.txt").write_text(ids)
    for name, data in [("summary", summary), ("members", dict(**provenance, members=members))]:
        (OUTPUT / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    with (OUTPUT / "review.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["revision", *dict.fromkeys(k for r in reviews for k in r)])
        writer.writeheader()
        writer.writerows(dict(r, revision=snapshot["revision"]) for r in reviews)
    print(len(members), digest(ids))
    if len(groups) != 20 or any(len(group) != QUOTA for group in groups.values()):
        raise SystemExit("Incomplete pilot. See summary.json for shortfalls.")


if __name__ == "__main__":
    main()
