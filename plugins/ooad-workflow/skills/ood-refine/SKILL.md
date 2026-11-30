---
name: ood-refine
description: 使用者已有 OOA 的類別圖與分析紀錄，要只用設計原則把它精煉成初版設計藍圖，或 ooad 委派初步精煉、要對被改動的句子或 Ⓓ 指出的依賴在最新的設計藍圖上重跑精煉，或呼叫 /ood-refine 時使用此 skill。需求的逐句萃取交由 ooa，察覺 Forces 交由 ood-forces，依 Form 套用模式交由 ood-form，模組分層交由 ood-architecture，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 界定範圍

1. READ 讀取使用者指定的 OOA 類別圖、OOA 紀錄與需求原文；重跑時另讀最新的總版本、Ⓒ 後半的對照表與送回的原因。
2. ASK 未指定 OOA 產物，或重跑時缺少最新的總版本或送回的原因時詢問使用者。
3. DELEGATE 依 [refine_scope.py](scripts/refine_scope.py) 與 [腳本執行規範](rules/script-執行規範.md) 列出本輪要診斷的元素與 OOA 新抽出的元素。

### Phase 2 --- 診斷

1. THINK 依 [診斷判準](rules/診斷判準.md) 與 [診斷表](rules/baselines/診斷表.md) 與 [邊界判準](rules/邊界判準.md) 與 [重跑判準](rules/重跑判準.md) 與 [依據與發現判準](rules/依據與發現判準.md) 判斷範圍內每個元素與每個 OOA 新元素的處理，以及本步每個發現的發現類型。
2. ASK 依 [提問判準](rules/提問判準.md) 與 [診斷表](rules/baselines/診斷表.md) 有需要使用者決定的事時詢問使用者。

### Phase 3 --- 寫圖與紀錄

1. WRITE 依 [寫圖判準](rules/寫圖判準.md) 與 [design-blueprint.puml](templates/design-blueprint.puml) 與 [design-blueprint.example.puml](templates/design-blueprint.example.puml) 在 OOA 類別圖旁寫入本輪的設計藍圖。
2. WRITE 依 [紀錄判準](rules/紀錄判準.md) 與 [診斷表](rules/baselines/診斷表.md) 與 [refine-record.md](templates/refine-record.md) 與 [refine-record.example.md](templates/refine-record.example.md) 在 `ood-<主題>-refine.md` 新增本輪一節。

### Phase 4 --- 檢查

1. DELEGATE 依 [check_refine.py](scripts/check_refine.py) 與 [腳本執行規範](rules/script-執行規範.md) 檢查藍圖與紀錄。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
