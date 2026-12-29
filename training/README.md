# Guess2Vec training notes

**Next project — General 0.** Start with the [next chat checklist](NEXT_CHAT.md) and [balanced corpus plan](GENERAL.md). Agriculture experiments through 5.5 are complete. See the [Constellation results](CONSTELLATION.md) and [preferred 5.4 playtest package](handoff54/README.md).

## Agriculture history

### Generation 5 training

`train_gen5.py` combined the 1,000 Gen 4.1 IDs with the 500 in `data/agriculture/retrieval/gen004-categories/selected.csv`. All 1,500 passed. Membership and preparation timings live in `data/agriculture/generations/clean-gen005/`. The tokenizer reused 1,000 format 6 records, processed 500 additions and recomputed unsupported stems and phrases on the combined corpus. Training started fresh with Gen 4.1 settings, without the Gen 4.2 spelling mapping or frontend restrictions. No next-round retrieval ran.

The run retained 2,861,173 words in 131,463 sentences. Ten passes over 2,802,805 merged tokens took 98.5 seconds and yielded 12,805 vectors including 1,482 two-word and 59 three-word phrases. Run `python train_gen5.py --verify-only` from training/ in the project environment to recheck the model and refresh `data/agriculture/tokens/clean-gen005/vocabulary.csv`. The Gen 4.1 column is blank for words without a previous vector. The Gen 5 count includes terms below threshold.


For frontend work use the [Constellation handoff](handoff54/README.md). The frontend developer controls playable vocabulary, filters and difficulty. The [two-clue guide](CLAUDE_PUZZLES.md) covers the earlier game.

## Generation 5.1 export history

The checked-in game uses 65% semantic and 35% sentence association per `static/data/meta.json`. The historical bundle description below records a different scoring mix.

**hybrid-5.1** supersedes hybrid-4.1 and the Gen 4 preview formula. The bundle lives at `models/agriculture/hybrid-5.1/` (git-ignored); see its `README.md`. It ships normalized Gen 5.1 vectors, hub values, a sentence-association matrix from 130,635 Gen 5.1 sentences (1,500 articles), spelling aliases, a dependency-free scorer, and a `model/` folder with the Gensim model, POS counts and key sources. Weights changed to 55% semantic and 45% context. Run `node check.mjs` inside it to verify the 60 expected top tens. The game export reads it:

