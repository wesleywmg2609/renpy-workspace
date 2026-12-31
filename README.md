# Ren'Py Workspace

English · [简体中文](README.zh-cn.md) · [繁體中文](README.zh-tw.md)

Analyze local Ren'Py releases, detect localizations, and build Chinese patches (`zh-CN` or `zh-TW`).

[Browse published patches](https://wesleywmg2609.github.io/renpy-workspace/)

[Quick start](#quick-start) · [CLI reference](#cli-reference) · [Translation](#translation) · [Configuration](#configuration) · [Verification](#verification) · [Repository guide](#repository-guide)

## Quick start

Import a local ZIP or extracted release into `games/<GameName>/original/<version>/`. Keep the imported files read-only. Analysis reads the files without running the game or its scripts.

<details>
<summary><strong>With an AI agent</strong></summary>

<br>

Open this repository in your AI agent. Use `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"`, then `$game-process ExampleGame`. If there are multiple releases, specify the version or release folder.

| Skill | Use it to |
| --- | --- |
| [game-import](.agents/skills/game-import/SKILL.md) | Import a local release |
| [game-analysis](.agents/skills/game-analysis/SKILL.md) | Inspect source and existing localizations |
| [game-translation](.agents/skills/game-translation/SKILL.md) | Build or resume a patch |
| [game-validate](.agents/skills/game-validate/SKILL.md) | Check existing outputs |
| [game-process](.agents/skills/game-process/SKILL.md) | Run analysis, translation, and validation |
| [game-update](.agents/skills/game-update/SKILL.md) | Compare a new release and refresh affected outputs |

</details>

<details>
<summary><strong>From the command line</strong></summary>

<br>

From the repository root, run these commands with Python 3.12 or newer. Substitute your own path, game name, and version.

```powershell
python -m pip install -r requirements.txt
python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip" --name ExampleGame
python -m scripts.workspace process ExampleGame --version 1.0
```

Use `python -m scripts.workspace versions ExampleGame` to list releases. If several share a version, pass the folder path relative to `original/` as `--version`. See the [release import guidelines](guidelines/release-import.md) for manual imports.

</details>

## CLI reference

Run commands from the repo root. Expand a command for examples and options. Use `python -m scripts.workspace COMMAND --help` to see your configured defaults.

<details>
<summary><code>import</code> · Import a local ZIP or extracted release</summary>

<br>

**Example**

```powershell
python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip" --name ExampleGame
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
<summary><code>migrate</code> · Migrate a legacy release to a version-named folder</summary>

<br>

**Example**

```powershell
python -m scripts.workspace migrate ExampleGame
python -m scripts.workspace migrate ExampleGame ExampleGame-1.0-pc 1.0
```

Supply the exact release path and confirmed version when the game has multiple releases or the version cannot be inferred. See the [release import guidelines](guidelines/release-import.md).

**Syntax and options**

```text
usage: workspace.py migrate [-h] game [release] [version]

positional arguments:
  game        Game directory name directly under games/.
  release     Exact release folder path relative to original/.
  version     Version to use as the new folder name.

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
                              [--zip | --no-zip]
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
  --zip, --no-zip       Manage the patch ZIP. Use --no-zip for a user-managed archive.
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
                           [--zip | --no-zip]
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
  --zip, --no-zip       Manage the patch ZIP. Use --no-zip for a user-managed archive.
```

</details>

## Translation

Both targets share the source and localization evidence in `context/game-info.json` and `context/script-analysis.json`.

| Mode | What it does |
| --- | --- |
| `auto` | Exports, converts, or generates, in that order |
| `export` | Packages an existing compatible localization as is |
| `convert` | Uses OpenCC to convert the other Chinese variant while preserving Ren'Py syntax, IDs, and placeholders |
| `generate` | Reuses existing translations and requires review for missing or changed text |

Export and conversion run locally without AI or review. For generation, a person or agent supplies reviewed translations.

<details>
<summary><strong>Resume a translation that needs review</strong></summary>

<br>

1. Run `python -m scripts.workspace handoff ExampleGame --target-language zh-CN` to resume review. Use `--file`, `--start`, and `--end` to narrow the batch.
2. Review dialogue and strings by scene. Save entries, the current `sourceFingerprint`, and review progress in `games/ExampleGame/translation/review.zh-cn.json`. See the [review example](templates/data/translation/review.example.json) and [review instructions](.agents/skills/game-translation/references/review.md).
3. Build and validate the patch. To import a separate review batch, pass `--translation-review PATH` to `translate`.

   ```powershell
   python -m scripts.workspace translate ExampleGame --version 1.0 --target-language zh-CN --mode generate
   python -m scripts.workspace validate ExampleGame translation --target-language zh-CN
   ```

4. Check coverage in `progress.json`. Keep the patch partial until coverage and source evidence are complete.

</details>

<details>
<summary><strong>Find and test the patch</strong></summary>

<br>

| Target | Patch ZIP under the game directory | Default Ren'Py language folder |
| --- | --- | --- |
| Simplified Chinese | `translation/zh-cn.zip` | `game/tl/schinese/` |
| Traditional Chinese | `translation/zh-tw.zip` | `game/tl/tchinese/` |

Both variants can coexist and may keep an existing Ren'Py language ID. Follow the patch README to test in a backed-up playable copy. To uninstall, remove the listed files and their matching `.rpyc` caches.

Edit `review.<target>.json` and rerun `translate` to update the generated scripts. For a custom patch README, save `translation/readme.<lang>.json` with the current source fingerprint and rebuild. See the [template](templates/documentation/translation-readme.md) and [metadata example](templates/data/translation/readme.example.json).

</details>

## Configuration

[`config.json`](config.json) sets defaults. CLI flags override them for one run. Source, target, and documentation languages are independent.

| Setting | CLI override | Values and built-in default |
| --- | --- | --- |
| `analysis.sourceLanguage` | `--source-language` | `en` (default), `zh-CN`, `zh-TW` |
| `translation.targetLanguage` | `--target-language` | `zh-CN` (default), `zh-TW` |
| `translation.mode` | `--mode` | `auto` (default), `export`, `convert`, `generate` |
| `handoff.examples` | `--examples` | `5` by default, `0` to omit examples |
| `language.preferred`, `language.fallback` | | `en`, `zh-CN`, or `zh-TW`. This workspace prefers `zh-CN` and falls back to `en`. |
| `translationFilename` | | Fixed filename or template. Default is `{game}_{language}.rpy`. Existing patches reuse the manifest path. |

See the [configuration example](templates/data/config.example.json) and [schema](schemas/config.schema.json).

## Verification

Check `progress.json` for release and target status and `validation.json` for static results. All required checks must pass on current artifacts.

Analysis reads Ren'Py source and RPA-3.0 archives and can decompile standard RPYC2 scripts. For unsupported formats, pass `--source-export context/source-exports/<version>` with trusted source files laid out like the release's `game/` directory.

Review translation quality, routes, and dynamic text separately. Test language selection and runtime behavior in a playable copy. See the [Ren'Py translation documentation](https://www.renpy.org/doc/html/translation.html).

If a test patch was installed in the analyzed release, record each script in `source-exclusions.json` with reason `installed-translation-patch`. Key the entry by the release folder relative to `original/` and list paths relative to `game/`. A listed `.rpy` also excludes its matching `.rpyc`. See the [example](templates/data/source-exclusions.example.json) and [schema](schemas/source-exclusions.schema.json).

## Repository guide

| Path | Contents |
| --- | --- |
| `games/` | Private releases, workflow outputs, and backups |
| [scripts/](scripts/) | CLI and workflow code |
| [templates/](templates/) and [schemas/](schemas/) | Templates, examples, and schemas |
| [guidelines/](guidelines/) | Localization and catalogue guides |
| [website/](website/) and [.github/prepare_pages.py](.github/prepare_pages.py) | Public catalogue and Pages packaging |
| [tests/](tests/) | Workspace and catalogue tests |

<a name="backups-and-restoration"></a>
<details>
<summary><strong>Backups and restoration</strong></summary>

<br>

Find the snapshot under the game's `backups/` directory. Match the version, language, and original path in `manifest.json`. Verify the SHA-256 with `Get-FileHash -Algorithm SHA256 PATH`, preserve the current copy if needed, then restore and validate. For legacy snapshots, verify the content and version manually.

</details>

<details>
<summary><strong>Tests</strong></summary>

<br>

- Workspace tests use `python -m unittest discover -s tests`.
- Catalogue tests use `node --test tests/catalogue.test.mjs` (Node.js 22+).

</details>
