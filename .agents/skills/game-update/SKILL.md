---
name: game-update
description: Compare a requested local Ren'Py release with the recorded baseline and update the requested artifacts.
---

# Game Update

Use for a requested game and a selected new local release. Run `python -m scripts.workspace compare GAME --version VERSION` before changing the active baseline. Use `versions GAME` to resolve ambiguous selectors and inspect the comparison for added, changed, and removed sources.

1. For a scoped refresh, run the matching independent command with `--version VERSION`. For an explicitly requested full update, run `python -m scripts.workspace update GAME --version VERSION`. Use the source, target, and mode configured in `config.json` unless the task needs `--source-language`, `--target-language`, or `--mode` overrides. A full update reuses language-independent analysis, runs the pipeline, and writes a localized changelog.
2. Review affected text, choices, and routes only for stages in scope. Rebind review data to the new fingerprint after checking text and references. Use the relevant skill when semantic review is needed. Reuse verified compatible translations and caches.
3. Resume with the same release after an interruption. Check `progress.json` and `validation.json` for release identity and stale stages. If translation is blocked on review, continue with `handoff`, `translate`, and `validate` for the target. Verify the comparison and changelog for a full update.

The CLI records the prior artifact's release when it can identify it. Use those manifests when recovering outputs from a release change. See [backup verification and restoration](../../../README.md#backups-and-restoration).

Source exclusions apply to the exact release path recorded in `source-exclusions.json`. Record confirmed exclusions separately for a new release.
