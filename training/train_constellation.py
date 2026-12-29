"""Controlled training comparisons using the frozen Gen 5.1 stream."""
import importlib
import json
from collections import Counter
import corpus
import phrases
from config import MODEL_DIR

trainer = importlib.import_module("04_train")
RUNS = {"gen5.2": dict(window=10), "gen5.3": dict(sample=.001),
        "gen5.4": dict(epochs=20), "gen5.5": dict(window=10, sg=0)}


def main():
    root = MODEL_DIR / "agriculture"
    base = json.loads((root / "gen5.1/run.json").read_text())
    source = corpus.selection_dir("agriculture", base["selection"])
    manifest = json.loads((source / "manifest.json").read_text())
    dictionary = json.loads((source / "phrases.json").read_text())
    assert corpus.digest(manifest) == base["selection_digest"]
    assert dictionary == json.loads((root / "gen5.1/phrases.json").read_text())
    sentences, documents = [], Counter()
    for row in corpus.rows(manifest, ["words","pos","surfaces"]):
        seen = set()
        for sentence in zip(row["words"],row["pos"],row["surfaces"],strict=True):
            merged = phrases.merge(*sentence, dictionary)
            sentences.append(merged)
            seen.update(merged)
        documents.update(seen)
    assert sum(map(len,sentences)) == base["tokens_per_epoch"]
    prepared = corpus.digest([manifest, dictionary]), sentences, documents
    for run, changes in RUNS.items():
        settings = base["settings"] | changes
        flags = ["--corpus","agriculture","--selection",base["selection"],"--run-id",run,"--phrases"]
        if not settings["sg"]:
            flags.append("--cbow")
        for k,v in settings.items():
            if k not in ("sg","hs"):
                flags += ["--"+k.replace("_","-"), str(v)]
        if not (root / run).exists():
            print("Starting", run, changes, flush=True)
            trainer.train(trainer.parse_args(flags), prepared=prepared)
        report = json.loads((root / run / "run.json").read_text())
        assert report["settings"] == settings
        for k in ("selection_digest","tokens_per_epoch","min_documents","vocabulary","phrases"):
            assert report[k] == base[k], k
        print(run,report["seconds"],flush=True)


if __name__ == "__main__":
    main()
