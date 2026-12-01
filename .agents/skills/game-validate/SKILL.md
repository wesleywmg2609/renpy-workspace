---
name: game-validate
description: Validate the existing analysis, localization patch, or offline walkthrough for a requested game.
---

# Game Validate

## Inputs and prerequisites

Require a requested game and existing outputs. Accept analysis, translation, walkthrough, or all. Read templates/documentation/validation-report.md, applicable schemas, and guidelines/localization.md for translation review.

## Workflow

1. Run python -m scripts.workspace validate GAME SCOPE. It checks current source fingerprints, schema and asset consistency, and managed patch references.
2. Review ambiguous findings against script evidence, localization, and route branches. If applicable, open the walkthrough HTML directly, test theme, search, route filters, spoilers, and progress import/export. Distinguish these checks from any actual in-game test.
3. Report PASS, FAIL, WARNING, SKIPPED, or UNVERIFIED with coverage and evidence. Write only scoped reports by default. Rerun validation after authorized repairs. Do not start unrelated processing.
