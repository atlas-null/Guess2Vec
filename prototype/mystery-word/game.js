// Mystery-word game logic. No DOM code here. The site's version is src/lib/game.ts.
// Scores are hybrid-5.1, precomputed per mystery word by training/export_game_data.py
// (mystery word = 1.000). Plain cosine is used only to pick dissimilar bounds.

export const NEIGHBORHOOD = 50;   // words closest to the mystery word (override with ?n=)
export const BOUND_POOL = 10;     // farthest neighbors considered for the second bound
export const CLUE_MIN_USES = 20;  // bounds must be words with reliable vectors

export async function loadData(base = './data') {
	const get = async (name) => {
		const r = await fetch(`${base}/${name}?v=hybrid-5.1`);
		if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
		return r;
	};
	const [meta, words, buf, sbuf] = await Promise.all([
		get('meta.json').then((r) => r.json()),
		get('words.json').then((r) => r.json()),
		get('vectors.bin').then((r) => r.arrayBuffer()),
		get('scores.bin').then((r) => r.arrayBuffer())
	]);
	if (buf.byteLength !== meta.count * meta.dims * 4) {
		throw new Error(`vectors.bin is ${buf.byteLength} bytes, expected ${meta.count * meta.dims * 4}`);
	}
	if (sbuf.byteLength !== meta.mystery_count * meta.count * 4) {
		throw new Error(`scores.bin is ${sbuf.byteLength} bytes, expected ${meta.mystery_count * meta.count * 4}`);
	}
	const mysteryRow = new Map(words.mystery.map((m, r) => [m, r]));
	// Float32Array uses platform byte order; every browser platform is little-endian.
	return { ...words, meta, dims: meta.dims, count: meta.count, V: new Float32Array(buf), S: new Float32Array(sbuf), mysteryRow };
}

/** Hybrid score of every word against mystery word m, or null if m isn't a mystery word. */
export function scores(data, m) {
	const r = data.mysteryRow.get(m);
	return r === undefined ? null : data.S.subarray(r * data.count, (r + 1) * data.count);
}

export function sim(data, i, j) {
	const { V, dims } = data;
	let s = 0;
	for (let d = 0; d < dims; d++) s += V[i * dims + d] * V[j * dims + d];
	return s;
}

/** A clue must not give the mystery word away (cow -> dairy_cow, cowshed). */
function revealsMystery(key, mysteryKey) {
	return key.split('_').some(
		(t) => t === mysteryKey || t.startsWith(mysteryKey) || (t.length >= 3 && mysteryKey.startsWith(t))
	);
}

/**
 * Build a round for mystery index m, or null if it has fewer than two usable clues.
 * Bounds: the farthest usable neighbor, then the one among the next farthest
 * that is least similar to the first, so the clues point different ways.
 */
export function makeRound(data, m, size = NEIGHBORHOOD) {
	const sims = scores(data, m);
	if (!sims) return null;
	const order = Array.from({ length: data.count }, (_, i) => i)
		.filter((i) => i !== m)
		.sort((a, b) => sims[b] - sims[a]);
	const neighborhood = order.slice(0, size);
	const mk = data.keys[m];
	const usable = neighborhood
		.filter((i) => data.uses[i] >= CLUE_MIN_USES && !revealsMystery(data.keys[i], mk))
		.reverse(); // farthest first
	if (usable.length < 2) return null;
	const b1 = usable[0];
	const pool = usable.slice(1, 1 + BOUND_POOL);
	const b2 = pool.reduce((best, i) => (sim(data, i, b1) < sim(data, best, b1) ? i : best));
	return { mystery: m, sims, neighborhood, bounds: [b1, b2], radius: Math.min(sims[b1], sims[b2]) };
}

/**
 * Up to `count` words from inside the bounds, chosen at random and shuffled,
 * so their order says nothing about closeness. Skips the bounds and any word
 * that contains the mystery word.
 */
export function wordBank(data, round, count = 20, rng = Math.random) {
	const mk = data.keys[round.mystery];
	const pool = round.neighborhood.filter(
		(i) => round.sims[i] >= round.radius && !round.bounds.includes(i) && !revealsMystery(data.keys[i], mk)
	);
	for (let k = pool.length - 1; k > 0; k--) {
		const j = Math.floor(rng() * (k + 1));
		[pool[k], pool[j]] = [pool[j], pool[k]];
	}
	return pool.slice(0, count);
}

export function randomRound(data, rng = Math.random, size = NEIGHBORHOOD) {
	for (let tries = 0; tries < 100; tries++) {
		const m = data.mystery[Math.floor(rng() * data.mystery.length)];
		const round = makeRound(data, m, size);
		if (round) return round;
	}
	throw new Error('No playable mystery word found');
}

/** Map typed text to a word index, or -1. Tries simple plurals too. */
export function lookup(data, text) {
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

export function scoreGuess(round, i) {
	const s = round.sims[i];
	return { index: i, sim: s, solved: i === round.mystery, within: i === round.mystery || s >= round.radius };
}

/** Small seeded RNG (mulberry32) so a round can be replayed with ?seed=. */
export function seededRng(seed) {
	let a = seed >>> 0;
	return () => {
		a = (a + 0x6d2b79f5) >>> 0;
		let t = a;
		t = Math.imul(t ^ (t >>> 15), t | 1);
		t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	};
}
