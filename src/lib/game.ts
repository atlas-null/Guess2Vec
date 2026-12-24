// Mystery-word game logic. No DOM code here; the page in src/routes/+page.svelte draws it.
//
// Scores come from the hybrid-5.1 model, precomputed per mystery word by
// training/export_game_data.py with the game's own split: 0.65 * (cosine - 0.10 * hub) + 0.35 * sentence
// association, divided by the highest possible score so the mystery word is 1.000.
// Plain cosine between vectors is used only for the graph's direction and for
// choosing compass words that point different ways.

/** Model the files in static/data come from; also versions the browser cache. */
export const MODEL_VERSION = 'hybrid-5.1';

export const NEIGHBORHOOD = 50; // words closest to the mystery word
export const ANCHOR_POOL = 15; // farthest neighbors considered for the four compass words
export const CLUE_MIN_USES = 20; // compass words must have reliable vectors
/** Graph distance of the #1 guess, so it doesn't hide behind the mystery dot. */
export const MIN_PLOT_DIST = 0.2;

/** Guesses per round. Unknown words and repeats don't count. */
export const MAX_GUESSES = 5;
/** Points for guessing the mystery word itself. */
export const BULLSEYE_POINTS = 100;
/**
 * Scoring rings, innermost first, by rank against the mystery word.
 * Any other within-bounds guess earns WITHIN_POINTS; outside the bounds earns 0.
 */
export const RINGS = [
	{ maxRank: 5, points: 30 },
	{ maxRank: 15, points: 20 }
] as const;
export const WITHIN_POINTS = 10;

export interface Meta {
	data_version: number;
	run_id: string;
	dims: number;
	count: number;
	mystery_count: number;
	score: string;
}

export interface GameData {
	keys: string[];
	labels: string[];
	uses: number[];
	/** Frequency in general English (wordfreq Zipf scale, about 1 = rare to 7 = very common). */
	zipf: number[];
	aliases: Record<string, number>;
	/** Word-level spelling variants, e.g. plough -> plow. */
	spelling: Record<string, string>;
	mystery: number[];
	meta: Meta;
	dims: number;
	count: number;
	V: Float32Array;
	/** One row of normalized hybrid scores per mystery word, in `mystery` order. */
	S: Float32Array;
	/** Word index -> row in S, for mystery words only. */
	mysteryRow: Map<number, number>;
}

/** Compass positions, in drawing order. */
export const DIRECTIONS = ['top', 'right', 'bottom', 'left'] as const;
export type Direction = (typeof DIRECTIONS)[number];

export interface Round {
	mystery: number;
	/** Hybrid score of every word against the mystery word (mystery = 1). */
	sims: Float32Array;
	neighborhood: number[];
	/** Four compass words: top, right, bottom, left. */
	anchors: [number, number, number, number];
	/** Lowest anchor score. Guesses at or above it are within bounds. */
	radius: number;
	/** Rank of every word against the mystery word (1 = closest, mystery = 0). Ties share a rank. */
	rank: Int32Array;
	/** How many words (besides the mystery word) are within bounds. */
	withinCount: number;
}

export interface Guess {
	index: number;
	sim: number;
	within: boolean;
	solved: boolean;
	order: number;
	/** Points this guess earned. */
	points: number;
}

/** Base-aware URLs of the four data files, e.g. from asset() in $app/paths. */
export interface DataUrls {
	meta: string;
	words: string;
	vectors: string;
	scores: string;
}

async function fetchOk(url: string): Promise<Response> {
	const r = await fetch(url);
	if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
	return r;
}

