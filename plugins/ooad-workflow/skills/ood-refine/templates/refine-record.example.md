# RPG 的 Ⓑ 精煉紀錄

## 第 1 輪

- 看的是：OOA 類別圖 `ooa-rpg.puml`、OOA 紀錄 `ooa-rpg.md`
- 範圍：整張 OOA 類別圖
- 產生：總版本 v1 `ood-rpg-v1.puml`

### 改動表

| R# | 原則 | 改動前 | 改動後 | 理由（症狀） |
|---|---|---|---|---|
| R1 | 封裝 | `Unit` 的 name、hp、mp、str、skills、state、stateRoundsLeft，`AI.seed` 沒有可見度 | 全部 `-` | 屬性不是私有的 |
| R2 | 封裝 | 所有操作都是 `+` | `RPG` 只公開 `start()`；`Unit.consumeMp` 改 `-`；`Unit.die`、`Slime.die` 改 `#` | 公開的操作只有自己呼叫 |
| R3 | 封裝 | `RPG.hasEnoughMp(unit, action)` 讀 `unit.mp` | `Unit.hasEnoughMp(action)` | RPG 讀角色的屬性再替角色判斷；同時關閉 Q7 |
| R4 | 封裝 | `RPG.start()` 把每位角色的 HP、MP、STR 設為初始值 | 由 `Unit` 建立時自己設定（類別附註） | RPG 直接改別人的屬性 |
| R5 | 封裝：剛好的查詢 | 一拳攻擊要讀目標的 hp、state 卻沒有查詢；回合與選目標要依順位取得軍隊裡活著的角色，軍隊卻沒有這個查詢；詛咒由施咒者直接「建立詛咒關係」；`isDead()` 與 `isAlive()` 重複；`unitCount()` 沒人呼叫 | 新增 `getHp()`、`getState()`、`Troop.aliveUnits()`、`cursedBy(caster)`；刪除 `isDead()`、`unitCount()` | 缺少需要的查詢、施咒者改別人的資料、有沒人呼叫的查詢 |
| R6 | 區分主動和被動物件 | `Unit.takeTurn()` 跑 (P)(E)(S1)(S2)(S3)，並回頭呼叫 `RPG.hasEnoughMp()`、`RPG.decideTargets()`；`Troop.battle()`、`Troop ..> Troop : 對戰 [S1-L2]` | `RPG.takeTurn(unit)` 跑流程；`settleStateEffect()` 回報本回合能否行動；刪除 `Troop.battle()` 與對戰依賴 | 原文 S22–S24 主詞是 RPG；被動物件回呼主動物件 |
| R7 | 去除雙向關聯 | `Troop "1" -- "1..*" Unit [S1-L1、S5-L1、S38-L3]` | `Troop "1" --> "1..*" Unit`；`Unit ..> Troop`（`perform` 的 `ownTroop` 參數）；新增 `RPG.troopOf(unit)`、`Troop.contains(unit)` | 角色知道軍隊的唯一理由是召喚 |
| R8 | 不和朋友的朋友說話 | `RPG "1" --> "*" Unit [S4-L1]` | `RPG "0..1" --> "1" Unit : hero` | 判斷勝負要經過軍隊找第一位角色；全部角色可由軍隊推得 |
| R9 | 組合取代繼承＋依賴反轉三步驟 | `Unit <\|-- Hero [S6-L1]`、`Unit <\|-- AI [S16-L1]`、`AI <\|-- Slime [S38-L1]`；`Unit` 是抽象類別 | 新增抽象類別 `DecisionMaker`（`chooseAction`、`chooseTargets`）與子類別 `Player`、`AI`（seed）；`Unit "1" *--> "1" DecisionMaker`；`Unit <\|-- Slime`；`DecisionMaker ..> Unit`；刪除 `Hero`；`Unit` 改為一般類別 | Hero 與 AI 只差在怎麼選；Slime 繼承 AI 只為重用 |
| R10 | 萃取 | 列舉 `Skill`；`Unit.attack(target)`、`Unit.useSkill(skill)`；`Unit ..> Unit : 攻擊` | 列舉 `Action`（多 `BASIC_ATTACK`）；`Unit.perform(action, targets, ownTroop)`；`Unit ..> Unit : 行動目標` | 普通攻擊與技能在 S1–S3 走同一條流程，RPG 卻要面對兩種概念 |

### 留給 Ⓒ 的清單

| 變化 | 出處 | 目前在模型中的位置 |
|---|---|---|
| 技能的效果差異、增刪技能 | S32–S42、設計需求 S48 | `Unit.perform` 依 action 分支（行動表） |
| 狀態的效果差異、新增狀態 | S21、S28–S30、S43、設計需求 S49 | `Unit.settleStateEffect`、`Unit.perform`（受到鼓舞的加成） |
| 一拳攻擊的條件比對 | S42、設計需求 S49、S50 | `Unit.perform` 依 `getHp()`、`getState()` 比對 |
| 死亡時回補施咒者與召喚者 | S38、S41 | `Unit.die`、`Slime.die` |
| AI 擴充 | 設計需求 S47 | R9 已抽出 `DecisionMaker`，Ⓒ 再確認 Force |

### 仍存在的耦合

