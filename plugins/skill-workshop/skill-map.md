# skill-workshop 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  a2se([artifact-to-skill-engineering<br/>從範例建 skill])
  eng([skill-engineering<br/>建立與優化])
  drule([skill-derive-rule<br/>展開規則])
  dscript([skill-derive-script<br/>抽腳本])
  dtpl([skill-derive-template<br/>抽樣板])
  dbase([skill-derive-baseline<br/>抽基準])
  fsop([skill-form-sop<br/>SOP 格式])
  frule([skill-form-rule<br/>規則格式])
  ftpl([skill-form-template<br/>樣板格式])
  fscript([skill-form-script<br/>腳本格式])
  fbase([skill-form-baseline<br/>基準格式])
  map([skill-map<br/>能力地圖])

  a2se -->|寫範例、釐清後改、抽骨架| ftpl
  a2se -->|每份範例| clarify
  a2se -->|範例確認後| eng
  eng -->|推導主幹| fsop
  eng -->|依編排提案| dscript
  eng -->|依編排提案| drule
  eng -->|依編排提案| dbase
  eng -->|依編排提案| dtpl
  eng -->|確立根因、驗證時| map
  drule -->|指定的步驟| frule
  dscript -->|指定的步驟| fscript
  dtpl -->|指定的步驟| ftpl
  dtpl -->|樣板涵蓋規則時| frule
  dbase -->|指定的 Rule| fbase
  dbase -->|抽出後連動| frule
  dbase -->|樣板持有資料時| ftpl
  dbase -->|腳本持有資料時| fscript

  subgraph 外部
    clarify[[clarify]]
    dataviz[[dataviz]]
  end
  map -.->|一般圖表| dataviz
```

## 2. 各 skill 一張圖

每張圖只放三件事：能力、關鍵判斷（從規則中挑出最能代表這個 skill 的幾條）、不做什麼與交給誰。完整規則看 SKILL.md。

### artifact-to-skill-engineering：從範例建 skill

```mermaid
mindmap
  root((artifact-to-skill-engineering))
    能力
      以一份或多份 Artifact 範例為目標建立新 skill，範例可以是檔案、貼上的內容或一段敘述
    關鍵判斷
      只有敘述的 Artifact，先選一個業界慣用的產出格式寫成範例
      先和使用者把每份範例改到滿意，才抽骨架
      以骨架與範例當作預期，交給 skill-engineering 建立
    不做
      從預期產出出發的建立或優化 → skill-engineering
      只寫樣板 → skill-form-template
```

規則 0 份、0 條

### skill-engineering：建立與優化

```mermaid
mindmap
  root((skill-engineering))
    能力
      建立新 skill
      使用者對產出不滿意時，找出根因並優化 skill
      skill 和它依據的外部來源不一致時，修正成一致
    關鍵判斷
      找到第一個偏離預期的步驟，並在另一個領域的同類情境也驗證過，才算根因；沒有根因不改
      修正先選最前面能解決的層級：刪步驟、改掛載，最後才新增規則
      規則本文只寫換個領域也能判斷的標準，觸發案例的細節只放在範例
      既有部件要說得出它防止什麼失敗才留下，同一個失敗只留一處防止
    不做
      從 Artifact 範例出發 → artifact-to-skill-engineering
      只為指定步驟或規則抽腳本、規則、基準、樣板 → 對應的 skill-derive-*
      能力地圖的產生與異動比對 → skill-map
```

規則 7 份、37 條

### skill-derive-rule：展開規則

```mermaid
mindmap
  root((skill-derive-rule))
    能力
      為已寫好 SOP 的某個步驟展開規範，產出 RuleFile
    關鍵判斷
      單一機械動作、沒有容易出錯的判斷時不展開
      步驟做什麼留在 SOP，規則只寫怎麼做才合格
      多個條目要求相同、只差資料時只寫成一條規則，不逐條列
    不做
      抽出規則對照的條目清單 → skill-derive-baseline
      其他步驟的規範只提建議，由使用者決定
```

規則 1 份、5 條

### skill-derive-script：抽腳本

```mermaid
mindmap
  root((skill-derive-script))
    能力
      為某個步驟抽出可交給 Python 腳本的動作，並改成委派腳本
    關鍵判斷
      只抽相同輸入必定得到相同輸出的機械動作
      一次工具呼叫或一行現成指令就能做到的不寫腳本
      改成委派腳本的步驟，一併附上怎麼執行腳本的規範，且用 skill 自己的副本
    不做
      需要理解語意或和使用者互動的部分不寫進腳本，留給 AI
      其他步驟適合寫腳本時只提建議，由使用者決定
