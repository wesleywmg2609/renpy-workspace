# Translation review checks

## Source and checkpoints

- Review the raw scene around each batch, including transitions, alternate branches, and replays. Match source text and dialogue IDs to verified current evidence. For unsupported dialogue, record the source location and missing evidence and continue with other entries.
- Check for quoted dialogue visible in the source or in a user-provided screenshot that is absent from the static index. If a supported Ren'Py syntax variant caused a reproducible parser miss, fix the parser, add or extend a regression test, and invalidate the stale analysis cache. For example, a numeric transition call can contain whitespace before its opening parenthesis in `with Dissolve (.75)`. Rebuild analysis for the selected release and check previously reviewed scenes for the same pattern. Add the recovered lines once their IDs are verified and clear resolved entries from the private review.
- Follow `show screen`, `call screen`, nested `use`, and inline display text before advancing `lastReviewedSource`. Patch generation checks marked literal display strings in directly named and nested screens reached through the checkpoint. Review dynamically chosen screens, dynamic text, and lettering in artwork manually. Record unresolved coverage and font issues in the private review.
- When a verified missed line, choice, interface string, or overlay is found, inspect nearby entries for the same cause. Update the review, rebuild the patch, and validate it in the current run.

## Fonts

- Before delivering the first patch for the selected release, check the effective fonts for language selection, menus, choices, speaker names, dialogue, and overlays. Include custom styles and inline overrides. Check availability in the selected build and glyph coverage for all affected characters and punctuation, including the language label shown in the default language.
- If glyphs are missing, prefer a verified compatible font already included with the game. Scope any overrides to the patch target. Keep required companion files with the patch and list them in localized installation and removal instructions.
- Record the fonts and glyphs checked. Note unverified coverage, layout, timing, or language switching separately from static checks. In-game checks require a manually installed copy.
