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
| 4 | Train word2vec | gensim | `models/<corpus>/<run-id>/w2v.model` |
| 5 | Evaluate vectors | gensim | Nearest-neighbor report |
| 6 | Build vocabularies | Python (+ optional NLTK WordNet) | `data/vocab/bounds.txt`, `data/vocab/guesses.txt` |
| 7 | Reduce dimensions | scikit-learn PCA | ~50-dimension vectors |
| 8 | Cluster | scikit-learn KMeans | Cluster label per bound word |
| 9 | Project to 3D | umap-learn | x, y, z per bound word |
| 10 | Check projection quality | scikit-learn | Trustworthiness / neighbor-overlap scores |
| 11 | Generate puzzle pairs | Python | `data/puzzles/pairs.json` |
| 12 | Export for the web | Python | Files in `static/data/` |
| 13 | Build the website | SvelteKit + Three.js | Playable local site |
| 14 | Deploy | GitHub Actions + Pages | Live site |

Scripts 01–04 support downloading, preprocessing and training from an explicit ID list. See the [training guide](training/README.md) for commands. Agriculture selection runs offline. Steps 5 onward are planned. Cleaning and tokenization share a streaming pass.

```
training/
├── config.py            # All shared settings (paths, sizes, seeds)
├── 01_download.py
├── 02_clean.py
├── 03_tokenize.py
├── 04_train.py
├── 05_evaluate.py
├── 06_vocab.py
├── 07_reduce_cluster_project.py   # Steps 7–10
├── 08_puzzles.py
└── 09_export.py
```

> **Reproducibility rule:** every random step (shuffling, KMeans, UMAP, word2vec) uses a fixed seed from `config.py`, so all collaborators get the same results from the same settings.

---

## Step 0: Environment setup

