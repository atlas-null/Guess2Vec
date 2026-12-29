"""Compare the 150d and 200d COCO runs on their full, identical vocabulary."""
from compare_coco import compare, load
from benchmark_general import evaluate, records
from config import MODEL_DIR
from general_scores import BLENDS, trainer
import corpus
import numpy as np
from association_storage import load as load_npz

BASE = MODEL_DIR / "general/general-gen000-coco"
NEW = BASE.with_name(BASE.name+"-200")


def verify():
    a,b = [load(folder/"run.json") for folder in (BASE, NEW)]
    for key in ("selection_digest","min_documents","phrases","vocabulary","tokens_per_epoch","gensim"):
        if a[key] != b[key]:
            raise ValueError(key)
    if a["settings"]["vector_size"] != 150 or b["settings"] != dict(a["settings"],vector_size=200):
        raise ValueError("Different training parameters")
    for name in ("phrases.json","scores/keys.json","scores/anchors.json"):
        if load(BASE/name) != load(NEW/name):
            raise ValueError(name)
    for unit in ("sentence","paragraph"):
        old,new = [load_npz(folder/"scores"/(unit+".npz")) for folder in (BASE,NEW)]
        if (old != new).nnz:
            raise ValueError("Association mismatch: "+unit)


def semantic(folder, dimensions):
    wv = trainer.Word2Vec.load(str(folder/"w2v.model")).wv
    if wv.vector_size != dimensions or wv.index_to_key != load(folder/"scores/keys.json"):
        raise ValueError("Unexpected model")
    names = load(folder/"scores/anchors.json")
    vectors = wv.get_normed_vectors()
    ids = wv.key_to_index
    cosine = vectors[[ids[k] for k in names]] @ vectors.T
    stats,_ = evaluate(records("key"),cosine,ids,{k:i for i,k in enumerate(names)})
    probes = ["dog","hot_dog","bat","bank","mouse","turkey","turkey_PROPN","fish","coffee"]
    return dict(raw_cosine=stats,neighbors={k:[w for w,_ in wv.most_similar(k,topn=6)] for k in probes},
                model_bytes=(folder/"w2v.model").stat().st_size,
                fit_seconds=load(folder/"run.json")["seconds"]["training"],
                scores_seconds=load(folder/"scores/report.json")["seconds"])


if __name__ == "__main__":
    verify()
    result = {blend:compare(blend, BASE/"scores", NEW/"scores", ("d150","d200"))
              for blend in BLENDS}
    result["d150"] = semantic(BASE,150)
    result["d200"] = semantic(NEW,200)
    corpus.save_json(NEW/"scores/dimensions.json",result)
    print(result["baseline"])
