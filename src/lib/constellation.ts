// Constellation game logic. No DOM or three.js code here; src/routes/+page.svelte draws it.
//
// Six compass words sit at the ends of the x, y and z axes. The player gets five words and
// places each one inside the sphere where they think it belongs. The model's answer for a
// word comes from its hybrid-5.1 scores against the compass words: on each axis,
// (score vs the + end) - (score vs the - end), scaled so a strongly one-sided word reaches
// near the end of that axis.
//
// Coordinates here are the game's own: x, y and z, with z pointing up. The page maps them
// onto three.js axes.
//
// Half-sphere mode: five compass words (both ends of x and y, and only the top of z) and
// every position has z >= 0. A word's height is how much more it scores with the top word
// than with the four around the equator.
//
// Axes are chosen to be readable: each round draws a few familiar candidates around a theme
// and keeps the arrangement whose two ends of each axis are real opposites (the theme's
// words that score high with one end score low with the other) and whose axes don't
// repeat each other. Compass words and words to place must be familiar English words.

import { type GameData, scores, revealsMystery } from './game.ts';

export const AXES = ['x', 'y', 'z'] as const;
export type Vec3 = [number, number, number];

/** Words the player places each round. */
export const PLOT_WORDS = 5;
/** Placement grid: words move in steps of this size. */
export const STEP = 0.1;

/**
 * Scoring tiers by straight-line distance from the model's position, innermost first.
 * The sphere has radius 1, so 0.15 is about one and a half grid steps. Anything farther
 * than the last tier, or a word left unplaced, earns 0. Tune freely.
 */
export const TIERS = [
	{ name: 'Bullseye', maxDist: 0.15, points: 100 },
	{ name: 'Near miss', maxDist: 0.35, points: 50 },
	{ name: 'Same region', maxDist: 0.6, points: 20 }
] as const;

/**
 * Compass words come from the theme word's closest mystery words, so they're related but
 * distinct and a word can lean toward two or three of them at once.
 */
const THEME_POOL = 25;
/** Each compass candidate after the first is drawn from this many best (least similar) ones. */
const COMPASS_CHOICES = 3;
/** Familiar candidates drawn per round; the best arrangement of 5 (or 6) of them becomes the axes. */
const COMPASS_CANDIDATES = 8;
/** The theme's closest this-many familiar words judge how well an arrangement's axes split them. */
const STAT_WORDS = 80;
/** One of this many best arrangements is used, so rounds with the same theme vary. */
const AXIS_CHOICES = 3;
/**
 * Familiarity, as wordfreq Zipf frequency in general English (about 1 = rare, 7 = very common).
 * 3.5 keeps words like barn, carrot and frost; 3.0 also keeps barley, fertilizer and manure.
 */
export const COMPASS_ZIPF = 3.5;
export const PLACE_ZIPF = 3.0;
/** A word to place must be in the top this-many of the theme or a compass word, so it relates to something. */
const RELEVANT_RANK = 40;
/** A word to place must sit at least this far from the center, so it clearly leans somewhere. */
const MIN_TARGET_DIST = 0.35;
/** A word is "off-axis" when its second-strongest coordinate is at least this. */
const OFF_AXIS = 0.25;
/** At least this many of the words placed each round are off-axis. */
const MIN_OFF_AXIS = 2;
/** Model positions are kept inside this radius so none sits on the sphere's surface. */
const TARGET_MAX = 0.95;
/**
 * Per-axis scaling: this share of all words falls within -1..1 before clamping. Lower is softer:
 * a word's weaker leanings stay visible instead of shrinking toward 0.
 */
const SCALE_PERCENTILE = 0.9;

export interface AxisPair {
	/** Word index at the + end. */
	pos: number;
	/** Word index at the - end, or null for the top-only z axis in half-sphere mode. */
	neg: number | null;
}

