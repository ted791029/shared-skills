---
name: ooa
description: 使用者有一份需求文字，要依物件導向分析（OOA）詳細思路圖逐句萃取類別、物件、屬性、職責、行為、侷限與關係，產出 OOA 分析紀錄與類別圖，或 ooad 送回指定的句子、要只重跑那幾句並重新彙整，或待確認問題有了答案要回寫 OOA，或呼叫 /ooa 時使用此 skill。需求缺口的訪談交由 clarify，功能規格書的撰寫交由 specify，系統分析與介面文檔交由 system-analysis，物件導向設計交由 ood-refine，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 界定範圍

1. READ 讀取使用者指定的需求檔；重跑或回寫時另讀既有的 `ooa-<主題>.md`、`ooa-<主題>.puml` 與送回的句子、原因或答案。
2. ASK 依 [提問判準](rules/提問判準.md) 缺少需求檔、既有紀錄或送回的內容時詢問使用者。
3. THINK 依 [前處理判準](rules/前處理判準.md) 與 [重跑判準](rules/重跑判準.md) 把需求切成依序編號的句子並界定本次要萃取的句子。

### Phase 2 --- 逐句萃取

1. DELEGATE 依 [ooa-sentence](../ooa-sentence/SKILL.md) 依句號順序逐批（每批約 10 句）委派一個不可詢問使用者的 sub-agent 萃取並寫入本批每句的紀錄，等它回報後才委派下一批。

### Phase 3 --- 彙整模型

1. WRITE 依 [模型彙整判準](rules/模型彙整判準.md) 與 [class-diagram.puml](templates/class-diagram.puml) 與 [class-diagram.example.puml](templates/class-diagram.example.puml) 在需求檔旁寫入 `ooa-<主題>.puml`。
2. WRITE 依 [紀錄彙整判準](rules/紀錄彙整判準.md) 與 [重跑判準](rules/重跑判準.md) 與 [ooa-analysis.md](templates/ooa-analysis.md) 與 [ooa-analysis.example.md](templates/ooa-analysis.example.md) 與 [OOA 詳細思路圖](rules/baselines/ooa-詳細思路圖.md) 在 `ooa-<主題>.md` 寫入或更新逐句紀錄以外的章節。

### Phase 4 --- 檢查與交接

1. DELEGATE 依 [check_ooa.py](scripts/check_ooa.py) 與 [腳本執行規範](rules/script-執行規範.md) 與 [未驗證判準](rules/未驗證判準.md) 檢查 `ooa-<主題>.md` 與 `ooa-<主題>.puml`。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
3. WRITE 依 [發現判準](rules/發現判準.md) 回報產出、未解決的待確認問題與每個發現的發現類型。
