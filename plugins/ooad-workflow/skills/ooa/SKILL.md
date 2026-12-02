---
name: ooa
description: 使用者有一份需求文字，要依物件導向分析（OOA）詳細思路圖逐句萃取類別、物件、屬性、職責、行為、侷限與關係，產出 OOA 分析紀錄並建立主圖，或 ooad 送回缺口與指定的句子、要只重跑那幾句並補在主圖上，或呼叫者給了既有主圖與這次的需求、要增量萃取並補在主圖上，或待確認問題有了答案要回寫 OOA，或呼叫 /ooa 時使用此 skill。需求缺口的訪談交由 clarify，功能規格書的撰寫交由 specify，系統分析與介面文檔交由 system-analysis，物件導向設計交由 ood-refine，步驟之間的銜接交由 ooad。
---

## SOP

### Phase 1 --- 界定範圍

1. READ 讀取使用者指定的需求檔；重跑或回寫時另讀既有的 `ooa-<主題>.md`、主圖 `ood-<主題>.puml` 與送回的句子、原因或答案；增量時另讀呼叫者給的既有主圖與起始 S#。
2. ASK 依 [提問判準](rules/提問判準.md) 缺少需求檔、既有紀錄或送回的內容時詢問使用者。
3. DELEGATE 依 [save_snapshot.py](scripts/save_snapshot.py) 與 [腳本執行規範](rules/script-執行規範.md) 在增量時以 `--step 起點 --round 0` 把既有主圖存成起點快照 v1，以腳本的輸出為準，不讀腳本原始碼。
4. DELEGATE 依 [split_sentences.py](scripts/split_sentences.py) 與 [腳本執行規範](rules/script-執行規範.md) 在第一次萃取與增量時於需求檔旁寫出句子清單 `ooa-<主題>.sentences.md`、切句報告 `ooa-<主題>.split.json` 與命名對照草稿 `ooa-<主題>.names.md`（增量時以 `--start` 從呼叫者給的起始 S# 接續），以腳本的輸出為準，不讀腳本原始碼。
5. THINK 依 [前處理判準](rules/前處理判準.md) 與 [切句判準](rules/切句判準.md) 判斷切句報告列出的略過段落、合併記錄、設計需求句、章節標題與待確認，判斷有改動時回到 Step 4 以原檔行號加上參數與 `--overwrite` 重新切句。
6. THINK 依 [重跑判準](rules/重跑判準.md) 界定本次要萃取的句子。
7. WRITE 依 [委派判準](rules/委派判準.md) 與 [增量判準](rules/增量判準.md) 在第一次萃取與增量時補完命名對照草稿 `ooa-<主題>.names.md`。

### Phase 2 --- 逐句萃取

1. DELEGATE 依 [brief_ooa.py](scripts/brief_ooa.py) 與 [腳本執行規範](rules/script-執行規範.md) 與 [委派判準](rules/委派判準.md) 在第一次萃取與增量時把本次的句子分批，為每批在需求檔旁寫入委派交代檔 `ooa-<主題>.brief-<k>.md`，以腳本的輸出為準，不讀腳本原始碼。
2. DELEGATE 依 [ooa-sentence](../ooa-sentence/SKILL.md) 與 [委派判準](rules/委派判準.md) 委派不可詢問使用者的 sub-agent 萃取本次的句子：第一次萃取與增量時每批同時委派、只送出腳本輸出的那一句交代，各自寫入 `ooa-<主題>.part-<k>.md`；重跑時只委派一個，直接寫入 `ooa-<主題>.md`。
3. DELEGATE 依 [merge_ooa.py](scripts/merge_ooa.py) 與 [腳本執行規範](rules/script-執行規範.md) 在第一次萃取與增量時把片段檔依句號順序合併成含標頭與彙整章節骨架的 `ooa-<主題>.md`，並列出腳本沒能自動修正的跨批問題，以腳本的輸出為準，不讀腳本原始碼。
4. WRITE 依 [委派判準](rules/委派判準.md) 與 [增量判準](rules/增量判準.md) 在第一次萃取與增量時修正合併輸出列出的跨批問題。

### Phase 3 --- 彙整模型

1. DELEGATE 依 [compose_ooa.py](scripts/compose_ooa.py) 與 [腳本執行規範](rules/script-執行規範.md) 在第一次萃取，或存第一版快照前要重組時由逐句紀錄在需求檔旁組出主圖 `ood-<主題>.puml` 的類別、成員、線與每個操作的附註底稿，以腳本的輸出為準，不讀腳本原始碼。
2. WRITE 依 [模型彙整判準](rules/模型彙整判準.md) 與 [增量判準](rules/增量判準.md) 與 [class-diagram.puml](templates/class-diagram.puml) 與 [class-diagram.example.puml](templates/class-diagram.example.puml) 在主圖寫入或改寫本次萃取的句子的類別、成員、線、行為附註與類別附註，並移除只依刪除的句子存在的元素。
3. WRITE 依 [紀錄彙整判準](rules/紀錄彙整判準.md) 與 [重跑判準](rules/重跑判準.md) 與 [ooa-analysis.md](templates/ooa-analysis.md) 與 [ooa-analysis.example.md](templates/ooa-analysis.example.md) 與 [OOA 詳細思路圖](rules/baselines/ooa-詳細思路圖.md) 在 `ooa-<主題>.md` 填上合併留下的〔待填〕，並寫入或更新逐句紀錄以外的其他章節。

### Phase 4 --- 檢查與交接

1. DELEGATE 依 [check_ooa.py](scripts/check_ooa.py) 與 [腳本執行規範](rules/script-執行規範.md) 與 [未驗證判準](rules/未驗證判準.md) 檢查 `ooa-<主題>.md` 與主圖上本次萃取的句子的元素，重跑、回寫或增量時以開始時的最新一版快照（增量是起點快照）為比對，以腳本的輸出為準，不讀腳本原始碼。
2. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
3. DELEGATE 依 [save_snapshot.py](scripts/save_snapshot.py) 與 [腳本執行規範](rules/script-執行規範.md) 在主圖有改動時把主圖存成歷史的一版快照（第一次萃取與增量是 OOA 第 1 輪，第 n 次重跑是第 n+1 輪），以腳本的輸出為準，不讀腳本原始碼。
4. WRITE 依 [發現判準](rules/發現判準.md) 回報產出、快照的版號、要問的問題、預設、推論前提與每個發現的發現類型。
