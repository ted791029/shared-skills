# {{subject_name}} — OOA 分析紀錄

- 需求來源：[{{requirement_file_name}}]({{requirement_file_path}})
- 分析方法：[ooa-sop.svg]({{ooa_sop_path}})（物件導向分析：詳細思路圖）
<!-- 重複開始：每次重跑一行 -->
- 重跑 {{rerun_number}}（{{rerun_date}}）：{{rerun_sentence_ids}}；送回原因：{{rerun_reason}}（{{returned_from_step}}）
<!-- 重複結束 -->

## 閱讀說明

- 標註：`〔詞〕類別P1` 是點，`⟨片語⟩關聯L1` 是線，編號對到本句的點表、線表；`〔詞〕✗` 是捨棄；沒有標記的是前面已經抽過的。
- 路徑：節點編號接答案，全形括號是依據；只有要判斷的地方才寫依據。
- 增量圖只畫本句新增的元素，**黃底**是本句新開的類別；線上的 `[S#-L#]` 對到產生它的句子。
- 基數 `A 1 → B 0..*`：每個 B 對應 1 個 A，每個 A 對應 0..* 個 B；`→` 單向、`—` 雙向。

| 節點 | 問什麼 |
|---|---|
| 1.1 | 具備特定意義的詞彙？ |
| 1.2 | 是可實際存在的實體？ |
| 1.3 | 不是抽象的分類名詞？（否：存在且唯一 → 物件） |
| 1.4 | 開新屬性 |
| 1.5 | 區分職責、行為、侷限 |
| 2.1 | 關係的時機：需求定義，或從行為發現 |
| 2.2 | 關係在行為之外仍存在？ |
| 2.3 | IS-A 或 HAS-A |
| 2.3.1 | 部分能獨立存在於整體之外？ |
| 2.3.2 | 擁有者有控制權？ |
| 2.4 | 基數與導覽方向 |
| 2.5 | 升級成關聯類別？ |

<!-- 重複開始：有略過的段落時一次 -->
**略過的段落**（不是本系統的需求）

<!-- 重複開始：每個略過的段落一行 -->
- 第 {{skipped_lines}} 行：{{skip_reason}}
<!-- 重複開始：段落提到對本系統的設計或驗收的期待時，每條期待一行 -->
  - 提示：{{hint_summary}}（第 {{hint_line_number}} 行）
<!-- 重複結束 -->
<!-- 重複結束 -->
<!-- 重複結束 -->

<!-- 重複開始：每個需求章節一段 -->
---

## {{chapter_number}}、{{chapter_title}}

<!-- 重複開始：每句或每組合併的句子一段 -->
### {{sentence_heading}}

<!-- 重複開始：單句時一次 -->
> 「{{sentence_text}}」
<!-- 重複結束 -->
<!-- 重複開始：合併多句時每句一行 -->
> {{sentence_id}}「{{sentence_text}}」
<!-- 重複結束 -->

<!-- 重複開始：原文經前處理還原時一次 -->
（{{preprocessing_note}}）
<!-- 重複結束 -->

<!-- 重複開始：合併多句時一次 -->
這{{merged_sentence_count}}句結構相同，合併記錄。
<!-- 重複結束 -->

<!-- 重複開始：本句沒有新增元素時一次 -->
無新增（{{already_extracted_note}}）。
<!-- 重複結束 -->

<!-- 重複開始：本句有新增元素時一次 -->
**① 標註原文**

<!-- 重複開始：單句時一次 -->
{{annotated_sentence}}
<!-- 重複結束 -->
<!-- 重複開始：合併多句時每句一行 -->
- {{sentence_id}}：{{annotated_sentence}}
<!-- 重複結束 -->

**② 點的萃取**

| ID | 路徑 | 結果 |
|---|---|---|
<!-- 重複開始：依萃取順序，每個點、捨棄的詞或待確認問題一列，依去處取下列一種寫法（合併多句時 ID 寫 S#-P#） -->
| {{point_id}} | 1.2 是（{{entity_evidence}}） → 1.3 是（{{class_evidence}}） → 開新類別 | 類別 `{{class_name}}`{{class_note}} |
| {{point_id}} | 1.2 是（{{entity_evidence}}） → 1.3 否，存在且唯一（{{uniqueness_evidence}}） → 開新物件 → 歸入 `{{class_name}}` | 物件 `{{object_name}}`（`{{class_name}}` 的實例{{object_state_note}}） |
| {{point_id}} | 1.2 是（{{entity_evidence}}） → 1.3 否，存在且唯一（{{uniqueness_evidence}}） → 開新物件 → 尚未分類 → 開新類別 | 類別 `{{class_name}}`（只有一個實例） |
| {{point_id}} | 1.2 是（{{entity_evidence}}），屬於外部邊界 → 開一個邊界類別 | 邊界類別 `{{class_name}}`{{class_note}} |
| {{point_id}} | 1.2 否 → 1.4 {{attribute_answer}} | {{attribute_result}} |
| {{point_id}} | 1.5 {{behavior_kind}} | {{behavior_result}} |
| {{point_id}} | 補充 {{supplemented_point_ref}} → {{supplement_judgment_path}} | {{point_result}} |
| {{point_id}} | {{point_judgment_path}} | 〔重跑 {{rerun_number}}：{{rerun_reason}}〕{{point_result}} |
| ✗ | 1.1 否（{{discard_reason}}） → 捨棄 | 捨棄「{{discarded_word}}」 |
| 待確認 | {{pending_point_ids}} | {{question_id}}（{{question_status}}），見待確認清單 |
<!-- 重複結束 -->

