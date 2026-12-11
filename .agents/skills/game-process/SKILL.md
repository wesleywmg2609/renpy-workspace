---
name: game-process
description: Run or resume an explicitly requested end-to-end Ren'Py pipeline for one local release.
---

# Game Process

Use for a requested full pipeline and one resolved release. Run `python -m scripts.workspace process GAME [--version VERSION] [--target-language {zh-CN,zh-TW}] [--mode {auto,export,convert,generate}]`. It maintains a target- and display-language processing checkpoint and report, reusing compatible language-independent analysis, reviews, and generated outputs.

1. Inspect the report and checkpoint for the first incomplete stage (`python -m scripts.workspace status GAME --target-language LANG`). The pipeline handles analysis, localization detection, mode selection (`export`, `convert`, or `generate`), patch and ZIP generation, and static validation.
2. Load `game-translation` only when the requested pipeline requires reviewed translation data (`generate` mode with missing or modified content). `export` and `convert` run deterministically in Python without AI. Supply a separate review batch with `--translation-review` only in `generate` mode.
3. Resume with the same release, target language, and mode. Verify the report and checkpoint show actual stage outcomes, selected mode, provenance, output paths, and validation status. Report blocked stages and outstanding verification.

When a backup error stops a replacement, inspect the reported path and resolve the error before resuming. See [backup verification and restoration](../../../README.md#backups-and-restoration).
