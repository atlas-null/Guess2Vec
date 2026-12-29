# General 0 results

Wikipedia only, 1,000 articles. The model used 20 Skip-gram epochs over 3,880,756 tokens per epoch. Reload checks verified counts, vocabulary, finite values and unit normalization. Training took 112.3 seconds. Constructing context units and calculating sparse association scores took 22.9 seconds. The model and local calculation files occupy 355 MB in total.

## Provisional benchmark

| Task | Development | Held-out | Combined |
|---|---:|---:|---:|
| Association within 30 | 24/31 | 22/32 | 46/63 |
| Similarity within 20 | 12/16 | 12/16 | 24/32 |
| Direction | 6/8 | 6/7 | 12/15 |
| Total | 42/55 | 40/55 | 82/110 |

The 35/32.5/32.5 baseline passed 82 checks, the 20/40/40 comparison passed 80 and the 35/65/0 sentence control passed 79. The differences are small. All three use the same 17,270 keys. This is a much larger vocabulary than the one envisioned for human rank bands. Bandage and grief are missing. Sixteen ambiguous or disputed directions remain ungraded.

The game geometry produced 55 positions across 11 complete boards for each blend. Five boards lacked exact keys. Human placement accuracy is unknown. For review, ignore the negative z field on half boards.

## Examples

The baseline ranks water 62nd for fish and favors shrimp in the direction check. Dog has cat, wolf and pet as its nearest neighbors. Turkey as a common noun has chicken, meat and egg. The proper name has Iran, China and India. Bat combines animal and sports contexts.

See the [calculation workflow](../../GENERAL.md#fit-and-calculate-general-0) for file formats and rerun instructions.
