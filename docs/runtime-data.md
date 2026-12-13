# 執行期資料與重建（Runtime Data & Rebuild）

本文件說明 edgars-mcp 哪些檔案屬於「執行期產物」、為什麼不入版控，以及從乾淨 clone
重建（rebuild）與驗證的最小步驟。

## 1. 已移出版控的執行期產物

| 路徑 | 內容 | 產生方式 |
|---|---|---|
| `agents-starter/.wrangler/**` | wrangler dev / miniflare 的本機狀態：`state/v3/**` sqlite（含 `-shm`、`-wal`）、`tmp/**` bundle | 在 starter 專案執行 `wrangler dev` 時自動產生。注意：本 repo 並沒有 `agents-starter` 的原始碼，這個目錄只剩外洩的本機狀態，因此整個目錄從 HEAD 移除 |
| `*.bak`、`*.bak-*`、`*.bak.*` | 2026-10-04 的手動備份快照（`server_http.py`、`test_server_http.py`、`mcp_upstreams.py`、`README.md`） | 人工建立；非來源真相 |
| `logs/cache-trace-rotation-status.json` | cache-trace 輪替狀態 | `scripts/Run-CacheTraceRotation.ps1` 每次執行都會重寫 |

這些檔案仍然存在於 git 歷史中（本次沒有改寫歷史）；只是從 HEAD 移除，之後不再追蹤。

## 2. 為什麼要分離

- **狀態是機器專屬的**：`.wrangler` 內是 miniflare 的本機快取與 Durable Object 狀態，
  每台機器不同。提交後會讓 `git status` 因日常啟動而變髒，review 與 rebase 都被雜訊干擾。
- **clone 會帶入過期狀態**：`-wal` / `-shm` 與舊 bundle 跟著 clone 走，可能造成
  `wrangler dev` 讀到別台機器的殘留狀態。
- **體積與重複**：`.wrangler` 的 `ProxyServerWorker.js.map`（183 KB）與 sqlite 檔
  （155 KB）讓 repo 變大；`.bak` 與現行檔案高度重複，也是 duplicate/dead-code 訊號來源。
- **降低外洩面**：本機狀態與備份檔可能夾帶環境資訊；不追蹤可避免不小心提交。

## 3. 從乾淨 clone 重建與驗證

Python MCP server（Linux / macOS / Windows 皆可）：

```bash
git clone https://github.com/edgarstool/edgars-mcp.git
cd edgars-mcp
python3 -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt # 或只裝 mcp 即可跑離線測試
python -m unittest discover -v
```

只跑本輪新增、完全不需上游的測試：

```bash
python -m unittest test_mcp_protocol_http test_runtime_state_hygiene -v
```

Worker（`agents-starter/`）不需要還原任何 `.wrangler` 檔案，repo 內也沒有可執行的 starter 原始碼：
被移除的只是本機狀態。若真的需要該 starter，請從它原本的來源取得，不要在 repo 內重建
`.wrangler`。

Windows 正式啟動流程（`scripts/start-mcp.ps1`、排程工作）不變；被移除的檔案本來就
不在啟動鏈上。

## 4. 既有工作區的遷移步驟

1. 先在自己的機器確認沒有未提交的變更：`git status`。
2. 若你刻意需要保留舊的 `.wrangler` 本機狀態或 `.bak` 快照，先把它們複製到 repo 之外
   （例如 `G:\AI_WORK_512\backup\`），再 `git pull`。
3. `git pull` 會把這些已不追蹤的檔案從工作區刪除；這是預期行為。輪替狀態檔下次執行
   `Run-CacheTraceRotation.ps1` 會重建；`.wrangler` 只屬於外部 starter，本 repo 不需重建。
4. 不要用 `git checkout -- <file>` 把舊產物還原回版控；需要舊版程式碼時改用
   `git show <舊 commit>:<path>`。

## 5. 回歸保護

- `test_runtime_state_hygiene.py`：確認上述路徑被 `.gitignore` 覆蓋，且 `git ls-files`
  沒有任何 `.wrangler/`、`.bak.*` 或輪替狀態檔。若有人再次提交，測試會失敗。
- `test_mcp_protocol_http.py`：用本機暫時埠啟動真正的 HTTP transport，依序跑
  `initialize`、`notifications/initialized`、`tools/list`、`tools/call`（`echo`、未知工具），
  並驗證壞 JSON 與缺少 bearer token 的正常錯誤處理，不需要任何上游或憑證。
