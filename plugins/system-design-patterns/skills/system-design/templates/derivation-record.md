# {{topic}} 系統設計推導

## 結論

{{conclusion_summary}}

| 輪次 | 遇到的問題 | 解法 | 做法 |
|---|---|---|---|
<!-- 重複開始：每一輪一列 -->
| {{round_number}} | {{problem_summary}} | {{solution_name}} | {{applied_design_summary}} |
<!-- 重複結束 -->

## 起點

- Context：{{starting_context}}

| 項目 | 內容 | 依據 |
|---|---|---|
<!-- 重複開始：每個數字或要求一列 -->
| {{fact_name}} | {{fact_value}} | {{fact_basis}} |
<!-- 重複結束 -->

## 推導

<!-- 重複開始：每一輪一組 -->
### 第 {{round_number}} 輪：{{solution_name}}

- Context：{{round_context}}
<!-- 重複開始：這個解法的每個 Force 一行，句子取自[系統設計關鍵句型](../rules/baselines/系統設計關鍵句型.md) -->
- Force {{force_number}} {{force_name}}：{{filled_force_sentence}}（依據：{{force_basis}}）
<!-- 重複結束 -->
- Problem：{{problem_statement}}
- Solution：{{applied_solution}}
- 必須回答：
<!-- 重複開始：「必須回答」的每個問號一列，順序相同；沒有對應解法的一輪沒有這一段 -->
  {{question_number}}. {{concrete_answer}}
<!-- 重複結束 -->
- 新的 Context：{{new_context}}

<!-- 重複結束 -->
## 其他解法

| 解法 | 不成立的地方 | 何時重新考慮 |
|---|---|---|
<!-- 重複開始：[系統設計關鍵句型](../rules/baselines/系統設計關鍵句型.md)中每個沒用到的解法一列 -->
| {{unused_solution_name}} | {{unmet_force_or_blank}} | {{reconsider_condition}} |
<!-- 重複結束 -->

## 缺口

| 缺口 | 目前的預設 | 答案不同時的改變 | 影響的輪次 |
|---|---|---|---|
<!-- 重複開始：每個缺口一列 -->
| {{gap_question}} | {{current_default}} | {{change_if_different}} | {{affected_rounds}} |
<!-- 重複結束 -->
