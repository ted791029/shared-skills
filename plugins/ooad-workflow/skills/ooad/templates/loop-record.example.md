# 大老二 (Big-2) 的 OOA＋OOD 迴圈紀錄

- 主題：big2
- 需求：spec.txt
- 主圖：ood-big2.puml
- OOA：ooa-big2.md
- 狀態：結束，最終版 v4

## 版次表

| 版次 | 快照 | 由哪一步產生 | 上一版 | 改了什麼 | 紀錄在哪一節 |
|---|---|---|---|---|---|
| v1 | [v1-OOA-第1輪.puml](../ood-big2-history/主圖/v1-OOA-第1輪.puml) | OOA 第 1 輪 | 無 | 建立主圖：S1–S27 | [ooa-big2.md](../ooa-big2.md) 第 1 輪 |
| v2 | [v2-B-第1輪.puml](../ood-big2-history/主圖/v2-B-第1輪.puml) | Ⓑ 第 1 輪 | v1 | R1–R7 | [ood-big2-refine.md](ood-big2-refine.md) 第 1 輪 |
| v3 | [v3-C後-第1輪.puml](../ood-big2-history/主圖/v3-C後-第1輪.puml) | Ⓒ 後半第 1 輪 | v2 | C1：Chain of Responsibility；C2：Strategy；C3：Factory Method | [ood-big2-form.md](ood-big2-form.md) 第 1 輪 |
| v4 | [v4-C後-第2輪.puml](../ood-big2-history/主圖/v4-C後-第2輪.puml) | Ⓒ 後半第 2 輪 | v3 | C4、C5：Template Method | [ood-big2-form.md](ood-big2-form.md) 第 2 輪 |

## 掛在版次上的產出

| 版次 | 檔案 | 由哪一步產生 | 紀錄在哪一節 |
|---|---|---|---|
| v2 | [v2-C前-第1輪-衝突1.puml](../ood-big2-history/局部圖/v2-C前-第1輪-衝突1.puml) | Ⓒ 前半第 1 輪 | [ood-big2-forces.md](ood-big2-forces.md) 第 1 輪 |
| v2 | [v2-C前-第1輪-衝突2.puml](../ood-big2-history/局部圖/v2-C前-第1輪-衝突2.puml) | Ⓒ 前半第 1 輪 | [ood-big2-forces.md](ood-big2-forces.md) 第 1 輪 |
| v2 | [v2-C前-第1輪-衝突3.puml](../ood-big2-history/局部圖/v2-C前-第1輪-衝突3.puml) | Ⓒ 前半第 1 輪 | [ood-big2-forces.md](ood-big2-forces.md) 第 1 輪 |
| v3 | [v3-C前-第2輪-衝突4.puml](../ood-big2-history/局部圖/v3-C前-第2輪-衝突4.puml) | Ⓒ 前半第 2 輪 | [ood-big2-forces.md](ood-big2-forces.md) 第 2 輪 |
| v3 | [v3-C前-第2輪-衝突5.puml](../ood-big2-history/局部圖/v3-C前-第2輪-衝突5.puml) | Ⓒ 前半第 2 輪 | [ood-big2-forces.md](ood-big2-forces.md) 第 2 輪 |
| v4 | [v4-D-第1輪-architecture.json](../ood-big2-history/局部圖/v4-D-第1輪-architecture.json) | Ⓓ 第 1 輪 | [ood-big2-architecture.md](ood-big2-architecture.md) 第 1 輪 |
| v4 | [v4-D-第1輪-模組總覽.mmd](../ood-big2-history/局部圖/v4-D-第1輪-模組總覽.mmd) | Ⓓ 第 1 輪 | [ood-big2-architecture.md](ood-big2-architecture.md) 第 1 輪 |
| v4 | [v4-D-第1輪-模組1-L0.mmd](../ood-big2-history/局部圖/v4-D-第1輪-模組1-L0.mmd) | Ⓓ 第 1 輪 | [ood-big2-architecture.md](ood-big2-architecture.md) 第 1 輪 |
| v4 | [v4-D-第1輪-模組2-P1.mmd](../ood-big2-history/局部圖/v4-D-第1輪-模組2-P1.mmd) | Ⓓ 第 1 輪 | [ood-big2-architecture.md](ood-big2-architecture.md) 第 1 輪 |

