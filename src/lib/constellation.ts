// Constellation game logic. No DOM or three.js code here; src/routes/+page.svelte draws it.
//
// Five compass words sit at the ends of the axes: both ends of x and y, and only the top of z,
// so the board is a half sphere and every position has z >= 0. The player gets five words and
// places each one where they think it belongs. The model's answer for a word comes from its
// scores (game.ts) against the compass words: on x and y, (score vs the + end) - (score vs the
// - end); on z, how much more it scores with the top word than with the four around the floor.
// Radial scaling then sets how far from the centre it sits.
//
// Coordinates here are the game's own: x, y and z, with z pointing up. The page maps them
// onto three.js axes. training/build_rounds.ts runs this engine offline to precompute rounds.
//
// Axes are chosen to be readable: each round draws a few familiar candidates around a theme
// and keeps the arrangement whose two ends of each axis are real opposites (the theme's
// words that score high with one end score low with the other) and whose axes don't
// repeat each other. Compass words and words to place must be familiar English words.

import { type GameData, scores, revealsMystery } from './game.ts';

export const AXES = ['x', 'y', 'z'] as const;

/**
 * Direction bonus, added to the tier points (even when the distance earns no tier). The half-sphere
 * floor splits into four quadrants by the signs of x and y. Both signs match the answer: same
 * quadrant. Only one matches: same half (two quadrants). A coordinate of exactly 0 counts as neither
 * side, so a word left at the centre earns no bonus.
 */
export const QUADRANT_BONUS = 10;
export const HALF_BONUS = 5;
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
 * Compass words come from the theme word's closest scored words, so they're related but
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
 * Familiarity, on the release's Zipf-like scale (about 1 = rare, 7 = very common; words new in
 * General 2C carry proxies of 3.5, 3.0 or 0). Compass words need 3.5, words to place 3.0.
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
 * Per-axis scaling. Each axis divides a word's score gap (+ end minus - end) by this percentile of
 * |gap| across every word, then bends it with tanh(SCALE_GAIN * gap / scale) instead of a hard clamp.
 *
 * Playtest (2026-12-29, 50 guesses): the old rule (90th percentile, hard clamp to +-1) pinned about
 * half the answers into a corner, because almost every word in play is in the top 10% of gaps.
 * Percentile 0.98 with gain 1.5 cut corner answers 24 -> 15 and raised the player's points 720 -> 860,
 * while a "park every word at the centre" player stayed as far behind as before (gap 580 both ways).
 * Softer settings (0.99+) remove corners entirely but crowd answers toward the centre, which then
 * scores almost as well as trying. Not the release reference engine's rule: its boards.json targets
 * no longer match, so playtest recomputes targets with this function.
 */
const SCALE_PERCENTILE = 0.98;
const SCALE_GAIN = 1.5;
/**
 * A word to place must have its meaning (plain vector cosine) and its blended score lean the same
 * way on every axis it clearly leans on (|coordinate| >= this). In the playtest, players matched the
 * model's side 85% of the time when the two agreed and only 50% when they didn't (calculator nearer
 * paper than screen, hurricane nearer dry than wet).
 */
const AGREE_LEAN = 0.2;
/**
 * At most this many words per round may land in a corner (one coordinate >= 0.9, or both floor
 * coordinates >= 0.6). The spread-out picking below otherwise favours corners: 42% of answers in
 * random rounds were corners.
 */
const MAX_CORNERS = 1;
/**
 * Weight for the two ends of an axis being the same kind of word (vector cosine), so axes read as
 * hot/cold or buy/sell rather than storm/heart. Opposites are used in the same kinds of sentences,
 * so they have similar vectors even though they sort other words in opposite ways.
 */
const PAIR_KINSHIP = 1.5;

/**
 * How the five words to place are picked (selection v2, 2026-12-29). The fixed playtest boards were
 * one tight category each (nose, toe, lung, skin), and generated rounds drifted to loose links
 * (friend: candle, atom). These rules ask for words from different kinds of things that still tie
 * into the board. LEGACY_SELECTION turns them all off and reproduces the earlier rounds exactly.
 */
