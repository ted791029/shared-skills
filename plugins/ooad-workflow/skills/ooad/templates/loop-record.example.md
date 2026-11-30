# RPG 的 OOA＋OOD 迴圈紀錄

- 主題：rpg
- 需求：spec.txt
- OOA：ooa-rpg.md、ooa-rpg.puml
- 狀態：結束，最終版 v4

## 版次表

| 版次 | 檔案 | 由哪一步產生 | 底圖 | 改了什麼 | 紀錄在哪一節 |
|---|---|---|---|---|---|
| v1 | [ood-rpg-v1.puml](ood-rpg-v1.puml) | Ⓑ 第 1 輪 | OOA 類別圖 | R1–R10 | [ood-rpg-refine.md](ood-rpg-refine.md) 第 1 輪 |
| v2 | [ood-rpg-v2.puml](ood-rpg-v2.puml) | Ⓒ 後半第 1 輪 | v1 | C1–C5：Strategy、State、Chain of Responsibility、Observer、Strategy | [ood-rpg-form.md](ood-rpg-form.md) 第 1 輪 |
| v3 | [ood-rpg-v3.puml](ood-rpg-v3.puml) | Ⓒ 後半第 2 輪 | v2 | C6–C8：Template Method；C9：State 的擴充性 | [ood-rpg-form.md](ood-rpg-form.md) 第 2 輪 |
| v4 | [ood-rpg-v4.puml](ood-rpg-v4.puml) | Ⓒ 後半第 3 輪 | v3 | C10：Template Method＋Factory Method（超出原始規格，經使用者同意） | [ood-rpg-form.md](ood-rpg-form.md) 第 3 輪 |

## 掛在版次上的產出

| 版次 | 檔案 | 由哪一步產生 | 紀錄在哪一節 |
|---|---|---|---|
| v1 | [ood-rpg-v1-forces.puml](ood-rpg-v1-forces.puml) | Ⓒ 前半第 1 輪 | [ood-rpg-forces.md](ood-rpg-forces.md) 第 1 輪 |
| v2 | [ood-rpg-v2-forces.puml](ood-rpg-v2-forces.puml) | Ⓒ 前半第 2 輪 | [ood-rpg-forces.md](ood-rpg-forces.md) 第 2 輪 |
| v3 | [ood-rpg-v3-architecture.puml](ood-rpg-v3-architecture.puml) | Ⓓ 第 1 輪 | [ood-rpg-architecture.md](ood-rpg-architecture.md) 第 1 輪 |
| v3 | [ood-rpg-v3-forces.puml](ood-rpg-v3-forces.puml) | Ⓒ 前半第 3 輪 | [ood-rpg-forces.md](ood-rpg-forces.md) 第 3 輪 |
| v4 | [ood-rpg-v4-architecture-model.iuml](ood-rpg-v4-architecture-model.iuml) | Ⓓ 第 2 輪 | [ood-rpg-architecture.md](ood-rpg-architecture.md) 第 2 輪 |
| v4 | [ood-rpg-v4-architecture.puml](ood-rpg-v4-architecture.puml) | Ⓓ 第 2 輪 | [ood-rpg-architecture.md](ood-rpg-architecture.md) 第 2 輪 |

## 發現表

