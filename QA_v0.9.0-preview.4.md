# v0.9.0-preview.4 來源覆蓋檢查

檢查時間：2026-12-18（台灣時間）。本版程式已在本機修改，尚未重建正式活動快照或發布。

## 現有快照

原始 `web/data/events.json` 更新於 2026-12-18 01:13:04，共 65 場。依購票連結計算，StreetVoice 35 場、iNDIEVOX 30 場；KKTIX、tixCraft、Ticket Plus 都是 0 場。使用者提供的 Legacy 台中官方連結 `https://www.legacy.com.tw/article/page/taichung/3309` 沒有直接出現在快照，但對應的「SHADOWS x ENTH Presents. -EAZY- WINTER 2026」已以 iNDIEVOX 購票頁收錄，日期為 2026-12-20，場地為 Legacy Taichung。原卡片標題中的 `2026` 被 `clean_event_title` 刪掉，造成使用完整名稱搜尋時找不到。現已修正卡片標題並保留原收藏 ID。

## 已修正的程式原因

- KKTIX Atom `<published>` 是刊登時間，原程式卻當成演出日期並先過濾；現在從明確的活動欄位或詳情頁取得演出日期後才納入。
- iNDIEVOX 第二頁原被組成 `/activity&page=2`；現在正確使用 `?page=2`，最多讀取六頁，遇到重複頁即停。
- StreetVoice 無年份的日期原一律使用當年，跨年活動會被當成過期；現在依最近的未來日期判定年份，並將抓取窗口調整為 180 天。
- 日期解析現在能辨識星期、開演時刻與日期範圍。Ticket Plus 無有效連結的卡片會被排除。
- 每日流程會封存各來源抓取、去重後及發布數量與錯誤，讓來源為 0 的情況可查。
- 活動標題保留年份供顯示與搜尋；跨平台比對和既有活動 ID 使用原先的正規化形式。

## 驗證與限制

離線執行 30 個相關測試全數通過，包含 KKTIX 演出日期、iNDIEVOX 分頁與重複頁、StreetVoice 跨年、完整標題、價格與資料稽核。程式可編譯，`git diff --check` 通過。

在本機前台 `v0.9.0-preview.4` 輸入完整名稱 `SHADOWS x ENTH Presents. -EAZY- WINTER 2026`，畫面顯示恰好 1 場，卡片日期 2026-12-20、場地 Legacy Taichung、開演 18:30，並有 iNDIEVOX 購票連結。
輸入不存在的名稱時，畫面顯示 0 場、重設條件按鈕與 Threads 活動連結回報入口。

對更新後 65 場資料執行品質稽核：0 項發布阻斷問題，59 場仍有資料待查核（以缺演出時刻與缺數字票價為主）。

目前無法確認其他來源修正會讓正式站增加多少場，因為本機無法連接票務網站，瀏覽器自動審核也拒絕授予整個 tixCraft 及 Legacy 網域的存取權。這次 Legacy 範例能以使用者提供的名稱和既有 iNDIEVOX 資料交叉確認，但未能讀取 Legacy 頁面本身。KKTIX、tixCraft、Ticket Plus 原本為 0 的完整原因仍需要下一次正式抓取的來源報告判讀。
