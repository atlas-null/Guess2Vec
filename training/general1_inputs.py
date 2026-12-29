"""Checkpoint new Wikipedia articles and second captions for General 1."""
import argparse
import hashlib
import json
import multiprocessing
import pyarrow.parquet as pq

import prepare_coco as coco
import tokenize_general as tg
import corpus
from select_general1 import DEST
from config import DATA_DIR


def second_captions():
    top = {}
    for batch in pq.ParquetFile(coco.SOURCE/"pool.parquet").iter_batches(batch_size=8192):
        for r in batch.to_pylist():
            image = int(r["reference"])
            rank = hashlib.sha256(("42:"+r["id"]).encode()).digest()
            pair = top.setdefault(image,[])
            pair.append((rank,r))
            pair.sort(key=lambda item:item[0])
            del pair[2:]
    return [top[k][1][1] for k in sorted(top) if len(top[k])==2]


def main(kind, dest=DEST, start=1000):
    parent = json.loads((coco.DEST/"manifest.json").read_text())
    if kind=="coco":
        members = second_captions()
        step = 3000
        worker = coco.tokenize
        fixes = {(s,k):v for s,k,v in parent["settings"]["repairs"]}
        extra = (fixes,set(json.loads((tg.DEST/"restore.json").read_text())))
        ids = [-int(r["reference"]) for r in members]
    else:
        members = sorted(json.loads((dest/"members.json").read_text())["members"][start:],
                         key=lambda r:r["location"])
        step = 20
        worker = tg.checkpoint
        extra = ()
        ids = [r["id"] for r in members]
    settings = dict(parent=corpus.digest(parent),kind=kind,records=corpus.digest(members))
    folder = DATA_DIR/"general"/"checkpoints"/corpus.digest(settings)
    folder.mkdir(exist_ok=True,parents=True)
    tasks,parts = [],[]
    for i in range(0,len(members),step):
        path = folder/f"{kind}-{i:06}.parquet"
        parts.append(path.name)
        if not tg.valid(path,ids[i:i+step]):
            tasks.append((path,members[i:i+step],*extra))
    print(kind,len(ids),len(tasks),flush=True)
    if tasks:
        with multiprocessing.get_context("spawn").Pool(4,initializer=tg.initialize) as pool:
            for i,_ in enumerate(pool.imap_unordered(worker,tasks),1):
                if i%5==0:
                    print(i,"parts",flush=True)
    corpus.save_json(dest/(kind+".json"),dict(settings=settings,parts=parts,ids=ids))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("kind",choices=["coco","wiki"])
    main(parser.parse_args().kind)
