# Constellation: game design and model notes

The home page of Guess2Vec is a 3D word-placement game called Constellation. This document covers:
- how the game works now
- what it should feel like to play
- why it sometimes feels unfair
- what to change in the model, the data sources and the game to fix that

## 1. How the game works now

### A round

1. **Theme.** The game picks a theme word, for example *mosquito*. The theme is hidden until Submit.
2. **Compass words (boundary words).** These are five words at the ends of the axes:
   - one at each end of the x axis
   - one at each end of the y axis
   - one at the top of the z axis

   The game uses a half sphere, so z only goes up. Add `?full` to the URL for the full sphere, which has six compass words and a −z end.
3. **Words to place.** The player gets five words related to the theme or the compass words. Each word starts at the origin.
4. **Placing.** The player selects a word and drags its x/y/z arrows in steps of 0.1, inside the sphere.
5. **Submit.** The model's position (the "answer") for each word appears, with a line from the guess to the answer. The guess is scored by its straight-line distance from the answer:

   | Tier | Distance | Points |
   |---|---|---|
   | Bullseye | ≤ 0.15 | 100 |
   | Near miss | ≤ 0.35 | 50 |
   | Same region | ≤ 0.6 | 20 |
   | Far | > 0.6 | 0 |

   The best possible round is 500 points.

### Where the answer positions come from

1. **The model scores every pair of words.**
   - The score is `0.65 × (cosine similarity − 0.1 × hub) + 0.35 × association`.
   - Scores are divided by a fixed ceiling (0.988), so they top out at about 1.
   - Only the 431 theme words get full score lists; these are precomputed in `static/data/scores.bin`.
2. **Each axis has one coordinate.** The coordinate is `score(word, + end) − score(word, − end)`, divided by the 90th percentile of that difference across all words, then clamped to [−1, 1].
3. **The z axis has no − end.** Its coordinate is `score(word, top word) − average score(word, the other four compass words)`, clamped to [0, 1].
4. **Positions stay inside the sphere.** Any position farther than 0.95 from the centre is pulled in to 0.95.

So a word's position does not say "how related is it to water". It says "is it more related to *water* than to the word at the other end of the axis?"

### How compass words and words to place are chosen