export interface Selection {
	/** Max meaning cosine between any two words placed in the same round (different kinds of things). */
	maxWordKinship: number;
	/** Max meaning cosine between a word to place and the theme or any compass word (no toe on a foot axis). */
	maxCompassKinship: number;
	/** A word to place must be in the top RELEVANT_RANK of at least this many of the theme and compass words. */
	minLinks: number;
	/** How far down the theme's or a compass word's closest list a word to place may come from. */
	relevantRank: number;
}
export const SELECTION_V2: Selection = { maxWordKinship: 0.45, maxCompassKinship: 0.6, minLinks: 1, relevantRank: 25 };
export const LEGACY_SELECTION: Selection = { maxWordKinship: Infinity, maxCompassKinship: Infinity, minLinks: 1, relevantRank: RELEVANT_RANK };
/** The rules in use; training/build_rounds.ts can swap in LEGACY_SELECTION to rebuild the old rounds. */
export const selection: Selection = { ...SELECTION_V2 };

/**
 * Radial scaling (2026-12-29). With per-axis tanh alone, a word that leans on two or three axes
 * adds up past 1 and is clipped to TARGET_MAX: over 75% of playtest answers sat exactly on the
 * 0.95 cap. With radial scaling on, an answer keeps its direction, but its distance from the centre
 * comes from how strongly it leans compared with the board's related words (the top RADIAL_RANK of
 * each compass word): the weakest of them sit at `low`, the strongest at TARGET_MAX, and the rest
 * in between, shaped by `power` (above 1 pulls answers toward the centre).
 * Tuned on 85 playtest guesses: low 0.45 / power 0.6 spreads generated answers like the player's own
 * placements (radius median 0.85, 10th percentile 0.62 vs the player's 0.85 / 0.61, where before
 * every percentile was 0.95), raises the player's replayed points 1620 -> 1730 and keeps the lead
 * over a centre-only player (1270 vs 1310). Lower `low` pulls answers in further, but below about
 * 0.35 parking every word at the centre starts to beat playing (the tiers are absolute distances).
 * LEGACY_RADIAL turns it off (per-axis tanh plus the cap, as before).
 */
export interface Radial {
	enabled: boolean;
	low: number;
	power: number;
}
export const RADIAL_V1: Radial = { enabled: true, low: 0.45, power: 0.6 };
export const LEGACY_RADIAL: Radial = { enabled: false, low: 0, power: 1 };
export const radial: Radial = { ...RADIAL_V1 };
const RADIAL_RANK = 40;

export interface AxisPair {
	/** Word index at the + end. */
	pos: number;
	/** Word index at the - end, or null for the top-only z axis. */
	neg: number | null;
}

export interface Constellation {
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
	/** QUADRANT_BONUS, HALF_BONUS or 0; already included in `points`. */
	bonus: number;
	points: number;
}

/** Score between two scored words, averaged both ways (hub penalties make it slightly lopsided). */
function pairScore(data: GameData, a: number, b: number): number {
	return (scores(data, a)![b] + scores(data, b)![a]) / 2;
}

/** Either word's key gives the other away (cow / dairy_cow). */
function overlaps(data: GameData, a: number, b: number): boolean {
	return revealsMystery(data.keys[a], data.keys[b]) || revealsMystery(data.keys[b], data.keys[a]);
}

/** Word indices other than those in `skip`, closest to word m first (m must have a score row). */
function closest(data: GameData, m: number, skip: number[] = []): number[] {
	const s = scores(data, m)!;
	return Array.from({ length: data.count }, (_, i) => i)
		.filter((i) => i !== m && !skip.includes(i))
		.sort((a, b) => s[b] - s[a]);
}

/**
 * `count` familiar scored words from the theme's closest ones, each as unlike the ones already
 * picked as possible (with a little randomness), or null if the theme has too few usable neighbors.
 */