## 發現表

| # | 發現於 | 看的是 | 發現 | 出處 | 出口 | 去處 | 處理於 |
|---|---|---|---|---|---|---|---|
| 1 | OOA 第 1 輪 | spec.txt | 每句都跑完；AI 與人類玩家做決定的方式不同、梅花 3 的規則只限第一回合，都由 ooa 自行判斷並記成推論前提 | ooa-big2.md | OOA-1 | Ⓑ | Ⓑ 第 1 輪 |
| 2 | OOA 第 1 輪 | spec.txt | Q1（AI 的出牌邏輯）、Q2（輸入輸出格式）是預設，照預設往下走，記進預設表 | ooa-big2.md 的待確認清單 | OOA-2 | Ⓑ | Ⓑ 第 1 輪 |
| 3 | Ⓑ 第 1 輪 | v1 | 檢查通過：R1–R7，存成 v2；留給 Ⓒ 的清單 5 項（牌型的組成與比較、AI 與人類的決定方式、出牌條件依時機而不同、牌型由誰建立、遊戲規則擴充） | ood-big2-refine.md 第 1 輪 | Ⓑ-1 | Ⓒ 前半 | Ⓒ 前半第 1 輪 |
| 4 | Ⓒ 前半第 1 輪 | v2 | 衝突 1–3：Chain of Responsibility（辨識牌型）、Strategy（牌型比大小）、Factory Method（出牌時建立牌型）；決定出牌的方式、出牌條件依時機而不同沒有衝突（設計需求 S2 沒有指名，見沒有衝突的候選） | S11–S14、S18、S22–S26、設計需求 S27 | Ⓒ前-1 | Ⓒ 後半 | Ⓒ 後半第 1 輪 |
| 5 | Ⓒ 後半第 1 輪 | v2 | 圖改完，存成 v3（C1–C3） | 衝突 1–3 | Ⓒ後-1 | Ⓒ 前半 | Ⓒ 前半第 2 輪 |
| 6 | Ⓒ 前半第 2 輪 | v3 | 衝突 4–5：Template Method（四個辨識器的處理流程）、Template Method（四個比較規則的比較流程）；其餘候選沒有衝突 | S23–S26、設計需求 S27 | Ⓒ前-1 | Ⓒ 後半 | Ⓒ 後半第 2 輪 |
| 7 | Ⓒ 後半第 2 輪 | v3 | 圖改完，存成 v4（C4、C5） | 衝突 4、5 | Ⓒ後-1 | Ⓒ 前半 | Ⓒ 前半第 3 輪 |
| 8 | Ⓒ 前半第 3 輪 | v4 | 由做 Ⓒ 後半第 2 輪的同一個子代理接著做：7 個候選都沒有衝突，每個都寫出句型填不出來的空格 | ood-big2-forces.md 第 3 輪 | Ⓒ前-3 | Ⓓ | Ⓓ 第 1 輪 |
| 9 | Ⓓ 第 1 輪 | v4 | 移除判斷點、單向依賴都通過，方針模擬 S2、S27 沒有要改的既有類別 | ood-big2-architecture.md 第 1 輪 | Ⓓ-1 | 結束 | — |

## 預設表

| Q# | 發現於 | 原文 | 狀態 | 預設 | 另一個答案會改什麼 | 回到哪一步 |
|---|---|---|---|---|---|---|
| Q1 | OOA 第 1 輪 | S4、S18 | 預設 | AI 的出牌邏輯原文沒寫：`AI` 只負責打出合法牌型，不畫選牌的規則 | 有指定的出牌邏輯時，`AI` 要補上選牌的行為，Ⓒ 前半多一個候選（AI 的選牌方式） | OOA |
| Q2 | OOA 第 1 輪 | spec.txt 第 10 行 | 預設 | 輸入輸出格式原文沒寫：模型不畫解析輸入與輸出訊息的類別 | 有格式時，`HumanPlayer` 的輸入與遊戲的輸出要補上解析與顯示的類別 | OOA |
