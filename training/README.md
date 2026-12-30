# training/

The model is trained by the training collaborator and arrives as a release folder. This folder holds the one script that turns a release into the game's rounds, plus the releases themselves (git-ignored).

- `build_rounds.ts`: builds `static/data/rounds.json` and the release's private `playtest_rounds.json`. See [PIPELINE.md](../PIPELINE.md) for how to run it and when to rebuild.
- `models/general/constellation-general-2c/`: the current release (General 2C). It contains its README, `check.mjs`, the `reference/` engine, `data/`, and the private `answers/`, `prompts/` and `research/` folders.
- `models/general/review/`: local tuning scripts and backups.
  - `parity.ts` checks the engine reproduces the current rounds.
  - `eval_selection.ts` compares word-selection settings.
  - `backup-before-selection-v2/` and `rounds.general-gen002c.2.json` are restore points for the selection and radial-scaling changes.
