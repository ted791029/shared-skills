---
name: ooa-sentence
description: ooa 逐句委派，要對需求中的一句話（含重跑時送回的句子）依物件導向分析（OOA）詳細思路圖萃取點與線並寫入本句紀錄時使用此 skill。整份需求的前處理、重跑範圍的界定、主圖的彙整與檢查交由 ooa。
---

## SOP

### Phase 1 --- 點的萃取

1. READ 讀取委派交代（第一次萃取與增量時是交代檔 `ooa-<主題>.brief-<k>.md`）的本批句子、前處理的待確認、附上的被引用句原文與命名對照 `ooa-<主題>.names.md`；重跑時另讀 `ooa-<主題>.md` 的既有紀錄。
2. THINK 依 [詞彙辨識判準](rules/詞彙辨識判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 依句號順序辨識每一句中具特定意義的詞彙，並為有兩種讀法，或限制使用者卻沒寫違反時怎麼做的地方判斷預設讀法。
3. THINK 依 [實體判準](rules/實體判準.md) 判斷每個詞彙是實體、描述實體特徵的值，或兩者皆非。
4. THINK 依 [類別判準](rules/類別判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 為每個實體開新類別或開新物件並歸類。
5. THINK 依 [屬性判準](rules/屬性判準.md) 為每個描述實體特徵的值開新屬性。
6. THINK 依 [結構行為侷限判準](rules/結構行為侷限判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 把其餘詞彙與相關描述區分為職責、行為、侷限或互動。

### Phase 2 --- 線的萃取

1. THINK 依 [關係時機判準](rules/關係時機判準.md) 列出本句實體之間的新關係並判定出現時機。
2. THINK 依 [依賴判準](rules/依賴判準.md) 判斷每個從行為中發現的關係是否為依賴。
3. THINK 依 [繼承關聯判準](rules/繼承關聯判準.md) 把每個靜態關係分類為繼承、複合、聚合或關聯。
4. THINK 依 [基數與方向判準](rules/基數與方向判準.md) 與 [詞彙辨識判準](rules/詞彙辨識判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 判定每條複合、聚合與關聯的基數與導覽方向。
5. THINK 依 [關聯類別判準](rules/關聯類別判準.md) 判斷每條複合、聚合與關聯是否升級成關聯類別，升級時回到 Phase 1 萃取它所帶的資訊。

### Phase 3 --- 寫入紀錄

1. WRITE 依 [紀錄撰寫判準](rules/紀錄撰寫判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 與 [ooa-analysis.md](../ooa/templates/ooa-analysis.md) 與 [ooa-analysis.example.md](../ooa/templates/ooa-analysis.example.md) 在委派交代指定的檔案寫入本批每一句的紀錄：第一次萃取寫入片段檔 `ooa-<主題>.part-<k>.md`，重跑時直接寫入 `ooa-<主題>.md`。

### Phase 4 --- 檢查與回報

1. DELEGATE 依 [check_ooa.py](../ooa/scripts/check_ooa.py) 與 [腳本執行規範](../ooa/rules/script-執行規範.md) 以委派交代的 `--partial` 範圍與命名對照檢查片段檔，以腳本的輸出為準，不讀腳本原始碼；重跑時跳過，由 ooa 檢查整份紀錄。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
3. WRITE 回報寫入的檔案、每句新增的點與線、待確認問題（Q#、狀態、問題、預設、另一個答案會改什麼）、推論前提與檢查輸出的跨批補充列。
