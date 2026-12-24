# tech-tutor 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  learn([learn-tech<br/>從無到有教技術])
  video([tech-video<br/>筆記拍成動畫])

  learn -->|設想好情境後| consult
  video -->|還沒有筆記時| learn

  subgraph 外部
    consult[[consult]]
    sd[[system-design]]
    ooad[[ooad]]
    tr[[technical-research]]
    ui[[ui-design]]
  end
  learn -.->|已有情境的架構| sd
  learn -.->|類別設計| ooad
  learn -.->|專案選技術| tr
  video -.->|網頁動態| ui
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
    關鍵判斷
      情境由它自己設想，中途的提問也由它自己回答，不問使用者
      從頭到尾是同一張圖，同樣的東西留在原位，每一步只看得到多了什麼
      推導不出固定句型的步驟照樣解說，並標明是依來源文件整理
    不做
      不自己推導解法 → consult 再交給對應領域的 skill
      不處理想做的東西或困擾的建議 → consult
      不處理已有系統情境的架構推導 → system-design
      不處理已有需求文字的類別設計 → ooad
      不替專案研究與選定技術 → technical-research
      不做影片 → tech-video
```

規則 1 份、3 條

### tech-video：筆記拍成動畫

```mermaid
mindmap
  root((tech-video))
    能力
      把一門技術或已有的筆記做成 4 到 6 分鐘、有旁白與字幕的解說動畫
      修改已經做好的影片，只重做有改的那幾段
    關鍵判斷
      整支影片只用一個生活比喻，同樣的東西從頭到尾長得一樣，不把筆記網頁的圖搬來當畫面
      先看到壞掉的樣子、停下來想，才加入一樣新東西，指令與正式名稱最後才說
      底色只表示現在的狀態，平常、出事、停下來想、解決了各一種顏色，不為了好看換色
      每個動作跟著旁白說到的那個字發生，不寫死秒數
    不做
      不弄懂技術、不撰寫或修改筆記 → learn-tech
      不做網頁與前端畫面的動態 → ui-design
      不剪輯既有錄影，也不做實拍與宣傳片，由使用者另外處理
```

規則 1 份、6 條
