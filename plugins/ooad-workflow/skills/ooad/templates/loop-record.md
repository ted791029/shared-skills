# {{topic_name}} 的 OOA＋OOD 迴圈紀錄

- 主題：{{topic_slug}}
- 需求：{{requirement_file}}
- OOA：{{ooa_record_file}}、{{ooa_diagram_file}}
- 狀態：{{loop_status}}

## 版次表

| 版次 | 檔案 | 由哪一步產生 | 底圖 | 改了什麼 | 紀錄在哪一節 |
|---|---|---|---|---|---|
<!-- 重複開始：每個總版本一列，依版號順序 -->
| {{version}} | [{{blueprint_file}}]({{blueprint_file}}) | {{producing_step_round}} | {{base_version}} | {{version_changes}} | [{{step_record_file}}]({{step_record_file}}) 第 {{step_round_number}} 輪 |
<!-- 重複結束 -->

## 掛在版次上的產出

| 版次 | 檔案 | 由哪一步產生 | 紀錄在哪一節 |
|---|---|---|---|
<!-- 重複開始：每個衝突圖、架構模型檔、架構檢視檔一列 -->
| {{version}} | [{{attached_file}}]({{attached_file}}) | {{producing_step_round}} | [{{step_record_file}}]({{step_record_file}}) 第 {{step_round_number}} 輪 |
<!-- 重複結束 -->

## 發現表

| # | 發現於 | 看的是 | 發現 | 出處 | 出口 | 去處 | 處理於 |
|---|---|---|---|---|---|---|---|
<!-- 重複開始：每一步回來的每個發現一列，依發生順序，編號接續 -->
| {{finding_number}} | {{found_in_step_round}} | {{looked_at}} | {{finding}} | {{finding_sources}} | {{exit_code}} | {{destination}} | {{handled_in}} |
<!-- 重複結束 -->
