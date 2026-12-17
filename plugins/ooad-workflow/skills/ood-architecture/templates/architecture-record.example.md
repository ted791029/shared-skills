# RPG 的 Ⓓ 架構紀錄

## 第 1 輪

- 看的是：v3 `ood-rpg-history/主圖/v3-C後-第1輪.puml`
- 產生：`ood-rpg-history/局部圖/v3-D-第1輪/`（設定檔 `architecture.json`、模組總覽 `模組/總覽.mmd` 與 4 張模組圖）

### 變因表

| 類別 | 因什麼而變（出處） | ① 設計需求哪一項會增刪它或它的同類 | ② 核心裡誰認得它 | 變化方式 | 模組 |
|---|---|---|---|---|---|
| `RPG`、`Troop`、`Unit`、`DecisionMaker`、`Player` | 戰鬥、軍隊、角色與英雄的決策（S1、S6、S15、S17–S26、C5） | 無。S47–S49 增刪的是 AI、技能與狀態 | 核心本身 | 不變 | Level 0 核心概念模組：RPG 模組 |
| `Action`、`BasicAttack`、`StateChangingSkill`、`DeathResponse` | 行動、死亡響應的抽象與普通攻擊（S2-P4、S22、S32、C1、C4、C7、C10） | 無。S48 增刪技能時要維持不變；普通攻擊不是技能 | `Unit` 認得 `Action`、`DeathResponse` | 不變 | Level 0 核心概念模組：RPG 模組 |
| `State`、`NormalState` | 狀態的抽象與正常狀態（S4-P3、S17、S43、C2、C9） | 無。正常狀態不是技能給予的 | `Unit` 認得 `State`；`State.countDown` 要建立 `NormalState` | 不變 | Level 0 核心概念模組：RPG 模組 |
| `Waterball`、`Petrochemical`、`Poison`、`Summon`、`Curse`、`CurseResponse`、`SummonResponse` | 各技能的效果與詛咒、召喚的死亡響應（S33–S41） | S48：擴充新技能；刪除該技能的類別檔案 | 無（`Unit` 只認得 `Action`、`DeathResponse`） | 可增可刪 | Level 1 技能插件 |
| `PetrochemicalState`、`PoisonedState` | 狀態表的各個狀態（S21、S28、S29） | S49：新技能可能帶來新狀態，只新增 | 無（`Unit` 只認得 `State`） | 只增 | Level 1 狀態插件 |
| `AI` | 依 seed 的決策（S16、C5） | S47：擴充新的 AI，只新增 | 無（`Unit` 只認得 `DecisionMaker`） | 只增 | Level 1 決策插件 |

### 移除判斷點

| 刪除（需求會刪的類別） | 其他要改的程式碼 | 結果 |
|---|---|---|
| `Waterball` | 沒有。`Unit` 只認得 `Action` | 通過 |
| `Petrochemical`、`Poison` | 沒有。`StateChangingSkill` 不認得子類別 | 通過 |
| `Curse`、`CurseResponse`、`Summon`、`SummonResponse` | 沒有。`Unit` 只認得 `DeathResponse` | 通過 |

### 插件之間的依賴

| 插件之間的依賴 | 被依賴的類別穩定嗎？ | 方向 | 結果 |
|---|---|---|---|
| `Petrochemical`、`Poison` → `PetrochemicalState`、`PoisonedState`（`createState` 建立） | 穩定：S49 只新增狀態 | 可增可刪（S48）→ 只增 | 通過 |
| `Summon` → `AI`（史萊姆的決策者） | 穩定：S47 只新增 AI | 可增可刪（S48）→ 只增 | 通過 |

### 單向依賴

- Level 0 沒有依賴任何插件：`State.countDown` 建立的 `NormalState` 在 Level 0；`StateChangingSkill` 只認得 `State`。
- 插件之間：技能 → 狀態、技能 → 決策，都朝穩定的一方，沒有循環。

### 方針模擬

| 設計需求 | 主體 | 模組 | 新增或刪除的類別 | 要改的既有類別 |
|---|---|---|---|---|
| S47 擴充新的 AI | RPG 模組 | Level 0 核心概念模組：RPG 模組 | 在模組外部新增 `DecisionMaker` 的實作 | 沒有。Client 決定哪些角色用新 AI |
| S48 新增或刪除技能 | RPG 模組 | Level 0 核心概念模組：RPG 模組 | 新增 `Action` 的子類別；刪除該技能的類別檔案 | 沒有（刪除見移除判斷點） |
| S49 新技能帶來新狀態 | RPG 模組 | Level 0 核心概念模組：RPG 模組 | 新增 `State` 與 `StateChangingSkill` 的子類別 | 沒有 |

### 仍存在的耦合

| 耦合 | 為什麼還在 |
|---|---|
| 插件之間依賴穩定的具體類別：技能 → 狀態、`Summon` → `AI` | 移除判斷點允許依賴穩定的具體類別；前提是需求不修改、不刪除既有的狀態和 seed AI |
| 狀態插件、決策插件穩定但具體 | 照 SAP，穩定的模組應該抽象；只要需求不修改既有的狀態和 AI，這不會造成要改的成本。這是依原則的推論，不是查到的原文 |

### 直接修

| R# | 問題 | 怎麼修 | 依據 |
|---|---|---|---|
| R12 | Level 0 的 `State` 要建立狀態插件的 `PetrochemicalState`（`State.countDown`），新增狀態時核心要改 | `countDown` 倒數完一律換成 Level 0 的 `NormalState` | S43、S49 |

### 設計決定

| 要決定的事 | 原文 | 決定與理由 | 另一種做法會改什麼 | 回到哪一步 |
|---|---|---|---|---|
| 把 Client 的組裝抽成 Level 2 門面模組 `Battle` | S15「一場戰鬥由兩支軍隊組成」；沒有要求簡化使用方式的句子 | 不分出：Level 2 要有一句直接要求簡化使用方式，找不到；組裝由 Client 做，理由也寫在總覽 Client 的附註 | 新增 Level 2 門面模組 `Battle`，Client 只呼叫 `Battle.start()`；設定檔、變因表、模組的結果多一列，總覽多兩條依賴線 | Ⓓ |

### 模組的結果

| 模組 | 類別 |
|---|---|
| Level 0 核心概念模組：RPG 模組 | `RPG`、`Troop`、`Unit`、`DecisionMaker`、`Player`、`Action`、`BasicAttack`、`StateChangingSkill`、`State`、`NormalState`、`DeathResponse` |
| Level 1 技能插件 | `Waterball`、`Petrochemical`、`Poison`、`Summon`、`Curse`、`CurseResponse`、`SummonResponse` |
| Level 1 狀態插件 | `PetrochemicalState`、`PoisonedState` |
| Level 1 決策插件 | `AI` |
| Client（模組外，相當於 Main） | 組裝：建立角色和 actions、初始狀態、決策者 |
