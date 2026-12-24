# requirement-clarify 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  clarify([clarify<br/>訪談使用者拍板])
  consult([consult<br/>拆開並找領域])

  consult -->|先問清楚、補缺口| clarify
  consult -->|同領域一起推導| domain

  subgraph 外部
    domain[[依需求選出的領域 skill]]
    cos[[clarify-over-specs]]
    sd[[system-design]]
    ooad[[ooad]]
    specify[[specify]]
  end
  clarify -.->|掃描規格盲點| cos
  consult -.->|需求已清楚的架構| sd
  consult -.->|類別設計| ooad
  consult -.->|規格書| specify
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

### consult：拆開並找領域

```mermaid
mindmap
  root((consult))
    能力
      從一個說不清楚的需求或煩惱，問出要解決的事，交給對應領域推導後回覆建議
      接續先前的諮詢，依新的答案更新建議
      替其他 skill 釐清情境並取得領域建議，問題交回呼叫的 skill 回答
    關鍵判斷
      使用者想做或已決定要做的東西算是做法，只記成現況，要列的是它要解決的困擾
      每一題都只靠生活或工作經驗就答得出來，不出現技術名稱，也不請使用者選技術
      答不確定就採用最簡單的假設並標明影響，不追問；標推薦的選項就是這個假設
      沒有對應的領域 skill 時，只說明需要哪種知識，不給做法，也不硬塞給相近的 skill
    不做
      不自己推導解法 → 依需求選出的領域 skill
      不處理需求已清楚的系統架構推導 → system-design
      不處理已有需求文字的類別設計 → ooad
      不處理只補既有需求缺口的訪談 → clarify
      不撰寫功能規格書 → specify
```

規則 3 份、6 條
