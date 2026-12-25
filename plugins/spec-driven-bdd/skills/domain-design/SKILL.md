---
name: domain-design
description: 使用者已有功能規格書（spec.md）與驗收 feature，要在系統分析前以物件導向分析與設計（OOAD）建立或增修整個系統的業務類別設計（主圖、架構設定檔與模組圖，放在 `specs/truth/domain/`），或 plan-package 列出本 skill 待補跑、`技術項.md` 有交給本 skill 修正的行，或呼叫 /domain-design 時使用此 skill。OOAD 的執行交由 ooad，模組由哪一端實作與原始碼目錄交由 system-analysis，畫面與元件交由 ui-ux-plan，API 契約與資料表交由 api-plan 與 data-plan，需求缺口交由 dev-finding，plan 的狀態檢查與記錄交由 plan-package，truth 異動的盤點與紀錄交由 truth-changes。
---

## SOP

### Phase 1 --- 讀取輸入

1. DELEGATE 依 [plan-package](../plan-package/SKILL.md) 以 check 帶入目標 plan 與本 skill 名稱，確認目標是進行中的 plan 並取得待補跑與本 skill 的輸入差異，被拒絕時停止。
2. READ 讀取這個 plan 的 spec.md（技術修正 plan 沒有）、`features/acceptance/`、research.md（沒有時略過）、`技術項.md` 中「修正：domain-design」的行、已有的 `domain/` 資料夾與 `specs/truth/domain/`。
3. READ 依 [憲法套用規範](../constitution/rules/憲法套用規範.md) 讀取 `specs/truth/domain/` 適用的憲法條款。
4. THINK 依 [串接規範](../plan-package/rules/串接規範.md) 與 [範圍判斷規範](rules/範圍判斷規範.md) 判斷這次的模式與範圍：已記錄的模式、要新增、修改、刪除的需求，以及技術項的修正需不需要套模式。
5. ASK 依 [範圍判斷規範](rules/範圍判斷規範.md) 在這個 plan 還沒記錄模式、使用者也還沒在這次對話選定，而且這次的範圍不是只有交辦的技術項時，列出完整 OOAD、快速畫圖、這次不需要三種模式與建議，請使用者選擇並停止。
6. THINK 這次判定為不需要時，只執行 Phase 2 Step 3（只記下模式）與 Phase 5 的 Step 4、Step 5，結果是「不用改」。

### Phase 2 --- 準備需求檔

