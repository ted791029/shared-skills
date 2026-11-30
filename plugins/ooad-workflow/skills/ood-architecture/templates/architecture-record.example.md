# RPG 的 Ⓓ 架構紀錄

## 第 1 輪

- 看的是：總版本 v4 `ood-rpg-v4.puml`（Ⓒ 前半第 4 輪的候選全部沒有衝突）
- 產生：設定檔 `ood-rpg-v4-architecture.json`、模型檔 `ood-rpg-v4-architecture-model.iuml`、檢視檔 `ood-rpg-v4-architecture.puml`（總覽與 5 個模組，共 6 張）

### 變因表

| 類別 | 因什麼而變（出處） | ① 設計需求哪一項會增刪它或它的同類 | ② 核心裡誰認得它 | 變化方式 | 模組 |
|---|---|---|---|---|---|
| `RPG`、`Troop`、`Unit` | 戰鬥、軍隊與角色的基本規則（S1、S5、S15、S17–S26） | 無。S47–S50 增刪的是 AI、技能、狀態與一拳規則 | 核心本身 | 不變 | Level 0 核心概念模組：RPG 模組 |
| `DecisionMaker`、`Player` | 決策方式的抽象與英雄的決策（S6、R9、C5） | 無。S47 擴充新的 AI 時，`DecisionMaker` 要維持不變；設計需求沒有擴充英雄的決策 | `Unit` 認得 `DecisionMaker` | 不變 | Level 0 核心概念模組：RPG 模組 |
| `Action`、`AbstractAction`、`BasicAttack` | 行動的抽象與普通攻擊（S2-P4、S22、S32、C1、C7） | 無。S48 增刪技能時，行動的抽象要維持不變；普通攻擊不是技能，S48 不會刪它 | `Unit` 認得 `Action`；actions 第 0 項是 `BasicAttack` | 不變 | Level 0 核心概念模組：RPG 模組 |
| `StateChangingSkill` | 「改變角色三回合內的狀態」的技能（S43-P4、C10） | 無。新增給予新狀態的技能時要維持不變（設計需求 S49）；S48 刪除技能時，刪的是該技能自己的類別檔案 | 無（三個技能繼承它） | 不變 | Level 0 核心概念模組：RPG 模組 |
| `OnePunchEffect` | 一拳攻擊規則的抽象（S42、C3、C8） | 無。增加規則時要維持不變（S49、S50）；S48 刪除一拳攻擊時，刪的是 `OnePunch` 的類別檔案 | 無（`OnePunch` 和四條規則認得它） | 不變 | Level 0 核心概念模組：RPG 模組 |
| `State`、`NormalState` | 狀態的抽象與正常狀態（S4-P3、S17、S43、C2、C9） | 無。S49 新增狀態時，狀態的抽象要維持不變；正常狀態不是技能給予的 | `Unit` 認得 `State`；`State.countDown` 要建立 `NormalState` | 不變 | Level 0 核心概念模組：RPG 模組 |
| `DeathResponse` | 死亡時響應的抽象（S38、S41、C4） | 無。新增會在死亡時響應的技能時要維持不變 | `Unit` 認得它 | 不變 | Level 0 核心概念模組：RPG 模組 |
| `Waterball`、`Fireball`、`SelfHealing`、`Petrochemical`、`Poison`、`Cheerup`、`Summon`、`SelfExplosion`、`Curse`、`OnePunch` | 各技能的效果（S33–S42、行動表） | S48：擴充新技能；刪除該技能的類別檔案 | 無（`Unit` 只認得 `Action`） | 可增可刪 | Level 1 技能插件 |
| `CurseResponse`、`SummonResponse` | 詛咒、召喚帶來的死亡響應（S38、S41、C4） | S48：只為詛咒、召喚存在，是該技能的類別檔案 | 無（`Unit` 只認得 `DeathResponse`） | 可增可刪 | Level 1 技能插件 |
| `PetrochemicalState`、`PoisonedState`、`CheerupState` | 狀態表的各個狀態（S21、S28–S30、S36、S37、S40） | S49：新技能可能帶來新狀態，只新增；沒有修改或刪除既有狀態的需求 | 無（`Unit` 只認得 `State`） | 只增 | Level 1 狀態插件 |
| `HighHpEffect`、`PoisonedOrPetrochemicalEffect`、`CheerupEffect`、`NormalEffect` | 一拳攻擊依目標的條件（S42） | S49、S50：新狀態或其他屬性帶來新規則，只新增 | 無（`OnePunch` 只認得 `OnePunchEffect`，鏈由 Client 串） | 只增 | Level 1 一拳規則插件 |
| `AI` | 依 seed 的決策（S16、C5） | S47：擴充新的 AI，只新增；Q12 已回答：史萊姆永遠用 seed AI | 無（`Unit` 只認得 `DecisionMaker`） | 只增 | Level 1 決策插件 |

### 移除判斷點

| 刪除（需求會刪的類別） | 其他要改的程式碼 | 結果 |
|---|---|---|
| `Petrochemical`、`Poison`、`Cheerup` | 沒有。`StateChangingSkill` 不認得子類別 | 通過 |
| `Curse`、`CurseResponse`、`Summon`、`SummonResponse` | 沒有。`Unit` 只認得 `DeathResponse`；死亡響應不認得技能，只是不再被登記 | 通過 |
| `OnePunch` | 沒有。`OnePunchEffect` 和四條規則不認得 `OnePunch`，只是不再被使用 | 通過 |
| `Waterball`、`Fireball`、`SelfHealing`、`SelfExplosion` | 沒有。`Unit` 只認得 `Action` | 通過 |

