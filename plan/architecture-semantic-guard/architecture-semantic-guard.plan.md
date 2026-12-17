# Architecture Semantic Guard — Topic Plan

## Goal / Outcome

**Goal**　建立跨語言、跨框架的獨立 skill，協助工程師與 Agent 以當前證據辨認角色、必要邊界及最小合理實作，維持設計意圖與用語的一致性。

**Non-Goal**　自動重構、領域建模、架構生成、完整架構／程式碼／安全審查，以及強制採用特定模式、SOLID、命名或實作配置。

## Scope

**In-Scope**　三份 canonical 文件、同題規劃與交付紀錄、受控案例、獨立審查，以及僅供本機審閱的工具產物。依使用者最新授權在 feature worktree 按題提交、push，並開一個目標為 `dev` 的 Draft PR，交人工審閱。

**Out-Of-Scope**　既有 skills、共用 Plan／Step／Verification／Promotion 契約、平台投影、runtime、工具設定、tracked inventory、穩定庫登錄、上傳圖資、merge、tag 與 release。

## Locked Decisions

- `architecture-semantic-guard` 專責角色、邊界與抽象決策，可獨立使用或被引用。新 skill 說明和 `semantic-first-design` 的 Python 單一歧義，以及和 `boundary-outcome-design` 的跨層結果轉譯如何分工。
- Canonical 文件採英文。入口採 `complexity: medium`、`risk_profile: [ambiguity_sensitive]`，提供六階段工作方式、八條防護、缺證據處理與四級審查發現。參考涵蓋五種邊界及 14 個角色，每個角色有六類指引。案例以 Python 與 TypeScript 走查。
- 五種邊界為語意、實作、抽象、生命週期及依賴。角色為 Factory、Provider、Loader、Reader、Writer、Adapter、Mapper、Resolver、Runner、Handler、Policy、Manager、Coordinator、Repository。每項說明責任、非責任、實作形式、所有權與生命週期、誤用、正反例。
- 六階段為脈絡探索、語意辨識、抽象評估、實作選擇、一致性審查、決策輸出。輸出涵蓋角色與責任、建議實作、抽象理由、其他方案、維護取捨、延後事項及發現，附契約、呼叫端或組裝證據。
- 八條 guard 為重查遞迴抽象、拒絕模式形式主義、指出語意漂移、拒絕推測性抽象、保留有價值的薄層、容許內聚職責共存、保護任務範圍及保護必要契約。已確認違反契約、必要邊界或授權才列 BLOCKING；有證據的漂移、遞迴或維護負擔列 WARNING；現況可接受且有較簡單作法列 SUGGESTION；有具體價值列 ACCEPTED。缺失證據若會改變必要邊界、公開契約或授權範圍，暫停該項決策，先交付其他有根據的觀察。
- 已獲使用者確認的對話規格是本題來源。選用的 `analysis/architecture-semantic-guard/requirements.md` 與 `analysis/architecture-semantic-guard/technical-spec.md` 均不存在。
- 以 `dev` 的 `e71b3ab4270718150e85174c276c219bf0cf440c` 建立 `feat/andrew/architecture-semantic-guard`，獨立工作樹位於 `/private/tmp/architecture-semantic-guard/worktree`。使用者指定先建立工作樹，規劃基線提交完成後才開始撰寫 skill。

## Boundaries / Exclusions

- **ReadOnly**　原 `dev` 工作樹、既有 tracked 檔案、治理、共用契約、既有 skills、投影、`README.md`、`VERSION`、inventory generator 與既有測試。
- **Written**　下表新增檔案，以及 `/private/tmp/architecture-semantic-guard/` 下的同題本機證據。
- **Modify**　既有 tracked 檔案零修改。回修限同題新增稿件。
- **Deleted**　零 tracked 檔案刪除。

## Status / Allowed Transitions

`planned` 需要獨立規劃審查及已提交的本題規劃基線。依現行流程從 `creator-in-progress` 至 `review-ready`，再到 `reviewer-in-progress` 與 `approved` 或 `needs-rework`。回修返回起草與獨立審查。獨立審查為 `approved` 後由 Main Agent 完成 Phase 4.5 契約核對，符合後進入 `publish-in-progress`。Staged 驗證通過且既有同題授權滿足 Stop Point 1 時，提交、push 並核實 Draft PR，進入 `pr-open`。核實 Draft PR 後交人工，實際結果記在 step 與 summary。

## Artifact Paths

