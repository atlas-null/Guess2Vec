# Pipeline Guide: From Wikipedia to a Playable Game

This guide walks through every stage of the project in order: the Python data pipeline (run locally) through to the static website on GitHub Pages. Each step lists its **goal**, **inputs**, **outputs**, **key settings** and a **check** to confirm it worked before you move on.

> See `README.md` for prerequisites (Git, Python 3.11, Node.js LTS).

---

## Overview

| # | Step | Tool | Output |
|---|---|---|---|
| 0 | Environment setup | venv, pip, npm | Working Python and Node environments |
| 1 | Acquire English Wikipedia | Hugging Face Hub, offline SQLite index | Shared original Parquet files and article IDs |
| 2 | Clean and filter articles | Python | In-memory batches and exclusion counts |
| 3 | Tokenize, tag and lemmatize | spaCy, PyArrow | Shared compressed Parquet and per-corpus POS counts |
| 4 | Train word2vec (with phrases) | gensim | `models/<corpus>/<run-id>/w2v.model` |
| 5 | Evaluate vectors | gensim | Nearest-neighbor report |
| 6 | Build vocabularies | Python (+ optional NLTK WordNet) | `data/vocab/bounds.txt`, `data/vocab/guesses.txt` |
| 7 | Reduce dimensions (optional) | scikit-learn PCA | Scoring vectors (150D reference, or a validated reduction) |
| 8 | Cluster | scikit-learn KMeans | Cluster label per bound key |
| 9 | Project to 3D | umap-learn | x, y, z per bound key (display only) |
| 10 | Check projection quality | scikit-learn | Trustworthiness / neighbor-overlap scores |
| 11 | Generate and review puzzle pairs | Python | Review sheet, then `data/puzzles/pairs.json` |
| 12 | Export for the web | Python | Files in `static/data/` |
| 13 | Build the website | SvelteKit + Three.js | Playable local site |
| 14 | Deploy | GitHub Actions + Pages | Live site |

Scripts 01–04 support downloading, preprocessing and training from an explicit ID list. See the [training guide](training/README.md) for commands. Agriculture selection runs offline through `expand.py`. Steps 5 onward are planned. Cleaning and tokenization share a streaming pass.

> **Current model:** **hybrid-5.1**, a scoring bundle at `training/models/agriculture/hybrid-5.1/` (git-ignored). It holds normalized Gen 5.1 vectors (150 dimensions, 10,318 keys, 6,155 allowed answers, spelling aliases), hub values and a sentence-association matrix from 130,635 sentences of 1,500 agriculture articles, a dependency-free `scorer.mjs` and `check.mjs`, and a `model/` folder (Gensim model, POS counts, key sources). It supersedes hybrid-4.1 and the Gen 4 preview formula below. `training/export_game_data.py` turns it into the game data in `static/data/`, reading use counts and POS tags from its `model/` folder.

```
training/
├── config.py            # All shared settings (paths, sizes, seeds)
├── 01_download.py
├── 02_clean.py
├── 03_tokenize.py
├── 04_train.py
├── 05_evaluate.py       # Placeholder
├── 06_vocab.py          # Placeholder
├── 07_reduce_cluster_project.py   # Steps 7–10, placeholder
├── 08_puzzles.py        # Placeholder
├── 09_export.py         # Placeholder
├── offline_index.py     # Local SQLite title index
├── expand.py            # Agriculture generations (selection + phrase training)
└── phrases.py, senses.py, title_expansion.py, agriculture_categories.py
```

> **Reproducibility rule:** every random step (shuffling, KMeans, UMAP, word2vec) uses a fixed seed from `config.py`, so all collaborators get the same results from the same settings.

---

## Step 0: Environment setup

