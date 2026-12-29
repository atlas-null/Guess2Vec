# Guess2Vec — Training and Data Pipeline Handoff

> **Historical implementation plan.** For current work read the [next chat checklist](training/NEXT_CHAT.md) and [General 0 plan](training/GENERAL.md) first.

**Purpose:** Developer-facing implementation plan for the offline Python pipeline, and onboarding context for a coding agent working in the existing Guess2Vec repository. This supplements `README.md` and `PIPELINE.md`; read both and inspect the current tree before editing. The repository may have progressed since this handoff was written (2026-12-21). Preserve existing compatible work and coordinate schema changes with the frontend developer.

## 1. Project goal and decisions

Guess2Vec is a static browser word-guessing game: a round shows two related bound words, and the player guesses a word that is semantically between them. Word2Vec learns relationships offline; the website uses exported vectors and coordinates to score and display guesses, not to train or run a Python model. Three.js/Vite and GitHub Pages remain the intended frontend/deployment stack. No backend or model-serving API is needed.

**Decisions for this phase:**

- Train and compare **two independent Word2Vec models**, not two subsets of one fitted embedding: `agriculture` (specialized) and `general` (a larger, broad-topic corpus).
- Agriculture: collect all eligible articles in the relevant agriculture category graph, including subcategories and relevant linked articles; deduplicate, document scope, and exclude unrelated branches. “All” means all articles within the declared traversal scope, not unrestricted recursive traversal of arbitrary Wikipedia links.
- General: use regular English Wikipedia across many topics, with a substantially larger final training corpus. Include familiar subjects (animals, food, tools, nature, science, engineering, sports, arts, transport, agriculture, etc.). Avoid relying solely on an unrepresentative prefix of the dump.
- Use Gensim Skip-gram with negative sampling; retain full sentence context during training, filter nouns only when building game vocabularies. This resolves the misleading noun-only diagram in the README in favor of the detailed pipeline.
- Keep the original model and intermediate corpora local, and export only the data the frontend needs. **Use little-endian float32**, not int8 quantization for V1. No `.env` file is required for the model or public data.
- Initially use PCA to approximately 50 dimensions for scoring and KMeans, UMAP to 3D for display. Compare compression quality; increase dimensionality if needed. Do not score using 3D coordinates.
- Do not start an expensive full run until smoke tests and a smaller pilot have passed. The human developer controls large downloads and training runs.

## 2. Suggested repository structure

Use existing scripts/paths where present; the following follows the planned repository stages. New CLI options and per-corpus folders are proposals designed to keep experiments independent.

```text
Guess2Vec/
  README.md
  PIPELINE.md
  training/
    requirements.txt
    config.py
    01_download.py
    02_clean.py
    03_tokenize.py
    04_train.py
    05_evaluate.py
    06_vocab.py
    07_reduce_cluster_project.py
    08_puzzles.py
    09_export.py
    tests/                 # small offline fixtures/tests
    benchmarks/            # curated association and puzzle test sets; commit
    data/                  # ignored
      agriculture/{raw,clean,tokens,vocab,puzzles}/
      general/{raw,clean,tokens,vocab,puzzles}/
    models/                # ignored
      agriculture/<run-id>/
      general/<run-id>/
  web/
    public/data/            # commit validated game assets only
      agriculture/
      general/
```

Use a shared configuration for dataset identity, corpus mode, limits, seeds, worker count, model hyperparameters, vocabulary thresholds, PCA/UMAP parameters, cluster count, puzzle selection and export paths. Prefer explicit CLI flags such as `--corpus agriculture|general`, `--limit N`, `--run-id`, `--seed`, `--workers`, and `--force` (exact interface can follow existing code). Paths should resolve relative to the repository/training directory, not the invoking shell's arbitrary working directory. Put checkpoints and manifests under each run; tokenization can be reused by several training runs. Prevent accidental overwriting or mixing of the two models.

Add/extend `.gitignore` at repo root:

```gitignore
training/data/
training/models/
training/.venv/
__pycache__/
node_modules/
web/dist/
```

