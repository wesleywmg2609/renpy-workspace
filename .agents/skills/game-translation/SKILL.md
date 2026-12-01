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
3. Run python -m scripts.workspace translation GAME --translation-review PATH, adding version if needed. Inspect generated files and run validate GAME translation. Retain partial status if there are uncovered lines, and reuse compatible previous translations on a later run.
4. For full localization, check all scripts in script-analysis.json against the saved review, compatible patch manifest, and verified existing localization. Work through the next uncovered dialogue and string batches, including alternate branches and replays. Save the review and regenerate the patch at batch boundaries so the next run can resume. Continue through all verifiable entries. Report dialogue coverage separately from menu and interface coverage, and keep any unresolved entries visible.
5. Report the output path, static validation scope, and installation steps from the localized README. Installation and in-game testing are manual.

## Font verification

- Before delivering the first translation patch for the selected game version, inspect the effective fonts for the language selector, menus, choices, speaker names, and dialogue. Check custom style and inline font overrides used by translated text. Verify that each font can be loaded from the selected build and that its glyph map covers the translated characters it renders, including punctuation. Check the language option label in the default language too.
- If glyphs are missing, prefer a compatible font already included with the game and verify its actual coverage. Scope replacements to the target language and preserve the original fonts when switching away. Keep any required companion files with the standalone patch and list them in the localized installation and removal instructions.
- Record which fonts and glyphs were checked, and flag any unverified coverage or layout. Keep static font checks separate from manual in-game checks after a restart and language switch.
