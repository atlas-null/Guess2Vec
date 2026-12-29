"""Compare vector coverage on identical discovery concepts and widen the title search."""
import json
import sqlite3

from gensim.models import Word2Vec
import corpus
import expand
import senses
import title_expansion
from config import MODEL_DIR
from offline_index import INDEX, BASELINE, normalize
from retrieve_candidates import SOURCE, OUT


def main():
    db = sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)
    members = json.loads((SOURCE / "members.json").read_text())
    stats = json.loads((SOURCE / "concepts.json").read_text())
    prior = json.loads((SOURCE / "review.json").read_text())
    names = [normalize(r["title"]) for r in expand.seeds(db).values()]
    baseline = json.loads(BASELINE.read_text())
    report = {}
    for run in ("gen4.1", "gen4.2", "pos-gen004-phrases"):
        vectors = Word2Vec.load(str(MODEL_DIR / "agriculture" / run / "w2v.model")).wv
        sources = {}
        short = expand.shortlist(stats, members, baseline, vectors, names, 2000, sources)
        report[run] = dict(terms=len(sources), embedded=sum(t.replace(" ", "_") in vectors for t in sources),
                           exact_pages=len(short), known_exact_hits=sum(k in short and r["discovery"]=="exact"
                           and r["status"]=="proposed" for k,r in prior.items()))
    print(report, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    corpus.save_json(OUT / "model_coverage.json", report)
    exact = expand.shortlist(stats, members, baseline, vectors, names, len(stats))
    manifest = json.loads((corpus.selection_dir("agriculture", SOURCE.name) / "manifest.json").read_text())
    windows = senses.contexts(manifest, sources.keys() | {r["term"] for r in exact.values()})
    related = title_expansion.discover(db, sources, windows, exact, members, expand.DOMAIN, limit=18000)
    fresh = {k:v for k,v in {**exact, **related}.items() if k not in prior}
    print(len(exact), len(related), len(fresh), flush=True)
    corpus.save_json(OUT / "new_titles.json", fresh)


if __name__ == "__main__":
    main()
