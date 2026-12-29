# Guess2Vec | General 2

The [frontend handoff](handoff2c/README.md) ships separately as `training/models/general/constellation-general-2c.zip`. Regenerate with `.venv/bin/python export_general2c.py` from training/.

General 2A–C are trained and scored. See [results](benchmarks/general2/results.md) and [reproduction](GENERAL.md#reproduce-general-2). Use 2C for blind review alongside 1C. General scores now use association_storage.load to read scaled uint16 or older floating-point associations.

See [General 1 results](benchmarks/general1/results.md) and [reproduction steps](GENERAL.md#reproduce-general-1). Keep the three fitted variants frozen for comparison.

## Pilot history

The next project is **one general English model for Constellation**, trained independently of agriculture. The first deliverable is a reproducible, balanced selection of **1,000 unique articles after cleaning**, plus a general benchmark drafted before training. The General 0 pilot now has 1,000 unique cleaned articles across 20 subjects. See [pilot results and reproduction](GENERAL.md#reproduce-the-pilot). General 0 is trained and scored locally. See the [results](benchmarks/general/results.md).

## Start here

1. Read [General 0 plan](GENERAL.md) for the 20 subjects, proposed settings, experiments and evaluation criteria. This supersedes the old random general sampling plan.
2. Read [GAME.md](../GAME.md) for the actual placement game, then [Constellation experiments](CONSTELLATION.md) for completed tests. The two-clue MRR work and mystery-word prototype are historical. The frontend developer owns game filters, playtesting and UI.
3. Inspect [training notes](README.md), the files below and `git status -sb`. This workspace has local additions, including training scripts that may be untracked. Preserve them. The snapshot, caches, models, ZIPs and Python environment are ignored by Git. A fresh clone alone cannot reproduce the local runs.

From the repository root:

```bash
git status -sb
cd training
.venv/bin/python --version
.venv/bin/python -m unittest discover -s tests
ls -lh data/wikipedia/metadata/{snapshot.json,titles.sqlite,background.json}
du -sh .
```

## Next steps

Keep General 1C as a control. Consider testing 2A plus Simple English to isolate the second caption effect before further expansion.

The Wikipedia-only v8 baseline has been fitted, reloaded and scored. The [blind benchmark](benchmarks/general/README.md) has provisional results. No human judgments have been collected. Keep the existing model frozen and use new run IDs for supplementary experiments. The [COCO comparison](benchmarks/general/coco.md) is complete under general-gen000-coco. The [Tatoeba addition](benchmarks/general/tatoeba.md) is complete under general-gen000-coco-tatoeba. The [Simple English comparison](benchmarks/general/simple.md) is complete under general-gen000-coco-simple-clean, independently of Tatoeba. Keep the trained models frozen.

Review prompt coverage and resolve display-to-lemma mapping before gameplay comparisons. Keep model tuning separate from the held-out themes. Follow [the calculation workflow](GENERAL.md#fit-and-calculate-general-0) to regenerate local scores.

## Reference state

- The checked-in game data is hybrid-5.1 with 65% semantic and 35% sentence context. Check `static/data/meta.json` again if the frontend changes.
- Agriculture 5.2–5.5 were trained. **5.4** is the preferred training baseline. Its playtest package is `training/models/agriculture/constellation-5.4.zip`. See [handoff](handoff54/README.md) for the scoring math, files and answer conventions. It has not replaced the checked-in game assets in this workspace.
- The recommended 5.4 playtest uses 35% semantic, 32.5% sentence and 32.5% paragraph. The 20/40/40 alternative scored one more provisional check. No configuration resolved fish leaning toward shrimp over water. No independent human results were supplied in this work. [Review key](benchmarks/constellation/expected.md) and [results](benchmarks/constellation/results.csv) are research references.
- Keep agriculture as a frozen comparison. General 0 has its own selection, model, scoring experiments and exports. No agriculture Gen 6, frontend replacement or deployment is part of this plan.

The [200-dimensional COCO trial](benchmarks/general/dimensions.md) is complete. Keep the 150-dimensional COCO model as the working baseline.

The [phrase comparison](benchmarks/general/phrases.md) is complete. Recommended expansion baseline is 150-dimensional Wikipedia + COCO with merged-only associations and the 35/32.5/32.5 blend. The existing scorer still defaults to component inclusion for reproducibility. Pass include_components=False to general_scores.collect for the candidate policy. Keep the original control and review phrase-specific prompts before making exceptions. General 1 uses merged-only associations automatically for its premerged inputs. No deployment has occurred.
