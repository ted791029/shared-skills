---
name: skill-map
description: 使用者要看一個 plugin 的 skill 之間誰委派誰、每個 skill 有哪些能力與關鍵判斷，要產生或更新 plugin 的能力地圖（`skill-map.md`），或修改 skill 前要先看這次會動到哪些能力與判斷、會影響哪些其他 skill，或修改完要重新產生地圖並核對有沒有照計畫改，或 skill-engineering 委派這些工作，或呼叫 /skill-map 時使用此 skill。skill 的建立與修改交由 skill-engineering，skill 部件的撰寫交由 skill-form-sop、skill-form-rule、skill-form-template、skill-form-script，一般圖表與資料視覺化交由 dataviz。
---

## SOP

### Phase 1 --- 讀取現況

1. READ 讀取使用者指定的 plugin 與用法（產生地圖、預計異動或修改後核對）；預計異動時另讀修改計畫，修改後核對時另讀預計異動檔、目標 skill 這次的 git 差異與 plugin 根目錄現有的 `skill-map.md`（作為基準地圖）。
2. ASK 未指定 plugin 或用法時詢問使用者。
3. DELEGATE 依 [extract_map.py](scripts/extract_map.py) 與 [腳本執行規範](rules/script-執行規範.md) 列出 plugin 內每個 skill 的委派、交由、規則份數與條數。
4. READ 讀取 plugin 內每個 skill 的 SKILL.md 與 rules/。

### Phase 2 --- 產生地圖（預計異動且已有地圖時略過）

1. THINK 依 [總覽圖規範](rules/總覽圖規範.md) 為每個 skill 決定短標，並為每條委派與交由決定標籤。
2. THINK 依 [心智圖規範](rules/心智圖規範.md) 為每個 skill（修改後核對時只為目標 skill）整理能力、挑出關鍵判斷並改寫成白話、列出不做的事與交給誰。
3. WRITE 依 [skill-map.md](templates/skill-map.md) 與 [skill-map.example.md](templates/skill-map.example.md) 在 plugin 根目錄寫入 `skill-map.md`，修改後核對時只更新總覽圖與目標 skill 的一段。

### Phase 3 --- 預計異動（僅預計異動）

1. READ 讀取 git 上一次 commit 的 `skill-map.md` 中目標 skill 的一段，沒有 commit 過時改讀 Phase 2 寫入的版本。
2. THINK 依 [異動判斷規範](rules/異動判斷規範.md) 由修改計畫判斷目標 skill 的核心異動、細節異動與受影響的其他 skill。
3. WRITE 依 [skill-map-diff.md](templates/skill-map-diff.md) 與 [skill-map-diff.example.md](templates/skill-map-diff.example.md) 在 scratchpad 寫入 `skill-map-diff.md`，回報完整路徑與一句結論。

### Phase 4 --- 修改後核對（僅修改後核對）

1. THINK 依 [異動判斷規範](rules/異動判斷規範.md) 比對 Phase 2 重新產生的地圖、基準地圖、目標 skill 的 git 差異與預計異動檔，找出沒做到的預計異動與計畫外的異動。
2. WRITE 依核對結果回報使用者。
3. WRITE 刪除預計異動檔。