export interface Constellation {
	/** Half-sphere round: z runs 0..1 and has no - end. */
	half: boolean;
	/** Hidden theme word the compass words were drawn around; shown after the round. */
	theme: number;
	/** Compass words for x, y and z. */
	axes: [AxisPair, AxisPair, AxisPair];
	/** Words the player places. */
	words: number[];
	/** The model's position for each word in `words`. */
	targets: Vec3[];
}

export interface Placement {
	distance: number;
	/** Tier name, or null for 0 points. */
	tier: string | null;
	points: number;
}

/** Hybrid score between two mystery words, averaged both ways (hub penalties make it slightly lopsided). */
function pairScore(data: GameData, a: number, b: number): number {
	return (scores(data, a)![b] + scores(data, b)![a]) / 2;
}

/** Either word's key gives the other away (cow / dairy_cow). */
function overlaps(data: GameData, a: number, b: number): boolean {
	return revealsMystery(data.keys[a], data.keys[b]) || revealsMystery(data.keys[b], data.keys[a]);
}

/** Word indices other than those in `skip`, closest to word m first (m must be a mystery word). */
function closest(data: GameData, m: number, skip: number[] = []): number[] {
	const s = scores(data, m)!;
	return Array.from({ length: data.count }, (_, i) => i)
		.filter((i) => i !== m && !skip.includes(i))
		.sort((a, b) => s[b] - s[a]);
}

/**
 * `count` familiar mystery words from the theme's closest ones, each as unlike the ones already
 * picked as possible (with a little randomness), or null if the theme has too few usable neighbors.
 */
function pickCompass(
	data: GameData,
	theme: number,
	count: number,
	rng: () => number,
	exclude: Set<number>
): number[] | null {
	const isMystery = new Set(data.mystery);
	const pool = closest(data, theme)
		.filter((i) => isMystery.has(i) && !exclude.has(i) && data.zipf[i] >= COMPASS_ZIPF && !overlaps(data, i, theme))
		.slice(0, THEME_POOL);
	if (pool.length < count) return null;
	const chosen = [pool[Math.floor(rng() * Math.min(5, pool.length))]];
	while (chosen.length < count) {
		const ranked = pool
			.filter((m) => !chosen.includes(m) && !chosen.some((c) => overlaps(data, m, c)))
			.map((m) => ({ m, s: Math.max(...chosen.map((c) => pairScore(data, m, c))) }))
			.sort((a, b) => a.s - b.s);
		if (ranked.length === 0) return null;
		chosen.push(ranked[Math.floor(rng() * Math.min(COMPASS_CHOICES, ranked.length))].m);
	}
	return chosen;
}

/** Pearson correlation of two equal-length lists. */
function corr(a: ArrayLike<number>, b: ArrayLike<number>): number {
	const n = a.length;
	let ma = 0;
	let mb = 0;
	for (let k = 0; k < n; k++) [ma, mb] = [ma + a[k] / n, mb + b[k] / n];
	let sab = 0;
	let saa = 0;
	let sbb = 0;
	for (let k = 0; k < n; k++) {
		const [da, db] = [a[k] - ma, b[k] - mb];
		[sab, saa, sbb] = [sab + da * db, saa + da * da, sbb + db * db];
	}
	return saa && sbb ? sab / Math.sqrt(saa * sbb) : 0;
}

/** Every way to choose `size` items from `items`. */
function combinations<T>(items: T[], size: number): T[][] {
	if (size === 0) return [[]];
	return items.flatMap((x, k) => combinations(items.slice(k + 1), size - 1).map((rest) => [x, ...rest]));
}

/** Every way to split an even-length list into pairs. */
function matchings<T>(items: T[]): [T, T][][] {
	if (items.length === 0) return [[]];
	const [a, ...others] = items;
	return others.flatMap((b, k) => matchings(others.filter((_, j) => j !== k)).map((m) => [[a, b] as [T, T], ...m]));
}

/**
 * Picks the most readable axes from the candidates. Lower cost is better:
 * - each pair's ends should be opposites: across the theme's words, scores with one end
 *   should go down as scores with the other go up (negative correlation);
 * - the axes shouldn't repeat each other (their contrasts uncorrelated);
 * - half-sphere: the top word should split words differently from the four around it.
 */
