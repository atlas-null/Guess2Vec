# Simple English Wikipedia + Wikipedia + COCO

Keep the 150-dimensional COCO run as the reference. The Simple English addition improved median ranks and added one complete board, but passed four fewer provisional checks with the primary blend. Neither model has human placement data.

| Matched evaluation on 18,129 keys | Wikipedia + COCO | With Simple English |
|---|---:|---:|
| Association within 30 | 53/64 | 51/64 |
| Similarity within 20 | 24/32 | 23/32 |
| Direction | 14/15 | 13/15 |
| Development | 48/56 | 46/56 |
| Held-out | 43/55 | 41/55 |
| Main blend 35/32.5/32.5 | 91/111 | 87/111 |
| Context blend 20/40/40 | 83/111 | 88/111 |
| Sentence control 35/65/0 | 82/111 | 87/111 |

Of 96 rank prompts, 43 improved and 30 worsened. The remainder tied. Median association rank improved from 8 to 7 and median similarity rank from 15.5 to 10. Hammer → mallet slipped from 15 to 55, chalk → board from 19 to 31, and family → home from 28 to 31. Sunlight switched from bright to dark. No other graded outcome changed under the main blend. Sixteen review items remain ungraded.

Ten of 35 half-sphere and seven of 30 full-sphere positions shifted by more than 0.35. This measures model movement. The full vocabulary gained 1,952 entries, including lemonade. That brings the number of complete boards to 14 of 16. Grief remains unavailable in the word prompts.

## Run details

The preliminary general-gen000-coco-simple run with 2,577 articles scored 88/111. Review identified lists of meanings and unrelated titles. A conservative filter excluded 194 candidates and can also drop valid prose. The final general-gen000-coco-simple-clean model retained 2,383 Simple English articles, including 662 with the same title as an English pilot article. The preprocessing pass removed 8,021 repeated sentence sequences. All original Wikipedia and COCO records remained intact. Tatoeba was excluded.

The final model used 20 epochs over 6,211,841 tokens, yielding 20,081 vectors. Fitting took 193 seconds and association calculations took 37 seconds. Timing overlapped with the preliminary run. The runs used different token budgets and multithreaded fitting, so score differences cannot be attributed solely to the source or filtering.

See [reproduction and attribution](../../GENERAL.md#simple-english-wikipedia-added-to-wikipedia-and-coco).
