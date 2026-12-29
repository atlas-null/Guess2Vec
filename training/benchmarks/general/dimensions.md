# COCO dimensionality comparison

Keep 150 dimensions as the working baseline. In one run per size, the 200-dimensional model lost six provisional checks and gained none under the main blend. Three losses occurred on held-out themes. Repeated runs would help distinguish run variation from a dimension effect. Human placements have not been collected.

| Measurement | 150 dimensions | 200 dimensions |
|---|---:|---:|
| Association within 30 | 53/64 | 50/64 |
| Similarity within 20 | 24/32 | 21/32 |
| Direction | 14/15 | 14/15 |
| Development | 48/56 | 45/56 |
| Held-out | 43/55 | 40/55 |
| Main blend 35/32.5/32.5 | 91/111 | 85/111 |
| Context blend 20/40/40 | 83/111 | 82/111 |
| Sentence control 35/65/0 | 82/111 | 83/111 |
| Raw cosine | 55/111 | 49/111 |
| Training seconds | 131.2 | 138.2 |
| Association calculation seconds | 29.7 | 30.1 |
| Saved model, decimal MB | 22.34 | 29.59 |

Both models use the exact same 18,129 keys, 1,734 phrases, 5,111,881 tokens per epoch, 20 epochs and seed 42. The sentence and paragraph matrices matched exactly. The earlier Wikipedia comparison used fewer keys. This comparison includes bandage, excludes grief and leaves 16 review items ungraded.

The main blend lost duck/goose (17 → 21), cup/mug (17 → 23), cash/money (12 → 21), drum/beat (28 → 32), family/home (28 → 37) and bandage/wound (25 → 72). Lower ranks are better. Among the 96 rank prompts, 25 improved and 38 worsened. Median association rank moved from 8 to 9 and similarity from 15.5 to 15.

Raw nearest neighbors changed from cat to puppy for dog. Both models placed hotdog and bun closest to hot_dog. Training merges phrases and associations still include components.

On 13 shared boards the median shifts were 0.096 for half and 0.090 for full. Five of 35 half placements and three of 30 full placements moved over 0.35. These are differences between models. Human accuracy is unknown.

See the [run instructions](../../GENERAL.md#coco-dimensionality-comparison) and local scores/dimensions.json under the 200-dimensional model.
