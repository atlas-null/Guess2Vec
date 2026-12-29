"""Build independent, deduplicated text pools. Never append to the pilot."""
import hashlib
import json
import tarfile
import zipfile
from collections import Counter
from importlib import import_module

import pyarrow as pa
import pyarrow.parquet as pq

from config import DATA_DIR, WIKIPEDIA_REVISION

ROOT = DATA_DIR / "general/supplements"
PILOT = DATA_DIR / "general/generations/general-gen000/members.json"
cleaner = import_module("02_clean")
SOURCES = {
    "coco": ("https://s3.amazonaws.com/images.cocodataset.org/annotations/annotations_trainval2017.zip",
             "COCO Consortium, train2017 captions only, CC BY 4.0",
             "https://cocodataset.org/dataset/termsofuse.htm"),
    "tatoeba": ("https://downloads.tatoeba.org/exports/sentences_CC0.tar.bz2",
                "Tatoeba English sentences, CC0 1.0", "https://tatoeba.org/en/downloads"),
    "simple": (f"https://huggingface.co/datasets/wikimedia/wikipedia/resolve/{WIKIPEDIA_REVISION}/20231101.simple/train-00000-of-00001.parquet",
               "Simple English Wikipedia contributors, CC BY-SA 4.0",
               "https://simple.wikipedia.org/wiki/Wikipedia:Copyrights"),
}


def documents(name, path, counts):
    if name == "simple":
        for batch in pq.ParquetFile(path).iter_batches(batch_size=2048):
            for row in batch.to_pylist():
                text = cleaner.clean(row["text"])
                reason = cleaner.exclusion_reason(row["title"], text)
                if reason:
                    counts[reason] += 1
                    continue
                yield row["id"], row["url"], row["title"], text
    elif name == "coco":
        with zipfile.ZipFile(path) as archive:
            rows = json.loads(archive.read("annotations/captions_train2017.json"))["annotations"]
        for row in rows:
            yield str(row["id"]), str(row["image_id"]), "", row["caption"].strip()
    elif name == "tatoeba":
        with tarfile.open(path, "r:bz2") as archive:
            for line in archive.extractfile("sentences_CC0.csv"):
                key, lang, text, _ = line.decode().split("\t", 3)
                if lang == "eng":
                    yield key, f"https://tatoeba.org/en/sentences/show/{key}", "", text.strip()


def prepare(name):
    url, rights, terms = SOURCES[name]
    folder = ROOT / name
    path = folder / ("simple.parquet" if name == "simple" else url.split("/")[-1])
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    if name == "simple" and checksum != "31bded16768a47c286becd292079122f5d7d4397a17b87d4250a00ccd581e6f0":
        raise ValueError("Wrong Simple English snapshot")
    seen = {bytes.fromhex(r["fingerprint"]) for r in json.loads(PILOT.read_text())["members"]}
    counts = Counter()
    schema = pa.schema([(k, pa.string()) for k in ("id", "reference", "title", "text")])
    dest = folder / "pool.parquet"
    pending = []
    with pq.ParquetWriter(dest.with_suffix(".partial"), schema, compression="zstd") as out:
        for key, ref, title, text in documents(name, path, counts):
            words = text.split()
            fingerprint = hashlib.sha256(" ".join(words).casefold().encode()).digest()
            if not words or fingerprint in seen:
                counts["empty_or_duplicate"] += 1
                continue
            seen.add(fingerprint)
            counts["records"] += 1
            counts["words"] += len(words)
            pending.append(dict(id=key, reference=ref, title=title, text=text))
            if len(pending) == 4096:
                out.write_table(pa.Table.from_pylist(pending, schema))
                pending.clear()
        if pending:
            out.write_table(pa.Table.from_pylist(pending, schema))
    if not counts["records"]:
        raise ValueError("Empty pool")
    dest.with_suffix(".partial").replace(dest)
    info = dict(url=url, rights=rights, terms=terms, sha256=checksum, raw_bytes=path.stat().st_size,
                pool_bytes=dest.stat().st_size, counts=counts)
    (folder / "manifest.json").write_text(json.dumps(info, indent=2) + "\n")
    print(name, info, flush=True)


if __name__ == "__main__":
    for source in SOURCES:
        prepare(source)
