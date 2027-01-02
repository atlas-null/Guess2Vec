# Constellation: game design and model notes

The home page of Guess2Vec is a 3D word-placement game called Constellation. This document covers:
- how the game works now
- what it should feel like to play
- why it sometimes feels unfair
- what to change in the model, the data sources and the game to fix that

## 1. How the game works now

### A round

1. **Theme.** The game picks a theme word, for example *mosquito*. The theme is hidden (the dev server shows it after the round).
2. **Compass words (boundary words).** These are five words at the ends of the axes:
   - one at each end of the x axis
   - one at each end of the y axis
   - one at the top of the z axis

   The game is always a half sphere, so z only goes up from the floor. There is no full-sphere mode.
3. **Five turns of place, then submit.** There are five words, related to the theme or the compass words. The board starts empty.
   - **PLACE WORD** puts the next word at the origin, selected (and plays `static/sounds/guess.mp3`).
   - The player drags its x/y/z arrows in steps of 0.1, inside the dome.
   - **SUBMIT** scores that word: the model's position (its "answer") fades in in accent red, with a line from the guess, the points on its label and the plot sound (`static/sounds/plot.mp3`), a step higher for each word. The word is then locked.
4. **Final tally.** After the fifth answer, the game counts all five again, one every 0.45 s with the same rising sound: each answer swells as it's counted and the round score counts up. Then the round gets a sound for how it went: 200+ (about the player's top quarter) plays a rattle, a pop and a bright chord; 80–199 a single soft ding; under 80 a dull thud. The three ending sounds are synthesized in `src/lib/sounds.ts`; Play on the start screen plays `static/sounds/startup.mp3`. The three files are from Pixabay (Pixabay Content License, credited on the About page). Timings and thresholds are at the top of the page script. The guess is scored by its straight-line distance from the answer:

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
- the word being placed (if any), a row of five progress squares and one button (**PLACE WORD**, then **SUBMIT**), so the card stays narrow. The squares run from white to accent red: outlined and faint until their word is placed, outlined in full while it's being placed, filled once it's scored, and enlarged while the final tally counts it
- during the tally, the round score counting up
- once every answer is counted, the card slides open to show the final score, the scoring details (`≤0.15 +100 · ≤0.35 +50 · ≤0.6 +20 · quadrant +10 · half +5`), the total and **New round**


### Where the answer positions come from

1. **The model scores every pair of words.** A score is the plain cosine of the two words' unit vectors (General 3C, 300 dimensions). There is no blending, hub correction or normalization. Cosine is symmetric, and a word scores 1 against itself; neighbour lists leave the word itself out. Score rows are computed from the vectors on first use and cached.
2. **Each axis has one coordinate.** The coordinate is `tanh(1.5 × gap / scale)`, where:
   - `gap` is `score(word, + end) − score(word, − end)`
   - `scale` is the 98th percentile of |gap| across all 168,255 keys

   tanh is a smooth S-curve, so strong leanings approach ±1 without being pinned there. The release's reference rule (divide by the 90th percentile, clamp to [−1, 1]) puts about 95% of answers on the edge, because almost every word in play is in the top 10% of gaps.
3. **Weak axes lean less (x and y).** Before the curve, a word's gap is multiplied by how related it is to the nearer end of the axis: a similarity of 0.15 or less gives no lean, 0.35 or more keeps the full gap, and it is linear in between. Without this, a word about equally unrelated to both ends still gets a visible lean from a tiny gap (*keg*: *ice cream* 0.296 vs *vinaigrette* 0.256). The scale is measured before the shrink. Settings: `WEAK_AXIS_V1` in `constellation.ts`.
4. **The z axis has no − end.** Its gap is `score(word, top word) − average score(word, the other four compass words)`. It goes through the same curve and stops at 0, the floor.
5. **Distance from the centre comes from rank (radial scaling).** Steps 1–4 set each answer's direction. Its distance is set by how strongly it leans compared with the board's related words (the top 40 of each compass word). The weakest of those sit at 0.45 from the centre, the strongest at 0.95, and the rest in between, on the curve `0.45 + 0.5 × rank^0.6`. Answers spread like players' placements (radius median 0.86, 10th percentile 0.67; only 2% on the 0.95 edge). Pulling answers in further backfires: the tiers are absolute distances, so below a floor of about 0.35, parking every word at the centre beats playing. Settings: `RADIAL_V1`.

