# Ren'Py 工作區

[English](README.md) · [简体中文](README.zh-cn.md) · 繁體中文

在本機分析 Ren'Py 視覺小說、檢查遊戲已有的在地化、製作經過審閱的簡體中文補丁。

[在 GitHub Pages 查看公開補丁目錄](https://wesleywmg2609.github.io/renpy-workspace/)

## 目錄

- [快速入門](#快速入門)
  - [使用 AI 助手快速開始](#使用-ai-助手快速開始)
  - [工作流程技能](#工作流程技能)
- [翻譯](#翻譯)
  - [在地化與補丁](#在地化與補丁)
  - [分批繼續大型遊戲的翻譯](#分批繼續大型遊戲的翻譯)
- [命令列參考](#命令列參考)
  - [可選的命令列設定](#可選的命令列設定)
  - [輸出語言和檔案路徑](#輸出語言和檔案路徑)
  - [獨立命令](#獨立命令)
  - [審閱輸入](#審閱輸入)
- [專案參考](#專案參考)
  - [儲存庫結構](#儲存庫結構)
  - [備份與還原](#備份與還原)
  - [驗證](#驗證)
  - [驗證範圍與限制](#驗證範圍與限制)

## 快速入門

### 使用 AI 助手快速開始

1. 使用 `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"` 匯入本機 ZIP 或解壓縮資料夾。也可以手動將完整版本放到 `games/ExampleGame/original/`，保留 `game/`、引擎和啟動檔。
2. 匯入命令在 `original/` 下以版本號命名資料夾，例如 `games/ExampleGame/original/1.0/`。現有版本仍可依原資料夾名稱選取。

   ```text
   games/
   └── ExampleGame/
       └── original/
           └── 1.0/
               ├── game/
               ├── renpy/
               └── ExampleGame.exe
   ```

3. 在 AI 助手中開啟工作區並輸入「處理 ExampleGame」。使用 `games/` 下的實際資料夾名，有多個版本時請註明版本。

將新舊版本並列放在同一個 `original/` 資料夾下。工作流程會按需建立輸出資料夾。

### 工作流程技能

工作流程說明位於 `.agents/skills/`。如 AI 助手支援技能選擇工具或 `$` 開頭的技能呼叫，可使用下表中的範例。也可以用普通語言描述任務，並請助手讀取對應的 `SKILL.md`。

| 技能 | 呼叫範例 | 用途 |
|---|---|---|
| `game-import` | `$game-import PATH` | 匯入一個本機版本 |
| `game-analysis` | `$game-analysis ExampleGame` | 盤點本機來源檔案，檢查在地化並審查證據 |
| `game-translation` | `$game-translation ExampleGame` | 沿用合適的在地化，或製作經過審閱的補丁 |
| `game-validate` | `$game-validate ExampleGame translation` | 驗證指定類別的現有輸出 |
| `game-process` | `$game-process ExampleGame` | 執行分析、決定如何處理翻譯、產生補丁並驗證 |
| `game-update` | `$game-update ExampleGame` | 比較所選版本並更新受影響的輸出 |

分析只蒐集靜態證據並檢查已有的在地化。翻譯可獨立執行，優先使用相容證據，僅在缺漏或過時時補做分析。明確要求端到端處理時才執行完整流程。翻譯前置條件未滿足時，完整流程會暫停。驗證可獨立檢查現有產物。

## 翻譯

### 在地化與補丁

偵測會檢查所有可用 `tl/` 在地化中實際譯出的對話和字串對，記錄語言宣告、辨識出的中文變體（`zh-CN` / `zh-TW`）、涵蓋率與相容性，並保持 `context/game-info.json` 與 `context/script-analysis.json` 完全獨立於翻譯目標語言與模式。

翻譯支援簡體中文（`--target-language zh-CN`，預設）與繁體中文（`zh-TW`）以及四種模式（`--mode`）：
- `auto`（預設）：優先匯出目標語言的現有相容在地化；其次以 OpenCC（`tw2sp` / `s2twp`）轉換另一中文變體；否則使用 `generate`。
- `export`（嚴格）：將目標語言的現有在地化原樣封裝為獨立補丁與 ZIP，無需 AI 或審閱 JSON。
- `convert`（嚴格）：本機以 OpenCC 轉換另一中文變體，同時保留 Ren'Py 語法、翻譯 ID、原文、變數、標籤與預留位置。
- `generate`（嚴格）：沿用目標語言的相容現有譯文與已儲存的 `translation/review.<target>.json`，僅針對缺漏或變更內容要求審閱譯文。

簡體中文與繁體中文的清單、進度、審閱、術語表、說明檔案以及發佈用 ZIP（`translation/zh-cn.zip`、`translation/zh-tw.zip`）可共存互不覆寫。在相容的語言選單中，`schinese` 顯示為「简体中文」，`tchinese` 顯示為「繁體中文」，選單標籤獨立於文件顯示語言設定。

產生的補丁位於工作區內各遊戲的 `translation/game/tl/` 中。安裝前請閱讀對應語言的說明檔案。先備份一份可執行的遊戲副本，再手動將產生的補丁檔案複製到該副本 `game/tl/` 下對應的語言資料夾。移除時，刪除說明檔案列出的已安裝補丁檔案及對應的 `.rpyc` 快取（如有）。請在可執行副本中確認語言選擇和補丁效果。

### 分批繼續大型遊戲的翻譯

大型 Ren'Py 遊戲的完整翻譯可能需要分多次完成。在 Codex 中，可以先用 `$game-translation ExampleGame` 開始翻譯，之後再請求繼續同一遊戲、同一版本的翻譯。

1. 依場景或章節分批審閱。涵蓋不同分支、回放、選單、說話者名稱、提示及可編輯的畫面疊加文字。
2. 使用共用範本 `templates/data/translation/review.example.json`，將已審閱的項目儲存到遊戲的 `translation/review.zh-cn.json`。保留 `sourceFingerprint`，記錄審閱停在哪裡，以及哪些項目仍待確認。
3. 每批結束後，執行 `python -m scripts.workspace translate ExampleGame --version 1.0`，再執行 `python -m scripts.workspace validate ExampleGame translation`。工作區會自動讀取相容的檢查點。使用 `--translation-review PATH` 匯入另外儲存的審閱批次。在 `progress.json` 的目標語言區段查看涵蓋情形。
4. 從下一個尚未涵蓋的片段繼續。仍有涵蓋缺口或原文有待核實的項目時，將補丁標為部分完成。靜態驗證用來檢查產生的補丁。完整涵蓋還需要審閱所選版本的對話及其他可翻譯字串。

簡體中文補丁使用 `translation/patch-manifest.zh-cn.json`。術語存入與譯文語言對應的 `context/glossary.<lang>.json`。同一版本的各語言共用 `context/game-info.json` 和 `context/script-analysis.json`。

## 命令列參考

### 可選的命令列設定

如需自己執行命令，請使用 Python 3.12 或更新版本，並在儲存庫根目錄安裝相依套件。

    python -m pip install -r requirements.txt

可以使用現有的 Python 環境，也可以建立虛擬環境來隔離相依套件。在 Windows 上，可在 PowerShell 中執行以下命令。

    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m unittest discover -s tests -v

使用虛擬環境時，請先啟用環境，或用該環境的 Python 執行檔執行以下命令。

    python -m scripts.workspace list
    python -m scripts.workspace versions ExampleGame
    python -m scripts.workspace analysis ExampleGame --version 1.0
    python -m scripts.workspace process ExampleGame --version 1.0
    python -m scripts.workspace status ExampleGame

`--version` 接受偵測到的版本號，也接受相對於 `original/` 的準確路徑。若有多個版本符合，請根據 `versions` 命令的輸出選擇具體路徑。若某個版本的原文語言與工作區預設值不同，可用 `--source-language` 覆寫。

### 工作區設定

命令列會讀取工作區原始碼旁的 `config.json`，從其他目錄呼叫時也使用同一份設定。明確提供的參數只覆寫本次命令的設定值，缺少設定檔或欄位時使用內建預設值。既有設定無須遷移，命令也不會改寫設定檔。透過子命令的 `--help` 可查看目前的預設值。

| 設定 | 覆寫參數 | 支援的值 | 內建預設值 |
|---|---|---|---|
| `analysis.sourceLanguage` | `--source-language` | `en`、`zh-CN`、`zh-TW` | `en` |
| `translation.targetLanguage` | `--target-language` | `zh-CN`、`zh-TW` | `zh-CN` |
| `translation.mode` | `--mode` | `auto`、`export`、`convert`、`generate` | `auto` |
| `handoff.examples` | `--examples` | 非負整數，`0` 表示省略範例 | `5` |

原文語言適用於 `analysis`、`translate`、`process` 和 `update`。翻譯目標適用於 `translate`、`process`、`update`、`handoff`、`status` 及翻譯驗證。翻譯模式適用於 `translate`、`process` 和 `update`。`analysis` 獨立於翻譯設定。遊戲、版本、路徑、行號範圍、驗證範圍和單次操作的選項仍由命令列指定。

可參閱[設定範例](templates/data/config.example.json)和[設定結構描述](schemas/config.schema.json)。

### 輸出語言和檔案路徑

在 `config.json` 中將 `language.preferred` 設為 `en` 或 `eng`（英語）、`zh-CN`（簡體中文）或 `zh-TW`（繁體中文）。若未設定偏好語言，或該語言不受支援，工作區會使用 `language.fallback`。備用語言預設為 `en`，且必須是受支援的語言。未設定 `language` 時，工作區仍會讀取舊版 `outputLanguage`。文件語言代碼不區分大小寫。

如要改用繁體中文，請將欄位設為以下值。

```json
{
  "language": {
    "preferred": "zh-TW",
    "fallback": "en"
  }
}
```

`translationFilename` 用於設定新補丁的檔案名稱。可以使用固定的 `.rpy` 檔名，也可以在範本中用 `{game}` 表示遊戲名稱，用 `{language}` 表示 Ren'Py 語言 ID。預設值為 `{game}_{language}.rpy`。重新產生既有補丁時，工作區會使用補丁清單中儲存的路徑。

此設定控制報告與術語表的語言。遊戲原文語言和簡體中文補丁的目標語言分別確定。檔名中的語言後綴使用小寫。

### 進度與驗證

每個遊戲的根目錄有四個追蹤檔案。

| 檔案 | 內容 |
|---|---|
| `progress.json` | 發行版本、共用分析進度及各目標語言的翻譯進度 |
| `validation.json` | 共用分析驗證、各目標語言的靜態檢查、結果與檔案指紋 |
| `progress.md` | 自動產生的處理進度與總體狀態 |
| `validation.md` | 自動產生的靜態驗證報告 |

Markdown 採用設定的文件語言。分析、翻譯及驗證會重新產生兩份報告，並在需要時遷移舊紀錄。遷移會在移除舊檔前核對備份。無法確認指紋的歷史報告會保留為封存紀錄。

總體狀態依目標語言推導。失敗優先於阻塞，所有必要階段完成且驗證仍有效時，狀態才會顯示完成。待驗證或過期的結果會使流程維持未完成。通過的檢查仍可包含非阻斷性警告。


### 獨立命令

    python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip"
    python -m scripts.workspace translate ExampleGame --version 1.0 --translation-review PATH
    python -m scripts.workspace validate ExampleGame analysis
    python -m scripts.workspace validate ExampleGame translation
    python -m scripts.workspace validate ExampleGame
    python -m scripts.workspace compare ExampleGame --version 1.1
    python -m scripts.workspace update ExampleGame --version 1.1

僅更新特定產物時，先比較版本，再將新版號傳給相應的獨立命令。明確執行 `update` 會執行完整流程並產生變更記錄。

驗證會檢查所選類別的輸出及指紋。`status` 與 `handoff` 唯讀。`process` 因缺少審閱結果而阻塞時，用 `handoff` 準備批次後，執行 `translate` 和 `validate` 即可更新總體狀態。更新版本時，舊紀錄會保存在遊戲的 `backups/` 目錄。

### 審閱輸入

命令列工具負責規則明確的處理。語義審閱和翻譯由 AI 助手或人工提供。分析完成後，從 `context/game-info.json` 取得目前 `sourceFingerprint`，從 `context/script-analysis.json` 取得腳本引用、穩定 ID 和原文。依檔案、場景或 ID 查詢相關證據。根據來源檔案參照，只讀取 `context/extracted-scripts/` 中快照的相關行。

審閱輸入應儲存在遊戲資料夾下並保持私密。工具檢查指紋及語言，以避免套用過期的在地化審閱。工作區會保留同一語言及指紋下已接受的審閱批次。

| 參數 | 所需欄位與內容 |
|---|---|
| `--translation-review` | `sourceFingerprint`、以完整原文為鍵的 `strings`，以及包含 `id`、原始說話者與文字配對、按同樣順序排列的譯文的對話記錄。可使用原文明確宣告的 ID 或 `script-analysis.json` 中從相符的編譯腳本核實的 `compiledId`。其他 ID 需要提供可讀翻譯範本中的 `templateSource` 和對應對話的來源參照。 |

使用 `routes` 定義角色篩選。對於會增加角色好感，或開啟、維持、關閉多人關係分支的選項，在 `recommendations` 中關聯所有受影響的角色。共用同一個選項 ID，並引用相關腳本行。問答、面試和小遊戲得分記錄在 `consequences` 中。

以下範例展示一條對話翻譯記錄。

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

## 專案參考

### 儲存庫結構

| 路徑 | 內容 |
|---|---|
| `.agents/skills/` | 供 AI 助手使用的七項工作流程技能 |
| `AGENTS.md` 和 `config.json` | 工作規則、命令列預設值與輸出設定 |
| `assets/` | 共享樣式表和腳本 |
| `scripts/` | 命令列工具、來源檔案查找與擷取、解析、在地化、架構驗證和流程協調 |
| `templates/` 和 `schemas/` | 渲染範本、資料範例和帶版本的架構 |
| `website/` | 靜態公開補丁目錄及 Drive 設定 |
| `.github/` | Pages 部署工作流程及公開檔案打包程式 |
| `guidelines/` | 簡體中文在地化規範 |
| `tests/fixtures/` | 用於測試的範例 Ren'Py 來源檔案和在地化 |
| `games/` | 存放遊戲版本、產物及私人備份 |

Git 會忽略個別遊戲的檔案。加入忽略規則前已追蹤的檔案仍會繼續追蹤。請單獨備份遊戲資料夾、私密審閱輸入和產生的檔案。

#### 範本結構

工作區設定範例是 `templates/data/config.example.json`。遊戲產物的資料範例位於 `templates/data/context/` 和 `templates/data/translation/`，以去除語言後綴的產物名稱命名。文件和補丁範本位於 `templates/documentation/` 和 `templates/translation/`。

使用 Node.js 22 或更新版本執行 `node --test tests/catalogue.test.mjs`。Python 測試也會檢查範例架構、匯入及部署檔案隔離。

### 備份與還原

受保護的產物會逐檔備份到遊戲的 `backups/` 資料夾。新快照以 UTC 時間命名，例如 `20261201-143000`。同一秒內的備份會依序加上 `-000001`、`-000002` 等後綴，可按名稱排序。備份保留檔案在遊戲資料夾中的原始相對路徑。

每個快照的 `manifest.json` 記錄建立時間、遊戲名稱、可辨識的備份版本、語言及發起操作，並在 `files` 記錄原始路徑及對應的 SHA-256。相對路徑與內容相同的已驗證副本會沿用。如果無法建立或驗證所需的備份，受保護的檔案會留在原處。

還原前請暫停該遊戲的工作流程，依路徑、版本及語言找到快照。在 PowerShell 對備份檔案執行 `Get-FileHash -Algorithm SHA256 PATH`，並與清單中的雜湊比較。保留仍需使用的現用檔案，再將備份複製回清單列出的遊戲內相對路徑。相關產物應使用相同版本和來源指紋，還原後請執行對應的驗證命令。

既有的雜湊命名備份無需遷移。這類備份沒有清單，還原前應手動確認版本和內容。歷史備份由使用者管理。刪除歷史備份不影響現用產物，下次需要備份時會自動重建資料夾。Git 和 Pages 都會排除遊戲備份。

### 驗證

執行 `python -m unittest discover -s tests` 以執行工作區測試。

### 驗證範圍與限制

#### 發行版本的來源檔案排除規則

如需排除特定檔案，請在遊戲根目錄的 `source-exclusions.json` 中記錄。以相對於 `original/` 的發行版本路徑為鍵，並填寫相對於該版本 `game/` 資料夾的確切檔案路徑與原因。確認補丁已複製到原版中進行測試時，可用 `installed-translation-patch`。排除 `.rpy` 時，工作區也會排除對應的 `.rpyc`。可以指定 `.rpy`、`.rpyc` 或 `.rpa` 的確切路徑。排除封存檔時會略過整個封存檔。官方在地化預設納入分析。

唯讀命令仍支援舊版 `test-patches.json`。分析、翻譯工作流程、驗證和反編譯會自動遷移所選遊戲的舊設定。工具會合併項目並核對備份與新設定，之後才移除舊檔。可參閱[設定結構描述](schemas/source-exclusions.schema.json)與[範例](templates/data/source-exclusions.example.json)。

#### 靜態驗證

解析器支援可讀的 Ren'Py 來源檔案和標準 RPA-3.0 封存檔中可讀的腳本。僅有編譯後的 RPYC 檔案、加密或未知格式、動態 Python 邏輯、複雜選單和介面，以及某些包含非字面值的 Ren'Py 語句，需要可信的來源檔案匯出或人工查核。對於只有編譯檔的版本，請將可信的可讀匯出放在遊戲的 `context/source-exports/` 下，並保留相對於 Ren'Py 遊戲資料夾的路徑結構，然後加上 `--source-export context/source-exports/VERSION`。工作區會一起檢查匯出檔案和原始檔案並計算指紋。請將擷取的來源檔案和審閱記錄保持私密。封存檔讀取器只讀取腳本，命令列工具不會啟動 Ren'Py 執行環境。

靜態選項、字面值條件、直接效果和具名的流程控制可作為證據。章節劃分、角色關係、複雜路線邏輯及需要結合上下文的翻譯仍需語義審閱。補丁產生器支援已辨識的原文字串、帶有經過確認的明確宣告的 ID 的簡單對話，以及 ID 和用字均與可信的可讀翻譯範本一致的連續簡單對話。複雜或未經確認的對話塊需要可信的翻譯範本和人工審閱。初始設定時未處理或執行任何實際遊戲。

有關引擎的對話與字串翻譯機制，請參閱 [Ren'Py 翻譯文件](https://www.renpy.org/doc/html/translation.html)。
