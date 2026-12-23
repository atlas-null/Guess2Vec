import re
import sqlite3
import unittest

from title_expansion import discover


class TitleTests(unittest.TestCase):
    def test_whole_words_context_and_exclusions(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE pages(id INTEGER PRIMARY KEY, title TEXT, term TEXT)")
            titles = ["Domestic turkey", "Turkey", "Wild turkey", "Turkeysong farm",
                      "Domestic turkey farm", "Domestic turkey (film)", "Turkey farm",
                      "Domestic turkey farm machinery", "Farm turkey"]
            db.executemany("INSERT INTO pages VALUES (?,?,?)",
                           [(i, t, t.lower()) for i, t in enumerate(titles)])
            candidates = discover(db, {"turkey": dict(priority=.6, spelling="turkeys")},
                                  {"turkey": {"domesticated": 2}}, {"6": {}}, {"8": {}},
                                  re.compile("farm"), limit=10)
            self.assertEqual(set(candidates), {"0", "4"})
            self.assertEqual(candidates["0"]["discovery"], "expanded")

    def test_per_concept_limit(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE pages(id INTEGER PRIMARY KEY, title TEXT, term TEXT)")
            db.executemany("INSERT INTO pages VALUES (?,?,?)",
                           [(1, "Spring wheat", "spring wheat"), (2, "Winter wheat", "winter wheat")])
            result = discover(db, {"wheat": dict(priority=.5, spelling="wheat")},
                              {"wheat": {"winter": 25, "spring": 1}}, {}, {},
                              re.compile("farm"), limit=10, per_term=1)
            self.assertEqual(list(result), ["2"])
