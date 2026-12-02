---
name: game-walkthrough
description: Build or refresh one language variant of an offline Ren'Py walkthrough from verified choices and route evidence.
---

# Game Walkthrough

Use for a requested game release and offline walkthrough. The CLI resolves the output language from `config.json`. Run `python -m scripts.workspace walkthrough GAME [--version VERSION]` to reuse or prepare static evidence and load compatible notes. Choice wording can come from the original source, existing localization, a compatible patch, or reviewed notes.

1. Query relevant choices, stable IDs, branches, flags, and source references from analysis. Read the referenced lines in the saved source snapshot around decision points and downstream checks. Keep unsupported routes or outcomes unverified.
2. Resume from `walkthrough/review.<lang>.json` and canonical `choices.<lang>.json`. Use the [review template](../../../templates/data/walkthrough/review.example.json) when adding fingerprint-bound wording, caption evidence, chapter groupings, or route annotations. Pass `--walkthrough-review PATH` to import a batch. Check spoilers and preserve the exact choice wording where available.
3. Build the selected variant and check its static validation result. Open `index.<lang>.html` locally when browser verification is possible. Report any partial choices, unresolved route conditions, or missing browser checks. Use `regenerate GAME` for HTML-only refreshes from existing canonical data.

Read [route review guidance](references/routes.md) when adding character filters or evaluating complex route effects. Consult [shared design guidance](../../../templates/DESIGN.md) for changes to shared presentation.

Use the recorded language and release to find a matching snapshot when recovering replaced choices, HTML, or review data. See [backup verification and restoration](../../../README.md#backups-and-restoration).
