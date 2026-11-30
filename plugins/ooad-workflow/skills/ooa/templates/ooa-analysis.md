# {{subject_name}} — OOA 分析紀錄

- 需求來源：[{{requirement_file_name}}]({{requirement_file_path}})
- 分析方法：[ooa-sop.svg]({{ooa_sop_path}})（物件導向分析：詳細思路圖）
- 做法：一句一句處理，每句分兩輪。第一輪「點的萃取」，第二輪「線的萃取」。第二輪發現漏掉的點會直接補上。
<!-- 重複開始：每次重跑一行 -->
- 重跑 {{rerun_number}}（{{rerun_date}}）：{{rerun_sentence_ids}}；送回原因：{{rerun_reason}}（{{returned_from_step}}）
<!-- 重複結束 -->

## 閱讀說明

**原文標註**

| 標記 | 意義 |
|---|---|
| 〔詞〕類別 / 物件 / 屬性 / 屬性值 / 行為 / 職責 / 侷限 | 第一輪萃取出的點 |
| ⟨片語⟩繼承L1 / 關聯L1 / 依賴L1 / 關聯類別L1 | 第二輪萃取出的線，對應本句線表的 L1 |
| 〔詞〕✗ | 第一次遇到、判斷後捨棄 |
| 沒有標記 | 前面的句子已經抽過 |

**判斷路徑的寫法**（每一段以節點編號開頭；原圖沒有編號，編號由 ooa skill 依點的萃取 1.x、線的萃取 2.x 編訂；2.3.1、2.3.2 與 2.4 的導覽方向是使用者補充的節點，不在原圖上）

| 編號 | 節點 |
|---|---|
<!-- 重複開始：每個 [OOA 詳細思路圖](../rules/baselines/ooa-詳細思路圖.md) 的判斷節點一列 -->
| {{node_number}} | {{node_figure_text}} |
<!-- 重複結束 -->

例如：`{{attribute_path_example}}`、`{{relation_path_example}}`。

**圖例**

- 「本句增量圖」只畫本句新增的元素；**黃底**是本句新開的類別。
<!-- 重複開始：有知識表時一次 -->
- {{knowledge_table_legend}}
<!-- 重複結束 -->
- 關係標籤帶 `[S#-L#]`，可追溯到產生它的句子；指向列舉的線帶 `[S#-P#]`，可追溯到開出該屬性的點。
- 基數寫法 `A 1 → B 0..*`：每個 B 對應 1 個 A，每個 A 對應 0..* 個 B；`→` 表示只有 A 需要知道 B（單向），`A 1 — B 0..*` 表示兩端都需要知道對方（雙向）。
- 圖上的線：`*--` 複合（實心菱形在整體端）、`o--` 聚合（空心菱形在擁有者端）、`--` 關聯；線尾加 `>` 表示單向，箭頭指向被知道的一方。

<!-- 重複開始：有略過的段落時一次 -->
**略過的段落**（不是本系統的需求）

<!-- 重複開始：每個略過的段落一行 -->
- 第 {{skipped_lines}} 行：{{skip_reason}}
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

| ID | 原文 | 判斷路徑 | 結果 |
|---|---|---|---|
<!-- 重複開始：每個點、待確認或捨棄項目一列 -->
| {{point_id}} | {{point_source_text}} | {{point_judgment_path}} | {{point_result}} |
<!-- 重複結束 -->

<!-- 重複開始：本句有線時一次 -->
**③ 線的萃取**

| ID | 原文 | 兩端 | 關係 | 判斷路徑 | 基數 |
|---|---|---|---|---|---|
<!-- 重複開始：每條線或捨棄的線一列 -->
| {{line_id}} | {{line_source_text}} | {{line_ends}} | {{relationship_type}} | {{line_judgment_path}} | {{multiplicity}} |
<!-- 重複結束 -->
<!-- 重複結束 -->
<!-- 重複開始：本句沒有線時一次 -->
**③ 線的萃取**：無。
<!-- 重複結束 -->

<!-- 重複開始：本句有可畫的新增元素時一次 -->
**④ 本句增量圖**

```mermaid
{{incremental_class_diagram}}
```
<!-- 重複結束 -->
<!-- 重複開始：本句沒有可畫的新增元素時一次 -->
**④ 本句增量圖**：無。
<!-- 重複結束 -->

<!-- 重複開始：本句改動知識表時一次 -->
知識表：{{knowledge_table_change}}
<!-- 重複結束 -->
<!-- 重複結束 -->
<!-- 重複結束 -->
<!-- 重複結束 -->

<!-- 重複開始：需求含設計需求時一次 -->
---

## {{chapter_number}}、設計需求

{{design_requirement_sentence_range}} 是{{design_principle_name}}的要求，說的是「之後要能怎麼擴充」，屬於 OOD 的範圍。OOA 只記成侷限，不改變模型結構。

| 句 | 原文摘要 | 侷限 |
|---|---|---|
<!-- 重複開始：每句設計需求一列 -->
| {{sentence_id}} | {{sentence_summary}} | {{constraint_description}} |
<!-- 重複結束 -->
<!-- 重複結束 -->

---

## 最終模型

### 類別圖

含行為附註的類別圖：[{{class_diagram_file}}]({{class_diagram_file}})

```mermaid
{{final_class_diagram}}
```

<!-- 重複開始：每張知識表一段 -->
### {{knowledge_table_heading}}

{{knowledge_table_note}}

{{knowledge_table_header_row}}
{{knowledge_table_divider_row}}
<!-- 重複開始：每個值一列 -->
{{knowledge_table_row}}
<!-- 重複結束 -->
<!-- 重複結束 -->

---

## 追溯索引

每個元素第一次被抽出的句子。

| 元素 | 出處 |
|---|---|
<!-- 重複開始：每組在同一句第一次抽出的元素一列 -->
| {{extracted_elements}} | {{first_source_sentence}} |
<!-- 重複結束 -->

## 待確認清單

| # | 出處 | 問題 |
|---|---|---|
<!-- 重複開始：每個待確認問題一列 -->
| {{question_id}} | {{question_source_sentences}} | {{question_description}} |
<!-- 重複結束 -->

<!-- 重複開始：有已解決的待確認問題時一次 -->
已解決：{{resolved_questions}}。
<!-- 重複結束 -->
