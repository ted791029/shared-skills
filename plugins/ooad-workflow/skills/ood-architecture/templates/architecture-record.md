# {{topic_name}} 的 Ⓓ 架構紀錄

<!-- 重複開始：每一輪一節 -->
## 第 {{round_number}} 輪

- 看的是：v{{seen_version}} `ood-{{topic_slug}}-history/主圖/{{seen_snapshot}}`
<!-- 重複開始：第 2 輪起才有這三行 -->
- 比對：v{{compared_version}} `ood-{{topic_slug}}-history/主圖/{{compared_snapshot}}`（Ⓓ 第 {{previous_round}} 輪看的那一版）
- 重做的原因：{{redo_reason}}
- 範圍：{{redo_scope}}
<!-- 重複結束 -->
- 產生：設定檔 `v{{seen_version}}-D-第{{round_number}}輪-architecture.json`、模組總覽 `v{{seen_version}}-D-第{{round_number}}輪-模組總覽.mmd`、模組圖 {{module_diagram_files}}<!-- 有分區的模組：接著寫「、視圖 」與它的每張視圖檔名 `v{{seen_version}}-D-第{{round_number}}輪-模組{{module_number}}-{{module_id}}-視圖{{view_number}}-{{area_name}}.mmd`（從視圖0-總覽起）；沒有分區的模組不寫 -->

### 變因表

| 類別 | 因什麼而變（出處） | ① 設計需求哪一項會增刪它或它的同類 | ② 核心裡誰認得它 | 變化方式 | 模組 |
|---|---|---|---|---|---|
<!-- 重複開始：範圍內的每個類別或一組變法相同的類別一列（第 1 輪是每個類別） -->
| {{class_names}} | {{change_cause_with_sources}} | {{design_requirement_change}} | {{known_by_core}} | {{variance_kind}} | {{module_name}} |
<!-- 重複結束 -->
<!-- 重複開始：第 2 輪起範圍外的每個類別或一組變法相同的類別一列 -->
| {{class_names}} | 沿用第 {{judged_round}} 輪 | — | — | {{variance_kind}} | {{module_name}} |
<!-- 重複結束 -->

### 移除判斷點

| 刪除（需求會刪的類別） | 其他要改的程式碼 | 結果 |
|---|---|---|
<!-- 重複開始：每個或每組需求會刪除、本輪重判的類別一列 -->
| {{removed_classes}} | {{code_to_change}} | {{removal_result}} |
<!-- 重複結束 -->
<!-- 重複開始：第 2 輪起範圍外、上一次判斷通過的每個或每組類別一列 -->
| {{removed_classes}} | 沿用第 {{judged_round}} 輪 | 通過 |
<!-- 重複結束 -->

### 插件之間的依賴

| 插件之間的依賴 | 被依賴的類別穩定嗎？ | 方向 | 結果 |
|---|---|---|---|
<!-- 重複開始：每組本輪重判的插件之間的依賴一列 -->
| {{plugin_dependency}} | {{supplier_stability}} | {{dependency_direction}} | {{dependency_result}} |
<!-- 重複結束 -->
<!-- 重複開始：第 2 輪起兩端都在範圍外、上一次判斷通過的每組依賴一列 -->
| {{plugin_dependency}} | 沿用第 {{judged_round}} 輪 | 沿用第 {{judged_round}} 輪 | 通過 |
<!-- 重複結束 -->

### 單向依賴

<!-- 重複開始：Level 0 一項、主體之間一項（只有一個 Level 0 時不寫）、插件之間一項 -->
- {{one_way_dependency_finding}}
<!-- 重複結束 -->

### 方針模擬

| 設計需求 | 主體 | 模組 | 新增或刪除的類別 | 要改的既有類別 |
|---|---|---|---|---|
<!-- 重複開始：OOA 設計需求表中本輪重判的每一條一列 -->
| {{design_requirement}} | {{requirement_subject}} | {{subject_module}} | {{added_or_removed_classes}} | {{existing_classes_to_change}} |
<!-- 重複結束 -->
<!-- 重複開始：第 2 輪起沒碰到範圍內類別、上一次判斷沒有要改的既有類別的每一條一列 -->
| {{design_requirement}} | 沿用第 {{judged_round}} 輪 | 沿用第 {{judged_round}} 輪 | 沿用第 {{judged_round}} 輪 | 沒有 |
<!-- 重複結束 -->

### 仍存在的耦合

| 耦合 | 為什麼還在 |
|---|---|
<!-- 重複開始：每個本輪重判的耦合一列 -->
| {{remaining_coupling}} | {{coupling_reason}} |
<!-- 重複結束 -->
<!-- 重複開始：第 2 輪起沒碰到範圍內類別的每個耦合一列 -->
| {{remaining_coupling}} | 沿用第 {{judged_round}} 輪 |
<!-- 重複結束 -->

### 設計決定

| 要決定的事 | 原文 | 決定與理由 | 另一種做法會改什麼 | 回到哪一步 |
|---|---|---|---|---|
<!-- 重複開始：本步每個設計決定一列 -->
| {{design_subject}} | {{source_sentence}} | {{design_decision}} | {{alternative_changes}} | {{step_to_return}} |
<!-- 重複結束 -->

### 模組的結果

| 模組 | 類別 |
|---|---|
<!-- 重複開始：設定檔的每個模組一列 -->
| {{module_name}} | {{module_classes}} |
<!-- 重複結束 -->
| Client（模組外，相當於 Main） | {{client_assembly}} |

### 本步的發現

| 發現 | 發現類型 |
|---|---|
<!-- 重複開始：每個發現一列 -->
| {{finding}} | {{finding_type}} |
<!-- 重複結束 -->

<!-- 重複結束 -->
