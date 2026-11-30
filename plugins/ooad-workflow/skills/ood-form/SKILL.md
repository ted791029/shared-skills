---
name: ood-form
description: 使用者已有察覺 Forces 的衝突表與設計藍圖，要完全照模式卡的 Form 把衝突表上的模式套到衝突點、產出新版設計藍圖與對照表，或 ooad 委派套用模式，或 Ⓑ 指出某個 C# 的套法違反設計原則、要照卡修正那個 C#，或呼叫 /ood-form 時使用此 skill。要不要套模式、套哪個模式交由 ood-forces，設計原則的精煉交由 ood-refine，模組分層交由 ood-architecture，需求的逐句萃取交由 ooa，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 讀取輸入

1. READ 讀取使用者指定的底圖、這一輪的衝突表、OOA 紀錄、需求原文與既有的對照表；以 `Ⓑ-5` 送回時另讀送回的發現。
2. ASK 未指定底圖或衝突表，或衝突表沒有寫出要套的模式時詢問使用者。

### Phase 2 --- 對照 Form

1. THINK 依 [套用判準](rules/套用判準.md) 與 [forms](rules/baselines/forms/) 中衝突表的解方所列模式的檔案為每個 `C#` 把卡上的每個角色、操作與關係對到情境的元素。
2. THINK 依 [命名與追溯判準](rules/命名與追溯判準.md) 決定每個元素的名稱、`«C# 角色»` 與出處。
3. THINK 依 [依據與發現判準](rules/依據與發現判準.md) 判斷本步每個發現的發現類型。
4. ASK 依據只是推論時詢問使用者。

### Phase 3 --- 寫藍圖與對照表

1. WRITE 依 [藍圖判準](rules/藍圖判準.md) 與 [design-blueprint.puml](templates/design-blueprint.puml) 與 [design-blueprint.example.puml](templates/design-blueprint.example.puml) 在本步的發現允許另存新版時於底圖旁另存 `ood-<主題>-v<n+1>.puml`。
2. WRITE 依 [對照表判準](rules/對照表判準.md) 與 [form-mapping.md](templates/form-mapping.md) 與 [form-mapping.example.md](templates/form-mapping.example.md) 在 `ood-<主題>-form.md` 新增本輪一節。

### Phase 4 --- 檢查

1. DELEGATE 依 [check_form.py](scripts/check_form.py) 與 [腳本執行規範](rules/script-執行規範.md) 在有另存新版時檢查新版藍圖與對照表。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
3. WRITE 回報新版藍圖、對照表本輪一節與本步的每個發現，並逐條列出新版檔頭每一處「和卡上不同」或兼任與它的理由。