| # | 發現於 | 看的是 | 發現 | 出處 | 出口 | 去處 | 處理於 |
|---|---|---|---|---|---|---|---|
| 1 | OOA 第 1 輪 | spec.txt | 每句都跑完 | ooa-rpg.md | OOA-1 | Ⓑ | Ⓑ 第 1 輪 |
| 2 | OOA 第 1 輪 | spec.txt | 待確認問題 Q3–Q7 沒有答案，留在待確認清單 | ooa-rpg.md 的待確認清單 | OOA-2 | Ⓑ | Ⓑ 第 1 輪 |
| 3 | Ⓑ 第 1 輪 | OOA 類別圖 | 檢查通過：R1–R10；留給 Ⓒ 的清單 5 項（技能、狀態、一拳攻擊、死亡時回補、AI 擴充） | ood-rpg-refine.md 第 1 輪 | Ⓑ-1 | Ⓒ 前半 | Ⓒ 前半第 1 輪 |
| 4 | Ⓑ 第 1 輪 | OOA 類別圖 | Q7 由封裝原則回答，已關閉（R3）；Q3–Q6 沒有原則能回答，帶到 Ⓒ | Q3–Q7 | Ⓑ-4 | Ⓒ 前半 | Ⓒ 前半第 1 輪 |
| 5 | Ⓒ 前半第 1 輪 | v1 | 衝突 1–5：Strategy、State、Chain of Responsibility、Observer、Strategy（衝突 5 已由 R9 化解） | S24、S32–S43、設計需求 S47–S50 | Ⓒ前-1 | Ⓒ 後半 | Ⓒ 後半第 1 輪 |
| 6 | Ⓒ 後半第 1 輪 | v1 | 圖改完，產生 v2（C1–C5） | 衝突 1–5 | Ⓒ後-1 | Ⓒ 前半 | Ⓒ 前半第 2 輪 |
| 7 | Ⓒ 前半第 2 輪 | v2 | 倒數的時間點被 Q5 擋住：State 的句型要知道狀態倒數在哪個時間點扣，S43 沒寫，先問使用者。使用者已回答：狀態倒數在整回合結束時扣；第 5 回合施放，第 5、6、7 回合結束時各扣 1，第 8 回合是正常狀態。答案讓本輪的句型填得上，不用補點或線，本步繼續 | S43、Q5；使用者（2026-11-28） | Ⓒ前-2 | 本步繼續 | Ⓒ 前半第 2 輪 |
| 8 | Ⓒ 前半第 2 輪 | v2 | 傷害是誰造成的：原本誤判為沒有 OOA 出處；OOA 已在 S30 P1 記成侷限（狀態表「受到鼓舞」），`Unit.dealDamage` 追得到出處 | S29、S30 | — | 不用處理 | — |
| 9 | Ⓒ 前半第 2 輪 | v2 | 衝突 6–8：四個狀態的 `dealDamage`、11 個行動的 `perform`、4 條一拳規則各自重複（Template Method）；衝突 9：`Unit` 認得 `NormalState` 也寫死 3 回合（State 的擴充性）；7 個候選沒有衝突。使用者要求先改藍圖，本輪紀錄事後補 | 設計需求 S48–S50；S43；使用者（2026-11-28） | Ⓒ前-1 | Ⓒ 後半 | Ⓒ 後半第 2 輪 |
| 10 | Ⓒ 後半第 2 輪 | v2 | 圖改完，產生 v3（C6–C9）；C9 用上 Q5 的答案 | 衝突 6–9 | Ⓒ後-1 | Ⓒ 前半 | Ⓒ 前半第 3 輪 |
| 11 | Ⓒ 後半第 2 輪 | v2 | 使用者決定先做 Ⓓ，不等 Ⓒ 前半第 3 輪 | 使用者（2026-11-28） | 使用者 | Ⓓ | Ⓓ 第 1 輪 |
| 12 | Ⓓ 第 1 輪 | v3 | 使用者問「D 為什麼也要找衝突？」：Ⓓ 誤用了 Ⓒ 的找衝突，D1–D5 撤回；改用移除判斷點：插件中需求會刪除的類別拿掉，其他程式碼都不用改 | 使用者（2026-11-28） | 分流-8 | Ⓓ | Ⓓ 第 2 輪 |
| 13 | Ⓓ 第 1 輪 | v3 | 門面 `Battle` 撤回：spec 沒有「希望能夠簡化」的句子；設計需求反而說 Client 自外部擴充 | Facade 卡；設計需求開頭句 | 分流-8 | Ⓓ | Ⓓ 第 2 輪 |
| 14 | Ⓓ 第 1 輪 | v3 | 技能 → 狀態的依賴卡住：技能和狀態不是同一個變化（使用者確認），Ⓑ、Ⓒ 重走都沒有發現，回 OOA 看 S43 | spec 第 385–389、422 行 | 分流-7 | 回頭再走一次 | OOA 第 2 輪 |
| 15 | Ⓓ 第 1 輪 | v3 | 召喚 → AI 沒通過移除判斷點，也不是同一個變化：S47 擴充 AI 和召喚無關；召喚每次都要建立新的 AI，因為每位 AI 有自己的 seed | S38、S44、設計需求 S47 | Ⓓ-4 | Ⓒ 前半 | Ⓒ 前半第 3 輪 |
| 16 | Ⓓ 第 1 輪 | v3 | 一拳規則用 `target.getState()` 取得狀態，再比對具體類別（使用者同意列入）：具體類別是 C2 把狀態變成物件之後才有的，屬於附註裡還留著的型別判斷 | S42、S49；C2、C3、C8 | Ⓓ-3 | Ⓒ 前半 | Ⓒ 前半第 3 輪 |
| 17 | OOA 第 2 輪 | S43 | 補 S43-P4「改變角色三回合內的狀態」：判斷路徑 1.2 實體？否，描述行動特徵的值 → 1.4 開新屬性；行動表新增「給予的狀態」欄：石化 → 石化，下毒 → 中毒，鼓舞 → 受到鼓舞，其他行動 → 無；回寫 OOA 紀錄的 S43，類別圖不變 | S43；S36、S37、S40 | OOA-1 | Ⓑ | Ⓑ 第 2 輪 |
| 18 | OOA 第 2 輪 | S43 | 「三回合」不屬於技能（使用者同意）：它是狀態的屬性，OOA 的 `Unit.stateRoundsLeft` 與 C9 本來就這樣記，不用再加回合數 | S36-P3、S43；狀態表 | — | 不用處理 | — |
| 19 | Ⓑ 第 2 輪 | v3 | 沒有新的 R#，v3 不變，不另存新版 | S36、S37、S40、S43 | Ⓑ-1 | Ⓒ 前半 | Ⓒ 前半第 3 輪 |
| 20 | Ⓑ 第 2 輪 | v3 | Q3、Q4、Q6 仍沒有原則能回答，帶到 Ⓒ | Q3、Q4、Q6 | Ⓑ-4 | Ⓒ 前半 | Ⓒ 前半第 3 輪 |
| 21 | Ⓒ 前半第 3 輪 | v3 | 重核衝突 1、7、9，結論不變；衝突 10「改變狀態的技能」：Template Method 三句、Factory Method 兩句（超出原始規格，經使用者同意）；5 個候選沒有衝突 | S36、S37、S40、S43、設計需求 S49 | Ⓒ前-1 | Ⓒ 後半 | Ⓒ 後半第 3 輪 |
| 22 | Ⓒ 前半第 3 輪 | v3 | 召喚 → AI 被 Q12 擋住：創建型的句型要知道擴充新的 AI 之後，召喚出的史萊姆由哪一種 AI 決策，S16、S44 沒寫，先問使用者。使用者已回答：永遠是 spec 裡依 seed 決策的 AI；召喚為史萊姆建立 AI 因此沒有衝突，寫出填不出來的空格。不用補點或線，本步繼續 | S16、S38、S44、設計需求 S47、Q12；使用者（2026-11-28） | Ⓒ前-2 | 本步繼續 | Ⓒ 前半第 3 輪 |
| 23 | Ⓒ 後半第 3 輪 | v3 | 圖改完，產生 v4（C10） | 衝突 10 | Ⓒ後-1 | Ⓒ 前半 | Ⓒ 前半第 4 輪 |
| 24 | Ⓒ 前半第 4 輪 | v4 | 11 個候選都沒有衝突，每個都寫出句型填不出來的空格；沒有要回 OOA、Ⓑ 的發現 | ood-rpg-forces.md 第 4 輪 | Ⓒ前-3 | Ⓓ | Ⓓ 第 2 輪 |
| 25 | Ⓓ 第 2 輪 | v4 | 移除判斷點、單向依賴都通過；方針模擬 S47–S50 都不必改既有的類別，只有 Client 的組裝要跟著改 | ood-rpg-architecture.md 第 2 輪 | Ⓓ-1 | 結束 | — |
