# ui-studio 能力地圖

## 1. 總覽：誰委派誰

實線是 SOP 中交給其他 skill 做的步驟，標籤是委派時機；虛線是 description 寫的「交由」，代表責任邊界。

```mermaid
flowchart LR
  uid([ui-design<br/>畫面設計與原型])
  ua([ui-assets<br/>素材選定與取得])

  uid -->|缺素材節、畫面要素材| ua

  subgraph 外部
    impl[[implement]]
    udir[[ui-direction]]
    uxp[[ui-ux-plan]]
    artd[[artifact-design]]
    dv[[dataviz]]
  end
  uid -.->|改程式碼| impl
  ua -.->|替換程式碼| impl
  uid -.->|SDD 設計方向| udir
  uid -.->|前端介面文檔| uxp
  uid -.->|Artifact 頁面| artd
  uid -.->|圖表| dv
```

## 2. 各 skill 一張圖

每張圖只放三件事：能力、關鍵判斷（從規則中挑出最能代表這個 skill 的幾條）、不做什麼與交給誰。完整規則看 SKILL.md。

### ui-design：畫面設計與原型

```mermaid
mindmap
  root((ui-design))
    能力
      設計新的前端畫面，產出靜態原型
      擲骰出多個視覺方向，讓使用者在選擇頁選定或重擲
      為既有畫面的收尾或單項改善產出修改規格
      檢查畫面的無障礙、效能、響應式等技術問題
      撰寫專案的 PRODUCT.md 與 DESIGN.md
    關鍵判斷
      沒有 DESIGN.md 但程式碼已有一致的風格時沿用，不另創一套
      只有要換掉或從頭建立外觀、使用者又沒說要像什麼時才擲骰，方向由使用者在選擇頁挑
      只問使用者產品事實，字體、色碼、版面這些細節自己決定
      設計系統文件只記程式碼或原型裡真的有的值，不寫未來希望
    不做
      不改專案程式碼，小修也寫成修改規格 → implement
      不選定或取得素材 → ui-assets
      不管 SDD 流程中的設計方向 → ui-direction
      不規劃前端介面文檔 → ui-ux-plan
      不設計 Artifact 頁面 → artifact-design
      不做圖表與資料視覺化 → dataviz
```

規則 27 份、273 條

### ui-assets：素材選定與取得

```mermaid
mindmap
  root((ui-assets))
    能力
      選定或更換圖示庫、插圖風格與照片來源
      取得素材檔案，記錄來源與授權
      找出畫面中用 emoji 代替圖示與缺圖的位置
    關鍵判斷
      專案已裝的圖示套件就沿用，一個專案只用一套圖示庫，缺的圖示找最接近的也不混用
      產品、店面、團隊這類真實照片只用使用者給的檔案，拿不到就放標示清楚的佔位圖
      只選允許商用的來源，並記下授權與署名方式
      視覺方向用不到插圖或照片時寫明不使用，不為填滿版面加裝飾
    不做
      不設計畫面，DESIGN.md 只動素材節 → ui-design
      不改程式碼也不裝圖示套件，要替換的位置列進素材清單 → implement
      被呼叫時不寫 DESIGN.md，回報選定的來源由呼叫者寫入
```

規則 3 份、14 條
