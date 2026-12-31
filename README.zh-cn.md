# Ren'Py 工作区

[English](README.md) · 简体中文 · [繁體中文](README.zh-tw.md)

分析本地 Ren'Py 版本，检测已有本地化，并制作简体中文（`zh-CN`）或繁体中文（`zh-TW`）补丁。

[浏览已发布的补丁](https://wesleywmg2609.github.io/renpy-workspace/)

[快速入门](#快速入门) · [命令行参考](#命令行参考) · [翻译](#翻译) · [配置](#配置) · [验证](#验证) · [仓库指南](#仓库指南)

## 快速入门

将本地 ZIP 或已解压的版本导入 `games/<GameName>/original/<version>/`。导入后保持文件只读。分析只读取文件，不运行游戏或脚本。

<details>
<summary><strong>使用 AI 助手</strong></summary>

<br>

在 AI 助手中打开此仓库。先使用 `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"`，再使用 `$game-process ExampleGame`。如果有多个版本，请指定版本号或版本目录。

| 技能 | 用途 |
| --- | --- |
| [game-import](.agents/skills/game-import/SKILL.md) | 导入本地版本 |
| [game-analysis](.agents/skills/game-analysis/SKILL.md) | 检查源文件和已有本地化 |
| [game-translation](.agents/skills/game-translation/SKILL.md) | 制作或继续制作补丁 |
| [game-validate](.agents/skills/game-validate/SKILL.md) | 验证现有产物 |
| [game-process](.agents/skills/game-process/SKILL.md) | 执行分析、翻译和验证 |
| [game-update](.agents/skills/game-update/SKILL.md) | 比较新版本并更新受影响的产物 |

</details>

<details>
<summary><strong>使用命令行</strong></summary>

<br>

在仓库根目录使用 Python 3.12 或更高版本运行以下命令。将示例中的路径、游戏名和版本替换为实际值。

```powershell
python -m pip install -r requirements.txt
python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip" --name ExampleGame
python -m scripts.workspace process ExampleGame --version 1.0
```

用 `python -m scripts.workspace versions ExampleGame` 列出版本。若版本号重复，请将相对于 `original/` 的目录路径传给 `--version`。手动导入请参阅[版本导入指南](guidelines/release-import.md)。

</details>

## 命令行参考

在仓库根目录运行命令。展开命令可查看示例和选项。运行 `python -m scripts.workspace COMMAND --help` 可查看当前配置的默认值。

<details>
<summary><code>import</code> · 导入本地 ZIP 或已解压的版本</summary>

<br>

**示例**

```powershell
python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip" --name ExampleGame
```

**语法和选项**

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
<summary><code>list</code> · 列出工作区中的游戏目录</summary>

<br>

**示例**

```powershell
python -m scripts.workspace list
```

**语法和选项**

```text
usage: workspace.py list [-h]

options:
  -h, --help  show this help message and exit
```

</details>

<details>
<summary><code>versions</code> · 列出游戏的本地版本</summary>

<br>

**示例**

```powershell
python -m scripts.workspace versions ExampleGame
```

**语法和选项**

```text
usage: workspace.py versions [-h] game

positional arguments:
  game        Game directory name directly under games/.

options:
  -h, --help  show this help message and exit
```

</details>

<details>
<summary><code>migrate</code> · 将旧版发行目录迁移到以版本号命名的目录</summary>

<br>

**示例**

```powershell
python -m scripts.workspace migrate ExampleGame
python -m scripts.workspace migrate ExampleGame ExampleGame-1.0-pc 1.0
```

如果游戏有多个发行版本，或无法推断版本号，请提供确切的发行目录路径和已确认的版本号。参见[发行版本导入指南](guidelines/release-import.md)。

**语法和选项**

```text
usage: workspace.py migrate [-h] game [release] [version]

positional arguments:
  game        games/ 下的游戏目录名。
  release     相对于 original/ 的确切发行目录路径。
  version     用作新目录名称的版本号。

options:
  -h, --help  显示此帮助信息并退出
```

</details>

<details>
<summary><code>analysis</code> · 分析源文件并检测已有本地化</summary>

<br>

**示例**

```powershell
python -m scripts.workspace analysis ExampleGame --version 1.0
```

**语法和选项**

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
<summary><code>decompile</code> · 从受支持的 RPYC2 脚本提取可读源码</summary>

<br>

**示例**

```powershell
python -m scripts.workspace decompile ExampleGame --version 1.0
```

**语法和选项**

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
<summary><code>process</code> · 一次完成分析、翻译和验证</summary>

<br>

**示例**

```powershell
python -m scripts.workspace process ExampleGame --version 1.0
```

**语法和选项**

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
<summary><code>translate</code> · 为指定目标语言制作或继续制作补丁</summary>

<br>

**示例**

```powershell
python -m scripts.workspace translate ExampleGame --version 1.0 --target-language zh-TW
```

**语法和选项**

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
  --zip, --no-zip       管理补丁 ZIP。自行维护压缩包时使用 --no-zip。
```

</details>

<details>
<summary><code>handoff</code> · 查看翻译进度和上下文，继续审核</summary>

<br>

**示例**

```powershell
python -m scripts.workspace handoff ExampleGame --target-language zh-TW
```

**语法和选项**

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
<summary><code>validate</code> · 验证现有分析或翻译产物</summary>

<br>

**示例**

```powershell
python -m scripts.workspace validate ExampleGame translation --target-language zh-TW
```

**语法和选项**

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
<summary><code>status</code> · 查看指定目标语言的工作进度</summary>

<br>

**示例**

```powershell
python -m scripts.workspace status ExampleGame --target-language zh-TW
```

**语法和选项**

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
<summary><code>compare</code> · 将待比较的版本与已记录的源文件清单对比</summary>

<br>

**示例**

```powershell
python -m scripts.workspace compare ExampleGame --version 1.1
```

**语法和选项**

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
<summary><code>update</code> · 完整更新指定版本并生成变更日志</summary>

<br>

**示例**

```powershell
python -m scripts.workspace update ExampleGame --version 1.1
```

**语法和选项**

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
  --zip, --no-zip       管理补丁 ZIP。自行维护压缩包时使用 --no-zip。
```

</details>

## 翻译

两种目标语言共用 `context/game-info.json` 和 `context/script-analysis.json` 中的源文件与本地化分析结果。

| 模式 | 用途 |
| --- | --- |
| `auto` | 依次尝试导出、转换和生成 |
| `export` | 原样打包已有的兼容本地化 |
| `convert` | 使用 OpenCC 转换另一中文变体，保留 Ren'Py 语法、ID 和占位符 |
| `generate` | 复用已有译文，审核新增或变更的文本 |

导出和转换均在本地运行，无需 AI 或审核。生成模式由人工或 AI 助手提供审核后的译文。

<details>
<summary><strong>继续审核翻译</strong></summary>

<br>

1. 运行 `python -m scripts.workspace handoff ExampleGame --target-language zh-CN` 继续审核。用 `--file`、`--start` 和 `--end` 缩小本批范围。
2. 按场景审核对话和字符串。在 `games/ExampleGame/translation/review.zh-cn.json` 中保存审核条目、当前 `sourceFingerprint` 和审核进度。参阅[审核示例](templates/data/translation/review.example.json)和[审核说明](.agents/skills/game-translation/references/review.md)。
3. 生成并验证补丁。要导入独立的审核批次，请为 `translate` 传入 `--translation-review PATH`。

   ```powershell
   python -m scripts.workspace translate ExampleGame --version 1.0 --target-language zh-CN --mode generate
   python -m scripts.workspace validate ExampleGame translation --target-language zh-CN
   ```

4. 在 `progress.json` 中查看覆盖率。覆盖率和源文件分析结果齐全后，才能将补丁标记为完整。

</details>

<details>
<summary><strong>查找和测试补丁</strong></summary>

<br>

| 目标语言 | 游戏目录下的补丁 ZIP | Ren'Py 默认语言目录 |
| --- | --- | --- |
| 简体中文 | `translation/zh-cn.zip` | `game/tl/schinese/` |
| 繁体中文 | `translation/zh-tw.zip` | `game/tl/tchinese/` |

两种补丁可共存，也可以沿用已有的 Ren'Py 语言 ID。按补丁 README 在已备份的可运行副本中测试。卸载时删除列出的文件及对应的 `.rpyc` 缓存。

编辑 `review.<target>.json` 并重新运行 `translate` 可更新生成的脚本。若要自定义补丁 README，请将当前源文件指纹写入 `translation/readme.<lang>.json` 后重新生成。参阅[模板](templates/documentation/translation-readme.md)和[元数据示例](templates/data/translation/readme.example.json)。

</details>

## 配置

[`config.json`](config.json) 设置默认值。CLI 选项仅覆盖本次运行的配置。源语言、目标语言和文档语言分别设置。

| 设置 | CLI 选项 | 可选值与内置默认值 |
| --- | --- | --- |
| `analysis.sourceLanguage` | `--source-language` | `en`（默认）、`zh-CN`、`zh-TW` |
| `translation.targetLanguage` | `--target-language` | `zh-CN`（默认）、`zh-TW` |
| `translation.mode` | `--mode` | `auto`（默认）、`export`、`convert`、`generate` |
| `handoff.examples` | `--examples` | 默认 `5`，设为 `0` 可省略示例 |
| `language.preferred`、`language.fallback` | | `en`、`zh-CN` 或 `zh-TW`。本工作区优先使用 `zh-CN`，回退到 `en`。 |
| `translationFilename` | | 固定文件名或模板。默认为 `{game}_{language}.rpy`，现有补丁沿用清单中的路径。 |

参阅[配置示例](templates/data/config.example.json)和[架构](schemas/config.schema.json)。

## 验证

在 `progress.json` 中查看版本和各目标语言的状态，在 `validation.json` 中查看静态验证结果。当前产物必须通过所有必需检查。

分析可读取 Ren'Py 源文件和 RPA-3.0 归档，并反编译标准 RPYC2 脚本。对于不受支持的格式，请将可信源码按版本的 `game/` 目录结构放置，并传入 `--source-export context/source-exports/<version>`。

另行审核译文质量、路线和动态文本，并在可运行副本中测试语言选择和运行行为。参阅 [Ren'Py 翻译文档](https://www.renpy.org/doc/html/translation.html)。

如果被分析的版本已安装测试补丁，请在 `source-exclusions.json` 中记录每个脚本，原因填 `installed-translation-patch`。使用相对于 `original/` 的版本目录作为键，脚本路径相对于 `game/`。列出的 `.rpy` 也会排除对应的 `.rpyc`。参阅[示例](templates/data/source-exclusions.example.json)和[架构](schemas/source-exclusions.schema.json)。

## 仓库指南

| 路径 | 内容 |
| --- | --- |
| `games/` | 私有版本、工作流产物和备份 |
| [scripts/](scripts/) | CLI 和工作流代码 |
| [templates/](templates/) 与 [schemas/](schemas/) | 模板、示例和 JSON 架构 |
| [guidelines/](guidelines/) | 本地化和目录站点指南 |
| [website/](website/) 与 [.github/prepare_pages.py](.github/prepare_pages.py) | 公开补丁目录和 Pages 打包 |
| [tests/](tests/) | 工作区和目录站点测试 |

<a name="backups-and-restoration"></a>
<details>
<summary><strong>备份与恢复</strong></summary>

<br>

在游戏的 `backups/` 目录中找到快照，核对 `manifest.json` 中的版本、语言和原始路径。用 `Get-FileHash -Algorithm SHA256 PATH` 校验文件，必要时保留当前副本，再恢复并验证。旧快照需手动核对内容和版本。

</details>

<details>
<summary><strong>测试</strong></summary>

<br>

- 工作区测试使用 `python -m unittest discover -s tests`。
- 目录站点测试使用 `node --test tests/catalogue.test.mjs`（Node.js 22 或更高版本）。

</details>
