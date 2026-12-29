"""Resumable, paragraph-aligned General 0 Wikipedia preprocessing."""
import os
for variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[variable] = "1"

import json
import multiprocessing
import sqlite3
from collections import Counter
from contextlib import closing
from importlib.metadata import version

import pyarrow as pa
import pyarrow.parquet as pq

import corpus
import evidence
import phrases
from config import TOKENIZED_DIR, WIKIPEDIA_REVISION
from general_homographs import pipeline, tokenizer
from offline_index import INDEX, read_articles
from select_general import OUTPUT, cleaner, digest

NAME = OUTPUT.name
DEST = corpus.selection_dir("general", NAME)
COLUMNS = ["title", "input_tokens", "words", "pos", "surfaces", "original", "paragraphs", "offsets"]


def aligned(article, nlp, bases):
    text = cleaner.clean(article["text"])
    segments, starts = [], []
    offset = 0
    for i, line in enumerate(text.splitlines(keepends=True)):
        if line.strip():
            segments.append(line.rstrip("\r\n"))
            starts.append((i, offset))
        offset += len(line)
    row = dict(id=int(article["id"]), title=article["title"], reason=None,
               input_tokens=0, **{k: [] for k in COLUMNS[2:]})
    for doc, (paragraph, start) in zip(nlp.pipe(segments, batch_size=32), starts, strict=True):
        row["input_tokens"] += len(doc)
        for sentence in doc.sents:
            tokens = [t for t in sentence if not t.is_space]
            words = [t for t in tokens if t.is_alpha]
            if not words:
                continue
            row["words"].append([tokenizer.lemma(t, bases) for t in words])
            row["pos"].append([t.pos_ for t in words])
            row["surfaces"].append([t.lower_ if t.is_alpha else "" for t in tokens])
            row["original"].append([t.text for t in tokens])
            row["offsets"].append([start + t.idx for t in tokens])
            row["paragraphs"].append(paragraph)
    return row


def write(path, rows):
    tmp = path.with_suffix(".partial")
    pq.write_table(pa.Table.from_pylist(rows), tmp, compression="zstd")
    tmp.replace(path)


def valid(path, ids):
    if not path.exists():
        return False
    try:
        return pq.read_table(path, columns=["id"])["id"].to_pylist() == ids
    except (pa.ArrowInvalid, OSError):
        return False


def initialize():
    global model, bases
    model = pipeline()
    index = model.get_pipe("lemmatizer").lookups.get_table("lemma_index")
    bases = set(index["noun"]) | set(index["verb"])


def checkpoint(task):
    path, batch = task
    rows = []
    for member, article in zip(batch, read_articles([m["location"] for m in batch]), strict=True):
        if (int(article["id"]), article["title"]) != (member["id"], member["title"]):
            raise ValueError("Snapshot location mismatch")
        if digest(" ".join(cleaner.clean(article["text"]).split()).casefold()) != member["fingerprint"]:
            raise ValueError("Clean prose changed")
        rows.append(aligned(article, model, bases))
    write(path, rows)
    return path.name


def raw(workers=4):
    selection = json.loads((OUTPUT / "members.json").read_text())
    members = sorted(selection["members"], key=lambda m: m["location"])
    ids = [m["id"] for m in members]
    if selection["revision"] != WIKIPEDIA_REVISION or len(set(ids)) != 1000 or len(ids) != 1000:
        raise ValueError("Expected complete General 0 selection")
    settings = dict(format_version=8, stage="aligned", selection=corpus.digest(selection),
                    spacy=version("spacy"), model=version("en_core_web_sm"),
                    boundaries="split lines before sentencizer", caps="keep alphabetic",
                    revision=WIKIPEDIA_REVISION)
    folder = TOKENIZED_DIR / corpus.digest(settings)
    folder.mkdir(parents=True, exist_ok=True)
    tasks, parts = [], []
    for i in range(0, len(ids), 20):
        keys = ids[i:i+20]
        path = folder / (corpus.digest(keys) + ".parquet")
        parts.append(path.name)
        if not valid(path, keys):
            tasks.append((path, members[i:i+20]))
    print("Pending checkpoints:", len(tasks), flush=True)
    if tasks:
        with multiprocessing.get_context("spawn").Pool(workers, initializer=initialize) as pool:
            for n, _ in enumerate(pool.imap_unordered(checkpoint, tasks), 1):
                if n % 5 == 0:
                    print("Completed", n, flush=True)
    parent = dict(corpus="general", selection=NAME, settings=settings, ids=ids, parts=parts)
    DEST.mkdir(parents=True, exist_ok=True)
    corpus.save_json(DEST / "aligned.json", parent)
    return parent


