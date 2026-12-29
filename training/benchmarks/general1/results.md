# General 1 comparison

## Design

All four models use 150-dimensional skip-gram, 20 epochs, a fixed 1,734-entry phrase dictionary and support of at least ten occurrences across three documents. Each General 1 model was fitted from scratch. Four workers per fit and concurrent training make timing specific to this run. Single fits leave some uncertainty from training randomness.

| Model | English Wikipedia articles | COCO captions | Simple English articles | Tokens per epoch | Vocabulary |
|---|---:|---:|---:|---:|---:|
| 0 COCO | 1,000 | 118,283 | 0 | 5,111,881 | 18,129 |
| 1A | 2,500 | 118,283 | 0 | 7,924,204 | 24,210 |
| 1B | 2,500 | 236,511 | 0 | 9,155,228 | 24,650 |
| 1C | 2,500 | 236,511 | 2,383 | 10,252,099 | 26,232 |

The additional Wikipedia pages supply 2,812,323 tokens. The second COCO caption contributes another 1,231,024 tokens across the same image pool. Simple English contributes 1,096,871. No Tatoeba sentences were added. The selection retains all pilot pages and has 2,500 unique IDs and cleaned text fingerprints. Automated topic assignments can be loose, even with the [equal page quotas](subjects.csv).

The primary score combines 35% semantic similarity, 32.5% sentence and 32.5% paragraph associations. Both reference and challengers use merged-only evidence for phrases. We restricted candidates and hub correction to the original 18,129 terms for the matched comparison. Of 312 questions, 36 invite review and nine graded questions lack required vocabulary in the reference. The remaining 267 use provisional answers. The [benchmark](README.md) includes overlapping themes and has no independent human responses yet.

## Matched results

**Use 1C as the next playtest candidate.** It gained 12 passes and lost four against General 0. Its advantage comes from the extension. General 0 still leads on the original set. The evaluation split is a subset of the combined score.

| Model | Original /111 | Extension /156 | Combined /267 | Evaluation /133 | Phrase directions /24 |
|---|---:|---:|---:|---:|---:|
| 0 COCO | 91 | 121 | 212 | 105 | 23 |
| 1A | 87 | 128 | 215 | 108 | 23 |
| 1B | 85 | 127 | 212 | 107 | 24 |
| 1C | 89 | 131 | 220 | 109 | 24 |

1C passed 112/139 associations, 51/69 similarities and 57/59 directions. It scored 219 with 20/40/40 and 218 with 35/65/0. Keep the primary blend pending independent review. The second caption alone lowered the total by three relative to 1A. To isolate its contribution with Simple English present, test 1A plus Simple English before expanding further.

Among familiar terms, travel rose from rank 755 to 7 for passport, motel from 77 to 6 for hotel and rabbit from 3,784 to 22 for burrow. All four regressions were piano → key (27 to 43), hammer → mallet (15 to 36), family → home (27 to 33) and souvenir → travel (29 to 44). Computer keyboard switched from piano to type. Hot dog favored bun over puppy in both 0 and 1C.

## Full vocabulary

| Model | Graded passes / available | Complete boards /26 | New probes passed / available | Fit seconds |
|---|---:|---:|---:|---:|
| 0 COCO | 212/267 | 22 | — | 131 |
| 1A | 219/271 | 24 | 24/30 | 531 |
| 1B | 215/271 | 25 | 47/60 | 567 |
| 1C | 222/271 | 25 | 73/90 | 610 |

Five graded prompts remain uncovered. In 1C the top 30 included the chosen partner for 25/30 terms first eligible in A, 24/30 in B and 24/30 in C. Tortoise → shell ranked third, airstrip → airplane first and lullaby → sleep eighth. Seahorse → ocean ranked 13,751st. These handpicked probes are diagnostic and do not estimate performance across the whole vocabulary.

On the 22 shared boards, 31 of 110 placements moved more than 0.35 units from General 0 to 1C. Review those movements with players before drawing conclusions about gameplay. The local model directories including score data use 445, 452 and 478 MiB for 1A, 1B and 1C respectively.

[Score breakdown](comparison.csv) · [Question details](questions.csv) · [Vocabulary coverage](coverage.csv) · [New terms](probe_results.csv) · [Board movement](movement.csv) · [Reproduction](../../GENERAL.md#reproduce-general-1)