export async function loadData(urls: DataUrls): Promise<GameData> {
	const [meta, words, vbuf, sbuf] = await Promise.all([
		fetchOk(urls.meta).then((r) => r.json() as Promise<Meta>),
		fetchOk(urls.words).then((r) => r.json()),
		fetchOk(urls.vectors).then((r) => r.arrayBuffer()),
		fetchOk(urls.scores).then((r) => r.arrayBuffer())
	]);
	if (vbuf.byteLength !== meta.count * meta.dims * 4) {
		throw new Error(`vectors.bin is ${vbuf.byteLength} bytes, expected ${meta.count * meta.dims * 4}`);
	}
	if (meta.run_id !== MODEL_VERSION) {
		throw new Error(`data is ${meta.run_id}, expected ${MODEL_VERSION}`);
	}
	if (sbuf.byteLength !== meta.mystery_count * meta.count * 4) {
		throw new Error(`scores.bin is ${sbuf.byteLength} bytes, expected ${meta.mystery_count * meta.count * 4}`);
	}
	const mysteryRow = new Map<number, number>(words.mystery.map((m: number, r: number) => [m, r]));
	// Float32Array uses platform byte order; every browser platform is little-endian.
	return {
		...words,
		meta,
		dims: meta.dims,
		count: meta.count,
		V: new Float32Array(vbuf),
		S: new Float32Array(sbuf),
		mysteryRow
	};
}

/** Cosine similarity of words i and j (rows are unit vectors). */
export function sim(data: GameData, i: number, j: number): number {
	const { V, dims } = data;
	let s = 0;
	for (let d = 0; d < dims; d++) s += V[i * dims + d] * V[j * dims + d];
	return s;
}

/** Hybrid score of every word against mystery word m, or null if m isn't a mystery word. */
export function scores(data: GameData, m: number): Float32Array | null {
	const r = data.mysteryRow.get(m);
	return r === undefined ? null : data.S.subarray(r * data.count, (r + 1) * data.count);
}

/** A clue must not give the mystery word away (cow -> dairy_cow, cowshed). */
export function revealsMystery(key: string, mysteryKey: string): boolean {
	return key
		.split('_')
		.some((t) => t === mysteryKey || t.startsWith(mysteryKey) || (t.length >= 3 && mysteryKey.startsWith(t)));
}

/**
 * Build a round for mystery index m, or null if it has fewer than four usable clues.
 * Compass words: the farthest usable neighbor, then repeatedly the far neighbor
 * least like the ones already chosen, so they spread in different directions.
 * The two most different words face each other (top/bottom), the other two
 * take left/right.
 */
export function makeRound(data: GameData, m: number, size = NEIGHBORHOOD): Round | null {
	const sims = scores(data, m);
	if (!sims) return null;
	const order = Array.from({ length: data.count }, (_, i) => i)
		.filter((i) => i !== m)
		.sort((a, b) => sims[b] - sims[a]);
	const neighborhood = order.slice(0, size);
	// Competition ranking: equal scores share a rank (1, 2, 2, 4, ...).
	const rank = new Int32Array(data.count);
	order.forEach((i, k) => (rank[i] = k > 0 && sims[i] === sims[order[k - 1]] ? rank[order[k - 1]] : k + 1));
	const mk = data.keys[m];
	const usable = neighborhood
		.filter((i) => data.uses[i] >= CLUE_MIN_USES && !revealsMystery(data.keys[i], mk))
		.reverse(); // farthest first
	if (usable.length < 4) return null;

	const chosen = [usable[0]];
	const pool = usable.slice(1, 1 + ANCHOR_POOL);
	while (chosen.length < 4) {
		let best = -1;
		let bestScore = Infinity;
		for (const i of pool) {
			if (chosen.includes(i)) continue;
			const score = Math.max(...chosen.map((c) => sim(data, i, c)));
			if (score < bestScore) [best, bestScore] = [i, score];
		}
		chosen.push(best);
	}

	// Put the least similar pair opposite each other.
	let [pa, pb, low] = [0, 1, Infinity];
	for (let a = 0; a < 4; a++)
		for (let b = a + 1; b < 4; b++) {
			const s = sim(data, chosen[a], chosen[b]);
			if (s < low) [pa, pb, low] = [a, b, s];
		}
	const rest = [0, 1, 2, 3].filter((k) => k !== pa && k !== pb);
	const anchors: Round['anchors'] = [chosen[pa], chosen[rest[0]], chosen[pb], chosen[rest[1]]];
	const radius = Math.min(...anchors.map((i) => sims[i]));
	let withinCount = 0;
	for (const i of order) if (sims[i] >= radius) withinCount++;
	return { mystery: m, sims, neighborhood, anchors, radius, rank, withinCount };
}

