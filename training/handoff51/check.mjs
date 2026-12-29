import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";
import {createScorer} from "./scorer.mjs";
const load = async name => {
  const b = await readFile(new URL(name, import.meta.url));
  return b.buffer.slice(b.byteOffset, b.byteOffset+b.byteLength);
};
const {rank, canonical} = await createScorer(load);
const cases = JSON.parse(new TextDecoder().decode(await load("checks.json")));
assert.equal(cases.length,60);
for (const [a,b,expected] of cases)
  assert.deepEqual(rank(a,b).slice(0,10).map(r => r.key), expected, a+" / "+b);
assert.equal(canonical("Plough"), "plow");
assert.equal(canonical("combine harvester"), "combine_harvester");
assert.throws(() => rank("plow","plough"));
assert.throws(() => rank("farm","unknown_guess"));
assert(!rank("tractor","plough").some(r => ["tractor","plow"].includes(r.key)));
console.log("60 top tens match Python. Alias, phrase, endpoint and unknown checks passed.");
const full = rank("tractor","wheat",{allKeys:true});
assert.equal(full.length,10316);
assert(full.every(r => Number.isFinite(r.score)));
assert(full.some(r => r.key === "compost"));
assert.deepEqual(rank("tractor","wheat"),rank("wheat","tractor"));
console.log("Full vocabulary and clue reversal checks passed.");
