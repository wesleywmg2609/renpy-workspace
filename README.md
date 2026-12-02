# Ren'Py Workspace

English · [简体中文](README.zh-cn.md) · [繁體中文](README.zh-tw.md)

A local-first workspace for analyzing Ren'Py visual novels, checking their existing localization, building reviewed Simplified Chinese patches, and generating interactive offline walkthroughs.

## Contents

- [Getting started](#getting-started)
  - [Quick start with an AI agent](#quick-start-with-an-ai-agent)
  - [Workflow skills](#workflow-skills)
- [Translation and walkthroughs](#translation-and-walkthroughs)
  - [Localization and patches](#localization-and-patches)
  - [Resuming translation for large games](#resuming-translation-for-large-games)
  - [Preview and shared styling](#preview-and-shared-styling)
- [Command-line reference](#command-line-reference)
  - [Optional command-line setup](#optional-command-line-setup)
  - [Output language and paths](#output-language-and-paths)
  - [Independent commands](#independent-commands)
  - [Review inputs](#review-inputs)
- [Project reference](#project-reference)
  - [Public patch catalogue](#public-patch-catalogue)
  - [Repository structure](#repository-structure)
  - [Backups and restoration](#backups-and-restoration)
  - [Verification](#verification)
  - [Verification scope and limits](#verification-scope-and-limits)

## Getting started

### Quick start with an AI agent

1. Import a local ZIP or extracted directory with `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"`. Manual import is also supported. Place the complete extracted release, with `game/` and any engine and launcher files, in `games/ExampleGame/original/`.
2. Keep each release in its own directory under `original/`.

   ```text
   games/
   └── ExampleGame/
       └── original/
           └── ExampleGame-1.0-pc/
               ├── game/
               ├── renpy/
               └── ExampleGame.exe
   ```

3. Open this workspace in your AI agent and ask it to “Process ExampleGame.” For just a walkthrough, ask it to “Generate a walkthrough for ExampleGame.” Use the exact name of your folder under `games/`. If you have several releases, include the version, as in “Generate a walkthrough for ExampleGame 1.0.”
4. Open the generated walkthrough in your browser. With the supplied `config.json`, the example output is `games/ExampleGame/walkthrough/index.zh-cn.html`.

Add new releases alongside older ones inside the same `original/` directory. The workflow creates output folders as needed.

### Workflow skills

The workflow instructions live in `.agents/skills/`. If your AI agent supports a skill picker or dollar-prefixed skill mentions, use the examples below. You can also ask the agent to read the relevant `SKILL.md` and describe the task in plain language.

| Skill | Example | Work |
|---|---|---|
| game-import | $game-import PATH | Import one local release |
| game-analysis | $game-analysis ExampleGame | Inventory local sources, inspect localization, and review evidence |
| game-translation | $game-translation ExampleGame | Reuse suitable localization or create a reviewed patch |
| game-walkthrough | $game-walkthrough ExampleGame | Build the selected language’s offline walkthrough |
| game-validate | $game-validate ExampleGame walkthrough | Validate an existing output scope |
| game-process | $game-process ExampleGame | Coordinate analysis, the translation decision, walkthrough, and validation |
| game-update | $game-update ExampleGame | Compare a selected release and refresh affected outputs |

An analysis request collects static evidence and checks existing localization. Translation and walkthrough are independent. Each reuses compatible analysis, repairing missing or stale prerequisites as needed. Use the full pipeline for an explicit end-to-end request. It pauses on a blocking translation prerequisite. Validation checks existing outputs independently.

## Translation and walkthroughs

### Localization and patches

Detection inspects actual translated dialogue and string pairs, checks their declared language and content, and reports coverage over the recognized source units. Verified complete compatible Simplified Chinese or native Simplified Chinese can satisfy the translation stage without a generated patch. Incomplete or outdated localization only receives missing, non-duplicating additions. Traditional Chinese, ambiguous variants, inaccessible units, and possible collisions are surfaced for review. For a complete Traditional Chinese localization, pass --traditional-chinese reuse to use it, or --traditional-chinese generate to build a Simplified Chinese patch.

Standalone Simplified Chinese patches use `schinese` under `game/tl/`. Compatible language menus display `简体中文` for `schinese` and `繁體中文` for `tchinese`. Custom menus may need a game-specific label and font. Supplemental patches retain the existing localization’s ID. These menu labels are independent of the configured output language.

A generated patch is under the game's `translation/game/tl/` directory. Read the matching localized README before installing. Back up a playable copy and manually copy the patch files into its matching `game/tl/` language folder. To remove the patch, delete the installed patch files listed in that README and their corresponding `.rpyc` caches, if present. Verify language selection and patch behavior in the playable copy.

The translation workflow renders the README from `templates/documentation/translation-readme.md`. To supply game-specific values, copy `templates/data/translation/readme.example.json` to `translation/readme.<lang>.json` under the game folder and use the `sourceFingerprint` from `context/game-info.json`. Supported optional fields are `COMPANION_FILES` (a list of `.rpy` filenames beside the patch), `TRANSLATION_VERSION`, `KNOWN_ISSUES`, `VALIDATION_STATUS`, and `LICENSE_INFORMATION`. The last four fields hold text. Run the translation command again to apply the changes.

### Resuming translation for large games

A full translation of a large Ren'Py game may take several sessions. In Codex, request `$game-translation ExampleGame` to start, then ask to resume translation for the same game and version in later sessions.

1. Review a manageable batch by scene or chapter. Include alternate branches and replays, plus menus, speaker labels, prompts, and editable overlays.
2. Add reviewed entries to the game's `translation/review.zh-cn.json` using the shared `templates/data/translation/review.example.json` template. Keep its `sourceFingerprint`, record where review stopped, and note unresolved entries.
3. At the end of each batch, run `python -m scripts.workspace translation ExampleGame --version 1.0`, then run `python -m scripts.workspace validate ExampleGame translation`. The workspace loads the compatible checkpoint automatically. Use `--translation-review PATH` to import a separate batch. Check `translation/progress.zh-cn.json` for coverage.
4. Continue from the next uncovered section. Keep the patch marked partial while coverage or source verification gaps remain. Static validation checks the generated patch. Full coverage also requires reviewing the dialogue and other translatable strings across the selected version.

The Simplified Chinese patch uses `translation/patch-manifest.zh-cn.json` and `translation/progress.zh-cn.json` regardless of the walkthrough language. Keep terminology in `context/glossary.<lang>.json` for the language of the terms. Each game version shares `context/game-info.json`, `context/script-analysis.json`, and `context/analysis-progress.json` across languages.

### Preview and shared styling

Save editorial walkthrough inputs in the game's `walkthrough/review.<lang>.json`, using the shared `templates/data/walkthrough/review.example.json` template. The walkthrough command loads notes that match the selected source and output language. Use `--walkthrough-review PATH` to import notes from another file.

    python -m scripts.workspace preview
    python -m scripts.workspace regenerate ExampleGame
    python -m scripts.workspace regenerate --all

Open `templates/walkthrough/preview.en.html`, `preview.zh-cn.html`, or `preview.zh-tw.html` directly in a browser. A game walkthrough is opened the same way. Keep each HTML file in its workspace directory so the relative assets resolve. The canonical JSON is the input to regeneration. The HTML embeds a safely serialized copy for offline use. Export progress to retain a portable backup across file URLs, browsers, and compatible game versions.

Shared styling is in assets/css/styles.css. Shared interaction is in assets/js/app.js. Compatible CSS and JavaScript updates apply when the browser is refreshed. For template changes, update templates/walkthrough/index.html and templates/VERSION, regenerate the synthetic preview, and regenerate the requested game HTML. The language labels are in templates/walkthrough/messages.json. The common translation quality rules are in guidelines/localization.md.

## Command-line reference

### Optional command-line setup

To run the tools yourself, use Python 3.12 or newer. Install the dependency from the repository root.

    python -m pip install -r requirements.txt

You can use your existing Python environment or create a virtual environment to isolate the dependency. For an isolated setup on Windows, run these commands in PowerShell.

    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m unittest discover -s tests -v

If you use a virtual environment, activate it or use its Python executable for the commands below.

    python -m scripts.workspace list
    python -m scripts.workspace versions ExampleGame
    python -m scripts.workspace analysis ExampleGame --version 1.0
    python -m scripts.workspace process ExampleGame --version 1.0
    python -m scripts.workspace status ExampleGame

The version selector accepts detected version metadata or the exact path relative to original. When more than one release matches, choose the specific path from the versions command. Supply --source-language en, zh-CN, or zh-TW if the original language is known and automatic inference is inconclusive.

### Output language and paths

Set `language.preferred` in `config.json` to `en` (or `eng`) for English, `zh-CN` for Simplified Chinese, or `zh-TW` for Traditional Chinese. The workspace uses `language.fallback` when the preferred language is missing or unsupported. The fallback defaults to `en` and must be supported. Walkthrough data always retains original choice text, so `preserveOriginalText` must be true if set. Config files with the older `outputLanguage` setting still work.

```json
{
  "language": {
    "preferred": "zh-TW",
    "fallback": "en",
    "preserveOriginalText": true
  }
}
```

`translationFilename` sets the filename for new patches. Use a fixed `.rpy` filename or a template with `{game}` for the game name and `{language}` for the Ren'Py language ID. The default is `{game}_{language}.rpy`. When rebuilding an existing patch, the workspace uses the path saved in its patch manifest.

Walkthrough wording, UI, and reports follow this setting. Game source language and the target of the Simplified Chinese patch are independent. The path suffix is lowercase.

| Output | English | Simplified Chinese | Traditional Chinese |
|---|---|---|---|
| Walkthrough | walkthrough/index.en.html | walkthrough/index.zh-cn.html | walkthrough/index.zh-tw.html |
| Canonical data | walkthrough/choices.en.json | walkthrough/choices.zh-cn.json | walkthrough/choices.zh-tw.json |
| Pipeline report | context/processing-report.en.md | context/processing-report.zh-cn.md | context/processing-report.zh-tw.md |
| Pipeline checkpoint | context/processing-progress.en.json | context/processing-progress.zh-cn.json | context/processing-progress.zh-tw.json |

Changing the setting and running the workflow creates or updates the selected language's variant. Language variants can coexist.

### Independent commands

    python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip"
    python -m scripts.workspace translation ExampleGame --version 1.0 --translation-review PATH
    python -m scripts.workspace walkthrough ExampleGame --version 1.0 --walkthrough-review PATH
    python -m scripts.workspace validate ExampleGame analysis
    python -m scripts.workspace validate ExampleGame translation
    python -m scripts.workspace validate ExampleGame walkthrough
    python -m scripts.workspace validate ExampleGame
    python -m scripts.workspace compare ExampleGame --version 1.1
    python -m scripts.workspace update ExampleGame --version 1.1

The independent commands are also useful for scoped release updates. Pass the new version to the relevant command after reviewing the comparison. The explicit `update` command runs the full pipeline and writes a changelog.

Validation checks scope-specific artifacts and source fingerprints. It writes validation reports without regenerating canonical data. PASS means the listed static checks passed. WARNING and UNVERIFIED identify coverage gaps. SKIPPED records an intentional decision. Run status to see the active language's process checkpoint. To resume, repeat process with the same game, version, and review inputs. Verified source inventory and compatible patch data can be reused. An update rechecks localization, compares source hashes, and backs up replaced version-dependent products under the game's backups directory.

### Review inputs

The CLI performs deterministic work. An AI agent or human supplies semantic review and translation. After running analysis, use the current sourceFingerprint from context/game-info.json and script references, stable IDs, and source text from context/script-analysis.json. Query evidence by file, scene, or ID. Use its source references to read only the relevant lines in the saved snapshot under `context/extracted-scripts/`.

Keep review inputs private under the game directory. Fingerprint and language checks prevent stale localized reviews from being applied. The workspace retains accepted review batches for the selected language and fingerprint.

| Flag | Required fields and content |
|---|---|
| --translation-review | sourceFingerprint, strings keyed by exact original wording, and dialogue records containing id, original speaker/text pairs, and translated strings in matching order. Use an explicit ID or the compiledId recorded in script-analysis.json. Otherwise provide templateSource from a readable translation template and a source reference to the matching dialogue. |
| --walkthrough-review | sourceFingerprint, outputLanguage, choices keyed by stable choice ID for prompts or option ID for wording. Optional routes, chapters, achievements, and annotations provide evidence-backed editorial details. |

A source reference has file relative to the game script directory, line starting at 1, and optional label. A chapter has id, title, and choiceIds. An option annotation has choiceId, optionId, evidence, and any of recommendations, consequences, or flags from the choices schema. Record how each recommendation follows from the script. Skip claims with insufficient evidence.

Use `routes` for character filters. Link each option through `recommendations` to the characters whose affection it increases or whose shared relationship branch it opens, preserves, or closes. Use the same option ID for every involved character and cite the supporting script lines. Record quiz, interview, and minigame scoring in `consequences`.

This example shows a dialogue translation record.

```json
{
  "id": "keeper_signal",
  "original": [
    [
      "keeper",
      "Will you answer the signal?"
    ]
  ],
  "translated": [
    "你会回应信号吗？"
  ]
}
```

## Project reference

### Public patch catalogue

[Browse the public patch catalogue on GitHub Pages](https://wesleywmg2609.github.io/renpy-workspace/)

The [catalogue setup guide](guidelines/patch-catalogue.md) covers Google Cloud, key restrictions, Drive sharing, metadata, Pages deployment, and manual publishing. Enable Drive API v3 in your Google Cloud project and restrict a public browser key to Drive and the Pages origin. Share the patch folder as **Anyone with the link → Viewer**, then set its ID, optional resource key, and the public key in `website/config.mjs`. Select **GitHub Actions** under **Settings → Pages**. The workflow publishes `website/` entry points and the shared stylesheet. Upload and remove patches in Drive under `GAME/VERSION/LANGUAGE.zip`. The site refreshes from Drive at runtime.

### Repository structure

| Path | Contents |
|---|---|
| .agents/skills/ | Seven workflow skills for AI agents |
| AGENTS.md and config.json | Permanent working rules and output language |
| assets/ | One shared stylesheet and one shared script |
| scripts/ | CLI, source discovery, extraction, parser, localization, schema checks, and orchestration |
| templates/ and schemas/ | Rendering templates, schema-backed examples, and versioned schemas |
| website/ | Static public patch catalogue and Drive configuration |
| .github/ | Pages workflow and public staging script |
| guidelines/ | Simplified Chinese localization rules |
| tests/fixtures/ | Synthetic Ren'Py source and localization |
| games/ | Private game library with releases, generated outputs, and backups |

Git ignores game-specific files. An existing tracked file stays tracked after an ignore rule is added. Back up game directories, private reviewed inputs, generated files, and browser progress separately.

#### Template layout

Data examples live in `templates/data/context/`, `templates/data/translation/`, and `templates/data/walkthrough/`. Each uses `<artifact>.example.json` with the generated basename and no language suffix. For example, `translation/review.example.json` follows `schemas/translation/review.schema.json` and corresponds to a private game's `translation/review.zh-cn.json`. Rendering templates remain in `templates/translation/`, `templates/walkthrough/`, and `templates/documentation/`. The walkthrough preview combines the choices example with optional localized text from `templates/walkthrough/preview-translations.json`. CSS and JavaScript live under `assets/`. Design guidance is in `templates/DESIGN.md`.

Run the catalogue test suite with `node --test tests/catalogue.test.mjs` (Node.js 22 or newer). The Python suite also checks schema examples, fixture imports, and deployment isolation.

### Backups and restoration

Protected outputs are backed up file by file under the game's `backups/` directory. Each new snapshot uses a UTC directory name such as `20261201-143000`. Backups created in the same second use suffixes such as `-000001` and `-000002`, so the names sort chronologically. The saved file keeps its original path relative to the game directory.

```text
games/<GameName>/backups/
└── 20261201-143000/
    ├── context/
    │   └── game-info.json
    └── manifest.json
```

The manifest records `createdAt`, `game`, `releaseVersion`, `language`, `workflow`, and a `files` map from original paths to SHA-256 hashes. The release refers to the saved artifact when identifiable. Unknown or inapplicable release and language values use `null`. An identical, verified copy at the same relative path is reused. If the required backup cannot be written or verified, the protected file stays in place.

To restore a file, pause workflows for the game and locate the snapshot by path, version, and language. Run `Get-FileHash -Algorithm SHA256 PATH` in PowerShell on the saved file and compare the result to its manifest entry. Save any active copy you still need, then copy the archived file back to the listed game-relative path. Restore related artifacts from the same release and source fingerprint together where needed, then run the corresponding validation command.

Legacy hash-named backups stay in place and require no migration. They have no manifest. Confirm their version and content manually before restoration. Historical snapshots are kept until you remove them. Removing them leaves active artifacts intact, and the next required backup recreates the directory. Backups are excluded from Git and Pages.

### Verification

Setup passed the synthetic workspace test suite and the frontmatter validator for all six skills. Chrome opened both previews directly from disk and passed the interaction checks for choices and route filters, theme switching, spoiler reveal and search, mobile width, and progress import and export. Fixture processing exercised evidence citations, skipped and generated patch paths, scoped validation, checkpoint resume, and independent English and Chinese outputs. The game library contains just the Git placeholder.

### Verification scope and limits

The parser supports readable Ren'Py source and readable script members in standard RPA-3.0 archives. When a matching RPYC2 companion contains transformed script data, analysis recovers dialogue IDs for simple statements whose file, line, speaker, and text match the readable source. Compiled-only RPYC, encrypted or unknown formats, dynamic Python logic, complex menus and screens, and some nonliteral Ren'Py statements require a trusted source export or manual investigation. For a compiled-only game, place a trusted readable export for the selected version under the game's context/source-exports directory. Mirror paths relative to the Ren'Py game directory, then pass --source-export context/source-exports/VERSION. The workspace checks and fingerprints those files with the originals. Keep source extracts and reviews private. The archive reader does not execute scripts, and the CLI does not invoke a Ren'Py runtime.

Static choices, literal conditions, direct effects, and named flow are evidence. Chapter grouping, relationships, difficult route logic, and context-sensitive translation need semantic review. The patch generator supports recognized source strings, simple dialogue with verified explicit IDs, and contiguous simple dialogue whose ID and wording match a readable authoritative translation template. Complex or unverified dialogue blocks need authoritative translation templates and manual review. No actual game was processed or played during setup.

See the Ren'Py project documentation for the engine's dialogue and string translation semantics. 
[Ren'Py translation documentation](https://www.renpy.org/doc/html/translation.html)
