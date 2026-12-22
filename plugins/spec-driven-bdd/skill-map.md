# spec-driven-bdd 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  spec([specify<br/>流程起點的規格書])
  cos([clarify-over-specs<br/>規格盲點與需求變更])
  sbe([spec-by-example<br/>定義 PM 驗收旅程])
  tr([technical-research<br/>技術選型與堆疊維護])
  uidir([ui-direction<br/>視覺定調與設計系統])
  dd([domain-design<br/>業務類別設計主圖])
  sa([system-analysis<br/>盤點介面與排 Wave])
  pp([planner-provisioning<br/>分析前補齊規劃者])
  uxp([ui-ux-plan<br/>前端介面契約與原型])
  api([api-plan<br/>設計後端 API 契約])
  data([data-plan<br/>資料表設計與遷移])
  dsl([dsl-refine<br/>衍生端點測試規格])
  task([task<br/>排紅綠燈實作順序])
  ana([analyze<br/>實作前一致性體檢])
  impl([implement<br/>逐任務實作與收尾驗收])
  bdd([bdd<br/>紅綠燈與回歸驗證])
  pkg([plan-package<br/>迭代開立、串接與交付])
  mr([merge-review<br/>併入 main 與合併檢查])
  tc([truth-changes<br/>現況規格的變更帳])
  fd([feature-diff<br/>只看異動的 feature 原文])
  df([dev-finding<br/>開發中缺口的分流])
  con([constitution<br/>專案層級產出約束])

  spec -->|開立 plan| pkg
  cos -->|確認、記錄| pkg
  sbe -->|確認、記錄| pkg
  tr -->|確認、記錄| pkg
  uidir -->|確認、記錄| pkg
  dd -->|確認、記錄| pkg
  sa -->|確認、記錄| pkg
  pp -->|確認 plan| pkg
  uxp -->|確認、記錄| pkg
  api -->|確認、記錄| pkg
  data -->|確認、記錄| pkg
  dsl -->|確認、記錄| pkg
  task -->|確認、記錄| pkg
  ana -->|確認 plan| pkg
  impl -->|確認、交付| pkg
  df -->|確認、記錄| pkg
  pkg -->|交付前確認 AC| df

  tr -->|盤點、記錄| tc
  uidir -->|有異動時、記錄| tc
  dd -->|盤點、記錄| tc
  sa -->|查上游異動| tc
  api -->|盤點、記錄| tc
  data -->|盤點、記錄| tc
  dsl -->|查詢、盤點、記錄| tc
  dsl -->|記完 feature 異動| fd

  tr -->|發現缺漏| df
  uidir -->|spec 缺口| df
  dd -->|缺口、需求答案| df
  sa -->|衝突需上游修| df
  uxp -->|缺漏、衝突| df
  api -->|缺漏、衝突| df
  data -->|缺漏、衝突| df
  dsl -->|缺漏、端點回報| df
  task -->|拆任務前確認| df
  impl -->|發現缺漏、使用者修改、待改圖| df
  df -->|取代或補寫需求| cos
  df -->|取代 AC| sbe

  spec -->|完成後建議| cos
  spec -->|完成後建議| sbe
  sbe -->|沒有 spec.md| spec

  sa -->|新排進 Wave| pp
  sa -->|前端 Wave| uxp
  sa -->|後端 Wave| api
  sa -->|資料庫 Wave| data
  impl -->|燈號、驗證、重試、檢查問題| bdd
  impl -->|原始碼段外的檔| sa
  impl -->|改了原始碼段| task

  mr -->|合併後待補跑| pkg
  mr -->|解衝突後補記| tc
  mr -->|全部測試、改既有規則| bdd
  mr -->|決定改需求| cos
  mr -->|技術調整| df
  mr -->|決定改測試規格| dsl
  mr -->|決定要新任務| impl

  subgraph 外部
    clarify[[clarify]]
    uid[[ui-design]]
    a2s[[artifact-to-skill-engineering]]
    se[[skill-engineering]]
    ska[[speckit-analyze]]
    ooad[[ooad]]
    ooda[[ood-architecture]]
  end
  spec -->|描述有缺口| clarify
  cos -->|有面向可問| clarify
  sbe -->|有澄清標籤| clarify
  tr -->|架構缺口、限制| clarify
  sa -->|端點有疑慮| clarify
  con -->|條款缺口| clarify
  uidir -->|需方向、有異動| uid
  dd -->|完整模式、套模式| ooad
  dd -->|快速模式| ooda
  uxp -->|畫面變動、重測| uid
  pp -->|缺 Planner| a2s
  df -.->|需求缺口訪談| clarify
  impl -.->|改主圖| dd
  impl -.->|改契約與原型| uxp
  con -.->|改內建規則| se
  pp -.->|優化 Planner| se
  ana -.->|原版 spec-kit| ska
