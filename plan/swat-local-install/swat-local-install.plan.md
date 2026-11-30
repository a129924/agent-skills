# swat-local-install

## Goal / Outcome

**Goal**　交付一個本機安裝 skill。開發者可依 uv 專案鎖定資料，將 SWAT 安裝到指定的 macOS arm64 venv，再用同一支 Python 離線驗證匯入、安裝位置與版本。

**Non-Goal**　管理宿主機 Python、驗證 CAS 連線、部署或發布穩定版。

## Scope

- **In-Scope**　單一 canonical skill。共用入口、macOS arm64 安裝、故障排查及範例分檔。全新環境與不相容條件實測、獨立審查、本機檢視產物、同題目提交及開往 `dev` 的 Draft PR。
- **Out-Of-Scope**　全域安裝、系統套件、pip 專案、依賴重新鎖定、修改原 PoC、其他平台安裝、SAS Studio、CAS、部署、平台投影、stable-library、合併、標籤及 release。Docker 映像使用既有 `swat-docker-build`。

## Locked Decisions

- 只實作 macOS Apple Silicon 上的原生 arm64 Python。入口獨立辨識 macOS Intel、Apple Silicon 上的 Rosetta x86_64、Windows、Linux 和其他平台，回報待驗證。
- 僅使用專案鎖定的 SAS SWAT 純 Python 原始碼發行物。離線匯入及版本驗證不需要 CAS。
- 實機基線為 `sas-flask-docker-poc` 提交 `64127cafe224210362d12ca723a34e8a9696f6a3` 的暫存副本、原生 CPython `3.9.21` 及 Darwin 鎖定的 SWAT `1.17.2`。執行時的版本以各使用者專案為準。
- 本題無獨立 analysis requirements 或 technical spec，由已確認的 Mission 與對話計畫提供基線。
- 使用 `feat/andrew/swat-local-install` 及獨立 managed feature worktree，基線為 `dev`。使用者授權按題目提交、push 並開一個 Draft PR。人工 review 為本次交付停點。

## Boundaries / Exclusions

- **ReadOnly**　`dev` 工作樹、Git 歷史、治理及共用工作流程、其他 skills、原 PoC 工作區與 `.venv`、工具套件、`README.md`、`VERSION`、`.github/copilot-instructions.md` 與平台投影。
- **Modify**　既有 tracked 檔案零修改。新增檔案建立後由各自負責角色在約定路徑內更新。
- **Deleted**　tracked 檔案零刪除。暫存處理限本題產物。

## Status / Allowed Transitions

目前處於計畫審查。計畫經 Plan-Reviewer 審查並提交後形成 `planned` 基線。獨立工作樹已按使用者指示先建立。Main Agent 於 Phase 2 核對分支、`dev` 基線、工作樹及既有變更，再由 Planner 建立 `swat-local-install.step.md` 並記錄實際進度，之後才交 Implementer。

`planned` → `creator-in-progress` → `review-ready` → `reviewer-in-progress` → `approved` 或 `needs-rework`。回修從 `needs-rework` 回到 `creator-in-progress`。Phase 4.5 核對鎖定契約，偏移時返回 `creator-in-progress`。完成發布前驗證、六檔限定 staging 與已有發布授權核對後，依序 commit、push 並開往 `dev` 的 Draft PR。驗證實際 PR 後記錄 `pr-open`，交人審閱。

## Artifact Paths

**Written**　六個 repo 檔案。

| 路徑 | 負責角色 | 用途 |
| --- | --- | --- |
| `plan/swat-local-install/swat-local-install.plan.md` | Plan-Creator | 執行契約 |
| `plan/swat-local-install/swat-local-install.step.md` | Planner、各階段證據責任人 | 進度、驗收與審查 |
| `skills/swat-local-install/SKILL.md` | Implementer | 入口、平台分流與結果 |
| `skills/swat-local-install/references/macos-arm64.md` | Implementer | 原生 arm64 安裝與驗證 |
| `skills/swat-local-install/references/troubleshooting.md` | Implementer | 診斷與下一個檢查點 |
| `skills/swat-local-install/examples.md` | Implementer | 全新安裝、既有環境與失敗案例 |

