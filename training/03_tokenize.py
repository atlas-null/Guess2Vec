"""Benchmark Wikipedia or persist selected IDs in shared Parquet checkpoints."""
import argparse
from collections import Counter
from pathlib import Path
from itertools import islice

import corpus
from config import CORPORA, TOKENIZED_DIR
import importlib
import json
import os
import random
from time import perf_counter

for variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[variable] = "1"

import pyarrow.parquet as pq
import spacy

from config import ORIGINAL_DIR, SEED, WIKIPEDIA_REVISION

cleaner = importlib.import_module("02_clean")
clean = cleaner.clean


def sample(groups, rows, seed):
    """Sample distinct row groups per shard, then random articles within each."""
    rng = random.Random(seed)
    articles = []
    population = 0
    for path in sorted(ORIGINAL_DIR.glob("*.parquet")):
        with pq.ParquetFile(path) as source:
            population += source.metadata.num_rows
            for index in rng.sample(range(source.num_row_groups), groups):
                group = source.read_row_group(index, columns=["id", "title", "text"])
                indices = rng.sample(range(len(group)), min(rows, len(group)))
                articles.extend(group.take(indices).to_pylist())
    if not articles:
        raise ValueError("No Wikipedia articles found")
    rng.shuffle(articles)
    return articles, population


def prepare(articles):
    for article in articles:
        yield {**article, "text": clean(article["text"])}


def acronym(token):
    # Keep lowercase homographs (e.g. grafting scions) independent.
    return token.is_alpha and len(token.text) >= 2 and token.text.isupper()


def protect(surface, value, bases):
    """Prefer attested bases over spaCy's fallback of just stripping s."""
    if not surface.endswith("s") or value != surface[:-1]:
        return value
    if value in bases:
        return value
    if surface.endswith("ies") and surface[:-3] + "y" in bases:
        return surface[:-3] + "y"
    if surface.endswith(("ses", "xes", "ches", "shes", "zes")) and surface[:-2] in bases:
        return surface[:-2]
    # Unknown technical words are safer intact than with an invented stem.
    return surface


def lemma(token, bases=()):
    value = token.lemma_.lower()
    # The English model can interpret "pest" as a superlative of "p".
    if len(value) <= 1 and len(token.text) > 2:
        value = token.lower_
    if getattr(token, "pos_", None) == "PROPN":
        return value + "_PROPN"
    return protect(token.lower_, value, bases)


def tokenize(nlp, articles, workers, batch_size):
    """Yield article records with aligned sentence-level lemmas and POS tags."""
    index = nlp.get_pipe("lemmatizer").lookups.get_table("lemma_index")
    bases = set(index["noun"]) | set(index["verb"])
    docs = nlp.pipe((a["text"] for a in articles), batch_size=batch_size, n_process=workers)
    for article, doc in zip(articles, docs, strict=True):
        sentences, surfaces, excluded = [], [], []
        for sentence in doc.sents:
            words, surface = [], []
            for t in sentence:
                if t.is_space:
                    continue
                if acronym(t):
                    excluded.append(t.text)
                elif t.is_alpha:
                    words.append((lemma(t, bases), t.pos_))
                    surface.append(t.lower_)
                    continue
                surface.append("")
            if words:
                sentences.append(words)
                # A blank entry marks a punctuation/number boundary for phrase mining.
                surfaces.append(surface)
        yield {"id": article["id"], "title": article["title"],
               "excluded_caps": excluded, "sentences": sentences, "surfaces": surfaces, "input_tokens": len(doc)}


def benchmark(args):
    start = perf_counter()
    articles, population = sample(args.groups, args.rows, args.seed)
    loaded = perf_counter()
    articles = list(prepare(articles))
    cleaned = perf_counter()
    nlp = spacy.load("en_core_web_sm", exclude=["ner", "parser"])
    nlp.add_pipe("sentencizer")
    ready = perf_counter()
    tokens = retained = sentences = 0
    for record in tokenize(nlp, articles, args.workers, args.batch_size):
        tokens += record["input_tokens"]
        sentences += len(record["sentences"])
        retained += sum(map(len, record["sentences"]))
    end = perf_counter()
    duration = end - ready
    print(json.dumps(dict(vars(args), revision=WIKIPEDIA_REVISION, spacy=spacy.__version__,
        model=nlp.meta["version"], articles=len(articles), population=population,
        input_tokens=tokens, retained_tokens=retained, sentences=sentences,
        sample_seconds=loaded-start, cleaning_seconds=cleaned-loaded,
        model_load_seconds=ready-cleaned, nlp_seconds=duration, total_seconds=end-start,
        input_tokens_per_second=tokens/duration, retained_tokens_per_second=retained/duration,
        articles_per_second=len(articles)/duration,
        projected_nlp_hours=population*duration/len(articles)/3600), indent=2))


def selected_articles(pending):
    for path in sorted(ORIGINAL_DIR.glob("*.parquet")):
        with pq.ParquetFile(path) as source:
            for index in range(source.num_row_groups):
                if not pending:
                    return
                ids = source.read_row_group(index, columns=["id"])["id"].to_pylist()
                matches = []
                for i, key in enumerate(ids):
                    if key in pending:
                        matches.append(i)
                        pending.remove(key)
                if matches:
                    group = source.read_row_group(index, columns=["id", "title", "text"])
                    yield from group.take(matches).to_pylist()


