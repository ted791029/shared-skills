# ooad-workflow 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  ooad([ooad<br/>迴圈調度])
  ooa([ooa<br/>OOA 分析])
  sent([ooa-sentence<br/>單句萃取])
  refine([ood-refine<br/>Ⓑ 初步精煉])
  forces([ood-forces<br/>察覺 Forces])
  form([ood-form<br/>照模式卡改圖])
  arch([ood-architecture<br/>Ⓓ 軟體架構])

  ooad -->|OOA| ooa
  ooad -->|Ⓑ| refine
  ooad -->|Ⓒ 前半| forces
  ooad -->|Ⓒ 後半| form
  ooad -->|Ⓓ| arch
  ooa -->|逐批| sent

  subgraph 外部
    clarify[[clarify]]
    specify[[specify]]
    sa[[system-analysis]]
  end
  ooa -.->|需求缺口| clarify
  ooa -.->|規格書| specify
  ooa -.->|系統分析| sa
```

## 2. 各 skill 一張圖

每張圖只放三件事：能力、關鍵判斷（從規則中挑出最能代表這個 skill 的幾條）、不做什麼與交給誰。完整規則看 SKILL.md。

### ooad：迴圈調度

```mermaid
mindmap
  root((ooad))
    能力
      從需求走完 OOA→Ⓑ→Ⓒ→Ⓓ 迴圈
      已有 OOA 產物，接著做 OOD
      依某一步的發現決定回到哪一步
      接續既有的迴圈紀錄
    關鍵判斷
      每一步只看一個面向
      回到哪一步照固定的對照表決定，不自己判斷
      要回頭的地方不只一個時，先回最前面的步驟
      套模式全部沒有衝突才停，分模組全部通過才結束
    不做
      不自己分析或設計，每一步都委派
```

規則 6 份、24 條

### ooa：OOA 分析

```mermaid
mindmap
  root((ooa))
    能力
      逐句萃取，產出 OOA 紀錄與類別圖
      只重跑送回的句子
      把待確認問題的答案回寫
    關鍵判斷
      一個完整陳述算一句，設計需求句另列
      原文模糊處不中途問，記成待確認
      類別圖只放各句紀錄已記下的內容
    不做
      單句萃取 → ooa-sentence
      需求缺口訪談 → clarify
      OOD → ood-refine
```

規則 7 份、27 條

### ooa-sentence：單句萃取

```mermaid
mindmap
  root((ooa-sentence))
    能力
      萃取一句需求中的類別、屬性、行為與關係，寫入紀錄
    關鍵判斷
      只依本句與前面句子的原文
      不為了安排行為自己發明類別，泛稱也不開類別
      繼承只用在「是一種」的關係
      原文沒說數量時，數量寫成不限
    不做
      不問使用者，是 ooa 的 sub-agent
      整份彙整與檢查 → ooa
```

規則 11 份、47 條

### ood-refine：Ⓑ 初步精煉

```mermaid
mindmap
  root((ood-refine))
    能力
      用設計原則精煉成初版藍圖
      對改動的句子或 Ⓓ 指出的依賴重跑
    關鍵判斷
      每項修改都要對到現有模型的症狀
      只差在數值的概念不開成類別
      去除雙向關聯要先寫出唯一理由
      需求沒說怎麼做的規則，留給套模式那一步
    不做
      不套模式 → ood-forces、ood-form
```

規則 7 份、27 條

### ood-forces：察覺 Forces

```mermaid
mindmap
  root((ood-forces))
    能力
      察覺 Forces，找衝突並決定模式
      對新版藍圖再看一次
      帶使用者的答案續接同一輪
    關鍵判斷
      描述問題時照設計模式卡的句型填空，不自己改寫
      同一處有兩個以上的設計壓力才算衝突
      句型的空格要靠需求原文填，不靠推論
      解方只寫模式名稱
    不做
      只察覺，不改圖 → ood-form
```

規則 6 份、34 條

### ood-form：照模式卡改圖

```mermaid
mindmap
  root((ood-form))
    能力
      照設計模式卡改圖，產出新版藍圖與對照表
      修正 Ⓑ 指出違反原則的套法
    關鍵判斷
      照卡上的類別圖畫，只把角色名換成自己的類別
      卡上的角色、操作、關係都要用上，沒人呼叫也不能省
      只改這一輪決定要套模式的地方
      卡上沒有、自己加的東西，要指得出是哪句需求要的
    不做
      不決定要不要套、套哪個 → ood-forces
```

規則 5 份、22 條

### ood-architecture：Ⓓ 軟體架構

```mermaid
mindmap
  root((ood-architecture))
    能力
      依封裝變化與單向依賴分模組、檢查依賴，產出架構檔
      對新版藍圖整輪重做
    關鍵判斷
      類別放哪個模組只看需求的字面句
      一起出現不等於同一個變化
      插件之間只依賴抽象或穩定的類別
    不做
      不找衝突 → ood-forces
      不改藍圖 → ood-form
```

規則 6 份、27 條
