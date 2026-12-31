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

   The game is always a half sphere, so z only goes up from the floor. There is no full-sphere mode.
3. **Words to place, one at a time.** There are five words, related to the theme or the compass words. Only the first is dealt at the start, at the origin and already selected.
4. **Placing.** The player drags the selected word's x/y/z arrows in steps of 0.1, inside the dome. **Next word** in the panel deals the next word at the origin. Any word already dealt can be clicked in the scene and moved again until Submit.
5. **Submit.** The button turns into Submit once all five are dealt. The model's positions (the "answers") fade in one at a time in accent red, 0.55 s apart, each with a line from the guess, the points on its label and the plot sound (`static/sounds/plot.mp3`), each a step higher than the last. The round score counts up as they appear. After the last answer, the round gets a sound for how it went: 200+ (about the player's top quarter) plays a rattle, a pop and a bright chord; 80–199 a single soft ding; under 80 a dull thud. The three ending sounds are synthesized in `src/lib/sounds.ts`; Play on the start screen plays `static/sounds/startup.mp3`, and each Next word click plays `static/sounds/guess.mp3`. The three files are from Pixabay (Pixabay Content License, credited on the About page). Timings and thresholds are at the top of the page script. The guess is scored by its straight-line distance from the answer:

   | Tier | Distance | Points |
   |---|---|---|
   | Bullseye | ≤ 0.15 | 100 |
   | Near miss | ≤ 0.35 | 50 |
   | Same region | ≤ 0.6 | 20 |
   | Far | > 0.6 | 0 |

   On top of the tier, a **direction bonus** rewards the right side even when the distance misses. The floor splits into four quadrants by the signs of x and y:

   | Bonus | Rule | Points |
   |---|---|---|
   | Same quadrant | x and y both on the answer's side | +10 |
   | Same half | only one of x or y on the answer's side (two quadrants) | +5 |

   The bonuses don't stack, and a coordinate of exactly 0 counts as neither side, so a word left at the centre earns none (`QUADRANT_BONUS`, `HALF_BONUS` in `constellation.ts`). The best possible round is 550 points. Replayed on 100 guesses from an earlier playtest, 39 earned the quadrant bonus and 47 the half bonus. The lead over a centre-only player grew slightly (2,335).

**The panel** is a small card at the top right:
- while placing, only the current word, its number (2/5) and one button (**Next word**, then **Submit**), so the card stays narrow
- during the reveal, the round score counting up and how many answers are in
- once the last answer is in, the card slides open to show the final score (out of 550), the scoring details (`≤0.15 +100 · ≤0.35 +50 · ≤0.6 +20 · quadrant +10 · half +5`), the total and **New round**


### Where the answer positions come from

