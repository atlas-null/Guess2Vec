import sqlite3
import unittest

from select_general import resolve, select


class GeneralSelection(unittest.TestCase):
    def test_exact_sense_and_alternate(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE pages(id, title, term, shard, rg, pos)")
            db.execute("INSERT INTO pages VALUES(1,'Bat (sports)','bat',0,0,0)")
            seeds = dict(subjects={"sports": [["bat", "Bat", "Bat (sports)"]]}, tags={})
            rows = resolve(db, seeds)
            self.assertEqual([r["id"] for r in rows], [None, 1])
            self.assertEqual(rows[1]["method"], "alternate")

    def test_backfill_and_global_deduplication(self):
        seeds = dict(subjects={"a": [], "b": []}, exclude={})
        candidates = [dict(id=i, rank=n, subject=s, title=str(i))
                      for s, n, i in [("a", 1, 1), ("b", 1, 1), ("b", 2, 2),
                                      ("b", 3, 3), ("b", 4, 4), ("b", 5, 5)]]
        records = {i: dict(exclusion="short" if i == 3 else None,
                           fingerprint=max(i, 2)) for i in range(1, 6)}
        groups, reviews = select(seeds, candidates, records, quota=1)
        self.assertEqual(groups["b"][0]["id"], 4)
        self.assertEqual([r["reason"] for r in reviews],
                         ["primary", "duplicate_id", "duplicate_prose", "short",
                          "backfill", "reserve"])
