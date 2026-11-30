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

- Reference the game-specific glossary.
- Preserve established name translations.
- Avoid translating the same name differently across chapters.
- Preserve original names when localization would be inappropriate.
- Record important terminology decisions.
- Maintain consistent forms of address.
- Document intentional changes in forms of address caused by character development.
- Reuse existing selected localization terminology when supplementing an existing translation.
- Preserve exact in-game choice wording in walkthroughs where available.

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
