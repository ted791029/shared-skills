# {{topic_name}} 的 OOA＋OOD 迴圈紀錄

- 主題：{{topic_slug}}
- 需求：{{requirement_file}}
- 主圖：{{main_diagram_file}}
- OOA：{{ooa_record_file}}
- 狀態：{{loop_status}}
<!-- loop_status 三種寫法：結束，最終版 v<n>／進行中，下一步：<步驟> 第 <n> 輪／等待使用者回答：Q<n>、Q<m>（知道答案後要接哪一輪時另加「；下一步：<步驟> 第 <n> 輪」） -->

## 版次表

| 版次 | 快照 | 由哪一步產生 | 上一版 | 改了什麼 | 紀錄在哪一節 |
|---|---|---|---|---|---|
<!-- 重複開始：每一版快照一列，依版號順序；v1 是 OOA 第 1 輪，上一版寫「無」；連結從 ood-{{topic_slug}}-reference/ 出發：快照連到 ../ood-{{topic_slug}}-history/主圖/，step_record_link 在 OOA 紀錄時是 ../ooa-{{topic_slug}}.md，同在 reference 的紀錄是檔名本身 -->
| {{version}} | [{{snapshot_name}}](../ood-{{topic_slug}}-history/主圖/{{snapshot_name}}) | {{producing_step_round}} | {{previous_version}} | {{version_changes}} | [{{step_record_file}}]({{step_record_link}}) 第 {{step_round_number}} 輪 |
<!-- 重複結束 -->

## 掛在版次上的產出

| 版次 | 檔案 | 由哪一步產生 | 紀錄在哪一節 |
|---|---|---|---|
<!-- 重複開始：局部圖/ 裡的每個檔案一列（每組衝突一張衝突圖；Ⓓ 每輪的設定檔、模組總覽、各模組圖與分了區的模組的各張視圖）；連結從 ood-{{topic_slug}}-reference/ 出發：檔案連到 ../ood-{{topic_slug}}-history/局部圖/，紀錄與本檔同在 reference，寫檔名本身 -->
| {{version}} | [{{attached_name}}](../ood-{{topic_slug}}-history/局部圖/{{attached_name}}) | {{producing_step_round}} | [{{step_record_file}}]({{step_record_file}}) 第 {{step_round_number}} 輪 |
<!-- 重複結束 -->

## 發現表

| # | 發現於 | 看的是 | 發現 | 出處 | 出口 | 去處 | 處理於 |
|---|---|---|---|---|---|---|---|
<!-- 重複開始：每一步回來的每個發現一列，依發生順序，編號接續 -->
| {{finding_number}} | {{found_in_step_round}} | {{looked_at}} | {{finding}} | {{finding_sources}} | {{exit_code}} | {{destination}} | {{handled_in}} |
<!-- 重複結束 -->

## 預設表

| Q# | 發現於 | 原文 | 狀態 | 預設 | 另一個答案會改什麼 | 回到哪一步 |
|---|---|---|---|---|---|---|
<!-- 重複開始：各步回報的每一筆需求預設一列（含被需求預設排除的 Force 候選；設計的事不記在這裡），依回報順序 -->
| {{question_id}} | {{found_in_step_round}} | {{source_sentences}} | {{preset_status}} | {{preset_answer}} | {{other_answer_changes}} | {{return_step}} |
<!-- 重複結束 -->
