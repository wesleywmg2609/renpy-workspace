---
name: game-update
description: Update a requested game from an earlier local version while preserving compatible evidence, translations, and progress.
---

# Game Update

## Inputs and prerequisites

Require a requested game, a selected new version, and previous outputs when available. Use game-analysis to identify the current baseline and evidence. Use templates/documentation/changelog.md and the game-process reference files.

## Workflow

1. Run versions GAME. Compare the requested version against the recorded source inventory rather than ordering folder names.
2. Run python -m scripts.workspace compare GAME --version VERSION before updating. Inspect added, removed, and changed sources. Start update to save the new evidence and comparison, then review affected translation wording, choice texts, and route annotations. Reissue reviewed data against the new fingerprint after checking its references.
3. Recheck the localization decision. Follow game-translation for missing or obsolete strings, and game-walkthrough for affected variants. A newly complete localization can satisfy the translation stage without writing a new patch.
4. Run python -m scripts.workspace update GAME --version VERSION with reviewed inputs. Validate outputs and review the changelog. Keep the previous versions, backups, other language variants, and compatible browser progress. Resume a blocked or interrupted run with the same selected version.
