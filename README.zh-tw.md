# Ren'Py 工作區

[English](README.md) · [简体中文](README.zh-cn.md) · 繁體中文

分析本機 Ren'Py 版本，偵測現有在地化，並製作簡體中文（`zh-CN`）或繁體中文（`zh-TW`）補丁。

[瀏覽已釋出的補丁](https://wesleywmg2609.github.io/renpy-workspace/)

[快速入門](#快速入門) · [命令列參考](#命令列參考) · [翻譯](#翻譯) · [設定](#設定) · [驗證](#驗證) · [儲存庫指南](#儲存庫指南)

## 快速入門

將本機 ZIP 或已解壓的版本匯入 `games/<GameName>/original/<version>/`。匯入後保持檔案唯讀。分析唯讀取檔案，不執行遊戲或腳本。

<details>
<summary><strong>使用 AI 助手</strong></summary>

<br>

在 AI 助手中開啟此儲存庫。先使用 `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"`，再使用 `$game-process ExampleGame`。如果有多個版本，請指定版本編號或版本目錄。

| 技能 | 用途 |
| --- | --- |
| [game-import](.agents/skills/game-import/SKILL.md) | 匯入本機版本 |
| [game-analysis](.agents/skills/game-analysis/SKILL.md) | 檢查原始檔和已有在地化 |
| [game-translation](.agents/skills/game-translation/SKILL.md) | 製作或繼續製作補丁 |
| [game-validate](.agents/skills/game-validate/SKILL.md) | 驗證現有產出 |
| [game-process](.agents/skills/game-process/SKILL.md) | 執行分析、翻譯和驗證 |
| [game-update](.agents/skills/game-update/SKILL.md) | 比較新版本並更新受影響的產出 |

</details>

<details>
<summary><strong>使用命令列</strong></summary>

<br>

在儲存庫根目錄使用 Python 3.12 或更高版本執行以下命令。將範例中的路徑、遊戲名稱與版本替換為實際值。

```powershell
python -m pip install -r requirements.txt
python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip" --name ExampleGame
python -m scripts.workspace process ExampleGame --version 1.0
```

用 `python -m scripts.workspace versions ExampleGame` 列出版本。若版本編號重複，請將相對於 `original/` 的目錄路徑傳給 `--version`。手動匯入請參閱[版本匯入指南](guidelines/release-import.md)。

</details>

## 命令列參考

在儲存庫根目錄執行命令。展開命令可檢視範例和選項。執行 `python -m scripts.workspace COMMAND --help` 可檢視目前設定的預設值。

<details>
<summary><code>import</code> · 匯入本機 ZIP 或已解壓的版本</summary>

<br>

**範例**

```powershell
python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip" --name ExampleGame
```

**語法與選項**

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
<summary><code>list</code> · 列出工作區中的遊戲目錄</summary>

<br>

**範例**

```powershell
python -m scripts.workspace list
```

**語法與選項**

```text
usage: workspace.py list [-h]

options:
  -h, --help  show this help message and exit
```

</details>

<details>
<summary><code>versions</code> · 列出遊戲的本機版本</summary>

<br>

**範例**

```powershell
python -m scripts.workspace versions ExampleGame
```

**語法與選項**

```text
usage: workspace.py versions [-h] game

positional arguments:
  game        Game directory name directly under games/.

options:
  -h, --help  show this help message and exit
```

</details>

<details>
<summary><code>migrate</code> · 將舊版發行目錄遷移至以版本號命名的目錄</summary>

<br>

**範例**

```powershell
python -m scripts.workspace migrate ExampleGame
python -m scripts.workspace migrate ExampleGame ExampleGame-1.0-pc 1.0
```

如果遊戲有多個發行版本，或無法推斷版本號，請提供確切的發行目錄路徑和已確認的版本號。請參閱[發行版本匯入指南](guidelines/release-import.md)。

**語法和選項**

```text
usage: workspace.py migrate [-h] game [release] [version]

positional arguments:
  game        games/ 下的遊戲目錄名稱。
  release     相對於 original/ 的確切發行目錄路徑。
  version     用作新目錄名稱的版本號。

options:
  -h, --help  顯示此說明訊息並結束
```

</details>

<details>
<summary><code>analysis</code> · 分析原始檔並偵測現有在地化</summary>

<br>

**範例**

```powershell
python -m scripts.workspace analysis ExampleGame --version 1.0
```

**語法與選項**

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
<summary><code>decompile</code> · 從受支援的 RPYC2 腳本提取可讀原始碼</summary>

<br>

**範例**

```powershell
python -m scripts.workspace decompile ExampleGame --version 1.0
```

**語法與選項**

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
<summary><code>process</code> · 一次完成分析、翻譯和驗證</summary>

<br>

**範例**

```powershell
python -m scripts.workspace process ExampleGame --version 1.0
```

**語法與選項**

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
<summary><code>translate</code> · 為指定目標語言製作或繼續製作補丁</summary>

<br>

**範例**

```powershell
python -m scripts.workspace translate ExampleGame --version 1.0 --target-language zh-TW
```

**語法與選項**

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
  --zip, --no-zip       管理補丁 ZIP。自行維護壓縮檔時使用 --no-zip。
```

</details>

<details>
<summary><code>handoff</code> · 檢視翻譯進度和上下文，繼續稽核</summary>

<br>

**範例**

```powershell
python -m scripts.workspace handoff ExampleGame --target-language zh-TW
```

**語法與選項**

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
<summary><code>validate</code> · 驗證現有分析或翻譯產出</summary>

<br>

**範例**

```powershell
python -m scripts.workspace validate ExampleGame translation --target-language zh-TW
```

**語法與選項**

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
<summary><code>status</code> · 檢視指定目標語言的工作進度</summary>

<br>

**範例**

```powershell
python -m scripts.workspace status ExampleGame --target-language zh-TW
```

**語法與選項**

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
<summary><code>compare</code> · 將待比較的版本與已記錄的原始檔清單對比</summary>

<br>

**範例**

```powershell
python -m scripts.workspace compare ExampleGame --version 1.1
```

**語法與選項**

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
<summary><code>update</code> · 完整更新指定版本並生成變更日誌</summary>

<br>

**範例**

```powershell
python -m scripts.workspace update ExampleGame --version 1.1
```

**語法與選項**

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
  --zip, --no-zip       管理補丁 ZIP。自行維護壓縮檔時使用 --no-zip。
```

</details>

## 翻譯

兩種目標語言共用 `context/game-info.json` 和 `context/script-analysis.json` 中的原始檔與在地化分析結果。

| 模式 | 用途 |
| --- | --- |
| `auto` | 依次嘗試匯出、轉換和生成 |
| `export` | 原樣打包已有的相容在地化 |
| `convert` | 使用 OpenCC 轉換另一中文變體，保留 Ren'Py 語法、ID 和佔位符 |
| `generate` | 複用已有譯文，稽核新增或變更的文字 |

匯出和轉換均在本機執行，無需 AI 或稽核。生成模式由人工或 AI 助手提供稽核後的譯文。

<details>
<summary><strong>繼續稽核翻譯</strong></summary>

<br>

1. 執行 `python -m scripts.workspace handoff ExampleGame --target-language zh-CN` 繼續稽核。用 `--file`、`--start` 和 `--end` 縮小本批範圍。
2. 按場景稽核對話和字串。在 `games/ExampleGame/translation/review.zh-cn.json` 中儲存稽核條目、目前 `sourceFingerprint` 和稽核進度。參閱[稽核範例](templates/data/translation/review.example.json)和[稽核說明](.agents/skills/game-translation/references/review.md)。
3. 生成並驗證補丁。要匯入獨立的稽核批次，請為 `translate` 傳入 `--translation-review PATH`。

   ```powershell
   python -m scripts.workspace translate ExampleGame --version 1.0 --target-language zh-CN --mode generate
   python -m scripts.workspace validate ExampleGame translation --target-language zh-CN
   ```

4. 在 `progress.json` 中檢視覆蓋率。覆蓋率和原始檔分析結果齊全後，才能將補丁標記為完整。

</details>

<details>
<summary><strong>查詢和測試補丁</strong></summary>

<br>

| 目標語言 | 遊戲目錄下的補丁 ZIP | Ren'Py 預設語言目錄 |
| --- | --- | --- |
| 簡體中文 | `translation/zh-cn.zip` | `game/tl/schinese/` |
| 繁體中文 | `translation/zh-tw.zip` | `game/tl/tchinese/` |

兩種補丁可共存，也可以沿用已有的 Ren'Py 語言 ID。按補丁 README 在已備份的可執行副本中測試。解除安裝時刪除列出的檔案及對應的 `.rpyc` 快取。

編輯 `review.<target>.json` 並重新執行 `translate` 可更新生成的腳本。若要自定義補丁 README，請將目前原始檔指紋寫入 `translation/readme.<lang>.json` 後重新生成。參閱[模板](templates/documentation/translation-readme.md)和[後設資料範例](templates/data/translation/readme.example.json)。

</details>

## 設定

[`config.json`](config.json) 設定預設值。CLI 選項僅覆蓋本次執行的設定。源語言、目標語言和文件語言分別設定。

| 設定 | CLI 選項 | 可選值與內建預設值 |
| --- | --- | --- |
| `analysis.sourceLanguage` | `--source-language` | `en`（預設）、`zh-CN`、`zh-TW` |
| `translation.targetLanguage` | `--target-language` | `zh-CN`（預設）、`zh-TW` |
| `translation.mode` | `--mode` | `auto`（預設）、`export`、`convert`、`generate` |
| `handoff.examples` | `--examples` | 預設 `5`，設為 `0` 可省略範例 |
| `language.preferred`、`language.fallback` | | `en`、`zh-CN` 或 `zh-TW`。本工作區優先使用 `zh-CN`，改用 `en`。 |
| `translationFilename` | | 固定檔名或模板。預設為 `{game}_{language}.rpy`，現有補丁沿用清單中的路徑。 |

參閱[設定範例](templates/data/config.example.json)和[結構描述](schemas/config.schema.json)。

## 驗證

在 `progress.json` 中檢視版本和各目標語言的狀態，在 `validation.json` 中檢視靜態驗證結果。目前產出必須通過所有必要檢查。

分析可讀取 Ren'Py 原始檔和 RPA-3.0 封存檔，並反編譯標準 RPYC2 腳本。對於不受支援的格式，請將可信原始碼按版本的 `game/` 目錄結構放置，並傳入 `--source-export context/source-exports/<version>`。

另行審閱譯文品質、路線和動態文字，並在可執行副本中測試語言選擇和執行行為。參閱 [Ren'Py 翻譯文件](https://www.renpy.org/doc/html/translation.html)。

如果被分析的版本已安裝測試補丁，請在 `source-exclusions.json` 中記錄每個腳本，原因填 `installed-translation-patch`。使用相對於 `original/` 的版本目錄作為鍵，腳本路徑相對於 `game/`。列出的 `.rpy` 也會排除對應的 `.rpyc`。參閱[範例](templates/data/source-exclusions.example.json)和[結構描述](schemas/source-exclusions.schema.json)。

## 儲存庫指南

| 路徑 | 內容 |
| --- | --- |
| `games/` | 私有版本、工作流程產出和備份 |
| [scripts/](scripts/) | CLI 和工作流程式碼 |
| [templates/](templates/) 與 [schemas/](schemas/) | 模板、範例和 JSON 結構描述 |
| [guidelines/](guidelines/) | 在地化和補丁目錄指南 |
| [website/](website/) 與 [.github/prepare_pages.py](.github/prepare_pages.py) | 公開補丁目錄和 Pages 打包 |
| [tests/](tests/) | 工作區和補丁目錄測試 |

<a name="backups-and-restoration"></a>
<details>
<summary><strong>備份與還原</strong></summary>

<br>

在遊戲的 `backups/` 目錄中找到快照，核對 `manifest.json` 中的版本、語言和原始路徑。用 `Get-FileHash -Algorithm SHA256 PATH` 驗證檔案，必要時保留目前副本，再還原並驗證。舊快照需手動核對內容和版本。

</details>

<details>
<summary><strong>測試</strong></summary>

<br>

- 工作區測試使用 `python -m unittest discover -s tests`。
- 補丁目錄測試使用 `node --test tests/catalogue.test.mjs`（Node.js 22 或更高版本）。

</details>