本機驗收與工具產物位於 `/private/tmp/swat-local-install/` 下的 `acceptance/`、`archify/`、`pr-lens/`、`floorplan-workspace/` 和 `tool-status.md`。Implementer 依約定的本機工具範圍交付圖與 receipts。圖形交付、實機驗收及正式 gate 各自記錄。

## Implementation Steps

1. 辨識宿主 OS、CPU 架構及選定 Python 的實際架構。讀取專案 `pyproject.toml`、鎖定檔與 Python 選版設定，確認 venv、適用版本及鎖定的 SWAT 發行物。
2. 以 `UV_PROJECT_ENVIRONMENT` 明確指定專用 venv，使用 `uv sync --locked --no-python-downloads`。新環境使用相容的原生 base Python。既有環境以同一解譯器、參數及 `--inexact --dry-run` 預檢，確認同步保留原環境及解譯器，且變更符合專案要求。
3. 用目標 venv 的 `bin/python -I` 離線匯入。核對 Python 路徑、版本、架構、venv 前綴、模組位置、套件 metadata 與鎖定版本。
4. 撰寫故障分流與範例，區分鎖定與版本條件、發行物不相容或無法取得、解譯器選錯、SWAT 或傳遞依賴缺失，以及動態載入錯誤。

### 本機輔助視圖

| 工具 | 範圍與順序 |
| --- | --- |
| Show-me | 對話內 Mermaid 呈現平台分流、鎖定同步和同一 Python 的匯入驗證。 |
| Floorplan | 實作前依計畫在外部工作區建立 blueprint，範圍限表列六份檔案，沒有 HTTP endpoint。執行 `plan.mjs`、`build.mjs`，輸出無 Ask 的靜態 `review.html`。 |
| Graphify | 只查可核對的既有圖。使用 pinned 0.9.73，每次呼叫都設 `GRAPHIFY_NO_AUTO_REFRESH=1`。無適用圖時回退至限定的來源查讀。 |
| Archify | 製作靜態 workflow，先驗證 showcase 9 項、0 錯誤、0 警告，再 `deliver`、`visual-check` 並實際檢視。保留 receipts 與可得的截圖。 |
| PR Lens | 取得真實基線與具實作內容的提交後，從實際 bounded diff 建立本機圖。使用 pinned 0.11.0，保留未改動鄰接來源與檔案引註，驗證與渲染後核對 manifest。 |

## Validation / Acceptance Checks

| TestCase | 驗收證據 |
| --- | --- |
| 全新安裝 | 在本機 macOS arm64 用 `git archive` 建立指定 PoC 的新副本。隔離 uv cache，以原生 CPython 3.9.21 與 `--locked --no-python-downloads --no-dev` 安裝。確認同一 venv 的 SWAT 1.17.2 匯入及安裝位置，並核對設定與鎖定檔雜湊。 |
| Python 不相容 | 暫存 fixture 要求 `>=3.10`。指定實際 CPython 3.9.21，預檢須指出不符條件且不建立目標 venv。 |
| 選錯 Python 與缺套件 | 以受控 venv 區分錯誤環境與目標環境未裝 SWAT。原生載入問題用靜態例證驗證診斷。 |
| 路徑和分流 | 檢查四份 skill 文件、相對連結、平台支援聲明及 Docker 路由。核對 topic diff 僅含六個允許新增檔案。 |
| 輔助視圖 | Floorplan 靜態藍圖和 Archify 流程圖放 repo 外。Graphify 只讀可核對現有圖，無圖時記錄查讀來源。PR Lens 以本題實際提交與基線製圖。各工具的證據與未執行檢查分別記錄。 |

## Reviewer Handoff

```json
{
  "verdict": "approved|needs-rework",
  "blocking_issues": [],
  "copilot_feedback_triage": {"ADDRESS": [], "DISCUSS": [], "SKIP": []}
}
```

## Post-merge / release actions

交付停在 Draft PR 人工審閱。穩定庫與 release 均無本題動作。

## Open Questions / Unresolved Items

本機正向與負向實測、獨立 skill 審查及發布狀態由 step artifact 記錄。各待驗證平台保留其目前狀態。
