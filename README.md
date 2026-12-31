# Ren'Py Workspace

English · [简体中文](README.zh-cn.md) · [繁體中文](README.zh-tw.md)

Analyze local Ren'Py game releases, detect existing localizations, and build standalone Simplified Chinese (`zh-CN`) and Traditional Chinese (`zh-TW`) patches.

[Browse published patches](https://wesleywmg2609.github.io/renpy-workspace/)

[Quick start](#quick-start) · [CLI reference](#cli-reference) · [Translation](#translation) · [Configuration](#configuration) · [Verification](#verification) · [Repository guide](#repository-guide)

## Quick start

Use a local ZIP or extracted release. The importer saves it under `games/<GameName>/original/<version>/`, for example `games/Eternum/original/1.0/`. Treat the release as read-only after import. The workspace analyzes files without launching the game or executing its scripts.

### With an AI agent

Open the repository in your agent. Import the release with `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"`, then request `$game-process ExampleGame` for the full workflow. Specify the version or exact release folder when multiple releases are available. You can also describe the task in plain language.

| Skill | Use it to |
| --- | --- |
| [game-import](.agents/skills/game-import/SKILL.md) | Import a local release |
| [game-analysis](.agents/skills/game-analysis/SKILL.md) | Inspect source and existing localizations |
| [game-translation](.agents/skills/game-translation/SKILL.md) | Build or resume a patch |
| [game-validate](.agents/skills/game-validate/SKILL.md) | Check existing outputs |
| [game-process](.agents/skills/game-process/SKILL.md) | Run analysis, translation, and validation |
| [game-update](.agents/skills/game-update/SKILL.md) | Compare a new release and refresh affected outputs |

### From the command line

Use Python 3.12 or newer. Run these commands from the repository root. Replace the example path, game name, and version with your own.

```powershell
python -m pip install -r requirements.txt
python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip" --name ExampleGame
python -m scripts.workspace versions ExampleGame
python -m scripts.workspace process ExampleGame --version 1.0
python -m scripts.workspace status ExampleGame
```

`--version` accepts detected version metadata or the exact folder path relative to `original/`. Use the folder path if several releases share a version. To import manually, keep the complete extracted release at a path such as `games/ExampleGame/original/1.0/`, including its `game/` directory and engine and launcher files. See the [release import guidelines](guidelines/release-import.md) for existing imports and version overrides.

## CLI reference

Run commands from the repository root. Expand a command to see an example, its syntax, and all options. Run `python -m scripts.workspace COMMAND --help` to see the effective defaults from your `config.json`.

<details>
<summary><code>import</code> · Import a local ZIP or extracted release</summary>

<br>

**Example**

```powershell
python -m scripts.workspace import "path/to/ExampleGame-1.0-pc.zip" --name ExampleGame
```

**Syntax and options**

```text
usage: workspace.py import [-h] [--name NAME] [--version VERSION] [--move]
                           path

positional arguments:
  path               Absolute or relative path to the local release.

options:
  -h, --help         show this help message and exit
  --name NAME        Override the game directory name.
  --version VERSION  Override the release version.
  --move             Move an extracted release instead of copying it.
```

New imports go to `games/<GameName>/original/<version>/`. `--move` applies to extracted folders and removes the source folder after a successful import. ZIP imports keep the source archive.

</details>

<details>
<summary><code>list</code> · List game directories in the workspace</summary>

<br>

**Example**

```powershell
python -m scripts.workspace list
```

**Syntax and options**

```text
usage: workspace.py list [-h]

options:
  -h, --help  show this help message and exit
```

</details>

<details>
<summary><code>versions</code> · List available local releases for a game</summary>

<br>

**Example**

```powershell
python -m scripts.workspace versions ExampleGame
```

**Syntax and options**

```text
usage: workspace.py versions [-h] game

positional arguments:
  game        Game directory name directly under games/.

options:
  -h, --help  show this help message and exit
```

</details>

<details>
<summary><code>analysis</code> · Analyze source files and detect existing localizations</summary>

<br>

**Example**

```powershell
python -m scripts.workspace analysis ExampleGame --version 1.0
```

**Syntax and options**

```text
usage: workspace.py analysis [-h] [--version VERSION]
                             [--source-language {en,zh-CN,zh-TW}]
                             [--source-export SOURCE_EXPORT]
                             game

positional arguments:
  game                  Game directory name directly under games/.

options:
  -h, --help            show this help message and exit
  --version VERSION     Release version metadata or path relative to
                        original/. Automatically selected if only one release
                        exists.
  --source-language {en,zh-CN,zh-TW}
                        Source script language. Default: en (config.json:
                        analysis.sourceLanguage).
  --source-export SOURCE_EXPORT
                        Game-relative path under context/source-exports/ for a
                        trusted source export. Defaults to original readable
                        scripts or a compatible recorded source export.
```

</details>

<details>
<summary><code>decompile</code> · Extract readable source from supported RPYC2 scripts</summary>

<br>

**Example**

```powershell
python -m scripts.workspace decompile ExampleGame --version 1.0
```

**Syntax and options**

```text
usage: workspace.py decompile [-h] [--version VERSION] [--all]
                              [--output OUTPUT]
                              game

positional arguments:
  game               Game directory name directly under games/.

options:
  -h, --help         show this help message and exit
  --version VERSION  Release version metadata or path relative to original/.
                     Automatically selected if only one release exists.
  --all              Decompile all .rpyc files instead of only compiled-only
                     scripts.
  --output OUTPUT    Game-relative output directory under context/source-
                     exports/.
```

</details>

<details>
<summary><code>process</code> · Run analysis, translation, and validation together</summary>

<br>

**Example**

```powershell
python -m scripts.workspace process ExampleGame --version 1.0
```

**Syntax and options**

```text
usage: workspace.py process [-h] [--version VERSION]
                            [--source-language {en,zh-CN,zh-TW}]
                            [--source-export SOURCE_EXPORT]
                            [--target-language {zh-CN,zh-TW}]
                            [--mode {auto,export,convert,generate}]
                            [--translation-review TRANSLATION_REVIEW]
                            game

positional arguments:
  game                  Game directory name directly under games/.

options:
  -h, --help            show this help message and exit
  --version VERSION     Release version metadata or path relative to
                        original/. Automatically selected if only one release
                        exists.
  --source-language {en,zh-CN,zh-TW}
                        Source script language. Default: en (config.json:
                        analysis.sourceLanguage).
  --source-export SOURCE_EXPORT
                        Game-relative path under context/source-exports/ for a
                        trusted source export. Defaults to original readable
                        scripts or a compatible recorded source export.
  --target-language {zh-CN,zh-TW}
                        Target Chinese variant for translation outputs.
                        Default: zh-CN (config.json:
                        translation.targetLanguage).
  --mode {auto,export,convert,generate}
                        Translation workflow mode. Auto selects export, OpenCC
                        conversion, or generation from a review. Default: auto
                        (config.json: translation.mode).
  --translation-review TRANSLATION_REVIEW
                        Path to a translation review JSON file for generate
                        mode. Defaults to an existing compatible review if
                        available.
```

</details>

<details>
<summary><code>translate</code> · Build or resume a patch for the selected target</summary>

<br>

**Example**

```powershell
python -m scripts.workspace translate ExampleGame --version 1.0 --target-language zh-TW
```

**Syntax and options**

```text
usage: workspace.py translate [-h] [--version VERSION]
                              [--source-language {en,zh-CN,zh-TW}]
                              [--source-export SOURCE_EXPORT]
                              [--target-language {zh-CN,zh-TW}]
                              [--mode {auto,export,convert,generate}]
                              [--translation-review TRANSLATION_REVIEW]
                              game

positional arguments:
  game                  Game directory name directly under games/.

options:
  -h, --help            show this help message and exit
  --version VERSION     Release version metadata or path relative to
                        original/. Automatically selected if only one release
                        exists.
  --source-language {en,zh-CN,zh-TW}
                        Source script language. Default: en (config.json:
                        analysis.sourceLanguage).
  --source-export SOURCE_EXPORT
                        Game-relative path under context/source-exports/ for a
                        trusted source export. Defaults to original readable
                        scripts or a compatible recorded source export.
  --target-language {zh-CN,zh-TW}
                        Target Chinese variant for translation outputs.
                        Default: zh-CN (config.json:
                        translation.targetLanguage).
  --mode {auto,export,convert,generate}
                        Translation workflow mode. Auto selects export, OpenCC
                        conversion, or generation from a review. Default: auto
                        (config.json: translation.mode).
  --translation-review TRANSLATION_REVIEW
                        Path to a translation review JSON file for generate
                        mode. Defaults to an existing compatible review if
                        available.
```

</details>

<details>
<summary><code>handoff</code> · Read the translation checkpoint and context for review</summary>

<br>

**Example**

```powershell
python -m scripts.workspace handoff ExampleGame --target-language zh-TW
```

**Syntax and options**

```text
usage: workspace.py handoff [-h] [--target-language {zh-CN,zh-TW}]
                            [--file FILE_PATH] [--start START] [--end END]
                            [--examples EXAMPLES]
                            game

positional arguments:
  game                  Game directory name directly under games/.

options:
  -h, --help            show this help message and exit
  --target-language {zh-CN,zh-TW}
                        Target Chinese variant for glossary, review
                        checkpoint, and coverage. Default: zh-CN (config.json:
                        translation.targetLanguage).
  --file FILE_PATH      Script path relative to game/ (defaults to
                        lastReviewedSource).
  --start START         Start line number (inclusive).
  --end END             End line number (inclusive).
  --examples EXAMPLES   Recent reviewed examples per speaker. Default: 5
                        (config.json: handoff.examples).
```

</details>

<details>
<summary><code>validate</code> · Check existing analysis or translation artifacts</summary>

<br>

**Example**

```powershell
python -m scripts.workspace validate ExampleGame translation --target-language zh-TW
```

**Syntax and options**

```text
usage: workspace.py validate [-h] [--target-language {zh-CN,zh-TW}]
                             game [{all,analysis,translation}]

positional arguments:
  game                  Game directory name directly under games/.
  {all,analysis,translation}
                        Validation scope (all, analysis, translation).
                        Default: all.

options:
  -h, --help            show this help message and exit
  --target-language {zh-CN,zh-TW}
                        Target Chinese variant for translation validation.
                        Default: zh-CN (config.json:
                        translation.targetLanguage).
```

</details>

<details>
<summary><code>status</code> · Show recorded workflow progress for the selected target</summary>

<br>

**Example**

```powershell
python -m scripts.workspace status ExampleGame --target-language zh-TW
```

**Syntax and options**

```text
usage: workspace.py status [-h] [--target-language {zh-CN,zh-TW}] game

positional arguments:
  game                  Game directory name directly under games/.

options:
  -h, --help            show this help message and exit
  --target-language {zh-CN,zh-TW}
                        Target Chinese variant to inspect. Default: zh-CN
                        (config.json: translation.targetLanguage).
```

</details>

<details>
<summary><code>compare</code> · Compare a candidate release with the recorded source inventory</summary>

<br>

**Example**

```powershell
python -m scripts.workspace compare ExampleGame --version 1.1
```

**Syntax and options**

```text
usage: workspace.py compare [-h] --version VERSION
                            [--source-export SOURCE_EXPORT]
                            game

positional arguments:
  game                  Game directory name directly under games/.

options:
  -h, --help            show this help message and exit
  --version VERSION     Candidate release version or path relative to
                        original/.
  --source-export SOURCE_EXPORT
                        Game-relative path under context/source-exports/ for a
                        trusted source export.
```

</details>

<details>
<summary><code>update</code> · Run the full update for a selected release and write a changelog</summary>

<br>

**Example**

```powershell
python -m scripts.workspace update ExampleGame --version 1.1
```

**Syntax and options**

```text
usage: workspace.py update [-h] [--version VERSION]
                           [--source-language {en,zh-CN,zh-TW}]
                           [--source-export SOURCE_EXPORT]
                           [--target-language {zh-CN,zh-TW}]
                           [--mode {auto,export,convert,generate}]
                           [--translation-review TRANSLATION_REVIEW]
                           game

positional arguments:
  game                  Game directory name directly under games/.

options:
  -h, --help            show this help message and exit
  --version VERSION     Release version metadata or path relative to
                        original/. Automatically selected if only one release
                        exists.
  --source-language {en,zh-CN,zh-TW}
                        Source script language. Default: en (config.json:
                        analysis.sourceLanguage).
  --source-export SOURCE_EXPORT
                        Game-relative path under context/source-exports/ for a
                        trusted source export. Defaults to original readable
                        scripts or a compatible recorded source export.
  --target-language {zh-CN,zh-TW}
                        Target Chinese variant for translation outputs.
                        Default: zh-CN (config.json:
                        translation.targetLanguage).
  --mode {auto,export,convert,generate}
                        Translation workflow mode. Auto selects export, OpenCC
                        conversion, or generation from a review. Default: auto
                        (config.json: translation.mode).
  --translation-review TRANSLATION_REVIEW
                        Path to a translation review JSON file for generate
                        mode. Defaults to an existing compatible review if
                        available.
```

</details>

## Translation

Analysis records the declared language, detected Chinese variant, coverage, and compatibility of existing translations. Both targets share the release evidence in `context/game-info.json` and `context/script-analysis.json`.

| Mode | What it does |
| --- | --- |
| `auto` | Exports a compatible target localization when available, tries converting the other Chinese variant next, then falls back to generation |
| `export` | Packages a compatible target localization verbatim |
| `convert` | Converts a compatible localization from the other Chinese variant with OpenCC while preserving Ren'Py syntax, IDs, and placeholders |
| `generate` | Reuses compatible translations and requires reviewed input for missing or changed text |

Export and conversion run locally without AI or a translation review. For generation, a human or agent supplies the reviewed translations and the CLI builds the patch.

### Resume a translation that needs review

1. Run `python -m scripts.workspace handoff ExampleGame --target-language zh-CN` to inspect the saved checkpoint and get context for the next batch. Use `--file`, `--start`, and `--end` to focus on a particular script range.
2. Review dialogue and strings by scene, including branches, replays, menus, speaker labels, prompts, and screen text. Save reviewed entries in `games/ExampleGame/translation/review.zh-cn.json`. Keep the current `sourceFingerprint` from `context/game-info.json`, record where review stopped, and track unresolved coverage. See the [review example](templates/data/translation/review.example.json) and [review instructions](.agents/skills/game-translation/references/review.md).
3. Generate and validate the target. To import a separate batch, pass `--translation-review PATH` to `translate`.

   ```powershell
   python -m scripts.workspace translate ExampleGame --version 1.0 --target-language zh-CN --mode generate
   python -m scripts.workspace validate ExampleGame translation --target-language zh-CN
   ```

4. Check the target's coverage in `progress.json` and continue with the next uncovered scene. Keep the patch marked partial while coverage or source evidence is incomplete.

### Find and test the patch

| Target | Patch ZIP under the game directory | Default Ren'Py language folder |
| --- | --- | --- |
| Simplified Chinese | `translation/zh-cn.zip` | `game/tl/schinese/` |
| Traditional Chinese | `translation/zh-tw.zip` | `game/tl/tchinese/` |

Both variants can coexist. Each target has its own patch manifest, review, glossary, and patch README. An exported or supplemented localization may retain its existing Ren'Py language ID. The patch README lists the files and destination to use when testing a backed-up playable copy. To remove a test patch, remove the listed files and their matching `.rpyc` caches, if present.

Generated scripts live under `translation/game/tl/`. Correct reviewed text in `review.<target>.json` and regenerate with `translate`. To customize the generated patch README, use the [README template](templates/documentation/translation-readme.md) and [metadata example](templates/data/translation/readme.example.json). Save game-specific metadata as `translation/readme.<lang>.json` with the current source fingerprint, then rebuild.

## Configuration

[`config.json`](config.json) supplies the workspace defaults. CLI flags override them for one invocation. Source language, patch target, and the language of generated documentation are independent.

| Setting | CLI override | Values and built-in default |
| --- | --- | --- |
| `analysis.sourceLanguage` | `--source-language` | `en` (default), `zh-CN`, `zh-TW` |
| `translation.targetLanguage` | `--target-language` | `zh-CN` (default), `zh-TW` |
| `translation.mode` | `--mode` | `auto` (default), `export`, `convert`, `generate` |
| `handoff.examples` | `--examples` | `5` by default, `0` to omit examples |
| `language.preferred`, `language.fallback` | | `en`, `zh-CN`, or `zh-TW`. The fallback defaults to `en`. This repository prefers `zh-CN`. |
| `translationFilename` | | A fixed `.rpy` filename or a template. The default is `{game}_{language}.rpy`. Existing patches use the path recorded in their manifest. |

See the [configuration example](templates/data/config.example.json) and [schema](schemas/config.schema.json).

## Verification

Read `progress.json` for the selected release and per-target workflow status, and `validation.json` for static checks and findings. The workspace renders both as Markdown reports. Completion requires current passing validation for the required stages. Pending or stale checks keep the target open.

The workspace reads Ren'Py source and standard RPA-3.0 archives and can statically decompile standard RPYC2 scripts. For unsupported compiled formats, supply a trusted readable export under `context/source-exports/<version>/` in the game directory, preserving paths relative to the release's `game/` directory. Pass that game-relative directory with `--source-export`.

Static checks cover the evidence and patch artifacts they can parse. Dynamic screens, complex dialogue, route interpretation, and translation quality can require semantic review. Verify language selection and runtime behavior separately in a playable copy. See the [Ren'Py translation documentation](https://www.renpy.org/doc/html/translation.html).

If a test patch was confirmed installed in a release used for discovery, record the exact script paths in its game-level `source-exclusions.json`, keyed by the release folder relative to `original/`. Each path is relative to that release's `game/` directory. Use the reason `installed-translation-patch`. A listed `.rpy` also excludes its matching `.rpyc`. See the [exclusion example](templates/data/source-exclusions.example.json) and [schema](schemas/source-exclusions.schema.json).

## Repository guide

| Path | Contents |
| --- | --- |
| `games/` | Private releases, evidence, reviews, generated patches, and backups |
| [scripts/](scripts/) | Workspace CLI, source analysis, patch generation, and validation |
| [templates/](templates/) and [schemas/](schemas/) | Output templates, examples, and JSON schemas |
| [guidelines/](guidelines/) | Localization and catalogue maintenance guidance |
| [website/](website/) and [.github/prepare_pages.py](.github/prepare_pages.py) | Public catalogue and the script that stages its Pages files |
| [tests/](tests/) | Workspace and catalogue tests with synthetic fixtures |

### Backups and restoration

Protected outputs are backed up under each game's `backups/` directory. To restore a file, match its version, language, and original path to the snapshot's `manifest.json`. Verify the saved file with `Get-FileHash -Algorithm SHA256 PATH`, preserve the current copy if needed, then restore and validate the matching scope. Legacy snapshots without manifests require manual content and version checks.

### Tests

Run the workspace tests with `python -m unittest discover -s tests` and the catalogue tests with `node --test tests/catalogue.test.mjs` (Node.js 22 or newer).