<!-- 重複開始：本句有線時一次 -->
**③ 線的萃取**

| ID | 兩端 | 關係 | 路徑 | 基數 |
|---|---|---|---|---|
<!-- 重複開始：依萃取順序，每條線一列，依關係取下列一種寫法 -->
| {{line_id}} | {{line_ends}} | {{has_a_relationship}} | 2.1 {{relation_timing_path}} → 2.3 HAS-A → {{has_a_judgment_path}} → 2.4（{{multiplicity_evidence}}） → 2.5 {{association_class_answer}} | {{multiplicity}} |
| {{line_id}} | {{subclass_name}} — {{superclass_name}} | 繼承 | 2.1 需求定義 → 2.3 IS-A | — |
| {{line_id}} | {{line_ends}} | 依賴 | 2.1 從行為（{{action_name}}） → 2.2 否 | — |
| {{line_id}} | {{line_ends}} | {{relationship_type}} | {{supplemented_node}}（補充 {{supplemented_line_ref}}；{{supplement_evidence}}） | {{multiplicity}} |
| {{line_id}} | {{line_ends}} | {{relationship_type}} | 〔重跑 {{rerun_number}}：{{rerun_reason}}〕{{line_judgment_path}} | {{multiplicity}} |
<!-- 重複結束 -->
<!-- 重複結束 -->
<!-- 重複開始：本句沒有線時一次 -->
**③ 線的萃取**：無。
<!-- 重複結束 -->

<!-- 重複開始：正式紀錄中本句或重跑有可畫的新增元素時一次（片段檔不寫 ④） -->
**④ 本句增量圖**

<!-- 重複開始：第一次萃取有可畫的新增元素時一次 -->
```mermaid
{{incremental_class_diagram}}
```
<!-- 重複結束 -->
<!-- 重複開始：每次重跑新增可畫元素時一次 -->
重跑 {{rerun_number}}：

```mermaid
{{rerun_incremental_class_diagram}}
```
<!-- 重複結束 -->
<!-- 重複結束 -->
<!-- 重複開始：正式紀錄中本句與重跑都沒有可畫的新增元素時一次（片段檔不寫 ④） -->
**④ 本句增量圖**：無。
<!-- 重複結束 -->

<!-- 重複開始：只有本句新增知識表的列或列舉值、點表結果欄沒有寫成「<知識表名> +1 列 <值>」時一次 -->
知識表：{{knowledge_table_change}}
<!-- 重複結束 -->
<!-- 重複結束 -->
<!-- 重複結束 -->
<!-- 重複結束 -->

<!-- 重複開始：需求含設計需求時一次 -->
---

## {{chapter_number}}、設計需求

{{design_requirement_sentence_range}} 是{{design_principle_name}}的要求，屬於 OOD 的範圍。OOA 只把品質要求記成侷限。

| 句 | 原文摘要 | 侷限 |
|---|---|---|
<!-- 重複開始：每句設計需求一列 -->
| {{sentence_id}} | {{sentence_summary}} | {{constraint_description}} |
<!-- 重複結束 -->
<!-- 重複結束 -->

---

<!-- 重複開始：有知識表時一次 -->
## 知識表

<!-- 重複開始：每張知識表一段 -->
### {{knowledge_table_heading}}

{{knowledge_table_note}}

| 名稱 | {{knowledge_column_names}} | 出處 |
|---|{{knowledge_column_dividers}}|---|
<!-- 重複開始：每個值一列 -->
| {{value_name_zh}} ({{value_name_en}}) | {{knowledge_column_values}} | {{knowledge_row_source_points}} |
<!-- 重複結束 -->
<!-- 重複結束 -->

---
<!-- 重複結束 -->

## 追溯索引

每個元素第一次被抽出的句子。

| 元素 | 出處 |
|---|---|
<!-- 重複開始：每組在同一句第一次抽出的元素一列 -->
| {{extracted_elements}} | {{first_source_sentence}} |
<!-- 重複結束 -->

## 待確認清單

| # | 出處 | 狀態 | 問題 | 預設 | 另一個答案會改什麼 | 回到哪一步 |
|---|---|---|---|---|---|---|
<!-- 重複開始：每個未解決的待確認問題一列（片段檔末尾只列本批的問題，從 Q1 編號） -->
| {{question_id}} | {{question_source_points}} | {{question_status}} | {{question_description}} | {{adopted_default}} | {{other_answer_changes}} | OOA |
<!-- 重複結束 -->

<!-- 重複開始：有已解決的待確認問題時一次 -->
已解決：{{resolved_questions}}。
<!-- 重複結束 -->
