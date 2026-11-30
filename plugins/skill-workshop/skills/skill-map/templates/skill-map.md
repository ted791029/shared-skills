# {{plugin_name}} 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  %% 重複開始：plugin 內每個 skill 一行
  {{skill_node_id}}([{{skill_name}}<br/>{{skill_short_label}}])
  %% 重複結束

  %% 重複開始：每對委派的 skill 一行
  {{caller_node_id}} -->|{{delegate_timing}}| {{callee_node_id}}
  %% 重複結束

  subgraph 外部
    %% 重複開始：plugin 外的每個 skill 一行
    {{external_node_id}}[[{{external_skill_name}}]]
    %% 重複結束
  end
  %% 重複開始：每條指向 plugin 外的交由一行
  {{owner_node_id}} -.->|{{handoff_subject}}| {{handoff_node_id}}
  %% 重複結束
```

## 2. 各 skill 一張圖

每張圖只放三件事：能力、關鍵判斷（從規則中挑出最能代表這個 skill 的幾條）、不做什麼與交給誰。完整規則看 SKILL.md。

<!-- 重複開始：plugin 內每個 skill 一段，順序同總覽 -->
### {{skill_name}}：{{skill_short_label}}

```mermaid
mindmap
  root(({{skill_name}}))
    能力
      %% 重複開始：每項能力一行
      {{capability}}
      %% 重複結束
    關鍵判斷
      %% 重複開始：每條關鍵判斷一行
      {{key_judgment}}
      %% 重複結束
    不做
      %% 重複開始：每項不做的事一行
      {{out_of_scope}}
      %% 重複結束
```

規則 {{rule_file_count}} 份、{{rule_count}} 條
<!-- 重複結束 -->
