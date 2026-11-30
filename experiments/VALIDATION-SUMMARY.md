# 可行性驗證總覽

[實驗工作區](README.md) · [E001 原始紀錄](E001/README.md)

## 2026-11-27 · SSH 控制連線

[PR #131](https://github.com/a129924/agent-skills/pull/131) 已合併至 `dev`，合併提交為 `4058339167baaf316692fb2ec2e50110824d9827`。Topic 標籤為 `ssh-feasibility-pr131`。

| 條件 | 觀察 | 判定與限制 |
| --- | --- | --- |
| E001 · 原 Codex 權限 | 使用者端確認 master 運行，Codex 首輪對控制 socket 的存取遭拒。檢查和查詢均回傳 `255`，無遠端身分輸出。依事前判準停止。 | **失敗，本輪驗證已完成。** 第二輪及手動關線後重試未執行。原結論適用當時的權限設定。 |
| 補充驗證 · 指定 socket 的唯讀 profile | 起初曾在第二輪逾時。重新建立 master 後，兩個獨立回合的檢查與查詢皆回傳 `0`。Mux 診斷確認使用同一 master，身分輸出一致。手動關線後，socket 消失。原查詢使用本機 `/usr/bin/false` 並以 `255` 結束，無遠端輸出。 | **成功。** 證據限本機 macOS Codex 與單一已授權 socket 的測試設定。 |
| 補充驗證 · 按需下載的一次性沙箱 | CLI 已開啟後才提出下載。唯讀基線只放行指定 socket 與指定本機暫存目的地，直接網路關閉。下載 **63,319 bytes**，兩端 SHA-256 一致，本機檔案模式為 `0600`。 | **成功。** 觀察來自一次側對話實測。遠端強制唯讀依賴 SSH 伺服器的帳號或 SFTP 權限。 |

## 採用狀態

Topic 2 的 `ssh-ops` Skill 與範例已通過獨立審查和本機受控驗證。PR #133 已合併至 `dev`，合併提交為 `d9b75776ef081d954da0d6612d157e0e871e2fdc`，本機 Topic 標籤為 `ssh-ops-download-pr133`。 [PR #133](https://github.com/a129924/agent-skills/pull/133) · [合併時的採用紀錄](../docs/feasibility-adoption.md)

### 2026-11-27 · 正式 Skill 實機驗收

| 案例 | 觀察 | 判定 |
| --- | --- | --- |
| 原生載入 | 在既有 macOS Codex 對話明確呼叫 `$ssh-ops`。兩份安裝檔內容與 `d9b7577` 一致。 | 通過 |
| 真實單檔下載 | 以預設 SSH 設定和當次唯讀沙箱重用指定 socket。下載前後確認為同一 master。成品為 **63,319 bytes**，兩端 SHA-256 一致，本機模式為 `0600`。 | 通過 |
| master 失效 | 使用者送出 `-O exit` 後，使用同一 socket 重試。控制檢查回傳 `255` 且無標準輸出，socket 已不存在。操作在 master 檢查階段停止，無替代連線、新檔或新增暫存。原成品的雜湊與權限再次核對一致。 | 通過 |

觀察環境為 macOS、Codex CLI `0.172.0` 與 OpenSSH `10.2p1`。實測使用預設 SSH 設定，master 的登入方式未記錄。通過結論限本次實測條件，預設設定與 `-F` 搭配密碼或金鑰的完整矩陣仍待驗收。

## ssh-ops 遠端操作擴充

2026-11-30，PR #134 合併至 `dev`，合併提交為 `0dc73d28a2047a5b0a82c75ac23a921d07f49a84`。本機 Topic 標籤為 `ssh-ops-remote-actions-pr134`。這次擴充涵蓋逐次授權的非互動遠端指令、資料夾下載與當次登入。 [PR #134](https://github.com/a129924/agent-skills/pull/134) · [實作與驗收契約](../plan/ssh-ops-remote-actions/ssh-ops-remote-actions.plan.md)

| 案例 | 觀察 | 判定 |
| --- | --- | --- |
| 本機回歸與 loopback SSH | 實作版以 loopback OpenSSH 和一次性 Codex 沙箱驗證指令執行、單檔與資料夾下載，以及 master 失效停機。合併前的 `df1f992` 通過 27 項測試、Pyright、Ruff 與 CLI `inspect` 冒煙測試。 | 通過各自的受控案例。 |
| Codex Skill 探索 | Codex App Server 在隔離工作區列出新版 Skill，檔案 SHA-256 與 `df1f992` 一致。使用者層仍同時列出舊版。 | 探索通過。既有對話的原生呼叫仍待驗證。 |
| 桌面遮蔽視窗 | 以一次性 Codex 沙箱執行新版登入，回報 `gui-unavailable`。該次改由使用者在 Terminal 建立 SSH master。 | 遮蔽視窗受阻，尚未驗證輸入密碼時的秘密隔離。 |
| 外部 SSH 單檔下載 | 以 `df1f992` 和預設 SSH 設定，在停用直接網路的一次性沙箱內重用指定的 Terminal master。下載成品為 **63,319 bytes**，兩端 SHA-256 一致，本機模式為 `0600`。 | 通過本次外部主機的單檔案例。 |

PR #134 的外部驗收涵蓋單檔下載。後續唯讀指令的實機證據見下節。外部資料夾下載與 Docker 操作仍待驗收。

## macOS SSH 工作階段介面

2026-11-30，PR #136 合併至 `dev`，合併提交為 `485596e38eaf2ca1095c9aeb36c80a21d4efc8b3`。本機 Topic 標籤為 `ssh-session-ui-pr136`。原生 SSH Session App 在驗證主機後接收密碼。原 Codex 工具程序以一次性交接碼接手已授權的操作，由受管操作程序重用當次 master。 [PR #136](https://github.com/a129924/agent-skills/pull/136) · [實作與驗收契約](../plan/ssh-session-ui/ssh-session-ui.plan.md)

| 案例 | 觀察 | 判定與限制 |
| --- | --- | --- |
| 外部主機實機驗收 | 使用者在 App 內完成主機驗證與密碼登入，在原 Codex 對話的下一個回合貼回交接碼。原工具程序執行一次 `hostname && id -un`，回傳預期主機與帳號，結束碼為 `0`。App 顯示「連線已關閉」，本機確認當次 SSH 控制 socket 與租約已移除。 | **端到端驗收通過。** 適用於一台已授權主機、一個帳號與當次唯讀指令。 |
| 權限隔離 | 受控 loopback 驗證原生 askpass 與受管交接，拒絕無關的同 UID 程序。兩層沙箱各自只放行指定的 Unix socket，直接網路與未核准寫入遭拒。下載 profile 只開放核准的目的目錄。 | **受控案例通過。** 寫入與拒絕行為以本機測試資料驗證。 |
| Worker 退出與中斷 | 修正前重現 Python 結束時的 `SIGABRT`。提交 `5cf8af3` 修正後，受管 loopback 的正常完成與派送後中斷分別回傳 `0` 與 `1`。中斷維持「結果未確認」，兩次皆確認 worker、master、socket 與租約已回收。修正後的兩次測試沒有新增 Python 崩潰紀錄。 | **受控回歸通過。** 退出修正的驗證範圍為本機 loopback。 |
| 分段交接碼與合併後回歸 | 提交 `c4bb7f3` 讓 client 在持續監看 socket 與逾時的同時，累積分段輸入至換行才驗證。實際 pipe 將交接碼分三次寫入，確認只兌換一次。合併後重跑 Ruff、35 項 Python 測試與 2 項 Swift 測試。 | **分段輸入與合併後檢查通過。** |

完整的外部密碼留存稽核、不同 SSH 設定矩陣，以及外部資料夾下載與 Docker 操作仍待驗證。

## SWAT Docker 建置與本機驗證

2026-11-30，PR #135 合併至 `dev`，合併提交為 `0318c34ea6d3969378b8f53716a224ac1331fadd`。本機 Topic 標籤為 `swat-docker-build-pr135`。Skill 依容器映像的目標 OS 分流，提供 Linux 建置、既有映像驗證與排錯。 [PR #135](https://github.com/a129924/agent-skills/pull/135) · [Skill 原始檔](../skills/swat-docker-build/SKILL.md)

| 案例 | 觀察 | 判定與限制 |
| --- | --- | --- |
| `linux/amd64` 全新建置 | 從 PoC 提交 `64127ca` 以 `--no-cache` 建置。`docker image inspect` 確認架構，以同一映像 ID 在無網路容器中成功匯入 SWAT，版本 `1.17.2` 與鎖定檔一致。 | **建置與離線匯入通過。** |
| `linux/ppc64le` 離線匯入 | 在 Docker Desktop 模擬環境，以 Debian Python 3.11 建立獨立測試映像。沿用嘉義提交 `caca138` 鎖定且通過 SHA-256 核對的 REST-only SWAT。確認映像架構後，以同一映像 ID 離線匯入，版本為 `1.13.3`。 | **離線匯入通過。** 證據限該測試映像及模擬環境。 |
| `linux/ppc64le` 完整嘉義配方 | 原配方在編譯 `httptools` 時缺少 `gcc`。暫存 builder 補齊 C／C++ 工具後，`httptools` 與 `ujson` 編譯完成。NumPy 與 pandas 仍在編譯時，獨立映像已通過匯入，因此停止完整建置。 | **完整應用映像仍待驗證。** 實體機執行與 CAS 連線留待後續驗收。 |

## SWAT 本機安裝與離線驗證

2026-11-30，PR #137 合併至 `dev`，合併提交為 `7978da8285311906e8608a965fd9b4d855c7b5de`。本機 Topic 標籤為 `swat-local-install-pr137`。首版提供 macOS Apple Silicon 原生 arm64 的 uv 專案安裝、離線匯入與本機排錯。 [PR #137](https://github.com/a129924/agent-skills/pull/137) · [Skill 原始檔](../skills/swat-local-install/SKILL.md) · [驗收證據](../plan/swat-local-install/swat-local-install.step.md#驗收證據)

| 案例 | 觀察 | 判定與限制 |
| --- | --- | --- |
| 全新虛擬環境 | 在 macOS `26.5.2` arm64 使用 PoC 提交 `64127ca` 的暫存副本、原生 CPython `3.9.21` 與 uv `0.9.2` 依鎖定資料安裝。以該 venv 的 Python 離線匯入，模組位於 venv 內，模組與發行物版本均為 `1.17.2`。`pyproject.toml` 與 `uv.lock` 的雜湊在安裝前後一致。 | **鎖定安裝與離線匯入通過。** |
| 既有環境預檢 | 在已安裝的 venv 執行鎖定 dry run，uv 回報 `Would make no changes`。 | **預檢通過。** 此案例只涵蓋 dry run。 |
| 不相容 Python | 對要求 `>=3.10` 的暫存專案指定 CPython `3.9.21`。uv 回傳 `2` 並指出版本衝突，目的 venv 未建立。 | **拒絕不相容環境符合預期。** |
| 解譯器與套件排查 | 受控案例區分選錯 Python 與正確 venv 未裝 SWAT，並確認專案路徑不存在時未執行 uv。 | **受控案例通過。** 原生載入錯誤僅以靜態例證檢查。 |

實測結果限本次原生 macOS arm64 設定。macOS Intel、Rosetta、Windows、Linux、其他平台的安裝，以及 CAS 連線均未實測。