def process_batch(batch, nlp, args):
    records, accepted = [], []
    start = perf_counter()
    for article in prepare(batch):
        reason = cleaner.exclusion_reason(article["title"], article["text"], args.min_words)
        if reason:
            records.append(dict(id=article["id"], title=article["title"], reason=reason,
                                sentences=[], input_tokens=0))
        else:
            accepted.append(article)
    if hasattr(args, "timings"):
        args.timings["clean"] += perf_counter() - start
    start = perf_counter()
    if accepted:
        for record in tokenize(nlp, accepted, args.workers, args.batch_size):
            record["reason"] = None if record["sentences"] else "no_tokens"
            records.append(record)
    if hasattr(args, "timings"):
        args.timings["nlp"] += perf_counter() - start
    return records


def unsupported(manifest, nlp):
    """Find unattested stems using only this selection, independent of cache batches."""
    index = nlp.get_pipe("lemmatizer").lookups.get_table("lemma_index")
    known = set().union(*index.values())
    candidates = set()
    for row in corpus.rows(manifest, ["words", "surfaces"]):
        for words, surface in zip(row["words"], row["surfaces"], strict=True):
            known.update(surface)
            candidates.update(w for w in words if not w.endswith("_PROPN"))
    return sorted(candidates - known)


def summarize(manifest, output):
    totals, nouns, counts = Counter(), Counter(), Counter()
    for row in corpus.rows(manifest, ["words", "pos", "reason", "input_tokens"]):
        counts[row["reason"] or "kept"] += 1
        counts["input_tokens"] += row["input_tokens"]
        counts["sentences"] += len(row["words"])
        for words, tags in zip(row["words"], row["pos"], strict=True):
            totals.update(words)
            nouns.update(w for w, t in zip(words, tags, strict=True) if t == "NOUN")
    counts.update(tokens=totals.total(), vocabulary=len(totals))
    corpus.save_json(output / "pos_counts.json",
                     {w: dict(total=n, noun=nouns[w]) for w, n in totals.items()})
    manifest["counts"] = counts
    corpus.save_json(output / "manifest.json", manifest)
    print(json.dumps(counts))


def persist(args):
    start = perf_counter()
    args.timings = Counter()
    ids = sorted(set(args.ids.read_text().split()))
    if not ids or not all(key.isdecimal() for key in ids):
        raise ValueError("Supply whitespace-separated numeric Wikipedia IDs")
    nlp = spacy.load("en_core_web_sm", exclude=["ner", "parser"])
    nlp.add_pipe("sentencizer")
    args.timings["load"] = perf_counter() - start
    settings = dict(revision=WIKIPEDIA_REVISION, min_words=args.min_words,
                    spacy=spacy.__version__, model=nlp.meta["version"], format_version=6, proper_nouns="suffix_PROPN")
    folder = TOKENIZED_DIR / corpus.digest(settings)
    output = corpus.selection_dir(args.corpus, args.selection)
    output.mkdir(parents=True, exist_ok=True)
    folder.mkdir(parents=True, exist_ok=True)
    manifest = dict(corpus=args.corpus, selection=args.selection, ids=ids, settings=settings)
    request = output / "request.json"
    if request.exists() and json.loads(request.read_text()) != manifest:
        raise ValueError("Selection already exists with different IDs or settings. Choose a new name.")
    corpus.save_json(request, manifest)

    pending = set(ids)
    parts = []
    for path in sorted(folder.glob("*.parquet")):
        cached = pending.intersection(pq.read_table(path, columns=["id"])["id"].to_pylist())
        if cached:
            parts.append(path.name)
            pending.difference_update(cached)
    print(f"Reusing {len(ids)-len(pending)} of {len(ids)} IDs", flush=True)
    if getattr(args, "indexed", False):
        import sqlite3
        from offline_index import INDEX, read_articles
        db = sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)
        locations = []
        for key in pending:
            row = db.execute("SELECT shard,rg,pos FROM pages WHERE id=?", (key,)).fetchone()
            if row:
                locations.append(row)
        db.close()
        def indexed_articles():
            for article in read_articles(locations):
                pending.remove(article["id"])
                yield article
        articles = indexed_articles()
    else:
        articles = selected_articles(pending)
    while True:
        read = perf_counter()
        batch = list(islice(articles, args.checkpoint_size))
        args.timings["read"] += perf_counter() - read
        if not batch:
            break
        records = process_batch(batch, nlp, args)
        write = perf_counter()
        path = corpus.write_part(folder, records)
        args.timings["write"] += perf_counter() - write
        parts.append(path.name)
        print(f"{len(pending)} IDs remaining", flush=True)
    if pending:
        raise ValueError(f"{len(pending)} IDs absent from snapshot, e.g. {sorted(pending)[:5]}")
    manifest["parts"] = sorted(parts)
    stats = perf_counter()
    manifest["restore_surface"] = unsupported(manifest, nlp)
    summarize(manifest, output)
    args.timings["summarize"] = perf_counter() - stats
    args.timings["total"] = perf_counter() - start
    return dict(args.timings)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--indexed", action="store_true", help="Use the local title index for selected IDs")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--groups", type=int, default=10, help="Benchmark row groups per shard")
    parser.add_argument("--rows", type=int, default=3, help="Benchmark articles per group")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--ids", type=Path, help="Persist only these Wikipedia IDs")
    parser.add_argument("--selection", type=corpus.label)
    parser.add_argument("--corpus", choices=CORPORA)
    parser.add_argument("--min-words", type=int, default=100)
    parser.add_argument("--checkpoint-size", type=int, default=512)
    args = parser.parse_args()
    if min(args.workers, args.batch_size, args.groups, args.rows, args.checkpoint_size) < 1 or args.min_words < 0:
        parser.error("Counts must be positive and minimum words nonnegative")
    if any((args.ids, args.selection, args.corpus)):
        if not all((args.ids, args.selection, args.corpus)):
            parser.error("Persistence requires --ids, --selection and --corpus together")
        persist(args)
    else:
        benchmark(args)
