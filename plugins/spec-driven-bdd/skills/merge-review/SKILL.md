---
name: merge-review
description: 使用者的 plan 已交付、要在開 PR 或更新 PR 之前以 merge 或 rebase 把最新的 main 併入自己的分支並解衝突，檢查別人的 Rule、句型與 step 有沒有被動到，產生只列出要使用者處理的事的 review.md，或使用者要回答合併檢查的問題，或 plan-package、PR 的檢查回報 review.md 不存在、沒通過或過期，或併入 main 之後才發現合併出錯，或呼叫 /merge-review 時使用此 skill。commit 交由 plan-package，需求的改寫交由 clarify-over-specs，類別設計交由 domain-design，feature 與句型交由 dsl-refine，feature 異動的確認交由 feature-diff，程式與測試交由 implement 與 bdd，程式碼品質的審查不在範圍內。
---

## SOP

### Phase 1 --- 確認現況

1. DELEGATE 依 [review_state.py](scripts/review_state.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 status 與 specs 資料夾取回最新的 main，並取得現在該做什麼、上次報告的問題與回答。
2. THINK 依 [回答處理規範](rules/回答處理規範.md) 判定這次是產生報告、處理回答，還是檢查已經併入 main 的合併，並只執行對應的 Phase。
3. ASK 依 [回答處理規範](rules/回答處理規範.md) 在要先交付、不需要合併檢查，或要檢查的合併已經在 main 上時，回報原因與下一步並停止。
4. ASK 依 [回答處理規範](rules/回答處理規範.md) 在 status 的 `ci` 為「未安裝」時詢問是否把 PR 的檢查放進專案。
5. DELEGATE 依 [review_state.py](scripts/review_state.py) 與 [merge-review.yml](templates/merge-review.yml) 與 [merge-review.example.yml](templates/merge-review.example.yml) 與 [腳本執行規範](rules/script-執行規範.md) 在使用者同意或 `ci` 為「過期」時以 install-ci 依樣板寫入 `.github/`，使用者不要時以 `--decline` 記下。
6. READ 讀取自己的分支上 main 還沒有的每個 plan 的 spec.md、`truth-changes.md` 與 `技術項.md`，以及 main 新併入的每個 plan 的 spec.md 與 `truth-changes.md`。

### Phase 2 --- 合併規格

1. DELEGATE 依 [review_state.py](scripts/review_state.py) 與 [腳本執行規範](rules/script-執行規範.md) 在 status 的 `choice` 有內容時，以 start 帶入使用者選的方式併入 main。
2. WRITE 依 [解衝突規範](rules/解衝突規範.md) 以 Rule 與句型為單位解 specs 資料夾的衝突並 `git add`，程式與測試的衝突留到 Phase 4。
3. WRITE 依 [解衝突規範](rules/解衝突規範.md) 在兩邊都改過類別主圖時，以 main 的主圖為底重新套用自己的修改。
4. THINK 依 [問題撰寫規範](rules/問題撰寫規範.md) 對照兩邊的需求與合併後的規格找出矛盾，寫成問題放進專案以外的暫存 JSON。
5. DELEGATE 依 [review_state.py](scripts/review_state.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 ask 與 specs 資料夾記下問題，沒有問題時也要執行。
6. DELEGATE 依 [feature-diff](../feature-diff/SKILL.md) 產生合併後還沒確認的 feature 異動，這一步不提問，留到 Step 7。
7. ASK 依 [串接規範](../plan-package/rules/串接規範.md) 在有問題或有還沒確認的 feature 異動時，把兩者放在同一次提問並停止，都沒有時繼續。

### Phase 3 --- 修改規格

1. DELEGATE 依 [review_state.py](scripts/review_state.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 answer 與 specs 資料夾記下使用者的回答或已和同事確認的問題，並寫回 `review.md`。
2. DELEGATE 依 [feature-diff](../feature-diff/SKILL.md) 在使用者確認或略過了 feature 異動時記下。
3. ASK 依 [回答處理規範](rules/回答處理規範.md) 在 answer 的 `overturned` 有內容時，請使用者先和同事確認並停止。
4. DELEGATE 依 [clarify-over-specs](../clarify-over-specs/SKILL.md) 與 [回答處理規範](rules/回答處理規範.md) 在決定改變了自己的需求，或改變了同事看得到的行為時，改寫自己的 spec.md。
5. DELEGATE 依 [dev-finding](../dev-finding/SKILL.md) 與 [回答處理規範](rules/回答處理規範.md) 在決定需要看不到的技術調整，或兩邊的需求改到類別主圖的同一個操作或同一個類別時，以 record 記在自己的 plan。
6. DELEGATE 依 [domain-design](../domain-design/SKILL.md) 與 [回答處理規範](rules/回答處理規範.md) 在 Step 5 記了交給它的技術項時，核對並修正合併後的設計。
7. DELEGATE 依 [dsl-refine](../dsl-refine/SKILL.md) 與 [回答處理規範](rules/回答處理規範.md) 在決定影響 feature 或句型時修正。
8. DELEGATE 依 [feature-diff](../feature-diff/SKILL.md) 在 Step 7 改了 feature 時請使用者確認，使用者還沒確認時停止。

### Phase 4 --- 合併程式與核對

1. WRITE 依 [解衝突規範](rules/解衝突規範.md) 照確認過的規格，以 step 方法與程式的單位解其餘的衝突並 `git add`。
2. DELEGATE 依 [review_state.py](scripts/review_state.py) 與 [腳本執行規範](rules/script-執行規範.md) 在 rebase 停在衝突時，以 continue 完成 rebase。
3. DELEGATE 依 [bdd](../bdd/SKILL.md) 與 [回答處理規範](rules/回答處理規範.md) 在改變的行為只涉及既有的 Rule 時，以 red 與 green 帶入這些 Rule 修正測試與程式。
4. DELEGATE 依 [implement](../implement/SKILL.md) 與 [回答處理規範](rules/回答處理規範.md) 在決定需要新的任務時，於 task 排入任務後執行。
5. WRITE 依 [回答處理規範](rules/回答處理規範.md) 還原使用者不放行的內容。
6. DELEGATE 依 [merge_compare.py](scripts/merge_compare.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 specs 資料夾與 `--out` 比對共同祖先、main、我的與合併結果四個版本。
7. WRITE 依 [解衝突規範](rules/解衝突規範.md) 還原比對結果中不該動卻動到、或兩邊都改過卻漏掉的內容，有還原時回到 Step 6。
8. DELEGATE 依 [truth-changes](../truth-changes/SKILL.md) 在解衝突改到進行中的 plan 還沒記錄的 truth 時，以 record 與對應的 owner 補記。
9. DELEGATE 依 [plan_cases.py](../dsl-refine/scripts/plan_cases.py) 與 [腳本執行規範](rules/script-執行規範.md) 在比對結果的 `regenerate` 有 `.dsl-refine.json` 時，以 record 重新產生。
10. DELEGATE 依 [plan-package](../plan-package/SKILL.md) 在 check 列出待補跑時以 triage 分流。
11. DELEGATE 依 [baseline.py](../bdd/scripts/baseline.py) 與 [腳本執行規範](rules/script-執行規範.md) 帶入 `specs/truth/features/` 底下每個有 `.feature` 的端點資料夾，判定上次的測試結果能不能沿用。
12. DELEGATE 依 [bdd](../bdd/SKILL.md) 在 `reusable` 為 false 時以 verify 執行所有端點的測試。
13. WRITE 依 [解衝突規範](rules/解衝突規範.md) 修正合併造成的測試失敗，修正後回到 Step 6。

### Phase 5 --- 產生報告

1. THINK 依 [問題撰寫規範](rules/問題撰寫規範.md) 從比對結果與兩邊的需求找出矛盾、改到同一張表的遷移檔與要放行的內容，把還沒問過的寫成問題，連同先前問題對應的代號、配合調整與漏行不用補回的理由寫進專案以外的暫存 JSON。
2. DELEGATE 依 [review_state.py](scripts/review_state.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 save 與 specs 資料夾帶入暫存 JSON 中新的問題、代號、放行與漏行的理由，算出結論並寫入 `.merge-review.json` 與 `合併比對.md`。
3. WRITE 依 [報告撰寫規範](rules/報告撰寫規範.md) 與 [review-還不能合併.md](templates/review-還不能合併.md) 與 [review-還不能合併.example.md](templates/review-還不能合併.example.md) 與 [review-可以合併.md](templates/review-可以合併.md) 與 [review-可以合併.example.md](templates/review-可以合併.example.md) 依結論選一份樣板，寫入 plan 資料夾的 `review.md`。
4. DELEGATE 依 [review_state.py](scripts/review_state.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 check 與 specs 資料夾核對 `review.md` 與紀錄，只在回報 `mismatch` 時回到 Step 3，其他原因留待回報。
5. ASK 依 [報告撰寫規範](rules/報告撰寫規範.md) 回報結論，列出要回答的問題或下一步並停止。
