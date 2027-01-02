import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig, type Plugin } from 'vite';
import { appendFileSync, mkdirSync } from 'node:fs';
import { dirname } from 'node:path';

// GitHub Pages serves this project from https://<user>.github.io/Guess2Vec/, so production builds
// for Pages need that sub-path. The deploy workflow sets BASE_PATH=/Guess2Vec; local dev, builds and
// previews leave it unset and run from the root.
const base = process.env.BASE_PATH ?? '';

// Dev server only: finished rounds are POSTed here (src/lib/guesslog.ts) and appended one JSON line
// each to a git-ignored file next to the model release, for checking answer placements later.
const GUESS_FILE = 'training/models/general/constellation-general-3c/guesses.jsonl';
function guessLog(): Plugin {
	return {
		name: 'guess-log',
		apply: 'serve',
		configureServer(server) {
			server.middlewares.use('/__guesses', (req, res) => {
				if (req.method !== 'POST') return void ((res.statusCode = 405), res.end());
				let body = '';
				req.on('data', (chunk) => (body += chunk));
				req.on('end', () => {
					try {
						const line = JSON.stringify(JSON.parse(body));
						mkdirSync(dirname(GUESS_FILE), { recursive: true });
						appendFileSync(GUESS_FILE, line + '\n');
						res.statusCode = 204;
					} catch {
						res.statusCode = 400;
					}
					res.end();
				});
			});
		}
	};
}

export default defineConfig({
	plugins: [
		guessLog(),
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},

			// Static site output for GitHub Pages: every page is prerendered to HTML in build/.
			adapter: adapter({
				pages: 'build',
				assets: 'build',
				// served by GitHub Pages for unknown URLs; boots the app so its error page renders
				fallback: '404.html'
			}),

			paths: {
				base: base as '' | `/${string}`
			}
		})
	]
});
