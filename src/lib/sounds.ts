// Game sounds, played with the Web Audio API.
//
// Audio files (static/sounds/, Pixabay Content License, credited on the About page):
// - startup(): startup.mp3, when the player presses Play on the start screen
// - guess(): guess.mp3, each time the player clicks Next word
// - plot(k): plot.mp3, as the k-th answer fades in; each one plays a little higher than the last
// Synthesized (no files), after the last answer, by how the round went:
// - great(): a short accelerating rattle, a pop, then a bright rising chord
// - ok(): a single soft, slightly flat ding
// - bad(): a low, dull thud
//
// Browsers only allow sound after a user gesture; every sound follows a click (Play or Submit).
// preloadSounds() fetches and decodes the files early so the first one plays without a delay.

import { asset } from '$app/paths';

let ctx: AudioContext | null = null;
let master: GainNode | null = null;

/** Overall volume, 0..1. */
const VOLUME = 0.5;

function audio(): { ctx: AudioContext; out: GainNode } | null {
	if (typeof window === 'undefined' || !('AudioContext' in window)) return null;
	if (!ctx) {
		ctx = new AudioContext();
		master = ctx.createGain();
		master.gain.value = VOLUME;
		master.connect(ctx.destination);
	}
	if (ctx.state === 'suspended') void ctx.resume();
	return { ctx, out: master! };
}

/** A bell-like tone: a sine plus a quieter overtone, fast attack, exponential decay. */
function bell(freq: number, at: number, length: number, level: number, detune = 0) {
	const a = audio();
	if (!a) return;
	const { ctx, out } = a;
	const t = ctx.currentTime + at;
	const env = ctx.createGain();
	env.gain.setValueAtTime(0.0001, t);
	env.gain.exponentialRampToValueAtTime(level, t + 0.008);
	env.gain.exponentialRampToValueAtTime(0.0001, t + length);
	env.connect(out);
	for (const [mult, gain] of [
		[1, 1],
		[2.76, 0.18],
		[5.4, 0.06]
	]) {
		const osc = ctx.createOscillator();
		osc.type = 'sine';
		osc.frequency.value = freq * mult;
		osc.detune.value = detune;
		const g = ctx.createGain();
		g.gain.value = gain;
		osc.connect(g).connect(env);
		osc.start(t);
		osc.stop(t + length + 0.05);
	}
}

/** A burst of filtered noise: clicks for the rattle, a puff for the pop. */
function noise(at: number, length: number, level: number, filterFreq: number, q = 1) {
	const a = audio();
	if (!a) return;
	const { ctx, out } = a;
	const t = ctx.currentTime + at;
	const samples = Math.max(1, Math.floor(ctx.sampleRate * length));
	const buffer = ctx.createBuffer(1, samples, ctx.sampleRate);
	const data = buffer.getChannelData(0);
	for (let i = 0; i < samples; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / samples);
	const src = ctx.createBufferSource();
	src.buffer = buffer;
	const filter = ctx.createBiquadFilter();
	filter.type = 'bandpass';
	filter.frequency.value = filterFreq;
	filter.Q.value = q;
	const g = ctx.createGain();
	g.gain.value = level;
	src.connect(filter).connect(g).connect(out);
	src.start(t);
}

/** A pitched sweep (sine), for the pop's body and the bad thud. */
function sweep(from: number, to: number, at: number, length: number, level: number, type: OscillatorType = 'sine') {
	const a = audio();
	if (!a) return;
	const { ctx, out } = a;
	const t = ctx.currentTime + at;
	const osc = ctx.createOscillator();
	osc.type = type;
	osc.frequency.setValueAtTime(from, t);
	osc.frequency.exponentialRampToValueAtTime(to, t + length);
	const env = ctx.createGain();
	env.gain.setValueAtTime(0.0001, t);
	env.gain.exponentialRampToValueAtTime(level, t + 0.01);
	env.gain.exponentialRampToValueAtTime(0.0001, t + length);
	const filter = ctx.createBiquadFilter();
	filter.type = 'lowpass';
	filter.frequency.value = 900;
	osc.connect(filter).connect(env).connect(out);
	osc.start(t);
	osc.stop(t + length + 0.05);
}

const C6 = 1046.5;
const semis = (n: number) => C6 * 2 ** (n / 12);

const FILES = { guess: 'sounds/guess.mp3', plot: 'sounds/plot.mp3', startup: 'sounds/startup.mp3' } as const;
type SoundName = keyof typeof FILES;
const bytes = new Map<SoundName, Promise<ArrayBuffer | null>>();
const decoded = new Map<SoundName, Promise<AudioBuffer | null>>();

/** Downloads the sound files (no audio is started, so this is safe before any click). */
export function preloadSounds() {
	for (const [name, path] of Object.entries(FILES) as [SoundName, (typeof FILES)[SoundName]][]) {
		if (bytes.has(name)) continue;
		bytes.set(
			name,
			fetch(asset(path))
				.then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(`${path}: HTTP ${r.status}`))))
				.catch((err) => {
					console.warn('sound not loaded', err);
					return null;
				})
		);
	}
}

/** Plays a sound file; rate above 1 plays it faster and higher. */
/** Volume of the audio files relative to the synthesized sounds (1 = as recorded, through VOLUME). */
const FILE_LEVEL = 1.6;

async function playFile(name: SoundName, rate = 1, level = FILE_LEVEL) {
	const a = audio();
	if (!a) return;
	preloadSounds();
	if (!decoded.has(name)) {
		decoded.set(
			name,
			bytes.get(name)!.then((data) => (data ? a.ctx.decodeAudioData(data.slice(0)) : null)).catch(() => null)
		);
	}
	const buffer = await decoded.get(name);
	if (!buffer) return;
	const src = a.ctx.createBufferSource();
	src.buffer = buffer;
	src.playbackRate.value = rate;
	const g = a.ctx.createGain();
	g.gain.value = level;
	src.connect(g).connect(a.out);
	src.start();
}

/** Semitones each answer's plot sound rises over the one before (0 plays them all the same). */
const PLOT_STEP = 2;

/** The k-th answer (0-based) appearing. */
export function plot(k: number) {
	void playFile('plot', 2 ** ((PLOT_STEP * k) / 12));
}

/** The player asked for the next word. */
export function guess() {
	void playFile('guess');
}

/** The player pressed Play. */
export function startup() {
	void playFile('startup');
}

/** Great round: an accelerating rattle (~0.6 s), a pop, then a bright rising chord. */
export function great() {
	let at = 0;
	let gap = 0.09;
	while (at < 0.6) {
		noise(at, 0.025, 0.5, 3200 + Math.random() * 1500, 4);
		at += gap;
		gap = Math.max(0.025, gap * 0.82);
	}
	noise(at, 0.08, 0.9, 1500, 0.8);
	sweep(700, 160, at, 0.12, 0.5);
	for (const [k, n] of [0, 4, 7, 12, 16].entries()) bell(semis(n), at + 0.06 + k * 0.05, 1.4, 0.3);
}

/** OK round: one softer ding, a touch flat and lower than the reveal dings. */
export function ok() {
	bell(semis(-5), 0.05, 0.6, 0.28, -30);
}

/** Bad round: a low, dull thud. */
export function bad() {
	sweep(140, 55, 0.05, 0.45, 0.6, 'triangle');
	noise(0.05, 0.12, 0.25, 180, 0.7);
}
