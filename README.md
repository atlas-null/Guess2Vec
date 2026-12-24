# Word Vector Guessing Game

A browser game built on word embeddings. We train a small word2vec model on agriculture articles from Wikipedia and use it to score how words relate. The main game is **Constellation**, a 3D word-placement game. Each axis of a half sphere ends in a compass word. The player places five words where they think they belong, and the model's own positions are revealed and scored. See [GAME.md](GAME.md) for the full design, the current fairness problems and the planned fixes.

> **Status:** Early development. The website (SvelteKit) is set up and deploys to GitHub Pages. The current agriculture model is **hybrid-5.1**: 150-dimension Gen 5.1 vectors over 10,318 keys (6,155 allowed answers) from 1,500 articles, scored by meaning similarity plus sentence association. Its bundle is at `training/models/agriculture/hybrid-5.1/` (git-ignored). The home page runs the Constellation game, and `prototype/mystery-word/` the mystery-word game, both built from it with `training/export_game_data.py`. The current focus is making Constellation feel fair: intuitive compass words and words to place, and answer positions that match what players expect (see [GAME.md](GAME.md)). See the [training guide](training/README.md) and the [puzzle handoff](training/CLAUDE_PUZZLES.md).

---

## How it works

```
Wikipedia articles
      │
      ▼
 spaCy (lemmatize sentences + count nouns, tag proper nouns)
      │
      ▼
 gensim word2vec + phrases (150 dimensions)
      │
      ▼
 Unit vectors, 150D or a validated PCA reduction ──► KMeans clusters + guess vectors (used for scoring)
      │
      ▼
 UMAP (scoring vectors → 3D coordinates, used for display)
      │
      ▼
 JSON / binary data files
      │
      ▼
 SvelteKit + Three.js website  ──►  GitHub Pages
```

There is **no backend**. Python runs only on developer machines to build the data. The website is fully static: it loads the exported files and does all game logic in the browser.

### Game design

**Constellation (home page).** Five compass words sit at the ends of the axes (±x, ±y, +z). The player drags five words into place with x/y/z arrows in 0.1 steps. Each word's answer position is how much more it relates to one end of an axis than the other, using the game's 65/35 split of meaning and sentence association. Guesses score by distance: Bullseye ≤ 0.15 (100), Near miss ≤ 0.35 (50), Same region ≤ 0.6 (20). Full details, known problems and proposed fixes are in [GAME.md](GAME.md).

The notes below describe the original two-clue guessing design, which the mystery-word prototype and the training benchmarks still use.

- **Bound words:** familiar common nouns, hand-picked at first and growing to about 2,000–5,000 with larger corpora. Each has 3D coordinates and a cluster label. Puzzles are reviewed pairs of distinct clues with several defensible answers.
- **Accepted guesses:** every playable model key, including multi-word phrases such as "crop rotation". hybrid-5.1 allows 6,155 answers; after the game's rules (two-word phrase limit, merged variants and plurals, 20-use minimum, agriculture only, no scientific names or complex chemicals) 1,441 are guessable. Later generations aim for 15,000–20,000 accepted guesses. Proper nouns (`_PROPN` keys) are excluded unless reviewed and given a sense label.
- **Keys vs. labels:** each guess keeps its exact model key (`crop_rotation`) separate from its display label ("crop rotation") and typed aliases. Keys that share a label are never merged.
- **Scoring:** done in the full vector space (150 dims, unless a reduction keeps the rankings) so it reflects real meaning. The starting rule is half the similarity to the clues' midpoint plus half the lower of the two clue similarities. Players see a rank, percentile or points, not raw cosines. The 3D plot is for visualization, since any 3D projection distorts some relationships.
- **Feedback:** after a guess, the game shows where it lands in 3D and lists its true nearest neighbors.

---

## Tech stack

| Area | Tool | Purpose |
|---|---|---|
| Data | Hugging Face `datasets` | Download Wikipedia articles |
| NLP | `spaCy` + `en_core_web_sm` | Tokenization and noun tagging |
| Embeddings | `gensim` | Train word2vec |
| Reduction / clustering | `scikit-learn` | PCA, KMeans, trustworthiness checks |
| 3D projection | `umap-learn` | Project vectors to 3D (cosine metric) |
| Numerics | `numpy` | Array handling and export |
| Frontend framework | SvelteKit (Svelte 5, built on Vite) | Pages, routing, dev server and build |
| Static export | `@sveltejs/adapter-static` | Prerenders the site to plain HTML for GitHub Pages |
| 3D rendering | Three.js | Interactive 3D scene (orbit controls, points, labels) |
| Hosting | GitHub Pages | Static site hosting |
| CI/CD | GitHub Actions | Build and deploy on push |

---

## Prerequisites

Install these on your system first:

- **Git**: https://git-scm.com/downloads
- **Python 3.11 for training**: https://www.python.org/downloads/
- **Node.js (LTS) and npm**: https://nodejs.org/ (npm comes with Node)
- **Disk space:** 40 GB project budget for local training, including the environment and working files
- **Optional:** VS Code or another editor, with the Python and Svelte extensions

Check your versions:

```bash
git --version
python3.11 --version
node --version
npm --version
```

---

## Setup

### 1. Clone the repo

```bash
git clone <repo-url>
cd <repo-name>
```

### 2. Python environment (data pipeline)

From the repository root on Linux (tested with CPython 3.11.16), run

```bash
cd training
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --no-cache-dir -r requirements.txt
python -m pip check
python check_environment.py
cd ..
```

