# {{topic_name}} 的 Ⓑ 精煉紀錄

<!-- 重複開始：每一輪一節 -->
## 第 {{round_number}} 輪

- 看的是：v{{viewed_version_number}}
- 範圍：{{diagnosis_scope}}
- 產生：{{refine_ids_and_snapshot}}

### 驗收核對

| 情境 | 走到哪些元素 | 結果 |
|---|---|---|
<!-- 重複開始：每個驗收情境或結果相同的一組情境一列；結果以 走得通、補上的 R#、Q#、不算缺口：<哪一項> 或 矛盾：<兩邊的原文> 開頭，沒有驗收情境時只留表頭 -->
| {{scenario_ids}} | {{walked_elements}} | {{walk_result}} |
<!-- 重複結束 -->

### 改動表

| R# | 原則 | 改動前 | 改動後 | 理由（症狀） |
|---|---|---|---|---|
<!-- 重複開始：每個 R# 一列 -->
| {{refine_id}} | {{principle}} | {{before_change}} | {{after_change}} | {{symptom_reason}} |
<!-- 重複結束 -->

### 留給 Ⓒ 的清單

| 變化 | 出處 | 目前在模型中的位置 |
|---|---|---|
<!-- 重複開始：每個變化一列 -->
| {{variation}} | {{variation_sources}} | {{current_location}} |
<!-- 重複結束 -->

### 仍存在的耦合

| 耦合 | 為什麼還在 |
|---|---|
<!-- 重複開始：每個耦合一列 -->
| {{remaining_coupling}} | {{coupling_reason}} |
<!-- 重複結束 -->

### 待確認問題

| # | 狀態 | 說明 |
|---|---|---|
<!-- 重複開始：OOA 與之前各步留下、本步自己開的每個需求 Q# 一列（含要問、預設與已解決） -->
| {{question_id}} | {{question_status}} | {{question_description}} |
<!-- 重複結束 -->

### 設計決定

| 要決定的事 | 原文 | 決定與理由 | 另一種做法會改什麼 | 回到哪一步 |
|---|---|---|---|---|
<!-- 重複開始：本步每個設計決定一列；原文寫 S# 與原文，或 Q#（使用者的答案或需求預設），都沒有時寫「無」 -->
| {{design_subject}} | {{source_sentence_or_question_id}} | {{design_decision}} | {{alternative_changes}} | {{step_to_return}} |
<!-- 重複結束 -->

### 推論前提

| 前提 | 用在哪裡 |
|---|---|
<!-- 重複開始：每個推論前提一列 -->
| {{inferred_premise}} | {{premise_usage}} |
<!-- 重複結束 -->

<!-- 重複結束 -->
