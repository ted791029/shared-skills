# system-design-patterns 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  sd([system-design<br/>逐輪推導架構])

  subgraph 外部
    ooad[[ooad]]
    consult[[consult]]
    clarify[[clarify]]
    tr[[technical-research]]
    sa[[system-analysis]]
  end
  sd -.->|類別與模式| ooad
  sd -.->|還沒釐清的需求| consult
  sd -.->|訪談使用者| clarify
  sd -.->|選技術產品| tr
  sd -.->|介面與計畫| sa
```

## 2. 各 skill 一張圖

每張圖只放三件事：能力、關鍵判斷（從規則中挑出最能代表這個 skill 的幾條）、不做什麼與交給誰。完整規則看 SKILL.md。

### system-design：逐輪推導架構

```mermaid
mindmap
  root((system-design))
    能力
      從系統的情境推出會遇到的問題、需要的解法與原因
      判斷某個架構元件現在需不需要
      依缺口的答案或改變的條件，接著既有的推導往下推
    關鍵判斷
      解法的每個成立條件在目前情境都是真的才使用，一個都用不上也是正常結果
      先減少每次的工作量，仍不夠才加機器
      會出錯、會遺失的問題先處理，變慢的最後處理
      沒有合適的解法時自己歸納做法，不拿相近的硬套
    不做
      不設計類別與設計模式 → ooad
      不釐清還說不清楚、不知道屬於哪個領域的需求 → consult
      不訪談使用者，只列出缺口 → clarify
      不選定技術產品 → technical-research
      不規劃介面與實作計畫 → system-analysis
```

規則 2 份、6 條