```

規則 2 份、6 條

### skill-derive-template：抽樣板

```mermaid
mindmap
  root((skill-derive-template))
    能力
      為約束產出格式的步驟抽出骨架與範例，並調整既有規則
    關鍵判斷
      產出結構每次都不同的步驟不抽樣板
      樣板只放結構，判斷標準留在規則
      規則中已由樣板完整表達的刪掉，只表達一部分的只留沒表達的部分
    不做
      產出要對照的代碼表、句型等資料 → skill-derive-baseline
      其他步驟的樣板與規則只提建議，由使用者決定
```

規則 2 份、8 條

### skill-derive-baseline：抽基準

```mermaid
mindmap
  root((skill-derive-baseline))
    能力
      把某條規則對照的條目清單、句型或外部來源原文抽成基準
    關鍵判斷
      只有條目多、逐字取自外部來源、被多處共用或只需選讀的資料才抽成基準
      基準內容只能取自規則原文或使用者提供的材料，不憑記憶補寫
      規則還沒掛到任何步驟時不抽，停下回報
      抽出後，規則、樣板與腳本都改為引用基準，不留可單獨修改的副本
    不做
      從步驟展開規則 → skill-derive-rule
      只寫基準檔 → skill-form-baseline
      其他規則的條目清單只提建議，由使用者決定
```

規則 2 份、9 條

### skill-form-sop：SOP 格式

```mermaid
mindmap
  root((skill-form-sop))
    能力
      撰寫或修改 SKILL.md 中需要設計流程與步驟的 SOP
    關鍵判斷
      Phase 控制在 3 至 5 個，壓縮後仍超過時考慮拆成另一個 skill
      每個步驟只用一個標準動詞、只產生一份產出
      檔案只在真正用到它的步驟掛上
      拿掉後任務仍完成、產出不變的步驟就刪
    不做
      SOP 以外的範例與樣板 → skill-form-template
```

規則 3 份、15 條

### skill-form-rule：規則格式

```mermaid
mindmap
  root((skill-form-rule))
    能力
      撰寫或修改任何 skill 的 RuleFile
    關鍵判斷
      每條規則只要求一件事，能單獨被違反的要求拆開
      描述要能判斷任何情境是否符合，案例只放在範例
      每條都要有好壞範例，並寫出符合哪項要求、違反會造成什麼後果
      MUST 違反就直接修正，SHOULD 遇到衝突才可偏離，MAY 不能當成必要條件
    不做
      基準檔 → skill-form-baseline
```

規則 2 份、13 條

### skill-form-template：樣板格式

```mermaid
mindmap
  root((skill-form-template))
    能力
      撰寫或修改任何 skill 的骨架與範例
    關鍵判斷
      寫給讀者的理由屬於產出，要保留
      每次都一樣的內容直接寫死，會變的才挖空；已抽成基準的資料不寫死
      範例要是完成的產出，用真實情境
    不做
      給 AI 的流程與判斷 → skill-form-sop、skill-form-rule
```

規則 3 份、11 條

### skill-form-script：腳本格式

```mermaid
mindmap
  root((skill-form-script))
    能力
      撰寫或修改任何 skill 的腳本
    關鍵判斷
      不等待互動輸入，缺參數就報錯結束
      結果輸出到 stdout，進度與錯誤輸出到 stderr
      錯誤訊息寫出哪裡錯與該怎麼修正
      優先用標準函式庫，依賴只宣告在腳本裡
    不做
      不呼叫作業系統特有的指令，改用標準函式庫
```

規則 3 份、14 條

### skill-form-baseline：基準格式

```mermaid
mindmap
  root((skill-form-baseline))
    能力
      撰寫或修改任何 skill 的基準檔
    關鍵判斷
      基準只放對照資料，不放要求
      逐字轉錄的原文不增刪改寫，自己的說明另外標成轉錄註記
      每份基準寫出來源，轉錄方式只有逐字或摘要
      要選讀的清單拆成索引與一項一檔
    不做
      要求、判斷標準與 RuleFile → skill-form-rule
```

規則 3 份、8 條

### skill-map：能力地圖

```mermaid
mindmap
  root((skill-map))
    能力
      產生或更新 plugin 的能力地圖，看誰委派誰與各 skill 的能力
      修改 skill 前，看這次會動到哪些能力與判斷、影響哪些 skill
      修改完重新產生地圖，核對有沒有照計畫改
    關鍵判斷
      關鍵判斷只挑 skill 特有的取捨，並改寫成白話
      改到能力、判斷或不做的意思，才算核心異動
      受影響的 skill 從委派、交由與讀取產出三種關係找
      修改後只提醒不符的項目
    不做
      建立與修改 skill → skill-engineering
      skill 部件的撰寫 → 各 skill-form-*
      一般圖表 → dataviz
```

規則 3 份、14 條