| 耦合 | 為什麼還在 |
|---|---|
| `Troop --> Unit` 與 `Unit ..> Troop` | 召喚要把史萊姆加入自己的軍隊；已從關聯降為參數依賴 |
| `Unit *--> DecisionMaker` 與 `DecisionMaker ..> Unit` | 決策者要從候選角色中選目標 |

### 待確認問題

| # | 狀態 | 說明 |
|---|---|---|
| Q3 | 未解決 | HP、MP、STR 初始值從哪裡來 |
| Q4 | 未解決 | 狀態列的輸出格式 |
| Q5 | 未解決 | 狀態倒數在一回合中的哪個時間點扣 |
| Q6 | 未解決 | 軍隊二最後一位召喚的史萊姆本回合是否還能行動 |
| Q7 | 已關閉（R3） | MP 檢查掛在擁有 MP 的 `Unit` |

### 本步的發現

| 發現 | 發現類型 |
|---|---|
| 檢查通過 | Ⓑ-1 |
| Q3–Q6 沒有原則能回答 | Ⓑ-4 |

## 第 2 輪

- 看的是：總版本 v3 `ood-rpg-v3.puml`
- 送回的原因：OOA 補了 S43-P4「改變角色三回合內的狀態」，行動表新增「給予的狀態」欄：石化 → 石化，下毒 → 中毒，鼓舞 → 受到鼓舞，其他行動 → 無
- 範圍：出處含 S36、S37、S40、S43 的元素，扣掉照 Form 畫的元素（C1、C7、C9），另列 OOA 新元素
- 產生：沒有新的 R#，v3 不變，不另存新版

### 比對表

| 元素（出處） | 比對 | 結果 |
|---|---|---|
| `Petrochemical`、`Poison`、`Cheerup` 與它們的 `applyToCaster`、`applyToTarget`（S36、S37、S40、C1、C7） | 照 Form（C1、C7），不比對 | 不比對 |
| `Unit.countDownState`、`State.countDown`、`NormalState.countDown`（S43、C9） | 照 Form（C9），不比對 | 不比對 |
| `Petrochemical`、`Poison`、`Cheerup` 的類別附註：`applyToTarget：target.gainState(建立 …)`（S36、S37、S40） | 呼叫目標自己的操作，沒有直接改目標的屬性。三個技能在流程中都經由 `Action` 走同一條路，沒有被分成不同的處理，不符合萃取的症狀；三則附註只差給予的狀態，是同層具體類別同一個操作的重複，屬於 Ⓒ | 不改，列進留給 Ⓒ |
| `State.countDown` 的附註：`roundsLeft − 1；扣到 0 → 本角色.gainState(建立 NormalState)`（S43、Q5、C9） | 只讀自己的 `roundsLeft`，再呼叫角色自己的操作 | 不改 |
| `State.roundsLeft: int = 3`（S43、C9：卡上沒有、為了需求保留的） | 已私有，只有 `State.countDown` 使用，沒有別的類別讀它 | 不改 |
| `Unit.gainState` 的附註：`覆寫舊 state（新狀態屬於本角色，從 3 回合重新倒數）`（S36、S43、C2、C9） | 只改自己的 `state`；倒數由新狀態自己的 `roundsLeft` 開始，`Unit` 不讀也不設定狀態的時效 | 不改 |
| `RPG.playRound` 的附註：`整回合結束：每位活著的角色 countDownState()`（S43、Q5、C9：卡上沒有、為了需求保留的） | 主流程掛在主動物件 `RPG` 上，只呼叫角色的操作，沒有讀狀態再替角色判斷 | 不改 |
| `Unit.state`、`Unit.stateRoundsLeft`（OOA，S36、S43） | 已由 C2 的 `Unit "1" -- "- state\n1" State`（端名 `state`）與 C9 的 `State.roundsLeft` 承接 | 不帶進新版 |

### 改動表

| R# | 原則 | 改動前 | 改動後 | 理由（症狀） |
|---|---|---|---|---|

### 留給 Ⓒ 的清單

| 變化 | 出處 | 目前在模型中的位置 |
|---|---|---|
| 改變角色三回合內的狀態的技能，只差給予的狀態 | S36、S37、S40、S43-P4 | `Petrochemical`、`Poison`、`Cheerup` 的 `applyToTarget`（C7 的具體類別） |

### 仍存在的耦合

| 耦合 | 為什麼還在 |
|---|---|
| `Unit "1" -- "- state\n1" State`，`State.countDown` 呼叫 `本角色.gainState` | 照 C2、C9 的 Form：狀態要在倒數完時換回正常狀態 |

### 待確認問題

| # | 狀態 | 說明 |
|---|---|---|
| Q3 | 未解決 | HP、MP、STR 初始值從哪裡來 |
| Q4 | 未解決 | 狀態列的輸出格式 |
| Q5 | 已關閉（使用者回答） | 狀態倒數在整回合結束時扣 |
| Q6 | 未解決 | 軍隊二最後一位召喚的史萊姆本回合是否還能行動 |

### 本步的發現

| 發現 | 發現類型 |
|---|---|
| 檢查通過（沒有新的 R#） | Ⓑ-1 |
| Q3、Q4、Q6 沒有原則能回答 | Ⓑ-4 |