| 精確路徑 | 負責角色 | 用途 |
| --- | --- | --- |
| `plan/architecture-semantic-guard/architecture-semantic-guard.plan.md` | Plan-Creator | 同題實作契約 |
| `plan/architecture-semantic-guard/architecture-semantic-guard.step.md` | Plan-Creator／各階段負責角色 | 進度與交接記錄 |
| `plan/architecture-semantic-guard/architecture-semantic-guard.summary.md` | Main Agent | 驗收證據與人工交接 |
| `plan/architecture-semantic-guard/architecture-semantic-guard.review-log.md` | Plan-Creator 初始化／審查者記錄判定／Main Agent 記錄路由 | 審查證據控制回修或再審時建立 |
| `skills/architecture-semantic-guard/SKILL.md` | Implementer | 入口、決策流程、防護與驗證 |
| `skills/architecture-semantic-guard/reference.md` | Implementer | 邊界與角色詞彙 |
| `skills/architecture-semantic-guard/examples.md` | Implementer | 成對案例、上下文衝突、證據與輸出 |

本機證據根為 `/private/tmp/architecture-semantic-guard/`。

- Floorplan 使用 `floorplan-workspace/docs/prd.md`，在 `floorplan-workspace/floorplan/` 產出 `plan.json`、`architecture.json`、`index.html` 和離線 `review.html`。
- Archify 寫入 `archify/` 的 `workflow.json`、`workflow.html`、`validate.json`、`deliver.json` 及 visual-check 回執、contact sheet 與截圖。
- PR Lens 寫入 `pr-lens/` 的 `diff.patch`、`provenance.json`、`graph.json` 及 `rendered/` 的 manifest 和 SVG。缺少已提交 head 時保留含新增稿件的實際工作區 diff，圖列為待補。
- Inventory 輸出為 `acceptance/skills-inventory.jsonl`。Graphify 來源與所有工具的證據索引記在 `tool-status.md`。

## Implementation Steps

1. 撰寫三份文件並連結參考與案例。保留專案合理用語、語意有價值的薄層、內聚的責任及必要契約。以證據檢查遞迴、形式主義、推測性抽象及語意漂移。
2. 以受控案例驗證判斷、分級及缺證據停點。用既有 generator 產生暫存 inventory。
3. 提供 Show-me 檔案責任圖、Floorplan 藍圖和 Archify 靜態流程。Graphify 僅查可驗證既有圖，缺圖時定向讀來源。PR Lens 待真實已提交的 head 後用 merge-base diff 製圖，先驗證後渲染。工具產物與缺項如實留證。

```mermaid
flowchart LR
    A["SKILL.md：判斷流程"] --> B["reference.md：角色與邊界"]
    A --> C["examples.md：判斷案例"]
```

## Validation / Acceptance Checks

| TestCase | 可查證結果 |
| --- | --- |
| 結構與寫入範圍 | 三份 skill 文件及明列規劃紀錄，零既有 tracked 檔案變更。Metadata、章節及相對連結一致。暫存 inventory 恰一筆此 skill。 |
| 同一契約跨語言 | Python、TypeScript 案例採同一語意判斷，可選不同實作。指出 Factory／Provider 遞迴，接受有語意的薄層、真的生命週期與合理職責共存。 |
| 證據與範圍 | 遵循合理專案用語，有證據的漂移得以分級。缺重要契約或所有權時只暫停受影響的決策。必要公開契約、安全、隔離、生命週期保留。 |
| 本機圖資 | Floorplan 三文件、零端點與零未歸類，檢視離線 HTML。Archify 9/9、零錯誤與警告，記下 spec 與 artifact 的 SHA-256，以同一 HTML digest 執行 visual-check（1440×900、1600×1000、1920×1080、2048×1320），獨立記錄人工深淺色檢視。Graphify 0.9.73 每次以 `GRAPHIFY_NO_AUTO_REFRESH=1` 呼叫。PR Lens 0.11.0 對真 base/head 的圖通過 validate、render 及 manifest 核對。 |

獨立 Reviewer 判定 skill，工具缺項單獨記錄。交付前驗證 staged 變更及 Phase 4.5 契約。

## Reviewer Handoff

```json
{
  "verdict": "approved|needs-rework",
  "blocking_issues": [],
  "copilot_feedback_triage": {"ADDRESS": [], "DISCUSS": [], "SKIP": []}
}
```

## Post-merge / release actions

Stable-library intent 為 absent。README、VERSION、post-merge release 與 tag 均在範圍外。Draft PR 交由人工審閱後停止。

## Open Questions / Unresolved Items

產品與交付決策已鎖定。實際驗收、工具結果及 PR 狀態記錄於 step 與 summary。
