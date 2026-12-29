# Phrase handling before corpus expansion

Use Wikipedia + COCO at 150 dimensions with merged-only associations as the next expansion baseline. Keep the 35% semantic, 32.5% sentence and 32.5% paragraph blend. Preserve the component-inclusive version as a control. This recommendation is based on reducing spurious associations and retaining the best observed provisional score. The primary held-out pass count did not improve on any corpus.

## Matched checks

All runs used 18,129 keys, 111 graded prompts and 13 complete boards. Each cell shows passes with components included → merged only. The 16 review prompts remain ungraded and grief is absent. Supplements are separate additions to Wikipedia + COCO.

| Corpus | Main blend | Held-out main /55 | 20/40/40 | 35/65/0 |
|---|---:|---:|---:|---:|
| Wikipedia + COCO | 91 → 91 | 43 → 43 | 83 → 84 | 82 → 83 |
| Plus Tatoeba | 89 → 91 | 42 → 42 | 87 → 89 | 87 → 90 |
| Plus Simple English | 87 → 88 | 41 → 41 | 88 → 88 | 87 → 87 |

The main blend improved coat → jacket from 25 to 20 and worsened drum → beat from 28 to 38 for COCO. Tatoeba gained eye → see and hammer → mallet on development prompts. Simple English gained chalk → board and family → home and lost drum → beat.

| Main blend, 96 rank prompts | Better | Worse | Tied | Median rank | Better / worse with single words only |
|---|---:|---:|---:|---:|---:|
| Wikipedia + COCO | 40 | 12 | 44 | 10 → 9 | 31 / 13 |
| Plus Tatoeba | 44 | 8 | 44 | 9 → 8 | 36 / 11 |
| Plus Simple English | 39 | 10 | 47 | 8 → 7 | 31 / 11 |

The final column removes competing phrases from both candidate lists, leaving 16,395 keys including proper names. The median rank on this control held at 8.5 for COCO and 7 for Simple English, and shifted from 7 to 7.5 for Tatoeba. More small rank gains do not guarantee better gameplay. The prompts are reused across models.

## Diagnostic examples

On COCO, dog → hot_dog moved from 2 to 702 and dog → bun from 7 to 582. Seven sentences contained both a standalone dog and the phrase hot_dog. Dog → brown rose from 5 to 3 and dog → cat from 21 to 14. Bun became the top neighbor of hot_dog. Ice cream's top neighbor changed from cream to dessert.

Useful relationships can weaken too. Keyboard → computer keyboard moved from 1 to 22, guitar → electric guitar from 1 to 4 and bus → school bus from 3 to 6. The existing graded rank prompts only target single words. Add blind checks for phrases that share the meaning of a component and phrases with a distinct meaning before deciding on any exceptions.

On COCO, one of 35 half-sphere and two of 30 full-sphere placements moved over 0.35. Median shifts were 0.008 and 0.043. Three Tatoeba and two Simple English placements moved over 0.35. These are shifts between models. Human gameplay accuracy remains unknown.

## Reproduce

Training already merges phrases. The alternative counts the merged sequence once per sentence or paragraph without adding back the individual components. Standalone occurrences still count. No embedding updates, training changes or frontend changes were made. Original component scores are reconstructed and checked against saved scores within 1e-6 before comparison. The experiment saves only required score rows, positions and diagnostics under each model's scores/merged_only directory.

Run from training with the saved models, v8 caches and Node available.

```bash
for run in general-gen000-coco general-gen000-coco-tatoeba general-gen000-coco-simple-clean
do
  GENERAL_SELECTION="$run" GENERAL_RUN="$run" .venv/bin/python test_phrase_policy.py || exit 1
done
.venv/bin/python phrase_rank_check.py
```

[All prompt results](phrase_comparison.csv) use original columns for component-inclusive scores and merged columns for merged-only. Single ranks are the extra single-word control. Smaller ranks are better.