```

## 2. 各 skill 一張圖

每張圖只放三件事：能力、關鍵判斷（從規則中挑出最能代表這個 skill 的幾條）、不做什麼與交給誰。完整規則看 SKILL.md。

### specify：流程起點的規格書

```mermaid
mindmap
  root((specify))
    能力
      開立新 plan，把一段功能描述寫成功能規格書 spec.md
    關鍵判斷
      每個使用者故事單獨完成就要對使用者有價值，不把一個流程切成前後兩半
      只寫使用者觀察得到的行為，不指定語言、框架、資料庫或 API
      AI 自己選的預設值要同時列在「假設」，讓使用者看得到並推翻
      每個驗收情境的結果都要有一條功能或品質需求推導得出來
    不做
      不開立、追蹤或交付 plan → plan-package
      不自行訪談需求 → clarify
      不掃描規格盲點、不處理需求變更 → clarify-over-specs
      不做技術規劃與任務拆解 → technical-research、system-analysis、task
```

規則 3 份、13 條

### clarify-over-specs：規格盲點與需求變更

```mermaid
mindmap
  root((clarify-over-specs))
    能力
      掃描規格盲點，澄清後寫回規格書
      plan 進行中套用使用者或 PM 的需求變更
      依交辦改寫或補寫需求，讓規格書跟上保留的驗收案例與合併檢查的決定
    關鍵判斷
      只問答案會改變需求或驗收結果的缺口，技術與實作問題標為延後處理
      依「影響範圍 × 可能的解讀數」排序，一輪最多 5 題
      只為改需求而來時，只檢查變更波及的章節，不順便翻整份規格
      新增的行為能單獨交付才開新使用者故事，否則併入既有故事
      新需求和既有的使用者故事都無關時，提醒建議另開 plan，但不擋
    不做
      沒有 spec.md 時從頭產出規格書，技術修正 plan 要改需求時從最新的 main 開新分支再開 → specify
      不寫問題、不主持問答 → clarify
      不改驗收 feature → spec-by-example
      技術選型、實作方式與任務拆解的缺口 → technical-research、system-analysis、task
      不檢查 plan 狀態、不決定接下來跑哪些 skill → plan-package
```

規則 3 份、18 條

### spec-by-example：定義 PM 驗收旅程

```mermaid
mindmap
  root((spec-by-example))
    能力
      和 PM 用 Gherkin 寫出要 Demo 的驗收旅程
      規格變更後只增修受影響的驗收案例
      依 PM 保留的開發發現案例，改寫和它衝突的驗收案例
    關鍵判斷
      每個功能只挑 2–3 段 PM Demo 時非看不可的完整旅程，不追求涵蓋每條需求
      結果只寫 PM 現場看得到的，不寫請求次數或資料表內容
      規格沒寫清楚又會改變結果的地方，先照暫定假設寫完再標出待澄清，全部合計最多 10 處
      規格變動讓既有旅程變錯才算衝突、請使用者確認，其餘旅程連 PM 手改的內容都原樣保留
    不做
      不寫 spec.md → specify
      不掃描規格盲點、不改寫與驗收案例矛盾的需求 → clarify-over-specs
      不主持問答訪談 → clarify
      開發中發現的驗收案例與它們的去留 → dev-finding
      不衍生端點 feature，旅程沒驗到的需求細節也不補 → dsl-refine
      不檢查與記錄 plan 狀態 → plan-package
