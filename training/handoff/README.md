# Guess2Vec agriculture scoring handoff · hybrid-4.1

Use the bundled scorer and assets together. This supersedes the original preview formula. Node 20+ can verify the unpacked folder with `node check.mjs`. No model loading, Python or npm dependencies are required. The 33 MiB uncompressed bundle is intended primarily for offline puzzle generation. For a static game, precompute rankings for approved rounds and ship only the game data needed by players.

## A note for the frontend developer

> Sorry claude is being a meanie and treating you like ur dumb, chat gibbidy is nice to me :)

## Integration

```js
import {createScorer} from "./scorer.mjs";
import {readFile} from "node:fs/promises";

const scorer = await createScorer(async name => {
  const buf = await readFile(new URL(name, import.meta.url));
  return buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
});
const results = scorer.rank("tractor", "wheat");
console.log(results.slice(0, 10));
const guess = scorer.canonical("combine harvester");
const position = results.findIndex(r => r.key === guess);
console.log(position < 0 ? "ineligible" : position + 1);
```

For a browser, pass an async loader that fetches each file relative to your deployed asset base, checks response.ok and returns response.arrayBuffer(). Use little-endian platforms. Keep meta.json and all five binary files together. Do not mix earlier vector indices with this release.

The scorer accepts spaces or underscores and case-insensitive aliases, including plough/plow. Unknown guesses resolve to undefined. A known key can still be ineligible. Reject guesses missing from the ranked list. Clues must resolve to distinct known keys. Endpoints and aliases are excluded. Display underscores as spaces. Sort descending, keeping key order for ties. Raw scores are not probabilities. Points and puzzle approval remain frontend decisions.

## Hybrid scoring formula

The scorer gives 65% weight to semantic similarity after hub correction and 35% to sentence association. Semantic similarity rewards a guess close to both clues in the embedding space. Sentence association rewards direct evidence linking the guess to each clue. If either association is zero, only the corrected semantic term contributes.

For unit clue vectors a,b and candidate x, compute

```
semantic = 0.5 * dot(x, normalize(a+b)) + 0.5 * min(dot(x,a), dot(x,b))
context  = sqrt(association(a,x) * association(b,x))
score    = 0.65 * (semantic - 0.10 * hub[x]) + 0.35 * context
```

The hub value is the mean cosine to all 4,762 allowed answers before endpoint exclusion. Keep it frozen for this version. No extra frequency bonus. The association matrix uses 87,222 spelling-normalized Gen 4.2 sentences from the same 1,000 articles. Count each term once per sentence, including single words inside merged phrases. For joint count J and independent expectation E = count(a) × count(x) / 87222, L = max(0, log2((J+1)/(E+1))). Association = J/(J+4) × L/(L+2). Unstored associations are zero.

meta.json contains 8,164 shared non-proper keys, allowed answer indices and spelling aliases. vectors.bin contains row-major normalized Gen 4.1 float32 vectors, 150 dimensions, preferring the canonical spelling then the first available model variant. hub.bin is float32. offsets.bin contains uint32 row boundaries into columns.bin (uint16 indices) and association.bin (float32). All binaries are little endian.

## Selection and limitations

The highest mean reciprocal rank across 60 exploratory targets in the actions pool was 0.40564. It placed 17 first and 39 in the top ten. Six filtered targets count as misses. The pooled spelling alternative scored 0.40540. These differences are small and measured on the same puzzles used for selection. Review rounds with players. See summary.csv for alternative strengths and checks.json for expected top tens.

Derived from the November 2023 English Wikipedia snapshot by Wikipedia contributors, revision b04c8d1ceb2f5cd4588862100d08de323dccfbaa. See [snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.en) and [attribution information](https://en.wikipedia.org/wiki/Wikipedia:Copyrights).