The pinned requirements include spaCy's English model. Installation needs access to PyPI and GitHub. The check runs offline on two example sentences. It downloads no Wikipedia data. For later sessions, activate with `source training/.venv/bin/activate` from the repository root.

See [the pipeline guide](PIPELINE.md) for the shared Wikipedia archive, storage estimates and pilot plan. Frontend development can skip Python setup.

### 3. Frontend (website)

The SvelteKit app lives at the repository root. From the root folder:

```bash
npm install
npm run dev
```

The dev server prints a local URL (usually `http://localhost:5173`). Open it in your browser. The page reloads automatically when you save changes.

Other useful commands:

```bash
npm run check     # type-check the project
npm run build     # build the static site into build/
npm run preview   # serve the production build locally
```

---

## Repository layout

```
/
├── src/                 # SvelteKit website source
│   ├── routes/          # Pages: home, about, contact (+layout.svelte is the shared nav)
│   ├── lib/             # Shared code, icons and assets (import with #lib/...)
│   └── global.css       # Global styles and color variables
├── static/              # Files served as-is (images, robots.txt, .nojekyll)
│   └── data/            # Exported game data (bounds, vectors) will live here
├── training/            # Python data pipeline (local only)
│   ├── requirements.txt
│   ├── data/            # Wikipedia archives and metadata (git-ignored)
│   └── models/          # Trained word2vec models and handoff packages (git-ignored)
├── archive/             # Saved experiments that are not built or served
├── .github/workflows/   # GitHub Actions deploy workflow
├── vite.config.ts       # Vite + SvelteKit config (adapter, base path)
├── package.json
└── README.md
```

**Do not commit** raw Wikipedia data, trained models or virtual environments. Git ignores `training/data/`, `training/models/` and `training/.venv/`.

---

## Development plan

1. **Corpus:** share a single English Wikipedia snapshot across independent agriculture and general models.
2. **Preprocessing:** tokenize with spaCy, keep track of nouns and their frequencies, and suffix proper nouns with `_PROPN`.
3. **Training:** train phrase-aware word2vec with gensim at 150 dimensions (done through Generation 4 for agriculture). Check quality by looking at nearest neighbors and fixed clue pairs.
4. **Vocabulary:** choose the bound-word list (common nouns) and the larger guess vocabulary of single words and phrases.
5. **Reduction:** keep 150D for scoring unless a PCA reduction preserves the rankings. Run UMAP to 3D on the bound words for display. Tune UMAP and compare against PCA with trustworthiness and nearest-neighbor overlap.
6. **Puzzles:** start with a review sheet of 20 candidate pairs and their top 10 guesses. Use KMeans clusters to find more candidates, and review every pair by hand.
7. **Export:** write data files into `static/data/`. Vectors are little-endian float32 unit rows. Round coordinates and check that Python and browser scores agree.
8. **Frontend:** build the Three.js scene (points, labels, orbit controls), the guess input and the scoring logic.
9. **Deploy:** the GitHub Actions workflow in `.github/workflows/deploy.yml` builds the site and publishes it to GitHub Pages. It is manual-only for now (see [Deployment](#deployment)).
10. **Fairness (current focus):** make Constellation's answers match player intuition. This means a test set of pairs players would expect, wider association (paragraph level), a larger window, a broader corpus, and possibly ConceptNet/WordNet relations. See [GAME.md](GAME.md) §4–5.

### Open decisions

- Constellation fairness: retrain with a larger window and broader corpus, add a knowledge-base relation score (ConceptNet/WordNet), or blend in general pretrained vectors? See [GAME.md](GAME.md).
- Constellation scoring: keep distance tiers, or add direction credit or angle-based scoring?
- Scoring weights: keep the 50/50 blend of midpoint similarity and weaker-clue similarity, or use the midpoint alone?
- Puzzle mode: one daily puzzle (curated pairs) or unlimited random rounds?
- Vector size: ship float32 150D, or a reduction (PCA or lower precision) once it's validated against the 150D rankings?
- Proper nouns: keep them out, or add back reviewed ones with sense labels?

---

## Deployment

The site is hosted on GitHub Pages at `https://<username>.github.io/<repo-name>/`.

- **One-time setup:** in the repo on GitHub, go to **Settings → Pages → Build and deployment** and set **Source** to **GitHub Actions**.
- **Deploys are manual for now.** Automatic deploys on push are paused. Run the workflow from the **Actions** tab (**Deploy to GitHub Pages → Run workflow**). To deploy on every push to `main` again, add `push: branches: [main]` back under `on:` in `.github/workflows/deploy.yml`. The workflow builds the site and publishes the `build/` folder.
- **Base path:** GitHub Pages serves the site from `/<repo-name>/`, not the domain root. The workflow sets `BASE_PATH=/<repo-name>`, and `vite.config.ts` passes it to SvelteKit. Local dev and builds leave it unset and run from `/`.
- **Links and files must respect the base path.** Use `resolve('/about')` from `$app/paths` for links, and `asset('/data/bounds.json')` for files in `static/`. A plain `href="/about"` would point at the domain root and break on GitHub Pages.
- **`static/.nojekyll`** must stay. Without it, GitHub Pages hides SvelteKit's `_app/` folder, which holds the site's scripts and styles.

---

## Contributing

- Create a feature branch for your work and open a pull request into `main`.
- Keep the data pipeline reproducible. If you change parameters (vector size, UMAP settings, vocabulary size), note them in your PR.
- Regenerated data files in `static/data/` should come from the pipeline scripts, not be edited by hand.
