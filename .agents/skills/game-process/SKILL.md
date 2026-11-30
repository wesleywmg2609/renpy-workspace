---
name: game-process
description: Process one requested visual novel end to end, or resume an interrupted processing run.
---

# Game Process

## Inputs and prerequisites

Require an explicit game and a resolved local version. Accept a known source language and reviewed analysis, translation, and walkthrough inputs. Use templates/data/processing-progress.json, schemas/processing-progress.schema.json, and templates/documentation/processing-report.md.

## Workflow

1. Run analysis using game-analysis and inspect game-info.json and script-analysis.json. Prepare the required evidence-backed review batches.
2. Check the localization decision. Invoke the game-translation workflow only when needed. A verified intentional skip satisfies the translation gate. Resolve a blocked decision before continuing.
3. Prepare the game-walkthrough review input in the configured language. Run python -m tools.workspace process GAME with the same version and any review arguments. It coordinates analysis, localization decision, patch, walkthrough, validation, and reporting. Use game-validate to check a reported failure.
4. Read context/processing-progress.<lang>.json and the matching report before resuming. Keep verified and compatible outputs. Report partial or blocked stages and state whether verification was static, semantic, browser-based, or in-game.
