# Guess2Vec | Resume after Generation 4

Read this first, then [training notes](README.md) and [frontend handoff](CLAUDE_PUZZLES.md) as needed. Use `training/.venv/bin/python` (3.11) from the repo root. The tokens, model and ZIPs are ignored by Git and present in this workspace only. No generation or scoring changes were made during this diagnosis.

## State and responsibilities

- Agriculture only. Generation 4 used 1,000 articles. The 150D Skip-gram model has 17,833 entries including 4,015 phrases. See `training/models/agriculture/pos-gen004-phrases/w2v.model` and sibling `run.json`. The developer has a full-model handoff via `pos-gen004-handoff.zip` and owns puzzle rules and frontend implementation. The real frontend scoring code and developer's failed puzzle list were not supplied.
- Gen 5 is untrained. Only 130 of 500 desired additions qualified. Don't advance automatically. The priority is diagnosing unintuitive answers. Keep Generation 4 as a frozen comparison. Data under `training/data/agriculture/tokens/pos-gen004/` includes the manifest and pre-merge POS counts. Use `wv.get_vecattr(key, "count")` for post-merge training frequency. Count distinct articles using `corpus.rows` with words, pos and surfaces and `phrases.merge` with the saved dictionary. Exclude endpoints and aliases when ranking.
- Use the ZIP's preview.py as a baseline only. It allows every phrase and singles with noun share >=70%, excludes _PROPN, and equally weights midpoint cosine and the weaker clue cosine. Keep turkey and turkey_PROPN separate.

## Local diagnostic

All 276 unordered pairs from hay, cattle, wheat, bread, tractor, harvest, cow, milk, flower, honey, soil, water, sheep, wool, bee, pollinator, farm, seed, crop, grain, corn, plough, barn, grass. This probes exposure, not playability. Many pairs are arbitrary. No causal finding or measured human accuracy.

| Group | Share of 9,424 eligible keys | Share of 2,760 top-ten slots |
|---|---:|---:|
| Count 5–9 | 39.35% | 54.42% |
| In at most two articles | 7.75% | 12.17% |
| Phrases | 42.60% | 58.19% |
| Count >=50 | 17.06% | 7.93% |

A 10-use filter kept 5,716 keys and moved nectar from third to first for flower/honey, but important_pollinator still ranked second. At 20 uses, 3,324 keys remained and combine_harvester (10 uses in 10 articles) disappeared. For sheep/wool the stricter filter still ranked goat, rabbit and camel first. Before phrase merging, Soil mechanics accounted for 57 instances of shear, versus two in Sheep. spaCy already maps verbal shearing to shear. Noun/adjective shearing remains distinct.

## Proposed experiments, not decisions

1. Ask for actual failed pairs, expected answers and scoring code. Compare top-ten human ratings and intended-answer ranks with a fixed eligible pool. Separate obscure but valid terms from wrong associations.
2. Test soft frequency and document-support penalties, a reviewed set of familiar phrases, and explicit exclusions for generic modifiers. Compare against threshold-only baselines. Keep multiword guesses. Normalize spelling variants like mechanised/mechanized. Avoid giving aliases multiple scoring opportunities.
3. Test action verbs as guesses while keeping noun clues initially. Try sense-aware aliases for shear/shearing and collect more sheep contexts before merging vectors. Preserve the existing cache and model. Consider new phrase training only after testing the cheaper gameplay filters.
