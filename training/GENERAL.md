# General 0 | Balanced English for Constellation

## Goal

A player should be able to place familiar words using everyday knowledge. The game needs both similarity (salmon and trout) and association (fish and water). The agriculture model learned some specialist meanings very well. All 240 agriculture scoring configurations still favored shrimp over water for fish. That example is a disputed human expectation and a useful diagnostic, not a rule to hard-code.

Start with one broad Wikipedia model. Later compare adding everyday English and using themed game vocabularies over the same embeddings. Keep the specialist agriculture model independent. All targets below are proposed starting points.

## Select the first 1,000 articles

Use the existing November 2023 English Wikipedia snapshot. Paths below are relative to `training/`. There are 41 Parquet shards under `data/wikipedia/original/` and 6,407,814 article records. The pinned revision and verification status are in `data/wikipedia/metadata/snapshot.json`. The project storage budget is 40 GB including temporary data. Check actual use before scaling. No new downloads are needed for the pilot.

Aim for 50 accepted articles per primary subject. Keep secondary tags for overlaps. One article counts once toward the total. The examples are starting concepts, not verified snapshot titles.

| Primary subject | Example concepts |
|---|---|
| Animals and wildlife | dog, elephant, salmon, butterfly |
| Food and cooking | bread, soup, kitchen, cheese |
| Nature and environments | ocean, forest, pond, desert |
| Human body and health | heart, tooth, sleep, hospital |
| Home and household objects | chair, bedroom, refrigerator, lamp |
| Transportation | bicycle, train, airplane, boat |
| Sports and recreation | swimming, tennis, camping, football |
| Technology and electronics | phone, computer, camera, battery |
| Science | light, gravity, magnet, sound |
| Earth and geography | mountain, island, valley, river |
| Weather and space | rain, snow, sun, moon |
| Occupations and workplaces | firefighter, teacher, office, factory |
| Clothing and appearance | shoe, coat, hair, hat |
| Art and entertainment | painting, film, theater, dance |
| Music and instruments | guitar, piano, drum, singing |
| Education | school, classroom, book, library |
| Society and relationships | family, friend, wedding, community |
| Tools and construction | hammer, bridge, ladder, brick |
| Agriculture and gardening | tractor, farm, flower, orchard |
| Travel and everyday places | hotel, beach, park, restaurant |

### Selection workflow

1. Put the curated concepts, intended senses, topic tags and alternate titles in a versioned seed file such as `selection/general_seeds.json`. Use a new general entry point. The existing agriculture category cache and domain regex bias selection toward farming.
2. Open `offline_index.INDEX` read-only. Resolve exact titles first, then use `offline_index.normalize` and indexed `pages.term` to find alternatives. Parenthetical senses share a normalized term. Look at actual titles and opening prose before choosing. Use `offline_index.read_articles` with shard, row group and position. Some prominent pages are missing and the extract lacks internal link targets.
3. Reuse `02_clean.py` and its structural checks, initially 100 words minimum. Prefer foundational concepts to biographies, organizations, events or narrow technical pages. Deduplicate IDs and repeated prose. Preserve rejected IDs and reasons. Where possible replace missing concepts with an appropriate alternate within the topic. Report shortfalls honestly.
4. Inspect article and token balance separately. Long articles can dominate even with equal counts. Report total and median length, top contributors, retained tokens and coverage per subject. Record any caps or sampling decisions. For later expansion use title neighbors, topical seed similarity, underrepresented concepts and broader categories when available. Keep a seeded random sample only as a comparison.
5. Suggested outputs under `data/general/generations/general-gen000/` are `members.json`, `ids.txt`, `review.csv` and `summary.json`. Include snapshot revision, ID, title, topic, secondary tags, selection method and reason. Use stable ordering and deterministic tie breaks. Verify the same inputs reproduce the same IDs.

### Reproduce the pilot