`python -I export_game_data.py models/agriculture/hybrid-5.1 ../static/data` (with the Gen 4 handoff's `.venv` Python), then copy `static/data` into `prototype/mystery-word/data`. Cuts are matched by spelling, since numeric IDs change between releases. Keys new in 5.1 were screened with `models/agriculture/review/screen_new_keys.py` and `new_5_1_review.py`, which append to `selection/game_exclude.txt`. hybrid-4.1 stays in `models/agriculture/hybrid-4.1/` for comparison.

### Gen 4 package

The local handoff ZIP is `training/models/agriculture/pos-gen004-handoff.zip` from the repository root. Share it separately because Git ignores models, data and virtual environments. It contains the model, recorded settings, phrase spellings, POS counts, source IDs, pinned dependencies, this generation's puzzle guide and a runnable `preview.py`. The original model ZIP remains available as `pos-gen004-phrases.zip`.

## Measured generation history

Each row represents a fresh Skip-gram run on the cumulative agriculture set. Word counts precede phrase merging. Phrase vectors are included in the total vector count. Training time covers ten Word2Vec passes only.

| Generation | Articles | Retained words | Sentences | Vectors | Phrase vectors | Training |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 100 | 318,325 | 14,808 | 5,357 | 510 | 9.6 s |
| 1 | 200 | 544,922 | 25,321 | 7,651 | 979 | 18.6 s |
| 2 | 400 | 937,452 | 43,686 | 10,830 | 1,859 | 30.7 s |
| 3 | 700 | 1,421,099 | 65,551 | 14,427 | 2,934 | 47.0 s |
| 4 | 1,000 | 1,897,000 | 87,228 | 17,833 | 4,015 | 61.8 s |

Generation 4 reused 700 tokenized articles, added 300 and trained on 1,825,398 tokens per epoch after merging phrases. Of 5,083 detected phrases, 4,015 earned embeddings. The full run took 301.4 seconds, including 100.5 seconds to read candidate articles and index seed text, 31.4 seconds for sense comparison and 34.9 seconds for ranking. The earlier reranking of Generation 3 took a separate 172 seconds.

### Original title-only proposal for Generation 5

Doubling the expanded-title budget from 3,000 to 6,000 raised Generation 3's eligible additions from 196 to 315. This filled all 300 places for Generation 4. The same strategy now leaves a shortfall.

| Discovery source | Generation 5 candidates checked | Eligible |
|---|---:|---:|
| Exact titles | 7,734 | 52 |
| Expanded titles | 6,000 | 78 |
| Total | 13,734 | 130 |

The original title-only search was 370 short of the target. The separate category search below supplied the remaining candidates. The final selection includes 52 exact matches, 75 expanded titles and 373 category pages.

## What works today

| Component | What it does |
|---|---|
| [Environment check](check_environment.py) | Tests the pinned Python environment offline, including a tiny Word2Vec example. |
| [Downloader](01_download.py) | Checks space, resumes partial downloads and verifies file hashes, columns and article counts. |
| [Cleaner](02_clean.py) | Cleans prose and offers optional article filters with exclusion counts. |
| [Tokenizer](03_tokenize.py) | Benchmarks in memory or saves selected articles in resumable Parquet batches. |
| [Trainer](04_train.py) | Trains a fresh Skip-gram model from a completed selection. |
| [Evaluator](05_evaluate.py) | Compares Gen 4 rankings and checks concept coverage offline. |
| Scripts 06–09 | Placeholders for vocabulary selection, projection, puzzles and export. |

### What we downloaded

We keep one local copy of the [November 2023 English Wikipedia snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.en). Its 41 compressed Parquet files contain **6,407,814 articles in 11.63 GB**. Each record has an ID, title, URL and article text. The local manifest at `data/wikipedia/metadata/snapshot.json` records the revision, checksums and attribution.

Some articles, including the main Wheat and Soil pages, are absent from this extract. Their words still occur in other articles. The text lacks internal link targets, so discovery uses titles and context. We downloaded the whole snapshot so we can change our selections offline. **We plan to process only selected articles.** The project budget is 40 GB, including Python, the archive, processed data, models and temporary files.

### How an article becomes training data

1. PyArrow reads compressed data in batches. The benchmark samples across all 41 files.
2. The cleaner removes URLs, citation markers and trailing sections such as References. It keeps readable link labels and paragraph breaks.
3. For training, the optional filter flags empty pages, disambiguation pages, lists, indexes, timelines and short articles. The speed benchmark skips this filter.
4. spaCy splits the prose into sentences, identifies each word's part of speech and reduces words to their base forms. For example, “Farmers grow crops.” becomes `farmer grow crop`.
5. The tokenizer keeps the article ID, title and sentence boundaries. Each alphabetic token carries its lowercase base form and grammatical tag. Proper nouns and rare words remain available for later decisions.

Verbs and adjectives help Word2Vec learn which words occur in similar contexts. We'll use noun counts later to decide which words players can guess.

## What we measured

### Cleaning

We tried two minimum lengths on the same 1,230 articles. Both settings flagged 62 disambiguation pages and 23 lists or indexes.

| Minimum length | Short articles removed | Articles kept | Words kept |
|---|---:|---:|---:|
| 50 words | 192 | 953 | 523,498 |
| 100 words | 358 | 787 | 511,324 |

We chose **100 words** as the configurable starting point. Raising the threshold removed 166 more articles while losing about 2.3% of the words. We'll review short agriculture articles separately to see whether that rule loses useful specialist terms.

### Tokenization

The initial benchmark used an Intel Core i5-10310U with four cores and eight logical CPUs. We sampled three articles from each of ten randomly selected row groups per file, using seed 42. All runs processed 1,230 articles, 723,738 input tokens and 556,542 retained words.

| Workers | Input tokens per second | NLP time | Total benchmark time |
|---:|---:|---:|---:|
| 1 | 12,518 | 57.8 s | 63.7 s |
| 2 | 19,550 | 37.0 s | 42.5 s |
| 4 | 29,801 | 24.3 s | 29.7 s |
| 8 | 33,959 | 21.3 s | 27.1 s |

Four workers reached about 88% of the best throughput. Start with four for everyday use and try eight for unattended runs. These are short measurements from before the cleaner gained trailing-section removal. Total time includes sampling, cleaning and model loading. For measurements that include persistent storage and training, see the generation history above.

## General training plan

Follow [General 0](GENERAL.md) for selection and cumulative milestones. Begin with 1,000 cleaned articles across 20 subjects and draft the placement benchmark. General currently defaults to five occurrences in one document. Implement and verify the proposed ten occurrences across at least three documents before the baseline run.

## Reproduce the checks

Follow the [Python setup instructions](../README.md#2-python-environment-data-pipeline), then run these commands from the repository root.

```bash
cd training
source .venv/bin/activate
python check_environment.py
python -m unittest discover -s tests
```

To obtain or verify the local snapshot, run `python 01_download.py` from the same directory. This contacts Hugging Face and downloads up to 11.63 GB. Once the files are present, the benchmark runs offline.

```bash
python 03_tokenize.py --workers 4
```

The benchmark prints JSON. The original reports are local under `data/wikipedia/metadata/benchmark-*.json`. Git ignores the virtual environment, datasets and models. Keep future measurements in this guide with the sample size, settings and decision they informed.

## Save and train a selection

Run from `training/` with the environment active. For a separate manual run, supply `data/agriculture/ids.txt` containing whitespace-separated numeric Wikipedia IDs. This example trains the word-only baseline. The generation workflow below builds the phrase dictionary and enables `--phrases` automatically. IDs are deduplicated. No selection is made automatically.

```bash
python 03_tokenize.py --corpus agriculture --selection pilot --ids data/agriculture/ids.txt --workers 4
python 04_train.py --corpus agriculture --selection pilot --run-id pilot-01
```

- The tokenizer reads source IDs before fetching matching text. It applies the cleaner with `--min-words 100`. Excluded IDs keep a reason and no tokens. Missing source IDs block completion.
- Every 512 articles by default (100 in the generation workflow), it publishes a compressed file under `data/wikipedia/tokenized/`. Run one writer at a time. Repeat the same command after interruption. Completed batches are reused across selections with matching settings. Bump the cache format version when changing preprocessing logic.
- Each selection gets its own request, completed manifest and lemma counts in `data/<corpus>/tokens/<selection>/`. Use a new selection name when changing IDs or preprocessing. The trainer reads the selected sentences each epoch, including proper nouns for now.
- Models and run settings go to `models/<corpus>/<run-id>/`. Use a new run ID for every experiment. Training starts fresh. Only tokenization resumes.
- Defaults are `--vector-size 150 --window 5 --min-count 5 --negative 5 --sample 0.0001 --epochs 10 --workers 4 --seed 42`. For more repeatable comparisons set `PYTHONHASHSEED=42` before starting Python and use `--workers 1`. Multiple workers can change update order.

## Offline agriculture expansion

The [100 seeds](selection/agriculture_seeds.json) cover ten subjects. Each generation trains a fresh model on the cumulative selection and proposes another batch. All article text and titles come from the pinned snapshot. An optional cached category list adds a ranking bonus. No live service is needed during selection.

From `training/` with the environment active, use these commands one at a time.

| Command | Effect |
|---|---|
| `python offline_index.py` | Build the SQLite title index once and estimate background document frequencies from 5,125 sampled articles. |
| `python expand.py 0` | Process seeds, train both model variants and rank candidates for generation one. |
| `python expand.py 1` | Accept the previous proposal, reuse processed articles, train the cumulative phrase model and propose the next batch. |

Generations 0 through 4 have run locally. Generation 5 uses the separate train_gen5.py workflow. The legacy expand.py 5 command would select only 130 additions. Avoid regenerating earlier proposals once a later generation has accepted them. Remove any unwanted ID entries from `proposed.json` before starting the next round. Rerunning the previous round regenerates its proposal. Saved membership is fixed once a generation starts. The default additions are 100, 200, 300, 300 and then 500 per round. Override with `--add N` when generating a proposal. Thresholds can leave a batch short.

### How a phrase earns a vector

We retain sentence boundaries, surface forms, lemmas and POS tags. Discovery considers single common nouns and contiguous two- or three-word noun phrases ending in a common noun. Earlier words can be adjectives or nouns. Punctuation breaks a phrase. We require three mentions across two articles. Title matches require at least two bits of pointwise mutual information per additional word. Unmatched phrases require six mentions and five bits. These experimental cutoffs can miss rare phrases.

The phrase model combines longest matches such as `crop_rotation` before Word2Vec applies its frequency cutoff. The original sentences remain available. The dictionary records observed spellings for later display. Multiword guesses are planned alongside single words. The game vocabulary and interface still need implementation.

### How the next batch is chosen

1. Match the observed spellings and lemmas to local page titles. Exclude existing IDs. Rank concepts by document support, domain specificity, underrepresented vocabulary and similarity to seed vectors. The semantic coefficient grows from 0.02 at 100 articles to 0.20 at 1,000.
2. Inspect all matching senses of the top concepts (800 concepts by default for the seed round). Apply the structural cleaner, a farm vocabulary check and TF-IDF similarity to the original seeds. Score the opening separately so passing mentions carry less weight.
3. Prefer articles that add new context and strengthen smaller subject groups. Topic labels come from the closest seed and are approximate. The review records shortlisted IDs and reasons. Deferred articles can resurface.
4. Review the proposal for ambiguity, gaps and topic drift. Evaluate on independent examples before trusting the model to select large batches.

The first trial kept 318,325 words across 14,808 sentences. Its word model learned 4,723 entries. Its phrase model learned 5,193 entries including 510 phrases from 733 detected candidates. These are coverage measurements. They do not establish which model gives better guesses.

### Generation zero with separate proper nouns

The active series starts at `pos-gen000`. Earlier `g000` and `gen000` runs are historical trials. The active series uses its own membership lists, model directories and version 4 token cache. Generation one reads only the active proposal. The offline title index, background frequencies and 100 seed titles are unchanged.

Both training modes keep a suffix on tokens tagged as proper nouns. For example, `turkey` and `turkey_PROPN` now have independent vectors. A future guessing interface should keep their internal keys separate, offer clear display labels and avoid collapsing both into one lowercase lookup. POS tagging can make mistakes and does not separate every meaning of a common noun.

[Context comparison](senses.py) uses up to ten surrounding words on each side within the sentence, excluding the search term. It compares common noun usage against the opening 1,500 characters and full article using TF-IDF cosine similarity, weighted 60% and 40%. Parenthetical titles have no automatic penalty. Candidates below 40% of the best matching sense are deferred. The proper-name score is diagnostic. It uses nearby names when at least three distinct ones are available. Only the common-noun score influences agriculture discovery. Topic and structural checks still apply independently.

Each generation saves a timestamped timing report in seconds, including preparation, phrase discovery, model builds, disk reads, context comparison and ranking. Each model's `run.json` separates vocabulary construction, ten training passes and saving. A rerun marks existing models as reused and retains their original timings. Use the overall wall time for the invocation instead of summing nested measurements.

### Local relevance and optional category evidence

The current partial crawl covers 509 categories and 15,435 unique article IDs present in the November 2023 snapshot. The crawler starts with curated agriculture and related categories, follows approved branches breadth-first, skips cycles and stores the minimum depth and matching categories per ID. Only IDs found in the local title index enter the active bonus list.

From `training/`, `python agriculture_categories.py --cached-only` rebuilds the list using available responses without contacting Wikipedia. The default response directory is `data/wikipedia/metadata/category_responses/`. It stores checkpoints and an inventory with unmatched pages and excluded branches. The active file is `data/wikipedia/metadata/agriculture_categories.json`.

To resume online later, `python agriculture_categories.py` uses cached responses and requests missing categories up to depth three, targeting 30,000 local IDs. Use `--target` and `--depth` to change those limits. A short online run keeps the previous active file. Use `--fresh` for a new dated response directory. Keep the active file to reproduce the scoring inputs. Expansion itself works offline.

The selector screens the opening definition for off-topic subjects. It removes the candidate name from keyword evidence and checks for at least two distinct agricultural stems and support in at least 12% of prose paragraphs. It also requires either two distinct stems in the opening 1,200 characters or 30% paragraph coverage. The TF-IDF similarity thresholds are 0.10 against the top three seed articles on average and 0.085 for the best opening match.

Only surviving articles compete for novelty and balance. A matching Wikipedia page ID adds 0.08 once, regardless of how many categories match. Missing IDs keep the local score. The live list can differ from the November 2023 text. These thresholds and weights are provisional.

Each generation records the retrieval date and category counts in `category_source.json`. Compare `selected_without_bonus` with `status` in `ranking.csv` to see which choices changed. A blank baseline flag means the article was outside the local-only selection. Changes to an early pick can affect later diversity scores. If too few candidates qualify, the batch stays short.

### Controlled title expansion

Starting with the Generation 2 proposal, [title expansion](title_expansion.py) supplements exact title matches with one offline search of the SQLite index. It considers nouns and two-word phrases found in at least three member articles, including concepts with no standalone page.

- Match whole words in two- or three-word titles. Additional words must occur near the source concept or match the agricultural vocabulary. A small set of variants links forms such as *domesticated* and *domestic*.
- Skip existing member IDs and exact candidates. Limit each source to 15 related titles and check at most 6,000 extra titles or ten times the requested batch size, whichever is larger. Newly discovered titles cannot trigger another expansion in the same round.
- Compare exact and expanded contexts separately so the new titles do not change exact-match disambiguation. Both groups face the same structural, topical and seed relevance thresholds before competing for the same places.
- Read `candidate_counts.json` for totals by discovery method. In `ranking.csv`, `term` is the source concept, `discovery` identifies the method, and `title_support` records modifier evidence for expansion. Rows marked `below batch cutoff` passed the filters but fell outside this round's selection.

## Frozen Gen 4 gameplay review

Run from training/ with the environment active. These commands read the existing model and cache.

```bash
python 05_evaluate.py > data/agriculture/pos-gen004-review.csv
python 05_evaluate.py --pair flower honey nectar --pair tractor wheat "combine harvester"
python 05_evaluate.py --coverage aquaponics hydroponics aeroponics phosphorus feces molasses
```

The default CSV has 20 exploratory pairs × six variants × ten guesses. Targets are hypotheses, some informed by prior results. Rank uses the full eligible pool. Preview uses handoff scoring and eligibility with endpoint aliases removed. It reports the first matching target spelling and can show duplicate labels. Inspect the key column for the original row. Normalized chooses one row per label (exact spelling first, otherwise first in model order) and admits the three reviewed growing methods. Actions adds selected verb keys without separating senses. Phrases then removes four generic prefixes. From that pool, min10 requires ten uses and soft instead subtracts up to 0.04 each for low frequency and limited article support, decreasing linearly to zero at 20 uses and five articles respectively. Counts refer to the chosen vector alone.

On this sample, normalized and soft respectively placed 86 and 43 keys with fewer than ten uses in 200 top-ten slots. Frequency is a proxy for evidence. Assess familiarity and relevance separately with players. Compare actions against normalized to isolate verb inclusion, and soft against phrases to hold eligibility fixed.

The [label rules](gameplay.py) apply only to this evaluation. Cached surfaces confirm all 101 pre-merge fece tokens came from feces and all 81 phosphoru tokens from phosphorus. Aquaponics is a seed, with 27 noun tokens under aquaponics and another 58 under aquaponic before merging. For future preprocessing, protect reviewed surface spellings by POS before phrase discovery, preserve adjectives and proper names, version the cache and recheck concept coverage. For genuinely absent concepts, check local titles and related articles for relevant contexts across multiple sources before proposing additions.

## Pre-training audit on the same 1,000 Gen 4 articles

The frozen pos-gen004 numbers and discovery settings above describe the original run. The clean-gen004 selection uses cache format 6. Format 5 was an intermediate audit. No model or next-generation proposal is produced by these commands. Run from training/ with the environment activated.

```bash
python 03_tokenize.py --indexed --workers 4 --batch-size 8 --checkpoint-size 100 --corpus agriculture --selection clean-gen004 --ids data/agriculture/generations/pos-gen004/ids.txt
python audit_vocab.py
```

The tokenizer drops alphabetic all-caps tokens of length two or more before lowercasing and keeps a phrase boundary. This also drops legitimate abbreviations and Roman numerals. It checks final-s reductions against spaCy's noun and verb indexes, tries common plural alternatives and preserves uncertain forms. After selecting articles, it restores original lowercase spellings for proposed non-proper lemmas missing from both the dictionary and observed surfaces. The manifest records these decisions so cached batches remain reusable. Use corpus.rows to apply them. This can split valid unfamiliar inflections and cannot catch errors that produce another real word.

| Evidence required | Mentions | Articles | Minimum PMI per extra word |
|---|---:|---:|---:|
| Phrase with local title match | 10 | 4 | 3 bits |
| Phrase without title match | 20 | 8 | 6 bits |

Untitled phrases with generic modifiers are excluded. Recheck mention and article thresholds after longest-match merging so weak phrases release their components. For v6 agriculture the trainer defaults to 10 occurrences and at least three articles (all articles for smaller fixtures), measured after merging. The original count default remains five for other selections. These are provisional training choices. Gameplay restrictions and semantic groupings remain frontend decisions.

The audit outputs are under data/agriculture/tokens/clean-gen004/. vocabulary.csv compares every old model key and every new merged token, including peak single-article count. lemmas.csv compares changed non-proper forms before phrase merging. Its unsupported flag identifies unverified stems, not necessarily mistakes. caps.csv counts discarded spellings. phrases.json is the new merge dictionary. The new vocabulary has 9,724 entries including 1,042 phrases and covers 95.33% of post-merge occurrences. Compare rankings only after a separate training run with a fresh run ID. Do not rerun expand.py on frozen generations.

## Generation 4.1 results

The separate gen4.1 run used clean-gen004 and all 1,042 phrases including 42 triples. The same 1,000 articles produced 9,724 vectors in 67.4 seconds of training (ten epochs). No discovery or proposal followed. The original Gen 4 handoff remains unchanged. The standalone training command used was `python 04_train.py --corpus agriculture --selection clean-gen004 --run-id gen4.1 --phrases`. The run ID is now occupied.

Reproduce the 20-pair comparison without training from training/ with the environment active.

```bash
python 05_evaluate.py --run pos-gen004-phrases --shared > data/agriculture/pos-gen004-phrases-review.csv
python 05_evaluate.py --run gen4.1 --shared > data/agriculture/gen4.1-review.csv
```

Preview top-ten target hits rose from 7 to 8, and action-enabled hits from 9 to 11. When restricted to the same 4,693 action-enabled labels, hits went from 12 to 11. Combine harvester improved from tenth to first on that shared pool, while maize fell from fifth to sixteenth. Phrase occupancy in preview fell from 108 to 53 of 200 slots. The smaller vocabulary matters. These exploratory pairs and a single run do not establish an overall improvement in human playability.

## Generation 4.2 and scoring benchmark

One additional run on the same 1,000 articles used 100 dimensions, window 3 and 10 negative samples, compared with 150, 5 and 5 in 4.1. Both used ten epochs, four workers and seed 42. Training took 64.1 seconds and produced 9,693 vectors including 42 triples. No article search followed. The preparation and training commands below are historical. The run ID is occupied.

```bash
python spelling.py
python 04_train.py --corpus agriculture --selection spelling-gen004 --run-id gen4.2 --phrases --vector-size 100 --window 3 --negative 10
```

The spelling selection references the same cached articles. A manifest mapping of 202 observed variants applies after surface restoration and before phrase merging. Both spellings must occur. Proper keys remain distinct. The previous phrase dictionary is canonicalized with the same rules. The resulting POS counts, training stream and evidence counts use the normalized keys. The spelling rules are heuristics and can miss variants.

To repeat only the benchmark, run `OPENBLAS_NUM_THREADS=1 python scoring_benchmark.py` from training/ with the environment activated. Outputs in data/agriculture/scoring-4.2/ include summary.csv, rankings.csv, contrasts.csv and spellings.csv. The contrasts match clue pairs while toggling one scoring factor, pooling spellings, or switching the entire training configuration. The training contrast cannot isolate hyperparameters, spelling or multithreaded run variance.

- The original 20 targets and 40 additional targets in benchmark_pairs.txt are exploratory. The additional list was fixed before scoring. The shared actions pool contains 4,762 canonical labels including selected verbs. The broader pool contains 8,164 non-proper labels. Both exclude clue labels per round. Six targets filtered in the actions pool count as misses. Mean reciprocal rank (MRR) averages 1/rank, assigning zero to missing or filtered targets. Low-count slots count top-ten answers with fewer than 20 normalized occurrences.
- Gen 4.1 uses the canonical spelling's vector where available, otherwise the first observed model row in frequency order. The pooled control averages normalized variant vectors by training count and renormalizes. All runs share normalized labels and the same 4.2 evidence. The 4.1 baseline therefore differs from the earlier review.
- The semantic score equally weights normalized midpoint cosine and the weaker clue cosine. Hub correction optionally subtracts the candidate's mean cosine to its answer pool before endpoint exclusion.
- Count each clue and answer at most once per sentence, including pre-merge singles and merged phrases. For joint count J and expected count E under independence, use L = max(0, log2((J+1)/(E+1))). Pair association is J/(J+4) × L/(L+2). Context is the geometric mean across both clues. Support averages merged frequency capped at 20 and article count capped at 5, each scaled to 0–1.
- Weights are 0.6 semantic, 0.3 optional context and 0.1 optional support, divided by the active weight sum. All eight combinations include semantic scoring. The benchmark measures target retrieval on the training corpus, with no player ratings or held-out articles.

| Shared actions pool, top-ten hits out of 60 | 4.1 | 4.1 pooled | 4.2 |
|---|---:|---:|---:|
| Semantic only | 23 | 24 | 21 |
| + support | 28 | 28 | 26 |
| + hub | 33 | 33 | 36 |
| + support and hub | 31 | 31 | 35 |
| + context | 39 | 39 | 40 |
| + context and support | 38 | 38 | 39 |
| + context and hub | 39 | 39 | 39 |
| + all three | 39 | 39 | 39 |

Context raised hits from 12 to 26 on the additional 40 pairs for Gen 4.1 and from 10 to 26 for Gen 4.2. Prefer testing context first. Hub correction reduces low-count exposure but can displace strong specialist answers. Gen 4.2 combine harvester for tractor/wheat fell from sixth with context to 49th with context and hub correction.

## Hybrid scoring handoff

Run `OPENBLAS_NUM_THREADS=1 python scoring_benchmark.py --sweep` then `OPENBLAS_NUM_THREADS=1 python export_hybrid.py` from training/ with the environment active. Verify with `node models/agriculture/hybrid-4.1/check.mjs`. The [frontend guide](handoff/README.md) ships with models/agriculture/hybrid-4.1.zip. The sweep uses 65% semantic and 35% context, no support bonus, and hub multipliers 0 through 1 in steps of 0.1. Results are in data/agriculture/hub-sweep/. The winner by actions-pool MRR was 4.1 at 0.10. Full correction placed one more target in the top ten but three fewer first.

## Offline Gen 4 candidate review

Run `python retrieve_candidates.py` from training/ to rerank the original 130 eligible title hits together with unseen IDs from the local agriculture category cache. This uses the frozen pos-gen004 review and writes only to data/agriculture/retrieval/gen004-categories/. It preserves previous rejections. Category-only pages pass the same structural, topical and seed relevance checks but have no source term, so receive zero title priority and no sense score. The category bonus, novelty and topic balancing still apply.

The run found 1,608 eligible category pages out of 13,954 new IDs. The proposed 500 include 52 exact, 75 expanded and 373 category pages. Review selected.csv for topic drift and reserves.csv for 1,238 alternates sorted by seed relevance. Topic labels are approximate. These results are separate from the generation pipeline. Running expand.py 5 would still use the old 130.

Optional `python retrieval_titles.py` compares all three models using the original 11,255 source terms. It also generates a broader Gen 4 title backlog in new_titles.json. These titles have not been screened as a separate batch and can overlap the category results. Deduplicate against review.json before any further screening. The comparison measures vector coverage and overlap with old hits, not independent precision.

### Gen 5 hybrid benchmark and vocabulary review

Run `OPENBLAS_NUM_THREADS=1 python benchmark_gen5.py` from training/ in the project environment. Results live in data/agriculture/benchmark-gen5/. The first stage reproduces all 60 shipped top tens. The next three stages use 4,717 labels eligible in both generations. Switch vectors first (including their hub values), then switch sentence evidence. Finally expand to Gen 5's 6,181 eligible labels. Gen 5 evidence applies the handoff spelling aliases before merging the canonicalized Gen 5 dictionary. The extra playtest cuts were unavailable. The low-count threshold uses each evidence source's own merged counts, so corpus size affects that metric.

On 60 pairs, handoff and full Gen 5 each placed 17 targets first and 39 in the top ten. MRR was 0.40564 and 0.41000 respectively. Gen 5 vectors with the old evidence reached 0.42366 on the shared pool. Six targets were ineligible throughout. The benchmark is exploratory. Review comparison.csv, pool_changes.csv, surface_review.csv (includes legitimate inflections) and phrase_review.csv before updating the handoff.

### Gen 5.1 similarity experiment

`train_gen51.py` built a separate format 7 cache and clean-gen005-1 selection from the frozen Gen 5 manifest. All 1,500 IDs and training parameters stayed fixed. This run corrected eight ambiguous lemma mappings using corpus spelling frequencies, kept the first occurrence of repeated lowercase token sequences with at least eight words (828 repeats removed), and screened phrase boundaries. The duplicate signature uses blank markers for nonwords, so sentences differing only in numbers or punctuation types may collapse. Unique sentences from a dominant article retain full weight. The manifest lists the repairs. The generation folder records duplicate counts and boundary exclusions. Phrases followed by one noun in at least 80% of matches or preceded by a repeated word and adposition at that rate were excluded from merging. This test runs before overlap resolution. Yellow dwarf still survives. No topic or clue combination filters were added.

The model has 12,754 vectors including 1,532 phrases and 58 triples. Training took 92.9 seconds. Run `OPENBLAS_NUM_THREADS=1 python benchmark_gen51.py` from training/ with the environment active. See data/agriculture/benchmark-gen5.1/ for the paired results. The handoff remains unchanged. At 35% context, Gen 5.1 had 19 firsts and 39 top-ten hits versus 17 and 39 on Gen 5. The exploratory 45% context variant had 19 firsts and 40 top-ten hits. All variants used 10% hub correction. Six of 60 targets were ineligible. These are single training runs on familiar evaluation pairs.

### Gen 5.1 frontend export

The [Gen 5.1 handoff guide](handoff51/README.md) describes the 55/45 release. Rebuild with `OPENBLAS_NUM_THREADS=1 python export_gen51.py` after running `python benchmark_gen51.py --sweep`. The exporter verifies the extracted archive before publishing locally to `models/agriculture/hybrid-5.1.zip`. The older hybrid-4.1 archive is preserved.

## General 2C frontend package

See the [integration and scoring guide](handoff2c/README.md) and [comparison](benchmarks/general2/results.md). From training/ with the local 2C model and native benchmark files, run `.venv/bin/python export_general2c.py`. It checks the precomputed scores and tests the extracted ZIP with Node 26 before publishing `models/general/constellation-general-2c.zip`. Share that ignored archive separately. The exporter leaves static/data/ unchanged.
