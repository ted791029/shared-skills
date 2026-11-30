# RPG 的 Ⓒ 後半對照表

## 第 1 輪

- 看的是：總版本 v1 `ood-rpg-v1.puml`
- 衝突表：`ood-rpg-forces.md` 第 1 輪（衝突 1–5）
- 產生：總版本 v2 `ood-rpg-v2.puml`

**C1 Strategy：行動的效果**（Form：`strategy.puml`；衝突 1）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `Unit` | 兼任理由：C1、C2、C4、C5 的衝突點都是 `Unit` 自己的操作，每張卡各自建立抽象角色，`Unit` 只依賴各自的抽象 | — |
| `Context.操作` | `Unit.perform` | 委派前多了扣 MP：`consumeMp(action.getMpCost())`（S24） | — |
| `Context --> Strategy` | `Unit "*" --> "1..*" Action` | — | 多重性與端名 `actions` 沿用 Ⓑ（S2-P4、R10）；第 0 項是普通攻擊，建立角色時給定（S22、S45） |
| `Strategy` | `Action` | 列舉 `Action` 改為 interface | — |
| `Strategy.strategyInterface` | `Action.perform` | — | — |
| `ConcreteStrategy` | `BasicAttack`、`Waterball`、`Fireball`、`SelfHealing`、`Petrochemical`、`Poison`、`Summon`、`SelfExplosion`、`Cheerup`、`Curse`、`OnePunch` | 參數寫成 `(…)`，行為寫成類別附註 | 類別附註第一行是行動表的耗魔、候選、人數 |
| `ConcreteStrategy.strategyInterface` | `BasicAttack.perform`、`Waterball.perform`、`Fireball.perform`、`SelfHealing.perform`、`Petrochemical.perform`、`Poison.perform`、`Summon.perform`、`SelfExplosion.perform`、`Cheerup.perform`、`Curse.perform`、`OnePunch.perform` | — | — |
| `Strategy <\|.. ConcreteStrategy` | `Action <\|.. BasicAttack`、`Action <\|.. Waterball`、`Action <\|.. Fireball`、`Action <\|.. SelfHealing`、`Action <\|.. Petrochemical`、`Action <\|.. Poison`、`Action <\|.. Summon`、`Action <\|.. SelfExplosion`、`Action <\|.. Cheerup`、`Action <\|.. Curse`、`Action <\|.. OnePunch` | — | — |
| — | `Action.getMpCost`、`Action.getCandidates`、`Action.getTargetCount`、`BasicAttack.getMpCost`、`BasicAttack.getCandidates`、`BasicAttack.getTargetCount`、`Waterball.getMpCost`、`Waterball.getCandidates`、`Waterball.getTargetCount`、`Fireball.getMpCost`、`Fireball.getCandidates`、`Fireball.getTargetCount`、`SelfHealing.getMpCost`、`SelfHealing.getCandidates`、`SelfHealing.getTargetCount`、`Petrochemical.getMpCost`、`Petrochemical.getCandidates`、`Petrochemical.getTargetCount`、`Poison.getMpCost`、`Poison.getCandidates`、`Poison.getTargetCount`、`Summon.getMpCost`、`Summon.getCandidates`、`Summon.getTargetCount`、`SelfExplosion.getMpCost`、`SelfExplosion.getCandidates`、`SelfExplosion.getTargetCount`、`Cheerup.getMpCost`、`Cheerup.getCandidates`、`Cheerup.getTargetCount`、`Curse.getMpCost`、`Curse.getCandidates`、`Curse.getTargetCount`、`OnePunch.getMpCost`、`OnePunch.getCandidates`、`OnePunch.getTargetCount` | — | 行動表的耗魔、候選、人數由每個行動回答（S22、S23） |
| — | `Unit.actions`、`Unit.hasEnoughMp`、`Unit.getStr`、`RPG.decideTargets`、`Unit <.. Action`、`Troop <.. Action`、`Unit ..> Troop` | — | `hasEnoughMp`、`decideTargets` 改問行動的耗魔、候選與人數；`getStr` 讓普通攻擊讀 STR（S32）；行動要知道行動角色、目標與己方軍隊（S24、S38） |