function pickCompass(
	data: GameData,
	theme: number,
	count: number,
	rng: () => number
): number[] | null {
	const isMystery = new Set(data.mystery);
	const pool = closest(data, theme)
		.filter((i) => isMystery.has(i) && data.zipf[i] >= COMPASS_ZIPF && !overlaps(data, i, theme))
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
 * - the top word should split words differently from the four around it.
 */
function chooseAxes(
	data: GameData,
	candidates: number[],
	statWords: number[],
	rng: () => number
): Constellation['axes'] {
	const S = new Map(candidates.map((c) => [c, Float64Array.from(statWords, (i) => scores(data, c)![i])]));
	const row = (c: number) => S.get(c)!;
	const contrast = ([a, b]: [number, number]) => row(a).map((v, k) => v - row(b)[k]);
	const options: { pairs: [number, number][]; top: number; cost: number }[] = [];
	for (const subset of combinations(candidates, 5)) {
		for (const top of subset) {
			const rest = subset.filter((c) => c !== top);
			for (const pairs of matchings(rest)) {
				let cost = 0;
				for (const [a, b] of pairs) cost += corr(row(a), row(b)) - PAIR_KINSHIP * cosine(data, a, b);
				const ds = pairs.map(contrast);
				for (let p = 0; p < ds.length; p++) for (let q = p + 1; q < ds.length; q++) cost += Math.abs(corr(ds[p], ds[q]));
				const around = Float64Array.from(statWords, (_, k) => rest.reduce((sum, c) => sum + row(c)[k], 0) / rest.length);
				cost += corr(row(top), around);
				options.push({ pairs, top, cost });
			}
		}
	}
	options.sort((a, b) => a.cost - b.cost);
	const best = options[Math.floor(rng() * Math.min(AXIS_CHOICES, options.length))];
	const orient = ([a, b]: [number, number]): AxisPair => (rng() < 0.5 ? { pos: a, neg: b } : { pos: b, neg: a });
	const pairs = shuffle(best.pairs, rng).map(orient);
	return [pairs[0], pairs[1], { pos: best.top, neg: null }];
}

/** Second-strongest coordinate, by size: how much a position leans toward a second axis. */
function isCorner(v: Vec3): boolean {
	return Math.max(...v.map(Math.abs)) >= 0.9 || (Math.abs(v[0]) >= 0.6 && Math.abs(v[1]) >= 0.6);
}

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
		return diff.map((d) => Math.max(low, Math.tanh((SCALE_GAIN * d) / scale)));
	});
	const raw = Array.from({ length: data.count }, (_, i): Vec3 => [coords[0][i], coords[1][i], coords[2][i]]);
	if (radial.enabled) {
		// rank each word's lean strength among the board's related words
		const related = new Set<number>();
		for (const w of axes.flatMap((p) => [p.pos, p.neg]).filter((w): w is number => w !== null))
			closest(data, w).slice(0, RADIAL_RANK).forEach((i) => related.add(i));
		const ref = [...related].map((i) => norm(raw[i])).sort((x, y) => x - y);
		const rank = (r: number) => {
			let lo = 0;
			let hi = ref.length;
			while (lo < hi) {
				const mid = (lo + hi) >> 1;
				if (ref[mid] < r) lo = mid + 1;
				else hi = mid;
			}
			return ref.length > 1 ? Math.min(1, lo / (ref.length - 1)) : 1;
		};
		return raw.map((v) => {
			const n = norm(v);
			if (n === 0) return v;
			const r = radial.low + (TARGET_MAX - radial.low) * rank(n) ** radial.power;
			return v.map((c) => (c * r) / n) as Vec3;
		});
	}
	return raw.map((v) => {
		const n = norm(v);
		return n > TARGET_MAX ? (v.map((c) => (c * TARGET_MAX) / n) as Vec3) : v;
	});
}

/** Cosine of two words' unit vectors (their plain meaning, without sentence or paragraph evidence). */
function cosine(data: GameData, a: number, b: number): number {
	let s = 0;
	for (let d = 0; d < data.dims; d++) s += data.V[a * data.dims + d] * data.V[b * data.dims + d];
	return s;
}

/**
 * Whether word i's meaning leans the same way as its position on every axis it clearly leans on.
 * The top axis compares the top word against the average of the four around it, like modelPositions.
 */
