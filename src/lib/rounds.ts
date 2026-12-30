// Precomputed rounds, Wordle style. The browser only downloads static/data/rounds.json (finished
// rounds: compass words, words to place and their answers), never the model's ~117 MB of vectors and
// scores. training/build_rounds.ts writes the file with the same engine (constellation.ts, game.ts).
//
// File format (compact arrays, keys only; a key's label is the key with spaces):
//   { version, model, generated, rounds: [[id, theme | null, [x+, x-, y+, y-, z+], [[word, x, y, z] x5]], ...] }

import type { Vec3 } from './constellation.ts';

/** Bump when the engine or the file format changes, and rebuild rounds.json. Also versions the browser cache. */
export const ROUNDS_VERSION = 'general-gen002c.3'; // .3: radial scaling. .2: selection v2 (training/models/general/review/rounds.general-gen002c.2.json). .1: backup-before-selection-v2/

/** A ready-to-play round. Axes are x (pos/neg), y (pos/neg) and z (top only, half sphere). */
export interface PlayRound {
	id: string;
	/** hidden theme key, or null (playtest boards have none) */
	theme: string | null;
	axes: [{ pos: string; neg: string }, { pos: string; neg: string }, { pos: string; neg: null }];
	words: string[];
	targets: Vec3[];
}

type Packed = [string, string | null, [string, string, string, string, string], [string, number, number, number][]];

export interface RoundsFile {
	version: string;
	model: string;
	generated: string;
	rounds: Packed[];
}

/** Display label of a model key: hot_dog -> "hot dog". */
export const label = (key: string): string => key.replace(/_/g, ' ');

/** Rounds to 4 decimals: far finer than the 0.1 placement grid and the 0.15 bullseye. */
const r4 = (n: number) => Math.round(n * 1e4) / 1e4;

export function packRounds(rounds: PlayRound[], model: string): RoundsFile {
	return {
		version: ROUNDS_VERSION,
		model,
		generated: new Date().toISOString(),
		rounds: rounds.map((r) => [
			r.id,
			r.theme,
			[r.axes[0].pos, r.axes[0].neg, r.axes[1].pos, r.axes[1].neg, r.axes[2].pos],
			r.words.map((w, k) => [w, r4(r.targets[k][0]), r4(r.targets[k][1]), r4(r.targets[k][2])] as [string, number, number, number])
		])
	};
}

export function unpackRounds(file: RoundsFile): PlayRound[] {
	if (file.version !== ROUNDS_VERSION) throw new Error(`rounds file is ${file.version}, expected ${ROUNDS_VERSION}`);
	return file.rounds.map(([id, theme, [xp, xn, yp, yn, zp], words]) => ({
		id,
		theme,
		axes: [{ pos: xp, neg: xn }, { pos: yp, neg: yn }, { pos: zp, neg: null }],
		words: words.map((w) => w[0]),
		targets: words.map((w) => [w[1], w[2], w[3]] as Vec3)
	}));
}

export async function loadRounds(url: string): Promise<PlayRound[]> {
	const res = await fetch(url);
	if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
	return unpackRounds(await res.json());
}
