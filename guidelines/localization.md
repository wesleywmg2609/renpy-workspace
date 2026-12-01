# Simplified Chinese Localization

### Language

- Default target language: Simplified Chinese.
- Use `schinese` under `game/tl/schinese/` for standalone Simplified Chinese patches. Display `简体中文` for `schinese` and `繁體中文` for `tchinese`. Check how the game's language menu renders labels and Chinese glyphs.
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

Preserve punctuation required by executable syntax and formatting tags.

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
- Record important terminology decisions.
- Maintain consistent forms of address.
- Review the names and labels displayed above dialogue for every translated scene, including narrators, announcements, system messages, and alternate speaker labels. Use the same localized names in dialogue and related interface text.
- Check every player-name input for a preset or fallback, including first names, surnames, full names, and nicknames. Localize the default consistently in the prompt and in the value the game uses for blank input. Verify the actual fallback separately when the source assigns it directly. Preserve player-entered names and the script's internal speaker identifiers.
- Document intentional changes in forms of address caused by character development.
- Reuse existing selected localization terminology when supplementing an existing translation.
- Preserve exact in-game choice wording in walkthroughs where available.

### Menus and Interface

- Review all editable player-facing text on each screen in scope, including headings, buttons, descriptions, prompts, notices, and credits. Check the active screen declaration to distinguish rendered text from lettering embedded in artwork.
- Localize credits headings and prose. Preserve credited names, usernames, links, and dynamic version or license values.

### On-Screen Overlays

- Review translatable overlay text when reviewing its scene, including title cards, time skips, chapter and location labels, and on-screen notices. Follow the screen or text displayable to verify the exact source string.
- Check the effective font and any style or inline font override for the translated overlay. Record layout and timing as pending until verified in-game.
- Record overlays baked into images as separate localization gaps when the current patch has no editable text source.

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

Document important deviations.
