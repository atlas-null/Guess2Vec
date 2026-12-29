"""Build the General 2C frontend package from verified native benchmark rows."""
import os
os.environ["GENERAL_SELECTION"] = os.environ["GENERAL_RUN"] = "general-gen002c"
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from benchmark_general2 import RESULTS, prompts, gs, corpus, bench, load
from config import TRAINING_DIR as ROOT
import numpy as np

RUN = gs.OUTPUT.name
SOURCE = RESULTS/RUN/"native"
DEST = gs.OUTPUT.parent/"constellation-general-2c.zip"


def save(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")


def package(root):
    for folder in ("data","reference","answers","prompts","research"):
        (root/folder).mkdir()
    for file in ("README.md","check.mjs"):
        shutil.copy(ROOT/"handoff2c"/file,root)
    for name in ("game.ts","constellation.ts"):
        source = (ROOT.parent/"src/lib"/name).read_text()
        (root/"reference"/name).write_text(source.replace("export const MODEL_VERSION = 'hybrid-5.1';", f"export const MODEL_VERSION = '{RUN}';"))
    rows, boards, probes = prompts()
    meta = load(SOURCE/"inputs.json")
    assert meta["digest"]==corpus.digest([rows,boards,probes])
    keys, vectors = gs.verified_vectors()
    anchors = load(SOURCE/"anchors.json")
    ids = {k:i for i,k in enumerate(keys)}
    mystery = [ids[k] for k in anchors]
    assert keys==load(SOURCE/"keys.json") and len(keys)==33084 and len(mystery)==737
    assert meta["selection"]==load(gs.OUTPUT/"run.json")["selection_digest"]
    data = root/"data"
    vectors.astype("<f4").tofile(data/"vectors.bin")
    actual, blends = gs.query(anchors)
    assert actual==keys
    scores = np.fromfile(SOURCE/"baseline.bin","<f4").reshape(len(anchors),len(keys))
    np.testing.assert_allclose(blends["baseline"],scores,rtol=0,atol=1e-6)
    scores.tofile(data/"scores.bin")
    old = load(ROOT.parent/"static/data/words.json")
    known = dict(zip(old["keys"],old["zipf"],strict=True))
    curated = {r[k] for r in rows+probes for k in ("word","A","B")} | set(anchors)
    curated.update(r["word"] for r in boards)
    support = gs.read("support")
    uses = [support[k][0] for k in keys]
    familiarity = [known.get(k,3.5 if k in curated and n>=20 else 3 if k in curated else 0)
                   for k,n in zip(keys,uses)]
    labels = [k.removesuffix("_PROPN").replace("_"," ")+(" (name)" if k.endswith("_PROPN") else "") for k in keys]
    aliases = {k.lower():i for i,k in enumerate(keys)}
    aliases.update({label.lower():i for i,label in enumerate(labels)})
    for k,form in gs.read("phrases").items():
        if k.replace(" ","_") in ids:
            aliases.setdefault(form.lower(),ids[k.replace(" ","_")])
    spelling = {k:v for k,v in old["spelling"].items() if k not in ids and v in ids}
    save(data/"words.json",dict(keys=keys,labels=labels,uses=uses,zipf=familiarity,
         aliases=aliases,spelling=spelling,mystery=mystery))
    save(data/"meta.json",dict(data_version=6,run_id=RUN,dims=150,count=len(keys),
         mystery_count=len(anchors),score="0.35*(cosine - 0.1*hub[x]) + 0.325*sentence + 0.325*paragraph",
         familiarity="legacy zipf or playtest eligibility proxy",vector_format="float32 LE unit rows",
         scores_format="float32 LE mystery x key, raw native benchmark blend"))
    positions = load(SOURCE/"baseline_positions.json")
    groups = {}
    for row in boards:
        if row["id"] not in positions:
            continue
        name = row["id"].split("-")[0]
        group = groups.setdefault(name,dict(id=name,axes=[dict(neg=ids.get(a),pos=ids[b])
                                  for a,b in bench.board_axes(row)],words=[]))
        group["words"].append(dict(id=row["id"],index=ids[row["word"]],target=positions[row["id"]]))
    save(root/"answers/boards.json",list(groups.values()))
    for name in ("baseline_results.csv","baseline_neighbors.json","benchmark.json"):
        shutil.copy(SOURCE/name,root/"answers")
    for gen in ("general","general1","general2"):
        for path in (ROOT/"benchmarks"/gen).glob("blind*.csv"):
            shutil.copy(path,root/"prompts"/(gen+"_"+path.name))
    for name in ("run.json","phrases.json","scores/report.json"):
        shutil.copy(gs.OUTPUT/name,root/"research")
    for name in ("comparison.csv","coverage.csv","storage.csv"):
        shutil.copy(ROOT/"benchmarks/general2"/name,root/"research")
    for name in ("simple","coco"):
        shutil.copy(ROOT/"data/general/supplements"/name/"manifest.json",root/"research"/(name+".json"))
    (root/"SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root)}\n"
        for p in sorted(root.rglob("*")) if p.is_file()))


if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=DEST.parent) as tmp:
        root = Path(tmp)/"release"
        root.mkdir()
        package(root)
        archive = shutil.make_archive(str(root),"zip",root)
        check = Path(tmp)/"check"
        with zipfile.ZipFile(archive) as z:
            z.extractall(check)
        subprocess.run(["node",check/"check.mjs"],check=True)
        Path(archive).replace(DEST)
        print(DEST,DEST.stat().st_size)