export function randomRound(data: GameData, rng: () => number = Math.random, size = NEIGHBORHOOD): Round {
	for (let tries = 0; tries < 100; tries++) {
		const m = data.mystery[Math.floor(rng() * data.mystery.length)];
		const round = makeRound(data, m, size);
		if (round) return round;
	}
	throw new Error('No playable mystery word found');
}

/** Up to `count` within-bounds words, chosen at random and shuffled (no ranking hint). */
export function wordBank(data: GameData, round: Round, count = 20, rng: () => number = Math.random): number[] {
	const mk = data.keys[round.mystery];
	const pool = round.neighborhood.filter(
		(i) => round.sims[i] >= round.radius && !round.anchors.includes(i) && !revealsMystery(data.keys[i], mk)
	);
	for (let k = pool.length - 1; k > 0; k--) {
		const j = Math.floor(rng() * (k + 1));
		[pool[k], pool[j]] = [pool[j], pool[k]];
	}
	return pool.slice(0, count);
}

/** Map typed text to a word index, or -1. Tries spelling variants and simple plurals. */
export function lookup(data: GameData, text: string): number {
	const t = text
		.trim()
		.toLowerCase()
		.split(/[\s_]+/)
		.filter(Boolean)
		.map((w) => (Object.hasOwn(data.spelling, w) ? data.spelling[w] : w))
		.join(' ');
	if (!t) return -1;
	const forms = [t];
	if (t.endsWith('ies')) forms.push(t.slice(0, -3) + 'y');
	if (t.endsWith('es')) forms.push(t.slice(0, -2));
	if (t.endsWith('s')) forms.push(t.slice(0, -1));
	for (const f of forms) {
		for (const k of [f, f.replace(/ /g, '_')]) {
			const i = data.aliases[k];
			if (i !== undefined) return i;
		}
	}
	return -1;
}

export function scoreGuess(round: Round, i: number, order: number): Guess {
	const s = round.sims[i];
	const solved = i === round.mystery;
	const within = solved || s >= round.radius;
	return { index: i, sim: s, solved, within, order, points: guessPoints(round, i, solved, within) };
}

function guessPoints(round: Round, i: number, solved: boolean, within: boolean): number {
	if (solved) return BULLSEYE_POINTS;
	if (!within) return 0;
	const ring = RINGS.find((r) => round.rank[i] <= r.maxRank);
	return ring ? ring.points : WITHIN_POINTS;
}

/**
 * Graph distance for a rank, in straight proportion: #1 sits at MIN_PLOT_DIST,
 * the last within-bounds word sits on the circle (1). Fractional ranks are
 * allowed, e.g. 5.5 for the ring between #5 and #6.
 */
export function rankDistance(round: Round, rank: number): number {
	const span = Math.max(1, round.withinCount - 1);
	const t = Math.min(1, Math.max(0, (rank - 1) / span));
	return MIN_PLOT_DIST + (1 - MIN_PLOT_DIST) * t;
}

/**
 * Where a within-bounds word sits on the graph, in units where the bounds
 * circle has radius 1 and the mystery word is at (0, 0). y grows downward.
 *
 * Distance comes from rank, in straight proportion: the #1 guess sits next to
 * the center (MIN_PLOT_DIST) and the last within-bounds word sits on the
 * circle, so guesses spread evenly instead of bunching near the edge.
 * Direction comes from the vectors: more like the right-hand compass word
 * pulls right, more like the top word pulls up, and so on.
 */
export function plotPosition(data: GameData, round: Round, i: number): { x: number; y: number } {
	if (i === round.mystery) return { x: 0, y: 0 };
	const dist = rankDistance(round, round.rank[i]);
	const slot = round.anchors.indexOf(i);
	let angle: number;
	if (slot >= 0) {
		angle = [-Math.PI / 2, 0, Math.PI / 2, Math.PI][slot]; // a compass word sits at its own spot
	} else {
		const [top, right, bottom, left] = round.anchors.map((a) => sim(data, i, a));
		const dx = right - left;
		const dy = bottom - top;
		// Ties have no direction; spread them by index so they don't stack.
		angle = Math.abs(dx) + Math.abs(dy) < 1e-6 ? (i * 2.399963) % (2 * Math.PI) : Math.atan2(dy, dx);
	}
	return { x: dist * Math.cos(angle), y: dist * Math.sin(angle) };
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
