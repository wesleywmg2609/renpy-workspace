---
name: game-translation
description: Generate or review a standalone Simplified Chinese Ren'Py patch when a requested game lacks a suitable localization.
---

# Game Translation

## Inputs and prerequisites

Require a requested game and resolved version. Read game-analysis if analysis is missing or stale. Load guidelines/localization.md, templates/translation, templates/documentation/translation-readme.md, and schemas/translation-progress.schema.json.

## Workflow

1. Inspect game-info.json localization evidence. Accept verified skip-existing or skip-native. For ambiguous, Traditional Chinese, archived, or unverified localization, resolve the decision before producing a patch. Check actual source content and coverage.
2. Use semantic review batches to write a private translation-review JSON keyed to the analysis source fingerprint. Preserve placeholders, tags, speakers, and exact source text. Track continuity of terminology and character voices. Use verified current game IDs only. Record unsupported dialogue without guessing IDs. For supplemental localization, leave every registered original string and translation ID intact.
3. Run python -m tools.workspace translation GAME --translation-review PATH, adding version if needed. Inspect generated files and run validate GAME translation. Retain partial status if there are uncovered lines, and reuse compatible previous translations on a later run.
4. Report the output path, static validation scope, and installation steps from the localized README. Installation and in-game testing are manual.