Commit scripts, dependency specifications, config defaults, tests, curated benchmark data, and validated browser assets. Do not commit Wikipedia dumps, raw or cleaned articles, intermediate token corpora, Gensim `.model`/`.kv` files or their `.npy` sidecars, serialized PCA/UMAP objects, caches, or virtual environments. Keep local backups of full model artifacts (including sidecars). Share a model separately if a collaborator actually needs to continue training; frontend development needs only web assets. Retain dataset source/revision, article IDs/URLs and attribution/license information in manifests and applicable release documentation.

## 3. Data acquisition (Step 1)

### 3.1 Agriculture corpus — MediaWiki Action API

Root: [Category:Agriculture](https://en.wikipedia.org/wiki/Category:Agriculture). API endpoint: `https://en.wikipedia.org/w/api.php`.

Enumerate articles and subcategories using `list=categorymembers`:

```text
GET /w/api.php
  action=query
  format=json
  formatversion=2
  list=categorymembers
  cmtitle=Category:Agriculture
  cmnamespace=0|14
  cmtype=page|subcat
  cmprop=ids|title|type
  cmlimit=max
  maxlag=5
```

Read `query.categorymembers`. Namespace 0 is article content, namespace 14 is categories. If the response contains `continue`, pass **all** returned continuation parameters into the next request. Continue even if a page of results is empty. Let the HTTP library encode parameters.

Implement a breadth-first traversal with a visited-category set and a deduplicated article-ID set. Store each article's title, ID, discovery categories, depth and source. Start with the root and permit curated branches such as crops, plant agriculture, animal husbandry, soils, agronomy, horticulture, pests, irrigation, composting, farm tools and machinery. Inspect the category inventory before initiating full download. Categories are a graph: cycles, overlaps, geography-only pages, biographies, organizations, lists and unexpected topics are common. Avoid unbounded traversal. For the pilot, use depth 2–3; for the full corpus, expand approved relevant branches until exhausted, recording exclusions/depth limits. Preserve relevant scientific and technical material even if its article names are specialized.

**Linked articles:** Category membership and hyperlinks are different things. For relevant seed articles, optionally enumerate outgoing internal links through `action=query&prop=links&pageids=<id>&plnamespace=0&pllimit=max&format=json&formatversion=2`, following `continue` (including `plcontinue`). Resolve returned titles to canonical article IDs, then deduplicate against the category inventory. Limit link expansion to one hop from approved seeds initially. Only accept links with a defensible agricultural relationship (e.g. overlapping approved categories, curated seed list, or reviewed keyword/title rules); never recursively follow every hyperlink. Record whether a page came from a category or link, and report admitted/rejected link counts. Keep link expansion configurable and independently auditable.

**Retrieve the article text:**

1. Preferred for the first comparison: use the same pinned Hugging Face Wikipedia dump for both corpora if practical. Collect page IDs via the category API, then stream/filter the snapshot by article `id` (normalize types) or use a locally cached/indexed snapshot. This avoids per-page text retrieval and gives consistent text cleaning. Live category IDs may not exist in an older dump; log missing IDs, redirects and coverage, and do not silently substitute unrelated pages. If coverage is inadequate, acquire a newer compatible snapshot or use the live retrieval route below and record the mismatch.
2. Direct API alternative: query `prop=extracts|info|revisions`, `pageids=...`, `explaintext=1`, `inprop=url`, `rvprop=ids|timestamp`, `rvlimit=1`, `format=json`, `formatversion=2`. Do not set `exintro` if full article text is intended. Check TextExtracts' current batch limits; fetch full text conservatively (or use dumps for bulk downloads). Validate nonempty prose and handle missing pages gracefully. For exact revision reproducibility, use a pinned snapshot or retrieve the recorded revision instead of assuming that a future live extract is identical.

Use a descriptive User-Agent, e.g. `Guess2VecCorpus/0.1 (https://github.com/atlas-null/Guess2Vec)`, serial requests, timeouts, caching, checkpointed traversal, conservative throttling, backoff for 429/503 and MediaWiki `maxlag`, and honor Retry-After. No credential is normally needed for public read requests. For bulk text, prefer dumps over repeated individual API requests.

Wikipedia's root agriculture category had roughly 104 directly listed pages and 50 subcategories when inspected; its project assessment tracked about 14,929 entries including non-articles. These are evidence of a sizeable topic graph, **not** a count of usable training articles. Measure actual unique articles and retained tokens. If too small, expand explicitly into adjacent approved topics (botany, soil science, livestock, food production) and document the expanded definition, rather than padding with duplicates or unrelated pages.

### 3.2 General corpus — broad Wikipedia sample

Use [wikimedia/wikipedia](https://huggingface.co/datasets/wikimedia/wikipedia), English configuration (e.g. `20231101.en`, pinned to a dataset revision). The expected fields are `id`, `url`, `title`, `text`; it has no category field. The example snapshot contains approximately 6.4 million English articles and 11.6 GB of stored Parquet data. Verify available configurations and versions; do not depend on a moving `latest` reference.

```python
from datasets import load_dataset

stream = load_dataset(
    "wikimedia/wikipedia", "20231101.en",
    split="train", streaming=True,
).shuffle(seed=42, buffer_size=10_000)
```

Use a reproducible sample from across shards; streaming buffer shuffle is approximate, not a uniform shuffle of the entire corpus. For a more representative final sample, stratify across the dataset/shards (or use a deterministic hash of stable article IDs and stream a full pass). If needed, supplement with topic-balanced sets selected through the same category API. Record quotas/selection policy and deduplicate by article ID. Include agriculture in the general corpus as a normal topic; do not artificially remove it merely to make the specialized model look better.

Save the same JSONL format for both modes: one object per article with at least `id`, `title`, `text`; also keep `url`, source/snapshot or revision data, and discovery provenance where available. Keep a separate manifest with requested and actual counts, configuration, elapsed time, failures and data source. Stage output: `data/<corpus>/raw/articles.jsonl`.

## 4. Cleaning and tokenization (Steps 2–3)

- Clean text, remove disambiguation/index/list pages, very short stubs (initially ~100 words or 500 characters), references/URL remnants and unwanted trailing sections. Keep sentence boundaries; do not concatenate unrelated articles. Track exclusion reasons, duplicate counts and retained words/tokens. Save cleaned JSONL.
- Use spaCy `en_core_web_sm`; disable parser and NER, retain POS tagger, attribute ruler and lemmatizer; add a sentence splitter (e.g. `sentencizer` if absent). Use `nlp.pipe` in batches. Chunk oversized articles at paragraph boundaries to stay within spaCy limits. Benchmark workers rather than assuming maximum processes is optimal, particularly on the laptop.
- Lowercase lemmas, skip punctuation, digits and nonalphabetic tokens. Retain verbs/adjectives/function words for context; use frequency subsampling during Word2Vec training. Replace proper nouns with `<propn>` as planned, but never allow the placeholder as a playable word. Record total and common-noun occurrences per lemma. Consider testing removal vs placeholder later if the placeholder overwhelms the contexts; do not alter preprocessing differently for the two baseline models.
- Output `data/<corpus>/tokens/sentences.txt` (one space-separated sentence per line) and `pos_counts.json` (example: `{"tractor":{"total":150,"noun":145}}`). Store total sentence/token counts, number of unique lemmas, and frequency histogram. Avoid caching everything in RAM; use streaming reads/writes. Reuse the corpus between hyperparameter experiments.

Example: `Farmers harvested their crops.` → `farmer harvest their crop`. Filtering to just nouns would remove the useful verb context.

## 5. Training workflow and gates (Step 4)

Install Python 3.11/3.12 in a venv, Gensim, spaCy, datasets, NumPy, scikit-learn, umap-learn, requests, optional NLTK/WordNet. Pin working dependency versions after testing and record Python version. `python -m spacy download en_core_web_sm`. Gensim's standard implementation is CPU-based; no CUDA dependency is necessary. Configure logging and record timings.

| Stage | Agriculture | General | Pass criteria |
|---|---|---|---|
| Offline fixture | A few tiny sample articles | Same fixture | Parser, continuation mocks, deduplication, output paths and schema tests pass |
| Smoke test | Up to ~100–1,000 discovered articles | ~1,000 English articles | All stages through export execute on a small but usable vocabulary; no quality claim yet |
| Pilot | Several thousand eligible articles, or all if fewer | ~50,000 general articles | Relevant nearest neighbors, viable vocabulary, useful puzzles, measured runtime |
| Full run | All eligible deduplicated articles within reviewed scope | ~300,000–1,000,000 articles initially; grow as justified | Evaluation gates reviewed, sufficient common nouns, stable exports |

Use smaller configurable vocabulary/cluster/PCA thresholds for smoke tests so they don't demand 20,000 words from tiny corpora. Fail clearly when a corpus is too small instead of creating nonsense artifacts. Estimate time/disk from measured tokens and throughput; do not automatically launch full downloads/training. No exact training corpus sizes or runtime are guaranteed.

Train on tokenized sentences using Gensim `LineSentence` or `corpus_file`, both repeatable across epochs. Save both the complete model (`w2v.model`, resume training) and lookup-only vectors (`w2v.kv`, evaluation/export). They can have companion `.npy` files; keep together.

| Hyperparameter | Initial controlled comparison | Notes |
|---|---|---|
| `vector_size` | 150 for both | Test 100 and 300 on agriculture; 300 is likely candidate for general full model |
| `sg` | 1 | Skip-gram |
| `window` | 5 | Compare 8/10 for broader conceptual associations |
| `min_count` | 5 or 10 (same across baseline comparison) | Rare words can produce noisy embeddings |
| `negative` | 5–10 | Negative samples |
| `sample` | 1e-4 | Subsample frequent words; 1e-5 is an experiment |
| `epochs` | 5–10 | Start 10 for pilot; use same baseline for both |
| `workers` | Configurable | CPU threads; use 1 for strict reproducibility tests |
| `seed` | 42 | Record seed, software versions, and Python hash seed |

```python
from gensim.models import Word2Vec
from gensim.models.word2vec import LineSentence

model = Word2Vec(
    sentences=LineSentence(str(corpus_path)),
    vector_size=150, window=5, min_count=5,
    sg=1, negative=5, sample=1e-4,
    epochs=10, workers=workers, seed=42,
)
model.save(str(model_dir / "w2v.model"))
model.wv.save(str(model_dir / "w2v.kv"))
```

Start with identical baseline hyperparameters to isolate corpus effects. Compare the practical full models even if the general corpus is much larger, but run an additional token-matched general subset comparison and keep dimensions/settings identical if possible to isolate specialization from data scale. A fixed seed with multithreaded Gensim does not guarantee bit-identical outputs. Save run config, corpus hash, package versions, vocabulary count, training duration and model size.

## 6. Test whether word associations actually work (Step 5)

The central evaluation is **cosine nearest neighbors and relevance of associations**, not classification accuracy. Word2Vec learns from contextual occurrence patterns; numbers are not explicit semantic attributes. A specialized model may distinguish agricultural uses of ambiguous terms, but it can also omit words or overfit narrow terminology. All expected examples below are hypotheses, not actual model outputs.

```python
from gensim.models import KeyedVectors

wv = KeyedVectors.load(str(model_dir / "w2v.kv"))
print(wv.most_similar("tractor", topn=10))
print(wv.similarity("tractor", "plow"))
print(wv.similarity("tractor", "guitar"))
```

Create committed benchmark fixtures (JSON/CSV) with positive and unrelated controls, ensuring the words are compatible with the preprocessing. Freeze the benchmark before tuning; use separate held-out human-reviewed examples if repeatedly optimizing parameters.

| Probe | Expected related words (examples) | Unrelated control examples |
|---|---|---|
| tractor | plow, harvester, tillage, machinery | violin, planet |
| wheat | barley, grain, cereal, crop | keyboard, elevator |
| soil | compost, clay, fertilizer | piano, laptop |
| irrigation | water, sprinkler, drainage | guitar, airplane |
| cattle | livestock, herd, cow | camera, violin |
| plant | crop, seed, root (specialized sense) | factory is an alternate sense, not universally unrelated |
| field | pasture, acre, farm (specialized sense) | physics/sport are alternate senses |
| guitar | violin, bass, instrument | fertilizer, tractor |
| ocean | sea, river, water | screwdriver, wheat |
| bicycle | wheel, vehicle, motorcycle | compost, piano |
| apple | fruit, pear, orchard | engine, keyboard |

For each model:

1. Report probe and expected-word vocabulary coverage (out-of-vocabulary words explicitly; do not treat as zero similarity). Show top 10 neighbors, cosine similarities, occurrence counts, and human judgments of useful vs odd/unrelated neighbors. Report expected-neighbor hits/recall@10 with an explicit denominator; these lists are not exhaustive ground truth.
2. For positive/negative pairs or triplets, check whether related pairs score above unrelated controls; summarize pairwise win rate on covered examples. Use identical covered probes for direct comparison and show coverage separately to avoid rewarding narrow vocabularies. Separate agricultural and general probe groups.
3. Probe ambiguous terms (`plant`, `field`, `stock`, `culture`) and document whether agricultural meanings rise in nearest-neighbor rankings. Do not assume all alternate senses are errors.
4. Evaluate repeated runs or held-out probes if tuning. Log noisy neighbors, rare-word effects, and cases where models fail. A few classic analogies can supplement but are not project success criteria.
5. Evaluate **puzzle usefulness** using hand-curated pairs and plausible intermediary nominations (see below). Save rank/percentile of expected answers and show top-scoring alternatives. Score only available candidates and exclude endpoints. Have a human review sample outputs before proceeding.

Save per-model `eval_report.txt` and structured metrics JSON, plus a combined comparison table (corpus size, vocabulary, coverage, neighbor quality, triplet accuracy, puzzle metrics, runtime). An agriculture model that produces better agricultural associations but worse general coverage is a useful result, not a failure. Compare intrinsic 300/150D vectors before PCA, then compare game representation vs original.

## 7. Build playable data (Steps 6–11)

Follow `PIPELINE.md`; keep everything per corpus/model.

- **Vocabulary:** filter to mostly common nouns (noun/total >= 0.7 initially), letters only, minimum length 3, blocklist inappropriate terms, optionally check WordNet. Frequency alone is not a playability guarantee. Inspect samples manually; favor recognizable nouns. Target 2,000–5,000 bound words and 15,000–20,000 guesses for general, including all bounds in guesses. Agriculture may need a smaller vocabulary; never fill with poor words merely to meet a target. Assign stable, deterministic ordering within a version.
- **PCA:** L2-normalize original vectors, fit PCA on all accepted guess vectors, transform, L2-normalize again. Start with 50 components; reduce for smoke tests. Compare original vs reduced cosine nearest-neighbor overlap and puzzle ranks. If quality drops materially, compare 64, 100 or full dimensions. PCA can distort similarity, not automatically improve it.
- **KMeans:** cluster normalized reduced bound vectors, fixed random seed and several initializations, initially 50–100 for 5,000 bounds. Adjust to vocabulary size and inspect cluster themes/sizes. Do not expect cluster IDs to mean the same thing across models.
- **UMAP:** fit to bound vectors using cosine metric, 3 dimensions, `n_neighbors=15–50`, `min_dist=0.05–0.3`, fixed seed. Precompute coordinates for ALL guess words using the fitted UMAP transform (reuse exact fitted bound positions for bounds). Apply the same centering/scaling transformation to all coordinates, ideally one uniform scale so aspect ratios are preserved. Keep the transform local; the static browser does not run Python. Evaluate 3D trustworthiness and top-10 neighbor overlap against PCA-to-3D; choose based on actual quality, not an assumption that UMAP always wins.
- **Puzzles:** generate pairs from the same cluster with moderate cosine similarity (initial 0.25–0.6), sufficient 3D separation, and multiple useful intermediate candidates. Exclude both bounds from valid answers. The numeric similarity band and candidate count thresholds are tunable; domain-specific distributions may differ. Human-review a representative sample and record rejected pairs/reasons. Include agriculture and general puzzle evaluation separately.

### Scoring proposal for evaluation and frontend coordination

For normalized scoring vectors `a`, `b`, `g`, define `m = normalize(a + b)` (reject degenerate pairs). Baseline: midpoint cosine `dot(g,m)`. Also test the combined rule:

```text
s_a = dot(g, a)
s_b = dot(g, b)
score = alpha * dot(g, m) + (1 - alpha) * min(s_a, s_b)
```

Start `alpha=0.5` as an experiment. It penalizes guesses close to only one endpoint. Compare both rules against human judgments before committing a final scoring rule with the frontend. Convert to a rank/percentile within the available guess vocabulary (define handling of ties and endpoints consistently with frontend). Scores must be calculated in the reduced semantic space and not in UMAP 3D.

Illustrative puzzle test fixtures: tractor/wheat → harvester, farm, machinery (review whether the nouns are valid answers); wheat/barley → grain, cereal; guitar/piano → instrument, keyboard; car/bicycle → vehicle, wheel; ocean/river → water, estuary. Allow good answers not on the manually listed set. If a pair has no convincing intermediates, don't ship it. Word2Vec encodes associations rather than an objective notion of semantic betweenness.

## 8. Frontend data contract (Step 12)

The following is a **proposed V1 contract** based on the documented five files and the agreed float32 decision. Confirm against existing frontend code before implementing breaking changes. Prefer `web/public/data/general/` and `web/public/data/agriculture/` for two independently loadable worlds. If the frontend presently expects `web/public/data/` directly, coordinate a migration or use the current agreed layout; don't silently break it. Load a complete, matching version of one corpus at a time.

### `guesses.json`

Ordered array of objects (position is precomputed for all guesses):

```json
[
  {"word": "tractor", "position": [2.43, -1.67, 4.12]},
  {"word": "wheat", "position": [5.21, -0.82, 3.12]},
  {"word": "harvester", "position": [3.50, -1.13, 3.60]}
]
```

Array index is the exact row index in `vectors.bin`. Words are unique normalized lowercase lemmas, and every bound exists in this array. Coordinates are illustrative only; round to 2–3 decimals if desired. If the frontend already agreed to a word-only array, coordinate the positions representation (e.g. separate file) rather than assuming this extension is compatible.

### `bounds.json`

```json
[
  {"word": "tractor", "guessIndex": 0, "position": [2.43, -1.67, 4.12], "cluster": 7},
  {"word": "wheat", "guessIndex": 1, "position": [5.21, -0.82, 3.12], "cluster": 7}
]
```

`guessIndex` is essential: a bound's array index is not generally its vector row. It must point to the matching guess word and identical plotted coordinate. Cluster is a nonnegative integer within this model only.

### `pairs.json`

Array of pairs of zero-based **bound indices**, not guess indices (example references both bounds above):

```json
[[0, 1]]
```

### `vectors.bin` — actual numeric embeddings used by the game

Flat, contiguous, row-major, little-endian IEEE-754 float32 values. No header, JSON serialization, quantization, dimensions or separators in the binary file. Row `i` belongs to `guesses[i]`. With `D` components, row `i` starts at float index `i * D`, byte offset `i * D * 4`. Each row must have unit L2 norm within tolerance, all values finite. Export with NumPy:

```python
import numpy as np

np.asarray(scoring_vectors, dtype='<f4', order='C').tofile(output / 'vectors.bin')
```

20,000 guesses × 50 components × 4 bytes = **4,000,000 bytes (~4 MB)** plus JSON files. Even 100 dimensions is only 8 MB. Avoid int8 until there is a demonstrated need; float32 avoids dequantization and unnecessary rounding errors while bringing up the frontend. This is not the same format as Gensim's model or original word2vec `.bin` export.

### `meta.json`

Illustrative example; generate counts and parameters from the actual run. Here counts describe the three sample guesses and two sample bounds; production counts depend on corpus.

```json
{
  "schemaVersion": 1,
  "dataVersion": "general-v1",
  "corpus": "general",
  "vectorDimensions": 50,
  "vectorFormat": "float32",
  "byteOrder": "little-endian",
  "normalized": true,
  "guessCount": 3,
  "boundCount": 2,
  "pairCount": 1,
  "coordinateDimensions": 3,
  "scoring": {"method": "midpoint"}
}
```

`schemaVersion` is for compatibility; bump `dataVersion` whenever a model or export changes. Record training provenance separately in a manifest (dataset version, source, corpus stats, hyperparameters, attribution and checksums). If combined scoring wins, change `scoring` to `{"method":"combined","alpha":0.5}` with frontend agreement. The frontend must consume metadata, not hardcode dimensions or vocabulary sizes. No secrets or private data in these assets. Static games inherently expose the data to players; do not promise server-enforced hidden answers.

### Browser reading example

Use Vite's base path for GitHub Pages assets; the frontend must choose a single corpus directory. Typical browsers use little-endian numeric arrays; the explicit byte-order reader below is portable.

```javascript
const base = `${import.meta.env.BASE_URL}data/general/`;
const meta = await fetch(`${base}meta.json`).then(r => r.json());
const guesses = await fetch(`${base}guesses.json`).then(r => r.json());
const buf = await fetch(`${base}vectors.bin`).then(r => r.arrayBuffer());
const D = meta.vectorDimensions;
if (buf.byteLength !== meta.guessCount * D * 4 || guesses.length !== meta.guessCount) {
  throw new Error('Inconsistent Guess2Vec export');
}
const view = new DataView(buf);
const vectors = new Float32Array(meta.guessCount * D);
for (let i = 0; i < vectors.length; i++) vectors[i] = view.getFloat32(i * 4, true);
const guessIndex = new Map(guesses.map((g, i) => [g.word, i]));
const getVector = i => vectors.subarray(i * D, (i + 1) * D);
```

For production, handle failed fetches, validate schema/format/version and all indices, and provide a stable fallback/error state. Normalize guesses using the same word policy; simple singularization will not cover every lemma (e.g. mice → mouse). Consider an explicit alias map later with frontend agreement. The frontend developer can use a tiny synthetic fixture following this schema immediately, before any full training run.

### Export acceptance tests

- Validate JSON types/counts, unique words, all bounds included in guesses, matching coordinates, cluster labels and zero-based pair references; reject self-pairs.
- `vectors.bin` size exactly `guessCount * vectorDimensions * 4`; load back with NumPy `<f4` and verify rows align with word indices, are finite, near unit length and match pre-export vectors within float32 tolerance.
- Compare the same test puzzle scores in Python and JavaScript (within numeric tolerance); verify metadata, per-corpus paths, and Vite base path. Do not publish partial/mixed versions; stage exports and promote only when all files validate.
- Record artifact size and separate corpus data versions. Commit only the chosen validated browser assets, not trained model files. Do not overwrite existing frontend assets without agreement.

## 9. What Codex should implement first

1. Inspect repository docs and actual code, reconcile existing naming/requirements, then create or extend `training/config.py`, dependency file and `.gitignore`. Do not modify frontend implementation unnecessarily.
2. Implement data ingestion for both modes with continuation, caching, provenance and limits; unit-test category/link traversal with mocked responses and local fixture. Implement cleaning/tokenization with shared output formats.
3. Implement model training and evaluation, including curated benchmark fixtures, OOV handling and reports. Run offline tests, then (with the human controlling internet use/full runs) small end-to-end smoke tests for both corpora. Make failures and throughput visible.
4. Implement vocabulary, reduction, projections, puzzle selection and float32 export; test round trips with a small fixture. Share the proposed contract with the frontend developer and resolve any conflicts before committing real game assets.
5. Run pilots and inspect association/puzzle reports. Expand/download/train full datasets only after review. Compare full model and compressed representations; choose settings and scoring based on results rather than demonstrating cherry-picked examples.

**Important:** this handoff is a plan, not evidence of completed scripts, tested API calls, trained embeddings, or measured association quality. Make incremental commits and tests when working in the actual repo; never claim results from a run that wasn't performed.

## References

- Existing project: [Guess2Vec](https://github.com/atlas-null/Guess2Vec), [PIPELINE.md](https://github.com/atlas-null/Guess2Vec/blob/main/PIPELINE.md), [README.md](https://github.com/atlas-null/Guess2Vec/blob/main/README.md)
- [MediaWiki Categorymembers](https://www.mediawiki.org/wiki/API:Categorymembers), [Links](https://www.mediawiki.org/wiki/API:Links), [Continuation](https://www.mediawiki.org/wiki/API:Continue), [TextExtracts](https://www.mediawiki.org/wiki/Extension:TextExtracts), [API etiquette](https://www.mediawiki.org/wiki/API:Etiquette), [Access policy](https://www.mediawiki.org/wiki/Wikimedia_APIs/Access_policy)
- [Wikipedia Agriculture category](https://en.wikipedia.org/wiki/Category:Agriculture), [WikiProject Agriculture assessment](https://en.wikipedia.org/wiki/Wikipedia:WikiProject_Agriculture/Assessment), [Wikimedia dumps](https://dumps.wikimedia.org/)
- [Hugging Face Wikipedia dataset](https://huggingface.co/datasets/wikimedia/wikipedia), [English snapshot files](https://huggingface.co/datasets/wikimedia/wikipedia/tree/main/20231101.en)
- [Gensim Word2Vec](https://radimrehurek.com/gensim/models/word2vec.html), [KeyedVectors](https://radimrehurek.com/gensim/models/keyedvectors.html), [spaCy processing pipelines](https://spacy.io/usage/processing-pipelines)
