# {{topic_name}} 的 OOA＋OOD 流程紀錄

- 主題：{{topic_slug}}
- 需求：{{requirement_file}}
- 驗收：{{acceptance_path_or_none}}
- 主圖：{{main_diagram_file}}
- OOA：{{ooa_record_file}}
- 狀態：{{loop_status}}
<!-- loop_status 三種寫法：結束，最終版 v<n>／進行中，做到 <步驟>／等待使用者回答：Q<n>、Q<m>；步驟是 OOA、Ⓑ、Ⓒ 前半、Ⓒ 後半、Ⓓ；沒有驗收情境時驗收寫「無」 -->

## 直接修

| R# | 發現於 | 問題 | 怎麼修 | 依據 |
|---|---|---|---|---|
<!-- 重複開始：收尾檢查或設計完成後帶來的缺口，直接改主圖的每個改動一列，R# 接續主圖最大的號碼；Ⓒ 後半、Ⓓ 直接修的寫在它們自己的紀錄；發現於寫 收尾 或 驗收 -->
| {{refactor_id}} | {{found_in}} | {{problem}} | {{fix}} | {{basis}} |
<!-- 重複結束 -->

## 沒修好的問題

| 問題 | 在哪裡 | 試過什麼 |
|---|---|---|
<!-- 重複開始：每個沒修好、需求互相矛盾或未驗證而略過的項目一列 -->
| {{unfixed_problem}} | {{location}} | {{tried}} |
<!-- 重複結束 -->

## 預設表

| Q# | 發現於 | 原文 | 狀態 | 預設 | 另一個答案會改什麼 | 回到哪一步 |
|---|---|---|---|---|---|---|
<!-- 重複開始：每一筆需求預設一列（設計的事不記在這裡）；狀態寫 預設 或 已解決；已解決的「預設」寫答案與它的出處（使用者回答或驗收情境的編號），最後兩欄寫「—」 -->
| {{question_id}} | {{found_in_step}} | {{source_sentences}} | {{preset_status}} | {{preset_answer}} | {{other_answer_changes}} | {{return_step}} |
<!-- 重複結束 -->
