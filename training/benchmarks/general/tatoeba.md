# Tatoeba added to General 0 + COCO

The 150-dimensional model gained 1,623 keys and one complete board. Keep the COCO run as the reference. The main blend lost two provisional checks, while both alternative blends improved. These are single runs at fixed epochs with different token budgets. No human judgments were collected.

| Matched evaluation on 18,129 keys | Wikipedia + COCO | With Tatoeba |
|---|---:|---:|
| Association in top 30 | 53/64 | 52/64 |
| Similarity in top 20 | 24/32 | 23/32 |
| Direction | 14/15 | 14/15 |
| Development | 48/56 | 47/56 |
| Held-out | 43/55 | 42/55 |
| Main blend 35/32.5/32.5 | 91/111 | 89/111 |
| Context blend 20/40/40 | 83/111 | 87/111 |
| Sentence control 35/65/0 | 82/111 | 87/111 |

Piano → key moved from rank 29 to 37 and hammer → mallet from 15 to 21. No other graded outcome changed under the main blend. Across 96 rank prompts 42 improved and 30 worsened. Median association rank stayed at 8 and median similarity rank improved from 15.5 to 12.5. Sixteen ambiguous prompts remain ungraded.

The main blend moved 8/35 half and 11/30 full positions by more than 0.35 across 13 shared boards. Movement does not establish human accuracy. With all 19,752 keys, the new model passed 90/112 graded checks, covered all 128 prompts and produced positions for 14 boards. Grief and lemonade now have entries. The remaining two boards lack exact keys for feet, jeans and cultivated.

## Corpus and verification

The new run retained all 1,000 Wikipedia articles and 118,283 captions. It removed 431 duplicate sentences from the Tatoeba input and retained 41,410 records containing 46,572 sentences. The total was 5,678,255 merged tokens per epoch. Training took 148 seconds and context calculation took 35 seconds. The model was reloaded and checked against token support.

Example names are frequent. The tom_PROPN key occurs in 4,612 added records. Of 22 added surface uses of Turkey or turkey, one lowercase food occurrence in Tatoeba 11582408 was tagged as a proper name. The frozen parser can also miss the food sense in short contexts. No hand edits were applied to model inputs.

See [reproduction instructions](../../GENERAL.md#tatoeba-added-to-wikipedia-and-coco) and the matched baseline_changes.csv in the new run's scores directory.