function chooseAxes(
	data: GameData,
	candidates: number[],
	statWords: number[],
	half: boolean,
	rng: () => number
): Constellation['axes'] {
	const S = new Map(candidates.map((c) => [c, Float64Array.from(statWords, (i) => scores(data, c)![i])]));
	const row = (c: number) => S.get(c)!;
	const contrast = ([a, b]: [number, number]) => row(a).map((v, k) => v - row(b)[k]);
	const options: { pairs: [number, number][]; top: number | null; cost: number }[] = [];
	for (const subset of combinations(candidates, half ? 5 : 6)) {
		for (const top of half ? subset : [null]) {
			const rest = subset.filter((c) => c !== top);
			for (const pairs of matchings(rest)) {
				let cost = 0;
				for (const [a, b] of pairs) cost += corr(row(a), row(b));
				const ds = pairs.map(contrast);
				for (let p = 0; p < ds.length; p++) for (let q = p + 1; q < ds.length; q++) cost += Math.abs(corr(ds[p], ds[q]));
				if (top !== null) {
					const around = Float64Array.from(statWords, (_, k) => rest.reduce((sum, c) => sum + row(c)[k], 0) / rest.length);
					cost += corr(row(top), around);
				}
				options.push({ pairs, top, cost });
			}
		}
	}
	options.sort((a, b) => a.cost - b.cost);
	const best = options[Math.floor(rng() * Math.min(AXIS_CHOICES, options.length))];
	const orient = ([a, b]: [number, number]): AxisPair => (rng() < 0.5 ? { pos: a, neg: b } : { pos: b, neg: a });
	const pairs = shuffle(best.pairs, rng).map(orient);
	return (best.top !== null ? [pairs[0], pairs[1], { pos: best.top, neg: null }] : pairs) as Constellation['axes'];
}

/** Second-strongest coordinate, by size: how much a position leans toward a second axis. */
function offAxis(v: Vec3): number {
	return v.map(Math.abs).sort((a, b) => b - a)[1];
}

function shuffle<T>(items: T[], rng: () => number): T[] {
	const out = [...items];
	for (let k = out.length - 1; k > 0; k--) {
		const j = Math.floor(rng() * (k + 1));
		[out[k], out[j]] = [out[j], out[k]];
	}
	return out;
}

function norm(v: Vec3): number {
	return Math.hypot(v[0], v[1], v[2]);
}