Follow the [README setup instructions](README.md#2-python-environment-data-pipeline). All training paths below are relative to `training/`. The environment uses CPython 3.11 and the exact versions in `requirements.txt`, including the English spaCy model. Run `python -m pip check` and `python check_environment.py` after installation or dependency changes. The offline check imports UMAP and the acquisition libraries, processes two sentences, round-trips compressed Parquet in memory, trains a tiny Word2Vec model and runs PCA.

For puzzle work on the handoff model alone, `gensim==4.4.0` and `numpy==2.4.6` are enough.

## Step 1: Acquire one shared English Wikipedia snapshot

Use [wikimedia/wikipedia, 20231101.en](https://huggingface.co/datasets/wikimedia/wikipedia/tree/main/20231101.en). Pin the repository revision before acquisition. Record the revision, source URLs, attribution, license, checksums and selection settings in `data/wikipedia/metadata/`.

1. Start with a 1,000-article smoke test and a representative 50,000-article general pilot across shards. Measure bytes per article, throughput and peak disk usage before scaling up.
2. After review, download the 41 original Parquet shards once into `data/wikipedia/original/`. Resume interrupted transfers and avoid a second full dataset cache.
3. Build the local title index with `offline_index.py`. Run `expand.py 0` for 100 agricultural seeds and review the proposal before advancing. See [offline expansion](training/README.md#offline-agriculture-expansion).
4. Sample general articles across shards using a stable seeded hash of article ID. Include agriculture naturally. Start with 300,000–1,000,000 general articles after the pilot and expand based on evaluation.
5. Store selection IDs, provenance and counts under `data/<corpus>/` for `agriculture` and `general`. Train each model independently.

**Storage target** is 40 GB total, including the environment, models, metadata and temporary files. Allow 11.63 GB for the source and provisionally 4–7 GB for compressed tokens. Measure the actual cost including noun tags during the pilot. Stop before exceeding the budget. Keep only original and tokenized article archives. Stream raw and cleaned records in batches.

---

## Step 2: Clean and filter articles

**Goal:** Remove low-value pages that add noise but little context.

**Process:** Skip any article that is:
- **Too short.** Under 100 words (`--min-words 100`).
- **A disambiguation page.** Text contains "may refer to" in the first lines.
- **A list page.** Title starts with "List of", "Lists of", "Timeline of" or "Index of".

Then normalize the text that remains:
- Remove leftover markup, URLs and reference markers like `[1]`.
- Collapse repeated whitespace and blank lines.
- Drop trailing sections such as "See also", "References" and "External links" if they are present.

**Output** goes directly to step 3 in memory. Record exclusions by reason.

**Check:** Log how many articles were kept vs. dropped for each reason. Expect to drop a noticeable share, but not most of them.

---

## Step 3: Tokenize, tag and lemmatize (spaCy)

**Goal:** Turn articles into clean sentences for training, and count how often each word is used as a noun.

**Important:** Keep full sentences. Verbs, adjectives and other words are the *context* word2vec learns meaning from. Filtering to nouns happens later, in Step 6.

**Process:**
1. Load `en_core_web_sm` with **only the components you need**. Disable `ner` and `parser`, and keep the tagger, attribute ruler, lemmatizer and a sentence splitter (`senter` or a `sentencizer`). This makes spaCy several times faster.
2. Process articles in **batches** with `nlp.pipe`, using several processes if your machine has the cores.
3. For each token:
   - Skip punctuation, numbers, whitespace and tokens with no letters.
   - Use the **lowercased lemma** (`cats` → `cat`).
   - Keep the POS tag and surface form. Tokens tagged `PROPN` (names, places, brands) get a `_PROPN` suffix at training time, so `turkey` and `turkey_PROPN` learn separate vectors.
4. Group tokens by sentence within each article.
5. While processing, keep counts per lemma: total occurrences and how many times it was tagged `NOUN`.

**Outputs:**
- Write Zstandard-compressed Parquet shards under `data/wikipedia/tokenized/` keyed by article ID. Retain sentence boundaries, surface forms and the POS tag per token so each selection can regenerate counts. Record preprocessing settings and model versions.
- `data/<corpus>/tokens/<selection>/pos_counts.json`: `{ "cattle": {"total": 1520, "noun": 1498}, ... }`. Counts are per single lemma and are taken **before phrase merging**.

**Check:**
- Inspect several decoded sentences. They should be readable, lowercased, lemmatized sentences with names preserved.
- In `pos_counts.json`, a word like `cattle` should be mostly `noun`, and `crop` or `run` mixed.

> **Time warning:** this is the slowest step. Test on 1,000 articles first and time it, then estimate the full run.

---

## Step 4: Train word2vec (gensim)

**Goal:** Learn a vector for every word and phrase that appears often enough.

**Process:**
1. Use a restartable iterable that scans tokenized Parquet batches for selected article IDs and yields one list of tokens per sentence on each pass.
2. **Phrase merging** (`--phrases`, enabled automatically by `expand.py`): detect contiguous two- or three-word noun phrases ending in a common noun, and join the longest matches with underscores (e.g. `crop_rotation`) before Word2Vec applies its frequency cutoff. See [how a phrase earns a vector](training/README.md#how-a-phrase-earns-a-vector).
3. Train a fresh `Word2Vec` model for every run.
4. Save the full model and its sidecars under `models/<corpus>/<run-id>/`. Generate separate KeyedVectors only when needed.

**Settings (used for Generation 4):**

| Setting | Value | Why |
|---|---|---|
| `vector_size` | 150 | Pilot baseline |
| `window` | 5 | Words on each side used as context |
| `min_count` | 5 | Ignore rare words with unreliable vectors |
| `sg` | 1 (skip-gram) | Better for less frequent words and smaller corpora |
| `negative` | 5 | Negative sampling, standard |
| `sample` | 1e-4 | Downsamples very common words like "the" |
| `epochs` | 10 | More passes help smaller corpora |
| `workers` | 4 | Parallel training |
| `seed` | 42 | Use one worker and a fixed Python hash seed for more repeatable runs |

**Outputs:** `models/<corpus>/<run-id>/w2v.model`, `run.json` (settings, counts, timings, selection digest) and, for phrase runs, `phrases.json` (detected phrase lemmas → observed spellings, including candidates below the training cutoff).

**Model keys** come in three forms, and they must stay distinct everywhere downstream:

| Form | Example | Meaning |
|---|---|---|
| Single lemma | `turkey` | Common word |
| Phrase | `crop_rotation`, `domestic_turkey` | Underscore-joined noun phrase |
| Proper noun | `turkey_PROPN` | Name, place or brand |

**Check:** The vocabulary size is printed and is in a sensible range. Generation 4 has 17,833 keys from 1,000 articles. Larger corpora should reach tens of thousands to a few hundred thousand.

---

## Step 5: Evaluate the vectors

**Goal:** Confirm the vectors capture meaning *before* building the game on them.

**Process:**
1. Pick 20–30 test keys across the corpus's topics. For agriculture: livestock, crops, soil, tools, food products. Include a few phrases.
2. Print the top 10 nearest neighbors for each.
3. Score a few fixed clue pairs with the Step 11 scoring rule and record the top 10 guesses.
4. Save the results to a text report for comparison between runs.

**What good looks like (Generation 4):**
- `hay` + `cattle` → `pasture`, `roughage` lead.
- `cow` + `milk` → `dairy_farm`, `milking` near the top.
- Known weak spot: `tractor` + `wheat` ranks `bloodline` above `reaper`. A high score is not automatically a good answer.

**If results look noisy:**
- Add more articles (Step 1).
- Increase `epochs`.
- Raise `min_count`.

Rerun Steps 4–5 after each change and compare reports against the **same reviewed examples**. A larger vocabulary on its own doesn't show that gameplay improved.

**Output:** `models/eval_report.txt`

---

## Step 6: Build the vocabularies

**Goal:** Produce two key lists, following Wordle's approach of a curated answer list and a bigger accepted-guess list.

**Filters:**
1. It is a key in the word2vec model (`key in wv`). Word2Vec cannot score an unknown key.
2. **Proper nouns** (`_PROPN` keys) are excluded by default. Reviewed ones may be added back with an explicit sense label, e.g. "Turkey (country)".
3. **Phrases** (keys containing `_` without the `_PROPN` suffix) are playable by default. `pos_counts.json` predates phrase merging, so the noun-ratio filter doesn't apply to them.
4. **Single words** must be **mostly a common noun**: `noun ≥ 0.7 × total` in `pos_counts.json` (a starting point; tune this).
5. Single words contain only letters and are 3 or more characters long.
6. It is not on a **blocklist** (profanity, slurs and anything else unsuitable for a game). Use a public profanity list plus your own additions.
7. *(Optional, single words)* It is a noun in **NLTK WordNet**. This catches typos, fragments and foreign words.

**Keys, labels and aliases:** keep the exact model key separate from what the player sees and types.
- **Display label:** underscores become spaces (`crop_rotation` → "crop rotation"). Use the observed spellings in `phrases.json` where they read better.
- **Input aliases:** typed forms that map to a key (plurals, spaced phrases). Build them offline.
- Never lowercase away the `_PROPN` suffix, and never merge two keys that share a display label.

**Lists:**

| List | Size | Rule |
|---|---|---|
| `bounds.txt` | Hand-picked to start, then 2,000–5,000 for later generations | Familiar, frequent keys passing all filters |
| `guesses.txt` | Every playable key (Generation 4 has at most 17,833 keys in total), then 15,000–20,000 for later generations | All keys passing the filters, including every bound |

**Outputs:** `data/vocab/bounds.txt`, `data/vocab/guesses.txt`

**Check:** Skim 100 random keys from each list. Bounds should all be words a typical player knows. Remove anything odd and add it to the blocklist. Review spelling and POS-tagging errors before showing any key to players.

---

## Step 7: Reduce dimensions (optional PCA)

**Goal:** Decide which vectors the game scores with. The **original 150 dimensions are the reference**. A reduction is only adopted if it keeps the rankings, because it shrinks the browser download and speeds up UMAP.

**Process:**
1. Take the vectors for **all guess keys** (which include the bounds).
2. **Normalize** each vector to unit length, so cosine similarity becomes a simple dot product (`wv.get_normed_vectors()`).
3. *(Optional)* **Fit PCA** to fewer components (e.g. 50–100) with a fixed seed, then normalize again.
4. Record the **explained variance** to see how much information was kept.

**Output (in memory or saved as `.npy`):** one unit vector per guess key, called the **scoring vectors** in the steps below.

**Check:** For the fixed pairs and test keys from Step 5, the top-10 guesses and nearest neighbors from the reduced vectors should closely match the 150D rankings. If they don't, raise the component count or keep 150D.

---

## Step 8: Cluster (KMeans)

**Goal:** Group related bound keys to help find candidate puzzle pairs.

**Process:**
1. Run **KMeans** on the scoring vectors of the **bound keys only**.
2. Pick k so clusters average about 50–100 keys. Use a small k while the bound list is short.
3. Use a fixed seed and several initializations (`n_init`).

**Output:** A cluster label per bound key.

**Check:**
- Print 15 random keys from 10 random clusters. Each cluster should have a clear theme (livestock, grains, soil, tools…).
- Too broad → increase k. Too fragmented or tiny → decrease k.
- Look at cluster sizes and avoid clusters with only a few keys.

---

## Step 9: Project to 3D (UMAP)

**Goal:** Place bound keys in 3D so related keys sit near each other. These coordinates are **for display only** and are never used for scoring.

**Process:**
1. Fit **UMAP** on the scoring vectors of the **bound keys**.
2. Save the fitted UMAP model (e.g. with Python's `pickle`), so guess keys can be placed later with UMAP's `transform` if needed.
3. Center and scale the coordinates to a fixed range, e.g. −10 to 10 on each axis, so the frontend camera setup is predictable.

**Recommended starting settings:**

| Setting | Value | Effect |
|---|---|---|
| `n_components` | 3 | 3D output |
| `metric` | `cosine` | Matches how word2vec similarity works |
| `n_neighbors` | 15–50 | Higher = better arrangement between clusters (important for a "between" game) |
| `min_dist` | 0.05–0.3 | Lower = tighter clusters |
| `random_state` | fixed | Reproducibility |

**Optional:** also compute 3D positions for all guess keys with `transform`, so any guess can be shown in the plot without extra work in the browser.

**Output:** x, y, z per bound key (and optionally per guess key).

---

## Step 10: Check projection quality

**Goal:** Measure how faithfully 3D represents the relationships in the scoring vectors, and compare settings with numbers instead of guesswork.

**Metrics:**
1. **Trustworthiness** (`sklearn.manifold.trustworthiness`): 0–1, higher is better. It measures whether 3D neighbors really are neighbors in the scoring space.
2. **Neighbor overlap:** for a sample of keys, the share of each key's 10 nearest scoring-space neighbors that are also among its 10 nearest in 3D.

**Process:** Run Steps 9–10 for a small grid of settings (a few `n_neighbors` × `min_dist` values, plus PCA-to-3D as a baseline). Record the scores in a table and keep the best.

**Output:** `models/projection_report.txt`

**Check:** UMAP should clearly beat the PCA-to-3D baseline on both metrics.

---

## Step 11: Generate and review puzzle pairs

**Goal:** Build the pool of puzzles. Each puzzle is a pair of distinct bound keys (the clues) with several recognizable, defensible answers.

### Scoring rule (shared by Python and the browser)

**Current (hybrid-5.1):** for unit clue vectors `a`, `b` and candidate `x`,

```
semantic = 0.5 · (x · normalize(a + b)) + 0.5 · min(x · a, x · b)
context  = sqrt(association(a, x) · association(b, x))
score    = 0.55 · (semantic − 0.10 · hub[x]) + 0.45 · context
```

`hub[x]` is the candidate's mean cosine to all allowed answers, which penalizes words that are close to everything. `association` measures how often two terms share sentences beyond chance. The bundle's `scorer.mjs` implements this, and `check.mjs` verifies 60 expected top tens. The mystery-word game has one target `m`; with `a = b = m` the formula reduces exactly to `0.55 · (x · m − 0.10 · hub[x]) + 0.45 · association(m, x)`. (hybrid-4.1 used 0.65 and 0.35.)

**Game split:** `export_game_data.py` writes the game's `scores.bin` with **0.65 / 0.35** instead (`GAME_SEMANTIC`, `GAME_CONTEXT`), leaning on meaning. The 0.55 / 0.45 weights are still used to verify the bundle's 60 top tens. This weakens "goes with" links (fish → water), so the split is under review. See [GAME.md](GAME.md) §3–4.

**Earlier (Gen 4 preview):** with unit vectors `a`, `b` for the clues and `g` for a guess:

```
midpoint = (a + b) / |a + b|        # reject the pair if |a + b| < 1e-6
score    = 0.5 · (g · midpoint) + 0.5 · min(g · a, g · b)
```

The midpoint term rewards closeness to the pair. The minimum term rewards a real connection to the weaker clue. The equal weighting and the 70% noun cutoff are starting points. Compare against the midpoint term alone, and ask a human which ranking feels fair. `preview.py` in the Gen 4 package implements this rule on the 150D vectors.

### First deliverable: a review sheet

Before generating a large bank, produce a review sheet of **20 candidate pairs with the top 10 guesses for each**. Include unfamiliar terms and bad matches so the review shows where the model fails. Agree on a few good rounds first.

**Process:**
1. Start with familiar clues such as `hay`, `cattle`, `cow`, `milk`, `wheat`, `bread`, `soil`, `water`, `flower` and `honey`. Check membership with `key in wv`. Use `itertools.combinations` to avoid reversed duplicates. For larger sets, use `wv.most_similar` or shared clusters (Step 8) to find partners, and sample different similarity ranges.
2. **Before looking at results**, nominate plausible guesses for a few pairs. Record their ranks as well as the top 10. A missing answer and a poorly ranked answer are different problems.
3. Exclude the clues themselves, their aliases, trivial inflections and obvious spelling variants from answers. Review compounds that contain either clue (e.g. `dairy_farm` for `cow` + `milk`).
4. Reject near-synonymous clues, pairs with nothing sensible between them, and pairs whose top answers make sense for only one clue. Optionally require a minimum 3D distance so the clues aren't on top of each other in the plot.
5. Shuffle with a fixed seed. *(If doing a daily puzzle)* keep a curated, ordered list.

**Output:** the review sheet, then `data/puzzles/pairs.json` for accepted pairs. Save reviewer notes and the scoring version. Each review row records: both clue keys, guess key, rank, score, both clue similarities and the reviewer's decision.

**Check:** Most accepted pairs should feel like fair, interesting puzzles to a person who didn't build them.

---

## Step 12: Export for the web

**Goal:** Write the files the browser loads at startup. Build them offline. **Python code and model files never go in `static/`.**

**Files (in `static/data/`):**

| File | Contents | Notes |
|---|---|---|
| `guesses.json` | One stable, ordered list of accepted keys, each with display label and input aliases. Index = row in `vectors.bin`. Optionally rounded x, y, z | Rebuild indices after any filtering |
| `vectors.bin` | Unit scoring vectors, one row per guess key in `guesses.json` order, as **little-endian float32** | Byte length must equal guess count × dimensions × 4 |
| `bounds.json` | For each bound: key, display label, `guessIndex` (its row in `vectors.bin`), x, y, z, cluster | Round coordinates to 2–3 decimals |
| `pairs.json` | Puzzle pairs, each two distinct **bound indices** | A bound index is never a vector row. Go through `guessIndex` |
| `meta.json` | Run ID (e.g. `hybrid-5.1`), vocabulary version, score formula, dimensions, counts, data version | Version and ship all assets together |

**Size:** float32 costs 600 bytes per key at 150D. For example, 10,000 keys come to about 6 MB before GitHub Pages' compression. Lower precision (e.g. 8-bit) or PCA can shrink this, but only after rankings are checked against the float32 150D reference.

**Process:**
1. Write all files.
2. Print each file's size.

**Check:**
- Load the files back in Python. Confirm that a few keys have the same coordinates and vectors as in memory, and check the `vectors.bin` byte length.
- Confirm that Python and browser scores agree for fixed examples, including **one phrase, one rejected endpoint (clue word) and one unknown guess**.

> Exported data files **are committed** to the repo (the site needs them). Raw data and models are not.

---

## Step 13: Build the website (SvelteKit + Three.js)

**Goal:** An interactive 3D game that runs entirely in the browser.

### 13a. Project setup

The SvelteKit project already exists at the repository root, with `three` installed. To run it:

```bash
npm install
npm run dev
```

Pages live in `src/routes/`, and files the browser downloads as-is go in `static/`. Three.js code needs the browser, so create the renderer inside `onMount` (it doesn't run during prerendering) and dispose of it in the cleanup function `onMount` returns.

### 13b. Load data
- On startup, fetch everything in `static/data/`. Build each URL with `asset('/data/meta.json')` from `$app/paths`, so it includes the GitHub Pages base path.
- Read `vectors.bin` into a `Float32Array` (little-endian), using the dimension count in `meta.json`.
- Build a lookup from key and every input alias → guess index.
- Show a loading indicator while files download.

### 13c. 3D scene
- **Scene, camera and renderer:** a perspective camera placed to see the full coordinate range.
- **OrbitControls** (included with Three.js) for rotating, zooming and panning.
- **Points:** draw all bound keys efficiently as a single `Points` object or an `InstancedMesh`, not one object per key. Color points by cluster, and dim or fade the ones outside the active cluster.
- **Labels:** show display labels only for the two clues, the guess and nearby neighbors. Thousands of labels would clutter the scene and slow it down. Use `CSS2DRenderer` (included with Three.js) or sprites.
- **Hover/click:** raycast to show a key's label when the pointer is over it.
- **Resize handling:** update the camera and renderer when the window resizes.

### 13d. Game loop

> The home page now runs **Constellation** instead (see [GAME.md](GAME.md)). The game logic is in `src/lib/constellation.ts`. Each answer position is computed per axis as score(+ end) − score(− end), scaled by the 90th percentile and clamped. The loop below is the original two-clue design, kept for the mystery-word prototype.

1. Pick a puzzle pair: random, or by date for a daily mode.
2. Highlight both clues, draw a line between them and move the camera to frame them.
3. Player types a guess:
   - Normalize the input: trim, lowercase and collapse spaces. Then look it up against keys and input aliases. Multi-word input such as "crop rotation" maps to `crop_rotation`.
   - Never strip or lowercase the `_PROPN` suffix, and never silently merge keys that share a display label.
   - If it's not in the guess list → "Unknown word" message. No penalty.
   - If it's one of the clues or a clue alias → reject it without a score.
   - Otherwise → score it.
4. **Scoring:** apply the Step 11 rule to the scoring vectors. Raw cosines are not probabilities, so show players a rank, percentile or points instead. For percentiles, score the full eligible pool, define tie handling and recompute after vocabulary changes.
5. **Feedback:** place the guess in 3D (precomputed coordinates, or near its closest bound-key neighbors) and list its true nearest neighbors from the scoring vectors.
6. Allow a set number of guesses, show the best possible answers at the end and offer a new round.

### 13e. Configure for GitHub Pages
This is already set up:
- `@sveltejs/adapter-static` prerenders every page to plain HTML in `build/` (`export const prerender = true` in `src/routes/+layout.ts`).
- `vite.config.ts` reads the base path (e.g. `/Guess2Vec`) from the `BASE_PATH` environment variable, which the deploy workflow sets. Local builds leave it unset.
- Links use `resolve(...)` and data files use `asset(...)` from `$app/paths`, so both work under the base path.
- `static/.nojekyll` stops GitHub Pages from hiding the `_app/` folder.

**Check:** `npm run build` then `npm run preview` serves the production build locally, and everything loads with no console errors.

---

## Step 14: Deploy (GitHub Actions + Pages)

**Goal:** Every push to `main` rebuilds and publishes the site automatically.

1. In the repo on GitHub: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. The workflow file `.github/workflows/deploy.yml` is already in the repo. It:
   - runs on push to `main` (or manually from the **Actions** tab)
   - sets up Node (LTS)
   - runs `npm ci` and `npm run build` at the repository root, with `BASE_PATH=/<repo-name>`
   - uploads `build/` with `actions/upload-pages-artifact`
   - deploys with `actions/deploy-pages`
3. Push to `main` and watch the run in the **Actions** tab.

**Check:** The site loads at `https://<username>.github.io/<repo-name>/`, and a full round plays correctly.

---

## Rerunning the pipeline

When you change a setting, rerun from the first affected step onward:

| You changed… | Rerun from |
|---|---|
| Number of articles / dataset config | Step 1 |
| Cleaning rules | Step 2 |
| Tokenization (lemmatizing, proper-noun handling) | Step 3 |
| word2vec or phrase settings | Step 4 |
| Vocabulary filters, blocklist, aliases, list sizes | Step 6 |
| PCA dimensions | Step 7 |
| Cluster count | Step 8 |
| UMAP settings | Step 9 |
| Scoring weights, pair review rules | Step 11 |

Note the settings you used in your pull request, and bump the data version in `meta.json` whenever exported files change.

---

## Open decisions

- **Constellation fairness:** the model links words that are the *same kind of thing* (fish ↔ salmon) far better than words that *go together* (fish ↔ water), because of the 5-word window, sentence-only association and a small (about 2.8M tokens) research corpus. Options:
  - a larger window
  - paragraph-level association
  - a broader, more everyday corpus
  - ConceptNet/WordNet relations
  - blending in general pretrained vectors

  Judge each against a test set of pairs players would expect. See [GAME.md](GAME.md) §4–5.

- **Scoring weights:** the 50/50 midpoint + minimum blend vs. midpoint alone, and the 0.7 noun cutoff.
- **Proper nouns:** keep them excluded, or add back reviewed ones with sense labels.
- **Vector size in the browser:** float32 150D vs. a validated PCA or lower-precision reduction.
- **Game mode:** one curated daily puzzle vs. unlimited random rounds.
- **Guess placement in 3D:** precompute with UMAP `transform` (bigger export) vs. approximate in the browser from nearest bound keys.
- **Number of guesses per round,** and whether players see rank, percentile or points.
