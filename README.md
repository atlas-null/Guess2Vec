# Guess2Vec

A browser game built on word embeddings. A word2vec model trained on general English text (Wikipedia, Simple English Wikipedia and COCO image captions) scores how words relate, and the game is **Constellation**, a 3D word-placement game. Each axis of a half sphere ends in a compass word. The player places five words where they think they belong, and the model's own positions are revealed and scored. See [GAME.md](GAME.md) for the full design and the open fairness work.

> **Status:** Early development. The site (SvelteKit) deploys to GitHub Pages. Constellation runs on the **General 2C** release (`general-gen002c`): 150-dimension vectors for 33,084 keys, 737 of them usable as compass words, which the game re-blends to 65% meaning and 35% sentence and paragraph association. The release folder is at `training/models/general/constellation-general-2c/` (git-ignored). The site downloads only `static/data/rounds.json`, 2,000 rounds precomputed from it by `training/build_rounds.ts`; the 117 MB model data stays offline. The current focus is making Constellation feel fair: answer positions that match what players expect.

---

## How it works

```
General 2C release (vectors + score rows, from the training collaborator)
      │
      ▼
 training/build_rounds.ts  (runs the game engine offline: src/lib/game.ts + constellation.ts)
      │
      ▼
 static/data/rounds.json  (2,000 finished rounds, about 420 KB)
      │
      ▼
 SvelteKit + Three.js website  ──►  GitHub Pages
```

There is **no backend**. The website is fully static: it loads the rounds file and does the rest in the browser (placing, scoring, the 3D scene and sounds). See [PIPELINE.md](PIPELINE.md) for the data flow and how to install a new model release.

### Game design

**Constellation (home page).** Five compass words sit at the ends of the axes (±x, ±y, +z). The player drags five words into place with x/y/z arrows in 0.1 steps. Each word's answer position is how much more it relates to one end of an axis than the other, using General 2C's scores re-blended to 65% meaning and 35% sentence and paragraph association. Guesses score by distance: Bullseye ≤ 0.15 (100), Near miss ≤ 0.35 (50), Same region ≤ 0.6 (20), plus +10 for the answer's quadrant or +5 for its half. Answers fade in one at a time with sounds, then the panel shows the final score. Full details are in [GAME.md](GAME.md).

---

## Tech stack

| Area | Tool | Purpose |
|---|---|---|
| Framework | SvelteKit (Svelte 5, built on Vite) | Pages, routing, dev server and build |
| Language | TypeScript / JavaScript | Game engine, round builder and pages |
| Static export | `@sveltejs/adapter-static` | Prerenders the site to plain HTML for GitHub Pages |
| 3D rendering | Three.js | Interactive 3D scene (WebGL, CSS2D labels, controls) |
| Sound | Web Audio API | Reveal and score sounds |
| Round builder | Node.js 26 (`--experimental-strip-types`) | Runs the engine offline to write `rounds.json` |
| Hosting | GitHub Pages | Static site hosting |
| CI/CD | GitHub Actions | Build and deploy |

---

## Prerequisites

- **Git**: https://git-scm.com/downloads
- **Node.js 26 and npm**: https://nodejs.org/ (npm comes with Node)
- **Optional:** VS Code with the Svelte extension

---

## Setup

```bash
git clone <repo-url>
cd <repo-name>
npm install
npm run dev
```

The dev server prints a local URL (usually `http://localhost:5173`). Other commands:

```bash
npm run check     # type-check the project
npm run build     # build the static site into build/
npm run preview   # serve the production build locally
```

On the dev server, `?playtest` replays the release's fixed answer boards and `?seed=N` makes the round order repeatable. Rebuilding `rounds.json` needs the release folder; see [PIPELINE.md](PIPELINE.md).

---

## Repository layout

```
/
├── src/
│   ├── routes/          # Pages: home (Constellation), about, contact; +layout.svelte is the shared nav
│   ├── lib/             # game.ts (scores), constellation.ts (engine), rounds.ts, playtest.ts, sounds.ts, icons
│   └── global.css       # Global styles and color variables
├── static/              # Files served as-is
│   ├── data/rounds.json # The precomputed rounds (the only game data the browser downloads)
│   ├── sounds/          # Sound effects
│   └── fonts/           # Three.js font for the axis letters
├── training/
│   ├── build_rounds.ts  # Builds rounds.json and the private playtest boards from the release
│   └── models/          # Model releases and local review files (git-ignored)
├── .github/workflows/   # GitHub Actions deploy workflow
├── GAME.md              # Game design, scoring, engine rules and fairness notes
├── PIPELINE.md          # Data flow and installing a new release
└── vite.config.ts       # Vite + SvelteKit config (adapter, base path)
```

**Do not commit** model releases. Git ignores `training/models/`. The release's `answers/`, `prompts/` and `research/` folders must never reach `static/`.

---

## Open decisions

- Fairness: retrain with a larger window and broader corpus, add a knowledge-base relation score (ConceptNet/WordNet), or blend in general pretrained vectors? See [GAME.md](GAME.md).
- Compass words: a hand-picked list of opposite pairs, so axes read as real opposites.
- Puzzle mode: one daily round or unlimited random rounds?

---

## Deployment

The site is hosted on GitHub Pages at `https://<username>.github.io/<repo-name>/`.

- **One-time setup:** in the repo on GitHub, go to **Settings → Pages → Build and deployment** and set **Source** to **GitHub Actions**.
- **Deploys are manual for now.** Run the workflow from the **Actions** tab (**Deploy to GitHub Pages → Run workflow**). To deploy on every push to `main`, add `push: branches: [main]` back under `on:` in `.github/workflows/deploy.yml`. The workflow builds the site and publishes the `build/` folder.
- **Base path:** GitHub Pages serves the site from `/<repo-name>/`, not the domain root. The workflow sets `BASE_PATH=/<repo-name>`, and `vite.config.ts` passes it to SvelteKit. Local dev and builds leave it unset and run from `/`.
- **Links and files must respect the base path.** Use `resolve('/about')` from `$app/paths` for links, and `asset('data/rounds.json')` for files in `static/`. A plain `href="/about"` would point at the domain root and break on GitHub Pages.
- **`static/.nojekyll`** must stay. Without it, GitHub Pages hides SvelteKit's `_app/` folder, which holds the site's scripts and styles.

---

## Data credits

The General 2C model is built from text by English and Simple English Wikipedia contributors ([English snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.en), [Simple snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.simple), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)) and [COCO Consortium train2017 captions](https://cocodataset.org/dataset/termsofuse.htm) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The text was cleaned, deduplicated, tokenized and modeled.

Sound effects (`static/sounds/guess.mp3`, `plot.mp3` and `startup.mp3`) are from [Pixabay](https://pixabay.com/sound-effects/), used under the [Pixabay Content License](https://pixabay.com/service/license-summary/).

---

## Contributing

- Create a feature branch for your work and open a pull request into `main`.
- `static/data/rounds.json` must come from `training/build_rounds.ts`, never be edited by hand. Rebuild it after any engine change and bump `ROUNDS_VERSION` in `src/lib/rounds.ts`.
