# Word Vector Guessing Game

A browser game built on word embeddings. We train a small word2vec model on Wikipedia, reduce the word vectors to 3D and plot them in an interactive scene. Each round, the game picks two related words from the same cluster as "bounds". The player guesses a word that falls between them, and the guess is scored on its meaning.

> **Status:** Early development. The website (SvelteKit) is set up and deploys to GitHub Pages. The local Python environment and offline smoke check are ready. The [training guide](training/README.md) covers downloading, tokenizing selected articles and training Word2Vec.

---

## How it works

```
Wikipedia articles
      │
      ▼
 spaCy (lemmatize sentences + count nouns)
      │
      ▼
 gensim word2vec (~300 dimensions)
      │
      ▼
 PCA (300 → ~50 dims) ──► KMeans clusters + guess vectors (used for scoring)
      │
      ▼
 UMAP (~50 → 3D coordinates, used for display)
      │
      ▼
 JSON / binary data files
      │
      ▼
 SvelteKit + Three.js website  ──►  GitHub Pages
```

There is **no backend**. Python runs only on developer machines to build the data. The website is fully static: it loads the exported files and does all game logic in the browser.

### Game design

- **Bound words:** about 2,000–5,000 common nouns. Each has 3D coordinates and a cluster label. Puzzles are pairs of words from the same cluster, with a minimum distance between them.
- **Accepted guesses:** a larger vocabulary of about 15,000–20,000 words, so players rarely see "unknown word".
- **Scoring:** done in the higher-dimensional space (~50 dims) so it reflects real meaning. The 3D plot is for visualization, since any 3D projection distorts some relationships.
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
│   └── models/          # Trained word2vec models (git-ignored)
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
2. **Preprocessing:** tokenize with spaCy and keep track of nouns and their frequencies.
3. **Training:** train word2vec with gensim at about 300 dimensions. Check quality by looking at nearest neighbors for sample words.
4. **Vocabulary:** choose the bound-word list (common nouns) and the larger guess vocabulary.
5. **Reduction:** run PCA from 300 to about 50 dimensions, then UMAP to 3D on the bound words. Tune UMAP and compare against PCA with trustworthiness and nearest-neighbor overlap.
6. **Clustering:** run KMeans on the ~50-dimension vectors. Generate candidate puzzle pairs and review them by hand.
7. **Export:** write compact data files into `static/data/`. Round coordinates and keep the vector file small.
8. **Frontend:** build the Three.js scene (points, labels, orbit controls), the guess input and the scoring logic.
9. **Deploy:** the GitHub Actions workflow in `.github/workflows/deploy.yml` builds the site and publishes it to GitHub Pages on every push to `main` (see [Deployment](#deployment)).

### Open decisions

- Scoring rule: should a guess be near the **midpoint** of the bounds, or close to the **path** between them?
- Puzzle mode: one daily puzzle (curated pairs) or unlimited random rounds?
- Vector file format: JSON or a compact binary array?

---

## Deployment

The site is hosted on GitHub Pages at `https://<username>.github.io/<repo-name>/`.

- **One-time setup:** in the repo on GitHub, go to **Settings → Pages → Build and deployment** and set **Source** to **GitHub Actions**.
- **Every push to `main`** runs `.github/workflows/deploy.yml`, which builds the site and publishes the `build/` folder.
- **Base path:** GitHub Pages serves the site from `/<repo-name>/`, not the domain root. The workflow sets `BASE_PATH=/<repo-name>`, and `vite.config.ts` passes it to SvelteKit. Local dev and builds leave it unset and run from `/`.
- **Links and files must respect the base path.** Use `resolve('/about')` from `$app/paths` for links, and `asset('/data/bounds.json')` for files in `static/`. A plain `href="/about"` would point at the domain root and break on GitHub Pages.
- **`static/.nojekyll`** must stay. Without it, GitHub Pages hides SvelteKit's `_app/` folder, which holds the site's scripts and styles.

---

## Contributing

- Create a feature branch for your work and open a pull request into `main`.
- Keep the data pipeline reproducible. If you change parameters (vector size, UMAP settings, vocabulary size), note them in your PR.
- Regenerated data files in `static/data/` should come from the pipeline scripts, not be edited by hand.
