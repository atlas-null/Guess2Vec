# General 0 with COCO captions

The supplemented model passed 90 of 110 provisional checks on the original vocabulary, up from 82. The held-out themes improved from 40/55 to 43/55. This makes COCO a candidate for blind review. Both models remain local.

| Matched checks | Wikipedia | With COCO | Gains | Losses |
|---|---:|---:|---:|---:|
| Association within 30 | 46/63 | 52/63 | 8 | 2 |
| Similarity within 20 | 24/32 | 24/32 | 2 | 2 |
| Direction | 12/15 | 14/15 | 2 | 0 |
| Development | 42/55 | 47/55 | 7 | 2 |
| Held-out | 40/55 | 43/55 | 5 | 2 |

The primary 35/32.5/32.5 blend gained eight checks. The 20/40/40 alternative rose from 80 to 83 and the sentence control rose from 79 to 83. All comparisons use the original 17,270 keys, excluding bandage and grief and keeping the 16 review prompts ungraded.

| Partner rank, lower is better | Wikipedia | With COCO |
|---|---:|---:|
| Pillow → bedroom | 472 | 4 |
| Baseball → glove | 94 | 19 |
| Wallet → cash | 83 | 16 |
| Knife → slice | 65 | 4 |
| Desk → classroom | 19 | 45 |
| Baby → cry | 10 | 41 |
| Coat → jacket | 19 | 25 |
| Bus → coach | 15 | 35 |

Median association rank improved from 9 to 8. Median similarity rank slipped from 10 to 15. Dog's first neighbor changed from cat to hot_dog, and bat shifted toward baseball. Review caption biases, phrase overlap and the apparent lemma artifact swinge before export. Both models prefer shrimp to water for fish. That choice is ungraded.

## Coverage and placement

The supplemented model retained all original entries and added 859. Full vocabulary coverage rose from 126 to 127 of 128 prompts and from 11 to 13 of 16 boards. Bandage, mattress and grandmother became available. Grief, lemonade, feet, jeans and cultivated still lack exact keys.

On the original boards, 10 of 30 half-sphere positions and 7 of 25 full-sphere positions moved more than 0.35. Median movement was 0.268 and 0.151 respectively. Human placement judgments are still needed to interpret the changes.

## Run details

One caption per training image added 118,283 documents and 1,231,125 merged tokens. All 1,000 Wikipedia articles and the phrase dictionary stayed fixed. Fitting 20 epochs of 5,111,881 tokens took 131 seconds. Associations took 30 seconds. This compares one run per corpus with different token budgets. It cannot isolate the effect of captions from extra training volume or run variation.

See [reproduction and attribution](../../GENERAL.md#coco-supplement). The per-question comparison is in `training/models/general/general-gen000-coco/scores/matched/baseline_changes.csv`.
