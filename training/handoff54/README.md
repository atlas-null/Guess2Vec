# Constellation · Gen 5.4 handoff for the frontend developer and Claude

Start with **blend65** in data/. Also test **blend80** on the same placements. This is a data release for the existing Constellation engine. The developer owns the UI, game rules and playtest cuts.

## Integration

1. In an isolated playtest build, use data/ as the four-file replacement for static/data/. Set MODEL_VERSION in src/lib/game.ts to `constellation-5.4-blend65`. The page also uses that constant for cache busting. Keep the old build available as a control. Gen 5.4 retains the original 1,441 game keys and 431 compass rows in the same order.
2. For blend80, reuse words.json and vectors.bin with alternative/meta.json and alternative/scores.bin. The matching version is `constellation-5.4-blend80`. For side-by-side scoring load both matrices with explicit per-variant version checks, or use the fixed answer tables offline. Avoid mixing a metadata file with the other variant's scores.
3. scores.bin is little-endian float32, 431 × 1,441, with rows ordered by words.json mystery and columns by keys. Self-score is 1. vectors.bin is 1,441 × 150 unit float32. Existing modelPositions and scorePlacement in src/lib/constellation.ts apply without changes. Keep the game coordinate order x, y, z with z up, before the Three.js mapping.
4. Only the runtime data and blind prompts need to reach a player. Keep model/, research/ and answers/ out of public static assets. Hidden client data can be inspected. Prefer joining responses to the answer key offline or after the study. Do not show the theme, predicted placements or expected answers before submission.

## Fixed round protocol

Use prompts/rounds.json. Each of 60 rounds has an integer id (0–59), half, three axes in x/y/z order with pos and neg keys, and five ordered words. Half rounds 0–39 have null at negative z. Map keys to indices using words.json. Replay these exact boards without random generation or additional cuts. If a board is unusable, record the skip. The boards were drawn with seed 510 from the deployed Gen 5.1 game. This keeps the prompts identical across models. Test newly generated boards separately.

Record anonymous session ID, round ID, word key, player [x,y,z] or null, and optionally confidence and notes. Require 0.1 steps inside radius 1, z ≥ 0 for half mode. Null is unplaced. The origin is a valid coordinate. Save responses before revealing results. Have players answer once and compare that same guess against all variants.

Join answers/rounds.json on round id and word. Each entry includes the hidden theme and five placements. Each placement gives:

- expected — Codex's provisional intuitive position on the player grid, based on the displayed compass and word. These estimates were authored after model evaluation and are subjective. They are neither independent human labels nor a training target. 88 of 300 are marked lowConfidence. Report them separately.
- shipped51 — deployed model answer.
- blend65 and blend80 — both Gen 5.4 model answers, stored at full precision.

For each word report player-to-model, player-to-expected and model-to-expected Euclidean distances. Use exact model coordinates. Apply the game's tiers of 100 points through 0.15, 50 through 0.35, 20 through 0.60 and zero beyond. Sum five words for round totals out of 500. Record missing guesses separately and award zero game points. For playability compare paired player-to-model near-miss rates (distance ≤0.35), coverage and mean points, split by half/full and confidence. Human agreement takes precedence over the provisional key. Avoid revealing one model's answer before the player tries the other words. The CSV equivalents are prompts/blind_placements.csv and answers/placements.csv with blank player columns.

## Word judgments

prompts/questions.json contains Q001–Q140. Use prompts/README.md for instructions. Record response, confidence and optional notes by ID. answers/questions.json has the expected result and three model outputs for each ID. answers/expected.md is the readable key.

- Association (70) and similarity (40) ask about partner A in word's neighbor list. Expected is a maximum acceptable rank. Model rank is one-based, excluding self with worst tied rank. Ask for a rank band or unsure. Compare player and model bands and whether each meets the cutoff. Do not count unsure as disagreement.
- Direction (30) asks whether word leans to A or B. Expected is a letter. Model margin is score against A minus score against B. Positive favors A. The research files use preferred minus other instead. Accept tie and unsure. Keep the original A/B order when joining answers.

## Method and findings

The frozen 1,500 Wikipedia articles supplied 130,635 retained sentences and 63,266 paragraph units. Gen 5.4 is 150D Skip-gram with window 5, 20 epochs, five negatives and sample 0.0001. At the deployed 65% semantic, 35% sentence split, 5.4 passed 109/140 checks versus 104 for 5.1, 102 for 5.2, 100 for 5.3 and 103 for 5.5. Gen 5.4 doubled epochs relative to 5.1. One run per configuration limits causal conclusions.

For candidate x and compass m, let semantic = cosine(x,m) − 0.10 × hub[x]. Hub is the average cosine to the frozen benchmark answer pool using Gen 5.4 vectors. For each context unit type, count a word at most once per unit. With J shared units and E = count(x) × count(m) / number of units, L = max(0, log2((J+1)/(E+1))). The association is J/(J+4) × L/(L+2). A paragraph is a retained line of cleaned source text, so headings can count. Sentence evidence is more local. Paragraph evidence can connect terms in separate sentences. The blend averages the two association scores after normalization.

- blend65 = (0.35 semantic + 0.325 sentence + 0.325 paragraph) / score_ceiling
- blend80 = (0.20 semantic + 0.40 sentence + 0.40 paragraph) / score_ceiling

Use the per-variant ceiling in meta.json. It follows the experiment's Gen 5.1 reference minimum hub. A common scale and the same candidate hub penalty cancel in percentile-scaled axis differences. This is a single compass score, not the original two-clue midpoint formula.

| Gen 5.4 evidence | Passes at 65% context | Passes at 80% context | Moved at 65% | Moved at 80% |
|---|---:|---:|---:|---:|
| Sentence | 121 | 121 | 70 | 104 |
| Paragraph | 118 | 122 | 115 | 139 |
| Equal blend | 123 | 124 | 80 | 114 |
| Whole article | 99 | 99 | 149 | 174 |

Moved means farther than 0.35 from the shipped answer across 300 placements. It measures change, not accuracy. Whole articles gave weak discrimination. Paragraphs improved some specific links, such as tractor's rank against field from 71 to 34 at 65% context. The blend kept more of the useful local signal. Gen 5.4 blend80 tied Gen 5.3 with 90% paragraph context for the highest provisional total. Start with blend65 as it sacrifices one check for fewer large changes. All 240 configurations favored shrimp over water for fish. Ask humans before treating Q111 as settled. The tests were used for tuning. No player results are included.

research/results.csv summarizes all configurations. cases.csv and extended_cases.csv hold individual results. The three research matrices follow game score row order. gen5.4.bin is hub-adjusted semantic float64, sentence.bin and paragraph.bin are float32. All are little endian. model/ includes the full Gensim model, settings, phrase map, POS counts, original key sources and membership. Use trusted pickle files only. The 12,754 model keys include proper names and keys outside the game. Prefer the canonical vector if available, otherwise the first source row.

Source: English Wikipedia contributors, [November 2023 snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.en). See [Wikipedia attribution](https://en.wikipedia.org/wiki/Wikipedia:Copyrights).