Run `.venv/bin/python select_general.py` from `training/`. This rewrites the four local reports in `data/general/generations/general-gen000/`. In [the seed file](selection/general_seeds.json), each subject has ordered rows of a concept followed by one or more approved Wikipedia titles. The subject and titles specify the sense. The selector checks the normalized index bucket for the exact spelling of each approved title. Unreviewed matches such as GRAPE for grape stay out. Tags describe selected overlaps and are incomplete.

The first 50 rows per subject have priority. Later rows fill open slots in order. Earlier subjects win duplicate IDs and identical cleaned prose after whitespace and case normalization. Review CSV rows represent title attempts, including unused reserves. Missing means the exact title was absent. The CSV includes leads for sense review. Only a subset of leads has been manually checked.

The first run retained 614 priority articles and 386 backfills. Each subject has 50 articles. Cleaned whitespace counts range from 125,771 for household objects to 314,699 for technology. No text was capped. Check balance again after tokenization. The manifest stores snapshot locations for rereading the prose.

## Training baseline

Use Python 3.11 in `.venv`. Consult `03_tokenize.py`, `corpus.py`, `train_gen51.py`, `phrases.py`, `evidence.py`, `04_train.py`, `train_constellation.py` and `constellation_context.py`. Reuse their functions where appropriate. Generalize corpus and selection arguments before using agriculture-only workflows.

- **New preprocessing work.** Store article, paragraph, sentence and token alignment, surface form, lemma, POS and punctuation boundaries. Preserve paragraph breaks during cleaning. Handle sentences crossing paragraph breaks explicitly and prevent phrases spanning them. Version the cache settings and test alignment, resume behavior and deduplication. The current v6 tokenizer drops paragraph boundaries and the derived v7 cache is tied to Gen 5. Gen 5.4 paragraph associations were reconstructed from the clean text.
- **Normalization.** Preserve separate proper keys such as `turkey_PROPN`. Recompute corpus-supported lemma repairs for the new selection. Test species, taxes, phosphorus, feces, crosses and regular plurals. Retain meaningful context words. Review the all-caps filter on general text because terms like DNA and TV can matter. Track removed forms. Keep spelling aliases separate from raw keys for the first baseline.
- **Phrases.** Start with two- and three-word noun phrases. Title-backed candidates require 10 mentions, 4 articles and 3 PMI bits per additional word. Others require 20 mentions, 8 articles and 6 bits. Reuse generic modifier, fragment and post-merge support checks. Save the resulting `phrases.json` beside the token manifest before using `--phrases`. The trainer alone does not discover phrases.
- **Support.** Start at 10 occurrences in at least 3 articles after merging. The General 0 manifest supplies both settings to `evidence.thresholds`. Legacy general manifests keep 5 and 1. `--min-count 10` alone does not enforce document support.
- **Fit.** Start fresh with Gen 5.4's Skip-gram, 150 dimensions, window 5, 20 epochs, 5 negatives, sample 0.0001, seed 42 and four workers. Multithreaded updates can vary. Save `models/general/general-gen000/` and `data/general/tokens/general-gen000/` with digests, timings, POS counts and provenance. Reload and check numerical validity, vocabulary frequencies, article support and representative neighbors. Keep artifacts local.

## Game and scoring

Keep three vocabularies independent. Search broadly for article concepts, learn from all useful context, then apply familiarity, concreteness, POS, spelling and role restrictions at export. The frontend owns final filters and combined-clue restrictions. Do not copy the agriculture exclusion list wholesale. The local training environment currently lacks `wordfreq`, which the game exporter imports. Existing static Zipf values cover only the agriculture game keys. Resolve the dependency when general frequency scoring is needed.

