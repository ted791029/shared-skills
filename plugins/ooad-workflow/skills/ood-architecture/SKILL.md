---
name: ood-architecture
description: 使用者已有套完模式、迴圈已停止的主圖，要依「封裝變化」與「單向依賴」把類別分進模組、檢查模組之間的依賴並產出架構設定檔與模組圖，或 ooad 委派軟體架構設計、要對主圖改過的地方重做分模組，或呼叫者已決定模組劃分、只要寫架構設定檔與模組圖，或模組圖的類別太多、要把模組分區畫成視圖，或呼叫 /ood-architecture 時使用此 skill。要不要套模式交由 ood-forces，依 Form 改圖交由 ood-form，設計原則的精煉交由 ood-refine，需求的逐句萃取交由 ooa，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 讀取

1. READ 讀取主圖、OOA 紀錄的設計需求與知識表、需求原文、Ⓒ 前半的沒有衝突的候選與 Ⓒ 後半的對照表；重做時另讀架構紀錄的上一輪、上一輪的設定檔、上一輪沒有解決的發現與重做的原因；增量的第 1 輪另讀起點的設定檔；呼叫者給定模組劃分時只讀主圖與給定的劃分。
2. ASK 未指定主圖，或主圖有 `C#` 標記卻找不到對照表時詢問使用者。
3. DELEGATE 依 [list_dependencies.py](scripts/list_dependencies.py) 與 [腳本執行規範](rules/script-執行規範.md) 列出主圖的類別、依賴方向與附註裡的依賴候選，重做時另列和 Ⓓ 上一次看的那一版快照（增量的第 1 輪是起點快照）相比改過的類別，以腳本的輸出為準，不讀腳本原始碼。
4. THINK 呼叫者給定模組劃分時，只執行 Phase 2 Step 4 與 Phase 4 Step 4，不做分模組判斷、依賴檢查與紀錄。

### Phase 2 --- 分模組

1. THINK 依 [分模組判準](rules/分模組判準.md) 與 [思路圖Ⓓ](rules/baselines/思路圖Ⓓ.md) 把設計需求點名的每個主體對到它的核心概念模組。
2. THINK 依 [分模組判準](rules/分模組判準.md) 與 [思路圖Ⓓ](rules/baselines/思路圖Ⓓ.md) 為範圍內的每個類別填變因表並分進模組（不分出時寫成設計決定），範圍以外的類別沿用上一輪。
3. ASK 依 [提問判準](rules/提問判準.md) 只在有要問的需求問題時詢問使用者，自己判斷時加入的知識記成推論前提；被委派而不能問時停在這一步，把要問的問題寫進回報。
4. WRITE 依 [架構圖判準](rules/架構圖判準.md) 與 [思路圖Ⓓ](rules/baselines/思路圖Ⓓ.md) 與 [architecture-config.json](templates/architecture-config.json) 與 [architecture-config.example.json](templates/architecture-config.example.json) 與 [module-views.json](templates/module-views.json) 與 [module-views.example.json](templates/module-views.example.json) 在 `ood-<主題>-history/局部圖/v<n>-D-第<輪>輪-architecture.json` 寫入設定檔（含類別過多的模組的視圖分區）。

### Phase 3 --- 依賴檢查

1. DELEGATE 依 [list_dependencies.py](scripts/list_dependencies.py) 與 [腳本執行規範](rules/script-執行規範.md) 以設定檔與對照表列出跨模組的依賴、Level 0 依賴插件、插件之間的依賴、主體之間的依賴、模組之間的循環與每組模組配對的依賴者，以腳本的輸出為準，不讀腳本原始碼。
2. THINK 依 [依賴判準](rules/依賴判準.md) 與 [分模組判準](rules/分模組判準.md) 與 [思路圖Ⓓ](rules/baselines/思路圖Ⓓ.md) 與 [依據與發現判準](rules/依據與發現判準.md) 與 [發現類型](rules/baselines/發現類型.md) 判斷每項依賴的結論與本步每個發現的發現類型，要合併模組時回到 Phase 2 Step 4。
3. ASK 依 [提問判準](rules/提問判準.md) 只在依賴檢查有要問的問題時詢問使用者；被委派而不能問時停在這一步，把要問的問題寫進回報。

### Phase 4 --- 紀錄、檢查與回報

1. WRITE 依 [紀錄判準](rules/紀錄判準.md) 與 [architecture-record.md](templates/architecture-record.md) 與 [architecture-record.example.md](templates/architecture-record.example.md) 在 `ood-<主題>-reference/ood-<主題>-architecture.md` 新增本輪一節。
2. DELEGATE 依 [check_architecture.py](scripts/check_architecture.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 OOA 紀錄（主圖有 `C#` 時另加對照表）檢查設定檔與紀錄的本輪，以腳本的輸出為準，不讀腳本原始碼。
3. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
4. DELEGATE 依 [gen_mermaid.py](scripts/gen_mermaid.py) 與 [腳本執行規範](rules/script-執行規範.md) 與 [structure-module.mmd](templates/structure-module.mmd) 與 [structure-view.mmd](templates/structure-view.mmd) 由主圖與本輪的設定檔在 `局部圖/` 產出模組總覽、每個模組一張模組圖與有分區的模組的視圖，呼叫者給定模組劃分時加上 `--publish` 把模組圖、視圖與設定檔複製到主圖旁，以腳本的輸出為準，不讀腳本原始碼。
5. WRITE 回報產出的設定檔、模組圖、視圖與紀錄、本步的每個發現與它的發現類型、要問的問題、設計決定（決定與理由、另一種做法會改什麼、回到哪一步）與推論前提。
