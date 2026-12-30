// Precomputes Constellation rounds, Wordle style, so the browser never downloads the model.
//
// Usage, from the repository root (Node 26):
//   node --experimental-strip-types --no-warnings training/build_rounds.ts [count] [seed]
//
// Reads the release's four data files (meta.json, words.json, vectors.bin, scores.bin) and writes:
//   static/data/rounds.json                      `count` random rounds (default 2000), public
//   <release>/playtest_rounds.json               the release's half-sphere answer boards (the only kind the game plays), private
//
// Both use the game's own engine (src/lib/constellation.ts and game.ts), so rebuild after changing
// any of its constants, and bump ROUNDS_VERSION in src/lib/rounds.ts when the results change.

import { readFileSync, writeFileSync } from 'node:fs';
import { MODEL_VERSION, seededRng, type GameData } from '../src/lib/game.ts';
import { modelPositions, randomConstellation, type Constellation } from '../src/lib/constellation.ts';
import { packRounds, type PlayRound } from '../src/lib/rounds.ts';

const RELEASE = 'training/models/general/constellation-general-2c';
const OUT = 'static/data/rounds.json';
const PLAYTEST_OUT = `${RELEASE}/playtest_rounds.json`;
/** At most this many rounds share a theme, so the list covers many themes. */
const PER_THEME = 4;

const count = Number(process.argv[2] ?? 2000);
const seed = Number(process.argv[3] ?? 1);

const dir = `${RELEASE}/data/`;
const meta = JSON.parse(readFileSync(dir + 'meta.json', 'utf8'));
if (meta.run_id !== MODEL_VERSION) throw new Error(`release is ${meta.run_id}, game expects ${MODEL_VERSION}`);
const words = JSON.parse(readFileSync(dir + 'words.json', 'utf8'));
const vb = readFileSync(dir + 'vectors.bin');
const sb = readFileSync(dir + 'scores.bin');
const data: GameData = {
	...words,
	meta,
	dims: meta.dims,
	count: meta.count,
	V: new Float32Array(vb.buffer, vb.byteOffset, vb.byteLength / 4),
	S: new Float32Array(sb.buffer, sb.byteOffset, sb.byteLength / 4),
	mysteryRow: new Map<number, number>(words.mystery.map((m: number, r: number) => [m, r]))
};
const K = data.keys;

const toPlay = (id: string, c: Constellation, theme: string | null): PlayRound => ({
	id,
	theme,
	axes: [
		{ pos: K[c.axes[0].pos], neg: K[c.axes[0].neg!] },
		{ pos: K[c.axes[1].pos], neg: K[c.axes[1].neg!] },
		{ pos: K[c.axes[2].pos], neg: null }
	],
	words: c.words.map((w) => K[w]),
	targets: c.targets
});

// random rounds
const rng = seededRng(seed);
const rounds: PlayRound[] = [];
const seen = new Set<string>();
const perTheme = new Map<number, number>();
const start = performance.now();
let tries = 0;
while (rounds.length < count && tries < count * 5) {
	tries++;
	const c = randomConstellation(data, rng);
	const key = [...c.axes.flatMap((a) => [a.pos, a.neg]), ...[...c.words].sort()].join(',');
	if (seen.has(key) || (perTheme.get(c.theme) ?? 0) >= PER_THEME) continue;
	seen.add(key);
	perTheme.set(c.theme, (perTheme.get(c.theme) ?? 0) + 1);
	rounds.push(toPlay(`R${String(rounds.length + 1).padStart(4, '0')}`, c, K[c.theme]));
	if (rounds.length % 100 === 0) {
		const s = (performance.now() - start) / 1000;
		console.log(`${rounds.length}/${count} rounds, ${s.toFixed(0)} s, about ${((s / rounds.length) * (count - rounds.length)).toFixed(0)} s left`);
	}
}
const text = JSON.stringify(packRounds(rounds, MODEL_VERSION));
writeFileSync(OUT, text);
console.log(`wrote ${rounds.length} rounds (${perTheme.size} themes) to ${OUT}, ${(text.length / 1024).toFixed(0)} KB`);

// playtest boards: the release's answer boards, half sphere only, targets from the game's engine
const boards: { id: string; axes: { pos: number; neg: number | null }[]; words: { index: number }[] }[] = JSON.parse(
	readFileSync(`${RELEASE}/answers/boards.json`, 'utf8')
);
const playtest = boards
	.filter((b) => b.axes[2].neg === null)
	.map((b) => {
		const axes = b.axes as Constellation['axes'];
		const positions = modelPositions(data, axes);
		const ws = b.words.map((w) => w.index);
		return toPlay(b.id, { theme: -1, axes, words: ws, targets: ws.map((i) => positions[i]) }, null);
	});
writeFileSync(PLAYTEST_OUT, JSON.stringify(packRounds(playtest, MODEL_VERSION)));
console.log(`wrote ${playtest.length} playtest boards to ${PLAYTEST_OUT}`);