So a word's position does not say "how related is it to water". It says "is it more related to *water* than to the word at the other end of the axis?"

### How compass words and words to place are chosen

- **Theme and compass words** must be in the release's theme/compass pool (1,548 words) and have a `zipf` value of at least 3.5. Words carried over from the earlier game keep their real [wordfreq](https://github.com/rspeer/wordfreq) Zipf scores; the release's other benchmark terms get 3.5 as an eligibility flag (not a frequency), and everything else 0. That leaves 1,519 possible themes and compass words and 2,055 possible words to place, out of 168,255 keys. Proper names (`_PROPN`, shown with "(name)") are all 0, so they never appear.
- **Neighbours are ranked among familiar words only** (the about 2,400 keys with a `zipf` value above 0). Ranked over the whole vocabulary, a word's top 25 would be names and rare words that can never be played.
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

  The two cosine caps and the top-25 rule are "selection v2" (`SELECTION_V2` in `constellation.ts`). On 60 test rounds they cut the closest pair of words in a round from 0.43 to 0.38 cosine, while each word's tie to the board stayed the same (best score 0.51). Requiring links to two compass words was tried and dropped: it made rounds slower and the words more alike. `LEGACY_SELECTION` turns v2 off.

  At least two must sit between axes, and at least two must rise off the floor. At most one word per round may land in a corner (one coordinate ≥ 0.9, or both floor coordinates ≥ 0.6). Without that limit, 42% of random-round answers were corners; with it, 20%.

  Compass pairs in random rounds are still weaker than the hand-made boards. Their two ends average 0.26 vector similarity against the boards' 0.56. Compass words come from only 8 candidates near the theme, so true opposites are rarely available. A hand-picked list of opposite pairs among the compass words would fix this.
- **Playtesting.** On the dev server (`npm run dev`), you play the generated rounds by default. The panel shows the round id, and the theme once the round is done. Add `?playtest` to replay the release's fixed boards instead. Those boards are hand-made and each one is a single tight category (five fruits, five joints).
  - **Boards:** the release has 87 boards in `answers/boards.json`; B09 is left out by the release. Only the 43 half-sphere boards are played. They play in order and resume where you left off, and `?playtest=12` starts at the 12th board.
  - **Colours:** your dots are white and the model's answers are accent red. There are no expected or benchmark answers.
  - **Privacy:** the boards are only loaded on the dev server, never in a production build.
