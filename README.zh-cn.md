# Ren'Py 工作区

[English](README.md) · 简体中文 · [繁體中文](README.zh-tw.md)

在本地分析 Ren'Py 视觉小说、检查游戏已有的本地化、制作经过审核的简体中文补丁，并生成可离线使用的交互式攻略。

## 目录

- [快速入门](#快速入门)
  - [使用 AI 助手快速开始](#使用-ai-助手快速开始)
  - [工作流程技能](#工作流程技能)
- [翻译与攻略](#翻译与攻略)
  - [本地化与补丁](#本地化与补丁)
  - [分批继续大型游戏的翻译](#分批继续大型游戏的翻译)
  - [预览与共享样式](#预览与共享样式)
- [命令行参考](#命令行参考)
  - [可选的命令行配置](#可选的命令行配置)
  - [输出语言和文件路径](#输出语言和文件路径)
  - [独立命令](#独立命令)
  - [审核输入](#审核输入)
- [项目参考](#项目参考)
  - [公开补丁目录](#公开补丁目录)
  - [仓库结构](#仓库结构)
  - [备份与恢复](#备份与恢复)
  - [验证](#验证)
  - [验证范围与限制](#验证范围与限制)

## 快速入门

### 使用 AI 助手快速开始

1. 使用 `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"` 导入本地 ZIP 或解压目录。也可以手动将完整的解压版本放到 `games/ExampleGame/original/`，保留 `game/`、引擎和启动文件。
2. 每个版本在 `original/` 下使用单独的目录。

   ```text
   games/
   └── ExampleGame/
       └── original/
           └── ExampleGame-1.0-pc/
               ├── game/
               ├── renpy/
               └── ExampleGame.exe
   ```

3. 在 AI 助手中打开此工作区并发送「处理 ExampleGame」。如果只需要攻略，可以发送「为 ExampleGame 生成攻略」。使用 `games/` 下的实际目录名。有多个版本时请注明版本，例如「为 ExampleGame 1.0 生成攻略」。
4. 在浏览器中打开生成的攻略。使用仓库自带的 `config.json` 时，示例输出为 `games/ExampleGame/walkthrough/index.zh-cn.html`。

将新旧版本并列放在同一个 `original/` 目录下。工作流程会按需创建输出目录。

### 工作流程技能

工作流程说明位于 `.agents/skills/`。如 AI 助手支持技能选择器或 `$` 开头的技能调用，可使用下表中的示例。也可以用普通语言描述任务，并请助手读取对应的 `SKILL.md`。

| 技能 | 调用示例 | 用途 |
|---|---|---|
| `game-import` | `$game-import PATH` | 导入一个本地版本 |
| `game-analysis` | `$game-analysis ExampleGame` | 盘点本地源文件，检查本地化并审查证据 |
| `game-translation` | `$game-translation ExampleGame` | 复用合适的本地化，或制作经过审核的补丁 |
| `game-walkthrough` | `$game-walkthrough ExampleGame` | 生成指定语言的离线攻略 |
| `game-validate` | `$game-validate ExampleGame walkthrough` | 验证指定类别的现有输出 |
| `game-process` | `$game-process ExampleGame` | 执行分析、决定如何处理翻译、生成攻略并验证 |
| `game-update` | `$game-update ExampleGame` | 比较所选版本并更新受影响的输出 |

分析只收集静态证据并检查已有本地化。翻译和攻略可独立运行，优先使用兼容证据，仅在缺失或过期时补齐分析。明确要求端到端处理时才运行完整流程。翻译前置条件无法满足时，完整流程会暂停。验证可独立检查已有产物。

## 翻译与攻略

### 本地化与补丁

检测会检查实际译出的对话和字符串对，核对语言声明和文字内容，并报告已识别原文的覆盖情况。如果游戏原文为简体中文，或已有经过核实且完整兼容的简体中文本地化，翻译阶段可以直接使用。已有译文不完整或过时时，补丁只补充缺失的条目。繁体中文、语种不明确、无法访问的条目和潜在冲突会列出供审核。对于完整的繁体中文本地化，可以通过 `--traditional-chinese reuse` 使用现有译文，或通过 `--traditional-chinese generate` 制作简体中文补丁。

独立的简体中文补丁使用 `game/tl/` 下的 `schinese`。在兼容的语言菜单中，`schinese` 显示为「简体中文」，`tchinese` 显示为「繁體中文」。自定义菜单可能需要单独设置标签和字体。补充补丁沿用现有本地化的语言 ID。菜单标签独立于 `outputLanguage`。

生成的补丁位于工作区内各游戏的 `translation/game/tl/` 中。安装前请阅读对应语言的说明文件。先备份一份可运行的游戏副本，再手动将生成的补丁文件复制到该副本 `game/tl/` 下对应的语言目录。移除时，删除说明文件列出的已安装补丁文件及对应的 `.rpyc` 缓存（如有）。请在可运行副本中确认语言选择和补丁效果。

### 分批继续大型游戏的翻译

大型 Ren'Py 游戏的完整翻译可能需要分多次完成。在 Codex 中，可以先用 `$game-translation ExampleGame` 开始翻译，之后再请求继续同一游戏、同一版本的翻译。

1. 按场景或章节分批审核。覆盖不同分支、回放、菜单、说话者名称、提示及可编辑的画面叠加文字。
2. 使用共享模板 `templates/data/translation/review.example.json`，将已审校条目保存到游戏的 `translation/review.zh-cn.json`。保留 `sourceFingerprint`，记录审校停在何处，以及哪些条目尚待确认。
3. 每批结束后，运行 `python -m scripts.workspace translation ExampleGame --version 1.0`，再运行 `python -m scripts.workspace validate ExampleGame translation`。工作区会自动读取兼容的检查点。使用 `--translation-review PATH` 导入单独保存的审校批次。在 `translation/progress.zh-cn.json` 查看覆盖情况。
4. 从下一个尚未覆盖的片段继续。仍有覆盖缺口或原文有待核实的条目时，将补丁标为部分完成。静态验证用于检查生成的补丁。完整覆盖还需要审核所选版本的对话及其他可翻译字符串。

简体中文补丁使用 `translation/patch-manifest.zh-cn.json` 和 `translation/progress.zh-cn.json`。攻略的输出语言独立设置。术语存入与译文语言对应的 `context/glossary.<lang>.json`。同一游戏版本的各语言共用 `context/game-info.json`、`context/script-analysis.json` 和 `context/analysis-progress.json`。

### 预览与共享样式

使用共享模板 `templates/data/walkthrough/review.example.json`，将攻略用的审校备注保存到游戏的 `walkthrough/review.<lang>.json`。攻略命令会自动读取与所选源码及输出语言匹配的备注。使用 `--walkthrough-review PATH` 导入单独保存的备注。

    python -m scripts.workspace preview
    python -m scripts.workspace regenerate ExampleGame
    python -m scripts.workspace regenerate --all

可以在浏览器中直接打开 `templates/walkthrough/` 下的 `preview.en.html`、`preview.zh-cn.html` 或 `preview.zh-tw.html`。游戏攻略的打开方式相同。请将 HTML 文件保留在工作区的原目录，以便正确加载相对路径下的资源。重新生成 HTML 时会读取攻略源 JSON。HTML 嵌入经过安全序列化的数据副本，以支持离线使用。导出进度可以备份记录，并在文件地址、浏览器及兼容的游戏版本之间迁移。

共享样式位于 `assets/css/styles.css`，交互逻辑位于 `assets/js/app.js`。刷新浏览器即可加载兼容的 CSS 和 JavaScript 更新。修改模板时，请更新 `templates/walkthrough/index.html` 和 `templates/VERSION`，并重新生成示例预览和指定游戏的 HTML。界面文案位于 `templates/walkthrough/messages.json`，通用翻译规范位于 `guidelines/localization.md`。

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

`--version` 接受检测到的版本号，也接受相对于 `original/` 的准确路径。若有多个版本匹配，请根据 `versions` 命令的输出选择具体路径。如果已知游戏原文语言，而自动检测无法确认，可通过 `--source-language` 指定 `en`、`zh-CN` 或 `zh-TW`。

### 输出语言和文件路径

在 `config.json` 中将 `language.preferred` 设为 `en` 或 `eng`（英语）、`zh-CN`（简体中文）或 `zh-TW`（繁体中文）。首选语言未设置或不受支持时，工作区使用 `language.fallback`。备用语言默认为 `en`，且必须是受支持的语言。攻略数据始终保留原始选项文本，因此若设置 `preserveOriginalText`，其值必须为 `true`。旧版 `outputLanguage` 设置仍可使用。

```json
{
  "language": {
    "preferred": "zh-TW",
    "fallback": "en",
    "preserveOriginalText": true
  }
}
```

`translationFilename` 用于设置新补丁的文件名。可以使用固定的 `.rpy` 文件名，也可以在模板中用 `{game}` 表示游戏名称，用 `{language}` 表示 Ren'Py 语言 ID。默认值为 `{game}_{language}.rpy`。重新生成已有补丁时，工作区使用补丁清单中保存的路径。

此设置控制攻略文字、界面和报告的语言。游戏原文语言和简体中文补丁的目标语言分别确定。文件名中的语言后缀使用小写。

| 输出 | 英语 | 简体中文 | 繁体中文 |
|---|---|---|---|
| 攻略 | `walkthrough/index.en.html` | `walkthrough/index.zh-cn.html` | `walkthrough/index.zh-tw.html` |
| 攻略源数据 | `walkthrough/choices.en.json` | `walkthrough/choices.zh-cn.json` | `walkthrough/choices.zh-tw.json` |
| 处理报告 | `context/processing-report.en.md` | `context/processing-report.zh-cn.md` | `context/processing-report.zh-tw.md` |
| 处理进度 | `context/processing-progress.en.json` | `context/processing-progress.zh-cn.json` | `context/processing-progress.zh-tw.json` |

更改设置后重新运行工作流程，即可生成或更新所选语言的文件。各语言版本可以并存。

### 独立命令

    python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip"
    python -m scripts.workspace translation ExampleGame --version 1.0 --translation-review PATH
    python -m scripts.workspace walkthrough ExampleGame --version 1.0 --walkthrough-review PATH
    python -m scripts.workspace validate ExampleGame analysis
    python -m scripts.workspace validate ExampleGame translation
    python -m scripts.workspace validate ExampleGame walkthrough
    python -m scripts.workspace validate ExampleGame
    python -m scripts.workspace compare ExampleGame --version 1.1
    python -m scripts.workspace update ExampleGame --version 1.1

仅更新某项产物时，先比较版本，再把新版号传给对应的独立命令。显式运行 `update` 会执行完整流程并生成变更日志。

验证检查指定类别的输出与源文件指纹，并写入验证报告。`PASS` 表示所列静态检查通过，`WARNING` 和 `UNVERIFIED` 标记尚待核实的范围，`SKIPPED` 记录主动跳过的项目。验证时无需重新生成攻略源数据。用 `status` 查看当前语言的处理进度。要继续中断的任务，请使用相同的游戏、版本和审核输入重新运行 `process`。已核实的源文件清单和兼容的补丁数据可以复用。执行更新时，工具会重新检查本地化、比较源文件哈希，并在游戏的 `backups/` 下备份被替换的版本相关输出。

### 审核输入

命令行工具负责规则明确的处理。语义审核和翻译由 AI 助手或人工提供。分析完成后，从 `context/game-info.json` 获取当前 `sourceFingerprint`，从 `context/script-analysis.json` 获取脚本引用、稳定 ID 和原文。按文件、场景或 ID 查询相关证据。根据源文件引用，只读取 `context/extracted-scripts/` 中快照的相关行。

审核输入应保存在游戏目录下并保持私有。工具检查指纹及语言，以避免应用过期的本地化审核。工作区会保留同一语言及指纹下已接受的审核批次。

| 参数 | 所需字段与内容 |
|---|---|
| `--translation-review` | `sourceFingerprint`、以完整原文为键的 `strings`，以及包含 `id`、原始说话者与文本对、按同样顺序排列的译文的对话记录。可使用原文显式声明的 ID 或 `script-analysis.json` 中从匹配的编译脚本核实的 `compiledId`。其他 ID 需要提供可读翻译模板中的 `templateSource` 和对应对话的来源引用。 |
| `--walkthrough-review` | `sourceFingerprint`、`outputLanguage` 和 `choices`。`choices` 以稳定的选择 ID 或选项 ID 为键，分别记录选择提示或选项文字。可选的 `routes`、`chapters`、`achievements`、`annotations` 用于提供有证据支持的攻略内容。 |

来源引用包含相对于游戏脚本目录的 `file`、从 1 开始计数的 `line` 和可选的 `label`。章节包含 `id`、`title` 和 `choiceIds`。选项注释包含 `choiceId`、`optionId` 和 `evidence`，还可提供攻略数据架构中的 `recommendations`、`consequences` 或 `flags`。记录每项建议所依据的脚本证据，略过证据不足的判断。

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

### 公开补丁目录

[在 GitHub Pages 查看公开补丁目录](https://wesleywmg2609.github.io/renpy-workspace/)

在 Google Cloud 项目中启用 Drive API，创建公共 API 密钥，并限制其仅用于 Drive API 及网站来源。将 Drive 文件夹设为「知道链接的任何人」可查看，在 `website/config.mjs` 填写文件夹 ID、可选的资源密钥与公共 API 密钥。在 GitHub 的 **Settings → Pages** 中选择 **GitHub Actions** 后部署。手动将 ZIP 上传到 Drive 的 `游戏/版本/语言.zip`，并可按游戏提供 `metadata.json`。网站刷新时会读取最新文件。详细的配置、目录结构、配额和发布说明见[公开补丁目录指南](guidelines/patch-catalogue.md)。

### 仓库结构

| 路径 | 内容 |
|---|---|
| `.agents/skills/` | 供 AI 助手使用的七项工作流程技能 |
| `AGENTS.md` 和 `config.json` | 工作规则与输出语言设置 |
| `assets/` | 共享样式表和脚本 |
| `scripts/` | 命令行工具、源文件查找与提取、解析、本地化、架构验证和流程协调 |
| `templates/` 和 `schemas/` | 渲染模板、数据示例和带版本的架构 |
| `website/` | 静态公开补丁目录和 Drive 配置 |
| `.github/` | Pages 部署工作流及公开文件打包脚本 |
| `guidelines/` | 简体中文本地化规范 |
| `tests/fixtures/` | 用于测试的示例 Ren'Py 源文件和本地化 |
| `games/` | 保存游戏版本、生成产物和私有备份 |

Git 会忽略具体游戏的文件。加入忽略规则前已跟踪的文件仍会继续跟踪。请单独备份游戏目录、私有审核输入、生成文件和浏览器进度。

#### 模板结构

示例位于 `templates/data/context/`、`templates/data/translation/` 和 `templates/data/walkthrough/`。文件名使用生成产物的基本名称，去掉语言后缀并以 `.example.json` 结尾。例如 `translation/review.example.json` 对应 `schemas/translation-review.schema.json` 和游戏的 `translation/review.zh-cn.json`。渲染模板仍位于 `templates/translation/`、`templates/walkthrough/` 和 `templates/documentation/`。攻略预览将选择示例与 `templates/walkthrough/preview-translations.json` 的本地化文本结合。共享 CSS 和 JavaScript 位于 `assets/`，设计指南位于 `templates/DESIGN.md`。

使用 Node.js 22 或更新版本运行 `node --test tests/catalogue.test.mjs`。Python 测试也检查示例架构、导入及部署文件隔离。

### 备份与恢复

受保护的产物按文件备份到游戏的 `backups/` 目录。新快照使用 UTC 时间命名，例如 `20261201-143000`。同一秒内的备份会依次加上 `-000001`、`-000002` 等后缀，按名称即可排序。备份保留文件在游戏目录内的原始相对路径。

每个快照的 `manifest.json` 记录创建时间、游戏名称、可识别的备份版本、语言和发起操作，并在 `files` 中记录原始路径及对应的 SHA-256。相对路径和内容相同的已验证副本会被复用。如果无法创建或验证所需的备份，受保护的文件会留在原处。

恢复前先暂停该游戏的工作流程，按路径、版本及语言找到快照。在 PowerShell 中对备份文件运行 `Get-FileHash -Algorithm SHA256 PATH`，并与清单中的哈希比较。保留仍需使用的当前文件，再把备份复制到清单列出的游戏内相对路径。配套产物应使用相同版本和来源指纹，恢复后运行对应的验证命令。

原有哈希命名的备份无需迁移。这类备份没有清单，恢复前应人工核对版本和内容。历史备份由用户管理。删除历史备份不会影响当前产物，下次需要备份时会自动重建目录。Git 和 Pages 均排除游戏备份。

### 验证

初始配置通过了示例工作区测试和六项技能的文件头验证。英语与简体中文预览曾在 Chrome 中从磁盘直接打开，并通过了选项与路线筛选、主题切换、剧透显示和搜索、窄屏布局以及进度导入导出的检查。示例流程覆盖证据引用、跳过或生成补丁、按类别验证、从处理进度恢复，以及不同语言的独立输出。初始配置时，游戏库只包含 Git 占位文件。

### 验证范围与限制

解析器支持可读的 Ren'Py 源文件和标准 RPA-3.0 归档中可读的脚本。仅有编译后的 RPYC 文件、加密或未知格式、动态 Python 逻辑、复杂菜单和界面，以及某些包含非字面量的 Ren'Py 语句，需要可信的源文件导出或人工核查。对于只有编译文件的版本，请将可信的可读导出放在游戏的 `context/source-exports/` 下，并保留相对于 Ren'Py 游戏目录的路径结构，然后传入 `--source-export context/source-exports/VERSION`。工作区会一起检查导出文件和原始文件并计算指纹。请将提取的源文件和审核记录保持私有。归档读取器只读取脚本，命令行工具无需启动 Ren'Py 运行时。

静态选项、字面量条件、直接效果和具名的控制流可作为证据。章节划分、角色关系、复杂路线逻辑及需要结合上下文的翻译仍需语义审核。补丁生成器支持已识别的原文字符串、带有经过核实的显式 ID 的简单对话，以及 ID 和措辞均与可信的可读翻译模板一致的连续简单对话。复杂或未经核实的对话块需要可信的翻译模板和人工审核。初始配置时未处理或运行任何实际游戏。

有关引擎中的对话与字符串翻译机制，请参阅 [Ren'Py 翻译文档](https://www.renpy.org/doc/html/translation.html)。
