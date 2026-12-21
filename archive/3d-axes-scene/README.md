# 3D axes scene (archived)

Spinning three.js axes for the home page: a grid, x/y/z axes with cone tips, thin 3D Fira Code letters,
throw-to-spin with friction, an upright pull, and settling into the nearest corner view.

This folder is outside `src/` and `static/`, so nothing here is built, served, or type-checked.

## Files

- `+page.svelte` is the full home page as it was, including the background image, blur, and title.
- `fira-code-xyz.typeface.json` holds the Fira Code glyphs x, y, z as three.js typeface JSON. The page loads it from `/fonts/fira-code-xyz.typeface.json`.

## Restore

1. Copy `+page.svelte` to `src/routes/+page.svelte`.
2. Copy `fira-code-xyz.typeface.json` to `static/fonts/fira-code-xyz.typeface.json`.

It needs the `three` package, which is still in `package.json`, and `@fontsource-variable/fira-code`, which the layout imports.
