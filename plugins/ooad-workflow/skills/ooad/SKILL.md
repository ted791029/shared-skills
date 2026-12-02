---
name: ooad
description: 使用者有一份需求文字，要依物件導向分析（OOA）與物件導向設計（OOD）詳細思路圖走完 OOA、Ⓑ、Ⓒ、Ⓓ 的迴圈得到最終版設計，或已有 OOA 的分析紀錄與主圖要接著做 OOD，或呼叫者已有主圖、要依新增或變更的需求增量跑迴圈，或某一步回報了發現、要決定下一步回到哪裡，或要接續既有的迴圈紀錄，或呼叫 /ooad 時使用此 skill。需求的逐句萃取、重跑與待確認問題的回寫交由 ooa，初步精煉交由 ood-refine，察覺 Forces 交由 ood-forces，依 Form 套用模式交由 ood-form，軟體架構設計交由 ood-architecture。
---

## SOP

### Phase 1 --- 讀取現況

1. READ 讀取使用者指定的需求原文或迴圈紀錄、呼叫者給的既有主圖與入口（增量時），以及需求檔旁已有的 OOA 產物與 `ood-<主題>-reference/` 中的迴圈紀錄與交接摘要。
2. ASK 需求原文與迴圈紀錄都沒有指定時詢問使用者。

### Phase 2 --- 委派下一步

1. THINK 依 [委派判準](rules/委派判準.md) 與 [handoff.md](templates/handoff.md) 與 [handoff.example.md](templates/handoff.example.md) 判斷下一步、底圖、要交代的檔案路徑、送回的發現與答案、要帶著的預設，以及由正在做的子代理接續或開新的子代理。
2. DELEGATE 依 [ooa](../ooa/SKILL.md) 在下一步是 OOA 時於主對話執行。
3. DELEGATE 依 [ood-refine](../ood-refine/SKILL.md) 在下一步是 Ⓑ 時委派子代理執行。
4. DELEGATE 依 [ood-forces](../ood-forces/SKILL.md) 在下一步是 Ⓒ 前半時委派子代理執行。
5. DELEGATE 依 [ood-form](../ood-form/SKILL.md) 在下一步是 Ⓒ 後半時委派子代理執行。
6. DELEGATE 依 [ood-architecture](../ood-architecture/SKILL.md) 在下一步是 Ⓓ 時委派子代理執行。

### Phase 3 --- 分流

1. THINK 依 [出口與分流判準](rules/出口與分流判準.md) 與 [出口表](rules/baselines/出口表.md) 與 [核心原則](rules/核心原則.md) 為子代理這次回報的每一步的每個發現決定去處與處理它的那一輪。
2. THINK 依 [停止判準](rules/停止判準.md) 判斷迴圈是否停止、流程是否結束。
3. ASK 依 [提問判準](rules/提問判準.md) 有要當場問的事時一次問完使用者。

### Phase 4 --- 記錄與回報

1. DELEGATE 依 [append_loop.py](scripts/append_loop.py) 與 [腳本執行規範](rules/script-執行規範.md) 與 [版本判準](rules/版本判準.md) 與 [loop-record.md](templates/loop-record.md) 與 [loop-record.example.md](templates/loop-record.example.md) 把子代理這次回報的每一步的快照版號、產出、發現、預設與狀態一次寫進 `ood-<主題>-reference/ood-<主題>-loop.md`，以腳本的輸出為準，不讀腳本原始碼。
2. DELEGATE 依 [check_loop.py](scripts/check_loop.py) 與 [腳本執行規範](rules/script-執行規範.md) 檢查迴圈紀錄，以腳本的輸出為準，不讀腳本原始碼。
3. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
4. WRITE 回報子代理這次做完的每一步的產出與每個發現的去處，Ⓒ 後半時逐條列出那一輪每一處「和卡上不同」與它的理由。
5. THINK 迴圈紀錄的狀態不是結束時回到 Phase 2。
6. DELEGATE 依 [gen_review.py](scripts/gen_review.py) 與 [腳本執行規範](rules/script-執行規範.md) 在狀態是結束時由察覺紀錄、精煉紀錄、對照表、架構紀錄、迴圈紀錄、主圖與最後一輪的模組圖在 `ood-<主題>-reference/` 產生審查摘要 `ood-<主題>-review.md`，以腳本的輸出為準，不讀腳本原始碼。
7. DELEGATE 依 [publish_modules.py](scripts/publish_modules.py) 與 [腳本執行規範](rules/script-執行規範.md) 與 [版本判準](rules/版本判準.md) 在狀態是結束時把最後一輪 Ⓓ 的模組總覽、模組圖與架構設定檔複製到需求檔旁，以腳本的輸出為準，不讀腳本原始碼。
8. WRITE 依 [停止判準](rules/停止判準.md) 在狀態是結束時回報審查摘要的連結、待你確認的預設、最終版、略過段落的提示與最終設計的對照、各步的推論前提與沒有回寫 OOA 的答案。
9. THINK 使用者推翻任何一筆預設，或看了審查摘要要求改做某個設計決定時回到 Phase 3。
