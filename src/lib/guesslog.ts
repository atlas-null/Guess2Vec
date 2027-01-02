// Playtest guess log: every finished round is saved so answer placements can be checked for
// fairness later (and replayed against engine changes). Each entry is kept in this browser's
// localStorage; on the dev server it is also appended to GUESS_FILE (see vite.config.ts).

import type { Vec3 } from './constellation.ts';
import type { PlayRound } from './rounds.ts';

const STORE = 'guess2vec-guesses';
/** Dev-server endpoint that appends one JSON line to the guess file. */
export const GUESS_ENDPOINT = '/__guesses';

export interface GuessEntry {
	/** When the round finished (ISO time). */
	at: string;
	/** ROUNDS_VERSION the answers came from. */
	version: string;
	/** 'round' for generated rounds, 'playtest' for the release's fixed boards. */
	mode: 'round' | 'playtest';
	id: string;
	theme: string | null;
	/** Compass words: x +/-, y +/-, z top. */
	axes: PlayRound['axes'];
	words: string[];
	/** The model's answer for each word. */
	targets: Vec3[];
	/** Where the player put each word. */
	guesses: (Vec3 | null)[];
	distances: number[];
	points: number[];
	total: number;
}

export function savedGuesses(): GuessEntry[] {
	try {
		return JSON.parse(localStorage.getItem(STORE) ?? '[]');
	} catch {
		return [];
	}
}

/** Saves one finished round: to localStorage, and to the guess file when on the dev server. */
export function recordRound(entry: GuessEntry): void {
	try {
		localStorage.setItem(STORE, JSON.stringify([...savedGuesses(), entry]));
	} catch (err) {
		console.warn('could not save guesses', err);
	}
	if (import.meta.env.DEV) {
		fetch(GUESS_ENDPOINT, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(entry) }).catch(
			(err) => console.warn('could not write the guess file', err)
		);
	}
}

/** Downloads every round saved in this browser as JSON Lines (one round per line). */
export function downloadGuesses(): void {
	const text = savedGuesses().map((e) => JSON.stringify(e)).join('\n') + '\n';
	const url = URL.createObjectURL(new Blob([text], { type: 'application/x-ndjson' }));
	const a = Object.assign(document.createElement('a'), { href: url, download: `guess2vec-guesses-${new Date().toISOString().slice(0, 10)}.jsonl` });
	a.click();
	URL.revokeObjectURL(url);
}