**C2 State：角色的狀態**（Form：`state.puml`；衝突 2）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `Unit` | — | — |
| `Context.操作1`、`Context.操作2` | `Unit.settleStateEffect`、`Unit.dealDamage` | — | `Unit.dealDamage` 實現 OOA S30 P1 的侷限（受到鼓舞時每位被傷害者 +50） |
| `Context "1" -- "- state\n1" 狀態` | `Unit "1" -- "- state\n1" State` | Ⓑ 的 `Unit "*" --> "1" State : state` 與屬性 `state` 照卡改成沒有方向的 1 對 1 線 | — |
| `狀態` | `State` | 列舉 `State` 改為抽象類別 | — |
| `狀態.操作1` | `State.settleStateEffect` | — | — |
| `狀態.操作2` | `State.dealDamage` | — | — |
| `具體狀態` | `NormalState`、`PetrochemicalState`、`PoisonedState`、`CheerupState` | — | — |
| `具體狀態.操作1` | `PetrochemicalState.settleStateEffect`、`PoisonedState.settleStateEffect` | 正常、受到鼓舞用預設行為，不覆寫 | — |
| `具體狀態.操作2` | `NormalState.dealDamage`、`PetrochemicalState.dealDamage`、`PoisonedState.dealDamage`、`CheerupState.dealDamage` | — | — |
| `狀態 <\|-- 具體狀態` | `State <\|-- NormalState`、`State <\|-- PetrochemicalState`、`State <\|-- PoisonedState`、`State <\|-- CheerupState` | — | — |
| — | `Unit.gainState`、`Unit.stateRoundsLeft`、`Unit.normalState` | — | 時效（S36、S43）不在衝突 2 的衝突點，照底圖留在 `Unit`；倒數完要換回的正常狀態和初始狀態一樣，在建立角色時由外部給定（S17、S43），`Unit` 只認得 `State` |

**C3 Chain of Responsibility：一拳攻擊**（Form：`chain-of-responsibility.puml`；衝突 3）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `OnePunch` | 塗綠：同時是 C1 的具體角色；兼任理由：C3 的衝突點是一拳攻擊自己的效果，就在 C1 的這個具體行動裡 | — |
| `Context.操作` | `OnePunch.perform` | — | — |
| `Context --> "1" Handler` | `OnePunch --> "1" OnePunchEffect` | 附註裡叫它 `effect`，線上照卡沒有端名 | — |
| `Handler` | `OnePunchEffect` | — | — |
| `Handler.handle` | `OnePunchEffect.handle` | — | — |
| `Handler -[#blue]-> "- next\n0..1" Handler` | `OnePunchEffect -[#blue]-> "- next\n0..1" OnePunchEffect` | — | — |
| `ConcreteHandler` | `HighHpEffect`、`PoisonedOrPetrochemicalEffect`、`CheerupEffect`、`NormalEffect` | — | 鏈的順序依 S42，由外部串好，建立一拳攻擊時給定 |
| `ConcreteHandler.handle` | `HighHpEffect.handle`、`PoisonedOrPetrochemicalEffect.handle`、`CheerupEffect.handle`、`NormalEffect.handle` | — | — |
| `Handler <\|-- ConcreteHandler` | `OnePunchEffect <\|-- HighHpEffect`、`OnePunchEffect <\|-- PoisonedOrPetrochemicalEffect`、`OnePunchEffect <\|-- CheerupEffect`、`OnePunchEffect <\|-- NormalEffect` | — | — |
| — | `Unit <.. OnePunchEffect` | — | 規則要讀目標的 hp、狀態並造成傷害（S42） |

**C4 Observer：死亡時的響應**（Form：`observer.puml`；衝突 4）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `Unit` | — | — |
| `Context.做某件事` | `Unit.takeDamage` | 拿掉 `Unit.die`、`Unit.cursedBy` 與 `Slime`：死亡時的響應改由觀察者負責 | — |
| `Context.register`、`Context.unregister` | `Unit.register`、`Unit.unregister` | `unregister` 沒有需求句會呼叫，照卡保留 | `register` 不重複加入（S41：同一位施咒者的詛咒不疊加） |
| `Context --> "0..*" 觀察者` | `Unit --> "0..*" DeathResponse` | — | — |
| `觀察者` | `DeathResponse` | 事件照卡不畫成類別，只出現在參數型別 `DeathEvent` | — |
| `觀察者.響應` | `DeathResponse.respond` | — | — |
| `具體觀察者` | `CurseResponse`、`SummonResponse` | 只有兩個 | — |
| `具體觀察者.響應` | `CurseResponse.respond`、`SummonResponse.respond` | — | — |
| `觀察者 <\|.. 具體觀察者` | `DeathResponse <\|.. CurseResponse`、`DeathResponse <\|.. SummonResponse` | — | — |
| — | `Unit "1" <-- "0..*" CurseResponse`、`Unit "1" <-- "0..*" SummonResponse` | — | 響應要知道回血給誰（S38、S41） |

