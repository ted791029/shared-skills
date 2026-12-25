---
name: feature-diff
description: 使用者要核對進行中的 plan 改了哪些端點 feature，只想以 feature 原文看新增、修改與刪除的 Rule 與 Example，或 dsl-refine 記錄 feature 異動後委派產生核對副本，或 task、implement、merge-review 要先請使用者確認 feature 異動才往下做，或使用者看過異動後要確認或略過，或呼叫 /feature-diff 時使用此 skill。feature 的修正交由 dsl-refine，truth 異動的紀錄與查詢交由 truth-changes，合併 main 時別人的內容有沒有被動到交由 merge-review，產物間的一致性分析交由 analyze。
---

## SOP

### Phase 1 --- 產生副本

1. DELEGATE 依 [feature_diff.py](scripts/feature_diff.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 ignore 帶入目標 plan，在專案的 `.gitignore` 沒有排除 plan 的 `feature-diff/` 時加入排除。
2. DELEGATE 依 [feature_diff.py](scripts/feature_diff.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 generate 帶入目標 plan，把上一版之後（沒有上一版時為 plan 基準以來）`specs/truth/features/` 的 feature 異動寫成 plan 資料夾 `feature-diff/` 底下新的一版唯讀副本，目標不是進行中的 plan 時停止。

### Phase 2 --- 檢查副本

1. DELEGATE 依 [verify_feature_diff.py](scripts/verify_feature_diff.py) 與 [腳本執行規範](rules/script-執行規範.md) 帶入目標 plan，以官方 Gherkin parser 核對最新一版副本與 truth 現況、上一版及 `truth-changes.md`。

### Phase 3 --- 回報

1. WRITE 依 [回報.md](templates/回報.md) 與 [回報.example.md](templates/回報.example.md) 回報版次、副本清單、檢查結果與 `truth-changes.md` 對不上的紀錄。

### Phase 4 --- 請使用者確認

1. DELEGATE 依 [feature_diff.py](scripts/feature_diff.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 status 取得使用者還沒確認的版次，`next` 是「不用確認」時結束。
2. ASK 依 [確認規範](rules/確認規範.md) 在呼叫者要求確認後才往下做，或使用者自己執行本 skill 時，列出還沒確認的異動請使用者確認並停止。
3. DELEGATE 依 [feature_diff.py](scripts/feature_diff.py) 與 [確認規範](rules/確認規範.md) 在使用者確認或說不用看時，以 confirm 記下原話。