```

規則 7 份、35 條

### technical-research：技術選型與堆疊維護

```mermaid
mindmap
  root((technical-research))
    能力
      依技術方向選定技術，寫研究紀錄並更新技術堆疊
      依上游差異只重研受影響的決策
      修正開發中記下、指定由它修的技術問題，包括只做技術修正的 plan
    關鍵判斷
      只為有兩種以上合理做法的需求立研究議題，純業務規則不研究
      測試只規劃下游會為各端點產生的測試層，元件、單元測試直接移除；規定了依賴方向時可另列檢查依賴方向的工具
      測試有自己的 workspace、不屬於任何一個端點時，產品程式和測試分在根層兩個目錄，不並排；端點內的測試照語言慣例留在端點內
      要改已結案 plan 的決策時不動原檔，在本 plan 新增一項並寫明取代哪部分
    不做
      不研究檢查程式是否照主圖命名、畫面是否照原型的專案工具，這兩項由 implement 的檢查負責
      不寫功能規格 → specify
      不盤點、不記錄系統現況文件的異動 → truth-changes
      研究中發現的規格缺漏或不一致 → dev-finding
      不寫介面文檔 → system-analysis
      不拆任務 → task
      不檢查與記錄 plan 狀態 → plan-package
```

規則 4 份、27 條

### ui-direction：視覺定調與設計系統

```mermaid
mindmap
  root((ui-direction))
    能力
      系統分析前決定或延伸設計方向，更新產品背景與設計系統
      上游變更後依差異補跑，只改連帶受影響的部分
      修正開發中記下、指定由它修的設計問題
    關鍵判斷
      還沒有設計系統才建立新方向，只是加畫面就沿用既有方向補值，需求或使用者明說要換外觀才整個取代
      這次需求沒有使用者看得到的畫面時，不產出任何設計
      產品背景只記使用者族群、產品用途、能力邊界這類產品層級的事實，單一畫面的操作與欄位不寫
      規格缺少會影響設計的使用者或使用情境時不自己推測補上，只有品牌個性、設計禁區這類不屬於需求的事才問使用者
    不做
      不擬候選方向、不寫產品背景與設計系統的內容 → ui-design
      不替使用者挑方向，由使用者在選擇頁選定
      需求缺口不自己補 → dev-finding
      不檢查與記錄 plan 狀態 → plan-package
      不盤點、不記錄系統現況文件的異動 → truth-changes
      不寫 UI 契約與原型 → ui-ux-plan
```

規則 2 份、10 條

### domain-design：業務類別設計主圖

```mermaid
mindmap
  root((domain-design))
    能力
      系統分析前建立或增修整個系統的主圖、架構設定檔與模組圖
      需求變更後只重跑變動的需求
      修正開發中記下、指定由它修的設計問題
    關鍵判斷
      設計用的需求收業務概念、規則與設計需求（要能抽換、各自獨立或分層的部分），畫面版面、文案、效能都不收；驗收情境不寫進需求檔，另外交給 ooad 核對
      快速畫圖只動這次需求用到的類別、不預留擴充，需求要求擴充時照字面畫並建議改跑完整 OOAD
      完整設計時需求沒有設計需求、也沒確認過這次範圍時，先問有沒有要抽換、獨立或分層的部分再設計
      主圖走不通驗收旅程時直接補主圖，不為了走通改寫或略過驗收案例
    不做
      OOAD 流程本身 → ooad
      模組由哪一端實作、原始碼目錄 → system-analysis
      畫面與元件 → ui-ux-plan
      API 契約與資料表 → api-plan、data-plan
      需求缺口、會改變行為的需求答案、驗收案例與規格矛盾 → dev-finding
      不檢查與記錄 plan 狀態 → plan-package
      不盤點、不記錄系統現況文件的異動 → truth-changes
```

規則 5 份、9 條

### system-analysis：盤點介面與排 Wave

```mermaid
mindmap
  root((system-analysis))
    能力
      規劃 plan.md，依分析 Wave 委派各端點產出介面文檔
      依待補跑只重跑受影響的介面列與端點
      修正端點 Planner 回報的 plan.md 問題
      依實作補上 plan.md 的原始碼目錄與結構決策
    關鍵判斷
      端點是能獨立運作或保存資料的系統，程式分層不算端點
      由外而內分批分析：先前端，再後端，最後資料庫與檔案系統
      介面文檔一律開子代理，完整執行各端點的規劃 skill，改動再小也不自己寫
      主圖的模組在每個要執行它規則的端點各對到一個原始碼目錄，只顯示其他端點結果的端點不算；類別與操作照主圖命名，只有語言或框架不允許時才在別名表寫出程式名稱與理由
    不做
      不寫功能規格 → specify
      不做技術研究 → technical-research
      不寫各端點介面文檔 → ui-ux-plan、api-plan、data-plan 等各端點 Planner
      不配對、不補建 Planner → planner-provisioning
      設計方向與設計系統還沒備妥時不畫前端 → ui-direction
      開發發現與技術項的記錄 → dev-finding
      不拆任務 → task
      Planner 產出不合樣板時的優化 → skill-engineering
      不檢查與記錄 plan 狀態 → plan-package
      憲法條款與驗收案例無法並存時，由使用者或 PM 決定
