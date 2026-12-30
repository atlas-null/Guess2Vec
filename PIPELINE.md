# Pipeline: from a model release to playable rounds

The training collaborator trains the model and ships it as a **release folder** with its own README. This repo turns a release into precomputed rounds that the static site plays. Nothing model-sized reaches the browser.

```
release folder (git-ignored)          training/build_rounds.ts             static/data/rounds.json
  data/meta.json, words.json   ──►   game.ts: re-blend the scores   ──►   2,000 rounds, ~420 KB
  data/vectors.bin, scores.bin       constellation.ts: pick axes,          (compass words, words
  answers/boards.json                words, answer positions               to place, answers)
                                                                     └──►  <release>/playtest_rounds.json
                                                                           (fixed boards, private)
```

## 1. The current release: General 2C

`training/models/general/constellation-general-2c/` (`general-gen002c`).

- **Corpus:** general English (English and Simple English Wikipedia plus COCO image captions), about 14.4 million tokens.
- **Model:** word2vec skip-gram, 150 dimensions, window 5, 20 epochs.
- **Vocabulary:** 33,084 keys, including phrases (`hot_dog`); 737 have score rows and can be themes or compass words.
- **Files:** `data/` holds `meta.json`, `words.json` (keys, labels, uses, zipf, which words have rows), `vectors.bin` (unit float32 rows, 19.9 MB) and `scores.bin` (737 × 33,084 float32, 97.5 MB).
- **Release score:** `0.35 × (cosine − 0.10 × hub) + 0.325 × sentence + 0.325 × paragraph`. Hub is a word's mean cosine against the whole vocabulary. Sentence and paragraph are positive co-occurrence association scores. Scores are raw: a word does not score 1 against itself.
- **Private folders:** `answers/` (fixed boards), `prompts/` (blind sheets for human raters) and `research/` must never be copied into `static/`.

## 2. How the game uses the scores

All of this lives in `src/lib/game.ts` and `src/lib/constellation.ts`; [GAME.md](GAME.md) explains each rule and the playtest numbers behind it.

1. **Re-blend:** each score splits exactly into a meaning part and a co-occurrence part. Co-occurrence below 0.05 is dropped as noise, and the two are recombined at 65% meaning and 35% co-occurrence (`GAME_MEANING`, `MIN_CONTEXT`).
2. **Round:** a random theme, compass words drawn from its neighbors and arranged into readable axes, and five words to place that tie into the board without being the same kind of thing (selection v2).
3. **Answer positions:** per-axis score gaps through tanh give the direction; radial scaling sets the distance from the centre by rank among the board's related words.

## 3. Building the rounds

From the repository root (Node 26):

```bash
node --experimental-strip-types --no-warnings training/build_rounds.ts [count=2000] [seed=1]
```

It checks the release's `run_id` against `MODEL_VERSION`, generates `count` unique rounds (at most 4 per theme) and writes `static/data/rounds.json`. It also writes the release's 18 half-sphere answer boards, with targets from the same engine, to `<release>/playtest_rounds.json` for `?playtest` on the dev server. A full build takes about 8 minutes.

**Rebuild after any engine change** (weights, scaling, selection rules) and bump `ROUNDS_VERSION` in `src/lib/rounds.ts`. The version is checked when the file loads and also busts the browser cache, so write the new file before bumping the version the page expects.

**File format** (`src/lib/rounds.ts`): `{ version, model, generated, rounds: [[id, theme, [x+, x−, y+, y−, z+], [[word, x, y, z] × 5]], ...] }`, keys only, coordinates rounded to 4 decimals. A key's label is the key with spaces.

## 4. Installing a new release

1. Put the folder under `training/models/general/<release>/` and follow its README. Run its `check.mjs` (Node 26) first.
2. Set `MODEL_VERSION` in `src/lib/game.ts` to the release's `run_id`, and point `RELEASE` in `training/build_rounds.ts` and the glob in `src/lib/playtest.ts` at the new folder.
3. Compare its `reference/` engine with `src/lib/constellation.ts` and carry over anything new.
4. Build the rounds, then bump `ROUNDS_VERSION`.
5. Update GAME.md, README.md and the About page credits if the corpus changed.

## 5. Checks

- `npm run check` and `npm run build` pass, and the build contains `data/rounds.json` but no release files.
- `training/models/general/review/parity.ts` confirms the engine still reproduces the first rounds of `rounds.json`, for refactors that shouldn't change any round.
- `training/models/general/review/eval_selection.ts` compares word-selection settings on generated rounds.
