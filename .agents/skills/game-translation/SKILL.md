---
name: game-translation
description: Review or build a standalone Simplified Chinese Ren'Py patch for one requested release, or verify that its existing localization satisfies the request.
---

# Game Translation

Use for an explicit Simplified Chinese localization request. Resolve one game release and run `python -m scripts.workspace translation GAME [--version VERSION]`. The CLI reuses current analysis or repairs the prerequisite. Read `context/game-info.json` for the current fingerprint and localization decision.

When building a translation, generate a full standalone patch that includes all reviewed translations and required companion files. If the user confirms that they pasted patch files into the release for testing, record their exact paths relative to the `game/` directory in the game's `test-patches.json`, keyed by the selected release path. The workspace excludes those test scripts and their compiled copies from the source evidence. Keep the release read-only.

1. Accept verified existing or native localization when the decision is to skip. Check source evidence before resolving ambiguous coverage or choosing how to handle Traditional Chinese.
2. Start with the compatible `translation/review.zh-cn.json` and the patch manifest and progress. Use the shared [review template](../../../templates/data/translation/review.example.json) for new review. Follow [localization guidelines](../../../guidelines/localization.md) for meaning, character voice, terminology, and Ren'Py syntax. Reuse the target language's glossary. When changing models or providers, use the saved review, glossary, character voices, and checkpoint as the handoff. Follow the [cross-model consistency checks](../../../guidelines/localization.md#cross-model-translation-consistency) before expanding the first new batch.
3. Review by scene or chapter. Query the dialogue, speaker, and ID records for that batch. Read nearby lines in the saved source snapshot using the file and line references. Preserve scene setup and payoff across batch boundaries. Include alternate branches, replays, interface text, and overlays. Before advancing the checkpoint, compare raw dialogue and choices in the reviewed range with the static index. Investigate missing entries using the [review checks](references/review.md) for overlays, fonts, and reported omissions.
4. Build or refresh the patch after every saved, fingerprint-matched review batch. Run `python -m scripts.workspace translation GAME --version VERSION` from the repository root. Add `--translation-review PATH` when submitting a separate batch file. Before reporting the batch complete, confirm that the `path` in `translation/patch-manifest.zh-cn.json` points to the generated patch under the game's `translation/game/tl/` directory, that it includes the new dialogue IDs and strings, and that static validation reports zero errors. Inspect `translation/progress.zh-cn.json` for updated coverage. If the build fails, resolve recoverable errors and rerun it, or report the specific blocker.
5. Continue from uncovered entries until all verifiable dialogue and strings are covered. Keep partial status for unresolved text, IDs, or coverage. Report the manifest's patch path, separate dialogue and interface coverage, and any semantic or font gaps. Refer users to the generated README for manual installation and testing.

If replacing a patch or review fails at backup verification, resolve the backup error before retrying. Keep the patch and review private. See [backup verification and restoration](../../../README.md#backups-and-restoration).
