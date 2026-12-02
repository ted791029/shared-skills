---
name: ood-forces
description: 使用者已有精煉過的主圖，要用模式卡的關鍵句型察覺 Forces、對每個 Force 定位與分類、找出衝突與衝突點並決定要套哪個模式，或 ooad 委派察覺 Forces、要對主圖改過的地方再看一次，或帶著使用者對需求問題的答案要續接同一輪，或呼叫 /ood-forces 時使用此 skill。依 Form 改圖交由 ood-form，設計原則的精煉交由 ood-refine，模組分層交由 ood-architecture，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 界定候選

1. READ 讀取主圖與交代的交接摘要；有交接摘要時只讀 OOA 紀錄中候選出處那幾句的逐句紀錄、設計需求與知識表，沒有時讀整份 OOA 紀錄；第 1 輪另讀 Ⓑ 的精煉紀錄；增量時（主圖歷史有 `v1-起點-第0輪.puml`）另讀這份起點快照；第 2 輪起另讀察覺紀錄、對照表與 OOA 被改動的句子；續接時另讀本輪被擋住的候選與使用者的答案；同一個子代理接續上一步時，已在上下文中、之後也沒有被改過的檔案（判準、句型、樣板、範例與自己寫過的紀錄）不重讀。
2. ASK 未指定主圖，或第 2 輪起缺少對照表時詢問使用者。
3. DELEGATE 依 [scan_targets.py](scripts/scan_targets.py) 與 [腳本執行規範](rules/script-執行規範.md) 在第 2 輪起列出掃描表的目標、和這一步上一次看的那一版快照相比有變動的元素、送回的發現指到的元素與要重核的既有 Force，以腳本的輸出為準，不讀腳本原始碼。
4. THINK 依 [再看一次判準](rules/再看一次判準.md) 與 [察覺判準](rules/察覺判準.md) 列出本輪的候選，第 1 輪另從設計需求與原文明寫的限制補上 Ⓑ 的清單沒列的候選。

### Phase 2 --- 察覺 Forces

1. THINK 依 [察覺判準](rules/察覺判準.md) 與 [關鍵句型](rules/baselines/關鍵句型.md) 為每個候選先分型，只拿那一型的卡套句型、定位、分類，並確認衝突、衝突點與解方的模式。
2. ASK 依 [提問判準](rules/提問判準.md) 有 A 類需求問題時詢問使用者。
3. THINK 依 [依據與發現判準](rules/依據與發現判準.md) 決定本步每個發現的發現類型。

### Phase 3 --- 寫紀錄與衝突圖

1. WRITE 依 [紀錄判準](rules/紀錄判準.md) 與 [forces-record.md](templates/forces-record.md) 與 [forces-record.example.md](templates/forces-record.example.md) 與 [關鍵句型](rules/baselines/關鍵句型.md) 在 `ood-<主題>-reference/ood-<主題>-forces.md` 新增本輪一節，或續接時補記。
2. DELEGATE 依 [gen_forces_diagram.py](scripts/gen_forces_diagram.py) 與 [腳本執行規範](rules/script-執行規範.md) 在依衝突圖判準需要畫圖時為每組衝突各產生一張 `ood-<主題>-history/局部圖/v<n>-C前-第<輪>輪-衝突<k>.puml`，以腳本的輸出為準，不讀腳本原始碼。
3. WRITE 依 [衝突圖判準](rules/衝突圖判準.md) 與 [forces-diagram.puml](templates/forces-diagram.puml) 與 [forces-diagram.example.puml](templates/forces-diagram.example.puml) 在每張衝突圖寫入衝突點附註的行為。

### Phase 4 --- 檢查與回報

1. DELEGATE 依 [check_forces.py](scripts/check_forces.py) 與 [腳本執行規範](rules/script-執行規範.md) 檢查本輪的紀錄與每張衝突圖，以腳本的輸出為準，不讀腳本原始碼。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
3. WRITE 依 [依據與發現判準](rules/依據與發現判準.md) 回報產出、發現、要問的問題、預設與推論前提。