export function distance(a: Vec3, b: Vec3): number {
	return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

/** Rounds to the placement grid, without float noise (0.30000000000000004 -> 0.3). */
export function snap(v: number): number {
	return Number((Math.round(v / STEP) * STEP).toFixed(6));
}

/**
 * The model's position of every word for these compass words. An axis with no - end (the
 * half-sphere's z) compares the + word against the average of all the other compass words,
 * and only goes up from 0.
 */
export function modelPositions(data: GameData, axes: Constellation['axes']): Vec3[] {
	const others = (a: number) =>
		axes.flatMap((p, k) => (k === a ? [] : [p.pos, p.neg])).filter((w): w is number => w !== null).map((w) => scores(data, w)!);
	const coords = axes.map(({ pos, neg }, a) => {
		const sp = scores(data, pos)!;
		let diff: Float64Array;
		if (neg !== null) {
			const sn = scores(data, neg)!;
			diff = Float64Array.from({ length: data.count }, (_, i) => sp[i] - sn[i]);
		} else {
			const rest = others(a);
			diff = Float64Array.from({ length: data.count }, (_, i) => sp[i] - rest.reduce((sum, s) => sum + s[i], 0) / rest.length);
		}
		const sorted = Array.from(diff, Math.abs).sort((x, y) => x - y);
		const scale = sorted[Math.floor(SCALE_PERCENTILE * (sorted.length - 1))] || 1;
		const low = neg === null ? 0 : -1;
		return diff.map((d) => Math.max(low, Math.min(1, d / scale)));
	});
	return Array.from({ length: data.count }, (_, i) => {
		const v: Vec3 = [coords[0][i], coords[1][i], coords[2][i]];
		const n = norm(v);
		return n > TARGET_MAX ? (v.map((c) => (c * TARGET_MAX) / n) as Vec3) : v;
	});
}

/** Build a round from a random set of compass words, or null if too few words fit it. */
function tryConstellation(data: GameData, rng: () => number, half: boolean, exclude: Set<number>): Constellation | null {
	const themes = data.mystery.filter((m) => !exclude.has(m) && data.zipf[m] >= COMPASS_ZIPF);
	const theme = themes[Math.floor(rng() * themes.length)];
	const pool = pickCompass(data, theme, COMPASS_CANDIDATES, rng, exclude);
	if (!pool) return null;
	const statWords = closest(data, theme, pool)
		.filter((i) => !exclude.has(i) && data.zipf[i] >= PLACE_ZIPF)
		.slice(0, STAT_WORDS);
	const axes = chooseAxes(data, pool, statWords, half, rng);
	const six = axes.flatMap((p) => [p.pos, p.neg]).filter((c): c is number => c !== null);
	const positions = modelPositions(data, axes);

	// words in the top RELEVANT_RANK of the theme or at least one compass word
	const relevant = new Set<number>();
	for (const c of [theme, ...six]) closest(data, c).slice(0, RELEVANT_RANK).forEach((i) => relevant.add(i));
	const reserved = [theme, ...six];
	const candidates = [...relevant].filter(
		(i) =>
			!exclude.has(i) &&
			data.zipf[i] >= PLACE_ZIPF &&
			!reserved.includes(i) &&
			!reserved.some((c) => overlaps(data, i, c)) &&
			norm(positions[i]) >= MIN_TARGET_DIST
	);

	// Spread the words out: each next word is one of the 3 farthest from those already picked.
	// The first MIN_OFF_AXIS picks must be off-axis, so every round has words between the axes.
	// In half-sphere mode they must also rise at least OFF_AXIS off the floor, so z gets used.
	const words: number[] = [];
	while (words.length < PLOT_WORDS) {
		const needOffAxis = words.length < MIN_OFF_AXIS;
		const ranked = candidates
			.filter(
				(i) =>
					!words.includes(i) &&
					!words.some((w) => overlaps(data, i, w)) &&
					(!needOffAxis || (offAxis(positions[i]) >= OFF_AXIS && (!half || positions[i][2] >= OFF_AXIS)))
			)
			.map((i) => ({
				i,
				d: words.length ? Math.min(...words.map((w) => distance(positions[i], positions[w]))) : rng()
			}))
			.sort((a, b) => b.d - a.d);
		if (ranked.length === 0) return null;
		words.push(ranked[Math.floor(rng() * Math.min(3, ranked.length))].i);
	}
	const shuffled = shuffle(words, rng);
	return { half, theme, axes, words: shuffled, targets: shuffled.map((i) => positions[i]) };
}

/**
 * A new round. `half`: half-sphere mode (five compass words, z >= 0).
 * `exclude`: word indices never used as theme, compass word or word to place (the dev tool's removals).
 */
export function randomConstellation(
	data: GameData,
	rng: () => number = Math.random,
	half = true,
	exclude: Set<number> = new Set()
): Constellation {
	for (let tries = 0; tries < 100; tries++) {
		const round = tryConstellation(data, rng, half, exclude);
		if (round) return round;
	}
	throw new Error('No playable constellation found');
}

/** Score one placement against the model's position; an unplaced word scores 0. */
export function scorePlacement(target: Vec3, guess: Vec3 | null): Placement {
	if (!guess) return { distance: Infinity, tier: null, points: 0 };
	const d = distance(target, guess);
	const tier = TIERS.find((t) => d <= t.maxDist);
	return { distance: d, tier: tier ? tier.name : null, points: tier ? tier.points : 0 };
}
