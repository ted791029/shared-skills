---
name: ood-refine
description: 使用者已有 OOA 建立的主圖與分析紀錄，要只用設計原則精煉主圖，或 ooad 委派初步精煉、要對主圖上改過的地方或 Ⓓ 指出的依賴重跑精煉，或呼叫 /ood-refine 時使用此 skill。需求的逐句萃取交由 ooa，察覺 Forces 交由 ood-forces，依 Form 套用模式交由 ood-form，模組分層交由 ood-architecture，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 界定範圍

1. READ 讀取主圖、OOA 紀錄與需求原文；重跑時另讀 Ⓒ 後半的對照表、送回的原因與這一步上一次做完時的那一版快照。
2. ASK 未指定主圖，或重跑時缺少送回的原因時詢問使用者。
3. DELEGATE 依 [refine_scope.py](scripts/refine_scope.py) 與 [腳本執行規範](rules/script-執行規範.md) 列出本輪要診斷的元素：和這一步上一次做完時的那一版快照（增量的第 1 輪是起點快照）相比改過的元素、送回的發現指到的元素與照 Form 畫的元素，以腳本的輸出為準，不讀腳本原始碼。

### Phase 2 --- 診斷

1. THINK 依 [診斷判準](rules/診斷判準.md) 與 [診斷表](rules/baselines/診斷表.md) 與 [邊界判準](rules/邊界判準.md) 與 [重跑判準](rules/重跑判準.md) 與 [依據與發現判準](rules/依據與發現判準.md) 判斷範圍內每個元素的處理（不做時寫成設計決定），以及本步每個發現的發現類型。
2. ASK 依 [提問判準](rules/提問判準.md) 只在有要問的需求問題時詢問使用者，自己判斷時加入的知識記成推論前提；被委派而不能問時停在這一步，把要問的問題寫進回報。

### Phase 3 --- 寫圖與紀錄

1. WRITE 依 [寫圖判準](rules/寫圖判準.md) 與 [診斷表](rules/baselines/診斷表.md) 與 [main-diagram.puml](templates/main-diagram.puml) 與 [main-diagram.example.puml](templates/main-diagram.example.puml) 在主圖寫入本輪的改動。
2. WRITE 依 [紀錄判準](rules/紀錄判準.md) 與 [診斷表](rules/baselines/診斷表.md) 與 [refine-record.md](templates/refine-record.md) 與 [refine-record.example.md](templates/refine-record.example.md) 在 `ood-<主題>-reference/ood-<主題>-refine.md` 新增本輪一節。

### Phase 4 --- 檢查與回報

1. DELEGATE 依 [check_refine.py](scripts/check_refine.py) 與 [腳本執行規範](rules/script-執行規範.md) 以本輪開始時的最新一版快照為改之前，檢查主圖與紀錄，以腳本的輸出為準，不讀腳本原始碼。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
3. DELEGATE 依 [save_snapshot.py](scripts/save_snapshot.py) 與 [腳本執行規範](rules/script-執行規範.md) 在本輪有新的 `R#` 時把主圖存成歷史的一版快照，以腳本的輸出為準，不讀腳本原始碼。
4. WRITE 回報主圖的改動與快照的版號、紀錄、本步的每個發現與它的發現類型、要問的問題、設計決定（決定與理由、另一種做法會改什麼、回到哪一步）與推論前提。
