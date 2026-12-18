# v0.9.0-preview.7 設計與操作檢查

2026-12-18，本機 `http://127.0.0.1:8765/` 預覽；正式站仍為 `v0.9.0-preview.6`。

## 實際操作

- 桌面 1280px 與手機 390px、320px 檢視首頁與活動卡；320px 文件寬度為 320px，沒有橫向溢出，地區篩選維持單列。
- 搜尋 `SHADOWS` 後顯示 1 場，場館列同步顯示 `Legacy Taichung 1`；搜尋框只有一個清除入口。
- 畫廊、時間軸均完整顯示 `【Damien Rice "O' 25th Anniversary tour -Taipei】`；`PENTAGON 10th Anniversary Tour <101010> in TAIPEI` 的尖括號也正常顯示。
- Damien Rice 卡片的「複製標記好友文字」可完成；PENTAGON 的收藏、想衝篩選及移除收藏可完成。
- 網頁頁尾顯示 `v0.9.0-preview.7`。

## 程式檢查

- 前端 inline JavaScript 以 `node --check` 通過。
- `git diff --check` 通過。
- 初次誤用系統 Python 執行測試，因未安裝 `bs4` 與 `google.genai` 出現 7 個匯入錯誤。兩者原本已列於 `requirements.txt`；此 checkout 的 `venv/` 因受 Git 忽略而未隨程式碼提供。
- 依 README 建立 `venv/` 並安裝 `requirements.txt` 後，使用 `./venv/bin/python -m unittest discover -s src/tests` 執行，46 項測試全數通過，包含版本一致性。虛擬環境中確認 `beautifulsoup4 4.15.0` 和 `google.genai` 可匯入。
- 測試過程中的外部 KKTIX 抓取仍受本機網路與 Playwright 瀏覽器執行檔限制，相關測試的斷言已通過；這次結果不等於完成即時外部來源驗證。本次未改抓取或摘要程式。

## 驗證範圍

這是內部操作與視覺檢查，尚未由台灣 18–26 歲使用者測試。活動資料仍以各官方頁面為最終依據；服務長期目標是擴大演唱會與音樂祭來源，現階段不宣稱完整收錄。
