"""Summarize locked General 2 comparisons with paired General 1 controls."""
import csv
from benchmark_general2 import EXTRA, RESULTS, RUNS, MODEL_DIR, prompts, load, read_csv, gs, corpus
from report_general1 import summarize, difference
from compare_coco import delta


def write(name, rows):
    with (EXTRA/(name+".csv")).open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def subsets(rows):
    for prefix, label in [("G","original"),("X","first_extension"),("Z","second_extension"),
                          (("G","X"),"prior"),(("G","X","Z"),"combined")]:
        group = [r for r in rows if r["id"].startswith(prefix)]
        yield label, group
        if label in ("combined","second_extension"):
            for split in ("dev","eval"):
                yield label+"_"+split,[r for r in group if r["split"]==split]
    for task in ("association","similarity","direction"):
        yield task,[r for r in rows if r["task"]==task]
    yield "phrases",[r for r in rows if r["theme"].startswith("phrase_")]


def main():
    questions, boards, probes = prompts()
    digest = corpus.digest([questions, boards, probes])
    base = RESULTS/RUNS[0]/"matched"
    common = load(base/"keys.json")
    stats, details, coverage, moves, storage, diagnostics = [],[],[],[],[],[]
    for i, run in enumerate(RUNS):
        folder = RESULTS/run
        control = RUNS[i%3]
        paired = RESULTS/control/"matched"
        source = MODEL_DIR/"general"/run
        info = load(source/"run.json")
        files = source/"scores"
        for mode in ("matched","native"):
            data = folder/mode
            meta = load(data/"inputs.json")
            keys = load(data/"keys.json")
            if (meta["digest"]!=digest or meta["selection"]!=info["selection_digest"]
                    or meta["key_digest"]!=corpus.digest(keys)):
                raise ValueError("Stale benchmark")
            if mode=="matched":
                if keys!=common or load(data/"anchors.json")!=load(base/"anchors.json"):
                    raise ValueError("Changed candidate or anchor list")
            elif keys!=load(files/"keys.json"):
                raise ValueError("Changed native keys")
        for blend in gs.BLENDS:
            name = blend+"_results.csv"
            rows = read_csv(folder/"matched"/name)
            old = read_csv(paired/name)
            if [r["id"] for r in rows]!=[r["id"] for r in questions]:
                raise ValueError("Prompt mismatch")
            for (label, group), (_, previous) in zip(subsets(rows),subsets(old),strict=True):
                stats.append(dict(model=run,control=control,blend=blend,group=label,
                                  **summarize(group),**difference(previous,group)))
            if blend=="baseline":
                details.extend(dict(model=run,**r) for r in rows)
        native = folder/"native"
        raw = read_csv(native/"baseline_results.csv")
        if [r["id"] for r in raw]!=[r["id"] for r in questions+probes]:
            raise ValueError("Probe mismatch")
        for prefix,label in [(("G","X"),"prior"),("Z","extension"),(("G","X","Z"),"combined"),
                             ("N","old_probes"),("P","new_probes"),("Pa","2a"),("Pb","2b"),("Pc","2c")]:
            group = [r for r in raw if r["id"].startswith(prefix)]
            coverage.append(dict(model=run,group=label,**summarize(group)))
        diagnostics.extend(dict(model=run,**r) for r in raw[len(questions):])
        before,after = [load(p/"baseline_positions.json") for p in (paired,folder/"matched")]
        for prefix in ("B","Y","W",""):
            positions = [{k:v for k,v in pos.items() if k.startswith(prefix)} for pos in (before,after)]
            moves.append(dict(model=run,section=prefix or "all",**delta(*positions)))
        storage.append(dict(model=run,tokens=info["tokens_per_epoch"],vocabulary=info["vocabulary"],
                            fit_seconds=round(info["seconds"]["training"],1),
                            boards=load(native/"benchmark.json")["complete_boards"],
                            sentence_bytes=(files/"sentence.npz").stat().st_size,
                            paragraph_bytes=(files/"paragraph.npz").stat().st_size,
                            model_bytes=(source/"w2v.model").stat().st_size,
                            total_bytes=sum(p.stat().st_size for p in source.rglob("*") if p.is_file())))
    for name, data in [("comparison",stats),("questions",details),("coverage",coverage),("movement",moves),
                       ("storage",storage),("probe_results",diagnostics)]:
        write(name,data)


if __name__=="__main__":
    main()
