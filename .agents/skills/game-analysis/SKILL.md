---
name: game-analysis
description: Collect and verify static evidence for one local Ren'Py release, including source coverage and existing localization detection.
---

# Game Analysis

Use for source inventories, static script evidence, or existing localization checks. The input is a requested game directory under `games/` and one resolved local release.

1. Run `python -m scripts.workspace analysis GAME`. Use `versions GAME` when needed and pass `--version VERSION`, `--source-language {en,zh-CN,zh-TW}` (default `en`), or a trusted `--source-export PATH` when relevant. Analysis is independent of translation target languages and modes; the same analysis is reused for both `zh-CN` and `zh-TW`. Standard RPYC2 compiled-only scripts are safely decompiled statically without executing game code; use `python -m scripts.workspace decompile GAME [--version VERSION] [--all]` to export decompiled `.rpy` files under `context/source-exports/` when needed. The export path is relative to the game under `context/source-exports/`.
2. Read the outcome and `context/game-info.json` for source identity, fingerprint, detected localizations (`detectedLocalizations` and `chineseVariants`), coverage, and limitations. Query only relevant records in `context/script-analysis.json`. Read nearby lines from the corresponding file under `context/extracted-scripts/` when needed.
3. Confirm the analysis validation result and report source coverage. The CLI maintains `context/analysis-progress.json`, per-script caches, and the extracted source snapshot. Repeat the command with the same selection to recover an interrupted run.

Analysis cache version 25 rebuilds saved evidence and per-script parses created before the Ren'Py 8.4 dialogue escape and compiled ID fixes. Rerun analysis for the selected release to refresh both caches automatically, even when the source fingerprint is unchanged.

The deliverable is analysis evidence and its static validation. Leave patch generation and semantic translation review to their own workflows.

If a required backup fails verification, resolve the backup error before retrying. Match the archived analysis files to their source fingerprint when restoring. See [backup verification and restoration](../../../README.md#backups-and-restoration).
