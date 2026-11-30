# 預計異動：{{skill_name}}

這次的修改：

<!-- 重複開始：每項修改一行 -->
{{change_number}}. {{change_description}}
<!-- 重複結束 -->

## 核心異動

標記：🟢 新增　🔴 移除　🟡 修改（底下附原本的寫法）　沒有標記表示不變

```mermaid
mindmap
  root(({{skill_name}}))
    能力
      %% 重複開始：異動後的每項能力與移除的能力，每項一行
      {{change_mark}}{{capability}}
        原本：{{original_text}}
      %% 重複結束
    關鍵判斷
      %% 重複開始：異動後的每條關鍵判斷與移除的判斷，每條一行
      {{change_mark}}{{key_judgment}}
        原本：{{original_text}}
      %% 重複結束
    不做
      %% 重複開始：異動後的每項不做的事與移除的項目，每項一行
      {{change_mark}}{{out_of_scope}}
        原本：{{original_text}}
      %% 重複結束
```

## 細節異動

<!-- 重複開始：有細節異動的每項能力一段 -->
- 能力「{{capability}}」
  <!-- 重複開始：每項細節異動一行 -->
  - {{detail_change}}
  <!-- 重複結束 -->
<!-- 重複結束 -->

## 會受影響的其他 skill

<!-- 重複開始：每個受影響的 skill 一行 -->
- {{affected_skill}}：{{impact_description}}
<!-- 重複結束 -->
