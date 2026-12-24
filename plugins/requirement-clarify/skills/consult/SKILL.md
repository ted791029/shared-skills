---
name: consult
description: 使用者只有一個需求、煩惱或想做的東西，還說不清楚要解決哪些事、不知道屬於哪個領域或該找哪個 skill，想有人問幾題後給建議，或要接續先前的諮詢，或其他 skill 要釐清情境並取得領域建議，或呼叫 /consult 時使用此 skill。需求已清楚、只推導系統架構交由 system-design，已有需求文字、要做類別設計交由 ooad，只補既有需求的缺口交由 clarify，撰寫功能規格書交由 specify。
---

## SOP

### Phase 1 --- 釐清需求

1. READ 讀取使用者的需求或煩惱與呼叫者指定的存放位置，呼叫者表示會代答時，之後的每個提問都交回呼叫者、不問使用者；接續時另讀既有的 `needs.md` 與推導紀錄。
2. ASK 使用者說的是做法而沒說原因時，先問為什麼想要。
3. DELEGATE 依 [clarify](../clarify/SKILL.md) 與 [提問判準](rules/提問判準.md) 以只問一輪、最多 3 題問清楚最困擾的事、說法的意思與現況。

### Phase 2 --- 拆開需求

1. THINK 依 [拆分判準](rules/拆分判準.md) 與 [KT 狀況評估提問](rules/baselines/KT狀況評估提問.md) 把需求拆成一件一件要解決的事。
2. ASK 列出目前的事，說明這種清單通常不完整，請使用者再想幾件，包括還沒發生但會擔心的事；有補充時回到 Step 1，不再問第二次。
3. THINK 依 [選領域判準](rules/選領域判準.md) 與 [排序判準](rules/排序判準.md) 與 [KT 狀況評估提問](rules/baselines/KT狀況評估提問.md) 從可用 skill 的說明為每件事選出領域 skill，並排出先後順序。
4. ASK 列出每件事、順序、交給哪個領域 skill 與原因，以及那個 skill 會不會寫檔案或自己提問，使用者同意才往下。

### Phase 3 --- 推導（在同一段對話執行，不開子代理）

1. WRITE 依 [needs.md](templates/needs.md) 與 [needs.example.md](templates/needs.example.md) 撰寫 `needs.md`，沒有指定位置時放在 `consults/<英文主題>/`。
2. DELEGATE 使用選出的領域 skill，只以 `needs.md` 為需求，把同一個領域的事一起推導，紀錄存到同一個資料夾的 `derivation.md` 並在每個問題寫出對應的 N 編號；領域 skill 有自己的檔案規定時照它的規定。
3. DELEGATE 依 [clarify](../clarify/SKILL.md) 與 [提問判準](rules/提問判準.md) 把領域 skill 交回的缺口用白話問使用者，每輪最多 3 題、最多 2 輪，領域 skill 會自己提問時不重複問。
4. WRITE 把答案與沒問到的缺口採用的預設補進 `needs.md`。
5. DELEGATE 使用同一個領域 skill 依答案接著推導，只更新受影響的部分。

### Phase 4 --- 回覆

1. WRITE 在對話中先寫結論，再列每件事的 Force、Problem 與 Solution、沒有對應領域的事需要哪種知識、沒問到的缺口與採用的預設，以及檔案位置。