```

規則 6 份、32 條

### planner-provisioning：分析前補齊規劃者

```mermaid
mindmap
  root((planner-provisioning))
    能力
      核對每個端點負責分析的 Planner 是否存在，為缺少的寫委派簡報並補建
    關鍵判斷
      Planner 名稱依介面編號的前綴（UI、API、DB、FS）對照，不依中文端點名稱
      已有與否看 skill 說明寫的負責端點，同名但負責別種端點算不符
      簡報除了範例素材，不寫特定功能的名詞與編號，Planner 才能套用到任何功能
      每份文檔先定好只屬這次迭代，還是之後持續增修的系統現況文件，不留給 Planner 自己判斷
    不做
      不規劃 plan.md、不執行分析批次 → system-analysis
      不檢查 plan 狀態 → plan-package
      不自己建立 Planner → artifact-to-skill-engineering
      已存在或職責不符的 Planner 的優化 → skill-engineering
      不寫進 plugin 安裝副本，改建在原始 repo，由使用者更新 plugin 後再分析
```

規則 2 份、12 條

### ui-ux-plan：前端介面契約與原型

```mermaid
mindmap
  root((ui-ux-plan))
    能力
      分析前端介面，產出 UI 契約與可開啟的 HTML 原型
      上游變更後依差異補跑，只改連帶受影響的介面
      依技術項或開發發現的回覆修正，例如補上測試擬定的元素定位
    關鍵判斷
      每個介面都要寫出成功、載入中、沒資料、出錯四種畫面，不能留空
      看得到的重要元素（標題、卡片、數值、提示、狀態標示）都要有定位，不只可操作的元素
      每種畫面寫出一個打開就呈現它的原型網址，和測試結束時停在它的驗收案例；沒有案例停在那裡或不是網頁的寫明理由，列為未檢查
      交給後端規劃的需求只寫要哪些資料與動作，不寫 API 路徑與欄位型別
      畫面必須讓涵蓋的驗收案例走得通，驗收案例和需求矛盾時不自己選邊
      修改既有介面只寫這次的改變，沒變的部分指回最近一次描述它的計畫
    不做
      計畫中的介面清單與分析順序有問題只回報 → system-analysis
      設計方向、設計系統與 tokens，含設計系統還沒建立時 → ui-direction
      原型的視覺設計與實測檢查 → ui-design
      不寫端點 feature 與 dsl.md → dsl-refine
      規格沒寫的行為，以及其他文件和 UI 契約不一致 → dev-finding
```

規則 3 份、17 條

### api-plan：設計後端 API 契約

```mermaid
mindmap
  root((api-plan))
    能力
      分析後端介面，增修 API 契約（OpenAPI）
      依上游差異只改受影響的契約
      修正技術項或開發發現點名的契約問題，包括只做技術修正的 plan
    關鍵判斷
      前端需要的每項資料與動作都要有 API，前端說不需要的就不開
      每個操作只列出讀寫哪些資料與儲存區、不列欄位，讓資料庫端照著設計
      契約要讓驗收案例走得通，不能只照需求字面，例如驗收要清單保留已取消的預約，取消就不能設計成刪除
      只做技術修正時，不改使用者看得到的行為，例如畫面上的錯誤訊息
    不做
      plan.md 的介面列與 Wave 有問題只回報 → system-analysis
      前端產出錯缺、規格沒寫的行為、驗收案例與需求矛盾 → dev-finding
      不盤點、不記錄系統現況文件的異動 → truth-changes
      會改變使用者可見行為的修正，留給有需求的 plan 處理
