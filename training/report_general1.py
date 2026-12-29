"""Compare identical keys, then report new-vocabulary coverage separately."""
import csv
from collections import Counter
from statistics import median

from benchmark_general1 import RUNS, EXTRA, RESULTS, prompts, read_csv
from compare_coco import delta, load
from general_scores import BLENDS
from config import MODEL_DIR
import corpus


def write(name,rows):
    with (EXTRA/name).open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def summarize(rows):
    graded=[r for r in rows if r["passed"]]
    ranks=[int(r["rank"]) for r in graded if r["rank"]]
    return dict(passed=sum(int(r["passed"]) for r in graded),available=len(graded),
                missing=sum(bool(r["missing"]) for r in rows if r["expected"]!="review"),
                median=median(ranks) if ranks else None)


def difference(before, after):
    if [r["id"] for r in before]!=[r["id"] for r in after]:
        raise ValueError("Different prompts")
    counts = Counter()
    for a,b in zip(before,after,strict=True):
        if a["missing"]!=b["missing"]:
            raise ValueError("Different coverage")
        if a["passed"] and b["passed"]:
            counts["gains"]+=b["passed"]>a["passed"]
            counts["losses"]+=b["passed"]<a["passed"]
        if a["rank"] and b["rank"]:
            counts["better"]+=int(b["rank"])<int(a["rank"])
            counts["worse"]+=int(b["rank"])>int(a["rank"])
    return {k:counts[k] for k in ["gains","losses","better","worse"]}


def subsets(rows):
    for prefix in ["G","X",""]:
        group = [r for r in rows if r["id"].startswith(prefix)]
        label = {"G":"original","X":"extension","":"combined"}[prefix]
        yield label,group
        for split in ["dev","eval"]:
            yield label+"_"+split,[r for r in group if r["split"]==split]
    for task in ["association","similarity","direction"]:
        yield task,[r for r in rows if r["task"]==task]
    yield "phrases",[r for r in rows if r["theme"].startswith("phrase_")]


def main():
    questions,boards,probes=prompts()
    expected=corpus.digest([questions,boards,probes])
    modes={r["id"]:r["mode"] for r in boards}
    summary,all_rows,coverage,moves,probe_rows=[],[],[],[],[]
    for run in RUNS:
        folder = RESULTS/run
        if load(folder/"inputs.json")["digest"]!=expected:
            raise ValueError("Question file changed")
        for k in ("keys","anchors"):
            if load(folder/(k+".json"))!=load(RESULTS/RUNS[0]/(k+".json")):
                raise ValueError(k)
        for blend in BLENDS:
            rows=read_csv(folder/(blend+"_results.csv"))
            old=read_csv(RESULTS/RUNS[0]/(blend+"_results.csv"))
            all_rows.extend(dict(model=run,blend=blend,**r) for r in rows)
            for (label,group),(_,reference) in zip(subsets(rows),subsets(old),strict=True):
                summary.append(dict(model=run,blend=blend,group=label,**summarize(group),
                                    **difference(reference,group)))
            if blend=="baseline":
                newpos,refpos=[load(p/"baseline_positions.json") for p in (folder,RESULTS/RUNS[0])]
                for mode in ("half","full"):
                    for section,prefix in [("original","B"),("extension","Y")]:
                        selected=[{k:v for k,v in pos.items() if modes[k]==mode and k.startswith(prefix)}
                                  for pos in (refpos,newpos)]
                        moves.append(dict(model=run,section=section,mode=mode,**delta(*selected)))
        full=folder if run==RUNS[0] else folder/"full"
        raw=read_csv(full/"baseline_results.csv")
        meta=load(full/"benchmark.json")
        run_info=load(MODEL_DIR/"general"/run/"run.json")
        base=dict(model=run,tokens=run_info["tokens_per_epoch"],keys=run_info["vocabulary"],
                  boards=meta["complete_boards"],seconds=round(run_info["seconds"]["training"],1))
        for prefix in ["G","X","Na","Nb","Nc"]:
            group=[r for r in raw if r["id"].startswith(prefix)]
            if group:
                coverage.append(dict(**base,group=prefix,**summarize(group)))
                if prefix.startswith("N"):
                    probe_rows.extend(dict(model=run,**r) for r in group)
    write("comparison.csv",summary)
    write("questions.csv",all_rows)
    write("coverage.csv",coverage)
    write("movement.csv",moves)
    write("probe_results.csv",probe_rows)


if __name__=="__main__":
    main()
