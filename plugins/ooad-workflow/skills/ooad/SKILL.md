---
name: ooad
description: 使用者有一份需求文字，要依物件導向分析（OOA）與物件導向設計（OOD）詳細思路圖走完 OOA、Ⓑ、Ⓒ、Ⓓ 的迴圈得到最終版設計，或已有 OOA 的分析紀錄與類別圖要接著做 OOD，或某一步回報了發現、要決定下一步回到哪裡，或要接續既有的迴圈紀錄，或呼叫 /ooad 時使用此 skill。需求的逐句萃取、重跑與待確認問題的回寫交由 ooa，初步精煉交由 ood-refine，察覺 Forces 交由 ood-forces，依 Form 套用模式交由 ood-form，軟體架構設計交由 ood-architecture。
---

## SOP

### Phase 1 --- 讀取現況

1. READ 讀取使用者指定的需求原文或迴圈紀錄，以及需求檔旁已有的 OOA 產物與迴圈紀錄。
2. ASK 需求原文與迴圈紀錄都沒有指定時詢問使用者。

### Phase 2 --- 委派下一步

1. THINK 依 [委派判準](rules/委派判準.md) 判斷下一步、底圖、要交代的範圍與送回的發現或答案。
2. DELEGATE 依 [ooa](../ooa/SKILL.md) 在下一步是 OOA 時委派。
3. DELEGATE 依 [ood-refine](../ood-refine/SKILL.md) 在下一步是 Ⓑ 時委派。
4. DELEGATE 依 [ood-forces](../ood-forces/SKILL.md) 在下一步是 Ⓒ 前半時委派。
5. DELEGATE 依 [ood-form](../ood-form/SKILL.md) 在下一步是 Ⓒ 後半時委派。
6. DELEGATE 依 [ood-architecture](../ood-architecture/SKILL.md) 在下一步是 Ⓓ 時委派。

### Phase 3 --- 分流

1. THINK 依 [出口與分流判準](rules/出口與分流判準.md) 與 [出口表](rules/baselines/出口表.md) 與 [核心原則](rules/核心原則.md) 為這一步回報的每個發現決定去處與處理它的那一輪。
2. THINK 依 [停止判準](rules/停止判準.md) 判斷迴圈是否停止、流程是否結束。
3. ASK 依 [提問判準](rules/提問判準.md) 有需要使用者決定的事時詢問使用者。

### Phase 4 --- 記錄與回報

1. WRITE 依 [版本判準](rules/版本判準.md) 與 [loop-record.md](templates/loop-record.md) 與 [loop-record.example.md](templates/loop-record.example.md) 在需求檔旁的 `ood-<主題>-loop.md` 寫入這一步的版次、產出、發現與狀態。
2. DELEGATE 依 [check_loop.py](scripts/check_loop.py) 與 [腳本執行規範](rules/script-執行規範.md) 檢查迴圈紀錄。
3. WRITE 修正檢查發現的問題後回到 Step 1，直到檢查通過。
4. WRITE 回報這一步的產出與每個發現的去處，Ⓒ 後半時逐條列出這一輪每一處「和卡上不同」與它的理由。
5. THINK 迴圈紀錄的狀態不是結束時回到 Phase 2。
6. DELEGATE 依 [gen_mermaid.py](scripts/gen_mermaid.py) 與 [腳本執行規範](rules/script-執行規範.md) 與 [structure-diagram.mmd](templates/structure-diagram.mmd) 與 [structure-diagram.example.mmd](templates/structure-diagram.example.mmd) 在狀態是結束時產出 `ood-<主題>.mmd`。
7. WRITE 依 [停止判準](rules/停止判準.md) 在狀態是結束時回報最終版、各步的推論前提與沒有回寫 OOA 的答案。
