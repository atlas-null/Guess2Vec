from unittest import TestCase

from benchmark_general2 import EXTRA, prompts, read_csv
from report_general2 import subsets


class GeneralTwoTests(TestCase):
    def test_prompt_sets(self):
        questions,boards,probes = prompts()
        self.assertEqual((len(questions),len(boards),len(probes)),(528,190,180))
        all_rows = questions+boards+probes
        self.assertEqual(len(set(r["id"] for r in all_rows)),len(all_rows))
        self.assertEqual(len(dict(subsets(questions))["second_extension"]),216)
        for name,items in [("blind",questions[312:]),("blind_placements",boards[130:]),
                           ("blind_new",probes[90:])]:
            original = {r["id"]:r for r in items}
            blind = read_csv(EXTRA/(name+".csv"))
            self.assertEqual(set(original),{r["id"] for r in blind})
            for r in blind:
                self.assertNotIn("expected",r)
                for k,v in r.items():
                    if v:
                        self.assertEqual(v,original[r["id"]][k])

    def test_new_graded_cases(self):
        questions,_,probes = prompts()
        seen = set()
        for row in questions[:312]+probes[:90]+questions[312:]:
            terms = frozenset(x for x in (row["word"],row["A"],row["B"]) if x)
            if row["id"].startswith("Z"):
                self.assertNotIn(terms,seen)
                self.assertEqual(len(terms),3 if row["task"]=="direction" else 2)
            seen.add(terms)
