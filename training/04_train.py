"""Train a fresh Skip-gram or CBOW model from a completed token selection."""
import argparse
import json
import logging
import os
from tempfile import TemporaryDirectory
from pathlib import Path
from time import perf_counter

for variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[variable] = "1"

import gensim
from gensim.models import Word2Vec

import corpus
import evidence
from gensim.utils import RULE_DEFAULT, RULE_DISCARD
from config import CORPORA, MODEL_DIR, WORD2VEC_DEFAULTS


def build_vocabulary(model, sentences, manifest, dictionary, min_docs):
    trim = None
    if min_docs > 1:
        _, documents, _ = evidence.support(manifest, dictionary)

        def trim(word, count, min_count):
            return RULE_DEFAULT if documents[word] >= min_docs else RULE_DISCARD

    model.build_vocab(sentences, trim_rule=trim)


def train(args, *, prepared=None):
    source = corpus.selection_dir(args.corpus, args.selection) / "manifest.json"
    manifest = json.loads(source.read_text())
    if (manifest["corpus"], manifest["selection"]) != (args.corpus, args.selection):
        raise ValueError("Selection manifest does not match requested corpus")
    output = MODEL_DIR / args.corpus / corpus.label(args.run_id)
    if output.exists():
        raise FileExistsError(f"Choose another --run-id. Already exists: {output}")
    if not manifest["counts"].get("sentences"):
        raise ValueError("No sentences survived filtering")
    settings = {key: getattr(args, key) for key in WORD2VEC_DEFAULTS}
    default_count, min_docs = evidence.thresholds(manifest)
    settings["min_count"] = args.min_count or default_count
    settings.update(sg=int(not args.cbow), hs=0)
    start = perf_counter()
    sentences = corpus.Sentences(manifest)
    dictionary = None
    if args.phrases:
        from phrases import PhraseSentences
        dictionary = json.loads(source.with_name("phrases.json").read_text())
        sentences = PhraseSentences(manifest, dictionary)
    model = Word2Vec(**settings)
    if prepared is None:
        build_vocabulary(model, sentences, manifest, dictionary, min_docs)
    else:
        digest, sentences, documents = prepared
        if digest != corpus.digest([manifest, dictionary]):
            raise ValueError("Prepared sentences do not match the requested training set")
        model.build_vocab(sentences, trim_rule=lambda k, n, m:
                          RULE_DEFAULT if documents[k] >= min_docs else RULE_DISCARD)
    vocab_end = perf_counter()
    if len(model.wv) < 2:
        raise ValueError("Vocabulary too small. Add articles or reduce --min-count.")
    if not args.phrases and model.corpus_total_words != manifest["counts"]["tokens"]:
        raise ValueError("Stored token count differs from selection manifest")
    effective, raw = model.train(sentences, total_examples=model.corpus_count, epochs=args.epochs)
    train_end = perf_counter()
    if not effective:
        raise ValueError("No effective training words. Check frequency and subsampling settings.")
    report = dict(corpus=args.corpus, selection=args.selection, run_id=args.run_id,
                  selection_digest=corpus.digest(manifest), preprocessing=manifest["settings"],
                  counts=manifest["counts"], gensim=gensim.__version__, settings=settings,
                  min_documents=min_docs, phrases=args.phrases, tokens_per_epoch=model.corpus_total_words,
                  vocabulary=len(model.wv), effective_words=effective, raw_words=raw,
                  elapsed_seconds=perf_counter()-start)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        if dictionary is not None:
            corpus.save_json(Path(tmp) / "phrases.json", dictionary)
        model.save(str(Path(tmp) / "w2v.model"))
        report["seconds"] = dict(vocabulary=vocab_end-start, training=train_end-vocab_end,
                                 save=perf_counter()-train_end, total=perf_counter()-start)
        corpus.save_json(Path(tmp) / "run.json", report)
        Path(tmp).rename(output)
    print(f"Saved {len(model.wv):,} vectors in {output}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", choices=CORPORA, required=True)
    parser.add_argument("--selection", type=corpus.label, required=True)
    parser.add_argument("--run-id", type=corpus.label, required=True)
    parser.add_argument("--cbow", action="store_true", help="Use CBOW instead of Skip-gram")
    parser.add_argument("--phrases", action="store_true", help="Merge detected concepts before training")
    for key, default in WORD2VEC_DEFAULTS.items():
        if key == "min_count":
            parser.add_argument("--min-count", type=int, help="Default 10 for v6 agriculture, otherwise 5")
            continue
        parser.add_argument("--" + key.replace("_", "-"), type=type(default), default=default,
                            help=f"default: {default}")
    args = parser.parse_args(argv)
    for key in WORD2VEC_DEFAULTS:
        if key not in ("seed", "sample") and getattr(args, key) is not None and getattr(args, key) < 1:
            parser.error(f"{key} must be positive")
    if not 0 <= args.sample <= 1 or not 0 <= args.seed < 2**32:
        parser.error("Use a sampling threshold in [0,1] and an unsigned 32-bit seed")
    return args


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    train(parse_args())
