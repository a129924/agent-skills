# swat-local-install 進度與驗收

## Workflow Stages

- [X] Plan-Reviewer 獨立審查落盤計畫。回修後判定 `approved`。
- [X] 核對 `dev` 基線與獨立 feature worktree，題目計畫已提交。
- [X] Implementer 完成四份 canonical skill 檔案。
- [X] 完成實機與受控案例。Reviewer 獨立複審判定 `approved`。
- [X] Phase 4.5 核對目標、平台、文件路徑與驗收證據。
- [X] 提交、push，並驗證 Draft PR [#137](https://github.com/a129924/agent-skills/pull/137) 開往 `dev`。

## Actionable Steps

1. 建立共用入口並依宿主和 Python 架構分流。
2. 用 uv 鎖定資料同步已確認的專用 venv。
3. 用同一支 Python 離線驗證 SWAT 的位置和版本。
4. 提供故障診斷和全新、既有環境的使用範例。

## Implementation Steps

- [X] 辨識宿主 OS、CPU 架構及選定 Python 的實際架構。讀取專案 `pyproject.toml`、鎖定檔與 Python 選版設定，確認 venv、適用版本及鎖定的 SWAT 發行物。
- [X] 以 `UV_PROJECT_ENVIRONMENT` 明確指定專用 venv，使用 `uv sync --locked --no-python-downloads`。新環境使用相容的原生 base Python。既有環境以同一解譯器、參數及 `--inexact --dry-run` 預檢，確認同步保留原環境及解譯器，且變更符合專案要求。
- [X] 用目標 venv 的 `bin/python -I` 離線匯入。核對 Python 路徑、版本、架構、venv 前綴、模組位置、套件 metadata 與鎖定版本。
- [X] 撰寫故障分流與範例，區分鎖定與版本條件、發行物不相容或無法取得、解譯器選錯、SWAT 或傳遞依賴缺失，以及動態載入錯誤。

## Handoff / Gate Notes

- Branch 為 `feat/andrew/swat-local-install`，基線為 `dev` 的 `8b3aa4c11670e933fabe774f787797d078854ba2`。
- 獨立審查初次發現：專案路徑切換失敗後仍可能執行 uv。兩段命令均改為 `cd` 成功才同步，新建環境於正式同步前再核對目標路徑。複審為 `approved`，零 blocking issues。
- 使用者授權同題目提交、push 及一個 Draft PR。GitHub 已確認 PR #137 是 Draft，等待人工審閱。

### 驗收證據

| 檢查 | 結果 |
| --- | --- |
| 全新虛擬環境 | macOS 26.5.2、arm64、CPython 3.9.21、uv 0.9.2。以 PoC 提交 `64127cafe224210362d12ca723a34e8a9696f6a3` 的暫存副本執行 `uv sync --locked --no-python-downloads --no-dev --python <native-python>`，使用隔離 cache。 |
| 離線匯入與未變更的鎖定資料 | 以暫存副本的 `.venv/bin/python` 執行文件原樣探針，SWAT module/metadata 皆為 1.17.2，模組位於該 venv 的 `lib/python3.9/site-packages/swat/`。兩份專案資料雜湊一致。 |
| 不相容 Python 版本 | 實際 CPython 3.9.21 對 `requires-python = ">=3.10"` 暫存案例執行 uv dry run，退出碼 2，錯誤指出目標版本與要求，目標 venv 未建立。 |
| 既有 venv 與失敗案例 | 既有 venv 的鎖定 dry run 顯示 `Would make no changes`。文件原樣探針分別定位選錯解譯器、正確但未安裝 SWAT 的空 venv。另驗證不存在的專案路徑不會執行 uv。 |
| 原生載入錯誤與其他平台 | 以靜態例證檢查診斷及分流。未在其他平台安裝或重現 native load error。 |
| 本機輔助工具 | Floorplan 藍圖包含六份檔案、零 endpoint。Archify 已通過 9/9 showcase 檢查，零錯誤、零警告。Graphify 無可用圖，定向核對入口、引用及既有 Docker skill。PR Lens 於取得已提交的實作 diff 後產生。 |

本機工具輸出與實測 logs 在 repo 外。CAS 連線、平台投影、穩定庫及 release 不屬本次驗收。
