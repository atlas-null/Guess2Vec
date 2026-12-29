# General 2 results

**2C is the strongest playtest candidate.** On 24,210 shared candidate terms it passed four more checks than 1C, with ten gains and six losses. This is a small difference from one fit per variant with provisional answers. Human placement preferences remain unmeasured.

## Matched comparison

| Run | Earlier /271 | New /192 | Combined /463 | Evaluation subset /231 | Phrase directions /48 |
|---|---:|---:|---:|---:|---:|
| 1A | 219 | 163 | 382 | 196 | 47 |
| 2A | 219 | 159 | 378 | 192 | 47 |
| 1B | 215 | 161 | 376 | 193 | 48 |
| 2B | 217 | 161 | 378 | 195 | 47 |
| 1C | 222 | 161 | 383 | 194 | 48 |
| 2C | 221 | 166 | 387 | 197 | 47 |

All runs use 150-dimensional skip-gram, 20 epochs, the same 1,734 phrases and merged-only associations. The 35/32.5/32.5 blend led for 2C. Both alternatives passed 385. The shared candidate vocabulary is larger than the 18,129 terms used for the previous report. All six controls and challengers use the same uint16 rounding. Across the three General 1 controls, no earlier native pass/fail decisions changed when applying this rounding.

For 2C, stamp → envelope improved from rank 420 to 27, coat → jacket from 21 to 2 and map → chart from 39 to 12. Nail → hammer slipped from 26 to 60 and iron → rust from 26 to 38. Computer keyboard shifted from type to piano. Hot dog still favored bun over puppy. Of 180 matched placements, 25 moved more than 0.35 units from 1C. Review the keyboard regression and large moves with players.

## Coverage and storage

| Run | Tokens per epoch | Terms | Native /463 | Earlier probes | New probes | Association MiB | Total MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2A | 12,032,713 | 31,472 | 376 | 44/55 | 22/30 | 439.9 | 477.5 |
| 2B | 13,263,737 | 31,830 | 378 | 61/74 | 41/60 | 445.5 | 483.5 |
| 2C | 14,358,490 | 33,084 | 388 | 76/90 | 68/90 | 460.2 | 499.7 |

2C retained every 1C key and added 6,852. Purifier → air and turbojet → engine ranked first, tapir → mammal fifth and chromosphere → sun 1,003rd. Five graded questions still lack vocabulary. A covers 36 of 38 boards and B and C cover 37. The new probes are handpicked and excluded from the primary score.

Each variant uses the same 5,000 distinct Wikipedia pages with 250 assigned to each subject, including all 2,500 General 1 pages. Subject matches are automatic and can be loose. A uses 118,283 COCO captions. B uses 236,511. C adds 2,383 Simple English articles to B. Deduplication against the expanded corpus removed another 601 Simple English sentences. The simultaneous fits took about 10 to 11 minutes each.

New associations use uint16 values and int32 indices. The estimated savings from the value arrays alone are 146.5, 148.4 and 153.3 MiB for A, B and C. The models retain float32 Word2Vec vectors. Earlier score files are preserved. No gameplay assets were replaced.

[Method](README.md) · [Scores](comparison.csv) · [Question changes](questions.csv) · [Coverage](coverage.csv) · [Probe details](probe_results.csv) · [Movement](movement.csv) · [Storage](storage.csv) · [Reproduction](../../GENERAL.md#reproduce-general-2)
