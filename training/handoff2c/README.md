# General 2C | Constellation frontend handoff

Use this guide as the integration specification. The directory data/ is a complete playtest build for the current Guess2Vec app. Run `node check.mjs` from the extracted ZIP with Node 26 before making changes. It works offline. The reference TypeScript files are snapshots for parity testing. This guide supersedes historical model comments in those files.

## Install in a playtest branch

1. Back up the existing static/data/ directory. Copy the four files from data/ together into static/data/. Only those four belong in the public build. Preserve the UI and existing game rules.
2. In src/lib/game.ts set `export const MODEL_VERSION = 'general-gen002c';`. The page already uses this for cache busting. Invalidate service worker caches and reset any saved rounds keyed by old integer IDs. Switch files and version together when rolling back.
3. Use the existing loadData, randomConstellation, modelPositions and scorePlacement functions. See reference/ for executable implementations. Use the exact key order in this release. Start with half mode. Test both modes and a reload. Never mix IDs across releases.
4. Budget about 117 MB for the two binary downloads before compression. Cache the parsed dataset once. If startup or round generation blocks rendering, move the work to a worker and transfer buffers. Preserve every candidate when computing percentile scales. Reducing the candidate list changes coordinates.

## Browser data contract

- meta.json supplies run_id, count 33,084, dims 150 and mystery_count 737. Load both binary files as little-endian Float32Array. Check byte lengths against count × dims × 4 and mystery_count × count × 4.
- words.json contains parallel keys, labels, uses and zipf arrays. Keep indices zero-based. Use labels for display and lookup for input. Underscored phrases are one concept. For example, hot dog resolves to hot_dog. Proper names have a _PROPN key suffix and a (name) display suffix. Preserve distinct keys when resolving homographs. This package has no sentence-level sense classifier.
- The zipf field retains available English frequencies from the previous game. New entries use playtest gates. Benchmark terms with at least 20 occurrences get 3.5, remaining benchmark terms get 3.0 and others get zero. These substitutes are eligibility flags. They do not measure English frequency. Review the vocabulary before a public release. All keys still participate in axis scaling.
- vectors.bin contains unit rows in key order. Use dot products for geometric direction when required. scores.bin contains the final hybrid scores in mystery order. Each mystery value is a key index. Only those 737 terms can serve as themes or compass endpoints. All 33,084 columns are candidates. These rows include every available benchmark axis. A missing row must trigger a different compass choice.
- Use the supplied scores directly. They already include hub correction and both associations. The diagonal retains the model value. Exclude the anchor itself from neighbors. In a mystery-word mode handle exact guesses by index. Never force a self-score of one for Constellation.

```ts
const mysteryRow = new Map<number, number>(
  words.mystery.map((id: number, row: number) => [id, row] as const)
);
function score(compass: number, candidate: number) {
  const r = mysteryRow.get(compass);
  if (r === undefined) throw Error('Missing compass row');
  return S[r * meta.count + candidate];
}
```

## How scores become positions and points

For compass m and candidate x, semantic is the dot product of their unit vectors minus 0.10 times the mean cosine of x against all vocabulary vectors. The final score is 0.35 × semantic + 0.325 × sentence + 0.325 × paragraph. Each association uses positive co-occurrence evidence. Count a term once per unit with phrases merged. For observed joint count J and expected E = count(m) × count(x) / units, let L = max(0, log2((J+1)/(E+1))). Association = J/(J+4) × L/(L+2), with zero diagonal. Training storage uses scaled uint16 per matrix, decoded before blending. No matrix decoding or Python is needed in the app.

1. For each axis compute score(positive,x) minus score(negative,x) for every candidate. In half mode z has a null negative. Subtract the mean score of the four horizontal endpoints from the positive z score.
2. Sort absolute differences numerically for that axis. Divide each signed difference by the value at floor(0.90 × (count−1)), using 1 if zero. Clamp to [−1,1] or [0,1] for half-mode z.
3. If the vector length exceeds 0.95, multiply all three coordinates by 0.95 divided by the length. Keep targets unrounded. Snap user input to 0.1 using the current UI rules.
4. Use Euclidean distance from guess to target. Award 100 at distance ≤0.15, 50 at ≤0.35, 20 at ≤0.60 and zero otherwise or for an unplaced word. Five words give a maximum of 500. Thresholds are inclusive. Use the first matching tier.

## Validation and provenance

answers/boards.json contains axes, candidate IDs and 185 expected target vectors across 37 boards. Expect errors below 0.000001. B09 lacks feet and jeans. Skip it. prompts/ holds blind sheets. Keep answers/ private during review. baseline_results.csv gives provisional checks. Rank tests exclude the anchor and count scores at least as high as the target. Direction margins use A minus B. Review cases have no pass flag. The native model passed 388/463 and 144/180 exploratory probes. The matched comparison in research/ passed 387/463 on 24,210 candidates. These are model diagnostics without human validation.

The reference engine is included for verification. The training checkpoint and unblended matrices stay offline. To add compass rows, regenerate from the local model using general_scores.query and update mystery, scores.bin, metadata, cache version and test fixtures together.

Credit English and Simple English Wikipedia contributors, [English snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.en), [Simple snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.simple), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), and [COCO Consortium train2017 captions](https://cocodataset.org/dataset/termsofuse.htm), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Text was cleaned, deduplicated, tokenized and modeled. See research/ for source manifests and settings. Retain source credits in release documentation.
