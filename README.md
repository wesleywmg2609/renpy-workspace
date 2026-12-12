# Ren'Py Workspace

English · [简体中文](README.zh-cn.md) · [繁體中文](README.zh-tw.md)

A local-first workspace for analyzing Ren'Py visual novels, detecting existing localizations, and building standalone Simplified Chinese (`zh-CN`) and Traditional Chinese (`zh-TW`) patches.

[Browse the public patch catalogue on GitHub Pages](https://wesleywmg2609.github.io/renpy-workspace/)

## Contents

- [Getting started](#getting-started)
  - [Quick start with an AI agent](#quick-start-with-an-ai-agent)
  - [Workflow skills](#workflow-skills)
- [Translation](#translation)
  - [Localization and patches](#localization-and-patches)
  - [Resuming translation for large games](#resuming-translation-for-large-games)
- [Command-line reference](#command-line-reference)
  - [Optional command-line setup](#optional-command-line-setup)
  - [Output language and paths](#output-language-and-paths)
  - [Independent commands](#independent-commands)
  - [Review inputs](#review-inputs)
- [Project reference](#project-reference)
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

3. Open this workspace in your AI agent and ask it to “Process ExampleGame.” Use the exact directory name under `games/` and specify the version if several releases are available.

Add new releases alongside older ones inside the same `original/` directory. The workflow creates output folders as needed.

### Workflow skills

The workflow instructions live in `.agents/skills/`. If your AI agent supports a skill picker or dollar-prefixed skill mentions, use the examples below. You can also ask the agent to read the relevant `SKILL.md` and describe the task in plain language.

| Skill | Example | Work |
|---|---|---|
| game-import | $game-import PATH | Import one local release |
| game-analysis | $game-analysis ExampleGame | Inventory local sources, inspect localization, and review evidence |
| game-translation | $game-translation ExampleGame | Reuse suitable localization or create a reviewed patch |
| game-validate | $game-validate ExampleGame translation | Validate an existing output scope |
| game-process | $game-process ExampleGame | Coordinate analysis, the translation decision, patch generation, and validation |
| game-update | $game-update ExampleGame | Compare a selected release and refresh affected outputs |

An analysis request collects static evidence and checks existing localization. Translation reuses compatible analysis, repairing missing or stale prerequisites as needed. Use the full pipeline for an explicit end-to-end request. It pauses on a blocking translation prerequisite. Validation checks existing outputs independently.

## Translation

### Localization and patches

Detection inspects actual translated dialogue and string pairs across all available `tl/` localizations, records their declared language, detected variant (`zh-CN` / `zh-TW`), coverage, and compatibility, and keeps `context/game-info.json` and `context/script-analysis.json` completely independent of translation target languages and modes.

Translation supports two target languages (`--target-language zh-CN` default, or `zh-TW`) and four modes (`--mode`):
- `auto` (default): exports existing compatible localization in the target language, or converts the opposite Chinese variant with OpenCC (`tw2sp` / `s2twp`), or falls back to `generate`.
- `export` (strict): packages existing target localization verbatim into a standalone patch and ZIP without AI or review JSON.
- `convert` (strict): converts the opposite Chinese variant locally using OpenCC while preserving Ren'Py syntax, translation IDs, original source strings, variables, tags, and placeholders.
- `generate` (strict): reuses compatible existing target translations and saved `translation/review.<target>.json`, requiring reviewed translation data only for missing or modified content.

Standalone patches use `schinese` under `game/tl/schinese/` for `zh-CN` and `tchinese` under `game/tl/tchinese/` for `zh-TW` (or preserve a compatible existing localization's language ID when exporting/supplementing). Both Chinese variants can coexist with separate manifests, progress files, reviews, glossaries, READMEs, and distributable ZIP packages (`translation/zh-cn.zip`, `translation/zh-tw.zip`). Compatible language menus display `简体中文` for `schinese` and `繁體中文` for `tchinese`. Menu labels are independent of the configured documentation display language.

A generated patch is under the game's `translation/game/tl/` directory. Read the matching localized README before installing. Back up a playable copy and manually copy the patch files into its matching `game/tl/` language folder. To remove the patch, delete the installed patch files listed in that README and their corresponding `.rpyc` caches, if present. Verify language selection and patch behavior in the playable copy.

The translation workflow renders the README from `templates/documentation/translation-readme.md`. To supply game-specific values, copy `templates/data/translation/readme.example.json` to `translation/readme.<lang>.json` under the game folder and use the `sourceFingerprint` from `context/game-info.json`. Supported optional fields are `COMPANION_FILES` (a list of `.rpy` filenames beside the patch), `TRANSLATION_VERSION`, `KNOWN_ISSUES`, `VALIDATION_STATUS`, and `LICENSE_INFORMATION`. The last four fields hold text. Run the translation command again to apply the changes.

### Resuming translation for large games

A full translation of a large Ren'Py game may take several sessions. In Codex, request `$game-translation ExampleGame` to start, then ask to resume translation for the same game and version in later sessions.

1. Review a manageable batch by scene or chapter. Include alternate branches and replays, plus menus, speaker labels, prompts, and editable overlays.
2. Add reviewed entries to the game's `translation/review.zh-cn.json` using the shared `templates/data/translation/review.example.json` template. Keep its `sourceFingerprint`, record where review stopped, and note unresolved entries.
3. At the end of each batch, run `python -m scripts.workspace translate ExampleGame --version 1.0`, then run `python -m scripts.workspace validate ExampleGame translation`. The workspace loads the compatible checkpoint automatically. Use `--translation-review PATH` to import a separate batch. Check the target section of `progress.json` for coverage.
4. Continue from the next uncovered section. Keep the patch marked partial while coverage or source verification gaps remain. Static validation checks the generated patch. Full coverage also requires reviewing the dialogue and other translatable strings across the selected version.

The Simplified Chinese patch uses `translation/patch-manifest.zh-cn.json`. Keep terminology in `context/glossary.<lang>.json`. Both targets share `context/game-info.json` and `context/script-analysis.json` for the selected release.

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

The version selector accepts detected version metadata or the exact path relative to original. When more than one release matches, choose the specific path from the versions command. Use `--source-language` when a release needs a source language different from your workspace default.

### Workspace configuration

The CLI reads `config.json` next to the workspace source, even when invoked from another directory. Explicit CLI arguments override the file for that invocation. Missing keys or a missing file use the built-in defaults. Existing config files need no migration, and commands leave the file intact. Subcommand `--help` shows the effective defaults.

| Setting | CLI override | Accepted values | Built-in fallback |
|---|---|---|---|
| `analysis.sourceLanguage` | `--source-language` | `en`, `zh-CN`, `zh-TW` | `en` |
| `translation.targetLanguage` | `--target-language` | `zh-CN`, `zh-TW` | `zh-CN` |
| `translation.mode` | `--mode` | `auto`, `export`, `convert`, `generate` | `auto` |
| `handoff.examples` | `--examples` | Non-negative integer, where `0` omits examples | `5` |

Source language applies to `analysis`, `translate`, `process`, and `update`. The translation target applies to `translate`, `process`, `update`, `handoff`, `status`, and translation validation. Mode applies to `translate`, `process`, and `update`. `analysis` is independent of translation settings. Keep game and release selection, file paths, line ranges, validation scope, and flags for a specific operation on the command line.

See the [configuration example](templates/data/config.example.json) and [schema](schemas/config.schema.json).

### Output language and paths

Set `language.preferred` in `config.json` to `en` (or `eng`) for English, `zh-CN` for Simplified Chinese, or `zh-TW` for Traditional Chinese. The workspace uses `language.fallback` when the preferred language is missing or unsupported. The fallback defaults to `en` and must be supported. The older `outputLanguage` setting accepts the same supported languages and is used when `language` is absent. Documentation language codes are case-insensitive.

```json
{
  "language": {
    "preferred": "zh-TW",
    "fallback": "en"
  }
}
```

`translationFilename` sets the filename for new patches. Use a fixed `.rpy` filename or a template with `{game}` for the game name and `{language}` for the Ren'Py language ID. The default is `{game}_{language}.rpy`. When rebuilding an existing patch, the workspace uses the path saved in its patch manifest.

Reports and glossaries follow this setting. Game source language and the target of the Simplified Chinese patch are independent. The path suffix is lowercase.

### Progress and validation

Each game directory has four tracking files at its root.

| File | Contents |
|---|---|
| `progress.json` | Release identity, shared analysis progress, and progress by translation target |
| `validation.json` | Shared analysis validation and target-specific translation checks, findings, and fingerprints |
| `progress.md` | Generated progress and overall status by target |
| `validation.md` | Generated static validation report |

The Markdown uses the configured documentation language. Analysis, translation, and validation regenerate both reports and migrate legacy tracking as needed. Migration verifies backups before removing superseded active files. Historical reports with unverifiable fingerprints remain available as archived evidence.

Status is derived per target. A failure takes precedence over a block. All required stages must be complete and have current passing validation for the overall status to be completed. Pending and stale verification keep the workflow open. A passing check can still report non-blocking warnings.


### Independent commands

    python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip"
    python -m scripts.workspace analysis ExampleGame --version 1.0 --source-language en
    python -m scripts.workspace translate ExampleGame --target-language zh-CN --mode auto
    python -m scripts.workspace translate ExampleGame --target-language zh-TW --mode convert
    python -m scripts.workspace translate ExampleGame --target-language zh-CN --mode generate --translation-review PATH
    python -m scripts.workspace handoff ExampleGame --target-language zh-CN
    python -m scripts.workspace validate ExampleGame analysis
    python -m scripts.workspace validate ExampleGame translation --target-language zh-TW
    python -m scripts.workspace validate ExampleGame
    python -m scripts.workspace status ExampleGame --target-language zh-TW
    python -m scripts.workspace compare ExampleGame --version 1.1
    python -m scripts.workspace update ExampleGame --version 1.1 --target-language zh-CN

The independent commands are also useful for scoped release updates. Pass the new version to the relevant command after reviewing the comparison. The explicit `update` command runs the full pipeline and writes a changelog.

Validation checks scope-specific artifacts and source fingerprints. Use `status` and `handoff` for read-only inspection. When `process` blocks on translation review, prepare a batch from `handoff`, then run `translate` and `validate`. These commands advance the recorded status without repeating the full pipeline. If you ran analysis and translation independently, use `validate GAME` to record both scopes. Updates retain historical tracking in the game's `backups/` directory.

### Review inputs

The CLI performs deterministic work. An AI agent or human supplies semantic review and translation. After running analysis, use the current sourceFingerprint from context/game-info.json and script references, stable IDs, and source text from context/script-analysis.json. Query evidence by file, scene, or ID. Use its source references to read only the relevant lines in the saved snapshot under `context/extracted-scripts/`.

Keep review inputs private under the game directory. Fingerprint and language checks prevent stale localized reviews from being applied. The workspace retains accepted review batches for the selected language and fingerprint.

| Flag | Required fields and content |
|---|---|
| --translation-review | sourceFingerprint, strings keyed by exact original wording, and dialogue records containing id, original speaker/text pairs, and translated strings in matching order. Use an explicit ID or the compiledId recorded in script-analysis.json. Otherwise provide templateSource from a readable translation template and a source reference to the matching dialogue. |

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

### Repository structure

| Path | Contents |
|---|---|
| .agents/skills/ | Seven workflow skills for AI agents |
| AGENTS.md and config.json | Workspace rules, CLI defaults, and output settings |
| assets/ | One shared stylesheet and one shared script |
| scripts/ | CLI, source discovery, extraction, parser, localization, schema checks, and orchestration |
| templates/ and schemas/ | Rendering templates, schema-backed examples, and versioned schemas |
| website/ | Static public patch catalogue and Drive configuration |
| .github/ | Pages workflow and public staging script |
| guidelines/ | Simplified Chinese localization rules |
| tests/fixtures/ | Synthetic Ren'Py source and localization |
| games/ | Private game library with releases, generated outputs, and backups |

Git ignores game-specific files. An existing tracked file stays tracked after an ignore rule is added. Back up game directories, private reviewed inputs, and generated files separately.

#### Template layout

The workspace configuration example is `templates/data/config.example.json`. Game artifact examples live in `templates/data/context/` and `templates/data/translation/` and use the artifact basename without a language suffix. Markdown and patch templates live in `templates/documentation/` and `templates/translation/`.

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

Run `python -m unittest discover -s tests` for the workspace suite.

### Verification scope and limits

#### Release source exclusions

Place `source-exclusions.json` at the game directory root when an exact file should be omitted from discovery. Key each entry by the release path relative to `original/`. Give each file a reason and use a path relative to that release's `game/` directory. Use `installed-translation-patch` for a patch confirmed to have been copied in for testing. An excluded `.rpy` also excludes its `.rpyc` counterpart. Use exact `.rpy`, `.rpyc`, or `.rpa` paths. An archive exclusion applies to the whole archive. Official localizations are included unless explicitly excluded.

Read-only commands recognize legacy `test-patches.json` entries. Analysis, translation workflows, validation, and decompilation migrate the selected game's entries automatically under its lock. Migration merges the release entries, verifies a backup, and removes the legacy file after verifying the new configuration. Use the [schema](schemas/source-exclusions.schema.json) and [example](templates/data/source-exclusions.example.json) when recording exclusions.

#### Static verification

The parser supports readable Ren'Py source, readable script members in standard RPA-3.0 archives, and safe static decompilation of standard RPYC2 compiled scripts without executing game code (automatically during analysis, or explicitly via `python -m scripts.workspace decompile GAME`). When a matching RPYC2 companion contains transformed script data, analysis recovers dialogue IDs for simple statements whose file, line, speaker, and text match the readable source. Unsupported or encrypted RPYC formats, dynamic Python logic, complex menus and screens, and some nonliteral Ren'Py statements still require a trusted source export or manual investigation. For an unsupported compiled-only game, place a trusted readable export for the selected version under the game's context/source-exports directory. Mirror paths relative to the Ren'Py game directory, then pass --source-export context/source-exports/VERSION. The workspace checks and fingerprints those files with the originals. Keep source extracts and reviews private. The archive reader and decompiler do not execute scripts, and the CLI does not invoke a Ren'Py runtime.

Static choices, literal conditions, direct effects, and named flow are evidence. Chapter grouping, relationships, difficult route logic, and context-sensitive translation need semantic review. The patch generator supports recognized source strings, simple dialogue with verified explicit IDs, and contiguous simple dialogue whose ID and wording match a readable authoritative translation template. Complex or unverified dialogue blocks need authoritative translation templates and manual review. No actual game was processed or played during setup.

See the Ren'Py project documentation for the engine's dialogue and string translation semantics. 
[Ren'Py translation documentation](https://www.renpy.org/doc/html/translation.html)
