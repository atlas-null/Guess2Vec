// Apply the shipped geometry without changing frontend assets.
import { readFileSync } from 'node:fs';
import { modelPositions } from '../src/lib/constellation.ts';

const { path, count, anchors, boards } = JSON.parse(readFileSync(0, 'utf8'));
const S = new Float32Array(Uint8Array.from(readFileSync(path)).buffer);
if (S.length !== count * anchors.length) throw Error('Wrong score dimensions');
const mysteryRow = new Map(anchors.map((id, row) => [id, row]));
const result = {};
for (const { axes, words } of boards) {
  const positions = modelPositions({ count, mysteryRow, S }, axes);
  for (const [id, index] of words) {
    const v = positions[index];
    if (!v.every(Number.isFinite) || Math.hypot(...v) > 1.000001 ||
        (axes[2].neg === null && v[2] < 0)) throw Error(id);
    result[id] = v;
  }
}
console.log(JSON.stringify(result));
