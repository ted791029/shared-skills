---
name: ood-refine
description: 使用者已有 OOA 建立的主圖與分析紀錄，要用驗收情境核對主圖、只用設計原則精煉主圖，或 ooad 委派初步精煉，或呼叫 /ood-refine 時使用此 skill。整份需求的逐句萃取交由 ooa，察覺 Forces 交由 ood-forces，依 Form 套用模式交由 ood-form，模組分層交由 ood-architecture，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 界定範圍

1. READ 讀取主圖、整份 OOA 紀錄、需求原文與驗收情境檔（沒有時略過）；增量時另讀起點快照與既有的對照表；已在上下文中、之後也沒有被改過的檔案不重讀；不讀其他主題的精煉紀錄。
2. ASK 未指定主圖時詢問使用者。
3. DELEGATE 依 [refine_scope.py](scripts/refine_scope.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 `uv run "<skill 目錄>/scripts/refine_scope.py" "<主圖>"`（增量時加 `--base "<起點快照>"`；主圖有 `C#` 時加 `--mapping "<對照表>"`）列出本輪要診斷的元素，以腳本的輸出為準，不讀腳本原始碼。
4. DELEGATE 依 [privatize_attributes.py](scripts/privatize_attributes.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 `uv run "<skill 目錄>/scripts/privatize_attributes.py" "<主圖>" --record "<紀錄>"`（加上和 Step 3 相同的範圍參數）把範圍內沒有可見度的屬性改成私有，取得它編的 `R#` 與改動表的那一列，以腳本的輸出為準，不讀腳本原始碼。

### Phase 2 --- 診斷

1. THINK 依 [範圍判準](rules/範圍判準.md) 與 [診斷判準](rules/診斷判準.md) 與 [診斷表](rules/baselines/診斷表.md) 與 [邊界判準](rules/邊界判準.md) 判斷範圍內每個元素與驗收情境缺口的改法（屬性私有已由 Phase 1 Step 4 處理；不做時寫成設計決定）；每個 `R#` 只決定原則、改動前、改動後與理由，不在思考中先擬附註全文。
2. ASK 依 [提問判準](rules/提問判準.md) 只在有要問的需求問題時詢問使用者，自己判斷時加入的知識記成推論前提；被委派而不能問時停在這一步，把要問的問題寫進回報。

### Phase 3 --- 寫紀錄與圖

1. WRITE 依 [紀錄判準](rules/紀錄判準.md) 與 [診斷表](rules/baselines/診斷表.md) 與 [refine-record.md](templates/refine-record.md) 與 [refine-record.example.md](templates/refine-record.example.md) 在 `ood-<主題>-reference/ood-<主題>-refine.md` 新增本輪一節，改動表含 Phase 1 Step 4 印出的那一列。
2. WRITE 依 [寫圖判準](rules/寫圖判準.md) 與 [診斷表](rules/baselines/診斷表.md) 與 [main-diagram.puml](templates/main-diagram.puml) 與 [main-diagram.example.puml](templates/main-diagram.example.puml) 照紀錄的改動表在主圖寫入本輪的改動。

### Phase 4 --- 檢查與回報

1. DELEGATE 依 [check_refine.py](scripts/check_refine.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 `uv run "<skill 目錄>/scripts/check_refine.py" "<主圖>" --record "<紀錄>" --base "<本輪開始時的最新一版快照>"`（有驗收情境時加 `--acceptance "<驗收情境檔或資料夾>"`；增量時加 `--scope-base "<起點快照>"`；主圖有 `C#` 時加 `--mapping`）檢查主圖與紀錄，以腳本的輸出為準，不讀腳本原始碼。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
3. DELEGATE 依 [save_snapshot.py](scripts/save_snapshot.py) 與 [腳本執行規範](rules/script-執行規範.md) 在本輪有新的 `R#` 時以 `uv run "<skill 目錄>/scripts/save_snapshot.py" "<主圖>" --step B --round <這一步的第幾輪>` 把主圖存成歷史的一版快照，以腳本的輸出為準，不讀腳本原始碼。
4. WRITE 回報主圖的改動與快照的版號、紀錄、驗收核對的結果、要問的問題、預設（`Q#`、預設、另一個答案會改什麼、回到哪一步）、設計決定（決定與理由、另一種做法會改什麼、回到哪一步）、推論前提與沒修好的問題。
