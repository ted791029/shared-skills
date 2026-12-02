# {{topic_name}} 的交接摘要

- 寫於：{{finished_step_round}}做完
- 主圖：`{{main_diagram_file}}`

## 主圖目前的設計

- 目前最新一版：{{latest_version}} `ood-{{topic_slug}}-history/主圖/{{latest_snapshot}}`

### 主要類別的職責

| 類別 | 職責（出處） |
|---|---|
<!-- 重複開始：每個主要類別或一組一起承擔同一件事的類別一列 -->
| {{class_names}} | {{responsibility_with_sources}} |
<!-- 重複結束 -->

### 套了哪些模式

| C# | 模式 | 套在哪裡 |
|---|---|---|
<!-- 重複開始：主圖上每個已套的 C# 一列 -->
| {{conflict_id}} | {{pattern_names}} | {{applied_location}} |
<!-- 重複結束 -->

### 流程怎麼串

<!-- 重複開始：每個主要流程一行 -->
- {{flow_name}}：{{flow_chain_with_sources}}
<!-- 重複結束 -->

## 還沒解決的問題

### 需求問題

| Q# | 問題 | 狀態 | 預設 |
|---|---|---|---|
<!-- 重複開始：狀態是預設或要問的每個 Q# 一列 -->
| {{question_id}} | {{question}} | {{question_status}} | {{preset_answer}} |
<!-- 重複結束 -->

### 待處理的發現

| # | 發現 | 去處 |
|---|---|---|
<!-- 重複開始：迴圈紀錄發現表中還沒處理的每個發現一列 -->
| {{finding_number}} | {{finding}} | {{destination_step_round}} |
<!-- 重複結束 -->

### 下一步要知道的推論前提

| 前提 | 用在哪裡 |
|---|---|
<!-- 重複開始：下一步範圍內的元素依賴的每個推論前提一列 -->
| {{inferred_premise}} | {{premise_usage}} |
<!-- 重複結束 -->

## 下一步要做什麼與範圍

- 下一步：{{next_step_round}}
- 看的是：{{viewed_version}}；比對：{{compared_version}}
- 要處理的：{{items_to_handle}}
- 下一個 Q#：{{next_question_id}}

### 範圍內的元素

| 元素 | 出處 |
|---|---|
<!-- 重複開始：每個範圍內的元素或一組出處相同的元素一列 -->
| {{scope_elements}} | {{element_sources}} |
<!-- 重複結束 -->

- OOA 紀錄只讀：{{sentence_ids}} 的逐句紀錄、設計需求與知識表
