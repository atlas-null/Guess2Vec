"""Export game data from the hybrid-5.1 scoring bundle.

Usage (Python 3.11 with numpy and gensim 4.4.0):
    python -I export_game_data.py <hybrid_dir> <out_dir>
        [--min-uses 20] [--mystery-min-uses 100] [--exclude FILE]

<hybrid_dir>  the hybrid-5.1 bundle (meta.json, vectors/hub/offsets/columns/association .bin)
              with its model/ folder. Use counts and POS tags come from model/w2v.model and
              model/pos_counts.json, adding up every raw key model/key_sources.json lists for
              an exported key (fertilizer + fertiliser).

Scoring. hybrid-5.1 scores a guess x against two clues a, b:
    semantic = 0.5 * dot(x, normalize(a+b)) + 0.5 * min(dot(x,a), dot(x,b))
    context  = sqrt(association(a,x) * association(b,x))
    score    = 0.55 * (semantic - 0.10 * hub[x]) + 0.45 * context
The game has one mystery word m. With a = b = m this reduces exactly to
    score = 0.55 * (dot(x,m) - 0.10 * hub[x]) + 0.45 * association(m,x)
The game uses its own split, GAME_SEMANTIC / GAME_CONTEXT (65/35, leaning on meaning
similarity, which players can judge; 2026-12-23). The bundle check still uses the
bundle's 55/45 so it reproduces the handoff's expected top tens.

words.json also carries "zipf": each word's frequency in general English (wordfreq
Zipf scale, about 1 = rare to 7 = very common), so the game can prefer familiar words.
Scores are divided by the highest possible score, so the mystery word is 1.000 and
every guess is below it. They are precomputed per mystery word, as the bundle's
README recommends for static games.

Writes to <out_dir>:
    words.json   keys, labels, use counts, aliases -> index, spelling aliases, mystery indices
    vectors.bin  float32 little-endian unit vectors (direction on the graph, compass words)
    scores.bin   float32 little-endian, one row of normalized scores per mystery word,
                 rows in words.json "mystery" order, columns in key order
    meta.json    version, dimensions, counts, formula, rules
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from wordfreq import zipf_frequency
from gensim.models import Word2Vec

sys.path.insert(0, str(Path(__file__).resolve().parent))
from guess_vocab import NO_MERGE, GuessVocab

DATA_VERSION = 6
VERSION = "hybrid-5.1"
SEMANTIC, CONTEXT, HUB = 0.55, 0.45, 0.10  # the bundle's own weights (two-clue puzzles)
GAME_SEMANTIC, GAME_CONTEXT = 0.65, 0.35  # what the game data uses


def load_bundle(d: Path):
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    n, dims = len(meta["keys"]), meta["dimensions"]
    b = {
        "meta": meta,
        "X": np.fromfile(d / "vectors.bin", dtype="<f4").reshape(n, dims),
        "hub": np.fromfile(d / "hub.bin", dtype="<f4"),
        "offsets": np.fromfile(d / "offsets.bin", dtype="<u4"),
        "cols": np.fromfile(d / "columns.bin", dtype="<u2"),
        "assoc": np.fromfile(d / "association.bin", dtype="<f4"),
    }
    assert meta["version"] == VERSION and len(b["hub"]) == n and len(b["offsets"]) == n + 1
    assert b["offsets"][-1] == len(b["cols"]) == len(b["assoc"])
    return b


def context_row(b, i):
    row = np.zeros(len(b["hub"]), dtype=np.float64)
    lo, hi = b["offsets"][i], b["offsets"][i + 1]
    row[b["cols"][lo:hi]] = b["assoc"][lo:hi]
    return row


def check_against_bundle(b, bundle_dir: Path):
    """Reproduce the bundle's two-clue scorer and compare with its expected top tens."""
    keys, allowed = b["meta"]["keys"], np.array(b["meta"]["allowed"])
    ids = {k: i for i, k in enumerate(keys)}
    X, hub = b["X"].astype(np.float64), b["hub"].astype(np.float64)
    cases = json.loads((bundle_dir / "checks.json").read_text(encoding="utf-8"))
    for left, right, expected in cases:
        a, c = ids[left], ids[right]
        mid = X[a] + X[c]
        mid /= np.linalg.norm(mid)
        sa, sc = X @ X[a], X @ X[c]
        semantic = 0.5 * (X @ mid) + 0.5 * np.minimum(sa, sc)
        score = SEMANTIC * (semantic - HUB * hub) + CONTEXT * np.sqrt(context_row(b, a) * context_row(b, c))
        pool = allowed[(allowed != a) & (allowed != c)]
        top = pool[np.argsort(-score[pool], kind="stable")][:10]
        assert [keys[i] for i in top] == expected, (left, right)
    return len(cases)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hybrid", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--min-uses", type=int, default=20,
                    help="guessable words must appear at least this often")
    ap.add_argument("--mystery-min-uses", type=int, default=100)
    ap.add_argument("--exclude", type=Path,
                    default=Path(__file__).resolve().parent / "selection" / "game_exclude.txt",
                    help="file of keys judged not agriculture related, one per line")
    args = ap.parse_args()
    exclude = set()
    if args.exclude.exists():
        exclude = {ln.strip() for ln in args.exclude.read_text(encoding="utf-8").splitlines()
                   if ln.strip() and not ln.startswith("#")}

    b = load_bundle(args.hybrid)
    checked = check_against_bundle(b, args.hybrid)
    meta_in = b["meta"]
    all_keys = meta_in["keys"]
    ids = {k: i for i, k in enumerate(all_keys)}
    allowed = [all_keys[i] for i in meta_in["allowed"]]
    allowed_set = set(allowed)

    model_dir = args.hybrid / "model"
    wv = Word2Vec.load(str(model_dir / "w2v.model")).wv
    raw_pos = json.loads((model_dir / "pos_counts.json").read_text(encoding="utf-8"))
    sources = json.loads((model_dir / "key_sources.json").read_text(encoding="utf-8"))

    def raw_keys(k):
        return sources.get(k, [k])

    def count(k):
        return sum(int(wv.get_vecattr(r, "count")) for r in raw_keys(k) if r in wv)

    # POS counts per exported key, summed over its raw spellings
    pos = {}
    for k in all_keys:
        rows = [raw_pos[r] for r in raw_keys(k) if r in raw_pos]
        if rows:
            pos[k] = {"noun": sum(c["noun"] for c in rows), "total": sum(c["total"] for c in rows)}

    vocab = GuessVocab(allowed_set, pos, allowed=allowed_set)
    canonical = [k for k in allowed if vocab.canon(k) == k]
    common = [k for k in canonical if count(k) >= args.min_uses]
    keys = [k for k in common if k not in exclude]
    index = {k: i for i, k in enumerate(keys)}

    def label(k):
        return k.replace("_", " ")

    aliases = {}
    for k in keys:
        aliases[k] = index[k]
        aliases[label(k)] = index[k]
    for k in allowed:
        c = vocab.canon(k)
        if c is not None and c != k and c in index:
            aliases.setdefault(k, index[c])
            aliases.setdefault(label(k), index[c])

    uses = [count(k) for k in keys]

    def noun(k):
        c = pos.get(k)
        return bool(c and c["noun"] >= 0.7 * c["total"])

    mystery = [i for i, k in enumerate(keys)
               if "_" not in k and uses[i] >= args.mystery_min_uses and noun(k)]

    rows = np.array([ids[k] for k in keys])
    V = b["X"][rows].astype(np.float64)
    hub = b["hub"][rows].astype(np.float64)
    # Highest possible score: perfect similarity and association, lowest hub value.
    ceiling = GAME_SEMANTIC * (1 - HUB * hub.min()) + GAME_CONTEXT
    S = np.empty((len(mystery), len(keys)), dtype=np.float64)
    for r, m in enumerate(mystery):
        assoc = context_row(b, ids[keys[m]])[rows]
        S[r] = (GAME_SEMANTIC * (V @ V[m] - HUB * hub) + GAME_CONTEXT * assoc) / ceiling
        S[r, m] = 1.0  # the mystery word itself
    assert np.isfinite(S).all() and S.max() <= 1.0

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "vectors.bin").write_bytes(V.astype("<f4").tobytes())
    (args.out / "scores.bin").write_bytes(S.astype("<f4").tobytes())
    with open(args.out / "words.json", "w", encoding="utf-8") as fh:
        zipf = [round(zipf_frequency(label(k), "en"), 2) for k in keys]
        json.dump({"keys": keys, "labels": [label(k) for k in keys], "uses": uses, "zipf": zipf,
                   "aliases": aliases, "spelling": meta_in["aliases"], "mystery": mystery},
                  fh, separators=(",", ":"))
    meta = {
        "data_version": DATA_VERSION, "run_id": meta_in["version"], "dims": int(V.shape[1]),
        "count": len(keys), "mystery_count": len(mystery),
        "score": f"{VERSION} with one target, game split: {GAME_SEMANTIC}*(cos(x,m) - 0.10*hub[x]) + {GAME_CONTEXT}*association(m,x), "
                 "divided by the highest possible score; the mystery word is 1.0",
        "score_ceiling": ceiling,
        "direction": f"cosine of {VERSION} vectors, for graph direction and compass words only",
        "vector_format": "float32 little-endian, unit rows", "scores_format": "float32 little-endian, mystery x key",
        "rules": {"answer_pool": f"{VERSION} allowed answers", "min_uses": args.min_uses,
                  "counts_from": f"{VERSION} model (Gen 5.1, 1,500 articles), summed over key_sources spellings",
                  "excluded_not_agriculture": len(exclude & set(common)),
                  "mystery": f"single nouns (>= 70% noun in Gen 5.1 POS counts), >= {args.mystery_min_uses} uses",
                  "max_phrase_words": 2, "merge": "drop descriptive modifiers; -ing -> base word",
                  "no_merge": sorted(NO_MERGE)},
        "source": "English Wikipedia contributors, November 2023 snapshot (wikimedia/wikipedia 20231101.en), "
                  "revision b04c8d1ceb2f5cd4588862100d08de323dccfbaa",
    }
    (args.out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    missing = sum(1 for k in canonical if count(k) == 0)
    print(f"bundle check: {checked} expected top tens reproduced")
    print(f"{len(allowed)} allowed -> {len(canonical)} after merges/phrase limit; "
          f"{len(canonical) - len(common)} below {args.min_uses} uses ({missing} have no count); "
          f"{len(common) - len(keys)} not agriculture -> {len(keys)} words, {len(mystery)} mystery words")
    print(f"vectors {V.nbytes / 2 / 1e6:.1f} MB, scores {S.nbytes / 2 / 1e6:.1f} MB, ceiling {ceiling:.4f}")
    m = index.get("cow")
    if m is not None and m in mystery:
        r = mystery.index(m)
        top = np.argsort(-S[r])[1:9]
        print("cow:", ", ".join(f"{keys[i]} {S[r, i]:.3f}" for i in top))


if __name__ == "__main__":
    main()
