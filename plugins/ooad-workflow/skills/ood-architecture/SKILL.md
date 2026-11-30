---
name: ood-architecture
description: 使用者已有套完模式、迴圈已停止的最新總版本設計藍圖，要依「封裝變化」與「單向依賴」把類別分進模組、檢查模組之間的依賴並產出最終版架構模型檔與檢視檔，或 ooad 委派軟體架構設計、要對 Ⓑ 或 Ⓒ 產生的新總版本整個重做一輪，或呼叫 /ood-architecture 時使用此 skill。要不要套模式交由 ood-forces，依 Form 改圖交由 ood-form，設計原則的精煉交由 ood-refine，需求的逐句萃取交由 ooa，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 讀取

1. READ 讀取使用者指定的最新總版本、OOA 紀錄的設計需求與知識表、需求原文、Ⓒ 前半的沒有衝突的候選與 Ⓒ 後半的對照表；重做時另讀架構紀錄的上一輪與重做的原因。
2. ASK 未指定最新的總版本，或藍圖有 `C#` 標記卻找不到對照表時詢問使用者。
3. DELEGATE 依 [list_dependencies.py](scripts/list_dependencies.py) 與 [腳本執行規範](rules/script-執行規範.md) 列出藍圖的類別、依賴方向與附註裡的依賴候選。

### Phase 2 --- 分模組

1. THINK 依 [分模組判準](rules/分模組判準.md) 與 [思路圖Ⓓ](rules/baselines/思路圖Ⓓ.md) 把設計需求點名的每個主體對到它的核心概念模組。
2. THINK 依 [分模組判準](rules/分模組判準.md) 與 [思路圖Ⓓ](rules/baselines/思路圖Ⓓ.md) 為每個類別填變因表並分進模組。
3. ASK 依 [提問判準](rules/提問判準.md) 有需要使用者決定的事時詢問使用者。
4. WRITE 依 [架構圖判準](rules/架構圖判準.md) 與 [思路圖Ⓓ](rules/baselines/思路圖Ⓓ.md) 與 [architecture-config.json](templates/architecture-config.json) 與 [architecture-config.example.json](templates/architecture-config.example.json) 在藍圖旁寫入 `ood-<主題>-v<n>-architecture.json`。

### Phase 3 --- 依賴檢查

1. DELEGATE 依 [list_dependencies.py](scripts/list_dependencies.py) 與 [腳本執行規範](rules/script-執行規範.md) 以設定檔與對照表列出跨模組的依賴、Level 0 依賴插件、插件之間的依賴、主體之間的依賴、模組之間的循環與每組模組配對的依賴者。
2. THINK 依 [依賴判準](rules/依賴判準.md) 與 [分模組判準](rules/分模組判準.md) 與 [思路圖Ⓓ](rules/baselines/思路圖Ⓓ.md) 與 [依據與發現判準](rules/依據與發現判準.md) 與 [發現類型](rules/baselines/發現類型.md) 判斷每項依賴的結論與本步每個發現的發現類型，要合併模組時回到 Phase 2 Step 4。
3. ASK 依 [提問判準](rules/提問判準.md) 有需要使用者決定的事時詢問使用者。

### Phase 4 --- 產生與紀錄

1. DELEGATE 依 [gen_architecture.py](scripts/gen_architecture.py) 與 [腳本執行規範](rules/script-執行規範.md) 依設定檔產生模型檔與檢視檔。
2. WRITE 依 [紀錄判準](rules/紀錄判準.md) 與 [architecture-record.md](templates/architecture-record.md) 與 [architecture-record.example.md](templates/architecture-record.example.md) 在 `ood-<主題>-architecture.md` 新增本輪一節。

### Phase 5 --- 檢查

1. DELEGATE 依 [check_architecture.py](scripts/check_architecture.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 OOA 紀錄（藍圖有 `C#` 時另加對照表）檢查設定檔、模型檔、檢視檔與紀錄的本輪。
2. WRITE 修正檢查發現的問題後回到 Phase 4 Step 1，直到檢查通過。
