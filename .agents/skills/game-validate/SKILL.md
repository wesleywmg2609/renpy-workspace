---
name: game-validate
description: Check existing Ren'Py analysis, patch, or offline walkthrough artifacts and report verification findings.
---

# Game Validate

Use when asked to verify existing outputs for a named game. Choose the requested scope.

1. Run `python -m scripts.workspace validate GAME SCOPE` for `analysis`, `translation`, `walkthrough`, or `all`. The CLI checks the stored release and fingerprint, scoped schemas and references, and relevant assets. Review the resulting static status and localized report where written.
2. Investigate ambiguous findings with targeted source evidence. For a requested browser check, open the walkthrough HTML locally and exercise theme, search, route filters, spoilers, and progress import/export as applicable.
3. Report the scope, findings, and verification method. Record coverage gaps and unverified checks. An explicit repair request uses the skill for that artifact, followed by scoped validation.