Follow the [README setup instructions](README.md#2-python-environment-data-pipeline). All training paths below are relative to `training/`. The environment uses CPython 3.11 and the exact versions in `requirements.txt`, including the English spaCy model. Run `python -m pip check` and `python check_environment.py` after installation or dependency changes. The offline check imports UMAP and the acquisition libraries, processes two sentences, round-trips compressed Parquet in memory, trains a tiny Word2Vec model and runs PCA.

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
- **Too short.** Stubs under ~500 characters or ~100 words.
- **A disambiguation page.** Text contains "may refer to" in the first lines.
- **A list page.** Title starts with "List of", "Lists of", "Timeline of" or "Index of".

Then normalize the text that remains:
- Remove leftover markup, URLs and reference markers like `[1]`.
- Collapse repeated whitespace and blank lines.
- Optionally drop trailing sections such as "See also", "References" and "External links" if they are present.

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
   - If its tag is `PROPN` (proper noun: names, places, brands), retain the lemma and tag until we decide how to handle names.
4. Group tokens by sentence within each article.
5. While processing, keep counts per lemma: total occurrences and how many times it was tagged `NOUN`.

**Outputs:**
- Write Zstandard-compressed Parquet shards under `data/wikipedia/tokenized/` keyed by article ID. Retain sentence boundaries and the POS tag per token so each selection can regenerate counts. Record preprocessing settings and model versions.
- `data/<corpus>/tokens/<selection>/pos_counts.json`: `{ "guitar": {"total": 1520, "noun": 1498}, ... }`

**Check:**
- Inspect several decoded sentences. They should be readable, lowercased, lemmatized sentences with names preserved.
- In `pos_counts.json`, `guitar` should be mostly `noun`, and `run` mixed.

> **Time warning:** this is the slowest step. Test on 1,000 articles first and time it, then estimate the full run.

---

## Step 4: Train word2vec (gensim)

**Goal:** Learn a vector for every word that appears often enough.

**Process:**
1. Use a restartable iterable that scans tokenized Parquet batches for selected article IDs and yields one list of words per sentence on each pass.
2. Train a `Word2Vec` model.
3. Save the full model and its sidecars under `models/<corpus>/<run-id>/`. Generate separate KeyedVectors only when needed.

**Recommended starting settings:**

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

**Outputs:** `models/<corpus>/<run-id>/w2v.model`

**Check:** The vocabulary size is printed and is in a sensible range (tens of thousands to a few hundred thousand words).

---

## Step 5: Evaluate the vectors

**Goal:** Confirm the vectors capture meaning *before* building the game on them.

**Process:**
1. Pick 20–30 test nouns across topics (instruments, animals, foods, vehicles, tools, buildings).
2. Print the top 10 nearest neighbors for each.
3. Try a few analogies, e.g. *king − man + woman ≈ queen*. These may be weaker because names were replaced, which is fine.
4. Save the results to a text report for comparison between runs.

**What good looks like:**
- `guitar` → piano, violin, bass, drum…
- `dog` → cat, puppy, horse, pet…
- `apple` → fruit, pear, orange…

**If results look noisy:**
- Add more articles (Step 1).
- Increase `epochs`.
- Raise `min_count`.

Rerun Steps 4–5 after each change and compare reports.

**Output:** `models/eval_report.txt`

---

## Step 6: Build the vocabularies

**Goal:** Produce two word lists, following Wordle's approach of a curated answer list and a bigger accepted-guess list.

**Filters applied to every word:**
1. It is in the word2vec vocabulary.
2. It is **mostly a common noun**: `noun / total ≥ 0.7` (tune this) in `pos_counts.json`.
3. It is not `<propn>` and contains only letters.
4. Length is 3 or more characters.
5. It is not on a **blocklist** (profanity, slurs and anything else unsuitable for a game). Use a public profanity list plus your own additions.
6. *(Optional)* It is a noun in **NLTK WordNet**. This catches typos, fragments and foreign words.

**Lists:**

| List | Size | Rule |
|---|---|---|
| `bounds.txt` | 2,000–5,000 | The **most frequent** nouns passing all filters |
| `guesses.txt` | 15,000–20,000 | The next most frequent nouns passing all filters (also includes every bound word) |

**Outputs:** `data/vocab/bounds.txt`, `data/vocab/guesses.txt`

**Check:** Skim 100 random words from each list. Bounds should all be words a typical player knows. Remove anything odd and add it to the blocklist.

---

## Step 7: Reduce dimensions (PCA)

**Goal:** Shrink vectors from 300 to ~50 dimensions. This removes noise, speeds up UMAP and keeps the guess-vector file small enough for the browser.

**Process:**
1. Take the vectors for **all guess words** (which include the bounds).
2. **Normalize** each vector to unit length, so cosine similarity becomes a simple dot product.
3. **Fit PCA** to 50 components with a fixed seed.
4. Normalize again after PCA.
5. Record the **explained variance** to see how much information was kept.

**Output (in memory or saved as `.npy`):** a ~50-dimension vector per guess word.

**Check:** Nearest neighbors in 50D should closely match those in 300D for your test words from Step 5. If they don't, increase the component count (e.g. 64 or 100).

---

## Step 8: Cluster (KMeans)

**Goal:** Group related bound words so puzzles use two words from the same cluster.

**Process:**
1. Run **KMeans** on the 50D vectors of the **bound words only**.
2. Starting point: **k = 50–100** clusters (about 50–100 words each for 5,000 bounds).
3. Use a fixed seed and several initializations (`n_init`).

**Output:** A cluster label per bound word.

**Check:**
- Print 15 random words from 10 random clusters. Each cluster should have a clear theme (instruments, body parts, weather…).
- Too broad → increase k. Too fragmented or tiny → decrease k.
- Look at cluster sizes and avoid clusters with only a few words.

---

## Step 9: Project to 3D (UMAP)

**Goal:** Place bound words in 3D so related words sit near each other.

**Process:**
1. Fit **UMAP** on the 50D vectors of the **bound words**.
2. Save the fitted UMAP model (e.g. with Python's `pickle`), so guess words can be placed later with UMAP's `transform` if needed.
3. Center and scale the coordinates to a fixed range, e.g. −10 to 10 on each axis, so the frontend camera setup is predictable.

**Recommended starting settings:**

| Setting | Value | Effect |
|---|---|---|
| `n_components` | 3 | 3D output |
| `metric` | `cosine` | Matches how word2vec similarity works |
| `n_neighbors` | 15–50 | Higher = better arrangement between clusters (important for a "between" game) |
| `min_dist` | 0.05–0.3 | Lower = tighter clusters |
| `random_state` | fixed | Reproducibility |

**Optional:** also compute 3D positions for all guess words with `transform`, so any guess can be shown in the plot without extra work in the browser.

**Output:** x, y, z per bound word (and optionally per guess word).

---

## Step 10: Check projection quality

**Goal:** Measure how faithfully 3D represents the 50D relationships, and compare settings with numbers instead of guesswork.

**Metrics:**
1. **Trustworthiness** (`sklearn.manifold.trustworthiness`): 0–1, higher is better. It measures whether 3D neighbors really are neighbors in 50D.
2. **Neighbor overlap:** for a sample of words, the share of each word's 10 nearest neighbors in 50D that are also among its 10 nearest in 3D.

**Process:** Run Steps 9–10 for a small grid of settings (a few `n_neighbors` × `min_dist` values, plus PCA-to-3D as a baseline). Record the scores in a table and keep the best.

**Output:** `models/projection_report.txt`

**Check:** UMAP should clearly beat the PCA-to-3D baseline on both metrics.

---

## Step 11: Generate puzzle pairs

**Goal:** Build the pool of puzzles. Each puzzle is a pair of bound words from the same cluster.

**Process:**
1. For each cluster, generate candidate pairs of its words.
2. Keep pairs whose 50D cosine similarity is in a **middle band**, e.g. between 0.25 and 0.6 (tune this):
   - Too similar (e.g. `car`/`automobile`) → nothing interesting between them.
   - Too different → there is no sensible "between".
3. Optionally require a minimum 3D distance too, so the two bounds aren't on top of each other in the plot.
4. Check that each pair has **enough valid answers**: at least ~10 guess words near their midpoint (see scoring below).
5. Shuffle with a fixed seed.
6. *(If doing a daily puzzle)* Review pairs by hand and keep a curated, ordered list.

**Output:** `data/puzzles/pairs.json`

**Check:** Read 50 random pairs. Most should feel like fair, interesting puzzles.

---

## Step 12: Export for the web

**Goal:** Write compact files the browser loads at startup.

**Files (in `static/data/`):**

| File | Contents | Size tips |
|---|---|---|
| `bounds.json` | For each bound word: word, x, y, z, cluster | Round coordinates to 2–3 decimals |
| `guesses.json` | Ordered list of guess words (index = row in vector file); optionally x, y, z per word | Words only, plus rounded coordinates if precomputed |
| `vectors.bin` | 50D vectors for every guess word, as a flat binary array | Store as 8-bit integers (scaled from −1…1) to cut size ~4×; JSON is fine for early testing |
| `pairs.json` | Puzzle pairs, as indices into the bound list | Indices are smaller than strings |
| `meta.json` | Vector dimension, vocabulary sizes, scale factors, data version | Lets the frontend read the files correctly |

**Process:**
1. Write all files.
2. Print each file's size. Aim for a few MB total, before GitHub Pages' automatic compression.

**Check:** Load the files back in Python and confirm a few words have the same coordinates and vectors as in memory.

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
- Decode `vectors.bin` into a typed array using the scale factors in `meta.json`.
- Build a lookup from word → index for fast guess checking.
- Show a loading indicator while files download.

### 13c. 3D scene
- **Scene, camera and renderer:** a perspective camera placed to see the full coordinate range.
- **OrbitControls** (included with Three.js) for rotating, zooming and panning.
- **Points:** draw all bound words efficiently as a single `Points` object or an `InstancedMesh`, not one object per word. Color points by cluster, and dim or fade the ones outside the active cluster.
- **Labels:** show text labels only for the two bounds, the guess and nearby neighbors. Thousands of labels would clutter the scene and slow it down. Use `CSS2DRenderer` (included with Three.js) or sprites.
- **Hover/click:** raycast to show a word's label when the pointer is over it.
- **Resize handling:** update the camera and renderer when the window resizes.

### 13d. Game loop
1. Pick a puzzle pair: random, or by date for a daily mode.
2. Highlight both bounds, draw a line between them and move the camera to frame them.
3. Player types a guess:
   - Normalize it the same way as training: lowercase, trimmed, simple plural → singular.
   - If it's not in the guess list → "Unknown word" message. No penalty.
   - Otherwise → score it.
4. **Scoring (in 50D):**
   - *Midpoint method:* score = cosine similarity between the guess and the normalized average of the two bound vectors.
   - *Path method (alternative):* also reward the guess for being similar to **both** bounds in balance, e.g. use the lower of its two similarities.
   - Convert to a 0–100 score or a rank ("closer than 95% of words").
5. **Feedback:** place the guess in 3D (precomputed coordinates, or near its closest bound-word neighbors) and list its true nearest neighbors from 50D.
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
| Tokenization (lemmatizing, placeholders) | Step 3 |
| word2vec settings | Step 4 |
| Vocabulary filters, blocklist, list sizes | Step 6 |
| PCA dimensions | Step 7 |
| Cluster count | Step 8 |
| UMAP settings | Step 9 |
| Puzzle similarity band | Step 11 |

Note the settings you used in your pull request, and bump the data version in `meta.json` whenever exported files change.

---

## Open decisions

- **Scoring rule:** midpoint similarity vs. path (balanced similarity to both bounds).
- **Game mode:** one curated daily puzzle vs. unlimited random rounds.
- **Guess placement in 3D:** precompute with UMAP `transform` (bigger export) vs. approximate in the browser from nearest bound words.
- **Number of guesses per round,** and how scores are shown.
