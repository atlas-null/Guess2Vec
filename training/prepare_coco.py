"""Add one reproducibly chosen caption per image to the frozen General 0 stream."""
import hashlib
import json
import multiprocessing
import shutil
from collections import Counter
from pathlib import Path

import tokenize_general as tg
import pyarrow.parquet as pq
import corpus
import evidence
from config import DATA_DIR, TOKENIZED_DIR

NAME = "general-gen000-coco"
SOURCE = DATA_DIR / "general/supplements/coco"
DEST = corpus.selection_dir("general", NAME)


def choose():
    chosen = {}
    for batch in pq.ParquetFile(SOURCE / "pool.parquet").iter_batches(batch_size=8192):
        for r in batch.to_pylist():
            image = int(r["reference"])
            rank = hashlib.sha256(("42:"+r["id"]).encode()).digest()
            if image not in chosen or rank < chosen[image][0]:
                chosen[image] = rank, r
    return [chosen[i][1] for i in sorted(chosen)]


def tokenize(task):
    path, batch, fixes, restore = task
    rows = tokenize_records(batch, fixes, restore, "COCO")
    tg.write(path,rows)
    return path.name


def tokenize_records(batch, fixes, restore, source):
    rows = []
    docs = tg.model.pipe((r["text"] for r in batch), batch_size=256)
    for r, doc in zip(batch, docs, strict=True):
        row = dict(id=-int(r["reference"]), title=source+" "+r["id"], input_tokens=len(doc),
                   reason=None, **{k:[] for k in tg.COLUMNS[2:]})
        for sent in doc.sents:
            tokens = [t for t in sent if not t.is_space]
            words = [t for t in tokens if t.is_alpha]
            if not words:
                continue
            keys = []
            for t in words:
                key = tg.tokenizer.lemma(t, tg.bases)
                if key in restore:
                    key = t.lower_
                keys.append(tg.repaired(t.lower_, key, t.pos_, fixes))
            row["words"].append(keys)
            row["pos"].append([t.pos_ for t in words])
            row["surfaces"].append([t.lower_ if t.is_alpha else "" for t in tokens])
            row["original"].append([t.text for t in tokens])
            row["offsets"].append([t.idx for t in tokens])
            row["paragraphs"].append(0)
        if row["words"]:
            rows.append(row)
    return rows


def main():
    parent = json.loads((tg.DEST / "manifest.json").read_text())
    selected = choose()
    DEST.mkdir(exist_ok=True)
    source = json.loads((SOURCE / "manifest.json").read_text())
    settings = dict(parent["settings"], stage="coco-v1", base=corpus.digest(parent),
                    coco=source["sha256"], sampling="min sha256(42:caption_id) per image",
                    caption_ids=corpus.digest([r["id"] for r in selected]))
    folder = TOKENIZED_DIR / corpus.digest(settings)
    folder.mkdir(exist_ok=True)
    fixes = {(s,k):v for s,k,v in settings["repairs"]}
    restore = set(json.loads((tg.DEST / "restore.json").read_text()))
    paths, tasks = [], []
    for i in range(0,len(selected),3000):
        path = folder / f"coco-{i:06}.parquet"
        paths.append(path)
        if not path.exists():
            tasks.append((path, selected[i:i+3000], fixes, restore))
    print(len(selected), "images,", len(tasks), "pending parts", flush=True)
    if tasks:
        with multiprocessing.get_context("spawn").Pool(4, initializer=tg.initialize) as pool:
            for i,_ in enumerate(pool.imap_unordered(tokenize,tasks),1):
                if i%10 == 0:
                    print(i,"parts",flush=True)
    ids, counts, tags = [], Counter(), Counter()
    for path in paths:
        for row in pq.read_table(path, columns=["id","pos","input_tokens"]).to_pylist():
            ids.append(row["id"])
            counts["sentences"] += len(row["pos"])
            for sent in row["pos"]:
                tags.update(sent)
    if len(set(ids)) != len(ids) or max(ids)>=0:
        raise ValueError("Caption IDs must be distinct negative image IDs")
    counts.update(kept=len(ids),paragraphs=len(ids),tokens=tags.total())
    parts = []
    for i,part in enumerate(parent["parts"]):
        shutil.copyfile(TOKENIZED_DIR / corpus.digest(parent["settings"]) / part, folder / part)
        parts.append(part)
        # Spread the caption checkpoints across the original article stream.
        n = len(parent["parts"])
        parts.extend(p.name for p in paths[i*len(paths)//n:(i+1)*len(paths)//n])
    manifest = dict(corpus="general", selection=NAME, settings=settings, parts=parts,
                    ids=parent["ids"]+ids, counts=Counter(parent["counts"])+counts,
                    pos=Counter(parent["pos"])+tags)
    dictionary = json.loads((tg.DEST / "phrases.json").read_text())
    print("Checking support", counts, flush=True)
    freq, docs, _ = evidence.support(manifest,dictionary)
    minimum, documents = evidence.thresholds(manifest)
    support = {k:[v,docs[k]] for k,v in freq.items() if v>=minimum and docs[k]>=documents}
    summary = dict(merged=freq.total(), vocabulary=len(support), phrases=len(dictionary),
                   digest=corpus.digest([manifest,dictionary]), captions=counts, source=source)
    for name,value in [("support",support),("summary",summary),("phrases",dictionary),("manifest",manifest)]:
        corpus.save_json(DEST/(name+".json"),value)
    print(summary,flush=True)


if __name__ == "__main__":
    main()
