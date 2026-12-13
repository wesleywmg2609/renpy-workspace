---
name: game-analysis
description: Collect and verify static evidence for one local Ren'Py release, including source coverage and existing localization detection.
---

# Game Analysis

Use for source inventories, static script evidence, or existing localization checks. The input is a requested game directory under `games/` and one resolved local release.

1. Run `python -m scripts.workspace analysis GAME`. Use `versions GAME` when needed and pass `--version VERSION` or a trusted `--source-export PATH` when relevant. The source language uses `analysis.sourceLanguage` in `config.json` with an `en` fallback. Use `--source-language` for a one-time override. Analysis is independent of translation targets and modes, and its evidence is shared across target languages. Standard RPYC2 compiled-only scripts can be decompiled statically with `python -m scripts.workspace decompile GAME [--version VERSION] [--all]`. Source export paths are relative to the game under `context/source-exports/`.
2. Read the outcome and `context/game-info.json` for source identity, fingerprint, detected localizations (`detectedLocalizations` and `chineseVariants`), coverage, and limitations. Query only relevant records in `context/script-analysis.json`. Read nearby lines from the corresponding file under `context/extracted-scripts/` when needed.
3. Check the analysis section of `progress.json` for source coverage and the analysis section of `validation.json` for current verification. Run `python -m scripts.workspace validate GAME analysis` to record validation. Repeat analysis with the same release to recover an interrupted run.

Check `source-exclusions.json` for exact file exclusions on the selected release. Read-only commands recognize legacy `test-patches.json` entries. Analysis migrates legacy entries automatically after verifying the backup.

Analysis cache version 39 extracts literal suffixes appended to dynamic Character names. It also extracts literal persistent defaults used as Character names or editable string values in Replay scope dictionaries, including defaults without a translation marker, and collects marked assignments and exact literal comparisons for the corresponding replay variables. Analysis follows positional call arguments through translated branches with a raw fallback and checks whether a named screen displays the fallback as text. Unresolved calls, computed replay names, and dynamic screen names still need manual review. Rerun analysis for the selected release to refresh saved evidence even when the source fingerprint is unchanged.

The deliverable is analysis evidence and its static validation. Leave patch generation and semantic translation review to their own workflows.

If a required backup fails verification, resolve the backup error before retrying. Match the archived analysis files to their source fingerprint when restoring. See [backup verification and restoration](../../../README.md#backups-and-restoration).
