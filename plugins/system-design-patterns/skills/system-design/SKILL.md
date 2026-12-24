---
name: system-design
description: 使用者有一個系統的情境或需求，要知道架構上會遇到什麼問題、需要哪些解法（例如分片、快取、佇列、備份）與為什麼需要，或要判斷某個架構元件現在需不需要，或已有推導紀錄、要依缺口的答案或改變的條件接著推導，或其他 skill 委派推導系統設計，或呼叫 /system-design 時使用此 skill。類別與設計模式的設計交由 ooad，需求還沒釐清或不知道屬於哪個領域交由 consult，直接訪談使用者補齊需求交由 clarify，具體技術產品的研究與選定交由 technical-research，介面與實作計畫的規劃交由 system-analysis。
---

## SOP

### Phase 1 --- 界定起點

1. READ 讀取這次的需求、限制與數字；接續時另讀既有的推導紀錄與缺口的答案。
2. THINK 依 [情境判準](rules/情境判準.md) 整理起點的 Context，標出每個數字的依據。

### Phase 2 --- 推導（由同一個 agent 完成，不分給子代理，整份只推一遍）

1. THINK 依 [推導判準](rules/推導判準.md) 與 [系統設計關鍵句型](rules/baselines/系統設計關鍵句型.md) 掃過一次全部的解法，列出這次可能用到的候選。
2. THINK 依 [推導判準](rules/推導判準.md) 與 [系統設計關鍵句型](rules/baselines/系統設計關鍵句型.md) 一輪只處理一個 Problem，從候選與新的 Context 帶出的解法中推出 Solution 與新的 Context，直到沒有新的 Problem；接續時只重推受影響的輪次。
3. THINK 依 [推導判準](rules/推導判準.md) 全部推完後統一核對一次各輪的數字與假設。
4. THINK 找出答案不同就會改變解法的缺口。

### Phase 3 --- 寫紀錄與回報

1. WRITE 依 [derivation-record.md](templates/derivation-record.md) 與 [derivation-record.example.md](templates/derivation-record.example.md) 與 [系統設計關鍵句型](rules/baselines/系統設計關鍵句型.md) 一次寫完推導紀錄，有指定位置時存到該位置。
2. DELEGATE 依 [check_derivation.py](scripts/check_derivation.py) 與 [腳本執行規範](rules/script-執行規範.md) 檢查推導紀錄，沒有存檔時由標準輸入提供內容，以腳本的輸出為準，不讀腳本原始碼。
3. WRITE 檢查沒通過時修正後回到 Step 2，最多修兩次。
4. WRITE 回報結論、缺口與修兩次後仍沒通過的項目，沒有指定位置時在對話中回覆整份推導紀錄。