function meaningAgrees(data: GameData, axes: Constellation['axes'], i: number, p: Vec3): boolean {
	const around = axes.flatMap((a) => [a.pos, a.neg]).filter((w): w is number => w !== null);
	return axes.every(({ pos, neg }, a) => {
		if (Math.abs(p[a]) < AGREE_LEAN) return true;
		const rest = neg !== null ? [neg] : around.filter((w) => w !== pos);
		const lean = cosine(data, pos, i) - rest.reduce((sum, w) => sum + cosine(data, w, i), 0) / rest.length;
		return Math.sign(lean) === Math.sign(p[a]);
	});
}

/** Build a round from a random set of compass words, or null if too few words fit it. */
function tryConstellation(data: GameData, rng: () => number): Constellation | null {
	const themes = data.mystery.filter((m) => data.zipf[m] >= COMPASS_ZIPF);
	const theme = themes[Math.floor(rng() * themes.length)];
	const pool = pickCompass(data, theme, COMPASS_CANDIDATES, rng);
	if (!pool) return null;
	const statWords = closest(data, theme, pool)
		.filter((i) => data.zipf[i] >= PLACE_ZIPF)
		.slice(0, STAT_WORDS);
	const axes = chooseAxes(data, pool, statWords, rng);
	const six = axes.flatMap((p) => [p.pos, p.neg]).filter((c): c is number => c !== null);
	const positions = modelPositions(data, axes);

	// words in the top RELEVANT_RANK of the theme or the compass words
	// (selection.minLinks of them), and not the same kind of thing as any of them
	const links = new Map<number, number>();
	for (const c of [theme, ...six]) closest(data, c).slice(0, selection.relevantRank).forEach((i) => links.set(i, (links.get(i) ?? 0) + 1));
	const reserved = [theme, ...six];
	const candidates = [...links.keys()].filter(
		(i) =>
			links.get(i)! >= selection.minLinks &&
			reserved.every((c) => cosine(data, i, c) <= selection.maxCompassKinship) &&
			data.zipf[i] >= PLACE_ZIPF &&
			!reserved.includes(i) &&
			!reserved.some((c) => overlaps(data, i, c)) &&
			norm(positions[i]) >= MIN_TARGET_DIST &&
			meaningAgrees(data, axes, i, positions[i])
	);

	// Spread the words out: each next word is one of the 3 farthest from those already picked.
	// The first MIN_OFF_AXIS picks must be off-axis, so every round has words between the axes.
	// They must also rise at least OFF_AXIS off the floor, so z gets used.
	const words: number[] = [];
	while (words.length < PLOT_WORDS) {
		const needOffAxis = words.length < MIN_OFF_AXIS;
		const ranked = candidates
			.filter(
				(i) =>
					!words.includes(i) &&
					!words.some((w) => overlaps(data, i, w) || cosine(data, i, w) > selection.maxWordKinship) &&
					(!isCorner(positions[i]) || words.filter((w) => isCorner(positions[w])).length < MAX_CORNERS) &&
					(!needOffAxis || (offAxis(positions[i]) >= OFF_AXIS && positions[i][2] >= OFF_AXIS))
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
	return { theme, axes, words: shuffled, targets: shuffled.map((i) => positions[i]) };
}

/**
 * A new round.
 */
export function randomConstellation(data: GameData, rng: () => number = Math.random): Constellation {
	for (let tries = 0; tries < 100; tries++) {
		const round = tryConstellation(data, rng);
		if (round) return round;
	}
	throw new Error('No playable constellation found');
}

/** Score one placement against the model's position; an unplaced word scores 0. */
export function scorePlacement(target: Vec3, guess: Vec3 | null): Placement {
	if (!guess) return { distance: Infinity, tier: null, bonus: 0, points: 0 };
	const d = distance(target, guess);
	const tier = TIERS.find((t) => d <= t.maxDist);
	const sameSide = (a: number) => Math.sign(guess[a]) !== 0 && Math.sign(guess[a]) === Math.sign(target[a]);
	const matches = Number(sameSide(0)) + Number(sameSide(1));
	const bonus = matches === 2 ? QUADRANT_BONUS : matches === 1 ? HALF_BONUS : 0;
	return { distance: d, tier: tier ? tier.name : null, bonus, points: (tier ? tier.points : 0) + bonus };
}
