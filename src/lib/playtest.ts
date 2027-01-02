// Playtest boards (?playtest on the dev server): replays the release's fixed boards.
//
// General 3C: answers/boards.json has 87 boards (B09 is left out by the release); the game is
// half-sphere only, so the 43 half-sphere boards are played. training/build_rounds.ts precomputes them
// with the game's own engine into the release folder's playtest_rounds.json (same format as
// static/data/rounds.json, see rounds.ts).
//
// That file lives in the git-ignored release folder and is read with import.meta.glob inside an
// import.meta.env.DEV check, so it never reaches a production build. Finished boards go into the
// guess log like any round (guesslog.ts).

import { unpackRounds, type PlayRound, type RoundsFile } from './rounds.ts';

/** The release's fixed boards, or null when not on the dev server or the precomputed file is missing. */
export async function loadPlaytest(): Promise<PlayRound[] | null> {
	if (!import.meta.env.DEV) return null;
	const files = import.meta.glob<{ default: RoundsFile }>('/training/models/general/constellation-general-3c/playtest_rounds.json');
	const entry = Object.values(files)[0];
	return entry ? unpackRounds((await entry()).default) : null;
}