```

規則 3 份、14 條

### data-plan：資料表設計與遷移

```mermaid
mindmap
  root((data-plan))
    能力
      分析資料庫端，增修資料模型（DBML）並寫遷移步驟
      依上游差異重新判斷，包括沒排進 Wave 但 API 契約有變時
      修正技術項或開發發現點名的資料模型與遷移問題，包括只做技術修正的 plan
    關鍵判斷
      只為 API 要保存的資料建表與欄位，前面沒要求的不建
      每個索引都要對得到一個實際查詢，例如分頁、排序或去重
      一次寫多筆時寫出交易範圍、失敗時怎麼回滾，以及檔案在交易前還是後處理
      每項結構異動都寫遷移步驟，並交代既有資料怎麼填入、回填或刪除
    不做
      plan.md 的介面列與 Wave 有問題只回報 → system-analysis
      API 契約缺操作等前一層產出的錯缺、規格沒寫的行為 → dev-finding
      不盤點、不記錄系統現況文件的異動 → truth-changes
      會改變使用者可見限制的修正，留給有需求的 plan 處理
```

規則 4 份、15 條

### dsl-refine：衍生端點測試規格

```mermaid
mindmap
  root((dsl-refine))
    能力
      把驗收案例衍生成各端點可直接寫成測試的 feature 與句型說明 dsl.md
      驗收 feature 或介面文檔改了時，只更新受波及的端點 feature
      修正被交辦的規則、句型或技術項，含技術修正 plan
    關鍵判斷
      同一組操作在前端照順序全部保留，後端只留要驗的那一個動作，其餘改寫成前提；第一個操作之前的預期結果自成一組，各端點只補一個看得到它的動作
      驗收案例只分給畫面與 API 端點，資料庫端點只測資料表的結構與約束
      驗收沒寫到的失敗與邊界案例只能從 spec.md 的需求補，並和驗收衍生的案例分開列
      每句預期結果都要同時驗這次操作的回應，再從另一個管道查證一次
    不做
      不寫或澄清驗收 feature → spec-by-example
      不改 plan.md 與介面文檔 → system-analysis、各端點 Planner
      規格沒寫的行為與上游的錯漏不自行補上 → dev-finding
      不盤點、不記錄系統現況文件的異動 → truth-changes
      不另外整理給人核對的異動原文 → feature-diff
      不寫 step 程式、不執行測試 → bdd
      不檢查與記錄 plan 狀態 → plan-package
      技術修正不改使用者看得到的行為，要改時由使用者另開有需求的 plan
```

規則 12 份、86 條

### task：排紅綠燈實作順序

```mermaid
mindmap
  root((task))
    能力
      把端點測試規格與介面文檔拆成實作任務清單
      上游改了時依差異補排任務
      修正 implement 交回的未勾選任務
      為只修技術問題的 plan 排修正任務
      規定了依賴方向時，在收尾排設定並執行架構檢查的任務
    關鍵判斷
      同一功能先排資料庫、再後端、最後前端，讓每層測試失敗都只因本層還沒做
      已打勾的任務原樣保留，之後改過的規則另排修正；只改說明或只刪案例的改動只排重新執行，不重做紅燈綠燈
      有介面或程式檔沒有測試案例驅動時停下，不自己補任務
      有原型時，前端骨架任務要讀原型，全域樣式、字型和沒有測試案例走到的共用版面在這裡建立，原型自己的外框不搬進產品
      新的資料庫遷移檔用當下的時間當版號，不接在既有版號後面加一，多人才不會取到同一個號碼
      既有的測試設定不符合 bdd 的就緒條件（例如前端沒設單一動作逾時）時，排一個補設定的基礎任務
      新建測試環境時，能平行跑的測試讓每個平行單位各用一套資料庫和 port，平行數沒指定時依可用記憶體自動決定；既有只有一份的環境不順便改造
    不做
      不排建立專案自己的主圖對應檢查或原型比對工具的任務，這兩項由 implement 的檢查負責
      不寫測試規格與測試句型，缺案例時退回 → dsl-refine
      不改實作計畫與介面文檔 → system-analysis
      不確認開發中發現的驗收案例 → dev-finding
      不檢查與記錄 plan 狀態 → plan-package
      不寫產品程式 → implement
      不寫測試步驟、不跑紅燈綠燈 → bdd
