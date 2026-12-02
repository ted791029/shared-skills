# requirement-clarify 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  clarify([clarify<br/>訪談使用者拍板])

  subgraph 外部
    cos[[clarify-over-specs]]
  end
  clarify -.->|掃描規格盲點| cos
```

## 2. 各 skill 一張圖

每張圖只放三件事：能力、關鍵判斷（從規則中挑出最能代表這個 skill 的幾條）、不做什麼與交給誰。完整規則看 SKILL.md。

### clarify：訪談使用者拍板

```mermaid
mindmap
  root((clarify))
    能力
      訪談使用者，拍板需求中的缺漏、矛盾、模糊與未決事項，不由 AI 自行補完
    關鍵判斷
      先問答案一變、後續產出就要大改的缺口，命名與措辭往後排
      一題只讓使用者決定一件事，兩個疑點就拆成兩題
      已拍板或從上下文推得出唯一答案的不問，低風險的交給呼叫者帶著假設繼續
      回答對不上選項時引用原話追問，不自己挑最接近的選項
    不做
      不主動掃描 spec.md 的覆蓋盲點 → clarify-over-specs
      不把答案寫回產物，交還呼叫者寫入
```

規則 3 份、11 條
