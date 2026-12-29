"""Build and test the standalone Gen 5.1 frontend handoff."""
import csv
import json
import shutil
import subprocess
import tempfile
import zipfile
import numpy as np

from config import MODEL_DIR, DATA_DIR, TRAINING_DIR
from export_hybrid import export_arrays
import scoring_benchmark as b
from spelling import canonical


def main():
    base = MODEL_DIR / "agriculture"
    folder = base / "hybrid-5.1"
    folder.mkdir(exist_ok=True)
    sweep = DATA_DIR / "agriculture/benchmark-gen5.1/context-sweep"
    aliases = json.loads((base / "hybrid-4.1/meta.json").read_text())["aliases"]
    wv, pos, manifest, dictionary = b.evaluation.load_run("gen5.1")
    groups = b.groups(wv, aliases)
    keys = sorted(groups)
    index = {k:i for i,k in enumerate(keys)}
    actions = {canonical(k, aliases) for k in b.ACTIONS} | set(b.CONCEPTS.values())
    mask = np.array([k in actions or any(b.noun(v, pos) for v in groups[k]) for k in keys])
    X = b.vectors(wv, groups, keys, False)
    normalized = {canonical(k.replace(" ", "_"), aliases).replace("_", " "): v for k,v in dictionary.items()}
    print("Exporting", len(keys), "keys,", mask.sum(), "answers", flush=True)
    n = export_arrays(folder, X, mask, index, dict(manifest, spellings=aliases), normalized)
    meta = dict(version="hybrid-5.1", dimensions=X.shape[1], keys=keys, sentences=n,
                allowed=np.flatnonzero(mask).tolist(), aliases=aliases)
    (folder / "meta.json").write_text(json.dumps(meta))
    with (sweep / "rankings.csv").open() as f:
        cases = [[r["left"],r["right"],r["top10"].split(" | ")] for r in csv.DictReader(f)
                 if r["model"]=="gen5.1" and r["pool"]=="full" and r["method"]=="0.45"]
    (folder / "checks.json").write_text(json.dumps(cases))
    shutil.copy(sweep / "summary.csv", folder)
    model = folder / "model"
    shutil.copytree(base / "gen5.1", model, dirs_exist_ok=True)
    shutil.copy(DATA_DIR / "agriculture/generations/clean-gen005-1/members.json", model)
    shutil.copy(DATA_DIR / "agriculture/tokens/clean-gen005-1/pos_counts.json", model)
    shutil.copy(TRAINING_DIR / "requirements.txt", model)
    (model / "key_sources.json").write_text(json.dumps(groups))
    package(folder)


def package(folder):
    shutil.copytree(TRAINING_DIR / "handoff51", folder, dirs_exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        path = shutil.make_archive(tmp + "/bundle", "zip", folder)
        with zipfile.ZipFile(path) as archive:
            archive.extractall(tmp)
        subprocess.run(["node","check.mjs"], cwd=tmp, check=True)
        shutil.move(path, str(folder)+".zip")


if __name__ == "__main__":
    main()