1. **The model scores every pair of words.**
   - The release's score (General 2C) is `0.35 × (cosine similarity − 0.1 × hub) + 0.325 × sentence association + 0.325 × paragraph association`. Here, hub is a word's mean cosine against the whole vocabulary.
   - **The game re-blends it to lean on word2vec meaning:** `0.65 × (cosine − 0.1 × hub) + 0.35 × co-occurrence`, where co-occurrence is the average of the sentence and paragraph scores (`GAME_MEANING` in `src/lib/game.ts`).
     - Against the 55 saved guesses, 65% meaning gave the largest lead over a centre-only player: 710, against 680 with the release's 35%.
     - At 80% and 100% meaning the lead shrinks again, to 640 and 490.
   - Scores are the raw model blend. A word does **not** score 1 against itself, and the game must never force it to.
   - **Weak co-occurrence is ignored** (`MIN_CONTEXT = 0.05` in `src/lib/game.ts`). Each score splits exactly into a meaning part, `0.35 × (cosine − 0.1 × hub)`, plus a co-occurrence part. When the release's co-occurrence part is below 0.05, it counts as zero before re-blending.

     The reason: a rare word picks up that much credit from one or two chance sentences. Sandal (53 uses) never shares a sentence with *summer* but did with *winter*, so it landed on the winter side of a winter/summer axis at x = 0.53. Now it sits near the centre (0.05). Against the 55 saved guesses, points rose from 920 to 1,020, and the lead over a centre-only player from 640 to 680. Score rows are computed on first use and cached.
   - Only the 737 theme/compass words get full score lists (737 × 33,084, in the release's `scores.bin`). A compass word without a row can't be used.
2. **Each axis has one coordinate.** The coordinate is `tanh(1.5 × gap / scale)`, where:
   - `gap` is `score(word, + end) − score(word, − end)`
   - `scale` is the 98th percentile of |gap| across all 33,084 words

   tanh is a smooth S-curve, so strong leanings approach ±1 without being pinned there.

   This replaced "divide by the 90th percentile, then clamp to [−1, 1]" after the 2026-12-29 playtest. That rule pinned about half the answers into corners: almost every word in play is in the top 10% of gaps, so nearly all of them hit the clamp. With the new rule, the 50 saved guesses score 860 instead of 720, and corner answers drop from 24 to 15. A player who parks every word at the centre falls just as far behind as before.

   This isn't the release's reference rule, so playtest mode recomputes each board's targets instead of using `boards.json`.
3. **The z axis has no − end.** Its gap is `score(word, top word) − average score(word, the other four compass words)`. It goes through the same curve and stops at 0, the floor.
4. **Distance from the centre comes from rank (radial scaling).** Steps 1–3 set each answer's direction. Its distance is set by how strongly it leans compared with the board's related words (the top 40 of each compass word). The weakest of those sit at 0.45 from the centre, the strongest at 0.95, and the rest in between, on the curve `0.45 + 0.5 × rank^0.6`.

   Before this, a word leaning on two or three axes added up past 1 and was clipped to 0.95. Over 75% of playtest answers sat exactly on that cap, so answers always looked polarized. Replayed against the 85 saved guesses, radial scaling spreads answers the way the player places words: radius median 0.85 and 10th percentile 0.62, against the player's 0.85 and 0.61. It raises the player's points from 1,620 to 1,730 and keeps the lead over a centre-only player (1,270 vs 1,310). Pulling answers in further backfires. The tiers are absolute distances, so below a floor of about 0.35, parking every word at the centre beats playing.

   `RADIAL_V1` in `constellation.ts` holds the settings (rounds version `general-gen002c.3`). `LEGACY_RADIAL` turns it off and goes back to the 0.95 cap. The previous rounds file is kept at `training/models/general/review/rounds.general-gen002c.2.json`.

So a word's position does not say "how related is it to water". It says "is it more related to *water* than to the word at the other end of the axis?"

### How compass words and words to place are chosen

- **Theme and compass words** must have a `zipf` value of at least 3.5. In General 2C, words carried over from the previous game keep their real [wordfreq](https://github.com/rspeer/wordfreq) Zipf scores. New words get placeholder eligibility values, not English frequency:
  - benchmark words with 20 or more uses get 3.5
  - other benchmark words get 3.0
  - everything else gets 0

  This leaves 1,375 words eligible as compass words (629 of them have score rows) and 1,692 as words to place. Proper names (`_PROPN`, shown with "(name)") are all 0, so they never appear.
- **Compass candidates** are 8 common words drawn from the theme's 25 nearest words.
- **Axes** are built by trying different ways to pair those candidates. The best pairings are the ones where:
  - the two ends of an axis are opposites (their score lists are negatively correlated)
  - the axes don't overlap each other
  - the z word is different from the others

  - the two ends are the same kind of word (high vector cosine, as with hot/cold), weighted 1.5

  One of the 3 best is chosen at random.
- **Words to place** must:
  - have a Zipf score of at least 3.0
  - be in the top 25 of the theme or of a compass word
  - not be the same kind of thing as the theme or a compass word (vector cosine at most 0.6, so no toe on a foot axis)
  - not be the same kind of thing as another word in the round (cosine at most 0.45, so not five body parts)
  - be at least 0.35 from the centre
  - be spread apart from each other
  - have their plain meaning (vector cosine) lean the same way as their position on every axis they clearly lean on (0.2 or more). In the playtest, guesses matched the model's side 85% of the time when the two agreed and 50% when they didn't.

  The two cosine caps and the top-25 rule are "selection v2" (`SELECTION_V2` in `constellation.ts`, rounds version `general-gen002c.2`). On 60 test rounds they cut the closest pair of words in a round from 0.43 to 0.38 cosine, while each word's tie to the board stayed the same (best score 0.51). Requiring links to two compass words was tried and dropped: it made rounds slower and the words more alike. `LEGACY_SELECTION` turns v2 off and reproduces the earlier rounds exactly; the earlier files are backed up in `training/models/general/review/backup-before-selection-v2/`.

  At least two must sit between axes, and at least two must rise off the floor. At most one word per round may land in a corner (one coordinate ≥ 0.9, or both floor coordinates ≥ 0.6). Without that limit, 42% of random-round answers were corners; with it, 20%.

  Compass pairs in random rounds are still weaker than the hand-made boards. Their two ends average 0.26 vector similarity against the boards' 0.56. Compass words come from only 8 candidates near the theme, so true opposites are rarely available. A hand-picked list of opposite pairs among the 737 compass words would fix this.
- **Playtesting.** On the dev server (`npm run dev`), you play the generated rounds by default. Nothing is saved. The panel shows the round id, and the theme after Submit. Add `?playtest` to replay the release's fixed boards instead. Those boards are hand-made and each one is a single tight category (five fruits, five joints).
  - **Boards:** General 2C has 37 boards in `answers/boards.json`; B09 is left out by the release. Only the 18 half-sphere boards are played. They play in order and resume where you left off, and `?playtest=12` starts at the 12th board.
  - **Colours:** your dots are white and the model's answers are accent red. There are no expected or benchmark answers.
  - **Privacy:** the boards are only loaded on the dev server, never in a production build.

### The model behind it (General 2C, `general-gen002c`)

| Setting | Value |
|---|---|
| Method | word2vec **skip-gram** (`sg=1`), gensim 4.4 |
| Context window | 5 words each side |
| Dimensions | 150 |
| Epochs | 20, negative sampling 5, subsampling 1e-4 |
| Corpus | general English: English and Simple English Wikipedia plus COCO image captions. 904,329 sentences, 521,913 paragraphs, **about 14.4 million tokens** |
| Association | PMI-style counts of words sharing a sentence and sharing a paragraph, averaged |
| Game vocabulary | 33,084 keys, including phrases (`hot_dog`) and proper names; 737 have score rows |
| Model data | about 117 MB (`scores.bin` 97.5 MB, `vectors.bin` 19.9 MB), used only offline to build the rounds |
| Download | `static/data/rounds.json`, 2,000 precomputed rounds (a few hundred KB) |

The model passed 388 of 463 benchmark checks and 144 of 180 exploratory probes. These are model diagnostics with no human validation yet.

## 2. What we're trying to achieve

A player who knows ordinary English should be able to read the compass words and guess where each word goes. Their gut answer should land within a near miss of the model's answer.

That breaks down into three goals:

1. **Intuitive compass words.** They should be concrete and well known, such as *fish*, *tractor*, *milk* and *desert*. Abstract or technical words don't work. The two ends of an axis should feel like real opposites or contrasts.
2. **Intuitive words to place.** For each word, most players should agree which compass word it belongs near.
3. **Fair answers.** The model's position should match the reasons players use. Players use two kinds of reasons, and the model has to handle both:
   - **Same kind of thing (similarity).** Salmon is like trout. Players expect these close.
   - **Goes with / found with (relatedness).** Fish goes with water, cow with milk, bee with honey. Players expect these close as well, and this kind is where word2vec is weakest.

## 3. Why it can feel unfair

1. **Word2vec measures "used the same way", not "goes with".**
   - Skip-gram and CBOW both place words close when they appear among the same neighbouring words.
   - *Fish* and *salmon* can be swapped in the same sentence, so they end up close. *Fish* and *water* cannot, so they are further apart than players expect. (In General 2C, water ranks fish 338th and fish ranks water 164th of 33,084: related, but not close.)
   - A 5-word window makes this stronger: small windows learn "same kind of thing", and large windows learn "same topic".
2. **Co-occurrence is noisy for rare words.** A word seen only a few dozen times can pick up a strong link from one or two chance sentences (sandal with winter). The game now drops weak co-occurrence (`MIN_CONTEXT`) and leans on meaning (`GAME_MEANING`), but rare words are still the least reliable.
3. **Positions are relative.** A word goes toward whichever end of the axis it scores higher against. When the other end is a close cousin, a reasonable "goes with" link loses.
4. **Some compass words are generic or poorly paired.** Words that relate a little to everything make poor axis ends, and random rounds can't always find true opposites (their axis ends average 0.26 vector similarity against 0.56 on the hand-made boards).

## 4. Fixes

### Done in the game

- **Meaning-weighted scores:** 65% meaning, 35% co-occurrence, with weak co-occurrence dropped.
- **Answer positions:** tanh per axis, then radial scaling so answers spread like players' placements instead of sitting on the edge.
- **Word selection:** the meaning filter, the corner limit, axis-end kinship, and selection v2 (no two words of the same kind, none too close to a compass word).
- **Direction credit:** the quadrant (+10) and half (+5) bonuses reward the right side even when the distance is off.

### Training method: skip-gram vs CBOW

**Switching method alone won't fix "goes with".**
- **CBOW** predicts a word from its neighbours. It trains faster and smooths frequent words.
- **Skip-gram** predicts the neighbours from a word. It does better on rare words and smaller corpora, which is why General 2C uses it.

Neither method learns "goes with". What changes that is **window size and the data**, not the method.

Suggested experiments for the training collaborator:

| Change | Expected effect |
|---|---|
| Window 5 → 10–15 | Vectors become more about topic: fish moves toward water, pond, river |
| `sample` 1e-4 → 1e-3 | Frequent words like *water* keep more of their training examples |
| Try CBOW with window 10 as a comparison | Cheap check; keep whichever wins on the test set below |

### More and broader data

General 2C uses about 14.4 million tokens, which is small for word2vec (usually hundreds of millions to billions). Growing the corpus 10–50× with everyday text (Simple English Wikipedia, textbooks, how-to guides, recipes, image captions) is still the biggest lever, especially for rare words.

### A wider "goes with" signal

General 2C already averages sentence and paragraph co-occurrence and corrects cosine for hub words. Next:
- **Correct association for hub words too**, so frequent words have to earn a link instead of being weakly linked to everything.
- **Re-test the game split** (`GAME_MEANING`) whenever association improves.

### Dictionaries and knowledge bases

These give "goes with" links directly, written by people. That's exactly what the game needs.

| Source | What it gives | Use |
|---|---|---|
| [ConceptNet](https://conceptnet.io/) | Typed relations such as *AtLocation*, *UsedFor*, *PartOf*, *MadeOf*, *RelatedTo*, *Antonym* | Add a third "known relation" score, so fish–water, cow–milk and bee–honey get credit even if the corpus misses them |
| [WordNet](https://wordnet.princeton.edu/) | Synonyms, antonyms, "is a kind of" (hypernyms), "part of" (meronyms) | Pick opposite compass pairs from antonyms; merge synonyms |
| Wiktionary / dictionary example sentences | Short everyday sentences showing how words are used | Extra training text in plain English |
| [Concreteness ratings](https://link.springer.com/article/10.3758/s13428-013-0403-5) (Brysbaert et al., 40k words) | How concrete or abstract each word is | Keep compass words concrete |
| Pretrained general vectors (fastText Common Crawl, GloVe) | Word meanings learned from huge everyday-English text | Blend with the model, limited to our vocabulary |

A combined score could look like:

```
score = a × similarity  +  b × co-occurrence  +  c × known relation (ConceptNet/WordNet)
```

Check the licence of each source before shipping. ConceptNet is CC BY-SA 4.0, and WordNet has its own permissive licence.

### A test set of pairs players would expect

General 2C ships blind prompt sheets in `prompts/` (word judgments and board placements) and 37 answer boards. Have 3–5 people who don't work on the project fill in the sheets. Their answers are what the game should match, and every new model or weight change can be scored against them.

### Still open in the game

- **Compass words:** leave out generic hub words, require a minimum concreteness rating, and prefer real opposites (a hand-picked list of opposite pairs among the 737 compass words).
- **Words to place:** only use words where the model is clearly decided (the best compass word wins by a clear margin).
- **Explaining the answer after Submit:** show each word's top compass word and scores, so players see why.

## 5. Recommended order

1. **Human answers** to the release's blind sheets, so the benchmark counts as validated.
2. **Compass pairs:** opposite pairs and a concreteness floor for compass words.
3. **Training experiments:** a larger window, then a larger everyday-English corpus.
4. **Known relations:** a ConceptNet/WordNet score, or blended pretrained vectors.

## Precomputed rounds

Like Wordle's answer list, every round is built ahead of time. `training/build_rounds.ts` loads the release's model data, runs the same engine (`constellation.ts`, `game.ts`) and writes 2,000 finished rounds (compass words, the five words and their answers) to `static/data/rounds.json`, with at most 4 rounds per hidden theme. The browser downloads only that file and draws a random round it hasn't played yet (tracked in local storage). It also writes the 18 half-sphere playtest boards to the release's `playtest_rounds.json`, which stays private.

Whenever the engine constants or the model change, rebuild the file (see [PIPELINE.md](PIPELINE.md)) and bump `ROUNDS_VERSION` in `src/lib/rounds.ts`, which also busts the browser cache.

## Related files

- `src/lib/Game.svelte`: the game, 3D scene, guess panel and reveal (mounted by `src/routes/+layout.svelte`, so it keeps its state on About/Contact)
- `src/lib/constellation.ts`: compass choice, words to place, answer positions, scoring
- `src/lib/game.ts`: the model data types and the score re-blend (used by the round builder)
- `src/lib/rounds.ts`: the precomputed round format and loader (`ROUNDS_VERSION`)
- `src/lib/playtest.ts`: loads the fixed playtest boards (`?playtest`, dev server only)
- `src/lib/sounds.ts`: reveal and score sounds
- `training/build_rounds.ts`: builds `static/data/rounds.json` and the playtest boards from the release data
- `static/data/rounds.json`: the only game data the browser downloads
- `training/models/general/constellation-general-2c/`: the current release (git-ignored), with its README, `check.mjs`, reference engine, research data, blind prompt sheets and answer boards
