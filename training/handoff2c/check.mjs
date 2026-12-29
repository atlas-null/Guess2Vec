import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {loadData, lookup, seededRng} from './reference/game.ts';
import {modelPositions, randomConstellation, scorePlacement} from './reference/constellation.ts';

const read = name => readFileSync(new URL(name, import.meta.url));
for (const line of read('SHA256SUMS').toString().trim().split('\n')) {
  const [hash, name] = line.split('  ');
  assert.equal(createHash('sha256').update(read(name)).digest('hex'), hash, name);
}
globalThis.fetch = async name => new Response(read(name));
const data = await loadData({meta:'data/meta.json', words:'data/words.json',
  scores:'data/scores.bin', vectors:'data/vectors.bin'});
assert.equal(data.count,33084);
assert.equal(data.mysteryRow.size,737);
assert.equal(data.keys[lookup(data,'hot dog')], 'hot_dog');
assert.ok(data.S.every(Number.isFinite) && data.V.every(Number.isFinite));
const boards = JSON.parse(read('answers/boards.json'));
let checked = 0;
for (const {axes,words} of boards) {
  const positions = modelPositions(data, axes);
  for (const {index, target, id} of words) {
    assert.ok(Math.hypot(...positions[index].map((v,i)=>v-target[i])) < 1e-6, id);
    assert.equal(scorePlacement(target,positions[index]).points,100);
    checked++;
  }
}
assert.equal(checked,185);
for (const half of [true,false]) {
  const round = randomConstellation(data,seededRng(42),half);
  assert.equal(round.targets.length,5);
  assert.ok(round.targets.flat().every(Number.isFinite));
}
console.log('Verified hashes, app loader, phrase lookup, 185 positions and both round modes.');
