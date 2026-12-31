# Ren'Py 工作区

[English](README.md) · 简体中文 · [繁體中文](README.zh-tw.md)

在本地分析 Ren'Py 视觉小说、检查游戏已有的本地化、制作经过审核的简体中文补丁。

[在 GitHub Pages 查看公开补丁目录](https://wesleywmg2609.github.io/renpy-workspace/)

## 目录

- [快速入门](#快速入门)
  - [使用 AI 助手快速开始](#使用-ai-助手快速开始)
  - [工作流程技能](#工作流程技能)
- [翻译](#翻译)
  - [本地化与补丁](#本地化与补丁)
  - [分批继续大型游戏的翻译](#分批继续大型游戏的翻译)
  - [预览与共享样式](#预览与共享样式)
- [命令行参考](#命令行参考)
  - [可选的命令行配置](#可选的命令行配置)
  - [输出语言和文件路径](#输出语言和文件路径)
  - [独立命令](#独立命令)
  - [审核输入](#审核输入)
- [项目参考](#项目参考)
  - [仓库结构](#仓库结构)
  - [备份与恢复](#备份与恢复)
  - [验证](#验证)
  - [验证范围与限制](#验证范围与限制)

## 快速入门

### 使用 AI 助手快速开始

1. 使用 `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"` 导入本地 ZIP 或解压目录。也可以手动将完整的解压版本放到 `games/ExampleGame/original/`，保留 `game/`、引擎和启动文件。
2. 导入命令在 `original/` 下以版本号命名目录，例如 `games/ExampleGame/original/1.0/`。已有版本仍可按原目录名选择。

   ```text
   games/
   └── ExampleGame/
       └── original/
           └── 1.0/
               ├── game/
               ├── renpy/
               └── ExampleGame.exe
   ```

3. 在 AI 助手中打开工作区并发送「处理 ExampleGame」。使用 `games/` 下的实际目录名，有多个版本时请注明版本。

将新旧版本并列放在同一个 `original/` 目录下。工作流程会按需创建输出目录。

### 工作流程技能

工作流程说明位于 `.agents/skills/`。如 AI 助手支持技能选择器或 `$` 开头的技能调用，可使用下表中的示例。也可以用普通语言描述任务，并请助手读取对应的 `SKILL.md`。

| 技能 | 调用示例 | 用途 |
|---|---|---|
| `game-import` | `$game-import PATH` | 导入一个本地版本 |
| `game-analysis` | `$game-analysis ExampleGame` | 盘点本地源文件，检查本地化并审查证据 |
| `game-translation` | `$game-translation ExampleGame` | 复用合适的本地化，或制作经过审核的补丁 |
| `game-validate` | `$game-validate ExampleGame translation` | 验证指定类别的现有输出 |
| `game-process` | `$game-process ExampleGame` | 执行分析、决定如何处理翻译、生成补丁并验证 |
| `game-update` | `$game-update ExampleGame` | 比较所选版本并更新受影响的输出 |

分析只收集静态证据并检查已有本地化。翻译可独立运行，优先使用兼容证据，仅在缺失或过期时补齐分析。明确要求端到端处理时才运行完整流程。翻译前置条件无法满足时，完整流程会暂停。验证可独立检查已有产物。

## 翻译

### 本地化与补丁

检测会检查所有可用 `tl/` 本地化中实际译出的对话和字符串对，记录语言声明、识别出的中文变体（`zh-CN` / `zh-TW`）、覆盖率和兼容性，并保持 `context/game-info.json` 与 `context/script-analysis.json` 完全独立于翻译目标语言和模式。

翻译支持简体中文（`--target-language zh-CN`，默认）和繁体中文（`zh-TW`）以及四种模式（`--mode`）：
- `auto`（默认）：优先导出目标语言的现有兼容本地化；其次用 OpenCC（`tw2sp` / `s2twp`）转换另一中文变体；否则使用 `generate`。
- `export`（严格）：将目标语言的现有本地化原样打包为独立补丁和 ZIP，无需 AI 或审校 JSON。
- `convert`（严格）：本地通过 OpenCC 转换另一中文变体，同时保留 Ren'Py 语法、翻译 ID、原文、变量、标签与占位符。
- `generate`（严格）：复用目标语言的兼容现有译文和已保存的 `translation/review.<target>.json`，仅对缺失或变更内容要求审校译文。

简体中文和繁体中文的清单、进度、审校、术语表、说明文档以及分发用 ZIP（`translation/zh-cn.zip`、`translation/zh-tw.zip`）可共存互不覆盖。在兼容的语言菜单中，`schinese` 显示为「简体中文」，`tchinese` 显示为「繁體中文」，菜单标签独立于文档显示语言设置。

生成的补丁位于工作区内各游戏的 `translation/game/tl/` 中。安装前请阅读对应语言的说明文件。先备份一份可运行的游戏副本，再手动将生成的补丁文件复制到该副本 `game/tl/` 下对应的语言目录。移除时，删除说明文件列出的已安装补丁文件及对应的 `.rpyc` 缓存（如有）。请在可运行副本中确认语言选择和补丁效果。

### 分批继续大型游戏的翻译

大型 Ren'Py 游戏的完整翻译可能需要分多次完成。在 Codex 中，可以先用 `$game-translation ExampleGame` 开始翻译，之后再请求继续同一游戏、同一版本的翻译。

1. 按场景或章节分批审核。覆盖不同分支、回放、菜单、说话者名称、提示及可编辑的画面叠加文字。
2. 使用共享模板 `templates/data/translation/review.example.json`，将已审校条目保存到游戏的 `translation/review.zh-cn.json`。保留 `sourceFingerprint`，记录审校停在何处，以及哪些条目尚待确认。
3. 每批结束后，运行 `python -m scripts.workspace translate ExampleGame --version 1.0`，再运行 `python -m scripts.workspace validate ExampleGame translation`。工作区会自动读取兼容的检查点。使用 `--translation-review PATH` 导入单独保存的审校批次。在 `progress.json` 的目标语言区段查看覆盖情况。
4. 从下一个尚未覆盖的片段继续。仍有覆盖缺口或原文有待核实的条目时，将补丁标为部分完成。静态验证用于检查生成的补丁。完整覆盖还需要审核所选版本的对话及其他可翻译字符串。

简体中文补丁使用 `translation/patch-manifest.zh-cn.json`。术语存入与译文语言对应的 `context/glossary.<lang>.json`。同一版本的各语言共用 `context/game-info.json` 和 `context/script-analysis.json`。

## 命令行参考

### 可选的命令行配置

如需自己运行命令，请使用 Python 3.12 或更新版本，并在仓库根目录安装依赖。

    python -m pip install -r requirements.txt

可以使用现有的 Python 环境，也可以创建虚拟环境来隔离依赖。在 Windows 上，可在 PowerShell 中运行以下命令。

    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m unittest discover -s tests -v

使用虚拟环境时，请先激活它，或用该环境的 Python 可执行文件运行以下命令。

    python -m scripts.workspace list
    python -m scripts.workspace versions ExampleGame
    python -m scripts.workspace analysis ExampleGame --version 1.0
    python -m scripts.workspace process ExampleGame --version 1.0
    python -m scripts.workspace status ExampleGame

`--version` 接受检测到的版本号，也接受相对于 `original/` 的准确路径。若有多个版本匹配，请根据 `versions` 命令的输出选择具体路径。若某个版本的原文语言与工作区默认值不同，可用 `--source-language` 覆盖。

### 工作区配置

命令行读取工作区源代码旁的 `config.json`，在其他目录调用时也使用同一份配置。显式参数只覆盖本次命令的配置值，缺少配置文件或配置项时使用内置默认值。旧配置无需迁移，命令也不会改写配置文件。通过子命令的 `--help` 可以查看当前默认值。

| 配置项 | 覆盖参数 | 支持的值 | 内置默认值 |
|---|---|---|---|
| `analysis.sourceLanguage` | `--source-language` | `en`、`zh-CN`、`zh-TW` | `en` |
| `translation.targetLanguage` | `--target-language` | `zh-CN`、`zh-TW` | `zh-CN` |
| `translation.mode` | `--mode` | `auto`、`export`、`convert`、`generate` | `auto` |
| `handoff.examples` | `--examples` | 非负整数，`0` 表示省略示例 | `5` |

原文语言适用于 `analysis`、`translate`、`process` 和 `update`。翻译目标适用于 `translate`、`process`、`update`、`handoff`、`status` 和翻译验证。翻译模式适用于 `translate`、`process` 和 `update`。`analysis` 独立于翻译设置。游戏、版本、路径、行范围、验证范围及单次操作的开关仍由命令行指定。

参见[配置示例](templates/data/config.example.json)和[配置架构](schemas/config.schema.json)。

### 输出语言和文件路径

在 `config.json` 中将 `language.preferred` 设为 `en` 或 `eng`（英语）、`zh-CN`（简体中文）或 `zh-TW`（繁体中文）。首选语言未设置或不受支持时，工作区使用 `language.fallback`。备用语言默认为 `en`，且必须是受支持的语言。未设置 `language` 时，工作区仍会读取旧版 `outputLanguage`。文档语言代码不区分大小写。

```json
{
  "language": {
    "preferred": "zh-TW",
    "fallback": "en"
  }
}
```

`translationFilename` 用于设置新补丁的文件名。可以使用固定的 `.rpy` 文件名，也可以在模板中用 `{game}` 表示游戏名称，用 `{language}` 表示 Ren'Py 语言 ID。默认值为 `{game}_{language}.rpy`。重新生成已有补丁时，工作区使用补丁清单中保存的路径。

此设置控制报告和术语表的语言。游戏原文语言和简体中文补丁的目标语言分别确定。文件名中的语言后缀使用小写。

### 进度与验证

每个游戏的根目录包含四个跟踪文件。

| 文件 | 内容 |
|---|---|
| `progress.json` | 发行版本、共享分析进度以及各目标语言的翻译进度 |
| `validation.json` | 共享分析验证、各目标语言的静态检查、结果和文件指纹 |
| `progress.md` | 自动生成的处理进度与总体状态 |
| `validation.md` | 自动生成的静态验证报告 |

Markdown 使用配置中的文档语言。分析、翻译和验证会重新生成两个报告，并根据需要迁移旧记录。迁移会在移除旧文件前核实备份。无法确认指纹的历史报告作为存档保留。

总体状态按目标语言推导。失败优先于阻塞，各阶段完成且验证结果仍有效时才显示完成。待验证或已过期的结果会使流程保持未完成。通过的检查仍可包含非阻断性警告。


### 独立命令

    python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip"
    python -m scripts.workspace translate ExampleGame --version 1.0 --translation-review PATH
    python -m scripts.workspace validate ExampleGame analysis
    python -m scripts.workspace validate ExampleGame translation
    python -m scripts.workspace validate ExampleGame
    python -m scripts.workspace compare ExampleGame --version 1.1
    python -m scripts.workspace update ExampleGame --version 1.1

仅更新某项产物时，先比较版本，再把新版号传给对应的独立命令。显式运行 `update` 会执行完整流程并生成变更日志。

验证检查指定类别的输出和指纹。`status` 和 `handoff` 只读取记录。`process` 因缺少翻译审校结果而阻塞时，通过 `handoff` 准备批次，再运行 `translate` 和 `validate`，即可更新总体状态。更新版本时，历史记录保存在游戏的 `backups/` 目录。

### 审核输入

命令行工具负责规则明确的处理。语义审核和翻译由 AI 助手或人工提供。分析完成后，从 `context/game-info.json` 获取当前 `sourceFingerprint`，从 `context/script-analysis.json` 获取脚本引用、稳定 ID 和原文。按文件、场景或 ID 查询相关证据。根据源文件引用，只读取 `context/extracted-scripts/` 中快照的相关行。

审核输入应保存在游戏目录下并保持私有。工具检查指纹及语言，以避免应用过期的本地化审核。工作区会保留同一语言及指纹下已接受的审核批次。

| 参数 | 所需字段与内容 |
|---|---|
| `--translation-review` | `sourceFingerprint`、以完整原文为键的 `strings`，以及包含 `id`、原始说话者与文本对、按同样顺序排列的译文的对话记录。可使用原文显式声明的 ID 或 `script-analysis.json` 中从匹配的编译脚本核实的 `compiledId`。其他 ID 需要提供可读翻译模板中的 `templateSource` 和对应对话的来源引用。 |

使用 `routes` 定义角色筛选。对于会增加角色好感，或开启、维持、关闭多人关系分支的选项，在 `recommendations` 中关联所有受影响的角色。共用同一个选项 ID，并引用相关脚本行。问答、面试和小游戏得分记录在 `consequences` 中。

以下示例展示一条对话翻译记录。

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

## 项目参考

### 仓库结构

| 路径 | 内容 |
|---|---|
| `.agents/skills/` | 供 AI 助手使用的七项工作流程技能 |
| `AGENTS.md` 和 `config.json` | 工作规则、命令行默认值和输出设置 |
| `assets/` | 共享样式表和脚本 |
| `scripts/` | 命令行工具、源文件查找与提取、解析、本地化、架构验证和流程协调 |
| `templates/` 和 `schemas/` | 渲染模板、数据示例和带版本的架构 |
| `website/` | 静态公开补丁目录和 Drive 配置 |
| `.github/` | Pages 部署工作流及公开文件打包脚本 |
| `guidelines/` | 简体中文本地化规范 |
| `tests/fixtures/` | 用于测试的示例 Ren'Py 源文件和本地化 |
| `games/` | 保存游戏版本、生成产物和私有备份 |

Git 会忽略具体游戏的文件。加入忽略规则前已跟踪的文件仍会继续跟踪。请单独备份游戏目录、私有审核输入和生成文件。

#### 模板结构

工作区配置示例是 `templates/data/config.example.json`。游戏产物的数据示例位于 `templates/data/context/` 和 `templates/data/translation/`，按去除语言后缀的产物名称命名。文档和补丁模板位于 `templates/documentation/` 和 `templates/translation/`。

使用 Node.js 22 或更新版本运行 `node --test tests/catalogue.test.mjs`。Python 测试也检查示例架构、导入及部署文件隔离。

### 备份与恢复

受保护的产物按文件备份到游戏的 `backups/` 目录。新快照使用 UTC 时间命名，例如 `20261201-143000`。同一秒内的备份会依次加上 `-000001`、`-000002` 等后缀，按名称即可排序。备份保留文件在游戏目录内的原始相对路径。

每个快照的 `manifest.json` 记录创建时间、游戏名称、可识别的备份版本、语言和发起操作，并在 `files` 中记录原始路径及对应的 SHA-256。相对路径和内容相同的已验证副本会被复用。如果无法创建或验证所需的备份，受保护的文件会留在原处。

恢复前先暂停该游戏的工作流程，按路径、版本及语言找到快照。在 PowerShell 中对备份文件运行 `Get-FileHash -Algorithm SHA256 PATH`，并与清单中的哈希比较。保留仍需使用的当前文件，再把备份复制到清单列出的游戏内相对路径。配套产物应使用相同版本和来源指纹，恢复后运行对应的验证命令。

原有哈希命名的备份无需迁移。这类备份没有清单，恢复前应人工核对版本和内容。历史备份由用户管理。删除历史备份不会影响当前产物，下次需要备份时会自动重建目录。Git 和 Pages 均排除游戏备份。

### 验证

运行 `python -m unittest discover -s tests` 执行工作区测试。

### 验证范围与限制

#### 发行版本的源文件排除规则

如需排除某个文件，在游戏根目录的 `source-exclusions.json` 中记录。使用相对于 `original/` 的发行版本路径作为键，并填写相对于该版本 `game/` 目录的准确文件路径和原因。只有确认补丁已复制到原版中进行测试时，才使用 `installed-translation-patch`。排除 `.rpy` 时，工作区也会排除对应的 `.rpyc`。可指定 `.rpy`、`.rpyc` 和 `.rpa` 的准确路径。排除归档文件时会跳过整个归档。官方本地化默认纳入分析。

只读命令仍识别旧版 `test-patches.json`。分析、翻译工作流、验证和反编译会自动迁移所选游戏的旧配置。工具会合并条目并核实备份和新配置，然后移除旧文件。参见[配置架构](schemas/source-exclusions.schema.json)和[示例](templates/data/source-exclusions.example.json)。

#### 静态验证

解析器支持可读的 Ren'Py 源文件和标准 RPA-3.0 归档中可读的脚本。仅有编译后的 RPYC 文件、加密或未知格式、动态 Python 逻辑、复杂菜单和界面，以及某些包含非字面量的 Ren'Py 语句，需要可信的源文件导出或人工核查。对于只有编译文件的版本，请将可信的可读导出放在游戏的 `context/source-exports/` 下，并保留相对于 Ren'Py 游戏目录的路径结构，然后传入 `--source-export context/source-exports/VERSION`。工作区会一起检查导出文件和原始文件并计算指纹。请将提取的源文件和审核记录保持私有。归档读取器只读取脚本，命令行工具无需启动 Ren'Py 运行时。

静态选项、字面量条件、直接效果和具名的控制流可作为证据。章节划分、角色关系、复杂路线逻辑及需要结合上下文的翻译仍需语义审核。补丁生成器支持已识别的原文字符串、带有经过核实的显式 ID 的简单对话，以及 ID 和措辞均与可信的可读翻译模板一致的连续简单对话。复杂或未经核实的对话块需要可信的翻译模板和人工审核。初始配置时未处理或运行任何实际游戏。

有关引擎中的对话与字符串翻译机制，请参阅 [Ren'Py 翻译文档](https://www.renpy.org/doc/html/translation.html)。