**C5 Strategy：決策方式**（Form：`strategy.puml`；衝突 5）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `Unit` | — | — |
| `Context.操作` | `Unit.chooseAction`、`Unit.chooseTargets` | — | — |
| `Context --> Strategy` | `Unit "1" --> "1" DecisionMaker` | Ⓑ 的組合 `*-->` 照卡改成一般關聯 | 多重性與端名 `decisionMaker` 沿用 Ⓑ 的 R9 |
| `Strategy` | `DecisionMaker` | 抽象類別照卡改成 interface | — |
| `Strategy.strategyInterface` | `DecisionMaker.chooseAction`、`DecisionMaker.chooseTargets` | 卡上只有一個操作；衝突 5 的 Force 落在選擇行動、選擇目標兩道行為 | — |
| `ConcreteStrategy` | `Player`、`AI` | — | — |
| `ConcreteStrategy.strategyInterface` | `Player.chooseAction`、`Player.chooseTargets`、`AI.chooseAction`、`AI.chooseTargets` | — | — |
| `Strategy <\|.. ConcreteStrategy` | `DecisionMaker <\|.. Player`、`DecisionMaker <\|.. AI` | Ⓑ 的繼承照卡改成實作 | — |
| — | `AI.seed`、`Unit <.. DecisionMaker` | — | `AI.seed`（S44–S46）與從候選選目標的依賴沿用 Ⓑ 的 R9 |

### 本步的發現

| 發現 | 發現類型 |
|---|---|
| 圖改完（C1–C5，產生 v2） | Ⓒ後-1 |
| `Unit` 的狀態時效（3 回合、倒數完換回正常狀態）在狀態表依狀態而不同（正常沒有時效），衝突 2 沒有它，照底圖留在 `Unit` | 分流-5 |

## 第 2 輪

- 看的是：總版本 v2 `ood-rpg-v2.puml`
- 衝突表：`ood-rpg-forces.md` 第 2 輪（衝突 6–9）
- 產生：總版本 v3 `ood-rpg-v3.puml`

**C6 Template Method：狀態造成的傷害**（Form：`template-method.puml`；衝突 6）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `AbstractClass` | `State` | 同一個類別兼任 C2 的狀態；兼任理由：Template Method 套在 C2 狀態的實作上，衝突點是同一個抽象的 `dealDamage` | — |
| `AbstractClass.templateMethod` | `State.dealDamage` | 在 C2 是抽象操作，成為樣板方法後改為一般操作 | — |
| `AbstractClass.step1` | `State.damageBonus` | — | — |
| `AbstractClass.step2`、`ConcreteClass.step2` | — | 沒有用到：只有一個變動之處 | — |
| `ConcreteClass` | `NormalState`、`PetrochemicalState`、`PoisonedState`、`CheerupState` | C2 的具體狀態不再覆寫 `dealDamage`；兼任理由：Template Method 套在 C2 狀態的實作上，四個具體狀態是同一組變體 | — |
| `ConcreteClass.step1` | `NormalState.damageBonus`、`PetrochemicalState.damageBonus`、`PoisonedState.damageBonus`、`CheerupState.damageBonus` | 依序是 0、0、0、50 | — |
| `AbstractClass <\|-- ConcreteClass` | `State <\|-- NormalState`、`State <\|-- PetrochemicalState`、`State <\|-- PoisonedState`、`State <\|-- CheerupState` | — | — |