def repaired(surface, key, tag, fixes):
    # Real taxis in transport articles can mask this noun error in corpus ratios.
    if (surface, key, tag) == ("taxes", "taxis", "NOUN"):
        return "tax"
    return fixes.get((surface, key), key)


def derive(parent):
    import train_gen51 as reuse

    parent = dict(parent, restore_surface=tokenizer.unsupported(parent, pipeline()))
    fixes = reuse.corrections(parent)
    # Frequent unrelated nouns (emphasis, tens) can outvote valid inflections.
    for pair in [("emphasises", "emphasise"), ("tenses", "tense")]:
        fixes.pop(pair, None)
    print("Corpus repairs", fixes, flush=True)
    settings = dict(parent["settings"], stage="repaired", noun_repairs=[["taxes","taxis","tax"]], parent=corpus.digest(parent),
                    repairs=sorted([s,k,v] for (s,k),v in fixes.items()), dedup_min=8,
                    support=dict(occurrences=10, documents=3))
    corpus.save_json(DEST / "restore.json", parent["restore_surface"])
    folder = TOKENIZED_DIR / corpus.digest(settings)
    folder.mkdir(parents=True, exist_ok=True)
    seen, batch, parts = set(), [], []
    counts, tags, caps, audit = Counter(), Counter(), Counter(), Counter()
    for row in corpus.rows(parent, COLUMNS):
        out = dict(id=row["id"], title=row["title"], input_tokens=row["input_tokens"],
                   reason=None, **{k: [] for k in COLUMNS[2:]})
        for words, pos, raw, original, paragraph, offsets in zip(
                *(row[k] for k in COLUMNS[2:]), strict=True):
            if reuse.repeated(raw, seen):
                counts["duplicates"] += 1
                continue
            if not (len(raw) == len(original) == len(offsets)):
                raise ValueError("Lost token alignment")
            for i, (key, surface, tag) in enumerate(zip(words, filter(bool, raw), pos, strict=True)):
                words[i] = repaired(surface, key, tag, fixes)
                if surface in {"species","taxes","phosphorus","feces","crosses","dogs","turkey","dna","tv"}:
                    audit[surface, words[i], tag] += 1
            tags.update(pos)
            caps.update(t for t in original if t.isalpha() and t.isupper() and len(t)>1)
            counts["nonalphabetic"] += len(original)-len(words)
            counts["sentences"] += 1
            counts["tokens"] += len(words)
            for column, value in zip(COLUMNS[2:], (words,pos,raw,original,paragraph,offsets), strict=True):
                out[column].append(value)
        if not out["words"]:
            raise ValueError(f"Empty article {row['id']}")
        counts["paragraphs"] += len(set(out["paragraphs"]))
        counts["kept"] += 1
        batch.append(out)
        if len(batch) == 20 or counts["kept"] == len(parent["ids"]):
            path = folder / (corpus.digest([r["id"] for r in batch]) + ".parquet")
            write(path, batch)
            parts.append(path.name)
            batch.clear()
    manifest = dict(corpus="general", selection=NAME, settings=settings, ids=parent["ids"],
                    parts=parts, counts=counts, pos=tags)
    corpus.save_json(DEST / "caps.json", caps)
    corpus.save_json(DEST / "audit.json", sorted([*k,n] for k,n in audit.items()))
    corpus.save_json(DEST / "derived.json", manifest)
    return manifest


def finalize(manifest):
    import train_gen51 as reuse

    with closing(sqlite3.connect(INDEX.as_uri()+"?mode=ro", uri=True)) as db:
        stats = phrases.discover(manifest, db)
    rejected = reuse.incomplete(manifest, stats)
    corpus.save_json(DEST / "boundaries.json", rejected)
    for term in rejected:
        del stats[term]
    dictionary = evidence.supported_phrases(manifest, stats)
    counts, docs, _ = evidence.support(manifest, dictionary)
    minimum, articles = evidence.thresholds(manifest)
    vocab = {key: [n, docs[key]] for key,n in counts.items()
             if n >= minimum and docs[key] >= articles}
    report = dict(merged=counts.total(), vocabulary=len(vocab), phrases=len(dictionary),
                  support=manifest["settings"]["support"], digest=corpus.digest([manifest,dictionary]))
    corpus.save_json(DEST / "support.json", vocab)
    corpus.save_json(DEST / "phrases.json", dictionary)
    corpus.save_json(DEST / "summary.json", report)
    corpus.save_json(DEST / "manifest.json", manifest)
    print(report, flush=True)


if __name__ == "__main__":
    finalize(derive(raw()))