For each compass word and candidate, compare hub-corrected cosine with positive sentence and paragraph association. Count terms once per unit, compute the two association scores separately, then blend. Start at 35/32.5/32.5 and compare 20/40/40 plus a sentence-only control. See [the formula](handoff54/README.md#method-and-findings). Re-estimate all statistics on general data. The hub term cancels for a given candidate across opposing endpoints, though it influences neighbor selection. Evaluate actual positions with `../src/lib/constellation.ts`. Store sparse evidence offline and export only needed compass rows or theme packs. Avoid a dense vocabulary-squared browser matrix.

Use overlapping tags and reviewed templates. A category is the player's topic, a hidden theme selects a board, compass words define the axes, and five other words are placed. Try an animal habitat board with environments as endpoints and animals to place. Try situational themes such as camping, mixed-category daily boards and explicit contrasts. Antonyms can have similar embeddings. Use human review for contrasting axes and ambiguous words such as bat, mouse and bank. Sense-specific vectors are a later experiment.

## Evaluation and growth

- Draft 500–1,000 general expectations as a longer-term target. Establish a manageable first set before fitting. Split by theme or concept family into development and untouched evaluation cases. Include category similarity, everyday links, locations, functions, materials, products, occupations, ambiguity, contrasts, directional preferences and multi-axis placements. Keep labels out of training and selection scoring.
- Reuse the [review protocol](benchmarks/constellation/README.md) and [benchmark design](CONSTELLATION.md). Existing scripts assume the agriculture vocabulary, bundle and mystery rows. Parameterize these for general. Report missing words and ineligible placements separately. Compare on identical vocabulary and frozen boards where possible, then test fresh boards. Measure human agreement, errors by theme, points and the share of blind player guesses within 0.35. Report half and full sphere separately. Provisional key agreement and movement from another model are diagnostics.
- Cumulative article milestones are 1,000 → 2,500 → 5,000 → 10,000 → 25,000 → 50,000, optionally 100,000. Reassess coverage, storage and gameplay before increasing size. At 10,000 the initial balance target is about 500 per subject.
- Later compare matched token budgets of broader Wikipedia versus appropriately licensed everyday material such as Simple English Wikipedia, educational prose, fiction, recipes and instructions. Record source, revision, rights, attribution and duplicate overlap. Human association datasets, knowledge bases and general/specialist score blends remain exploratory. Keep evaluation data separate and verify permissions before use.

## Supplementary text pools

The local `data/general/supplements/` directory keeps each source separate. Each manifest records its download URL, rights, SHA-256, byte sizes and filter counts. Keep the original files for reproducibility, particularly the changing Tatoeba weekly export. The source URLs are also in [prepare_supplements.py](prepare_supplements.py). Use the original URL basename in each source directory except for Simple English, saved as `simple/simple.parquet`.

Run `.venv/bin/python prepare_supplements.py` from training to rebuild the pools from those files. It checks normalized whole records for duplicates within each source and against the pilot. Near duplicates, shared passages and overlap between supplementary pools need checking when mixing. Each row has an ID, reference, title and text.

- COCO Consortium captions (CC BY 4.0) use only train2017. Reference is the image ID. Sample by image to avoid repeated descriptions and keep captions separate for context scoring.
- Tatoeba uses English sentences from the CC0 export. Keep sentences independent. The available word count falls short of the proposed 800,000. Use the available pool without repeating sentences.
- Simple English Wikipedia contributors (CC BY-SA 4.0) use the pinned 20231101.simple extract. Reference is the article URL. Cleaning and the 100-word minimum match General 0.

Run `.venv/bin/python general_homographs.py` to inspect a targeted sample in `homographs.csv`. Offsets are relative to individual paragraphs. The key and POS are separate fields. The optional sense hints for bat, mouse and bank use nearby words within a sentence and may be wrong. No hints are used as training labels. The sample tests the parser and does not estimate accuracy or sense frequencies.

## General 0 preprocessing

Run from training with the pilot manifest and pinned snapshot available.

```bash
.venv/bin/python tokenize_general.py
.venv/bin/python general_coverage.py
```

The first command resumes v8 aligned checkpoints by ordered article IDs, then recomputes repairs, deduplication, phrases and post-merge support. It writes selection metadata under `data/general/tokens/general-gen000/`. Shared Parquet parts live in `data/wikipedia/tokenized/<settings digest>/`. Use `manifest.json` and `phrases.json` together. The digest of the pair is in `summary.json`. The trainer needs `--phrases` to reproduce support counts.

Each nonempty cleaned line starts a paragraph. Sentence fragments separated by a newline stay separate even without terminal punctuation. Each retained sentence has one paragraph index. Original tokens and character offsets into the cleaned article align with surfaces. Empty surface entries mark nonalphabetic boundaries, including numbers. Lemmas and POS align with nonempty surfaces. Alphabetic capitals remain available, with frequencies in caps.json. Original casing survives separately. The existing proper-name suffix remains. POS is a separate column, so noun and verb uses with the same key still share a baseline embedding. Same-POS sense hints remain experimental.

The pipeline reuses the project stem protections, Gen 5.1 corpus corrections, duplicate detection for sentences of eight or more words, and phrase fragment checks. A spelling-specific noun rule handles taxes when real taxis interfere. The pipeline rejects the suggested changes from emphasises to emphasis and from tenses to tens. Check audit.json for observed forms. Support requires 10 occurrences across at least 3 articles after phrase merging.

The second command compares exact keys in support.json with the [blind prompts](benchmarks/general/README.md). This is a coverage check before game vocabulary filtering. It does not apply spelling aliases, estimate placement quality or read the answer key.

## Fit and calculate General 0

Use the training environment and Node 24+ from this directory. The first command creates a fresh run and refuses to overwrite one. The remaining commands can be repeated against that saved model.

```bash
.venv/bin/python train_general.py
.venv/bin/python general_scores.py
.venv/bin/python benchmark_general.py
```

The model and run report live under `models/general/general-gen000/`. The scores subdirectory holds sparse positive associations in keys.json order, the hub vector and combined float32 rows in anchors.json order. The baseline uses 35% semantic similarity and 32.5% each for sentences and paragraphs. The context variant uses 20%, 40% and 40%. The sentence control uses 35% semantic similarity and 65% sentence association. Association units include both merged phrases and their constituent words, counting each key once. Scores omit self-association. Use general_scores.query for additional rows.

Benchmark ranks exclude the anchor and use the worst tied rank. Direction margins use the two endpoint rows and the same candidate column. Full vocabulary diagnostics include all supported keys, including proper names and function words. This pool is larger than the intended familiar game vocabulary, so pass counts are preliminary. No frontend filters, display aliases or human answers are applied. Boards with missing required keys are skipped as a whole. Half boards ignore the negative z field, consistent with the TypeScript implementation. Positions come from modelPositions in the game. No game assets are published.

## COCO supplement

This comparison adds one caption per represented training image. The source is the [COCO Consortium train2017 annotations](https://cocodataset.org/dataset/termsofuse.htm) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Text was deduplicated, sampled, tokenized, lemmatized and merged with phrases. No images or validation examples are used. The local pool manifest identifies the archive by SHA-256.

Run the following from training after preparing the pools and General 0. Use a subshell to keep the selection local. Training refuses to overwrite a saved model.

```bash
(
  set -e
  export GENERAL_SELECTION=general-gen000-coco
  .venv/bin/python prepare_coco.py
  .venv/bin/python train_general.py
  .venv/bin/python general_scores.py
  .venv/bin/python benchmark_general.py
  .venv/bin/python compare_coco.py
)
```

For each image the caption with the lowest SHA-256 of the string `42:<caption ID>` wins. The negative image ID identifies its document and the title identifies the caption. Each caption is a paragraph, and sentence boundaries stay within captions. Caption batches are interleaved with Wikipedia batches. The Wikipedia records, phrase dictionary, spelling repairs, support thresholds and trainer settings stay fixed. This tests adding data at fixed epochs, so training sees more tokens.

The scores directory contains full vocabulary results. Its matched subdirectory uses General 0's key order, vocabulary, hub reference pool and board scaling population for the new model. The per-question change CSV uses the original columns for Wikipedia and coco-prefixed columns for the supplement. Directional margin is endpoint A minus endpoint B. Review items are ungraded. Position shifts measure differences between models only.

## COCO dimensionality comparison

The 200-dimensional experiment uses the unmodified COCO selection. GENERAL_SELECTION chooses the token cache and GENERAL_RUN chooses a separate model output. These commands require the original 150-dimensional COCO run for comparison. Omit the training line when regenerating diagnostics for an existing model.

```bash
(
  set -e
  export GENERAL_SELECTION=general-gen000-coco GENERAL_RUN=general-gen000-coco-200
  .venv/bin/python train_general.py --vector-size 200
  .venv/bin/python general_scores.py
  .venv/bin/python benchmark_general.py
  .venv/bin/python compare_dimensions.py
)
```

The comparison checks the training settings, input digest, phrase dictionary, vocabulary order, anchor order and both sparse association matrices. The scores directory of the 200-dimensional model contains dimensions.json and one changes CSV per blend. Original columns refer to 150 dimensions and d200 columns refer to 200 dimensions. Both models use the full COCO selection vocabulary. The earlier Wikipedia comparison used a smaller set of keys. The raw cosine diagnostic omits the hub correction and both association terms.

## Tatoeba added to Wikipedia and COCO

This 150-dimensional experiment adds the local [Tatoeba English CC0 export](https://tatoeba.org/en/downloads) to the complete 150-dimensional COCO selection. The token cache uses the same spaCy pipeline, repairs, phrase dictionary, support thresholds and caption sample. The added entries are interleaved in batches with the parent checkpoints. No Simple English articles are included.

Run from training after preparing the Tatoeba pool and COCO selection. The comparison also requires the saved 150-dimensional COCO model and benchmark files.

```bash
(
  set -e
  export GENERAL_SELECTION=general-gen000-coco-tatoeba
  export GENERAL_RUN="$GENERAL_SELECTION"
  .venv/bin/python prepare_tatoeba.py
  .venv/bin/python train_general.py --vector-size 150
  .venv/bin/python general_scores.py
  .venv/bin/python benchmark_general.py
  .venv/bin/python compare_coco.py
)
```

Each retained Tatoeba entry counts as one document and paragraph. Some contain several sentences. New sentences are skipped if their sequence of case-folded alphabetic surface tokens has already appeared in the original selection or an earlier Tatoeba sentence. This can conflate differences in punctuation or numbers. The original selection is untouched. IDs use negative one billion minus the original sentence ID. The source archive and prepared pool hashes are in the token summary and manifest respectively.

The scores directory uses the entire new vocabulary. The matched subdirectory compares the same COCO keys and eligible boards with both models. The original CSV columns refer to COCO, and the tatoeba-prefixed columns refer to the new run. Repeating the scoring commands leaves the fitted weights alone.

## Simple English Wikipedia added to Wikipedia and COCO

This independent 150-dimensional run starts with the frozen General 0 + COCO token selection. Tatoeba and the 200-dimensional model are excluded. The source is [Simple English Wikipedia](https://simple.wikipedia.org/) by its contributors under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), from the pinned 20231101.simple extract. The local members.json lists source URLs. Text has been cleaned, tokenized, lemmatized, deduplicated and merged into phrases.

The first trial targets 1.2 million cleaned whitespace words. Exact approved titles from general_seeds.json take priority. For additional ordinary sentence-case titles, rank by the number of original Wikipedia pilot articles containing the corresponding supported key. Break ties by title and ID. Skip excluded titles and introductory references to multiple meanings. Accept the last whole candidate article. Before fitting, remove reviewed unrelated titles and possible lists of meanings identified from the lead. See excluded.json for the reasons. The final word count can fall below the target. The benchmark is not an input. Deterministic hash ordering spreads topics across checkpoints. Identical titles across editions are allowed. Repeated case-folded alphabetic sentence sequences are removed from the additions. Near duplicates can remain and differences in numbers or punctuation can be lost.

Each article is a separate document with its own paragraph boundaries. The internal ID is negative two billion minus the Simple English page ID. Use the same parent phrase dictionary, lemma protections, training settings and scoring blends. The selection summary records the source archive hash and the manifest records the pool digest.

```bash
(
  set -e
  export GENERAL_SELECTION=general-gen000-coco-simple-clean
  export GENERAL_RUN="$GENERAL_SELECTION"
  .venv/bin/python prepare_simple.py
  .venv/bin/python train_general.py --vector-size 150
  .venv/bin/python general_scores.py
  .venv/bin/python benchmark_general.py
  .venv/bin/python compare_coco.py
)
```

Run from training with the cached prerequisite pools and the original COCO run. Skip fitting when recalculating an existing model. The matched subdirectory of scores uses the COCO model's 18,129 keys, compass rows and board coverage. In changes CSVs the original columns describe COCO and the simple-prefixed columns describe COCO plus Simple English.

## Reproduce General 1

See [results](benchmarks/general1/results.md), [subject totals](benchmarks/general1/subjects.csv) and [benchmark instructions](benchmarks/general1/README.md). The 1,000 pilot pages stay first in the selection. Reserve titles and recurring subject-specific terms from pilot text supply 75 additions per subject from the pinned English snapshot. The 5,500-word limit applies to additions. Subject assignment is automatic with spot checks. Counts measure assigned topics and do not guarantee equal amounts of text or perfect topic relevance.

A keeps the original COCO sample. B takes a second distinct caption where available, keeping both in one image document with separate context boundaries. C adds the cleaned Simple English sample to B. All three use the same phrase dictionary, 150 dimensions, 20 epochs and merged-only association counts. The v9 files store merged sequences. Use the upstream token checkpoints for POS and surface alignment. Duplicate sentence filtering uses alphabetic signatures, which can collapse differences in numbers.

Run from training with the General 0 COCO model, merged-only reference scores, source pools, pinned index and pilot caches present. For existing fitted and scored runs, skip preparation and both fit and score commands. Keep the versioned benchmark files frozen.

```bash
set -e
.venv/bin/python select_general1.py
.venv/bin/python general1_inputs.py wiki
.venv/bin/python general1_inputs.py coco
.venv/bin/python general1_parts.py
.venv/bin/python prepare_general1.py
.venv/bin/python general1_cases.py
for run in general-gen000-coco general-gen001a general-gen001b general-gen001c
do
  (
    export GENERAL_SELECTION="$run" GENERAL_RUN="$run"
    if [ "$run" != general-gen000-coco ]; then
      .venv/bin/python train_general.py --vector-size 150
      .venv/bin/python general_scores.py
    fi
    .venv/bin/python benchmark_general1.py
  )
done
.venv/bin/python report_general1.py
```

## Reproduce General 2

See [benchmark design](benchmarks/general2/README.md) and [results](benchmarks/general2/results.md). Retain the General 1 selections, token checkpoints, original source pools, title index and models. The selector ranks terms from the pilot and the additional 1,500 Wikipedia articles. It retains all General 1 members and extends each primary subject from 125 to 250. Topic assignment remains automatic. The same COCO and Simple English source samples are reused. The Simple English sentences are deduplicated against the expanded Wikipedia text.

The new general scorer writes scaled uint16 CSR scores for both association matrices. Use association_storage.load for old or new files. Word2Vec and the indices retain their prior data types. Keep the earlier trained models frozen. To rerun just the benchmark, skip selection, preparation, fitting and scoring.

```bash
set -e
.venv/bin/python select_general2.py
.venv/bin/python prepare_general2.py
.venv/bin/python general2_cases.py
for run in general-gen001a general-gen001b general-gen001c general-gen002a general-gen002b general-gen002c
do
  (
    export GENERAL_SELECTION="$run" GENERAL_RUN="$run"
    case "$run" in
      general-gen002?)
        .venv/bin/python train_general.py --vector-size 150
        .venv/bin/python general_scores.py
        ;;
    esac
    .venv/bin/python benchmark_general2.py
  )
done
.venv/bin/python report_general2.py
```
