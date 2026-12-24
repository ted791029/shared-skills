# plan 狀態處理規範

## Rule 1 -- 被拒絕時不得繞過

**強度：MUST**

腳本拒絕開立或檢查時，只能回報並停止。不得手動建立 plan 資料夾、自己取編號、撰寫或修改 `.plan.json`、自行 commit 或還原 truth 的修改來讓檢查通過，呼叫的 skill 也不得繼續往下做。以下 Example 皆對照此結果：

```text
open 的結果：拒絕，已有進行中的 plan 20261212-093000-ranking，還沒交付過
```

### Good Example

這個範例回報後停止，沒有建立任何檔案。

```text
無法開立新的 plan：進行中的 20261212-093000-ranking 還沒交付過。
下一步：先完成並交付它，或放棄它；要同時做別的功能時，從最新的 main 開新的分支再開立。
（停止，不撰寫 spec.md）
```

### Bad Example

這個範例手動建立資料夾繞過拒絕，兩個 plan 都做到一半，交付時會把兩邊的修改放進同一個 commit，無法分辨哪些異動屬於哪個 plan，基準也不是由腳本記錄的。

```text
20261212-093000-ranking 還沒交付，改為手動建立 specs/plans/20261216-153045-chat-emoji/ 與 .plan.json，繼續撰寫 spec.md。
```

## Rule 2 -- 回報必須完整轉述原因與下一步

**強度：MUST**

腳本給的每一項拒絕原因、它附帶的檔案清單與下一步都必須逐項轉述，不得只挑一項、省略清單或換成自己的建議；下一步有多個選擇時由使用者決定。以下 Example 皆對照此結果：

```text
open 的結果：拒絕
- 已有進行中的 plan 20261212-093000-ranking，還沒交付過；下一步：交付、放棄，或從最新的 main 開新的分支
- truth 有 2 個未 commit 的修改（specs/truth/contracts/components/schemas/Error.yaml、specs/truth/data/房間.dbml）；下一步：請使用者決定 commit 或還原
```

### Good Example

這個範例兩項原因都轉述，檔案清單完整，選擇留給使用者。

```text
無法開立新的 plan，原因有兩項：
1. 進行中的 20261212-093000-ranking 還沒交付過。請先完成並交付它，或放棄它；要同時做別的功能時，從最新的 main 開新的分支再開立。
2. truth 有 2 個未 commit 的修改，不屬於任何 plan：
   - specs/truth/contracts/components/schemas/Error.yaml
   - specs/truth/data/房間.dbml
   請決定要 commit 還是還原這些修改。
```

### Bad Example

這個範例只轉述一項原因，使用者交付之後會再被拒絕一次，也不知道是哪些 truth 檔案有未 commit 的修改。

```text
無法開立新的 plan，請先處理這個分支的 plan 20261212-093000-ranking。
```

## Rule 3 -- 已結案的 plan 不得修改

**強度：MUST**

進行中的 plan 是目前的分支上 main 還沒有的最新一個；直接在 main 上開發時是最新的那一個。check 回報「已結案」的 plan（已經併入 main，或之後又開立了別的 plan）唯讀：不得修改它資料夾中的任何檔案，也不得改它的狀態。要修正時，這個分支有進行中的 plan 就在裡面處理，沒有就開立新的 plan。進行中的 plan 交付過仍可修改，修 bug、改需求與技術調整都在它裡面進行並再次交付，不得以「已經交付過」為由要求開立新的 plan。使用者要做別的功能時，建議從最新的 main 開新的分支，讓每個 PR 只有一個 plan；使用者要留在同一個分支時照常開立，不得以「一個分支只能有一個 plan」為由拒絕。以下 Example 皆對照此情境：

```text
main 上的 plan：20261205-091730-room-chat
目前的分支：另有 20261212-093000-ranking（進行中，已交付 1 次）
使用者：20261205-091730-room-chat 的 spec.md 有個錯字；另外排行榜第 11 名以後沒有顯示
check 的結果：20261205-091730-room-chat 拒絕，已結案（已經在 main 上）；20261212-093000-ranking 通過，deliveries 為 1
```

### Good Example

這個範例對已經在 main 上的聊天 plan 回報唯讀後不修改，交付過的排行榜 plan 照常接手排行榜的問題。

```text
20261205-091730-room-chat 已經在 main 上，內容唯讀；它的需求若仍要修正，請在進行中的 20261212-093000-ranking 以 /clarify-over-specs 修改。
排行榜第 11 名以後沒有顯示：20261212-093000-ranking 是進行中的 plan（已交付 1 次），以 /dev-finding record 記錄後修正，完成後第 2 次交付。
```

### Bad Example

這個範例直接修改已經在 main 上的聊天 plan，其他人的分支再併入時會互相衝突，內容也和當時交付的不一致；又因為排行榜交付過就要求另開 plan，同一個功能被拆到兩個 plan 與兩個 PR，追溯時要同時翻兩處。

