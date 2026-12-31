# Chinese Localization Guidelines

### Language

- Supported translation targets: Simplified Chinese (`zh-CN`, default) and Traditional Chinese (`zh-TW`).
- Use `schinese` under `game/tl/schinese/` for standalone Simplified Chinese patches and `tchinese` under `game/tl/tchinese/` for standalone Traditional Chinese patches (or preserve an existing compatible localization's language ID when exporting/supplementing). Display `简体中文` for `schinese` and `繁體中文` for `tchinese`. Check how the game's language menu renders labels and Chinese glyphs.
- Use natural modern Chinese.
- Avoid mechanical or overly literal translation.
- Preserve the author's intended meaning.
- Do not add information absent from the original.
- Preserve the distinction between dialogue, narration, and internal monologue.
- Preserve emotional intensity and register where supported by context.
- Reuse suitable existing in-game localization.
- Do not unnecessarily replace existing complete Chinese translations.

### Punctuation

Use appropriate Chinese punctuation:

- `，`
- `。`
- `？`
- `！`
- `：`
- `；`
- `……`
- `——`
- `（）`
- `“”`

Preserve punctuation required by executable syntax, formatting tags, and ASCII text emoticons or kaomoji (such as `:)`, `:(`, `;)`, `(^^)`).

For all games, wrap each action cue in a single asterisk on each side, as in `*笑*`. Wrap internal thoughts in full-width parentheses for Simplified and Traditional Chinese, as in `（我该走了。）`. The patch builder normalizes half-width thought cues. When the character definition adds its own parentheses, leave the thought text unwrapped and localize the character's prefix and suffix.

### Character Voices

Maintain individual character speaking styles.

| Character style | Localization approach |
|---|---|
| Reserved | Concise, understated wording |
| Sarcastic | Preserve irony and implied meaning |
| Energetic | Natural expressive wording |
| Formal | Appropriate polite vocabulary |
| Casual | Conversational Chinese |
| Nervous | Preserve meaningful hesitation |

Do not exaggerate character traits.

- Before translating a scene, identify the speaker, listener, relationship, and current route or replay. Check the surrounding lines and consult verified character bios or prior scenes when they are relevant.
- Record recurring voice choices in the private translation review under `characterVoices`. Use the script speaker ID, cite source locations, and distinguish stated character facts from voice judgments based on a particular scene.
- Follow the scene when a character changes register, puts on a voice, speaks to someone new, or shifts into internal monologue. Keep setup and payoff together when reviewing jokes, running phrases, and callbacks.
- Check that the translation preserves what the original actually says. Flag ambiguous implications rather than adding specifics to make a line sound smoother.

### Cross-model Translation Consistency

Use the workspace defaults in `config.json` when the user leaves the source language, translation target, mode, or handoff example count unspecified. Use explicit CLI flags for one-time overrides. Documentation language is configured independently under `language`.

Use `progress.json` for coverage and `validation.json` for scoped static results. For a review-required block, load a handoff, save the reviewed batch, then run `translate` and `validate`. The workflow regenerates the human-readable reports from the JSON records. Use `translate --no-zip` or `update --no-zip` when you maintain the archive yourself. The `process` command uses the saved setting. Subsequent builds retain that setting for the target, and validation checks the loose patch files.

For translated lettering in a source image, store reviewed labels and their bounds in `imageText` in the target review. Use a fixed anchor and common margins, typography, and effects for each image-text group. Preserve deliberate scene-specific styles in their own groups. Render standalone transparent captions in Python and verify the finished pixel bounds, alpha, and font coverage. Store reviewed replacement PNGs under `translation/images/<Ren'Py language ID>/`, using the same subfolders as the patch. Put replacements for named images in its `overlays/` subfolder. Use `fileLookup` when Ren'Py loads the original PNG directly by path, and mirror its original folders and filename within the editable language folder. Clear the review's `imageText` list and regenerate to remove artwork translations. Image text review is tracked separately from dialogue and string coverage.

Record confirmed test patch scripts in `source-exclusions.json` under the exact release path, with paths relative to its `game/` directory and reason `installed-translation-patch`. Keep the original release read-only.

After a parser fix, refresh analysis for the same release before validating an existing patch. Compare affected dialogue text and IDs against the refreshed evidence even if the source fingerprint is unchanged.

- At the start of a translation session and before each new batch: (1) confirm the exact requested release and target language (`zh-CN` or `zh-TW`) and check that saved analysis matches that release and is current — reuse it if so across target languages (opening a new chat alone is not a reason to reanalyze); (2) if analysis is missing, stale, or for a different release, run `python -m scripts.workspace analysis GAME --version VERSION` first; (3) then run the read-only `python -m scripts.workspace handoff GAME --target-language LANG` (adding `--file PATH --start LINE --end LINE` when the next batch is known). Do not treat an older release's checkpoint, `translation/review.<lang>.json`, or patch manifest as current unless its `sourceFingerprint` matches the refreshed analysis. Use the matched review's `lastReviewedSource` and check for uncovered routes and replays associated with the next scene. This handoff works across models and providers.
- Record structured `characterVoices` entries (`displayName`, `scope`, `facts`, `voiceObservations`, `addressForms`, `exampleLines`) so any model continuing the game inherits the exact same character register and forms of address.
- After building a batch, inspect any non-blocking glossary or Chinese punctuation lint warnings reported by `validate` and resolve unintended drift before moving to the next scene.
- Use the reviewed translations as the primary reference for tone, terminology, and forms of address. Before a new scene, read its preceding dialogue and representative reviewed lines for the same speakers and relationships. Use `characterVoices` to track recurring choices and their source evidence, including changes in how characters address one another.
- Write natural Chinese that preserves meaning, emotional intensity, humor, and intentional shifts in register. Reuse established wording for matching dialogue in story and replay when context agrees. Keep deliberate spelling, voice, and relationship differences where the source supports them.
- When switching models, review the first complete new scene against the source and the reviewed examples before expanding the batch. Check names, recurring terms, character voice, and forms of address. Then run the workspace's translation validation for IDs, placeholders, choices, and replay coverage.
- Before merging, compare the batch with existing reviewed dialogue IDs and string keys. Leave completed wording in place when switching models. For a verified correction, record the specific source evidence and reason, and revise only the affected entries.

### Translation Examples

Original:

> Wow. A genius. How fortunate for me.

Literal:

> 哇，一个天才。我真幸运。

Preferred when context confirms sarcasm:

> 哇，真是个天才呢。我可真走运。

Original:

> You're unbelievable.

Possible translations depending on context:

- Anger: 你真是不可理喻。
- Admiration: 你也太厉害了吧。
- Sarcasm: 你可真行啊。
- Affectionate teasing: 真是拿你没办法。

Do not treat example translations as universally applicable.

Context determines appropriate wording.

### Names and Terminology

- Reference the glossary for the target language, such as the game's `context/glossary.zh-cn.json`.
- Preserve established name translations.
- Avoid translating the same name differently across chapters.
- Preserve original names when localization would be inappropriate.
- Keep game titles in their original language by default (in window titles, menus, disclaimers, and references) unless an explicit localized title is requested.
- Record important terminology decisions.
- Maintain consistent forms of address.
- Review the names and labels displayed above dialogue for every translated scene, including narrators, announcements, system messages, and alternate speaker labels. Use the same localized names in dialogue and related interface text.
- Check every player-name input for a preset or fallback, including first names, surnames, full names, and nicknames. Localize the default consistently in the prompt and in the value the game uses for blank input. Verify the actual fallback separately when the source assigns it directly. Preserve player-entered names and the script's internal speaker identifiers.
- Review literal replay names and presets in the normal string table. Check the gallery and replay settings with the exact default, a recognized preset, and a custom name. Keep saved replay values intact when displaying localized presets.
- Use blank replay text inputs to indicate the current language default. Show the effective default in the inactive label and resolve it at replay launch. Check language switching and preserve explicit custom input.
- Review literal suffixes used in dynamic speaker names in the normal string table. Verify the rendered nameplate and preserve the internal name used by speaker conditions.
- Review complete notification messages passed to screens, including calls that omit a translation marker. Preserve placeholders, text tags, and line breaks when translating a tagged message.
- Show a generated language switcher on Preferences while the page is accessible. Hide it when a modal screen such as the scene gallery covers Preferences.
- Document intentional changes in forms of address caused by character development.
- Reuse existing selected localization terminology when supplementing an existing translation.
- Preserve the meaning and intent of in-game choices.

### Menus and Interface

- Complete all menu and interface screens first (main menu, navigation, preferences, save/load, history, help, about, changelog, gallery, stats, HUD, and character display names) in the initial batch before translating story dialogue, so the full UI can be verified upfront.
- Review all editable player-facing text on each screen in scope, including headings, buttons, descriptions, prompts, notices, and credits. Check the active screen declaration to distinguish rendered text from lettering embedded in artwork.
- Localize credits headings and prose. Preserve credited names, usernames, links, and dynamic version or license values.

### On-Screen Overlays

- Review translatable overlay text when reviewing its scene, including title cards, time skips, chapter and location labels, and on-screen notices. Follow the screen or text displayable to verify the exact source string.
- Check the effective font and any style or inline font override for the translated overlay. Record layout and timing as pending until verified in-game.
- Record overlays baked into images as separate localization gaps when the current patch has no editable text source.
- For label-driven overlays, trace each argument to the display statement and compare marked and unmarked call sites. For assembled display text, follow literal keys through fallback branches to confirm which labels reach a screen. Review recovered labels as normal strings and verify the generated display lookup. Preserve the source data and test matching and nonmatching text.

### Technical Preservation

Never alter valid interpolation variables or formatting tags, including:

```text
[player_name]
[variable]
{i}
{/i}
{b}
{/b}
{w}
{p}
{color=...}
```

Preserve:

- Escape sequences.
- Formatting placeholders.
- Executable statements.
- Internal identifiers.
- Required string delimiters.
- Ren'Py-specific escaping conventions.

Preserve other valid Ren'Py syntax as well.

### Review

Review translations against:

- Original meaning.
- Scene context.
- Character personality.
- Relationship context.
- Glossary consistency.
- Chinese readability.
- Technical validity.

Game-specific context may refine shared guidelines when justified by source material.

Document important deviations. Set `caseSensitive` on an English glossary term when capitalization distinguishes a proper name from an unrelated word.
