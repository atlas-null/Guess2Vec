[README.md](https://github.com/user-attachments/files/36603111/README.md)
# Word Vector Guessing Game

A browser game built on word embeddings. We train a small word2vec model on Wikipedia, reduce the word vectors to 3D and plot them in an interactive scene. Each round, the game picks two related words from the same cluster as "bounds". The player guesses a word that falls between them, and the guess is scored on its meaning.

> **Status:** Planning / early development. The instructions below set up your machine for the planned stack. Scripts and app code will be added as the project progresses.

---

## How it works

```
Wikipedia articles
      │
      ▼
 spaCy (tokenize + keep nouns)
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
 Vite + Three.js website  ──►  GitHub Pages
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
| Frontend build | Vite | Dev server and bundler |
| 3D rendering | Three.js | Interactive 3D scene (orbit controls, points, labels) |
| Hosting | GitHub Pages | Static site hosting |
| CI/CD | GitHub Actions | Build and deploy on push |

---

## Prerequisites

Install these on your system first:

- **Git**: https://git-scm.com/downloads
- **Python 3.10 or newer**: https://www.python.org/downloads/
- **Node.js (LTS) and npm**: https://nodejs.org/ (npm comes with Node)
- **Disk space:** a few GB free for Wikipedia data and model files (these are git-ignored and never committed)
- **Optional:** VS Code or another editor, with Python and ESLint extensions

Check your versions:

```bash
git --version
python --version     # or python3 --version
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

```bash
cd training
python -m venv .venv

# Activate it
# macOS / Linux:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

The planned `requirements.txt` contains:

```
datasets
spacy
gensim
scikit-learn
umap-learn
numpy
```

### 3. Frontend (website)

```bash
cd web
npm install
npm run dev
```

Vite prints a local URL (usually `http://localhost:5173`). Open it in your browser. The page reloads automatically when you save changes.

---

## Repository layout

```
/
├── training/            # Python data pipeline (runs locally only)
│   ├── requirements.txt
│   ├── data/            # Raw Wikipedia data (git-ignored)
│   └── models/          # Trained word2vec models (git-ignored)
├── web/                 # Vite + Three.js website
│   ├── public/          # Exported game data (bounds, vectors) lives here
│   ├── src/
│   └── package.json
├── .github/workflows/   # GitHub Actions deploy workflow
└── README.md
```

**Do not commit** raw Wikipedia data, trained models or virtual environments. They are large and can be regenerated. Make sure `.gitignore` covers `training/data/`, `training/models/`, `.venv/` and `node_modules/`.

---

## Development plan

1. **Corpus:** download a manageable subset of English Wikipedia and clean the text.
2. **Preprocessing:** tokenize with spaCy and keep track of nouns and their frequencies.
3. **Training:** train word2vec with gensim at about 300 dimensions. Check quality by looking at nearest neighbors for sample words.
4. **Vocabulary:** choose the bound-word list (common nouns) and the larger guess vocabulary.
5. **Reduction:** run PCA from 300 to about 50 dimensions, then UMAP to 3D on the bound words. Tune UMAP and compare against PCA with trustworthiness and nearest-neighbor overlap.
6. **Clustering:** run KMeans on the ~50-dimension vectors. Generate candidate puzzle pairs and review them by hand.
7. **Export:** write compact data files into `web/public/`. Round coordinates and keep the vector file small.
8. **Frontend:** build the Three.js scene (points, labels, orbit controls), the guess input and the scoring logic.
9. **Deploy:** set up a GitHub Actions workflow to build `web/` and publish to GitHub Pages.

### Open decisions

- Scoring rule: should a guess be near the **midpoint** of the bounds, or close to the **path** between them?
- Puzzle mode: one daily puzzle (curated pairs) or unlimited random rounds?
- Vector file format: JSON or a compact binary array?

---

## Contributing

- Create a feature branch for your work and open a pull request into `main`.
- Keep the data pipeline reproducible. If you change parameters (vector size, UMAP settings, vocabulary size), note them in your PR.
- Regenerated data files in `web/public/` should come from the pipeline scripts, not be edited by hand.