**C7 Template Method：行動的執行**（Form：`template-method.puml`；衝突 7）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `AbstractClass` | `AbstractAction`、`Action <\|.. AbstractAction` | 加了一層：Strategy 卡要 interface，本卡要抽象類別 | — |
| `AbstractClass.templateMethod` | `AbstractAction.perform` | — | — |
| `AbstractClass.step1`、`AbstractClass.step2` | `AbstractAction.applyToCaster`、`AbstractAction.applyToTarget` | — | — |
| `ConcreteClass` | `BasicAttack`、`Waterball`、`Fireball`、`SelfHealing`、`Petrochemical`、`Poison`、`Summon`、`SelfExplosion`、`Cheerup`、`Curse`、`OnePunch` | C1 的具體策略不再實作 `perform`；兼任理由：Template Method 套在 C1 行動的實作上，11 個行動是同一組變體 | 耗魔、候選、人數仍由每個行動實作 |
| `ConcreteClass.step1`、`ConcreteClass.step2` | `BasicAttack.applyToCaster`、`BasicAttack.applyToTarget`、`Waterball.applyToCaster`、`Waterball.applyToTarget`、`Fireball.applyToCaster`、`Fireball.applyToTarget`、`SelfHealing.applyToCaster`、`SelfHealing.applyToTarget`、`Petrochemical.applyToCaster`、`Petrochemical.applyToTarget`、`Poison.applyToCaster`、`Poison.applyToTarget`、`Summon.applyToCaster`、`Summon.applyToTarget`、`SelfExplosion.applyToCaster`、`SelfExplosion.applyToTarget`、`Cheerup.applyToCaster`、`Cheerup.applyToTarget`、`Curse.applyToCaster`、`Curse.applyToTarget`、`OnePunch.applyToCaster`、`OnePunch.applyToTarget` | 9 個行動的 `applyToCaster` 是「無」，`Summon` 的 `applyToTarget` 是「無」 | — |
| `AbstractClass <\|-- ConcreteClass` | `AbstractAction <\|-- BasicAttack`、`AbstractAction <\|-- Waterball`、`AbstractAction <\|-- Fireball`、`AbstractAction <\|-- SelfHealing`、`AbstractAction <\|-- Petrochemical`、`AbstractAction <\|-- Poison`、`AbstractAction <\|-- Summon`、`AbstractAction <\|-- SelfExplosion`、`AbstractAction <\|-- Cheerup`、`AbstractAction <\|-- Curse`、`AbstractAction <\|-- OnePunch` | — | — |

**C8 Template Method：一拳攻擊的規則**（Form：`template-method.puml`；衝突 8）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `AbstractClass` | `OnePunchEffect` | 同一個類別兼任 C3 的 Handler；兼任理由：Template Method 套在 C3 規則鏈的實作上，衝突點是同一個抽象的 `handle` | — |
| `AbstractClass.templateMethod` | `OnePunchEffect.handle` | 在 C3 是抽象操作，改為一般操作；C3 卡上寫在具體規則的「else next」搬到這裡，並多了「有 next」的檢查 | — |
| `AbstractClass.step1`、`AbstractClass.step2` | `OnePunchEffect.isMatched`、`OnePunchEffect.apply` | — | — |
| `ConcreteClass` | `HighHpEffect`、`PoisonedOrPetrochemicalEffect`、`CheerupEffect`、`NormalEffect` | C3 的具體規則不再有 `handle`；兼任理由：Template Method 套在 C3 規則鏈的實作上，4 條規則是同一組變體 | — |
| `ConcreteClass.step1`、`ConcreteClass.step2` | `HighHpEffect.isMatched`、`HighHpEffect.apply`、`PoisonedOrPetrochemicalEffect.isMatched`、`PoisonedOrPetrochemicalEffect.apply`、`CheerupEffect.isMatched`、`CheerupEffect.apply`、`NormalEffect.isMatched`、`NormalEffect.apply` | — | — |
| `AbstractClass <\|-- ConcreteClass` | `OnePunchEffect <\|-- HighHpEffect`、`OnePunchEffect <\|-- PoisonedOrPetrochemicalEffect`、`OnePunchEffect <\|-- CheerupEffect`、`OnePunchEffect <\|-- NormalEffect` | — | — |

**C9 State：狀態的時效**（Form：`state.puml`；衝突 9）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `Unit` | 拿掉 `Unit.stateRoundsLeft`、`Unit.normalState`：倒數與換回正常狀態交給 `State`；兼任理由：C9 的衝突點 `Unit.gainState` 也是 `Unit` 自己的操作，狀態的抽象沿用 C2 的 `State` | — |
| `Context.操作1` | `Unit.countDownState` | — | — |
| `Context "1" -- "- state\n1" 狀態` | `Unit "1" -- "- state\n1" State` | — | — |
| `狀態` | `State` | 同一個類別兼任 C2 的狀態、C6 的 AbstractClass；兼任理由：C9 的狀態型 Force 落在同一個 `State` 抽象上 | — |
| `狀態.操作1` | `State.countDown` | — | — |
| `具體狀態` | `NormalState` | 只有正常狀態的時效和預設不同；兼任理由：C9 的狀態型 Force 落在 C2 的同一組狀態變體上 | — |
| `具體狀態.操作1` | `NormalState.countDown` | — | — |
| `狀態 <\|-- 具體狀態` | `State <\|-- NormalState` | — | — |
| `Context.操作2`、`狀態.操作2`、`具體狀態.操作2` | — | 沒有用到：狀態的時效只有一道行為 | — |
| — | `State.roundsLeft` | — | S43 的倒數，固定為 3 |
| — | `RPG.playRound` | — | 整回合結束時倒數（S43；Q5 的答案：整回合結束） |
| — | `Unit.gainState` | 不再設 3 回合，也不再換回 `normalState` | 覆寫舊狀態，由新狀態自己重新倒數（S36、S43） |

