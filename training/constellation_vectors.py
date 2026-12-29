"""Verify trained models and project hub-adjusted similarity into the game pool."""
import json
import numpy as np
from gensim.models import Word2Vec
from constellation_context import BUNDLE, OUT
from config import EXPORT_DIR, MODEL_DIR
from train_constellation import RUNS


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = json.loads((BUNDLE / "meta.json").read_text())
    game = json.loads((EXPORT_DIR / "words.json").read_text())
    sources = json.loads((BUNDLE / "model/key_sources.json").read_text())
    keys = meta["keys"]
    raw = [k if k in sources[k] else sources[k][0] for k in keys]
    index = {k:i for i,k in enumerate(keys)}
    rows = [index[k] for k in game["keys"]]
    for name in ["gen5.1", *RUNS]:
        folder = MODEL_DIR / "agriculture" / name
        model = Word2Vec.load(str(folder / "w2v.model"))
        wv = model.wv
        report = json.loads((folder / "run.json").read_text())
        if name == "gen5.1":
            original = report
            freq = {k:wv.get_vecattr(k,"count") for k in wv.index_to_key}
        assert report["settings"] == original["settings"] | RUNS.get(name,{})
        assert report["selection_digest"] == original["selection_digest"]
        assert freq == {k:wv.get_vecattr(k,"count") for k in wv.index_to_key}
        assert np.isfinite(wv.vectors).all()
        X = wv.get_normed_vectors()[[wv.key_to_index[k] for k in raw]]
        hub = (X @ X[meta["allowed"]].mean(axis=0))[rows]
        V = X[rows].astype(float)
        semantic = V[game["mystery"]] @ V.T - .1*hub.astype(float)
        semantic.astype("<f8").tofile(OUT / (name+".bin"))
        print(name,model.sg,model.window,model.sample,model.epochs,len(wv),report["seconds"]["training"])


if __name__ == "__main__":
    main()
