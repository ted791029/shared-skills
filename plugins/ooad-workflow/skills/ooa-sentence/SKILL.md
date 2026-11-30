---
name: ooa-sentence
description: ooa 逐句委派，要對需求中的一句話（含重跑時送回的句子）依物件導向分析（OOA）詳細思路圖萃取點與線並寫入本句紀錄時使用此 skill。整份需求的前處理、重跑範圍的界定、最終模型的彙整與檢查交由 ooa。
---

## SOP

### Phase 1 --- 點的萃取

1. THINK 依 [詞彙辨識判準](rules/詞彙辨識判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 辨識本句中具特定意義的詞彙。
2. THINK 依 [實體判準](rules/實體判準.md) 判斷每個詞彙是實體、描述實體特徵的值，或兩者皆非。
3. THINK 依 [類別判準](rules/類別判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 為每個實體開新類別或開新物件並歸類。
4. THINK 依 [屬性判準](rules/屬性判準.md) 為每個描述實體特徵的值開新屬性。
5. THINK 依 [結構行為侷限判準](rules/結構行為侷限判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 把其餘詞彙與相關描述區分為職責、行為、侷限或互動。

### Phase 2 --- 線的萃取

1. THINK 依 [關係時機判準](rules/關係時機判準.md) 列出本句實體之間的新關係並判定出現時機。
2. THINK 依 [依賴判準](rules/依賴判準.md) 判斷每個從行為中發現的關係是否為依賴。
3. THINK 依 [繼承關聯判準](rules/繼承關聯判準.md) 把每個靜態關係分類為繼承、複合、聚合或關聯。
4. THINK 依 [基數與方向判準](rules/基數與方向判準.md) 與 [詞彙辨識判準](rules/詞彙辨識判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 判定每條複合、聚合與關聯的基數與導覽方向。
5. THINK 依 [關聯類別判準](rules/關聯類別判準.md) 判斷每條複合、聚合與關聯是否升級成關聯類別，升級時回到 Phase 1 萃取它所帶的資訊。

### Phase 3 --- 寫入紀錄

1. WRITE 依 [紀錄撰寫判準](rules/紀錄撰寫判準.md) 與 [OOA 詳細思路圖](../ooa/rules/baselines/ooa-詳細思路圖.md) 與 [ooa-analysis.md](../ooa/templates/ooa-analysis.md) 與 [ooa-analysis.example.md](../ooa/templates/ooa-analysis.example.md) 在 `ooa-<主題>.md` 寫入本句紀錄。
2. WRITE 回報本句新增的點、線、待確認問題與寫入的位置。