```

規則 7 份、45 條

### analyze：實作前一致性體檢

```mermaid
mindmap
  root((analyze))
    能力
      實作前檢查這次 plan 各產物的一致性與覆蓋缺口，只出報告
    關鍵判斷
      只有產物缺漏才停，腳本回報的問題或要重跑的 skill 都繼續分析並列進報告
      需求的每個操作、條件和門檻都有任務承接才算覆蓋，候選任務要讀過測試規則確認
      只有最高優先（P1）故事的需求沒覆蓋才算擋實作的最嚴重問題
      成功標準看量測對象：系統決定的列入檢查，取決於真實使用者行為的排除
    不做
      不修改任何產物，修正與缺漏都交給產出它的 skill
      原版 spec-kit 專案的分析 → speckit-analyze
      不重跑 skill、不重做交叉檢查 → plan-package
      不掃描 spec.md 盲點並寫回 → clarify-over-specs
```

規則 6 份、29 條

### implement：逐任務實作與收尾驗收

```mermaid
mindmap
  root((implement))
    能力
      依任務清單把功能實作成程式碼，收尾驗收後交付
      每個功能做完以腳本檢查程式照主圖、畫面照原型，當場修正
      整個計畫做完請另一個 AI 只找問題地審查，問題交回修正
    關鍵判斷
      使用者直接要修的問題，先交開發發現記下再排任務，不直接改程式
      照任務清單的順序一次只做一個，前面有任務沒完成就停，不自己跳過或補做
      標了紅燈、綠燈、重構、重跑的任務整個交給 bdd，bdd 停下就停，只有綠燈因測試程式寫錯停下時自動補跑一次紅燈再綠燈
      產品檔放到計畫原始碼目錄沒列的位置時，先請 system-analysis 補進計畫、再請 task 修正後續任務，這個任務才算完成
      程式和主圖或原型不一致時預設改程式，不准留著沒人用的宣告或用註解帶過；只有照圖做會違反規格、圖本身矛盾、語言不允許或沒有需求用到時才記下來，最後集中交給擁有者改一次
      檢查或審查的同一個問題修兩輪還不過就停下回報，不改記成要改圖
      派給 bdd 修正時原文列出每個檢查問題，不得自行放寬
      不能開子代理時自己依同一份清單審查，報告寫明不是獨立審查
      報告還有沒解決的項目時，那一項不能寫符合
    不做
      不拆任務、不自己改未勾選的任務 → task
      不自己跑紅燈、綠燈、重構、重跑與全端點驗證 → bdd
      不改 feature 與 dsl.md → dsl-refine
      不改 plan.md 的原始碼段 → system-analysis
      開發中發現的問題，或認為規格、契約該改 → dev-finding
      不檢查 plan 狀態、不自己交付 → plan-package
      交付後把 main 併進來與合併檢查 → merge-review
      收尾發現的不符合，除了主圖、原型與審查的問題可修，其他不修，寫進報告由使用者決定
      不自己改主圖與原型 → domain-design、ui-ux-plan
```

規則 12 份、48 條

### bdd：紅綠燈與回歸驗證

```mermaid
mindmap
  root((bdd))
    能力
      對指定範圍執行紅燈、綠燈或重構其中一個階段
      句型只改說明時，確認既有測試步驟不用改並重跑範圍
      執行所有端點的測試，和上次結果比對找出回歸
    關鍵判斷
      紅燈時測試一跑就通過，要故意改壞對應的產品程式，證明測試抓得到，改壞處留到綠燈才還原
      綠燈只能改產品程式，發現測試程式寫錯不自己修，停下來請先重跑紅燈；畫面打開原型照搬同一個元素的結構與樣式，範圍用不到的子元素不做
      綠燈先把範圍馬上用到的主圖類別與操作寫成空骨架，綠燈結束時每個操作都要實作並真的被呼叫，用不到的刪掉，不留空本體或註解
      原型狀態對應到驗收案例時，在案例結束時畫面停在該狀態處量測畫面樣式
      上次通過、這次失敗才算回歸，而且要先單獨重跑一次，排除偶發失敗
      重構時把程式對齊業務類別主圖，只接受計畫別名表列出的名稱；收到檢查問題清單時逐項修，元素缺少與樣式不同一律修；主圖本身缺漏時不改主圖、程式也不偏離，只列出不一致
      慢的端點修正後只重跑結果會變的案例：紅燈改壞後只跑原本通過的，綠燈與重構只跑原本失敗的；綠燈、重構最後一次只跑部分時，要再整份跑一次才存結果
      前端測試沒替單一動作設預設逾時，算測試設定沒就緒
    不做
      不產生或修正 feature、dsl.md 與用語表 → dsl-refine
      介面文檔有錯、規格沒寫的行為 → dev-finding
      不依任務清單逐項執行 → implement
      不拆任務，句型要改測試寫法時改排紅燈 → task
      測試環境或測試設定沒就緒時（包括 step、Driver 或測試設定落在 specs/ 底下、前端測試沒設單一動作逾時）不自己安裝、改設定或往 specs/ 寫測試程式，交給使用者處理
