# Constellation evaluation and training plan

The primary metric is the fraction of blind placements within 0.35 of the answer. Report half and full sphere separately. Use the same human placements for each model. The original two-clue benchmark remains useful for that older game only.

## Reproduce the baseline

Run `node training/constellation_benchmark.mjs` from the repo root with Node 24+ and the local hybrid-5.1 bundle. The script checks every reconstructed 65/35 score against static/data within 1e-6. It uses the actual TypeScript round generator, geometry and scoring. It writes cases.csv, summary.json and blind_placements.csv in training/data/agriculture/constellation/. Static assets stay unchanged.

The case file contains 70 everyday associations, 40 similarity pairs and 30 directional preferences. They are provisional design hypotheses. Rank the partner against all other words in a compass row, excluding the compass itself and taking the worst tied rank. This explains a one-place difference from ranks including self. A direction passes when the word scores strictly higher against the preferred endpoint. These stress tests can include words that would not be drawn together. A contrast such as desert versus rain can be strongly associated even though the concepts contrast. Evaluate the intended direction instead of forcing all contrasts far apart.

Seed 510 generates 40 half and 20 full rounds on the shipped data. Freeze axes and words across the sweep. Movement counts compare answer displacement against the shipped positions, not human errors. The hub penalty on a candidate cancels when subtracting compass scores, including top versus equator. The common ceiling also cancels under percentile scaling. Tuning either alone should have negligible effect on fixed-board positions. They can still affect which words get drawn.

| Context weight | Association /70 | Similarity /40 | Direction /30 | Half moved >0.35 /200 | Full moved >0.35 /100 |
|---|---:|---:|---:|---:|---:|
| 35% shipped | 39 | 38 | 27 | 0 | 0 |
| 45% | 43 | 39 | 27 | 0 | 0 |
| 50% | 46 | 39 | 26 | 0 | 0 |
| 60% | 49 | 39 | 26 | 6 | 4 |
| 75% | 54 | 39 | 26 | 28 | 13 |
| 100% | 55 | 38 | 27 | 100 | 62 |

## Player validation

Give 3–5 independent players separate copies of the blind sheet, starting with the same ten rounds. Keep the theme and answers hidden. Use the actual drag grid. Enter numeric x,y,z in 0.1 steps and leave skipped rows blank. Keep the header and IDs. Save copies elsewhere because the template regenerates. Run `node training/constellation_benchmark.mjs player1.csv player2.csv` to score them. The sheet is plain CSV with unquoted keys. Report coverage alongside the placement rate and mean points. The script pools completed placements. Compare players separately too. Ask which compass terms were unfamiliar and whether multiple directions felt equally defensible. Mark disagreements before showing model results.

Use rounds 0–29 and 40–54 to tune. Reserve 30–39 and 55–59 for a final blind comparison using separate files. Collect fresh rounds for later iterations. Check human-to-human distance as a reference for ambiguity. A model cannot resolve a board players interpret differently. Review the worst regressions on the same words. Keep a second sample of newly generated boards for each finalist to catch changes in compass familiarity, axis overlap, failed rounds and word repetition.

## Controlled experiments

1. Test 65/35 against 55/45 and 40/60 on fixed boards first. Keep the vocabulary, axes, hub rule and sentence evidence fixed. Check geometry using actual positions. The z coordinate also uses percentile scaling in the shipped code.
2. Hold Gen 5.1 vectors fixed and test sentence evidence against a 50/50 blend with paragraph evidence. Reconstruct real paragraph boundaries from the local snapshot, since the token cache stores sentences. Count each word once per paragraph and recompute expected counts on that unit. Inspect the separate fish/water and fish/shrimp scores. Pure sentence association still prefers shrimp by 0.162.
3. Train one-factor comparisons on the same 1,500 articles. Start with Skip-gram window 10 versus 5, keeping 150 dimensions, ten epochs, five negatives and sample 1e-4. Separately test sample 1e-3 and 20 epochs. Compare CBOW at window 10 with Skip-gram at 10. Repeat finalists across three seeds. Match vocabulary by canonical key, report missing words and avoid silently dropping failed cases.
4. Test equal-token additions of everyday text versus more specialized agriculture prose. Include aquatic habitats, orchards, animals and food. The source corpus is Wikipedia. Check source rights and deduplicate before training. Keep evaluation labels out of training. Avoid word-specific boosts based on the provisional test.
5. Select on held-out human near-miss rate with mean points, per-theme regressions and similarity/association results as guardrails. Report uncertainty by resampling whole rounds. Keep the shipped weights if the evidence is inconclusive.

## Gen 5.2–5.5 experiment reproduction

Use the project Python environment and Node 24+ from training/. The local model archives and pinned snapshot must be present.

1. `python train_constellation.py` builds the Gen 5.1 merged token stream once in RAM. Each new model starts fresh. Completed runs are verified and reused.
2. `python constellation_context.py` recovers original paragraph membership by matching each retained sentence's alphabetic surface sequence in order against the cleaned article. It skips gaps left by deduplication. Each nonempty retained line is a paragraph proxy, including short headings. If identical passages recur within an article, the first available match wins. A merged term straddling lines gets no paragraph match. Sentence and article matrices retain that phrase. Units with no game terms count toward the denominator.
3. `OPENBLAS_NUM_THREADS=1 python constellation_vectors.py` checks vocabulary and counts and calculates each model's cosine and hub contribution using the frozen Gen 5.1 spelling mapping and answer pool.
4. `node constellation_benchmark.mjs --experiments` checks reconstructed sentence evidence against the deployed bundle and evaluates the full grid. Optional reviewer CSV paths follow the flag. Use `python constellation_review.py` to regenerate the blind and keyed question lists.
5. Under data/agriculture/constellation/experiments/, summary.json contains counts and cases.csv contains individual ranks or signed margins. Direction uses the raw difference before percentile scaling and sphere clamping. This preserves the sign. The 300 displacement checks use the TypeScript geometry on frozen boards. The movement columns measure sensitivity, not fairness.

Use the same association transformation as Gen 5.1 with unit-specific marginals and joint counts. The blend averages sentence and paragraph association scores after transformation. Context weight is its share of the total. Each semantic term retains the 0.10 hub adjustment. All candidate scores use the shipped common ceiling to isolate weights. A positive common scale cancels in ranks, directions and percentile-scaled positions. No evaluation labels enter training. No new external text or general-English model is included.

Run `node constellation_benchmark.mjs --extend` to evaluate 65–100% context in 5-point increments. Run `python constellation_report.py` after both sweeps to create results.csv, reviewer.zip and organizer.zip. A 100% context score ignores vectors, so those rows repeat across models. Ranking checks use each group's specified rank cutoff. Total passes weight each item equally, not each group equally. Prediction changes are measured against the original 300 positions. The test measures agreement with a provisional key. Similar counts do not establish a statistically reliable winner.

## Results on the frozen game

At shipped 35% sentence context, total passes out of 140 were 104 (5.1), 102 (5.2), 100 (5.3), 109 (5.4), and 103 (5.5). At the two highest scoring configurations, Gen 5.4 with 80% blended context and Gen 5.3 with 90% paragraph context both passed 124. These moved 114 and 158 of the 300 shipped targets beyond 0.35 respectively. Gen 5.4 at 65% blended context passed 123 and moved 80. Start player comparisons there and include the current game as a control. No tested configuration preferred water to shrimp for fish. Keep this disputed direction on the human sheet. The complete model and scoring grid is in [results.csv](benchmarks/constellation/results.csv).
