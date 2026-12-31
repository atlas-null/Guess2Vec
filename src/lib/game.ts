// Model data and scores for Constellation. No DOM code here.
//
// The data is the General 3C release (training/models/general/constellation-general-3c/static/data/general-3c/).
// It is used offline only: training/build_rounds.ts loads it, runs the engine in constellation.ts and
// writes the precomputed rounds the browser downloads (static/data/rounds.json).
//
// A score is the plain cosine of two unit vectors (168,255 keys), with no blending, hub correction
// or extra normalization (the release's README). A word scores 1 against itself; neighbor lists
// exclude the word itself.

/** The release the engine expects; build_rounds.ts checks the data's run_id against it. */
export const MODEL_VERSION = 'general-gen003c';

export interface Meta {
	data_version: number;
	run_id: string;
	dims: number;
	count: number;
	mystery_count: number;
	/** Rows per vector file: vectors.bin, then vectors-1.bin ... vectors-<parts - 1>.bin. */
	chunk_rows: number;
	parts: number;
	score: string;
}

/** The release's words.json plus its vectors. */
export interface GameData {
	keys: string[];
	labels: string[];
	uses: number[];
	/**
	 * Eligibility as a Zipf-like value (about 1 = rare to 7 = very common). Words from the earlier game
	 * keep their measured value, other benchmark terms carry 3.5, and everything else 0 (never played).
	 */
	zipf: number[];
	/** Theme and compass word candidates. */
	mystery: number[];
	meta: Meta;
	dims: number;
	count: number;
	/** Unit vectors, one row of `dims` per key. */
	V: Float32Array;
	/**
	 * Words the engine ranks when it looks for a word's closest words: those with a zipf value above 0
	 * (about 2,400). Ranked over all 168,255 keys, a word's top 25 would be names and rare words that are
	 * never played. Undefined ranks the whole vocabulary.
	 */
	ranked?: number[];
}

/** Cosine rows kept in memory: enough for a round's theme and compass words many times over. */
const CACHE_ROWS = 64;
const cache = new WeakMap<GameData, Map<number, Float32Array>>();

/** Cosine of every word against word m (rows are unit vectors), or null for an invalid index. Cached most-recently-used. */
export function scores(data: GameData, m: number): Float32Array | null {
	if (!Number.isInteger(m) || m < 0 || m >= data.count) return null;
	let rows = cache.get(data);
	if (!rows) cache.set(data, (rows = new Map()));
	let row = rows.get(m);
	if (row) {
		rows.delete(m); // re-inserted below as the most recent
	} else {
		const { V, dims, count } = data;
		row = new Float32Array(count);
		const o = m * dims;
		for (let i = 0; i < count; i++) {
			let s = 0;
			const p = i * dims;
			for (let d = 0; d < dims; d++) s += V[o + d] * V[p + d];
			row[i] = s;
		}
		if (rows.size >= CACHE_ROWS) rows.delete(rows.keys().next().value!);
	}
	rows.set(m, row);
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
