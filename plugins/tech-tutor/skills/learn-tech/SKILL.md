---
name: learn-tech
description: 使用者想弄懂一門技術、工具、架構元件或設計模式是什麼、為什麼會出現、怎麼從無到有，或要修改已有的技術筆記，或要把學過的技術做成影片腳本，或呼叫 /learn-tech 時使用此 skill。想做東西或有困擾、要有人給建議交由 consult，已有系統情境要推導架構交由 system-design，已有需求文字要做類別設計交由 ooad，為專案研究與選定技術交由 technical-research。
---

## SOP

### Phase 1 --- 查證與設想情境

1. READ 讀取使用者想弄懂的技術與 `learn/<英文技術名>/` 既有的筆記；已有筆記而只要影片腳本時直接到 Phase 5，只要修改時直接到 Phase 3。
2. READ 從官方文件查出這門技術的機制、每個機制要解決的問題與限制。
3. THINK 設想還沒有這門技術時最簡單的起點，與之後一次一個出現的壓力。

### Phase 2 --- 推導（在同一段對話執行，不開子代理，不問使用者）

1. DELEGATE 使用 consult skill（可由 requirement-clarify plugin 提供，或為與本 skill 資料夾同層的 `consult` 資料夾）以設想的情境為需求推導，說明由本 skill 代答每個提問，紀錄存到 `learn/<英文技術名>/`，兩者都沒有時不得自行代替，停止並請使用者安裝 requirement-clarify plugin，agent 不支援 plugin 時改為把 `consult` 與 `clarify` 資料夾複製到同層。
2. THINK 把推導結果與官方機制對照，排成一次只加一樣新東西的步驟。

### Phase 3 --- 產出筆記

1. WRITE 依 [筆記內容判準](rules/筆記內容判準.md) 與 [notes.json](templates/notes.json) 與 [notes.example.json](templates/notes.example.json) 撰寫 `learn/<英文技術名>/notes.json`。
2. DELEGATE 依 [build_notes.py](scripts/build_notes.py) 與 [腳本執行規範](rules/script-執行規範.md) 檢查 `notes.json` 並填入 [notes.html](templates/notes.html) 產出 `notes.html`，以腳本的輸出為準，不讀腳本原始碼與網頁樣板。
3. WRITE 檢查沒通過時修正 `notes.json` 後回到 Step 2，最多修兩次。

### Phase 4 --- 回覆

1. WRITE 在對話中寫一句話重點、`notes.html` 的位置、沒有固定句型的步驟與修兩次後仍沒通過的項目，並說明需要時可以再寫影片腳本。

### Phase 5 --- 影片腳本（只在使用者要影片時）

1. WRITE 依 [video-script.md](templates/video-script.md) 與 [video-script.example.md](templates/video-script.example.md) 只以 `notes.json` 為內容撰寫 `learn/<英文技術名>/video-script.md`。
