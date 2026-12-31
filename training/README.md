# training/

The model was trained by the training collaborator and arrived as a release folder. This folder holds the one script that turns the release into the game's rounds, plus the release itself (git-ignored).

- `build_rounds.ts`: builds `static/data/rounds.json` and the release's private `playtest_rounds.json`. See [PIPELINE.md](../PIPELINE.md) for how to run it and when to rebuild.
- `models/general/constellation-general-3c/`: the model (General 3C). It contains its README, `check.mjs`, the `reference/` engine, its vectors in `static/data/general-3c/` (offline only, not the site's `static/`), and the private `answers/`, `prompts/` and `research/` folders.
