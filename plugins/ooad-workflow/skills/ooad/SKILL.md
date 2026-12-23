---
name: ooad
description: 使用者有一份需求文字，要依物件導向分析（OOA）與物件導向設計（OOD）詳細思路圖走完 OOA、Ⓑ、Ⓒ、Ⓓ 得到最終版設計，或已有 OOA 的分析紀錄與主圖要接著做 OOD，或呼叫者已有主圖、要依新增或變更的需求增量設計，或已完成的設計被指出缺口、使用者推翻預設或要改做某個設計決定、要直接修主圖，或要接續做到一半的設計，或呼叫 /ooad 時使用此 skill。需求的逐句萃取與待確認問題的回寫交由 ooa，驗收核對與初步精煉交由 ood-refine，察覺 Forces 交由 ood-forces，依 Form 套用模式交由 ood-form，軟體架構設計交由 ood-architecture。
---

## SOP

### Phase 1 --- 讀取現況

1. READ 讀取使用者指定的需求原文、驗收情境檔（沒有時略過）、技術研究檔（沒有時略過）、呼叫者給的既有主圖與起始 S#（增量時），以及需求檔旁已有的 OOA 產物與 `ood-<主題>-reference/` 的流程紀錄。
2. ASK 需求原文與流程紀錄都沒有指定時詢問使用者。
3. THINK 依 [委派判準](rules/委派判準.md) 判斷從哪一步開始；設計已完成、這次只帶來缺口、推翻的預設或要改做的設計決定時，直接修之後只執行 Phase 3 的 Step 5 到 Step 8 與 Phase 4。

### Phase 2 --- 分析與委派

1. DELEGATE 依 [ooa](../ooa/SKILL.md) 在還沒有這次需求的 OOA 產物時於主對話執行一次。
2. ASK 依 [提問判準](rules/提問判準.md) 在 OOA 有要問的問題時一次問完使用者。
3. ASK 依 [提問判準](rules/提問判準.md) 在子代理停下帶回要問的問題時一次問完使用者，把答案交給同一個子代理接著做。

### Phase 3 --- 設計（同一個子代理依序執行，每一步只做一次）

1. DELEGATE 依 [ood-refine](../ood-refine/SKILL.md) 以驗收情境核對主圖並精煉（Ⓑ）。
2. DELEGATE 依 [ood-forces](../ood-forces/SKILL.md) 帶入技術研究檔（有時），察覺 Forces 並決定要套的模式（Ⓒ 前半）。
3. DELEGATE 依 [ood-form](../ood-form/SKILL.md) 在衝突表有衝突時套用模式（Ⓒ 後半）。
4. DELEGATE 依 [ood-architecture](../ood-architecture/SKILL.md) 分模組、檢查依賴並發布模組圖（Ⓓ）。
5. WRITE 依 [loop-record.md](templates/loop-record.md) 與 [loop-record.example.md](templates/loop-record.example.md) 在 `ood-<主題>-reference/ood-<主題>-loop.md` 寫入流程紀錄。
6. DELEGATE 依 [check_loop.py](scripts/check_loop.py) 與 [腳本執行規範](rules/script-執行規範.md) 檢查最終的主圖、模組設定檔與流程紀錄，以腳本的輸出為準，不讀腳本原始碼。
7. WRITE 依 [收尾判準](rules/收尾判準.md) 與 [版本判準](rules/版本判準.md) 在檢查沒通過時直接修，修完回到 Step 6。
8. DELEGATE 依 [gen_review.py](scripts/gen_review.py) 與 [腳本執行規範](rules/script-執行規範.md) 由各步的紀錄與流程紀錄在 `ood-<主題>-reference/` 產生審查摘要 `ood-<主題>-review.md`，以腳本的輸出為準，不讀腳本原始碼。

### Phase 4 --- 回報

1. WRITE 依 [回報判準](rules/回報判準.md) 回報最終設計與要使用者確認的事。