- **Theme and compass words** must be common English words, with a [wordfreq](https://github.com/rspeer/wordfreq) Zipf score of at least 3.5.
- **Compass candidates** are 8 common words drawn from the theme's 25 nearest words.
- **Axes** are built by trying different ways to pair those candidates. The best pairings are the ones where:
  - the two ends of an axis are opposites (their score lists are negatively correlated)
  - the axes don't overlap each other
  - the z word is different from the others

  One of the 3 best is chosen at random.
- **Words to place** must:
  - have a Zipf score of at least 3.0
  - be in the top 40 of the theme or of a compass word
  - be at least 0.35 from the centre
  - be spread apart from each other

  At least two must sit between axes, and at least two must rise off the floor.
- **Dev tool.** It removes words from every one of these roles. Run `npm run dev`, or add `?dev` to the URL.

### The model behind it (hybrid-5.1)

| Setting | Value |
|---|---|
| Method | word2vec **skip-gram** (`sg=1`), gensim 4.4 |
| Context window | 5 words each side |
| Dimensions | 150 |
| Epochs | 10, negative sampling 5, subsampling 1e-4 |
| Corpus | agriculture text: 130,635 sentences, **about 2.8 million tokens** |
| Association | counts which words appear in the same sentence, as a PMI-style score |
| Game vocabulary | 1,441 words, 431 of them can be a theme or compass word |

## 2. What we're trying to achieve

A player who knows ordinary English, but no agricultural science, should be able to read the compass words and guess where each word goes. Their gut answer should land within a near miss of the model's answer.

That breaks down into three goals:

1. **Intuitive compass words.** They should be concrete and well known, such as *fish*, *tractor*, *milk* and *desert*. Abstract or technical words don't work, such as *sustainability*, *certification* and *percolation*. The two ends of an axis should feel like real opposites or contrasts.
2. **Intuitive words to place.** For each word, most players should agree which compass word it belongs near.
3. **Fair answers.** The model's position should match the reasons players use. Players use two kinds of reasons, and the model has to handle both:
   - **Same kind of thing (similarity).** Salmon is like trout. Players expect these close.
   - **Goes with / found with (relatedness).** Fish goes with water, cow with milk, bee with honey. Players expect these close as well, and this kind is where the model fails most.

## 3. Why it feels unfair right now

### Example: *fish* near *water*

| Measure | Value |
|---|---|
| Similarity score of fish and water | 0.30 |
| Rank of *fish* among *water*'s nearest words | 213th of 1,441 |
| Rank of *water* among *fish*'s nearest words | 128th |
| *water*'s nearest words | surface_water, evaporation, percolation, groundwater, rainwater, irrigation |
| *fish*'s nearest words | fish_farming, salmon, trout, crustacean, aquaculture, carp |

In one round, *water* was at −y and *shrimp* was at −x. Fish scored 0.58 against shrimp and only 0.29 against water, so the answer put fish next to shrimp. A player puts fish next to water.

### Root causes

1. **Word2vec measures "used the same way", not "goes with".**
   - Skip-gram and CBOW both place words close when they appear among the same neighbouring words.
   - *Fish* and *salmon* can be swapped in the same sentence, so they end up close. *Fish* and *water* cannot, so they don't.
   - A 5-word window makes this stronger: small windows learn "same kind of thing", and large windows learn "same topic".
2. **The corpus has a different idea of what common words mean.**
   - In agricultural papers, *water* means irrigation, soil moisture and hydrology, not where fish live.
   - Players think in everyday English. The most common words clash the most: water, soil, plant, animal and growth.
3. **The corpus is small.** About 2.8 million tokens is small for word2vec, which is usually trained on hundreds of millions to billions of tokens. A word like *fish*, which comes up mainly in a few aquaculture papers, gets a narrow, one-topic vector.
4. **"Goes with" links get too little weight.**
   - The association signal is the right idea: it counts words appearing in the same sentence. But one sentence is a narrow window. And *water* appears with almost everything, so no single partner stands out.
   - Changing the game split from 55/45 to 65/35 (to favour similarity) weakened these links further.
5. **Positions are relative.** A word goes toward whichever end of the axis it scores higher against. When the other end is a close cousin (shrimp), a reasonable "goes with" link (water) loses.
6. **Some compass words are generic.** Words that relate a little to everything (water, production, growth) make poor axis ends. They don't pull any word in strongly.

## 4. Fixes

### 4.1 Training method: skip-gram vs CBOW

**Switching method alone won't fix this.**
- **CBOW** predicts a word from its neighbours. It trains faster and smooths frequent words.
- **Skip-gram** predicts the neighbours from a word. It does better on rare words and small corpora, which is why it's the right choice for our 2.8 million tokens.

Neither method learns "goes with". What changes that is **window size and the data**, not the method.

Suggested experiments for the training collaborator:

| Change | Expected effect |
|---|---|
| Window 5 → 10–15 | Vectors become more about topic: fish moves toward water, pond, river |
| `sample` 1e-4 → 1e-3 | Frequent words like *water* keep more of their training examples |
| More epochs (20–30) while the corpus is small | More stable vectors for rare words |
| Try CBOW with window 10 as a comparison | Cheap check; keep whichever wins on the test set in 4.5 |

### 4.2 More and broader data

This is the biggest lever.
- **Grow the corpus 10–50×.**
- **Add everyday text, not only research papers.** For example:
  - extension and how-to guides
  - encyclopedia and Simple English Wikipedia articles on farm animals, crops, fishing and food
  - school textbooks
  - recipes, for food words

  These use words the way players do.
- **Fill topics the corpus barely covers.** These are aquaculture, fisheries, freshwater ecology, beekeeping, dairy and orchards. The fish/water problem comes from aquatic text being rare.

### 4.3 A wider "goes with" signal

- **Count paragraphs or whole documents as well as sentences.** A paragraph about fish farming mentions water many times even when the two words never share a sentence. Blend the two counts, for example 50% sentence and 50% paragraph.
- **Correct association for hub words**, the same way cosine is already corrected. Then *water* has to earn a link instead of being weakly linked to everything.
- **Re-test the game split.** If association gets better, 55/45 or 50/50 may suit players better than 65/35.

### 4.4 Dictionaries and knowledge bases

These give "goes with" links directly, written by people. That's exactly what the game needs.

| Source | What it gives | Use |
|---|---|---|
| [ConceptNet](https://conceptnet.io/) | Typed relations such as *AtLocation*, *UsedFor*, *PartOf*, *MadeOf*, *RelatedTo*, *Antonym* | Add a third "known relation" score, so fish–water, cow–milk and bee–honey get credit even if the corpus misses them |
| [WordNet](https://wordnet.princeton.edu/) | Synonyms, antonyms, "is a kind of" (hypernyms), "part of" (meronyms) | Pick opposite compass pairs from antonyms; merge synonyms; drop placed words that are near-synonyms of a compass word |
| Wiktionary / dictionary example sentences | Short everyday sentences showing how words are used | Extra training text in plain English |
| [Concreteness ratings](https://link.springer.com/article/10.3758/s13428-013-0403-5) (Brysbaert et al., 40k words) | How concrete or abstract each word is | Keep compass words concrete, which removes *sustainability* and *certification* |
| Pretrained general vectors (fastText Common Crawl, GloVe) or a sentence-embedding model | Word meanings learned from huge everyday-English text | Blend with the agriculture model, or use instead of it, limited to our vocabulary |

A combined score could look like:

```
score = a × similarity  +  b × co-occurrence  +  c × known relation (ConceptNet/WordNet)
```

Tune `a`, `b` and `c` on the test set below.

Check the licence of each source before shipping. ConceptNet is CC BY-SA 4.0, and WordNet has its own permissive licence.

### 4.5 A test set of pairs players would expect

Right now the model is only checked against its own top-ten lists, so nothing catches "fish is far from water". Build a list of 100–200 pairs, each with an expectation:

```
fish     water    should rank top 30
cow      milk     should rank top 20
bee      honey    should rank top 10
tractor  field    should rank top 50
salmon   trout    should rank top 10
desert   rain     should be far (opposite)
```

Add three-word placement checks as well: "with *water* on one end and *shrimp* on the other, *fish* should go toward…". Every new model, window size or weight change gets scored against this list, so tuning becomes measurable.

Have 3–5 people who don't work on the project fill it in. Their answers are what the game should match.

### 4.6 Game changes (possible today, no retraining)

These make the game fairer within the current model. They can't fix wrong answer positions.

**Compass words**
- Leave out generic hub words (water, plant, soil, animal, production, growth). Use the dev tool, or add a hub cutoff.
- Require a minimum concreteness rating.
- Prefer real opposites (WordNet antonyms) or clearly different categories (animal vs machine).

**Words to place**
- Only use words where the model is clearly decided: at least one axis is strongly one way, and the word's best compass word wins by a clear margin. A word that is close to two ends is a coin flip for players.
- Leave out words that are near-synonyms of a compass word. They're too easy.

**Scoring**
- **Direction credit.** Give partial points for the right side of each axis, even if the distance is off. Players get the "which way" right before the "how far".
- **Angle over distance.** Score the angle between guess and answer, plus a smaller penalty for distance from the centre. Then "it's about water" is rewarded even if the player pushed it too far.
- **Wider tiers for words the model isn't sure about** (where the answer is near the centre).

**Explaining the answer after Submit**
- Show each word's top compass word and the scores, for example "fish: shrimp 0.58, water 0.29". Players then see why, and dev review gets easier.

**Logging (later)**
- Record guesses against answers. Words that players get wrong over and over are the ones to remove or fix in training.

## 5. Recommended order

1. **Game, now.** Exclude hub words from the compass, add the margin rule for words to place, and show the explanation after Submit.
2. **Test set.** Build the pair list in 4.5 and score hybrid-5.1 on it as the baseline.
3. **Training experiments.** Try a larger window, a paragraph-level association and a different game split. Keep what improves the test set.
4. **Data.** Broaden and grow the corpus, especially everyday and aquatic text.
5. **Known relations.** Add a ConceptNet/WordNet score. Also try blending in general pretrained vectors if the agriculture-only model still misses everyday links.
6. **Scoring.** Try direction credit or angle-based scoring once the answer positions are trustworthy.

## Related files

- `src/routes/+page.svelte`: the game page, 3D scene and dev tool
- `src/lib/constellation.ts`: rounds, compass choice, answer positions, scoring
- `src/lib/game.ts`: data loading and lookup
- `training/export_game_data.py`: builds `static/data/` from a model bundle (score weights live here)
- `training/guess_vocab.py`, `training/selection/game_exclude.txt`: vocabulary rules and exclusions
- `training/models/agriculture/hybrid-5.1/`: current model bundle and its README
