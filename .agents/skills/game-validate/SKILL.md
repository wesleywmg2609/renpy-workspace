---
name: game-validate
description: Check existing Ren'Py analysis and patch artifacts and report verification findings.
---

# Game Validate

Use when asked to verify existing outputs for a named game. Choose the requested scope.

1. Run `python -m scripts.workspace validate GAME SCOPE [--target-language {zh-CN,zh-TW}]` for `analysis`, `translation`, or `all`. Analysis validation is independent of target language; translation validation checks the selected target language's manifest, progress, patch script, companion files, and ZIP package (`translation/<target>.zip`). Review the resulting static status and localized report where written.
2. Investigate ambiguous findings with targeted source evidence.
3. Report the scope, findings, and verification method. Record coverage gaps and unverified checks. An explicit repair request uses the skill for that artifact, followed by scoped validation.
