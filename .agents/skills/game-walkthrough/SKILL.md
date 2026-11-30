---
name: game-walkthrough
description: Generate or regenerate an offline walkthrough for a requested game in the configured output language.
---

# Game Walkthrough

## Inputs and prerequisites

Require a requested game and resolved version. Read game-analysis when its evidence is missing or stale. Use templates/walkthrough, templates/DESIGN.md, templates/data/choices.json, schemas/choices.schema.json, and schemas/walkthrough-progress.schema.json.

## Workflow

1. Resolve config.json and reuse existing choice text in the configured language when the game or a compatible patch already provides it. A walkthrough request can proceed without producing a full game patch.
2. Use context/script-analysis.json to review choices, route conditions, required options, flags, achievements, and known or unresolved outcomes. Follow branches with source references. Preserve stable choice and option IDs, and leave unsupported route recommendations unverified.
3. Supply --walkthrough-review with the current source fingerprint, output language, reviewed choice texts, and optional chapter and route annotations as described in README.md. Review spoilers and source-language wording.
4. Run python -m tools.workspace walkthrough GAME and python -m tools.workspace validate GAME walkthrough. Check index.<lang>.html through file access and preserve other variants and shared assets. Use regenerate GAME for templates changed after canonical data was generated. Continue partial work from canonical JSON and review files.
