---
name: game-process
description: Run or resume an explicitly requested end-to-end Ren'Py pipeline for one local release.
---

# Game Process

Use for a requested full pipeline and one resolved release. Run `python -m scripts.workspace process GAME [--version VERSION]`. It maintains a localized processing checkpoint and report, reusing compatible analysis, reviews, and generated outputs.

1. Inspect the report and checkpoint for the first incomplete stage. The pipeline handles analysis, the localization decision, patch generation when required, walkthrough generation, and static validation.
2. Load game-translation only when the requested full pipeline needs translation review or coverage work. A verified localization skip satisfies the translation gate. Load game-walkthrough when wording or route evidence needs semantic review. Supply those skills' review inputs with `--translation-review` or `--walkthrough-review` as applicable.
3. Resume with the same release and language. Verify the report and checkpoint show actual stage outcomes, output paths, and validation status. Report skipped or blocked stages and outstanding verification.

When a backup error stops a replacement, inspect the reported path and resolve the error before resuming. See [backup verification and restoration](../../../README.md#backups-and-restoration).
