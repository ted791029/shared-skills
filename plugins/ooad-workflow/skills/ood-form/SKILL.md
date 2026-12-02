---
name: ood-form
description: 使用者已有察覺 Forces 的衝突表與主圖，要完全照模式卡的 Form 把衝突表上的模式套到主圖的衝突點並寫出對照表，或 ooad 委派套用模式，或 Ⓑ、Ⓓ 指出某個 C# 的套法違反設計原則或照卡畫的元素承接不了需求明寫的行為、要照卡修正那個 C#，或呼叫 /ood-form 時使用此 skill。要不要套模式、套哪個模式交由 ood-forces，設計原則的精煉交由 ood-refine，模組分層交由 ood-architecture，需求的逐句萃取交由 ooa，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 讀取輸入

1. READ 讀取主圖、這一輪的衝突表、交代的交接摘要與既有的對照表；有交接摘要時只讀 OOA 紀錄中衝突點出處那幾句的逐句紀錄、設計需求與知識表，沒有時讀整份 OOA 紀錄與需求原文；以 `Ⓑ-5` 或 `Ⓓ-6` 送回修正時另讀送回的發現；已在上下文中、之後也沒有被改過的檔案不重讀。
2. ASK 未指定主圖或衝突表，或衝突表沒有寫出要套的模式時詢問使用者。

### Phase 2 --- 對照 Form

1. THINK 依 [套用判準](rules/套用判準.md) 與 [forms](rules/baselines/forms/) 中衝突表的解方所列模式的檔案為每個 `C#` 把卡上的每個角色、操作與關係對到情境的元素。
2. THINK 依 [命名與追溯判準](rules/命名與追溯判準.md) 決定每個元素的名稱、`«C# 角色»` 與出處。
3. THINK 依 [依據與發現判準](rules/依據與發現判準.md) 判斷本步每個發現的發現類型，以及要決定的事是要問、設計決定還是推論前提。
4. ASK 有要問的問題時一次詢問使用者；被委派而不能問時停在這一步，把要問的問題寫進回報。

### Phase 3 --- 寫主圖與對照表

1. WRITE 依 [主圖判準](rules/主圖判準.md) 與 [main-diagram.puml](templates/main-diagram.puml) 與 [main-diagram.example.puml](templates/main-diagram.example.puml) 在本步的發現允許改圖時用 Edit 逐處改動主圖。
2. WRITE 依 [對照表判準](rules/對照表判準.md) 與 [form-mapping.md](templates/form-mapping.md) 與 [form-mapping.example.md](templates/form-mapping.example.md) 在 `ood-<主題>-reference/ood-<主題>-form.md` 新增本輪一節。

### Phase 4 --- 檢查與回報

1. DELEGATE 依 [check_form.py](scripts/check_form.py) 與 [腳本執行規範](rules/script-執行規範.md) 在有改圖時以本輪開始時的最新一版快照為改之前檢查主圖與對照表，以腳本的輸出為準，不讀腳本原始碼。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
3. DELEGATE 依 [save_snapshot.py](scripts/save_snapshot.py) 與 [腳本執行規範](rules/script-執行規範.md) 在有改圖時把主圖存成歷史的一版快照，以腳本的輸出為準，不讀腳本原始碼。
4. WRITE 回報主圖的改動與快照的版號、對照表本輪一節、本步的每個發現與它的發現類型、要問的問題、設計決定（決定與理由、另一種做法會改什麼、回到哪一步）與推論前提，並逐條列出對照表本輪一節每一處「和卡上不同」或兼任與它的理由。
