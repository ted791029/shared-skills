# RPG 的 Ⓒ 後半對照表

## 第 1 輪

- 看的是：v2
- 衝突表：`ood-rpg-forces.md` 第 1 輪（衝突 1）
- 產生：存成 v3

### 本輪改了什麼

- C1 Strategy：行動的效果 → 列舉 Action 改為 interface Action，新增 BasicAttack、Waterball；Unit.perform 改為委派給 action
- 兩張卡疊在同一點：無
- 照 Form 而和上一版不同：Ⓑ 的 Unit.perform 依 action 分支，照卡改成委派給 Action.perform
- 卡上沒有、為了需求保留的：Unit <.. Action（行動要知道行動角色與目標，S24）
- 卡上有但沒用到的：無
- 和 OOA 的關係：BasicAttack、Waterball 取自行動表的「普通攻擊」「水球」兩列（S22）

**C1 Strategy：行動的效果**（Form：`strategy.puml`；衝突 1）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `Unit` | — | — |
| `Context.操作` | `Unit.perform` | — | — |
| `Context --> Strategy` | `Unit "*" --> "1..*" Action` | — | 多重性與端名 `actions` 沿用 Ⓑ（S2-P4） |
| `Strategy` | `Action` | 列舉 `Action` 改為 interface | — |
| `Strategy.strategyInterface` | `Action.perform` | — | — |
| `ConcreteStrategy` | `BasicAttack`、`Waterball` | — | 類別附註第一行是行動表的耗魔、候選、人數 |
| `ConcreteStrategy.strategyInterface` | `BasicAttack.perform`、`Waterball.perform` | — | — |
| `Strategy <\|.. ConcreteStrategy` | `Action <\|.. BasicAttack`、`Action <\|.. Waterball` | — | — |
| — | `Unit <.. Action` | — | 行動要知道行動角色與目標（S24） |

### 設計決定

| 要決定的事 | 原文 | 決定與理由 | 另一種做法會改什麼 | 回到哪一步 |
|---|---|---|---|---|

### 推論前提

| 前提 | 用在哪裡 |
|---|---|

### 本步的發現

| 發現 | 發現類型 |
|---|---|
| 圖改完（C1，存成 v3） | Ⓒ後-1 |

## 第 2 輪

- 看的是：v3
- 衝突表：`ood-rpg-forces.md` 第 2 輪（衝突 2）
- 產生：存成 v4

### 本輪改了什麼

- C2 State：角色的狀態 → 列舉 State 改為抽象類別，新增 NormalState、PetrochemicalState；Unit 的結算與造成傷害改為委派給 state
- 兩張卡疊在同一點：C1、C2 的 Context 都是 Unit 自己的操作，兩張卡要求的類別種類相同，由 Unit 兼任
- 照 Form 而和上一版不同：Ⓑ 的 Unit "*" --> "1" State : state 照卡改成沒有方向的 1 對 1 線
- 卡上沒有、為了需求保留的：Unit <.. State（dealDamage 要對目標造成傷害，S30）
- 卡上有但沒用到的：無
- 和 OOA 的關係：NormalState、PetrochemicalState 取自狀態表的「正常」「石化」兩列（S28）

**C2 State：角色的狀態**（Form：`state.puml`；衝突 2）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `Unit` | 兼任理由：C1、C2 的衝突點都是 `Unit` 自己的操作，每張卡各自建立抽象角色，`Unit` 只依賴各自的抽象 | — |
| `Context.操作1`、`Context.操作2` | `Unit.settleStateEffect`、`Unit.dealDamage` | — | — |
| `Context "1" -- "- state\n1" 狀態` | `Unit "1" -- "- state\n1" State` | Ⓑ 的 `Unit "*" --> "1" State : state` 照卡改成沒有方向的 1 對 1 線 | — |
| `狀態` | `State` | 列舉 `State` 改為抽象類別 | — |
| `狀態.操作1` | `State.settleStateEffect` | — | — |
| `狀態.操作2` | `State.dealDamage` | — | — |
| `具體狀態` | `NormalState`、`PetrochemicalState` | — | — |
| `具體狀態.操作1` | `PetrochemicalState.settleStateEffect` | 正常狀態用預設行為，不覆寫，見設計決定 | — |
| `具體狀態.操作2` | `NormalState.dealDamage`、`PetrochemicalState.dealDamage` | 石化不改變造成的傷害，照正常狀態寫（S28 只寫本回合無法行動） | — |
| `狀態 <\|-- 具體狀態` | `State <\|-- NormalState`、`State <\|-- PetrochemicalState` | — | — |
| — | `Unit <.. State` | — | 造成傷害要對目標扣血（S30） |

### 設計決定

| 要決定的事 | 原文 | 決定與理由 | 另一種做法會改什麼 | 回到哪一步 |
|---|---|---|---|---|
| `NormalState` 要不要覆寫 `settleStateEffect` | S28 狀態表「正常」一列 | 不覆寫，用 `State.settleStateEffect` 的預設行為：卡上的 Form 與判準都沒說沒有效果的具體狀態要不要覆寫，採不多加成員的做法 | `NormalState` 多一個空的 `settleStateEffect`；C2 的 `具體狀態.操作1` 多對到 `NormalState.settleStateEffect` | Ⓒ 後半 |

### 推論前提

| 前提 | 用在哪裡 |
|---|---|
| 角色同一時間只處於一種狀態 | C2 的 `Unit "1" -- "- state\n1" State` 照卡是 1 對 1 |

### 本步的發現

| 發現 | 發現類型 |
|---|---|
| 圖改完（C2，存成 v4） | Ⓒ後-1 |
