# 實驗工作區

每個實驗使用獨立的 `E###/` 目錄。在該目錄的 README 記錄事前判準、重現步驟、觀察結果與限制。實驗結果與「本輪驗證是否完成」分開記錄，以免把完成的負向驗證誤讀為能力已通過。

| 實驗 | 驗證問題 | 結果 |
| --- | --- | --- |
| [E001 · Codex 重用 OpenSSH 控制 socket](E001/README.md) | 原權限是否允許 Codex 跨回合重用已登入的 SSH master？ | 失敗。首輪觀察到 socket 存取被拒，本輪驗證已完成。 |

[可行性驗證總覽](VALIDATION-SUMMARY.md) 列出 E001 的合併結果，以及不同權限條件下的兩項補充驗證。原始紀錄保留各自的證據與適用範圍。

## Topic 2 採用進度

`ssh-ops` Skill 已隨 PR #133 合併至 `dev`。首輪實機驗收通過原生 `$ssh-ops` 載入、真實單檔下載與 master 失效停機。結果適用於本次實測設定，完整設定矩陣仍待驗收。 [PR #133](https://github.com/a129924/agent-skills/pull/133) · [採用與實機驗收](VALIDATION-SUMMARY.md#採用狀態)

## ssh-ops 遠端操作擴充

PR #134 已合併至 `dev`，加入逐次授權的遠端指令、資料夾下載與遮蔽密碼登入入口。該版透過 Terminal master 完成外部 SSH 單檔下載，受限沙箱內的遮蔽視窗回報 `gui-unavailable`。外部 Docker 操作仍待驗收。 [PR #134](https://github.com/a129924/agent-skills/pull/134) · [該版驗收結果](VALIDATION-SUMMARY.md#ssh-ops-遠端操作擴充)

## macOS SSH 工作階段介面

PR #136 已合併至 `dev`，新增原生 SSH Session App。實機驗收通過 App 內主機驗證與密碼登入、在原 Codex 對話跨回合貼回交接碼、執行一次獲授權的外部唯讀指令，以及確認關線。Worker 退出修正另以本機 loopback 驗證正常完成與執行中中斷。 [PR #136](https://github.com/a129924/agent-skills/pull/136) · [驗收結果](VALIDATION-SUMMARY.md#macos-ssh-工作階段介面)

## SWAT Docker 建置與本機驗證

`swat-docker-build` 已隨 PR #135 合併至 `dev`。`linux/amd64` 全新建置與離線匯入通過。`linux/ppc64le` 在 Docker Desktop 模擬環境以獨立測試映像通過離線匯入，完整應用映像與實體機上的 CAS 連線仍待驗證。 [PR #135](https://github.com/a129924/agent-skills/pull/135) · [驗證結果](VALIDATION-SUMMARY.md#swat-docker-建置與本機驗證)

## SWAT 本機安裝與離線驗證

`swat-local-install` 已隨 PR #137 合併至 `dev`。macOS Apple Silicon 上，以原生 CPython `3.9.21` 在全新 uv 專案虛擬環境安裝並離線匯入 SWAT `1.17.2`。既有環境的 dry run 與不相容 Python 的診斷也已驗證。其他平台安裝及 CAS 連線未實測。 [PR #137](https://github.com/a129924/agent-skills/pull/137) · [驗證結果](VALIDATION-SUMMARY.md#swat-本機安裝與離線驗證)
