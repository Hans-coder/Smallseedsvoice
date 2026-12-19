# v0.9.0-preview.8 查核紀錄

2026-12-19，本機修正 Atarayo 漏收與前台名稱。

## 官方資料與修正

- KKTIX 主辦方 Atom feed 有三筆同名條目：主演唱會 `sbgr01`、VIP Upgrade 加購 `sbgr02`，以及另一筆票頁 `kbrte`。主演唱會詳情頁確認 2026-12-19 19:00、台北流行音樂中心・表演廳、一般票 TWD$2,600–3,800。
- `web/data/events.json` 加入主演唱會卡片，票價為 `NT$ 2,600 - 3,800`，官方入口指向 `sbgr01`；98 場中只有一筆 Atarayo 2026 台北場。
- KKTIX 預設先讀主辦方 Atom feed，排除 VIP 加購，並以演出、日期與場地去重。北流與台北小巨蛋分成不同場館。
- 前次自動流程的來源報告未能取得，因此只能確認「公開來源有活動，但當次發布資料缺少活動」，無法證明當次抓取、合併或發布的哪一步失敗。

## 驗證

- `./venv/bin/python -m unittest discover -s src/tests`：48 項通過。KKTIX 外部連線案例在本機無網路時會跳過實際抓取斷言；本版另有離線 Atom 回歸案例驗證主演唱會優先、VIP 加購排除與票頁去重。
- `./venv/bin/python scripts/audit_event_data.py --fail-on-critical`：98 場、0 項發布阻斷問題，另有 15 場列入資料補齊清單。
- 前端 inline JavaScript `node --check` 與 `git diff --check` 通過；程式邏輯確認當日活動在當天結束前仍會列出。
- 本機瀏覽器對 `127.0.0.1:8765` 的整個來源存取被自動審核拒絕，未完成手機與桌面視覺操作查核。需取得該本機來源的瀏覽器授權後再做畫面檢查。
