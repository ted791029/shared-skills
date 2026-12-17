# RPG 的 Ⓑ 精煉紀錄

## 第 1 輪

- 看的是：v1
- 範圍：整張主圖
- 產生：R1–R7，存成 v2

### 驗收核對

| 情境 | 走到哪些元素 | 結果 |
|---|---|---|
| AC-01、AC-02 | `RPG.takeTurn` → `DecisionMaker` 選行動 → `Unit.hasEnoughMp` → `Unit.perform` | 走得通 |
| AC-03 | `Slime.die` → 召喚者 | R7 |
| AC-04 | `Slime.die` → `Unit.isAlive` | Q8（預設：召喚者已死亡時不回復） |
| AC-05 | `RPG.start` | 不算缺口：戰鬥訊息的文字格式 |

### 改動表

| R# | 原則 | 改動前 | 改動後 | 理由（症狀） |
|---|---|---|---|---|
| R1 | 封裝 | `Unit` 的 hp、mp、state，`AI.seed` 沒有可見度 | 全部 `-` | 屬性不是私有的 |
| R2 | 封裝 | 所有操作都是 `+` | `RPG.takeTurn` 改 `-`；`Unit.die`、`Slime.die` 改 `#` | 公開的操作只有自己呼叫 |
| R3 | 封裝 | `RPG.hasEnoughMp(unit, action)` 讀 `unit.mp` | `Unit.hasEnoughMp(action)` | RPG 讀角色的屬性再替角色判斷 |
| R4 | 區分主動和被動物件 | `Unit.takeTurn()` 跑 (S1)–(S3)，並回頭呼叫 `RPG.hasEnoughMp()` | `RPG.takeTurn(unit)` 跑流程 | 原文 S22–S24 主詞是 RPG；被動物件回呼主動物件 |
| R5 | 去除雙向關聯 | `Troop "1" -- "1..*" Unit [S1-L1、S5-L1]` | `Troop "1" --> "1..*" Unit`；`Unit ..> Troop`（`perform` 的 `ownTroop` 參數） | 角色知道軍隊的唯一理由是召喚 |
| R6 | 組合取代繼承＋依賴反轉三步驟 | `Unit <\|-- Hero`、`Unit <\|-- AI [S16-L1]`、`AI <\|-- Slime [S38-L1]` | 抽出 `DecisionMaker` 與子類別 `Player`、`AI`；`Unit "1" *--> "1" DecisionMaker`；`Unit <\|-- Slime`；刪除 `Hero` | Hero 與 AI 只差在怎麼選；Slime 繼承 AI 只為重用 |
| R7 | 承接需求 | `Slime.die` 的附註直接替召喚者回復 30 HP，`Unit` 沒有回復 HP 與判斷存活的操作 | `Unit` 補 `+heal(amount: int)`、`+isAlive(): bool`；`Slime.die` 的附註改成 `召喚者.isAlive()` 時呼叫 `召喚者.heal(30)` | S38 寫召喚者回復 30 HP，Q8（本步開的預設）寫召喚者已死亡時不回復，`Unit` 沒有承接這兩個行為的操作（AC-03） |

### 留給 Ⓒ 的清單

| 變化 | 出處 | 目前在模型中的位置 |
|---|---|---|
| 技能的效果差異、增刪技能 | S32–S42、設計需求 S48 | `Unit.perform` 依 action 分支（行動表） |
| 死亡時的處理依角色種類不同（史萊姆要回補召喚者） | S38 | `Unit.die`、`Slime.die` |
| AI 擴充 | 設計需求 S47 | R6 已抽出 `DecisionMaker`，Ⓒ 再確認 Force |

### 仍存在的耦合

| 耦合 | 為什麼還在 |
|---|---|
| `Troop --> Unit` 與 `Unit ..> Troop` | 召喚要把史萊姆加入自己的軍隊；已從關聯降為參數依賴 |

### 待確認問題

| # | 狀態 | 說明 |
|---|---|---|
| Q3 | 預設 | HP、MP、STR 初始值從哪裡來（OOA 預設：照 spec 的角色表） |
| Q5 | 預設 | 狀態倒數在一回合中的哪個時間點扣（OOA 預設：整回合結束時） |
| Q8 | 預設 | 史萊姆死亡時召喚者已經死亡，還要不要回復召喚者 30 HP（本步開的預設：不回復，由 R7 承接） |

### 設計決定

| 要決定的事 | 原文 | 決定與理由 | 另一種做法會改什麼 | 回到哪一步 |
|---|---|---|---|---|
| `Unit.getState()` 換成 `Unit.isInState(state): bool` | S42「依據目標角色的當前狀態，而有不同的效果」 | 不做：一拳攻擊只用 `getState()` 判斷目標的狀態，需求已滿足，對不到診斷表的症狀 | `Unit` 新增 `isInState(state)` 取代 `getState()`，新增一個 R#，一拳攻擊的附註跟著改 | Ⓑ |

### 推論前提

| 前提 | 用在哪裡 |
|---|---|
| 同一位角色同時只在一支軍隊裡 | `RPG.takeTurn` 傳給 `perform` 的是角色所在的那一支軍隊（R5） |
