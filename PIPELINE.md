# Pipeline: from the model release to playable rounds

The training collaborator trained the model and shipped it as a **release folder** with its own README. This repo turns the release into precomputed rounds that the static site plays. Nothing model-sized reaches the browser.

```
release folder (git-ignored)          training/build_rounds.ts             static/data/rounds.json
  meta.json, words.json        ──►   game.ts: cosine score rows     ──►   2,000 rounds, ~435 KB
  vectors.bin, vectors-1..20.bin     constellation.ts: pick axes,          (compass words, words
  answers/boards.json                words, answer positions               to place, answers)
                                                                     └──►  <release>/playtest_rounds.json
                                                                           (fixed boards, private)
```

## 1. The model: General 3C

`training/models/general/constellation-general-3c/` (`general-gen003c`).

- **Corpus:** English and Simple English Wikipedia plus COCO image captions, about 257 million tokens.
- **Model:** word2vec skip-gram, 300 dimensions, window 10, 10 epochs, negative sampling 10, min count 20.
- **Vocabulary:** 168,255 keys, including phrases (`hot_dog`) and proper names (`turkey_PROPN`); 1,548 can be themes or compass words, and about 2,400 have a familiarity (`zipf`) value above 0.
- **Files:** `static/data/general-3c/` inside the release holds `meta.json`, `words.json` (keys, labels, uses, zipf, aliases, spelling, theme/compass pool) and the unit float32 vectors in 21 parts: `vectors.bin`, then `vectors-1.bin` … `vectors-20.bin` (8,192 rows each, the last 4,415; about 200 MB). This folder is part of the release, not the site.
- **Score:** plain cosine of two unit vectors. No blending, hub correction or normalization.
- **Private folders:** `answers/` (fixed boards), `prompts/` (blind sheets for human raters) and `research/` must never be copied into `static/`.

## 2. How the game uses the scores

All of this lives in `src/lib/game.ts` and `src/lib/constellation.ts`; [GAME.md](GAME.md) explains each rule and the playtest numbers behind it.

1. **Scores:** cosine rows computed from the vectors on first use and cached.
2. **Round:** a random theme, compass words drawn from its neighbors and arranged into readable axes, and five words to place that tie into the board without being the same kind of thing (selection v2). Neighbors are ranked only among familiar words (`ranked` in `GameData`); otherwise a word's closest 25 would be names and rare words that are never played.
3. **Answer positions:** each axis's score gap goes through tanh (98th-percentile scale, gain 1.5); on x and y the gap first shrinks when the word relates weakly to both ends; radial scaling then sets the distance from the centre by rank among the board's related words.

## 3. Building the rounds

From the repository root (Node 26):

```bash
node --experimental-strip-types --no-warnings training/build_rounds.ts [count=2000] [seed=1]
```

It checks the release's `run_id` against `MODEL_VERSION`, generates `count` unique rounds (at most 4 per theme) and writes `static/data/rounds.json`. It also writes the release's 43 half-sphere answer boards, with targets from the same engine, to `<release>/playtest_rounds.json` for `?playtest` on the dev server. A full build takes about 55 minutes.

**Rebuild after any engine change** (scaling, selection rules) and bump `ROUNDS_VERSION` in `src/lib/rounds.ts`. The version is checked when the file loads and also busts the browser cache, so write the new file before bumping the version the page expects.

**File format** (`src/lib/rounds.ts`): `{ version, model, generated, rounds: [[id, theme, [x+, x−, y+, y−, z+], [[word, x, y, z] × 5]], ...] }`, keys only, coordinates rounded to 4 decimals. A key's label is the key with spaces.

## 4. Checks

- The release's own `check.mjs` (Node 26, run from the release folder) verifies its file hashes, scores and reference targets.
- `npm run check` and `npm run build` pass, and the build contains `data/rounds.json` but no release files.