```

規則 9 份、70 條

### plan-package：迭代開立、串接與交付

```mermaid
mindmap
  root((plan-package))
    能力
      開立以當下時間編號的 plan 資料夾與異動紀錄
      確認目標是這個分支進行中的 plan（交付過也算），列出輸入變了、要重跑的 skill
      記錄各 skill 這次跑完是改了還是不用改
      一次看完多個要重跑的 skill，替全部不受影響的記下不用改
      條件齊全後把上次交付以來的修改交付成一個 commit，可交付多次
      列出放棄的還原步驟，交付過的 plan 只還原到上次交付，之後併入的別人內容不受影響
    關鍵判斷
      被上游擋住、改不了時不記錄，讓它一直列為要重跑
      重跑時只依變了的輸入逐項判斷，不整份重做
      任務全勾、測試全過、異動紀錄相符、沒有要重跑的 skill、交叉檢查通過、程式照主圖、畫面照原型、合併檢查通過且沒過期，八項都成立才問要不要交付；檢查腳本無法執行也算不成立，沒檢查到的畫面逐一列給使用者
      一次看完多個 skill 時，拿不準、有連帶異動或要用到該 skill 的專門知識就留給它自己重跑
      第一次交付不要求合併檢查，交付完指示先做合併檢查；正在合併或報告還沒交付時才要求通過
      已經在 main 上、或同一個分支又開了下一個的 plan 唯讀，進行中的 plan 交付後仍可修改
      建議一個分支一個 plan，不強制；前一個交付完就能在同一個分支再開，並提醒 PR 會變大、只能一起合併
      前一個 plan 還沒交付，或交付後又有沒交付的修改時，不能開下一個
      使用者直接要 skill 改東西、還沒記錄過的，先記成開發發現或技術項，負責那份資料的 skill 才動手
    不做
      不替使用者重跑各 skill，由使用者依序執行
      不執行還原指令也不推送，由使用者自己做
      不寫 spec.md，已經在 main 上的 plan 要修就在自己進行中的 plan 處理或開新的 → specify
      不拆任務也不實作 → task、implement
      不記錄或核對系統現況文件的異動 → truth-changes
      不記錄或確認開發發現 → dev-finding
      不跑測試 → bdd
      不把 main 併進分支、不做合併檢查 → merge-review
```

規則 3 份、23 條

### merge-review：併入 main 與合併檢查

```mermaid
mindmap
  root((merge-review))
    能力
      把最新的 main 併進自己的分支並解衝突，產生一份只寫你要做什麼的報告
      把你對問題的回答交給對應的 skill 修改，改完重新檢查
      確認報告還算不算數，供交付與 PR 的檢查使用
      合併進 main 之後才發現錯誤時，在新分支比對當時的合併並修正
    關鍵判斷
      分支上 main 還沒有的 plan 都是自己的，不還原也不刪除；整個分支只有一份報告，放在進行中的 plan
      兩邊要求的行為相反時不自己選，先照 main 的做法，列成問題等你決定
      沒有衝突標記的地方也要找矛盾；測試全過不代表合併正確，逐一比對不是你改卻變了的內容並還原
      兩邊都改過的內容，合併後漏了行就不算可以合併：補回來、列成問題問你，或寫明新的內容已經包含兩邊的改法
      你的決定會改掉同事已經合併的行為時，先和同事確認過才動手，也寫進 PR 說明
      你同意保留的改動只對當時的內容有效，之後又變了就重新問
      main 沒有新內容也要產生報告，重跑時只問新的問題
      上次測試之後沒有影響結果的變動就沿用測試結果，不重新執行
    不做
      不 commit、不推送，由交付一起 commit → plan-package
      不改寫需求 → clarify-over-specs
      不改測試規格與句型 → dsl-refine
      不寫程式與測試 → implement、bdd
      不修改已結案的 plan，同事的和自己先前的都一樣，調整記在進行中的 plan
      不自己記錄解衝突後漏記的異動 → truth-changes
      不審查程式碼品質
