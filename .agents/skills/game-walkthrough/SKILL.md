---
name: game-walkthrough
description: Generate or regenerate an offline walkthrough for a requested game in the configured output language.
---

# Game Walkthrough

## Inputs and prerequisites

Require a requested game and resolved version. Read game-analysis when its evidence is missing or stale. Use templates/walkthrough, templates/DESIGN.md, the choices and walkthrough-notes data templates, and their schemas along with schemas/walkthrough-progress.schema.json.

## Character route filters

- Use a stable route ID for each character with verified affection gains or relationship branch choices.
- Link an option to each character whose affection it increases or whose shared relationship branch it opens, preserves, or closes. Cite the point change, branch condition, or flag assignment and any downstream check needed to establish the outcome.
- Record quiz, interview, and minigame scores as choice consequences. When testing a route filter, check the visible choice cards against the linked options.

## Workflow

1. Resolve config.json and reuse existing choice text in the configured language when the game or a compatible patch already provides it. A walkthrough request can proceed without producing a full game patch.
2. Use context/script-analysis.json to review choices, route conditions, required options, flags, achievements, and known or unresolved outcomes. Follow branches with source references. Preserve stable choice and option IDs, and leave unsupported route recommendations unverified.
3. Save the current source fingerprint, output language, reviewed choice texts, and optional chapter and route annotations in the game's `walkthrough/notes.<lang>.json`. Use the lowercase output language suffix, such as `zh-cn`. To supply updates from a separate file, use `--walkthrough-review PATH`. Review spoilers and source-language wording.
4. Run python -m scripts.workspace walkthrough GAME and python -m scripts.workspace validate GAME walkthrough. Check index.<lang>.html through file access and preserve other variants and shared assets. Use regenerate GAME for templates changed after canonical data was generated. Continue partial work from canonical JSON and the saved notes.