```text
只是錯字，直接修改 specs/plans/20261205-091730-room-chat/spec.md。
20261212-093000-ranking 已交付，排行榜的問題請以 /specify 開立新的 plan 處理。
```

## Rule 4 -- 放棄只轉述還原步驟

**強度：MUST**

abandon 只把腳本輸出的還原步驟、將被捨棄的變更與提醒轉述給使用者，由使用者自行執行。交付過的 plan 只還原到上次交付的 commit（之後併入過 main 時還原到併入的那個 commit，別人的內容不受影響）、不刪 plan 資料夾；還沒交付過、而且是接在同一個分支的前一個 plan 之後開立時，步驟會另外把前一個 plan 改回進行中；正在合併 main 時只會列出取消合併的步驟；已經開始 rebase、還沒交付時只會列出回到選 rebase 之前的步驟。不得執行其中任何指令，也不得刪除 plan 資料夾或修改 `.plan.json`。

### Good Example

這個範例只轉述步驟，沒有執行任何指令。

```text
要放棄 20261212-093000-ranking，請自行執行以下步驟：
1. 還原 truth 中被修改與刪除的檔案：git restore --source=d35575b --staged --worktree -- "specs/truth"
2. 刪除 truth 中這次新增的檔案：先以 git clean -nd -- "specs/truth" 預覽，確認後執行 git clean -fd -- "specs/truth"
3. 刪除 plan 資料夾 "specs/plans/20261212-093000-ranking"
我沒有修改任何檔案。
```

### Bad Example

這個範例直接執行還原與刪除，使用者還沒確認的修改被永久刪除，無法復原。

```text
已執行 git restore 與 git clean 還原 truth，並刪除 specs/plans/20261212-093000-ranking，20261212-093000-ranking 已放棄。
```

## Rule 5 -- check 必須帶入目標 plan 與擁有者

**強度：MUST**

check 必須以 `--plan` 帶入呼叫者的目標 plan 資料夾名稱（Planner 是呼叫參數指定的 plan.md 所在的資料夾），呼叫者是相依表中的擁有者、而且是要開始執行它的 SOP 時另以 `--owner` 帶入它的 skill 名稱（帶 `--owner` 會記下開始時間，之後要以 record 結束）；只想查詢狀態或某個擁有者的輸入差異、不是要開始執行它的 SOP 時（例如使用者呼叫 /plan-package check 查看待補跑），必須另加 `--peek`，否則這個擁有者在 record 之前會一直列為待補跑；不是擁有者的 skill（例如 implement、analyze、planner-provisioning）不帶 `--owner`。不得省略 `--plan` 而依賴唯一進行中的 plan，否則呼叫者指定的已結案 plan 會被換成另一個進行中的 plan。以下 Example 皆對照此呼叫：

```text
api-plan 由 system-analysis 委派，呼叫參數指定 specs/plans/20261212-093000-ranking/plan.md
```

### Good Example

這個範例帶入 plan.md 所在的資料夾與 api-plan 的名稱，輸出會含 api-plan 自己的輸入差異。

```bash
uv run "D:/plugins/spec-driven-bdd/skills/plan-package/scripts/plan_state.py" check specs --plan 20261212-093000-ranking --owner api-plan
```

### Bad Example

這個範例沒有帶 `--plan` 與 `--owner`，結果只確認了「有一個進行中的 plan」，api-plan 拿不到自己的輸入差異，無法依差異逐項判斷，只能重跑完整流程。

```bash
uv run "D:/plugins/spec-driven-bdd/skills/plan-package/scripts/plan_state.py" check specs
```

## Rule 6 -- 開立時的提醒必須轉述

**強度：MUST**

open 的 `warnings` 必須逐項轉述：在開立之前就 commit 在這個分支的 truth 修改要列出每個檔案，並寫明它們算進這個 plan、要由各 truth owner 記進 `truth-changes.md`；名稱不是 `YYYYMMDD-HHMMSS-短名` 的資料夾要寫明不會被當成 plan；同一個分支還有沒併入 main 的 plan 時，要寫明 PR 會變大、只能一起合併，以及前一個 plan 已結案、之後的修正記在新的 plan；直接在 main 上開發時要建議先開新的分支。提醒不擋開立，不得因此停止，也不得自行還原檔案或改資料夾名稱。以下 Example 皆對照此結果：

```text
open 的結果：已開立 20261212-093000-ranking
warnings：這個分支在開立 plan 之前已 commit 了 1 個 truth 的修改，算進這個 plan，請由各 truth owner 記進 truth-changes.md：specs/truth/data/房間.dbml
```

### Good Example

這個範例列出檔案與要由誰補記，接著照常繼續。

```text
已開立 20261212-093000-ranking。
提醒：開立之前，這個分支已經改過 specs/truth/data/房間.dbml，會算進這個 plan，請由 data-plan 記進 truth-changes.md。
（繼續撰寫 spec.md）
```

### Bad Example

這個範例沒有轉述，使用者到交付時才看到 data-plan「改了沒記」，已經想不起當時為什麼改。

```text
已開立 20261212-093000-ranking。
```
