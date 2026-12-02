# Ren'Py 工作區

[English](README.md) · [简体中文](README.zh-cn.md) · 繁體中文

在本機分析 Ren'Py 視覺小說、檢查遊戲已有的在地化、製作經過審閱的簡體中文補丁，並產生可離線使用的互動式攻略。

## 目錄

- [快速入門](#快速入門)
  - [使用 AI 助手快速開始](#使用-ai-助手快速開始)
  - [工作流程技能](#工作流程技能)
- [翻譯與攻略](#翻譯與攻略)
  - [在地化與補丁](#在地化與補丁)
  - [分批繼續大型遊戲的翻譯](#分批繼續大型遊戲的翻譯)
  - [預覽與共享樣式](#預覽與共享樣式)
- [命令列參考](#命令列參考)
  - [可選的命令列設定](#可選的命令列設定)
  - [輸出語言和檔案路徑](#輸出語言和檔案路徑)
  - [獨立命令](#獨立命令)
  - [審閱輸入](#審閱輸入)
- [專案參考](#專案參考)
  - [公開補丁目錄](#公開補丁目錄)
  - [儲存庫結構](#儲存庫結構)
  - [備份與還原](#備份與還原)
  - [驗證](#驗證)
  - [驗證範圍與限制](#驗證範圍與限制)

## 快速入門

### 使用 AI 助手快速開始

1. 使用 `$game-import "D:\Downloads\ExampleGame-1.0-pc.zip"` 匯入本機 ZIP 或解壓縮資料夾。也可以手動將完整版本放到 `games/ExampleGame/original/`，保留 `game/`、引擎和啟動檔。
2. 每個版本在 `original/` 下各使用一個資料夾。

   ```text
   games/
   └── ExampleGame/
       └── original/
           └── ExampleGame-1.0-pc/
               ├── game/
               ├── renpy/
               └── ExampleGame.exe
   ```

3. 在 AI 助手中開啟此工作區並輸入「處理 ExampleGame」。如果只需要攻略，可以輸入「為 ExampleGame 產生攻略」。使用 `games/` 下的實際資料夾名。有多個版本時請註明版本，例如「為 ExampleGame 1.0 產生攻略」。
4. 在瀏覽器中開啟產生的攻略。使用儲存庫隨附的 `config.json` 時，範例輸出為 `games/ExampleGame/walkthrough/index.zh-cn.html`。

將新舊版本並列放在同一個 `original/` 資料夾下。工作流程會按需建立輸出資料夾。

### 工作流程技能

工作流程說明位於 `.agents/skills/`。如 AI 助手支援技能選擇工具或 `$` 開頭的技能呼叫，可使用下表中的範例。也可以用普通語言描述任務，並請助手讀取對應的 `SKILL.md`。

| 技能 | 呼叫範例 | 用途 |
|---|---|---|
| `game-import` | `$game-import PATH` | 匯入一個本機版本 |
| `game-analysis` | `$game-analysis ExampleGame` | 盤點本機來源檔案，檢查在地化並審查證據 |
| `game-translation` | `$game-translation ExampleGame` | 沿用合適的在地化，或製作經過審閱的補丁 |
| `game-walkthrough` | `$game-walkthrough ExampleGame` | 產生指定語言的離線攻略 |
| `game-validate` | `$game-validate ExampleGame walkthrough` | 驗證指定類別的現有輸出 |
| `game-process` | `$game-process ExampleGame` | 執行分析、決定如何處理翻譯、產生攻略並驗證 |
| `game-update` | `$game-update ExampleGame` | 比較所選版本並更新受影響的輸出 |

分析只蒐集靜態證據並檢查已有的在地化。翻譯和攻略可獨立執行，優先使用相容證據，僅在缺漏或過時時補做分析。明確要求端到端處理時才執行完整流程。翻譯前置條件未滿足時，完整流程會暫停。驗證可獨立檢查現有產物。

## 翻譯與攻略

### 在地化與補丁

偵測會檢查實際譯出的對話和字串對，核對語言宣告和文字內容，並報告已辨識原文的涵蓋情形。如果遊戲原文為簡體中文，或已有經過確認且完整相容的簡體中文在地化，翻譯階段可以直接使用。已有譯文不完整或過時時，補丁只補充缺失的項目。繁體中文、語種不明確、無法存取的項目和潛在衝突會列出供審閱。對於完整的繁體中文在地化，可以透過 `--traditional-chinese reuse` 使用現有譯文，或透過 `--traditional-chinese generate` 製作簡體中文補丁。

獨立的簡體中文補丁使用 `game/tl/` 下的 `schinese`。在相容的語言選單中，`schinese` 顯示為「简体中文」，`tchinese` 顯示為「繁體中文」。自訂選單可能需要單獨設定標籤和字型。補充補丁沿用現有在地化的語言 ID。選單標籤獨立於 `outputLanguage`。

產生的補丁位於工作區內各遊戲的 `translation/game/tl/` 中。安裝前請閱讀對應語言的說明檔案。先備份一份可執行的遊戲副本，再手動將產生的補丁檔案複製到該副本 `game/tl/` 下對應的語言資料夾。移除時，刪除說明檔案列出的已安裝補丁檔案及對應的 `.rpyc` 快取（如有）。請在可執行副本中確認語言選擇和補丁效果。

### 分批繼續大型遊戲的翻譯

大型 Ren'Py 遊戲的完整翻譯可能需要分多次完成。在 Codex 中，可以先用 `$game-translation ExampleGame` 開始翻譯，之後再請求繼續同一遊戲、同一版本的翻譯。

1. 依場景或章節分批審閱。涵蓋不同分支、回放、選單、說話者名稱、提示及可編輯的畫面疊加文字。
2. 使用共用範本 `templates/data/translation/review.example.json`，將已審閱的項目儲存到遊戲的 `translation/review.zh-cn.json`。保留 `sourceFingerprint`，記錄審閱停在哪裡，以及哪些項目仍待確認。
3. 每批結束後，執行 `python -m scripts.workspace translation ExampleGame --version 1.0`，再執行 `python -m scripts.workspace validate ExampleGame translation`。工作區會自動讀取相容的檢查點。使用 `--translation-review PATH` 匯入另外儲存的審閱批次。在 `translation/progress.zh-cn.json` 查看涵蓋情形。
4. 從下一個尚未涵蓋的片段繼續。仍有涵蓋缺口或原文有待核實的項目時，將補丁標為部分完成。靜態驗證用來檢查產生的補丁。完整涵蓋還需要審閱所選版本的對話及其他可翻譯字串。

簡體中文補丁使用 `translation/patch-manifest.zh-cn.json` 和 `translation/progress.zh-cn.json`。攻略的輸出語言獨立設定。術語存入與譯文語言對應的 `context/glossary.<lang>.json`。同一遊戲版本的各語言共用 `context/game-info.json`、`context/script-analysis.json` 和 `context/analysis-progress.json`。

### 預覽與共享樣式

使用共用範本 `templates/data/walkthrough/review.example.json`，將攻略用的編輯註記儲存到遊戲的 `walkthrough/review.<lang>.json`。攻略命令會自動讀取與所選原始碼和輸出語言相符的註記。使用 `--walkthrough-review PATH` 匯入另外儲存的註記。

    python -m scripts.workspace preview
    python -m scripts.workspace regenerate ExampleGame
    python -m scripts.workspace regenerate --all

可以在瀏覽器中直接開啟 `templates/walkthrough/` 下的 `preview.en.html`、`preview.zh-cn.html` 或 `preview.zh-tw.html`。遊戲攻略的開啟方式相同。請將 HTML 檔案保留在工作區的原資料夾，以便正確載入相對路徑下的資源。重新產生 HTML 時會讀取攻略源 JSON。HTML 嵌入經過安全序列化的資料副本，以支援離線使用。匯出進度可以備份記錄，並在檔案地址、瀏覽器及相容的遊戲版本之間遷移。

共享樣式位於 `assets/css/styles.css`，互動邏輯位於 `assets/js/app.js`。重新整理瀏覽器即可載入相容的 CSS 和 JavaScript 更新。修改範本時，請更新 `templates/walkthrough/index.html` 和 `templates/VERSION`，並重新產生範例預覽和指定遊戲的 HTML。介面文字位於 `templates/walkthrough/messages.json`，通用翻譯規範位於 `guidelines/localization.md`。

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

`--version` 接受偵測到的版本號，也接受相對於 `original/` 的準確路徑。若有多個版本符合，請根據 `versions` 命令的輸出選擇具體路徑。如果已知遊戲原文語言，而自動偵測無法確認，可透過 `--source-language` 指定 `en`、`zh-CN` 或 `zh-TW`。

### 輸出語言和檔案路徑

在 `config.json` 中將 `language.preferred` 設為 `en` 或 `eng`（英語）、`zh-CN`（簡體中文）或 `zh-TW`（繁體中文）。若未設定偏好語言，或該語言不受支援，工作區會使用 `language.fallback`。備用語言預設為 `en`，且必須是受支援的語言。攻略資料一律保留原始選項文字，因此若設定 `preserveOriginalText`，其值必須為 `true`。舊版 `outputLanguage` 設定仍可使用。

如要改用繁體中文，請將欄位設為以下值。

```json
{
  "language": {
    "preferred": "zh-TW",
    "fallback": "en",
    "preserveOriginalText": true
  }
}
```

`translationFilename` 用於設定新補丁的檔案名稱。可以使用固定的 `.rpy` 檔名，也可以在範本中用 `{game}` 表示遊戲名稱，用 `{language}` 表示 Ren'Py 語言 ID。預設值為 `{game}_{language}.rpy`。重新產生既有補丁時，工作區會使用補丁清單中儲存的路徑。

此設定控制攻略文字、介面和報告的語言。遊戲原文語言和簡體中文補丁的目標語言分別確定。檔名中的語言後綴使用小寫。

| 輸出 | 英語 | 簡體中文 | 繁體中文 |
|---|---|---|---|
| 攻略 | `walkthrough/index.en.html` | `walkthrough/index.zh-cn.html` | `walkthrough/index.zh-tw.html` |
| 攻略來源資料 | `walkthrough/choices.en.json` | `walkthrough/choices.zh-cn.json` | `walkthrough/choices.zh-tw.json` |
| 處理報告 | `context/processing-report.en.md` | `context/processing-report.zh-cn.md` | `context/processing-report.zh-tw.md` |
| 處理進度 | `context/processing-progress.en.json` | `context/processing-progress.zh-cn.json` | `context/processing-progress.zh-tw.json` |

更改設定後重新執行工作流程，即可產生或更新所選語言的檔案。各語言版本可以並存。

### 獨立命令

    python -m scripts.workspace import "D:\Downloads\ExampleGame-1.0-pc.zip"
    python -m scripts.workspace translation ExampleGame --version 1.0 --translation-review PATH
    python -m scripts.workspace walkthrough ExampleGame --version 1.0 --walkthrough-review PATH
    python -m scripts.workspace validate ExampleGame analysis
    python -m scripts.workspace validate ExampleGame translation
    python -m scripts.workspace validate ExampleGame walkthrough
    python -m scripts.workspace validate ExampleGame
    python -m scripts.workspace compare ExampleGame --version 1.1
    python -m scripts.workspace update ExampleGame --version 1.1

僅更新特定產物時，先比較版本，再將新版號傳給相應的獨立命令。明確執行 `update` 會執行完整流程並產生變更記錄。

驗證檢查指定類別的輸出與來源檔案指紋，並寫入驗證報告。`PASS` 表示所列靜態檢查通過，`WARNING` 和 `UNVERIFIED` 標示尚待確認的範圍，`SKIPPED` 記錄主動略過的項目。驗證時無需重新產生攻略來源資料。用 `status` 查看目前語言的處理進度。要繼續中斷的任務，請使用相同的遊戲、版本和審閱輸入重新執行 `process`。已確認的來源檔案清單和相容的補丁資料可以沿用。執行更新時，工具會重新檢查在地化、比較來源檔案雜湊值，並在遊戲的 `backups/` 下備份被替換的版本相關輸出。

### 審閱輸入

命令列工具負責規則明確的處理。語義審閱和翻譯由 AI 助手或人工提供。分析完成後，從 `context/game-info.json` 取得目前 `sourceFingerprint`，從 `context/script-analysis.json` 取得腳本引用、穩定 ID 和原文。依檔案、場景或 ID 查詢相關證據。根據來源檔案參照，只讀取 `context/extracted-scripts/` 中快照的相關行。

審閱輸入應儲存在遊戲資料夾下並保持私密。工具檢查指紋及語言，以避免套用過期的在地化審閱。工作區會保留同一語言及指紋下已接受的審閱批次。

| 參數 | 所需欄位與內容 |
|---|---|
| `--translation-review` | `sourceFingerprint`、以完整原文為鍵的 `strings`，以及包含 `id`、原始說話者與文字配對、按同樣順序排列的譯文的對話記錄。可使用原文明確宣告的 ID 或 `script-analysis.json` 中從相符的編譯腳本核實的 `compiledId`。其他 ID 需要提供可讀翻譯範本中的 `templateSource` 和對應對話的來源參照。 |
| `--walkthrough-review` | `sourceFingerprint`、`outputLanguage` 和 `choices`。`choices` 以穩定的選擇 ID 或選項 ID 為鍵，分別記錄選擇提示或選項文字。可選的 `routes`、`chapters`、`achievements`、`annotations` 用於提供有證據支援的攻略內容。 |

來源參照包含相對於遊戲腳本資料夾的 `file`、從 1 開始計數的 `line` 和可選的 `label`。章節包含 `id`、`title` 和 `choiceIds`。選項註解包含 `choiceId`、`optionId` 和 `evidence`，還可提供攻略資料架構中的 `recommendations`、`consequences` 或 `flags`。記錄每項建議所依據的腳本證據，略過證據不足的判斷。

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

### 公開補丁目錄

[在 GitHub Pages 查看公開補丁目錄](https://wesleywmg2609.github.io/renpy-workspace/)

在 Google Cloud 專案中啟用 Drive API，建立公開 API 金鑰，並限制它只能用於 Drive API 和網站來源。將 Drive 資料夾設為「知道連結的任何人」可檢視，在 `website/config.mjs` 填寫資料夾 ID、選用的資源金鑰及公開 API 金鑰。在 GitHub 的 **Settings → Pages** 選擇 **GitHub Actions** 後部署。手動將 ZIP 上傳到 Drive 的 `遊戲/版本/語言.zip`，也可按遊戲提供 `metadata.json`。網站重新整理時會讀取最新檔案。詳細設定、目錄格式、配額及發佈說明見[公開補丁目錄指南](guidelines/patch-catalogue.md)。

### 儲存庫結構

| 路徑 | 內容 |
|---|---|
| `.agents/skills/` | 供 AI 助手使用的七項工作流程技能 |
| `AGENTS.md` 和 `config.json` | 工作規則與輸出語言設定 |
| `assets/` | 共享樣式表和腳本 |
| `scripts/` | 命令列工具、來源檔案查找與擷取、解析、在地化、架構驗證和流程協調 |
| `templates/` 和 `schemas/` | 渲染範本、資料範例和帶版本的架構 |
| `website/` | 靜態公開補丁目錄及 Drive 設定 |
| `.github/` | Pages 部署工作流程及公開檔案打包程式 |
| `guidelines/` | 簡體中文在地化規範 |
| `tests/fixtures/` | 用於測試的範例 Ren'Py 來源檔案和在地化 |
| `games/` | 存放遊戲版本、產物及私人備份 |

Git 會忽略個別遊戲的檔案。加入忽略規則前已追蹤的檔案仍會繼續追蹤。請單獨備份遊戲資料夾、私密審閱輸入、產生的檔案和瀏覽器進度。

#### 範本結構

範例位於 `templates/data/context/`、`templates/data/translation/` 和 `templates/data/walkthrough/`。檔名使用產物的基本名稱，去除語言後綴後以 `.example.json` 結尾。例如 `translation/review.example.json` 對應 `schemas/translation-review.schema.json` 及遊戲的 `translation/review.zh-cn.json`。渲染範本仍位於 `templates/translation/`、`templates/walkthrough/` 和 `templates/documentation/`。攻略預覽把選項範例和 `templates/walkthrough/preview-translations.json` 的在地化文字合用。共用的 CSS 和 JavaScript 位於 `assets/`，設計指南位於 `templates/DESIGN.md`。

使用 Node.js 22 或更新版本執行 `node --test tests/catalogue.test.mjs`。Python 測試也會檢查範例架構、匯入及部署檔案隔離。

### 備份與還原

受保護的產物會逐檔備份到遊戲的 `backups/` 資料夾。新快照以 UTC 時間命名，例如 `20261201-143000`。同一秒內的備份會依序加上 `-000001`、`-000002` 等後綴，可按名稱排序。備份保留檔案在遊戲資料夾中的原始相對路徑。

每個快照的 `manifest.json` 記錄建立時間、遊戲名稱、可辨識的備份版本、語言及發起操作，並在 `files` 記錄原始路徑及對應的 SHA-256。相對路徑與內容相同的已驗證副本會沿用。如果無法建立或驗證所需的備份，受保護的檔案會留在原處。

還原前請暫停該遊戲的工作流程，依路徑、版本及語言找到快照。在 PowerShell 對備份檔案執行 `Get-FileHash -Algorithm SHA256 PATH`，並與清單中的雜湊比較。保留仍需使用的現用檔案，再將備份複製回清單列出的遊戲內相對路徑。相關產物應使用相同版本和來源指紋，還原後請執行對應的驗證命令。

既有的雜湊命名備份無需遷移。這類備份沒有清單，還原前應手動確認版本和內容。歷史備份由使用者管理。刪除歷史備份不影響現用產物，下次需要備份時會自動重建資料夾。Git 和 Pages 都會排除遊戲備份。

### 驗證

初始設定通過了範例工作區測試和六項技能的檔頭驗證。英語與簡體中文預覽曾在 Chrome 中從磁碟直接開啟，並通過了選項與路線篩選、主題切換、劇透顯示和搜尋、窄螢幕版面以及進度匯入與匯出的檢查。範例流程涵蓋證據引用、略過或產生補丁、按類別驗證、從處理進度繼續，以及不同語言的獨立輸出。初始設定時，遊戲庫只包含 Git 預留檔案。

### 驗證範圍與限制

解析器支援可讀的 Ren'Py 來源檔案和標準 RPA-3.0 封存檔中可讀的腳本。僅有編譯後的 RPYC 檔案、加密或未知格式、動態 Python 邏輯、複雜選單和介面，以及某些包含非字面值的 Ren'Py 語句，需要可信的來源檔案匯出或人工查核。對於只有編譯檔的版本，請將可信的可讀匯出放在遊戲的 `context/source-exports/` 下，並保留相對於 Ren'Py 遊戲資料夾的路徑結構，然後加上 `--source-export context/source-exports/VERSION`。工作區會一起檢查匯出檔案和原始檔案並計算指紋。請將擷取的來源檔案和審閱記錄保持私密。封存檔讀取器只讀取腳本，命令列工具不會啟動 Ren'Py 執行環境。

靜態選項、字面值條件、直接效果和具名的流程控制可作為證據。章節劃分、角色關係、複雜路線邏輯及需要結合上下文的翻譯仍需語義審閱。補丁產生器支援已辨識的原文字串、帶有經過確認的明確宣告的 ID 的簡單對話，以及 ID 和用字均與可信的可讀翻譯範本一致的連續簡單對話。複雜或未經確認的對話塊需要可信的翻譯範本和人工審閱。初始設定時未處理或執行任何實際遊戲。

有關引擎的對話與字串翻譯機制，請參閱 [Ren'Py 翻譯文件](https://www.renpy.org/doc/html/translation.html)。