- **Guess log.** Every finished round (board, compass words, the model's answers, your guesses, distances, points and rounds version) is saved by `src/lib/guesslog.ts` to this browser's local storage. On the dev server it is also appended to `guesses.jsonl` in the git-ignored release folder, through a small endpoint in `vite.config.ts`. A *Save guesses* link under the final score downloads the browser's log; it shows on the dev server, or on the live site with `?guesses`. The log is for checking whether answer placements are fair and for replaying guesses against engine changes.

### The model behind it (General 3C, `general-gen003c`)

| Setting | Value |
|---|---|
| Method | word2vec skip-gram |
| Context window | 10 words each side |
| Dimensions | 300 |
| Epochs | 10, negative sampling 10, subsampling 1e-4, min count 20 |
| Corpus | English and Simple English Wikipedia plus COCO image captions, **about 257 million tokens** |
| Score | plain cosine of unit vectors |
| Game vocabulary | 168,255 keys, including phrases (`hot_dog`) and proper names; 1,548 theme/compass candidates; about 2,400 with a familiarity value |
| Model data | about 200 MB of vectors in 21 parts, used only offline to build the rounds |
| Download | `static/data/rounds.json`, 2,000 precomputed rounds (about 435 KB) |

The release scored 449 of 500 direction checks. These are model diagnostics with no human validation yet, and the vocabulary is not content-moderated: review generated rounds before release.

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
   - *Fish* and *salmon* can be swapped in the same sentence, so they end up close. *Fish* and *water* cannot, so they are further apart than players expect. (Among the game's 2,440 familiar words, water ranks fish 58th and fish ranks water 75th: related, but not close.)
   - The 10-word window pushes toward "same topic", but small windows learn "same kind of thing" and the effect never goes away entirely.
2. **Rare words are the least reliable.** A word seen only a few dozen times gets a noisier vector. Even common words can surprise: *sandal* scores a little higher with *winter* than with *summer* (0.211 against 0.198).
3. **Positions are relative.** A word goes toward whichever end of the axis it scores higher against. When the other end is a close cousin, a reasonable "goes with" link loses.
4. **Some compass words are generic or poorly paired.** Words that relate a little to everything make poor axis ends, and random rounds can't always find true opposites (their axis ends average 0.26 vector similarity against 0.56 on the hand-made boards).

## 4. Fixes

### Done in the game

- **Answer positions:** tanh per axis, the weak-axis shrink, then radial scaling so answers spread like players' placements instead of sitting on the edge.
- **Guess log:** every finished round is saved for checking placements (see Playtesting).
- **Word selection:** familiar-only neighbours, the corner limit, axis-end kinship, and selection v2 (no two words of the same kind, none too close to a compass word).
- **Direction credit:** the quadrant (+10) and half (+5) bonuses reward the right side even when the distance is off.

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
score = a × cosine  +  b × known relation (ConceptNet/WordNet)
```

Check the licence of each source before shipping. ConceptNet is CC BY-SA 4.0, and WordNet has its own permissive licence.

### A test set of pairs players would expect

The release ships blind prompt sheets in `prompts/` (word judgments and board placements) and 87 answer boards. Have 3–5 people who don't work on the project fill in the sheets. Their answers are what the game should match, and every engine change can be scored against them.

### Still open in the game

- **Compass words:** leave out generic hub words, require a minimum concreteness rating, and prefer real opposites (a hand-picked list of opposite pairs among the compass words).
- **Words to place:** only use words where the model is clearly decided (the best compass word wins by a clear margin).
- **Explaining each answer after SUBMIT:** show each word's top compass word and scores, so players see why.

## 5. Recommended order

1. **Human answers** to the release's blind sheets, so the benchmark counts as validated.
2. **Compass pairs:** opposite pairs and a concreteness floor for compass words.
3. **Known relations:** a ConceptNet/WordNet score, or blended pretrained vectors.

## Precomputed rounds

Like Wordle's answer list, every round is built ahead of time. `training/build_rounds.ts` loads the release's model data, runs the same engine (`constellation.ts`, `game.ts`) and writes 2,000 finished rounds (compass words, the five words and their answers) to `static/data/rounds.json`, with at most 4 rounds per hidden theme. The browser downloads only that file and draws a random round it hasn't played yet (tracked in local storage). It also writes the 43 half-sphere playtest boards to the release's `playtest_rounds.json`, which stays private.

Whenever the engine constants or the model change, rebuild the file (see [PIPELINE.md](PIPELINE.md)) and bump `ROUNDS_VERSION` in `src/lib/rounds.ts`, which also busts the browser cache.

## Related files

- `src/lib/Game.svelte`: the game, 3D scene, guess panel and reveal (mounted by `src/routes/+layout.svelte`, so it keeps its state on About/Contact)
- `src/lib/constellation.ts`: compass choice, words to place, answer positions, scoring
- `src/lib/game.ts`: the model data types and cosine score rows (used by the round builder)
- `src/lib/rounds.ts`: the precomputed round format and loader (`ROUNDS_VERSION`)
- `src/lib/playtest.ts`: loads the fixed playtest boards (`?playtest`, dev server only)
- `src/lib/sounds.ts`: reveal and score sounds
- `training/build_rounds.ts`: builds `static/data/rounds.json` and the playtest boards from the release data
- `static/data/rounds.json`: the only game data the browser downloads
- `training/models/general/constellation-general-3c/`: the release (git-ignored), with its README, `check.mjs`, reference engine, research data, blind prompt sheets and answer boards