### 插件之間的依賴

| 插件之間的依賴 | 被依賴的類別穩定嗎？ | 方向 | 結果 |
|---|---|---|---|
| `Petrochemical`、`Poison`、`Cheerup` → `PetrochemicalState`、`PoisonedState`、`CheerupState`（`createState` 建立） | 穩定：S49 只新增狀態，沒有修改或刪除既有狀態的需求 | 可增可刪（S48）→ 只增 | 通過 |
| `PoisonedOrPetrochemicalEffect`、`CheerupEffect` → `PetrochemicalState`、`PoisonedState`、`CheerupState`（`isMatched` 比對狀態） | 穩定：同上 | 只增（S49、S50）→ 只增 | 通過 |
| `Summon` → `AI`（史萊姆的決策者） | 穩定：S47 只新增 AI；Q12 已回答：史萊姆永遠用 seed AI | 可增可刪（S48）→ 只增 | 通過 |

### 單向依賴

- Level 0 沒有依賴任何插件：`State.countDown` 建立的 `NormalState` 在 Level 0；`StateChangingSkill` 只認得 `State`；`OnePunchEffect` 只認得 `Unit`；三處「由外部給定」都由 Client 組裝。
- 插件之間：技能 → 狀態、一拳規則 → 狀態、技能 → 決策，都朝穩定的一方，沒有循環。

### 方針模擬

| 設計需求 | 主體 | 模組 | 新增或刪除的類別 | 要改的既有類別 |
|---|---|---|---|---|
| S47 擴充新的 AI | RPG 模組 | Level 0 核心概念模組：RPG 模組 | 在模組外部新增 `DecisionMaker` 的實作 | 沒有。Client 決定哪些角色用新 AI；史萊姆仍用 seed AI（Q12） |
| S48 新增或刪除技能 | RPG 模組 | Level 0 核心概念模組：RPG 模組 | 新增：在模組外部新增 `AbstractAction` 的子類別，給予狀態的技能改繼承 `StateChangingSkill`；刪除：該技能的類別檔案（詛咒、召喚連同它的死亡響應） | 沒有（刪除見移除判斷點）。Client 把技能給角色，或拿掉對它的引用 |
| S49 新技能帶來新狀態 | RPG 模組 | Level 0 核心概念模組：RPG 模組 | 新增 `State` 的子類別、`StateChangingSkill` 的子類別、`OnePunchEffect` 的子類別 | 沒有。Client 把新規則依順序串進鏈 |
| S50 依其他屬性的一拳規則 | RPG 模組 | Level 0 核心概念模組：RPG 模組 | 新增 `OnePunchEffect` 的子類別 | 沒有。Client 把它串進鏈 |

### 仍存在的耦合

| 耦合 | 為什麼還在 |
|---|---|
| 插件之間依賴穩定的具體類別：技能 → 狀態、一拳規則 → 狀態、`Summon` → `AI` | 移除判斷點允許依賴穩定的具體類別；前提是需求不修改、不刪除既有的狀態和 seed AI |
| 狀態插件、決策插件穩定但具體 | 照 SAP，穩定的模組應該抽象。只要需求不修改既有的狀態和 AI，這不會造成要改的成本。這是依原則的推論，不是查到的原文 |
| 刪掉 `OnePunch` 後，四條規則和 `OnePunchEffect` 沒有人用 | 規則只增不刪，不跟著技能刪；都能編譯，Client 不再組裝它們就好 |
| 輸出格式在核心：`Unit.printStatus` | OOA 的 Q4（輸出格式）沒有答案；沒有句子說輸出格式會變，所以不分出 Level 3 應用模組 |

### 模組的結果

| 模組 | 類別 |
|---|---|
| Level 0 核心概念模組：RPG 模組 | `RPG`、`Troop`、`Unit`、`DecisionMaker`、`Player`、`Action`、`AbstractAction`、`BasicAttack`、`StateChangingSkill`、`OnePunchEffect`、`State`、`NormalState`、`DeathResponse` |
| Level 1 技能插件 | `Waterball`、`Fireball`、`SelfHealing`、`Petrochemical`、`Poison`、`Cheerup`、`Summon`、`SelfExplosion`、`Curse`、`OnePunch`、`CurseResponse`、`SummonResponse` |
| Level 1 狀態插件 | `PetrochemicalState`、`PoisonedState`、`CheerupState` |
| Level 1 一拳規則插件 | `HighHpEffect`、`PoisonedOrPetrochemicalEffect`、`CheerupEffect`、`NormalEffect` |
| Level 1 決策插件 | `AI` |
| Client（模組外，相當於 Main） | 組裝：建立角色和 actions、初始狀態、一拳規則鏈、決策者 |

### 本步的發現

| 發現 | 發現類型 |
|---|---|
| 移除判斷點、插件之間的依賴、單向依賴都通過；方針模擬沒有要改的既有類別 | Ⓓ-1 |
