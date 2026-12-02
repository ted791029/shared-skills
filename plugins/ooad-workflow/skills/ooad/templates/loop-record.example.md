# 記帳本 (Ledger) 的 OOA＋OOD 迴圈紀錄

- 主題：ledger
- 需求：spec.txt
- 主圖：ood-ledger.puml
- OOA：ooa-ledger.md
- 狀態：結束，最終版 v3

## 版次表

| 版次 | 快照 | 由哪一步產生 | 上一版 | 改了什麼 | 紀錄在哪一節 |
|---|---|---|---|---|---|
| v1 | [v1-OOA-第1輪.puml](../ood-ledger-history/主圖/v1-OOA-第1輪.puml) | OOA 第 1 輪 | 無 | 建立主圖：S1–S21 | [ooa-ledger.md](../ooa-ledger.md) 第 1 輪 |
| v2 | [v2-B-第1輪.puml](../ood-ledger-history/主圖/v2-B-第1輪.puml) | Ⓑ 第 1 輪 | v1 | R1–R4 | [ood-ledger-refine.md](ood-ledger-refine.md) 第 1 輪 |
| v3 | [v3-C後-第1輪.puml](../ood-ledger-history/主圖/v3-C後-第1輪.puml) | Ⓒ 後半第 1 輪 | v2 | C1：Strategy、Template Method；C2：Chain of Responsibility、Template Method；C3：Observer | [ood-ledger-form.md](ood-ledger-form.md) 第 1 輪 |

## 掛在版次上的產出

| 版次 | 檔案 | 由哪一步產生 | 紀錄在哪一節 |
|---|---|---|---|
| v2 | [v2-C前-第1輪-衝突1.puml](../ood-ledger-history/局部圖/v2-C前-第1輪-衝突1.puml) | Ⓒ 前半第 1 輪 | [ood-ledger-forces.md](ood-ledger-forces.md) 第 1 輪 |
| v2 | [v2-C前-第1輪-衝突2.puml](../ood-ledger-history/局部圖/v2-C前-第1輪-衝突2.puml) | Ⓒ 前半第 1 輪 | [ood-ledger-forces.md](ood-ledger-forces.md) 第 1 輪 |
| v2 | [v2-C前-第1輪-衝突3.puml](../ood-ledger-history/局部圖/v2-C前-第1輪-衝突3.puml) | Ⓒ 前半第 1 輪 | [ood-ledger-forces.md](ood-ledger-forces.md) 第 1 輪 |
| v3 | [v3-D-第1輪/](../ood-ledger-history/局部圖/v3-D-第1輪/) | Ⓓ 第 1 輪 | [ood-ledger-architecture.md](ood-ledger-architecture.md) 第 1 輪 |

## 發現表

| # | 發現於 | 看的是 | 發現 | 出處 | 出口 | 去處 | 處理於 |
|---|---|---|---|---|---|---|---|
| 1 | OOA 第 1 輪 | spec.txt | 每句都跑完；一個月從 1 日算到月底、分帳時每個人分到的金額相同，都由 ooa 自行判斷並記成推論前提 | ooa-ledger.md | OOA-1 | Ⓑ | Ⓑ 第 1 輪 |
| 2 | OOA 第 1 輪 | spec.txt | Q1（快速記帳文字認不出來時怎麼做）、Q2（輸入輸出格式）是預設，照預設往下走，記進預設表 | ooa-ledger.md 的待確認清單 | OOA-2 | Ⓑ | Ⓑ 第 1 輪 |
| 3 | Ⓑ 第 1 輪 | v1 | 檢查通過：R1–R4，存成 v2；留給 Ⓒ 的清單 3 項（匯出的做法、快速記帳的寫法、每月筆數的上限） | ood-ledger-refine.md 第 1 輪 | Ⓑ-1 | Ⓒ 前半 | Ⓒ 前半第 1 輪 |
| 4 | Ⓒ 前半第 1 輪 | v2 | 衝突 1–3：Strategy、Template Method（匯出的格式）、Chain of Responsibility、Template Method（快速記帳的寫法）、Observer（記下紀錄後的反應）；每月筆數的上限、外幣換算沒有衝突（設計需求 S2 沒有指名、S18 沒有說介面不合，見沒有衝突的候選） | S6–S12、S14–S17、設計需求 S19–S21 | Ⓒ前-1 | Ⓒ 後半 | Ⓒ 後半第 1 輪 |
| 5 | Ⓒ 後半第 1 輪 | v2 | 圖改完，存成 v3（C1–C3） | 衝突 1–3 | Ⓒ後-1 | Ⓒ 前半 | Ⓒ 前半第 2 輪 |
| 6 | Ⓒ 前半第 2 輪 | v3 | 由做 Ⓒ 後半第 1 輪的同一個子代理接著做：6 個候選都沒有衝突，每個都寫出句型填不出來的空格 | ood-ledger-forces.md 第 2 輪 | Ⓒ前-3 | Ⓓ | Ⓓ 第 1 輪 |
| 7 | Ⓓ 第 1 輪 | v3 | 移除判斷點、單向依賴都通過，方針模擬 S2、S19–S21 沒有要改的既有類別 | ood-ledger-architecture.md 第 1 輪 | Ⓓ-1 | 結束 | — |

## 預設表

| Q# | 發現於 | 原文 | 狀態 | 預設 | 另一個答案會改什麼 | 回到哪一步 |
|---|---|---|---|---|---|---|
| Q1 | OOA 第 1 輪 | S6 | 預設 | 快速記帳文字認不出來時怎麼做原文沒寫：不記這一筆 | 要請使用者補填時，`Ledger` 多一個記下待補填文字的屬性與一個補填的操作；不多出類別或繼承，要套的模式不變 | OOA |
| Q2 | OOA 第 1 輪 | spec.txt 第 10 行 | 預設 | 輸入輸出格式原文沒寫：`Ledger.quickAdd(text)` 收一行文字、`Ledger.export(format)` 回傳文字（由 Ⓑ 第 1 輪 R4 承接） | 有指定格式時，只改 `quickAdd`、`export` 的參數與附註；不多出類別或繼承，要套的模式不變 | Ⓑ |
