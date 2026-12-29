"""Package independent blind and keyed review materials after running both sweeps."""
import csv
import json
import zipfile
from pathlib import Path
from constellation_review import OUT, main as review

DATA = Path(__file__).resolve().parent / "data/agriculture/constellation/experiments"


def main():
    review()
    rows, cases = [], []
    for prefix in ("","extended_"):
        rows.extend(json.loads((DATA / (prefix+"summary.json")).read_text()))
        with (DATA / (prefix+"cases.csv")).open() as f:
            cases.extend(csv.DictReader(f))
    assert len(rows)==240 and len(cases)==33600
    for r in rows:
        r["total"]=sum(r[k] for k in ("association","similarity","direction"))
        r["moved"]=r["halfMovedOver035"]+r["fullMovedOver035"]
        selected=[x for x in cases if x["model"]==r["model"] and x["unit"]==r["unit"]
                  and float(x["context"])==r["context"]]
        assert len(selected)==140 and sum(x["pass"]=="true" for x in selected)==r["total"]
        for a,b in [("water","fish"),("field","tractor"),("fish","water")]:
            r[a+"_"+b]=next(x["rank_or_margin"] for x in selected if x["anchor_or_word"]==a
                             and x["partner_or_positive"]==b and x["group"]=="association")
        r["fish_margin"]=round(float(next(x["rank_or_margin"] for x in selected if
            x["anchor_or_word"]=="fish" and x["group"]=="direction" and x["partner_or_positive"]=="water")),4)
    with (OUT/"results.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with zipfile.ZipFile(DATA/"reviewer.zip","w",zipfile.ZIP_DEFLATED) as z:
        for path in [OUT/"blind.csv",OUT/"README.md",DATA/"blind_placements.csv"]:
            z.write(path,path.name)
    with zipfile.ZipFile(DATA/"organizer.zip","w",zipfile.ZIP_DEFLATED) as z:
        for path in [OUT/"key.csv",OUT/"expected.md",OUT/"results.csv",DATA/"shipped_positions.csv",
                     DATA/"cases.csv",DATA/"extended_cases.csv",DATA/"reviewer.zip"]:
            z.write(path,path.name)


if __name__=="__main__":
    main()
