---
name: game-process
description: Run or resume an explicitly requested end-to-end Ren'Py pipeline for one local release.
---

# Game Process

Use for a requested full pipeline and one resolved release. Run `python -m scripts.workspace process GAME [--version VERSION] [--target-language {zh-CN,zh-TW}] [--mode {auto,export,convert,generate}]`. The pipeline shares source analysis across both targets and updates the relevant sections in `progress.json` and `validation.json`.

Use the workspace defaults in `analysis.sourceLanguage`, `translation.targetLanguage`, and `translation.mode` unless the request specifies an override.

1. Inspect the report and checkpoint for the first incomplete stage with `python -m scripts.workspace status GAME`. Pass `--target-language LANG` when inspecting a target different from the configured default. The pipeline handles analysis, localization detection, mode selection, patch and ZIP generation, and static validation.
2. Load `game-translation` only when the requested pipeline requires reviewed translation data (`generate` mode with missing or modified content). `export` and `convert` run deterministically in Python without AI. Supply a separate review batch with `--translation-review` only in `generate` mode.
3. Treat a review-required translation block as expected. Use `handoff` for context, prepare the review, then run `translation` and `validate` for the target. `status` and the generated `progress.md` derive overall status from the current records. Run `reports` to regenerate the Markdown.

When a backup error stops a replacement, inspect the reported path and resolve the error before resuming. See [backup verification and restoration](../../../README.md#backups-and-restoration).
