---
name: game-analysis
description: Analyze a requested local Ren'Py game and complete its Simplified Chinese localization when needed.
---

# Game Analysis

## Inputs and prerequisites

Require the exact directory name under games and original files placed by the user. Accept a local version or path under original and a confirmed source language. Check versions with the CLI when needed. Use a selected version explicitly when metadata is missing or ambiguous. When the user supplies a trusted readable source export, pass its game-relative path under context/source-exports via --source-export.

## Workflow

1. Run python -m scripts.workspace analysis GAME [--version VERSION] [--source-language LANG]. This discovers and fingerprints scripts, extracts accessible sources, detects existing Chinese localization, and builds context/script-analysis.json.
2. Inspect context/game-info.json and context/script-analysis.json. Verify the source version and language, the localization decision, and any inaccessible scripts. Keep the analysis checkpoint and compatible source cache.
3. Review dialogue context, speakers, and glossary terms as needed for translation. Store terms in `context/glossary.<lang>.json` for the language of the terms. For walkthroughs, follow menu branches, label jumps, calls, and state changes to verify choice wording and outcomes. Record findings in the fingerprint-bound translation checkpoint or walkthrough notes. Flag dynamic logic and unresolved evidence in the affected deliverable.
4. Run python -m scripts.workspace validate GAME analysis when checking the evidence independently. Report source coverage and static validation separately from translation or route review.
5. For a direct game-analysis request, continue with game-translation unless the user requests analysis only or verified complete Simplified Chinese is already available. Review all dialogue and translatable strings across the selected version, including alternate branches and replays. Save and validate review batches as you go. Resume from compatible evidence and report any unresolved source text or translation IDs explicitly. When this skill is called by another workflow to collect evidence, that workflow controls the remaining stages.
