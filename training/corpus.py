"""Shared storage for selected articles and repeatable Word2Vec passes."""
import hashlib
import json
import re

import pyarrow as pa
import pyarrow.parquet as pq

from config import DATA_DIR, TOKENIZED_DIR


def label(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", value):
        raise ValueError("Use a simple selection or run name")
    return value


def selection_dir(corpus, selection):
    return DATA_DIR / corpus / "tokens" / label(selection)


def save_json(path, data):
    temp = path.with_suffix(".tmp")
    with temp.open("w") as stream:
        json.dump(data, stream, sort_keys=True)
    temp.replace(path)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def write_part(folder, records):
    """Publish one complete checkpoint. Partial writes are ignored on restart."""
    path = folder / (digest([r["id"] for r in records]) + ".parquet")
    table = pa.table({
        "id": [r["id"] for r in records],
        "title": [r["title"] for r in records],
        "reason": pa.array([r["reason"] for r in records], type=pa.string()),
        "excluded_caps": pa.array([r.get("excluded_caps", []) for r in records], type=pa.list_(pa.string())),
        "surfaces": pa.array([r.get("surfaces", []) for r in records], type=pa.list_(pa.list_(pa.string()))),
        "input_tokens": [r["input_tokens"] for r in records],
        **{name: pa.array([[[pair[i] for pair in sentence] for sentence in r["sentences"]]
                           for r in records], type=pa.list_(pa.list_(pa.string())))
           for i, name in enumerate(("words", "pos"))},
    })
    temp = path.with_suffix(".partial")
    pq.write_table(table, temp, compression="zstd")
    temp.replace(path)
    return path


def rows(manifest, columns):
    restore = set(manifest.get("restore_surface", [])) if "words" in columns else set()
    aliases = manifest.get("spellings", {}) if "words" in columns else {}
    extra = restore and "surfaces" not in columns
    if extra:
        columns = [*columns, "surfaces"]
    folder = TOKENIZED_DIR / digest(manifest["settings"])
    wanted = set(manifest["ids"])
    for name in manifest["parts"]:
        with pq.ParquetFile(folder / name) as source:
            for batch in source.iter_batches(batch_size=64, columns=["id", *columns]):
                for row in batch.to_pylist():
                    if row["id"] in wanted:
                        wanted.remove(row["id"])
                        if restore:
                            for words, raw in zip(row["words"], row["surfaces"], strict=True):
                                for i, (word, text) in enumerate(zip(words, filter(bool, raw), strict=True)):
                                    if word in restore:
                                        words[i] = text
                            if extra:
                                del row["surfaces"]
                        if aliases:
                            row["words"] = [[aliases.get(w, w) for w in words] for words in row["words"]]
                        yield row
    if wanted:
        raise ValueError(f"Missing {len(wanted)} selected records in token cache")


class Sentences:
    def __init__(self, manifest):
        self.manifest = manifest

    def __iter__(self):
        for row in rows(self.manifest, ["words"]):
            yield from row["words"]
