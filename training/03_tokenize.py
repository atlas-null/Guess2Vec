"""Benchmark English Wikipedia preprocessing without saving a second corpus."""
import argparse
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

clean = importlib.import_module("02_clean").clean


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


def tokenize(nlp, articles, workers, batch_size):
    """Yield article records with aligned sentence-level lemmas and POS tags."""
    docs = nlp.pipe((a["text"] for a in articles), batch_size=batch_size, n_process=workers)
    for article, doc in zip(articles, docs, strict=True):
        sentences = []
        for sentence in doc.sents:
            words = [(t.lemma_.lower(), t.pos_) for t in sentence if t.is_alpha]
            if words:
                sentences.append(words)
        yield {"id": article["id"], "title": article["title"],
               "sentences": sentences, "input_tokens": len(doc)}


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--groups", type=int, default=10, help="Row groups per shard")
    parser.add_argument("--rows", type=int, default=3, help="Articles per sampled group")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if min(args.workers, args.batch_size, args.groups, args.rows) < 1:
        parser.error("Counts must be positive")
    benchmark(args)
