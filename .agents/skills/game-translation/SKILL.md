---
name: game-translation
description: Export, convert, or build a standalone Simplified Chinese (zh-CN) or Traditional Chinese (zh-TW) Ren'Py patch for one requested release.
---

# Game Translation

Use for an explicit Chinese localization request. Resolve one release and run `python -m scripts.workspace translate GAME [--version VERSION]`. The CLI uses `analysis.sourceLanguage`, `translation.targetLanguage`, and `translation.mode` in `config.json`, with built-in fallbacks of `en`, `zh-CN`, and `auto`. Pass flags only when the task needs an override. The CLI reuses current language-independent analysis or repairs the prerequisite. Read `context/game-info.json` for the source fingerprint and detected localizations.

Translation modes:
- `auto` (built-in fallback): selects `export` if compatible target localization exists, else `convert` if compatible opposite Chinese localization exists, else `generate`.
- `export` (strict): packages existing target localization verbatim into a standalone patch and ZIP (`translation/<target>.zip`) without AI or review JSON.
- `convert` (strict): converts the opposite Chinese variant with OpenCC (`tw2sp` for `zh-CN`, `s2twp` for `zh-TW`), preserving Ren'Py syntax, IDs, source strings, and placeholders, without AI or review JSON.
- `generate` (strict): reuses compatible existing target translations and saved `translation/review.<target>.json`, requiring reviewed translation data only for missing or modified content.

When building a translation, Python deterministically generates the standalone patch, companions, README, and `translation/<target>.zip`. When the user confirms that patch files were copied into a release for testing, record each installed script in the game's `source-exclusions.json` with reason `installed-translation-patch`. Use the exact release path relative to `original/` and script paths relative to its `game/` directory. The workspace excludes those scripts and their compiled counterparts. Leave exclusions unset until you have evidence of installation, and keep the original release read-only.

1. Prefer `auto`, `export`, or `convert` when compatible localization already exists. Do not invoke AI or fabricate review JSON for `export` or `convert`, and never retranslate an entire game unnecessarily.
2. When `generate` mode is needed for missing or modified content, follow this order at the start of a chat and before each batch (keep `handoff` read-only):
   - Confirm the exact game release and target language (`zh-CN` or `zh-TW`). Check that saved analysis (`context/game-info.json` and `context/script-analysis.json`) matches that release and is current. Reuse it across target languages — opening a new chat alone is not a reason to reanalyze.
   - If analysis is missing, stale, or for a different release, run `python -m scripts.workspace analysis GAME --version VERSION` first.
   - Run `python -m scripts.workspace handoff GAME`, adding `--target-language LANG` for an override and `--file PATH --start LINE --end LINE` when the next batch is known. The handoff includes the `lastReviewedSource` checkpoint, coverage, matched glossary terms, `characterVoices`, recent examples per speaker, and uncovered dialogue and choices. `handoff.examples` defaults to five and `--examples` overrides it. An older release's checkpoint, review, or patch manifest requires a matching `sourceFingerprint`.
   Start with the compatible `translation/review.<lang>.json`, patch manifest, and target section in `progress.json`. A review-required block calls for a handoff and review batch. Use the shared [review template](../../../templates/data/translation/review.example.json) and [localization guidelines](../../../guidelines/localization.md).
3. For a new `generate` translation, start with a dedicated **UI-first batch** before translating story dialogue: cover all menu and interface scripts (`screens.rpy`, `options.rpy`, `gui.rpy`, changelog, gallery, stats, HUD, help, about, preferences, and character display names) so the entire player-facing UI is translated and verifiable first. After UI is covered, review story dialogue by scene or chapter using the handoff output. Preserve scene setup and payoff across batch boundaries. Include alternate branches, replays, interface text, and overlays. Investigate missing entries and any glossary or punctuation lint warnings using the [review checks](references/review.md).
4. Build or refresh the patch after every saved, fingerprint-matched review batch. Run `python -m scripts.workspace translate GAME --version VERSION` from the repository root. Add `--target-language LANG` when overriding the target, `--mode generate` to select generation, and `--translation-review PATH` for a separate batch. Run `validate GAME translation` for the same target to record static validation in `validation.json`. This continuation advances overall status without rerunning the pipeline.
   Generate mode derives display hooks from supported source patterns for fallback labels, reverse lookups, ratio units, dynamic speaker name suffixes, and literal replay defaults and presets. Keep translations in normal review strings. Verify lookup keys, counters, speaker labels, replay names, and unrelated display text. Check that untouched replay text inputs follow the selected language at replay launch.
5. Continue from uncovered entries until all verifiable dialogue and strings are covered. Report in-progress coverage, selected mode, provenance, patch and ZIP paths, and any unresolved IDs or semantic and font gaps.

If replacing a patch, ZIP, or review fails at backup verification, resolve the backup error before retrying. Keep the patch and review private. See [backup verification and restoration](../../../README.md#backups-and-restoration).
