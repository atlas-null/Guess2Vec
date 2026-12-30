// Model data and scores for Constellation. No DOM code here.
//
// The data is the General 2C release (training/models/general/constellation-general-2c/data/). It is
// used offline only: training/build_rounds.ts loads it, runs the engine in constellation.ts and writes
// the precomputed rounds the browser downloads (static/data/rounds.json).
//
// The release precomputes one score row per compass word (737 rows x 33,084 keys):
//   0.35 * (cosine - 0.10 * hub) + 0.325 * sentence + 0.325 * paragraph association
// They are the raw model blend: the diagonal keeps the model value, so a word does not score 1
// against itself. Never force it; exclude the word itself from neighbor lists instead.

/** The release the engine expects; build_rounds.ts checks the data's run_id against it. */
export const MODEL_VERSION = 'general-gen002c';

export interface Meta {
	data_version: number;
	run_id: string;
	dims: number;
	count: number;
	mystery_count: number;
	score: string;
}

/** The release's words.json plus its vectors and score rows. */
export interface GameData {
	keys: string[];
	labels: string[];
	uses: number[];
	/** Eligibility as a Zipf-like value (about 1 = rare to 7 = very common); new words use proxies. */
	zipf: number[];
	/** Words with a score row (theme and compass candidates), in row order of S. */
	mystery: number[];
	meta: Meta;
	dims: number;
	count: number;
	/** Unit vectors, one row of `dims` per key. */
	V: Float32Array;
	/** One row of release scores per word in `mystery`. */
	S: Float32Array;
	/** Word index -> row in S, for words in `mystery` only. */
	mysteryRow: Map<number, number>;
}

/** The release's blend: score = SEMANTIC_WEIGHT * (cosine - HUB_WEIGHT * hub) + co-occurrence part. */
export const SEMANTIC_WEIGHT = 0.35;
export const HUB_WEIGHT = 0.1;
/**
 * The game's own blend, leaning on word2vec meaning: GAME_MEANING * (cosine - HUB_WEIGHT * hub)
 * + (1 - GAME_MEANING) * co-occurrence (the release's sentence/paragraph average). The release uses
 * 35% meaning. Playtest (55 guesses): 65% gave the largest lead over a centre-only player
 * (710 vs 680 at 35%) and fewer corner answers (14 vs 16); 80% and 100% did worse (640, 490).
 */
export const GAME_MEANING = 0.65;
/**
 * The co-occurrence part of a score (everything beyond the meaning part) is ignored when it is
 * smaller than this. A word seen only a few times can pick up that much from one or two chance
 * sentences: sandal (53 uses) never shares a sentence with summer but did with winter, which put it
 * on the winter side of a winter/summer axis. Playtest (55 guesses): the player's points rose
 * 920 -> 1,020, and their lead over a centre-only player 640 -> 680; sandal moved from x 0.53 to 0.05.
 */
export const MIN_CONTEXT = 0.05;

const adjusted = new WeakMap<GameData, { hub: Float64Array; rows: Map<number, Float32Array> }>();

/** Each word's hub value: its mean cosine against the whole vocabulary (rows are unit vectors). */
function hubValues(data: GameData): Float64Array {
	const { V, dims, count } = data;
	const mean = new Float64Array(dims);
	for (let i = 0; i < count; i++) for (let d = 0; d < dims; d++) mean[d] += V[i * dims + d] / count;
	const hub = new Float64Array(count);
	for (let i = 0; i < count; i++) {
		let s = 0;
		for (let d = 0; d < dims; d++) s += V[i * dims + d] * mean[d];
		hub[i] = s;
	}
	return hub;
}

/**
 * Score of every word against word m, or null if m has no score row. The release's
 * score is split into its meaning and co-occurrence parts, weak co-occurrence is dropped
 * (MIN_CONTEXT), and the two are re-blended with GAME_MEANING. Rows are computed on first use and cached.
 */
export function scores(data: GameData, m: number): Float32Array | null {
	const r = data.mysteryRow.get(m);
	if (r === undefined) return null;
	let cache = adjusted.get(data);
	if (!cache) adjusted.set(data, (cache = { hub: hubValues(data), rows: new Map() }));
	const hit = cache.rows.get(m);
	if (hit) return hit;
	const { V, dims, count } = data;
	const raw = data.S.subarray(r * count, (r + 1) * count);
	const row = new Float32Array(count);
	for (let i = 0; i < count; i++) {
		let cos = 0;
		for (let d = 0; d < dims; d++) cos += V[m * dims + d] * V[i * dims + d];
		const semantic = cos - HUB_WEIGHT * cache.hub[i];
		const context = raw[i] - SEMANTIC_WEIGHT * semantic; // the release's co-occurrence part
		const association = context >= MIN_CONTEXT ? context / (1 - SEMANTIC_WEIGHT) : 0; // sentence/paragraph average
		row[i] = GAME_MEANING * semantic + (1 - GAME_MEANING) * association;
	}
	cache.rows.set(m, row);
	return row;
}

/** One word gives the other away (cow -> dairy_cow, cowshed), so they can't share a round. */
export function revealsMystery(key: string, mysteryKey: string): boolean {
	return key
		.split('_')
		.some((t) => t === mysteryKey || t.startsWith(mysteryKey) || (t.length >= 3 && mysteryKey.startsWith(t)));
}

/** Small seeded RNG (mulberry32) so a round can be replayed with ?seed=. */
export function seededRng(seed: number): () => number {
	let a = seed >>> 0;
	return () => {
		a = (a + 0x6d2b79f5) >>> 0;
		let t = a;
		t = Math.imul(t ^ (t >>> 15), t | 1);
		t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	};
}
