"""Download the pinned English Wikipedia Parquet files directly, without a hub cache."""

import hashlib
import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
import requests

from config import (METADATA_DIR, ORIGINAL_DIR, PROJECT_BUDGET_BYTES, TRAINING_DIR,
                    WIKIPEDIA_CONFIG, WIKIPEDIA_DATASET, WIKIPEDIA_REVISION)

SOURCE = f"https://huggingface.co/datasets/{WIKIPEDIA_DATASET}"
TREE = (f"https://huggingface.co/api/datasets/{WIKIPEDIA_DATASET}/tree/"
        f"{WIKIPEDIA_REVISION}/{WIKIPEDIA_CONFIG}")
MANIFEST = METADATA_DIR / "snapshot.json"


def inventory():
    response = requests.get(TREE, timeout=60)
    response.raise_for_status()
    entries = {row["path"]: row for row in response.json()}
    files = []
    for i in range(41):
        name = f"train-{i:05d}-of-00041.parquet"
        path = f"{WIKIPEDIA_CONFIG}/{name}"
        row = entries[path]
        files.append(dict(name=name, size=row["size"], sha256=row["lfs"]["oid"],
                          url=f"{SOURCE}/resolve/{WIKIPEDIA_REVISION}/{path}"))
    if sum(f["size"] for f in files) != 11630929031:
        raise ValueError("Unexpected snapshot size")
    return files


def valid(path, item):
    if not path.exists() or path.stat().st_size != item["size"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"]


def check_space(needed):
    root = TRAINING_DIR.parent
    used = sum(os.lstat(Path(folder) / name).st_size
               for folder, _, names in os.walk(root) for name in names)
    reserve = 100_000_000
    if used + needed + reserve > PROJECT_BUDGET_BYTES or shutil.disk_usage(root).free < needed + reserve:
        raise OSError(f"Insufficient project budget or disk space for {needed:,} bytes")


def transfer(item, partial):
    offset = partial.stat().st_size if partial.exists() else 0
    headers = {"Accept-Encoding": "identity"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    with requests.get(item["url"], headers=headers, stream=True, timeout=(20, 90)) as r:
        r.raise_for_status()
        if r.status_code == 206:
            expected = f"bytes {offset}-{item['size'] - 1}/{item['size']}"
            if r.headers.get("Content-Range") != expected:
                raise ValueError("Incorrect resume range")
        elif r.status_code == 200:
            offset = 0
        else:
            raise ValueError(f"Unexpected HTTP status {r.status_code}")
        with partial.open("ab" if offset else "wb") as out:
            for block in r.iter_content(1024 * 1024):
                if out.tell() + len(block) > item["size"]:
                    raise ValueError("Oversized response")
                out.write(block)


def download(item):
    target = ORIGINAL_DIR / item["name"]
    partial = target.with_suffix(".parquet.part")
    if target.exists():
        if valid(target, item):
            return
        raise ValueError(f"Existing file failed verification: {target}")
    for attempt in range(6):
        try:
            if not partial.exists() or partial.stat().st_size < item["size"]:
                transfer(item, partial)
            if not valid(partial, item):
                if partial.stat().st_size >= item["size"]:
                    partial.unlink()
                raise ValueError("Incomplete or corrupt file")
            partial.replace(target)
            print("Verified", target.name, flush=True)
            return
        except (requests.RequestException, ValueError) as error:
            if attempt == 5:
                raise
            print(target.name, type(error).__name__, "retrying", flush=True)
            time.sleep(2 ** attempt)


def main():
    ORIGINAL_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    files = inventory()
    check_space(sum(f["size"] for f in files if not (ORIGINAL_DIR / f["name"]).exists()))
    snapshot = dict(dataset=WIKIPEDIA_DATASET, config=WIKIPEDIA_CONFIG,
                    revision=WIKIPEDIA_REVISION, files=files, verified=False,
                    attribution="English Wikipedia contributors",
                    source=f"{SOURCE}/blob/{WIKIPEDIA_REVISION}/README.md",
                    license_info="https://en.wikipedia.org/wiki/Wikipedia:Copyrights")

    def save():
        temp = MANIFEST.with_suffix(".tmp")
        temp.write_text(json.dumps(snapshot, indent=2) + "\n")
        temp.replace(MANIFEST)

    save()
    download(files[0])
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download, files[1:]))
    total = 0
    for item in files:
        data = pq.ParquetFile(ORIGINAL_DIR / item["name"])
        if not {"id", "url", "title", "text"} <= set(data.schema.names):
            raise ValueError(item["name"])
        item["rows"] = data.metadata.num_rows
        total += item["rows"]
    if total != 6407814:
        raise ValueError(f"Unexpected row count {total}")
    snapshot.update(verified=True, articles=total)
    save()
    print(f"Verified {len(files)} files, {total:,} articles")


if __name__ == "__main__":
    main()
