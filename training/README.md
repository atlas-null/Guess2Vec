# Guess2Vec training notes

**Current stage — choosing the training articles.** We downloaded and verified English Wikipedia, built the cleaner and measured tokenization speed. We have yet to select the training articles, save a tokenized corpus or train either game model.

We want to answer a question about gameplay. When the clues are agricultural terms, does a small model trained on agriculture suggest better guesses than a larger model trained across many subjects? We'll train two independent Word2Vec models and compare them on the same examples.

This page records what we've tried and what we plan to do next. The [pipeline guide](../PIPELINE.md) covers the longer path from Wikipedia to playable puzzles.

## What works today

| Component | What it does |
|---|---|
| [Environment check](check_environment.py) | Tests the pinned Python environment offline, including a tiny Word2Vec example. |
| [Downloader](01_download.py) | Checks space, resumes partial downloads and verifies file hashes, columns and article counts. |
| [Cleaner](02_clean.py) | Cleans prose and offers optional article filters with exclusion counts. |
| [Tokenizer](03_tokenize.py) | Samples the archive, processes articles in memory and reports timing. |
| Scripts 04–09 | Placeholders for training, evaluation, vocabulary selection, projection, puzzles and export. |

### What we downloaded

We keep one local copy of the [November 2023 English Wikipedia snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.en). Its 41 compressed Parquet files contain **6,407,814 articles in 11.63 GB**. Each record has an ID, title, URL and article text. The local manifest at `data/wikipedia/metadata/snapshot.json` records the revision, checksums and attribution.

We downloaded the whole snapshot so we can change our selections offline. **We plan to process only selected articles.** The project budget is 40 GB, including Python, the archive, processed data, models and temporary files.

### How an article becomes training data

1. PyArrow reads compressed data in batches. The benchmark samples across all 41 files.
2. The cleaner removes URLs, citation markers and trailing sections such as References. It keeps readable link labels and paragraph breaks.
3. For training, the optional filter flags empty pages, disambiguation pages, lists, indexes, timelines and short articles. The speed benchmark skips this filter.
4. spaCy splits the prose into sentences, identifies each word's part of speech and reduces words to their base forms. For example, “Farmers grow crops.” becomes `farmer grow crop`.
5. The tokenizer keeps the article ID, title and sentence boundaries. Each alphabetic token carries its lowercase base form and grammatical tag. Proper nouns and rare words remain available for later decisions.

Verbs and adjectives help Word2Vec learn which words occur in similar contexts. We'll use noun counts later to decide which words players can guess.

## What we measured

### Cleaning

We tried two minimum lengths on the same 1,230 articles. Both settings flagged 62 disambiguation pages and 23 lists or indexes.

| Minimum length | Short articles removed | Articles kept | Words kept |
|---|---:|---:|---:|
| 50 words | 192 | 953 | 523,498 |
| 100 words | 358 | 787 | 511,324 |

We chose **100 words** as the configurable starting point. Raising the threshold removed 166 more articles while losing about 2.3% of the words. We'll review short agriculture articles separately to see whether that rule loses useful specialist terms.

### Tokenization

The initial benchmark used an Intel Core i5-10310U with four cores and eight logical CPUs. We sampled three articles from each of ten randomly selected row groups per file, using seed 42. All runs processed 1,230 articles, 723,738 input tokens and 556,542 retained words.

| Workers | Input tokens per second | NLP time | Total benchmark time |
|---:|---:|---:|---:|
| 1 | 12,518 | 57.8 s | 63.7 s |
| 2 | 19,550 | 37.0 s | 42.5 s |
| 4 | 29,801 | 24.3 s | 29.7 s |
| 8 | 33,959 | 21.3 s | 27.1 s |

Four workers reached about 88% of the best throughput. Start with four for everyday use and try eight for unattended runs. These are short measurements from before the cleaner gained trailing-section removal. Total time includes sampling, cleaning and model loading. Writing a processed archive and training Word2Vec have yet to be measured.

## Proposed training runs

Counts are cumulative targets **after cleaning**. We'll reuse processed articles as each sample grows and train fresh models to compare corpus sizes fairly.

| Stage | Agriculture | General | What we'll check |
|---|---:|---:|---|
| Smoke test | 1,000 | 1,000 | Can the pipeline produce and reload a model? |
| Pilot | 5,000 | 50,000 | Do familiar words have sensible neighbors? |
| Intermediate | 15,000 | 150,000 | How do model settings affect vocabulary and associations? |
| Game candidate | 30,000–50,000 | 300,000 | Do the models produce intuitive, varied puzzles? |

Agriculture targets depend on how many relevant articles we find. We'll stop at the available set if it's smaller. We'll consider expanding the general sample to 500,000–1,000,000 only if evaluation shows a reason to do so.

For the pilot, we'll start with Skip-gram, 150 dimensions, a context window of five, a minimum frequency of five and ten passes over the corpus. Record actual token counts alongside article counts because article lengths vary.

## Next decisions

- **Article selection.** Start with Wikipedia's Agriculture category. Review subcategories, biographies, places and companies. Deduplicate IDs and record any missing from the snapshot. Sample general articles across subjects, including agriculture.
- **Names and rare words.** Compare keeping, replacing or dropping proper nouns. Check how frequency thresholds affect specialist vocabulary.
- **Reusable storage.** Write compressed tokenized batches keyed by article ID. Keep separate membership lists for each model so shared articles only need processing once. Measure disk use and test restart recovery before scaling up.
- **Evaluation.** Choose common test words and puzzle examples before tuning. Compare both models on vocabulary coverage, nearest neighbors and plausible guesses between clues.

## Reproduce the checks

Follow the [Python setup instructions](../README.md#2-python-environment-data-pipeline), then run these commands from the repository root.

```bash
cd training
source .venv/bin/activate
python check_environment.py
python -m unittest discover -s tests
```

To obtain or verify the local snapshot, run `python 01_download.py` from the same directory. This contacts Hugging Face and downloads up to 11.63 GB. Once the files are present, the benchmark runs offline.

```bash
python 03_tokenize.py --workers 4
```

The benchmark prints JSON. The original reports are local under `data/wikipedia/metadata/benchmark-*.json`. Git ignores the virtual environment, datasets and models. Keep future measurements in this guide with the sample size, settings and decision they informed.
