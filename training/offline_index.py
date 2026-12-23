"""Build a title and row-group lookup without copying Wikipedia prose."""
import json
import random
import re
import sqlite3
from collections import Counter
from itertools import groupby

import pyarrow.parquet as pq

from config import ORIGINAL_DIR, METADATA_DIR, SEED, WIKIPEDIA_REVISION
from corpus import save_json

INDEX = METADATA_DIR / "titles.sqlite"
BASELINE = METADATA_DIR / "background.json"


def normalize(title):
    return " ".join(re.findall(r"[^\W\d_]+", re.sub(r" \([^()]+\)$", "", title.lower())))


def build():
    info = json.loads((METADATA_DIR / "snapshot.json").read_text())
    if not info["verified"] or info["revision"] != WIKIPEDIA_REVISION:
        raise ValueError("Verify snapshot with 01_download.py")
    temp = INDEX.with_suffix(".partial")
    db = sqlite3.connect(temp)
    db.executescript("""
        DROP TABLE IF EXISTS pages;
        CREATE TABLE pages(id INTEGER PRIMARY KEY, title TEXT, term TEXT, shard INT, rg INT, pos INT);
        PRAGMA cache_size=-150000;
        PRAGMA temp_store=MEMORY;
    """)
    rng = random.Random(SEED)
    counts = Counter()
    documents = 0
    for shard, entry in enumerate(info["files"]):
        with pq.ParquetFile(ORIGINAL_DIR / entry["name"]) as source:
            sample = set(rng.sample(range(source.num_row_groups), 5))
            for rg in range(source.num_row_groups):
                table = source.read_row_group(rg, columns=["id", "title"])
                db.executemany("INSERT INTO pages VALUES(?,?,?,?,?,?)",
                    ((key, title, normalize(title), shard, rg, i)
                     for i, (key, title) in enumerate(zip(*[c.to_pylist() for c in table.columns]))))
                if rg in sample:
                    texts = source.read_row_group(rg, columns=["text"])["text"]
                    for i in rng.sample(range(len(texts)), 25):
                        counts.update(set(re.findall(r"[^\W\d_]+", texts[i].as_py().lower())))
                        documents += 1
    if db.execute("SELECT count(*) FROM pages").fetchone()[0] != info["articles"]:
        raise ValueError("Incomplete index")
    db.execute("CREATE INDEX terms ON pages(term)")
    db.commit()
    db.close()
    save_json(BASELINE, dict(documents=documents, df=counts, revision=WIKIPEDIA_REVISION))
    temp.replace(INDEX)


def read_articles(locations):
    files = json.loads((METADATA_DIR / "snapshot.json").read_text())["files"]
    for shard, group in groupby(sorted(locations), lambda x: x[0]):
        with pq.ParquetFile(ORIGINAL_DIR / files[shard]["name"]) as source:
            for rg, items in groupby(group, lambda x: x[1]):
                batch = source.read_row_group(rg, columns=["id", "title", "text"])
                yield from batch.take([item[2] for item in items]).to_pylist()


if __name__ == "__main__":
    build()