1. DELEGATE 依 [sync_domain.py](scripts/sync_domain.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 pull 把 `specs/truth/domain/` 的主圖、架構設定檔與模組圖去掉標色後帶進 plan 資料夾的 `domain/` 當這次的起點，兩邊都改過而被拒絕時，把 truth 的修改套進 `domain/` 後以 `--merged` 記下，以腳本的輸出為準。
2. DELEGATE 依 [sync_domain.py](scripts/sync_domain.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 next-id 取得這次新需求句的起始 S#，以腳本的輸出為準。
3. WRITE 依 [需求檔規範](rules/需求檔規範.md) 與 [需求.md](templates/需求.md) 與 [需求.example.md](templates/需求.example.md) 在 `domain/需求.md` 寫入或更新這次範圍內的需求句與設計需求、每句的 S# 與對應的需求編號，以及這次的模式。
4. ASK 依 [需求檔規範](rules/需求檔規範.md) 在完整模式、需求檔沒有任何設計需求，也沒有使用者確認沒有設計需求的紀錄時，列出設計需求的問題並停止。

### Phase 3 --- 設計主圖

1. DELEGATE 使用 ooad skill（可由 ooad-workflow plugin 提供，或為與本 skill 資料夾同層的 `ooad` 資料夾）在完整模式、技術項的修正需要套模式，或這個 plan 已跑過 ooad 時，以 `domain/需求.md` 為需求檔、`features/acceptance/` 為驗收情境檔、research.md 為技術研究檔（沒有時不帶）、`domain/` 的主圖為起點，帶入這次範圍內的 S# 或技術項，得到最終版設計，兩者都沒有時不得自行代替，停止並請使用者安裝 ooad-workflow plugin，agent 不支援 plugin 時改為把 `ooad`、`ooa`、`ooa-sentence`、`ood-refine`、`ood-forces`、`ood-form` 與 `ood-architecture` 資料夾複製到同層。
2. WRITE 依 [快速畫圖規範](rules/快速畫圖規範.md) 在快速模式，或這個 plan 沒跑過 ooad 而技術項的修正不需要套模式時，於 `domain/` 的主圖寫入或修改這次範圍內的類別、操作、關係與 S# 標籤，還沒有主圖時照 ooa skill（可由 ooad-workflow plugin 提供，或為與本 skill 資料夾同層的 `ooa` 資料夾）的 `templates/class-diagram.puml` 建立。
3. THINK 依 [快速畫圖規範](rules/快速畫圖規範.md) 在快速模式，或這個 plan 沒跑過 ooad 而技術項的修正不需要套模式時，決定主圖上這次範圍內的類別分進哪個模組。
4. DELEGATE 使用 ood-architecture skill（可由 ooad-workflow plugin 提供，或為與本 skill 資料夾同層的 `ood-architecture` 資料夾）在快速模式，或這個 plan 沒跑過 ooad 而技術項的修正不需要套模式時，以 `domain/` 的主圖與 Step 3 決定的模組劃分，以寫入架構設定檔與產出模組圖為範圍，兩者都沒有時不得自行代替，停止並請使用者安裝 ooad-workflow plugin，agent 不支援 plugin 時改為把 `ood-architecture` 資料夾複製到同層。
5. THINK 依 [驗收核對規範](rules/驗收核對規範.md) 核對主圖能走完這個 plan 的每一段驗收旅程，走不通時這個 plan 跑過 ooad 的回到 Step 1 帶入缺口直接修、沒跑過的回到 Step 2。

### Phase 4 --- 發布 truth

1. DELEGATE 依 [sync_domain.py](scripts/sync_domain.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 push --dry-run 列出這次發布會對 `specs/truth/domain/` 造成的檔案異動（含只有標色變動的模組圖），因 truth 被別人改過而拒絕時回到 Phase 2，以腳本的輸出為準。
2. DELEGATE 依 [truth-changes](../truth-changes/SKILL.md) 以 inventory 帶入這次範圍、輸入差異與 Step 1 列出的檔案異動，盤點這次對 `specs/truth/domain/` 的新增、修改與刪除。
3. DELEGATE 依 [sync_domain.py](scripts/sync_domain.py) 與 [腳本執行規範](rules/script-執行規範.md) 以 push 把 `domain/` 的主圖、架構設定檔與模組圖發布到 `specs/truth/domain/`，並在模組圖標出這次 plan 新增的類別與成員，以腳本的輸出為準。
4. THINK 依 [憲法套用規範](../constitution/rules/憲法套用規範.md) 逐條核對 `specs/truth/domain/` 是否符合憲法條款。
5. WRITE 修正核對發現的問題，改到主圖或模組劃分時回到 Phase 3。

### Phase 5 --- 記錄結果

1. DELEGATE 依 [truth-changes](../truth-changes/SKILL.md) 以 record 把這次的異動以 `domain/` 為本 skill 的路徑記進 plan 的 `truth-changes.md` 並核對。
2. DELEGATE 依 [dev-finding](../dev-finding/SKILL.md) 與 [發現記錄規範](rules/發現記錄規範.md) 在設計中發現 spec.md 的缺口、驗收情境與 spec.md 矛盾，或使用者回答了 ooad 提出的需求問題時，以 record 記錄並寫上應修正的擁有者。
3. ASK 依 [串接規範](../plan-package/rules/串接規範.md) 在這次的結果是「不能改」時，列出擋住的規則、條款或上游事實與應交給的擁有者、使用者或 PM，不記錄並停止。
4. DELEGATE 依 [plan-package](../plan-package/SKILL.md) 以 record 記錄這次的結果是「改了」或「不用改」。
5. WRITE 回報這次的模式、產出、快速模式建議改跑完整 OOAD 的地方，以及既有系統尚未建模的提醒。
