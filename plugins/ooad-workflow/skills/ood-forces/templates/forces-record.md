# {{topic_name}} 的 Ⓒ 前半察覺紀錄

<!-- 重複開始：每一輪一節 -->
## 第 {{round_number}} 輪

- 看的是：{{seen_version_and_compared}}
- 候選來源：{{candidate_sources}}
- 被改動的句子：{{changed_sentences}}
- 產生：{{produced_diagram}}
<!-- 重複開始：續接同一輪、補上被擋住的候選的結論時才有，每次補記一行 -->
- 補記：{{answered_question_ids}} 回答後補（{{addendum_date}}）
<!-- 重複結束 -->

<!-- 重複開始：被改動的句子不是「無」的輪次才有這一小節 -->
### 重核既有的 Force

| 既有的 Force 或候選 | 出處含的被改動句子 | 重核結果 |
|---|---|---|
<!-- 重複開始：scan_targets.py 列在 recheck 的每一項一列 -->
| {{existing_force_or_candidate}} | {{changed_sources}} | {{recheck_result}} |
<!-- 重複結束 -->

<!-- 重複結束 -->
### 候選的分型

| 候選 | 型 | 看到什麼 |
|---|---|---|
<!-- 重複開始：每個要分型的候選一列 -->
| {{typed_candidate_with_position}} | {{candidate_families}} | {{observed_fact_with_sources}} |
<!-- 重複結束 -->

### 察覺表

| 衝突 | Force（照句型，〈〉為目前情境） | 定位 | 分類 | 出處 |
|---|---|---|---|---|
<!-- 重複開始：每個 Force 一列 -->
| {{conflict_number}} | {{force_sentence}} | {{force_location}} | {{force_classification}} | {{force_sources}} |
<!-- 重複結束 -->

### 衝突表

| 衝突 | 衝突點 | Problem | 解方（模式） |
|---|---|---|---|
<!-- 重複開始：每組衝突一列 -->
| {{conflict_number}} {{conflict_title}} | {{conflict_point}} | {{problem}} | {{pattern_names}} |
<!-- 重複結束 -->

### 沒有衝突的候選

| 候選 | 句型的哪個空格填不出來 |
|---|---|
<!-- 重複開始：每個沒有衝突的候選一列 -->
| {{candidate_with_cards}} | {{unfillable_blank_with_source}} |
<!-- 重複結束 -->

### 預設的候選

| Q# | 候選 | 原文 | 狀態 | 預設 | 另一個答案會改什麼 | 回到哪一步 |
|---|---|---|---|---|---|---|
<!-- 重複開始：每個因預設而有句型填不出來的候選一列 -->
| {{preset_question_id}} | {{preset_candidate_with_cards}} | {{requirement_text_with_sources}} | 預設 | {{adopted_default_with_unfillable_blank}} | {{conflict_if_answered_otherwise}} | {{return_step}} |
<!-- 重複結束 -->

### 被擋住的候選

| 候選 | 擋住的需求問題 | 哪個空格 |
|---|---|---|
<!-- 重複開始：每個被 A 類需求問題擋住、還下不了結論的候選一列 -->
| {{blocked_candidate_with_cards}} | {{blocking_requirement_question}} | {{blocked_blank}} |
<!-- 重複結束 -->

### 本步的發現

| 發現 | 發現類型 |
|---|---|
<!-- 重複開始：每個發現一列 -->
| {{finding}} | {{finding_type}} |
<!-- 重複結束 -->

<!-- 重複結束 -->
