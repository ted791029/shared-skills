# tech-tutor 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  learn([learn-tech<br/>從無到有教技術])

  learn -->|設想好情境後| consult

  subgraph 外部
    consult[[consult]]
    sd[[system-design]]
    ooad[[ooad]]
    tr[[technical-research]]
  end
  learn -.->|已有情境的架構| sd
  learn -.->|類別設計| ooad
  learn -.->|專案選技術| tr
```

## 2. 各 skill 一張圖

每張圖只放三件事：能力、關鍵判斷（從規則中挑出最能代表這個 skill 的幾條）、不做什麼與交給誰。完整規則看 SKILL.md。

### learn-tech：從無到有教技術

```mermaid
mindmap
  root((learn-tech))
    能力
      從還沒有這門技術的時候講起，先遇到問題才加入一樣新東西，做成可以快速複習的互動網頁
      修改已有的技術筆記
      把做好的筆記寫成影片腳本
    關鍵判斷
      情境由它自己設想，中途的提問也由它自己回答，不問使用者
      從頭到尾是同一張圖，同樣的東西留在原位，每一步只看得到多了什麼
      推導不出固定句型的步驟照樣解說，並標明是依來源文件整理
      影片腳本只在使用者要的時候寫，而且只用筆記裡已有的內容
    不做
      不自己推導解法 → consult 再交給對應領域的 skill
      不處理想做的東西或困擾的建議 → consult
      不處理已有系統情境的架構推導 → system-design
      不處理已有需求文字的類別設計 → ooad
      不替專案研究與選定技術 → technical-research
```

規則 1 份、3 條
