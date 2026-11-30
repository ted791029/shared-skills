# {{topic_name}} 的 Ⓓ 架構紀錄

<!-- 重複開始：每一輪一節 -->
## 第 {{round_number}} 輪

- 看的是：{{base_version}}
<!-- 重複開始：重做的輪次才有這一行 -->
- 重做的原因：{{redo_reason}}
<!-- 重複結束 -->
- 產生：{{produced_files}}

### 變因表

| 類別 | 因什麼而變（出處） | ① 設計需求哪一項會增刪它或它的同類 | ② 核心裡誰認得它 | 變化方式 | 模組 |
|---|---|---|---|---|---|
<!-- 重複開始：每個類別或一組變法相同的類別一列 -->
| {{class_names}} | {{change_cause_with_sources}} | {{design_requirement_change}} | {{known_by_core}} | {{variance_kind}} | {{module_name}} |
<!-- 重複結束 -->

### 移除判斷點

| 刪除（需求會刪的類別） | 其他要改的程式碼 | 結果 |
|---|---|---|
<!-- 重複開始：每個或每組需求會刪除的類別一列 -->
| {{removed_classes}} | {{code_to_change}} | {{removal_result}} |
<!-- 重複結束 -->

### 插件之間的依賴

| 插件之間的依賴 | 被依賴的類別穩定嗎？ | 方向 | 結果 |
|---|---|---|---|
<!-- 重複開始：每組插件之間的依賴一列 -->
| {{plugin_dependency}} | {{supplier_stability}} | {{dependency_direction}} | {{dependency_result}} |
<!-- 重複結束 -->

### 單向依賴

<!-- 重複開始：Level 0 一項、主體之間一項（只有一個 Level 0 時不寫）、插件之間一項 -->
- {{one_way_dependency_finding}}
<!-- 重複結束 -->

### 方針模擬

| 設計需求 | 主體 | 模組 | 新增或刪除的類別 | 要改的既有類別 |
|---|---|---|---|---|
<!-- 重複開始：OOA 設計需求表的每一條一列 -->
| {{design_requirement}} | {{requirement_subject}} | {{subject_module}} | {{added_or_removed_classes}} | {{existing_classes_to_change}} |
<!-- 重複結束 -->

### 仍存在的耦合

| 耦合 | 為什麼還在 |
|---|---|
<!-- 重複開始：每個耦合一列 -->
| {{remaining_coupling}} | {{coupling_reason}} |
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