### 本步的發現

| 發現 | 發現類型 |
|---|---|
| 圖改完（C6–C9，產生 v3） | Ⓒ後-1 |

## 第 3 輪

- 看的是：總版本 v3 `ood-rpg-v3.puml`
- 衝突表：`ood-rpg-forces.md` 第 3 輪（衝突 10）
- 產生：總版本 v4 `ood-rpg-v4.puml`

**C10 Template Method：改變角色三回合內的狀態的技能**（Form：`template-method.puml`；衝突 10）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `AbstractClass` | `StateChangingSkill` | 同一個類別兼任 Factory Method 的 Context；兼任理由：兩張卡的衝突點都是三個技能的 `applyToTarget` | — |
| `AbstractClass.templateMethod` | `StateChangingSkill.applyToTarget` | 它同時是 C7 的步驟 `applyToTarget` | — |
| `AbstractClass.step1` | `StateChangingSkill.createState` | — | — |
| `AbstractClass.step2`、`ConcreteClass.step2` | — | 沒有用到：只有一個變動之處 | — |
| `ConcreteClass` | `Petrochemical`、`Poison`、`Cheerup` | 兼任理由：Template Method 套在 C1、C7 行動的實作上，三個技能是同一組變體，衝突點都是它們的 `applyToTarget` | — |
| `ConcreteClass.step1` | `Petrochemical.createState`、`Poison.createState`、`Cheerup.createState` | — | — |
| `AbstractClass <\|-- ConcreteClass` | `StateChangingSkill <\|-- Petrochemical`、`StateChangingSkill <\|-- Poison`、`StateChangingSkill <\|-- Cheerup` | — | — |

**C10 Factory Method：改變角色三回合內的狀態的技能**（Form：`factory-method.puml`；衝突 10）

| 卡上角色 | 領域元素 | 和 Form 不同之處 | 卡上沒有、為了需求保留的 |
|---|---|---|---|
| `Context` | `StateChangingSkill`、`AbstractAction <\|-- StateChangingSkill` | 卡上的 Context 沒有父類別；這裡它也是行動，所以繼承 `AbstractAction` | — |
| `Context.操作` | `StateChangingSkill.applyToTarget` | 「重複創建」來自 C7 的樣板對每位目標各呼叫一次 | — |
| `Context.工廠方法` | `StateChangingSkill.createState` | — | — |
| `產品` | `State` | 種類不同：卡上是 interface，由既有的抽象類別 `State` 擔任，理由見檔頭；兼任理由：三個技能給予的就是 C2 的狀態，`Unit` 與 `gainState` 都要求同一個型別 | — |
| `具體產品` | `PetrochemicalState`、`PoisonedState`、`CheerupState` | 兼任理由：三個技能建立的就是 C2 的這三個具體狀態，同一組變體 | — |
| `產品 <\|.. 具體產品` | `State <\|-- PetrochemicalState`、`State <\|-- PoisonedState`、`State <\|-- CheerupState` | 實作線變成既有的繼承線（產品是抽象類別），標籤加 C10 | — |
| `Context ..> 產品 : <<create>>` | `StateChangingSkill ..> State` | — | — |
| `具體Context` | `Petrochemical`、`Poison`、`Cheerup` | 三個技能不再實作 `applyToTarget`；`applyToCaster` 仍各自實作 | 類別附註第一行加上「給予的狀態」（S43-P4） |
| `具體Context.工廠方法` | `Petrochemical.createState`、`Poison.createState`、`Cheerup.createState` | — | — |
| `Context <\|-- 具體Context` | `StateChangingSkill <\|-- Petrochemical`、`StateChangingSkill <\|-- Poison`、`StateChangingSkill <\|-- Cheerup` | — | — |

### 本步的發現

| 發現 | 發現類型 |
|---|---|
| 圖改完（C10，產生 v4） | Ⓒ後-1 |
