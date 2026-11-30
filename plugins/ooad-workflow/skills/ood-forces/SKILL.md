---
name: ood-forces
description: 使用者已有設計藍圖（Ⓑ 的初版，或上一輪套完模式的新版），要用模式卡的關鍵句型察覺 Forces、對每個 Force 定位與分類、找出衝突與衝突點並決定要套哪個模式，或 ooad 委派察覺 Forces、要對新版藍圖再看一次，或帶著使用者對需求問題的答案要續接同一輪，或呼叫 /ood-forces 時使用此 skill。依 Form 改圖交由 ood-form，設計原則的精煉交由 ood-refine，模組分層交由 ood-architecture，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 界定候選

1. READ 讀取使用者指定的最新總版本藍圖與 OOA 紀錄；第 1 輪另讀 Ⓑ 的精煉紀錄，第 2 輪起另讀察覺紀錄、對照表與 OOA 被改動的句子；續接時另讀本輪被擋住的候選與使用者的答案。
2. ASK 未指定底圖，或第 2 輪起缺少對照表時詢問使用者。
3. DELEGATE 依 [scan_targets.py](scripts/scan_targets.py) 與 [腳本執行規範](rules/script-執行規範.md) 在第 2 輪起列出掃描表的目標與要重核的既有 Force。
4. THINK 依 [再看一次判準](rules/再看一次判準.md) 列出本輪的候選。

### Phase 2 --- 察覺 Forces

1. THINK 依 [察覺判準](rules/察覺判準.md) 與 [關鍵句型](rules/baselines/關鍵句型.md) 為每個候選定位、套句型、分類，並確認衝突、衝突點與解方的模式。
2. ASK 依 [提問判準](rules/提問判準.md) 有需要使用者決定的事時詢問使用者。
3. THINK 依 [依據與發現判準](rules/依據與發現判準.md) 決定本步每個發現的發現類型。

### Phase 3 --- 寫紀錄與衝突圖

1. WRITE 依 [紀錄判準](rules/紀錄判準.md) 與 [forces-record.md](templates/forces-record.md) 與 [forces-record.example.md](templates/forces-record.example.md) 與 [關鍵句型](rules/baselines/關鍵句型.md) 在 `ood-<主題>-forces.md` 新增本輪一節，或續接時補記。
2. DELEGATE 依 [gen_forces_diagram.py](scripts/gen_forces_diagram.py) 與 [腳本執行規範](rules/script-執行規範.md) 在依衝突圖判準需要畫圖時產生 `ood-<主題>-v<n>-forces.puml`。
3. WRITE 依 [衝突圖判準](rules/衝突圖判準.md) 與 [forces-diagram.puml](templates/forces-diagram.puml) 與 [forces-diagram.example.puml](templates/forces-diagram.example.puml) 在衝突圖寫入衝突點附註的行為與版面調整。

### Phase 4 --- 檢查

1. DELEGATE 依 [check_forces.py](scripts/check_forces.py) 與 [腳本執行規範](rules/script-執行規範.md) 檢查本輪的紀錄與衝突圖。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
