"""Add independent English CC0 Tatoeba records to the fixed Wikipedia + COCO corpus."""
import hashlib
import json
import multiprocessing
import shutil
from collections import Counter

import prepare_coco as coco
import tokenize_general as tg
import pyarrow.parquet as pq
import corpus
import evidence
from config import DATA_DIR, TOKENIZED_DIR

SOURCE = DATA_DIR / "general/supplements/tatoeba"
NAME = "general-gen000-coco-tatoeba"
DEST = corpus.selection_dir("general", NAME)
OFFSET = 1_000_000_000


def tokenize(task):
    path, batch, fixes, restore = task
    for row in batch:
        row["reference"] = OFFSET + int(row["id"])
    rows = coco.tokenize_records(batch, fixes, restore, "Tatoeba")
    tg.write(path, rows)
    return path.name


def signature(tokens):
    return " ".join(t.casefold() for t in tokens if t.isalpha())


def main():
    parent = json.loads((coco.DEST/"manifest.json").read_text())
    source = json.loads((SOURCE/"manifest.json").read_text())
    pool = SOURCE/"pool.parquet"
    with pool.open("rb") as stream:
        fingerprint = hashlib.file_digest(stream,"sha256").hexdigest()
    settings = dict(parent["settings"], stage="tatoeba-v1", parent=corpus.digest(parent),
                    tatoeba_pool=fingerprint, offset=OFFSET, dedup="casefolded alphabetic sentence")
    folder = TOKENIZED_DIR / corpus.digest(settings)
    folder.mkdir(exist_ok=True)
    DEST.mkdir(exist_ok=True)
    fixes = {(s,k):v for s,k,v in settings["repairs"]}
    restore = set(json.loads((tg.DEST/"restore.json").read_text()))
    paths, tasks = [], []
    for i,batch in enumerate(pq.ParquetFile(pool).iter_batches(batch_size=1500)):
        path = folder / f"raw-{i:04}.parquet"
        paths.append(path)
        if not path.exists():
            tasks.append((path,batch.to_pylist(),fixes,restore))
    if tasks:
        with multiprocessing.get_context("spawn").Pool(4, initializer=tg.initialize) as pool:
            for i,_ in enumerate(pool.imap_unordered(tokenize,tasks),1):
                if i%5==0:
                    print(i,"parts",flush=True)
    finish(parent, settings, folder, paths, source, NAME, DEST, "tatoeba")


def finish(parent, settings, folder, paths, source, selection, dest, prefix):
    """Remove repeated sentences, retaining each source document and paragraph boundary."""
    dictionary = json.loads((coco.DEST/"phrases.json").read_text())
    seen = {signature(sent) for row in corpus.rows(parent,["original"]) for sent in row["original"]}
    ids, additions = [], []
    tags, counts = Counter(), Counter()
    for path in paths:
        retained = []
        for row in pq.read_table(path).to_pylist():
            keep = []
            for i,tokens in enumerate(row["original"]):
                key = signature(tokens)
                if key and key not in seen:
                    keep.append(i)
                    seen.add(key)
                else:
                    counts["duplicates"] += 1
            if not keep:
                continue
            for column in tg.COLUMNS[2:]:
                row[column] = [row[column][i] for i in keep]
            for pos,raw in zip(row["pos"],row["original"],strict=True):
                tags.update(pos)
                counts["nonalphabetic"] += len(raw)-len(pos)
            counts["sentences"] += len(keep)
            counts["paragraphs"] += len(set(row["paragraphs"]))
            retained.append(row)
            ids.append(row["id"])
        if retained:
            name = path.name.replace("raw-",prefix+"-")
            tg.write(folder/name,retained)
            additions.append(name)
    counts.update(kept=len(ids),tokens=tags.total())
    if not ids or len(set(parent["ids"]+ids)) != len(parent["ids"])+len(ids):
        raise ValueError("Missing or duplicate source IDs")
    parts = []
    n = len(parent["parts"])
    for i,name in enumerate(parent["parts"]):
        shutil.copyfile(TOKENIZED_DIR/corpus.digest(parent["settings"])/name,folder/name)
        parts.append(name)
        parts.extend(additions[i*len(additions)//n:(i+1)*len(additions)//n])
    manifest = dict(corpus="general", selection=selection, settings=settings, parts=parts,
                    ids=parent["ids"]+ids, counts=Counter(parent["counts"])+counts,
                    pos=Counter(parent["pos"])+tags)
    print("Checking support",counts,flush=True)
    freq, docs, _ = evidence.support(manifest,dictionary)
    minimum, documents = evidence.thresholds(manifest)
    support = {k:[v,docs[k]] for k,v in freq.items() if v>=minimum and docs[k]>=documents}
    summary = dict(merged=freq.total(), vocabulary=len(support), phrases=len(dictionary),
                   digest=corpus.digest([manifest,dictionary]), source=source, **{prefix:counts})
    for name,value in [("support",support),("summary",summary),("phrases",dictionary),("manifest",manifest)]:
        corpus.save_json(dest/(name+".json"),value)
    print(summary,flush=True)
    return manifest


if __name__ == "__main__":
    main()