```

規則 4 份、24 條

### truth-changes：現況規格的變更帳

```mermaid
mindmap
  root((truth-changes))
    能力
      改系統現況文件（truth）前，盤點這次要新增、修改、刪除什麼
      改完把異動記進 plan 的異動紀錄，並和 git 的實際變動核對
      讓下游查出上游改了哪些現況文件
    關鍵判斷
      先在既有現況文件找描述同一對象的內容，找得到就算修改，不另寫一份
      上游每一項改動都要標出會不會波及，不受影響也要寫理由
      對不到需求編號或技術必要的改動不列，需求以外的問題不自己定原因
      規則改名記成同一條的修改並寫出原名，不記成刪舊加新，以免已實作的程式被排去移除
    不做
      不決定改什麼、不動手改現況文件 → 各負責的 skill，如 technical-research、api-plan、data-plan、dsl-refine
      需求以外發現的問題 → dev-finding
      不開立、不交付 plan → plan-package
      驗收案例對測試規則的涵蓋表 → dsl-refine
      給使用者看的 feature 異動原文 → feature-diff
```

規則 2 份、16 條

### feature-diff：只看異動的 feature 原文

```mermaid
mindmap
  root((feature-diff))
    能力
      把 plan 改過的端點 feature 照原樣抄成只含異動的唯讀副本，讓人核對 Example 是不是要的情境
      dsl-refine 記完 feature 異動後，產生一份副本提醒使用者核對
    關鍵判斷
      從 plan 開立時的基準比到現在，連還沒 commit 的修改也算；已結案的 plan 不產生
      改過的行上方標出原本的內容，刪掉的整段留成註解，只改預設值註解的收進一個說明檔
      用另一套方法重新解析、核對副本，沒通過就照實列出是哪個檔、哪條 Rule，不手動補副本
      副本不進 git，每次重跑整個覆蓋，沒有異動時不留資料夾
    不做
      不改 feature，要修正交給 dsl-refine 改來源檔
      不記錄、不查詢系統現況文件的異動 → truth-changes
      合併 main 時別人的內容有沒有被動到 → merge-review
      不判斷產物之間是否一致 → analyze
```

規則 0 份、0 條

### dev-finding：開發中缺口的分流

```mermaid
mindmap
  root((dev-finding))
    能力
      把開發中發現的規格缺口、不一致或缺陷記下，並指出誰來修
      記下使用者直接提出要修的問題或技術調整，任何 plan 都可以
      拆任務前與交付前請 PM 確認開發中新增的驗收案例
    關鍵判斷
      依 PM 操作產品看不看得出差異分類：看得出就加驗收案例，看不出就記成技術項，拿不準時當看得出
      違反已核准需求的直接交修，不再加驗收案例讓 PM 重確認
      交給出錯那份資料的負責人修，不是發現的人，多份都錯時只交最上游那份
      PM 保留的發現和原需求矛盾或原需求沒寫到時，交需求的負責人改寫或補寫，不讓兩者並存
      使用者直接要新增或改變需求時不加驗收案例，交給需求的負責人改寫
      使用者直接提出的 bug 與技術調整一律留下技術項，負責人就是轉來的那個 skill 也一樣
    不做
      不修正問題，由出錯資料的負責 skill 修
      不訪談需求缺口 → clarify
      不寫也不改 PM 提的驗收案例 → spec-by-example
      不改寫需求 → clarify-over-specs
      不記錄或查詢系統現況文件的異動 → truth-changes
      不開立、記錄或交付 plan → plan-package
      只修技術問題的 plan 裡 PM 看得出的發現不處理，改開有需求的 plan → specify
```

規則 3 份、21 條

### constitution：專案層級產出約束

```mermaid
mindmap
  root((constitution))
    能力
      訂立或增修專案憲法，約束各 skill 產出物的內容與格式
    關鍵判斷
      只為這次需求涉及的產出物寫條款，其他產出物看起來也適用也只列建議
      要指得出寫在哪份產出物的哪一段、寫成什麼樣，才寫成條款
      與既有條款重複或衝突時改既有條款，不另寫一條「優先於」它的新條款
      只有照條款寫就一定違反的內建規則才列為被覆寫，能同時遵守的寫成增補
    不做
      不改 skill 本身的內建規則或流程步驟 → skill-engineering
      不檢查產物之間的一致性 → analyze
      其他產出物的條款不順手補寫，由使用者決定下次再增修
```

規則 5 份、25 條
