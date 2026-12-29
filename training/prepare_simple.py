"""Add Simple English articles directly to the frozen Wikipedia + COCO selection."""
import hashlib
import json
import multiprocessing
import re
from collections import Counter

import prepare_coco as coco
import tokenize_general as tg
import pyarrow.parquet as pq
import corpus
from config import DATA_DIR, TOKENIZED_DIR
from select_general import SEEDS

SOURCE = DATA_DIR / "general/supplements/simple"
NAME = "general-gen000-coco-simple-clean"
DEST = corpus.selection_dir("general", NAME)
OFFSET = 2_000_000_000
TARGET = 1_200_000


def choose(pool, seeds, support, target=TARGET):
    approved = {t for rows in seeds["subjects"].values() for _,*titles in rows for t in titles}
    candidates = []
    for batch in pq.ParquetFile(pool).iter_batches(batch_size=1024):
        for row in batch.to_pylist():
            title = row["title"]
            term = title.lower().replace(" ","_")
            if title in seeds["exclude"] or title not in approved and (
                    title != title.capitalize() or term not in support):
                continue
            if "refer to" in row["text"].split("\n",1)[0].lower()[:90]:
                continue
            row["method"] = "seed" if title in approved else "document frequency"
            row["words"] = len(row["text"].split())
            candidates.append((title not in approved, -support.get(term,[0,0])[1],title,int(row["id"]),row))
    selected, total = [], 0
    for *_,row in sorted(candidates):
        selected.append(row)
        total += row["words"]
        if total >= target:
            break
    if total < target:
        raise ValueError("Insufficient eligible articles")
    return sorted(selected,key=lambda r:hashlib.sha256(("42:"+r["id"]).encode()).digest())


def tokenize(task):
    path, batch, fixes, restore = task
    rows = []
    for article in batch:
        row = tg.aligned(article,tg.model,tg.bases)
        row["id"] = -OFFSET-row["id"]
        for words,tags,surfaces in zip(row["words"],row["pos"],row["surfaces"],strict=True):
            for i,(key,tag,raw) in enumerate(zip(words,tags,filter(bool,surfaces),strict=True)):
                words[i] = tg.repaired(raw,raw if key in restore else key,tag,fixes)
        rows.append(row)
    tg.write(path,rows)
    return path.name


# Reviewed ambiguous introductions and unrelated proper-name matches in this snapshot.
REVIEW_EXCLUDE = set("""
Page Sense Station Pop Race Pool Demonstration Bond Order Ash Integration Projection Jet
Context Norm Development Suit Mount Bypass Artifact Induction Mission Extreme Circulation
Toll Register Twice Turn Story Power Unit Energy Wash Cast Fade Application
""".split())


def exclusion(row):
    if row["title"] in REVIEW_EXCLUDE:
        return "reviewed ambiguous or unrelated title"
    intro = row["text"][:150].lower()
    if re.search(r"\b(?:may|might|can|could) (?:also )?(?:mean\b|be:|refer to|stand for)|"
                 r"\b(?:several|many|different|multiple) meanings|any of the following:|"
                 r"page is for disambiguation", intro):
        return "possible multiple meanings"
    return None


def main():
    parent = json.loads((coco.DEST/"manifest.json").read_text())
    source = json.loads((SOURCE/"manifest.json").read_text())
    pool = SOURCE/"pool.parquet"
    with pool.open("rb") as stream:
        fingerprint = hashlib.file_digest(stream,"sha256").hexdigest()
    selected = choose(pool,json.loads(SEEDS.read_text()),json.loads((tg.DEST/"support.json").read_text()))
    members = [{k:v for k,v in row.items() if k!="text"} for row in selected]
    settings = dict(parent["settings"],stage="simple-v1",parent=corpus.digest(parent),
                    simple_pool=fingerprint, selection_simple=corpus.digest(members),offset=OFFSET,
                    dedup="casefolded alphabetic sentence")
    folder = TOKENIZED_DIR / corpus.digest(settings)
    folder.mkdir(exist_ok=True)
    DEST.mkdir(exist_ok=True)
    corpus.save_json(DEST/"candidates.json",members)
    print(len(selected),sum(r["words"] for r in selected),Counter(r["method"] for r in selected),flush=True)
    fixes = {(s,k):v for s,k,v in settings["repairs"]}
    restore = set(json.loads((tg.DEST/"restore.json").read_text()))
    paths,tasks = [],[]
    for i in range(0,len(selected),50):
        batch = selected[i:i+50]
        path = folder/f"raw-{i:04}.parquet"
        paths.append(path)
        if not tg.valid(path,[-OFFSET-int(r["id"]) for r in batch]):
            tasks.append((path,batch,fixes,restore))
    if tasks:
        with multiprocessing.get_context("spawn").Pool(4, initializer=tg.initialize) as pool:
            for i,_ in enumerate(pool.imap_unordered(tokenize,tasks),1):
                if i%10==0:
                    print(i,"parts",flush=True)
    from prepare_tatoeba import finish
    rejected = {row["title"]:reason for row in selected if (reason:=exclusion(row))}
    corpus.save_json(DEST/"excluded.json",rejected)
    settings = dict(settings,stage="simple-clean-v1",excluded=corpus.digest(rejected))
    clean = TOKENIZED_DIR / corpus.digest(settings)
    clean.mkdir(exist_ok=True)
    filtered = []
    for path in paths:
        rows = [r for r in pq.read_table(path).to_pylist() if r["title"] not in rejected]
        if rows:
            out = clean/path.name
            tg.write(out,rows)
            filtered.append(out)
    print("Excluded",len(rejected),flush=True)
    manifest = finish(parent,settings,clean,filtered,source,NAME,DEST,"simple")
    retained = set(manifest["ids"])
    corpus.save_json(DEST/"members.json",[r for r in members if -OFFSET-int(r["id"]) in retained])


if __name__=="__main__":
    main()
