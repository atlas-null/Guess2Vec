import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

// GitHub Pages serves this project from https://<user>.github.io/Guess2Vec/, so production builds
// for Pages need that sub-path. The deploy workflow sets BASE_PATH=/Guess2Vec; local dev, builds and
// previews leave it unset and run from the root.
const base = process.env.BASE_PATH ?? '';

export default defineConfig({
	plugins: [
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
