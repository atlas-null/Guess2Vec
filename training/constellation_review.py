"""Create blind human review sheets and a separate expected-answer key."""
import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "benchmarks/constellation"


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    randomizer = random.Random(510)
    sides = ["A","B"] * 15
    randomizer.shuffle(sides)
    rows, answers = [], []
    for line in (ROOT / "constellation_cases.txt").read_text().splitlines():
        if line.startswith("["):
            group = line[1:-1]
        elif line and not line.startswith("#"):
            a,b,c = line.split()
            code = f"Q{len(rows)+1:03}"
            if group == "direction":
                side = sides.pop()
                answer = side+" - "+b
                if side == "B":
                    b,c = c,b
                row = [code,group,a,b,c]
            else:
                row = [code,group,a,b,""]
                answer = "top "+c
            rows.append(row)
            answers.append(row+[answer])
    assert len(rows)==140 and not sides
    header = ["id","task","word","partner_or_A","B"]
    for name,fields,data in [
        ("blind",header+["response","confidence_1_to_3","notes"],[r+["","",""] for r in rows]),
        ("key",header+["provisional_expectation"],answers)]:
        with (OUT / (name+".csv")).open("w",newline="") as f:
            writer=csv.writer(f)
            writer.writerow(fields)
            writer.writerows(data)
    with (OUT / "expected.md").open("w") as f:
        print("# Constellation review key\n\nKeep this page separate from blind reviews. These are hypotheses, not player responses. A rank cutoff applies to the second word in the first word’s neighbor list, excluding the first word itself.\n",file=f)
        for group,title in [("association","Everyday links"),("similarity","Similar kinds of things"),("direction","Compass choices")]:
            print("## "+title+"\n",file=f)
            print("| ID | Word | A | B | Expected |" if group=="direction" else "| ID | Anchor | Partner | Expected |",file=f)
            print("|---|---|---|---|---|" if group=="direction" else "|---|---|---|---|",file=f)
            for code,t,a,b,c,answer in answers:
                if group==t:
                    print("| "+" | ".join([code,a,b]+([c] if c else [])+[answer])+" |",file=f)
            print(file=f)


if __name__=="__main__":
    main()
