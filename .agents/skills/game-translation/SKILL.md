---
name: game-translation
description: Review or build a standalone Simplified Chinese Ren'Py patch for one requested release, or verify that its existing localization satisfies the request.
---

# Game Translation

Use for an explicit Simplified Chinese localization request. Resolve one game release and run `python -m scripts.workspace translation GAME [--version VERSION]`. The CLI reuses current analysis or repairs the prerequisite. Read `context/game-info.json` for the current fingerprint and localization decision.

1. Accept verified existing or native localization when the decision is to skip. Check source evidence before resolving ambiguous coverage or choosing how to handle Traditional Chinese. For supplemental patches, preserve every registered string and dialogue ID.
2. Start with the compatible `translation/review.zh-cn.json` and the patch manifest and progress. Use the shared [review template](../../../templates/data/translation/review.example.json) for new review. Follow [localization guidelines](../../../guidelines/localization.md) for meaning, character voice, terminology, and Ren'Py syntax. Reuse the target language's glossary.
3. Review by scene or chapter. Query the dialogue, speaker, and ID records for that batch. Read nearby lines in the saved source snapshot using the file and line references. Preserve scene setup and payoff across batch boundaries. Include alternate branches, replays, interface text, and overlays. Save fingerprint-matched batches with `--translation-review PATH` or in the checkpoint, then inspect the generated progress. See [review checks](references/review.md) for overlays, fonts, and reported omissions.
4. Before advancing the checkpoint, compare the raw dialogue and choices in the reviewed range with the static index. Investigate missing entries using the review checks, then use the command's static validation result. Continue from uncovered entries until all verifiable dialogue and strings are covered. Keep partial status for unresolved text, IDs, or coverage. Report the manifest's patch path, separate dialogue and interface coverage, and any semantic or font gaps. Refer users to the generated README for manual installation and testing.

If replacing a patch or review fails at backup verification, resolve the backup error before retrying. Keep the patch and review private. See [backup verification and restoration](../../../README.md#backups-and-restoration).
