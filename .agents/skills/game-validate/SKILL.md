---
name: game-validate
description: Check existing Ren'Py analysis and patch artifacts and report verification findings.
---

# Game Validate

Use when asked to verify existing outputs for a named game. Choose the requested scope.

1. Run `python -m scripts.workspace validate GAME SCOPE` for `analysis`, `translation`, or `all`. Analysis validation is independent of the target. Translation validation uses `translation.targetLanguage` in `config.json` or `zh-CN` when unset. Pass `--target-language` for a one-time override. Review the static status and localized report for the selected artifacts.
2. Investigate ambiguous findings with targeted source evidence.
3. Check `validation.json` for the current scoped result and `validation.md` for its generated report. A stale or pending validation cannot complete processing. Report coverage gaps and unverified checks separately from static errors. Use `reports` to regenerate Markdown from the saved records.
