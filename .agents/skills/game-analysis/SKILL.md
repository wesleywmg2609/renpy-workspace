---
name: game-analysis
description: Analyze accessible Ren'Py scripts, existing localization, characters, choices, and game mechanics for a requested local game.
---

# Game Analysis

## Inputs and prerequisites

Require the exact directory name under games and original files placed by the user. Accept a local version or path under original and a confirmed source language. Check versions with the CLI when needed. Use a selected version explicitly when metadata is missing or ambiguous. When the user supplies a trusted readable source export, pass its game-relative path under context/source-exports via --source-export.

## Workflow

1. Run python -m tools.workspace analysis GAME [--version VERSION] [--source-language LANG]. This discovers and fingerprints scripts, extracts accessible sources, detects existing Chinese localization, and builds context/script-analysis.json.
2. Read the language setting, templates/documentation, templates/data/game-info.json, schemas/game-info.schema.json, and guidelines/localization.md. Work through stable script files and labels in batches. Use the evidence JSON to find dialogue, characters, relationships, variables, choices, branch conditions, and transitions. Follow static jump and call targets across files. Review concrete script locations before inferring routes, chapter boundaries, character voice, or story developments.
3. Save a language- and fingerprint-bound review as described in README.md. Evidence is optional for reviewed fields and relationship rows. Set each relationship row's `confidence` to the level followed by its basis in parentheses, such as `High (Explicit in script)`, `高（脚本明确）`, or `高（腳本明確）`. Match the level to the evidence and describe any uncertainty in the writeup. Keep analysis notes and reviewed terminology consistent with context/glossary.json.
4. Reinvoke analysis with --analysis-review and validate analysis. Keep source evidence in context, save reviewed batches as private JSON, and resume from analysis-progress.json. Report inaccessible scripts separately from semantic uncertainties.
