# {{topic_name}} 的 Ⓒ 後半對照表

<!-- 重複開始：每一輪一節 -->
## 第 {{round_number}} 輪

- 看的是：v{{viewed_version_number}}
- 衝突表：`{{forces_record_file}}` 第 {{forces_round}} 輪（衝突 {{conflict_numbers}}）
- 產生：{{saved_snapshot_or_no_change}}
<!-- 重複開始：Ⓑ-5、Ⓓ-6 送回或使用者指定、要重套既有的 C# 時才有這一行 -->
- 修正：{{corrected_cards_and_reason}}
<!-- 重複結束 -->

<!-- 重複開始：改了主圖的輪次才有這一小節 -->
### 本輪改了什麼

<!-- 重複開始：本輪每個 C# 一行 -->
- {{card_id}} {{pattern_name}}：{{conflict_summary}} → {{change_detail}}
<!-- 重複結束 -->
- 兩張卡疊在同一點：{{stacking_handling}}
- 照 Form 而和上一版不同：{{form_differences}}
- 卡上沒有、為了需求保留的：{{kept_for_requirements}}
- 卡上有但沒用到的：{{unused_card_elements}}
<!-- 重複開始：每個種類或顏色和卡上不同的類別一行 -->
- 和卡上不同：{{class_kind_or_color_and_reason}}
<!-- 重複結束 -->
- 和 OOA 的關係：{{ooa_relation}}

<!-- 重複結束 -->

<!-- 重複開始：每個 C# 的每張卡一張表 -->
**{{card_id}} {{pattern_name}}：{{conflict_topic}}**（Form：`{{form_file}}`；衝突 {{conflict_number}}）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
<!-- 重複開始：每個卡上元素或一組同類的卡上元素一列 -->
| {{card_elements}} | {{domain_elements}} | {{form_difference}} | {{kept_for_requirement}} |
<!-- 重複結束 -->
<!-- 重複開始：每組卡上沒有、為了需求保留的元素一列 -->
| — | {{extra_domain_elements}} | {{extra_difference}} | {{extra_reason}} |
<!-- 重複結束 -->

<!-- 重複結束 -->
### 設計決定

| 要決定的事 | 原文 | 決定與理由 | 另一種做法會改什麼 | 回到哪一步 |
|---|---|---|---|---|
<!-- 重複開始：本步每個設計決定一列 -->
| {{design_subject}} | {{source_sentence}} | {{design_decision}} | {{alternative_changes}} | {{step_to_return}} |
<!-- 重複結束 -->

### 推論前提

| 前提 | 用在哪裡 |
|---|---|
<!-- 重複開始：每個推論前提一列 -->
| {{inferred_premise}} | {{premise_usage}} |
<!-- 重複結束 -->

### 本步的發現

| 發現 | 發現類型 |
|---|---|
<!-- 重複開始：每個發現一列 -->
| {{finding}} | {{finding_type_code}} |
<!-- 重複結束 -->

<!-- 重複結束 -->
